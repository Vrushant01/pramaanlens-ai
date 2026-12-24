"""Phase 2 automated test suite: Classification, ICAO 9303 Validation, QR, and Forensics."""
from __future__ import annotations

import hashlib
import sqlite3
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFilter

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))


@pytest.fixture()
def phase2_client(tmp_path, monkeypatch):
    data_dir = tmp_path / "data"
    db_path = data_dir / "phase2_test.db"
    monkeypatch.setenv("VERIDOC_DATA_DIR", str(data_dir))
    monkeypatch.setenv("VERIDOC_DB_PATH", str(db_path))

    from app.config import get_settings
    get_settings.cache_clear()

    sys.path.insert(0, str(BACKEND_DIR / "scripts"))
    import generate_synthetic_samples as gen

    samples = tmp_path / "samples"
    samples.mkdir()

    gen.make_synthetic_passport(samples / "passport_valid.jpg")
    gen.make_synthetic_passport(samples / "passport_bad_mrz.jpg", corrupt_mrz_check=True)
    gen.make_synthetic_passport(
        samples / "passport_expired.jpg",
        exp_display="01/01/2020",
        exp_mrz="200101",
    )
    gen.make_synthetic_passport(
        samples / "passport_mismatch.jpg",
        doc_no="X1112223",  # printed X1112223 vs let's create mismatch directly below
    )
    gen.make_synthetic_passport(
        samples / "passport_spliced.jpg",
        splice_patch=True,
        editor_exif="Adobe Photoshop 2025",
    )
    gen.make_synthetic_national_id(samples / "aadhaar_qr.png", with_qr=True)
    gen.make_synthetic_national_id(
        samples / "aadhaar_qr_mismatch.png",
        with_qr=True,
        qr_payload='{"name":"IMPOSTER PERSON","uid":"999988887777"}',
    )
    gen.make_synthetic_visa(samples / "visa.png")
    gen.make_synthetic_dl(samples / "dl.png")
    gen.make_synthetic_permit(samples / "permit.png")
    gen.make_blank_unknown(samples / "unknown.png")

    from app.main import app
    from tests.conftest import bootstrap_and_login_admin

    with TestClient(app) as client:
        bootstrap_and_login_admin(client)
        yield client, samples, data_dir, db_path

    get_settings.cache_clear()


def test_supported_document_auto_classification_and_manual_override(phase2_client):
    client, samples, *_ = phase2_client

    for fname, expected_type in [
        ("passport_valid.jpg", "passport"),
        ("aadhaar_qr.png", "aadhaar"),
        ("visa.png", "visa"),
        ("dl.png", "driving_license"),
        ("permit.png", "permit"),
        ("unknown.png", "unknown"),
    ]:
        res = client.post(
            "/api/screenings",
            files={"document": (fname, (samples / fname).read_bytes(), "image/png" if fname.endswith(".png") else "image/jpeg")},
            data={"doc_category_hint": "auto"},
        )
        assert res.status_code == 201
        body = res.json()
        cls = body["classification"]
        assert cls["ml_classifier_used"] is False
        assert cls["final_type"] == expected_type, f"{fname} classified as {cls['final_type']}"

        if fname == "permit.png":
            # Verify manual document type override re-runs validation and records audit event
            patch_res = client.patch(
                f"/api/screenings/{body['id']}/document-type",
                json={"document_type": "visa"},
            )
            assert patch_res.status_code == 200
            patched = patch_res.json()
            assert patched["classification"]["final_type"] == "visa"
            assert patched["classification"]["manual_override_applied"] is True
            assert patched["validation"]["document_type"] == "visa"


def test_valid_and_invalid_mrz_validation(phase2_client):
    client, samples, *_ = phase2_client

    # Valid ICAO 9303 MRZ
    res_ok = client.post(
        "/api/screenings",
        files={"document": ("passport_valid.jpg", (samples / "passport_valid.jpg").read_bytes(), "image/jpeg")},
        data={"doc_category_hint": "passport"},
    )
    assert res_ok.status_code == 201
    val_ok = res_ok.json()["validation"]
    assert val_ok["mrz_detected"] is True
    assert val_ok["overall_status"] == "CHECKS_PASSED"
    assert val_ok["checks_failed"] == 0

    # Tampered MRZ check digit
    res_bad = client.post(
        "/api/screenings",
        files={"document": ("passport_bad_mrz.jpg", (samples / "passport_bad_mrz.jpg").read_bytes(), "image/jpeg")},
        data={"doc_category_hint": "passport"},
    )
    assert res_bad.status_code == 201
    val_bad = res_bad.json()["validation"]
    assert val_bad["mrz_detected"] is True
    assert val_bad["overall_status"] == "FAILED_CHECKS"
    assert val_bad["checks_failed"] >= 1
    failed_rules = {f["rule_name"] for f in val_bad["findings"] if f["status"] == "FAIL"}
    assert "ICAO_9303_CHECK_DOCUMENT_NUMBER" in failed_rules


def test_expired_document_detection(phase2_client):
    client, samples, *_ = phase2_client
    res = client.post(
        "/api/screenings",
        files={"document": ("passport_expired.jpg", (samples / "passport_expired.jpg").read_bytes(), "image/jpeg")},
        data={"doc_category_hint": "passport"},
    )
    assert res.status_code == 201
    val = res.json()["validation"]
    assert val["overall_status"] == "FAILED_CHECKS"
    exp_findings = [f for f in val["findings"] if f["rule_name"] == "DOCUMENT_EXPIRY_CHECK"]
    assert len(exp_findings) == 1
    assert exp_findings[0]["status"] == "FAIL"


def test_inconsistent_fields_impossible_dates_and_aadhaar_verhoeff():
    from app.modules.validation.validator import validate_document_data

    # Visual vs MRZ mismatch + impossible date 31/02/2020 + issue after expiry
    from scripts.generate_synthetic_samples import build_valid_td3_mrz

    l1, l2 = build_valid_td3_mrz(doc_no="Z9998887", dob_yymmdd="920514", exp_yymmdd="320514")
    res = validate_document_data(
        "passport",
        f"Passport No: X0000001\n{l1}\n{l2}",
        {
            "passport_number_candidate": "X0000001",
            "issue_date_candidate": "10/10/2035",
            "expiry_date_candidate": "14/05/2032",
            "date_candidates": ["31/02/2020", "10/10/2035", "14/05/2032"],
        },
    )
    failed = {f["rule_name"] for f in res["findings"] if f["status"] == "FAIL"}
    assert "OCR_VS_MRZ_DOCUMENT_NUMBER" in failed
    assert "CALENDAR_DATE_VALIDITY" in failed
    assert "ISSUE_BEFORE_EXPIRY" in failed

    # Invalid Aadhaar Verhoeff checksum
    aadhaar_bad = validate_document_data(
        "aadhaar",
        "Name: TEST PERSON\nAadhaar: 9876 5432 1090",
        {"name_candidate": "TEST PERSON", "aadhaar_candidate": "9876 5432 1090"},
    )
    assert any(f["rule_name"] == "AADHAAR_VERHOEFF_CHECKSUM" and f["status"] == "FAIL" for f in aadhaar_bad["findings"])


def test_qr_decoding_and_ocr_comparison(phase2_client):
    client, samples, *_ = phase2_client

    # Matching QR
    res_match = client.post(
        "/api/screenings",
        files={"document": ("aadhaar_qr.png", (samples / "aadhaar_qr.png").read_bytes(), "image/png")},
        data={"doc_category_hint": "auto"},
    )
    assert res_match.status_code == 201
    qr_ok = res_match.json()["qr_analysis"]
    assert qr_ok["codes_detected"] >= 1
    assert qr_ok["status"] == "MATCH"
    assert qr_ok["digital_signature_verified"] is False

    # Mismatching QR
    res_mis = client.post(
        "/api/screenings",
        files={"document": ("aadhaar_qr_mismatch.png", (samples / "aadhaar_qr_mismatch.png").read_bytes(), "image/png")},
        data={"doc_category_hint": "auto"},
    )
    assert res_mis.status_code == 201
    qr_bad = res_mis.json()["qr_analysis"]
    assert qr_bad["codes_detected"] >= 1
    assert qr_bad["status"] == "MISMATCH"


def test_forensic_pipeline_and_original_byte_preservation(phase2_client):
    client, samples, data_dir, db_path = phase2_client
    raw_bytes = (samples / "passport_spliced.jpg").read_bytes()
    expected_sha = hashlib.sha256(raw_bytes).hexdigest()

    res = client.post(
        "/api/screenings",
        files={"document": ("passport_spliced.jpg", raw_bytes, "image/jpeg")},
        data={"doc_category_hint": "passport"},
    )
    assert res.status_code == 201
    body = res.json()

    # Original bytes untouched on disk and via preview endpoint
    assert body["sha256_hash"] == expected_sha
    ev_files = list((data_dir / "evidence").glob(f"{body['id']}_*"))
    assert len(ev_files) == 1 and ev_files[0].read_bytes() == raw_bytes

    forensics = body["forensics"]
    assert forensics["overall_status"] == "ANOMALIES_DETECTED"
    assert forensics["metadata_anomalies"]["status"] == "ANOMALY"
    assert forensics["ela_status"] in ("ANOMALY", "PASS")
    assert forensics["heatmap_url"] == f"/api/screenings/{body['id']}/forensics-heatmap"

    # Heatmap served from separate forensics directory
    hm = client.get(forensics["heatmap_url"])
    assert hm.status_code == 200
    assert hm.headers["content-type"].startswith("image/png")
    assert list((data_dir / "forensics").glob(f"{body['id']}_*"))

    # PNG should mark JPEG ELA as NOT_APPLICABLE
    visa_res = client.post(
        "/api/screenings",
        files={"document": ("visa.png", (samples / "visa.png").read_bytes(), "image/png")},
        data={"doc_category_hint": "auto"},
    )
    assert visa_res.status_code == 201
    visa_forn = visa_res.json()["forensics"]
    assert visa_forn["ela_status"] == "NOT_APPLICABLE"
    assert visa_forn["stamp_analysis"]["status"] == "PRELIMINARY_REGION_FOUND"

    with sqlite3.connect(db_path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM classification_results").fetchone()[0] >= 2
        assert conn.execute("SELECT COUNT(*) FROM validation_results").fetchone()[0] >= 2
        assert conn.execute("SELECT COUNT(*) FROM forensics_results").fetchone()[0] >= 2


def test_poor_quality_input_returns_inconclusive_forensics(phase2_client, tmp_path):
    client, *_ = phase2_client
    # Create tiny blurry JPEG
    img = Image.new("RGB", (200, 140), color=(210, 210, 210))
    draw = ImageDraw.Draw(img)
    draw.text((20, 50), "BLURRY DOC", fill=(120, 120, 120))
    img = img.filter(ImageFilter.GaussianBlur(radius=3))
    poor_path = tmp_path / "poor_blur.jpg"
    img.save(poor_path, format="JPEG", quality=70)

    res = client.post(
        "/api/screenings",
        files={"document": ("poor_blur.jpg", poor_path.read_bytes(), "image/jpeg")},
        data={"doc_category_hint": "auto"},
    )
    assert res.status_code == 201
    body = res.json()
    assert body["quality"]["quality_rating"] == "poor"
    assert body["forensics"]["overall_status"] == "INCONCLUSIVE"
