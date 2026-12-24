"""Phase 1 regression verification suite for VeriDoc AI."""
from __future__ import annotations

import hashlib
import sqlite3
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))


@pytest.fixture()
def isolated_client(tmp_path, monkeypatch):
    """Run FastAPI against an isolated temp SQLite DB & evidence directory."""
    data_dir = tmp_path / "data"
    db_path = data_dir / "test_veridoc.db"
    monkeypatch.setenv("VERIDOC_DATA_DIR", str(data_dir))
    monkeypatch.setenv("VERIDOC_DB_PATH", str(db_path))

    from app.config import get_settings
    get_settings.cache_clear()

    sys.path.insert(0, str(BACKEND_DIR / "scripts"))
    import generate_synthetic_samples as gen

    samples_dir = tmp_path / "samples"
    samples_dir.mkdir()
    gen.make_synthetic_passport(samples_dir / "passport.jpg")
    gen.make_synthetic_national_id(samples_dir / "national_id.png")
    gen.make_blank_unknown(samples_dir / "blank.png")
    (samples_dir / "corrupt.jpg").write_bytes(b"\xff\xd8\xff\xe0BROKEN_BYTES")
    (samples_dir / "note.txt").write_text("not an image", encoding="utf-8")

    from app.main import app
    from tests.conftest import bootstrap_and_login_admin

    with TestClient(app) as client:
        bootstrap_and_login_admin(client)
        yield client, samples_dir, data_dir, db_path

    get_settings.cache_clear()


def test_health_endpoint(isolated_client):
    client, *_ = isolated_client
    res = client.get("/api/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["ocr"]["available"] is True
    assert body["modules"]["ocr"] == "active"
    assert body["modules"]["face_verification"].startswith("active")
    assert body["modules"]["risk_assessment"].startswith("active")


def test_valid_jpg_passport_preserves_bytes_and_extracts_ocr(isolated_client):
    client, samples_dir, data_dir, db_path = isolated_client
    raw_bytes = (samples_dir / "passport.jpg").read_bytes()
    expected_sha = hashlib.sha256(raw_bytes).hexdigest()

    res = client.post(
        "/api/screenings",
        files={"document": ("passport.jpg", raw_bytes, "image/jpeg")},
        data={"doc_category_hint": "passport"},
    )
    assert res.status_code == 201
    body = res.json()

    assert body["status"] == "COMPLETED"
    assert body["sha256_hash"] == expected_sha
    assert body["file_size_bytes"] == len(raw_bytes)
    assert body["metadata"]["image_format"] == "JPEG"
    assert body["metadata"]["exif_present"] is True
    assert body["metadata"]["exif_summary"]["Software"] == "VeriDoc-Synthetic-Generator-1.0"

    # Evidence file on disk must match original uploaded bytes bit-for-bit
    evidence_files = list((data_dir / "evidence").glob(f"{body['id']}_*"))
    assert len(evidence_files) == 1
    assert evidence_files[0].read_bytes() == raw_bytes

    # Preview endpoint must serve exact original bytes
    preview = client.get(body["preview_url"])
    assert preview.status_code == 200
    assert preview.content == raw_bytes

    # OCR extracted real text & structured candidate fields
    assert body["ocr"]["ocr_status"] == "SUCCESS"
    assert body["ocr"]["line_count"] >= 5
    assert "SHARMA" in body["ocr"]["raw_text"].upper()
    assert body["ocr"]["structured_fields"].get("passport_number_candidate") == "Z9998887"
    assert "mrz_candidate_lines" in body["ocr"]["structured_fields"]

    # Phase 3 modules now run cleanly and report completed status
    assert body["face_verification"]["status"] == "completed"
    assert body["face_verification"]["execution_status"] in ("NOT_RUN", "NO_DOCUMENT_FACE")
    assert body["risk_assessment"]["status"] == "completed"
    assert isinstance(body["risk_assessment"]["review_priority_score"], int)

    # SQLite tables populated
    with sqlite3.connect(db_path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM screening_sessions").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM ocr_results").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM document_metadata").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM audit_events").fetchone()[0] >= 2


def test_valid_png_id_extraction(isolated_client):
    client, samples_dir, *_ = isolated_client
    raw_bytes = (samples_dir / "national_id.png").read_bytes()
    res = client.post(
        "/api/screenings",
        files={"document": ("national_id.png", raw_bytes, "image/png")},
        data={"doc_category_hint": "national_id"},
    )
    assert res.status_code == 201
    body = res.json()
    assert body["status"] == "COMPLETED"
    assert body["metadata"]["image_format"] == "PNG"
    assert body["ocr"]["ocr_status"] == "SUCCESS"
    fields = body["ocr"]["structured_fields"]
    assert fields.get("pan_candidate") == "ABCDE1234F"
    assert fields.get("pincode_candidate") == "390002"


def test_blank_unknown_image_graceful_no_text(isolated_client):
    client, samples_dir, *_ = isolated_client
    raw_bytes = (samples_dir / "blank.png").read_bytes()
    res = client.post(
        "/api/screenings",
        files={"document": ("blank.png", raw_bytes, "image/png")},
        data={"doc_category_hint": "unknown"},
    )
    assert res.status_code == 201
    body = res.json()
    assert body["status"] == "COMPLETED"
    assert body["ocr"]["ocr_status"] == "NO_TEXT_DETECTED"
    assert body["ocr"]["raw_text"] == ""
    assert body["ocr"]["structured_fields"]["field_count"] == 0


def test_corrupt_image_rejected_and_audited(isolated_client):
    client, samples_dir, _, db_path = isolated_client
    raw_bytes = (samples_dir / "corrupt.jpg").read_bytes()
    res = client.post(
        "/api/screenings",
        files={"document": ("corrupt.jpg", raw_bytes, "image/jpeg")},
        data={"doc_category_hint": "auto"},
    )
    assert res.status_code == 400
    assert "corrupt" in res.json()["detail"].lower()

    with sqlite3.connect(db_path) as conn:
        events = conn.execute("SELECT event_type, status FROM audit_events").fetchall()
        assert ("UPLOAD_REJECTED", "rejected") in events


def test_unsupported_file_type_rejected(isolated_client):
    client, samples_dir, *_ = isolated_client
    raw_bytes = (samples_dir / "note.txt").read_bytes()
    res = client.post(
        "/api/screenings",
        files={"document": ("note.txt", raw_bytes, "text/plain")},
        data={"doc_category_hint": "auto"},
    )
    assert res.status_code == 415


def test_empty_file_rejected(isolated_client):
    client, *_ = isolated_client
    res = client.post(
        "/api/screenings",
        files={"document": ("empty.jpg", b"", "image/jpeg")},
        data={"doc_category_hint": "auto"},
    )
    assert res.status_code == 400


def test_oversized_file_rejected(isolated_client, monkeypatch):
    client, samples_dir, *_ = isolated_client
    from app.config import get_settings

    monkeypatch.setenv("MAX_UPLOAD_MB", "0")
    get_settings.cache_clear()
    raw_bytes = (samples_dir / "national_id.png").read_bytes()
    res = client.post(
        "/api/screenings",
        files={"document": ("big.png", raw_bytes, "image/png")},
        data={"doc_category_hint": "auto"},
    )
    assert res.status_code == 413
