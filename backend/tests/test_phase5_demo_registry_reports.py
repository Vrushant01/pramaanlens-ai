"""Phase 5 automated tests: Synthetic registry, cross-document check, forensics transparency, PDF reports, masking, and demo DB isolation."""
from __future__ import annotations

import sqlite3
import secrets
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))


@pytest.fixture()
def phase5_client(tmp_path, monkeypatch):
    data_dir = tmp_path / "phase5_data"
    db_path = data_dir / "veridoc_phase5.db"
    demo_lib = tmp_path / "demo_library"

    monkeypatch.setenv("VERIDOC_DATA_DIR", str(data_dir))
    monkeypatch.setenv("VERIDOC_DB_PATH", str(db_path))
    monkeypatch.setenv("VERIDOC_DEMO_MODE", "0")

    from app.config import get_settings
    get_settings.cache_clear()

    from app.modules.demo import library as demo_mod
    monkeypatch.setattr(demo_mod, "DEMO_LIBRARY_DIR", demo_lib)
    demo_mod.ensure_demo_library(demo_lib)

    from app.main import app
    from tests.conftest import bootstrap_and_login_admin

    with TestClient(app) as client:
        bootstrap_and_login_admin(client)
        yield client, demo_lib, data_dir, db_path

    get_settings.cache_clear()


def test_masking_of_sensitive_fields():
    from app.modules.reports.masking import (
        mask_date,
        mask_extracted_fields,
        mask_identifier,
        mask_person_name,
    )

    assert mask_identifier("987654321098") == "XXXX-XXXX-1098"
    assert mask_identifier("ABCDE1234F").startswith("ABC")
    assert mask_identifier("ABCDE1234F").endswith("4F")
    assert "99988" not in mask_identifier("Z9998887")
    assert mask_person_name("AARAV SHARMA") == "A***V S****A"
    assert mask_date("14/05/1992") == "**/**/1992"

    masked = mask_extracted_fields(
        {
            "passport_number_candidate": "Z9998887",
            "aadhaar_candidate": "9876 5432 1098",
            "pan_candidate": "ABCDE1234F",
            "name_candidate": "AARAV SHARMA",
            "dob_candidate": "14/05/1992",
            "pincode_candidate": "390001",
            "gender_candidate": "Male",
        }
    )
    assert "Z9998887" not in masked.values()
    assert "9876 5432 1098" not in masked.values()
    assert "ABCDE1234F" not in masked.values()
    assert "AARAV SHARMA" not in masked.values()
    assert masked["aadhaar_candidate"] == "XXXX-XXXX-1098"
    assert masked["pincode_candidate"] == "39****"


def test_synthetic_registry_match_conflict_and_not_found(phase5_client):
    client, demo_lib, *_ = phase5_client

    # 1. Consistent baseline passport -> MATCH
    r_match = client.post("/api/demo/samples/demo_consistent_baseline/run")
    assert r_match.status_code == 201
    reg_match = r_match.json()["registry_check"]
    assert reg_match["status"] == "MATCH"
    assert reg_match["record_id"] == "SYN-REG-001"
    assert "Z9998887" not in (reg_match["masked_identifier"] or "")

    # 2. Registry conflict specimen -> CONFLICT AND triggers risk prioritization with visible explanation
    r_conf = client.post("/api/demo/samples/demo_registry_conflict/run")
    assert r_conf.status_code == 201
    conf_body = r_conf.json()
    reg_conf = conf_body["registry_check"]
    assert reg_conf["status"] == "CONFLICT"
    assert reg_conf["record_id"] == "SYN-REG-003"
    assert len(reg_conf["conflicts"]) >= 1
    assert conf_body["risk_assessment"]["review_priority_score"] >= 55
    assert conf_body["risk_assessment"]["category"] in ("REVIEW REQUIRED", "HIGH REVIEW PRIORITY")
    assert any("SYNTHETIC_REGISTRY_CONFLICT" in fc for fc in conf_body["risk_assessment"]["failed_checks"])
    assert any("synthetic registry conflict" in ex.lower() for ex in conf_body["risk_assessment"]["explanations"])

    # 3. Unknown passport number (E1122334) -> NOT_FOUND, never proof of fraud, contribution remains neutral
    r_nf = client.post("/api/demo/samples/demo_inconsistent_fields/run")
    assert r_nf.status_code == 201
    reg_nf = r_nf.json()["registry_check"]
    assert reg_nf["status"] == "NOT_FOUND"
    assert "never proof of fraud" in reg_nf["disclaimer"].lower()

    # 3b. Clean passport absent from registry MUST score 0/100 (NOT_FOUND never inflates risk)
    from app.modules.risk.scorer import compute_explainable_risk
    not_found_risk = compute_explainable_risk(
        quality={"quality_rating": "good"},
        ocr={"ocr_status": "SUCCESS"},
        validation={"document_type": "passport", "findings": []},
        qr_analysis=None,
        forensics={"overall_status": "NO_STRONG_ANOMALIES", "findings": []},
        face_verification={"execution_status": "NOT_RUN", "attempted": False},
        registry_check={"status": "NOT_FOUND", "conflicts": [], "explanation": "Record missing locally."},
    )
    assert not_found_risk["review_priority_score"] == 0
    assert not_found_risk["category"] == "NO ANOMALIES DETECTED IN COMPLETED CHECKS"
    reg_sig = [c for c in not_found_risk["contributions"] if c["signal"] == "synthetic_registry"][0]
    assert reg_sig["applicable"] is False
    assert reg_sig["status"] == "NOT_FOUND"

    # 4. Registry list exposes masked identifiers only
    records = client.get("/api/registry/records").json()["records"]
    assert len(records) >= 6
    assert all("holder_name_masked" in rec for rec in records)
    assert all("Z9998887" not in rec["masked_identifier"] for rec in records)


def test_cross_document_consistency_and_unavailable_handling(phase5_client):
    client, demo_lib, *_ = phase5_client

    # Baseline Aarav Sharma passport vs Face Aarav Sharma passport -> CONSISTENT
    s1 = client.post("/api/demo/samples/demo_consistent_baseline/run").json()
    s2 = client.post("/api/demo/samples/demo_face_comparison/run").json()
    # Expired Meera Patel passport -> INCONSISTENT with Aarav Sharma
    s3 = client.post("/api/demo/samples/demo_expired_document/run").json()

    same = client.post(
        "/api/cross-document/compare",
        json={"session_a_id": s1["id"], "session_b_id": s2["id"]},
    )
    assert same.status_code == 200
    same_body = same.json()
    assert same_body["overall_status"] == "CONSISTENT"
    assert same_body["matched_count"] >= 3
    assert same_body["inconsistent_count"] == 0

    diff = client.post(
        "/api/cross-document/compare",
        json={"session_a_id": s1["id"], "session_b_id": s3["id"]},
    )
    assert diff.status_code == 200
    diff_body = diff.json()
    assert diff_body["overall_status"] == "INCONSISTENT"
    assert diff_body["inconsistent_count"] >= 2

    # Unavailable handling against poor-quality/minimal specimen
    s4_poor = client.post("/api/demo/samples/demo_poor_quality/run").json()
    unavail = client.post(
        "/api/cross-document/compare",
        json={"session_a_id": s1["id"], "session_b_id": s4_poor["id"]},
    )
    assert unavail.status_code == 200
    assert unavail.json()["unavailable_count"] >= 2

    # Same document rejected cleanly
    dup = client.post(
        "/api/cross-document/compare",
        json={"session_a_id": s1["id"], "session_b_id": s1["id"]},
    )
    assert dup.status_code == 400


def test_forensics_transparency_and_pdf_report_generation(phase5_client):
    client, demo_lib, *_ = phase5_client

    # Poor quality sample -> INCONCLUSIVE forensics + INSUFFICIENT EVIDENCE (never misclassified as high priority conflict)
    r_poor = client.post("/api/demo/samples/demo_poor_quality/run")
    assert r_poor.status_code == 201
    poor_body = r_poor.json()
    forn_poor = poor_body["forensics"]
    assert forn_poor["overall_status"] == "INCONCLUSIVE"
    assert len(forn_poor["signal_breakdown"]) == 6
    assert len(forn_poor["unavailable_or_inconclusive"]) >= 1
    assert forn_poor["compression_quality_context"]["quality_rating"] == "poor"
    assert poor_body["risk_assessment"]["category"] == "INSUFFICIENT EVIDENCE"
    assert poor_body["risk_assessment"]["review_priority_score"] < 65

    # Full face + passport specimen + human review -> PDF report export
    r_face = client.post("/api/demo/samples/demo_face_comparison/run")
    assert r_face.status_code == 201
    sid = r_face.json()["id"]
    assert r_face.json()["face_verification"]["execution_status"] == "MATCH_CANDIDATE"
    assert r_face.json()["processing_metrics"]["ocr_ms"] >= 0

    rev = client.post(
        f"/api/screenings/{sid}/review",
        json={"reviewer": "Demo Officer", "decision": "CLEARED_FOR_ACCEPTANCE", "notes": "Synthetic pass check"},
    )
    assert rev.status_code == 201

    pdf_res = client.get(f"/api/screenings/{sid}/report.pdf")
    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"] == "application/pdf"
    assert pdf_res.content.startswith(b"%PDF-1.")
    assert len(pdf_res.content) > 2500

    # Verify audit event logged & integrity valid
    audit_types = [ev["event_type"] for ev in client.get("/api/audit-events?limit=20").json()]
    assert "REPORT_EXPORTED" in audit_types
    assert client.get("/api/audit-events/verify").json()["valid"] is True


def test_demo_database_isolation_and_confirmation_guard(phase5_client, tmp_path, monkeypatch):
    client, demo_lib, data_dir, db_path = phase5_client

    # Create a "user" session first in non-demo mode (VERIDOC_DEMO_MODE=0)
    r1 = client.post("/api/demo/samples/demo_consistent_baseline/run")
    assert r1.status_code == 201
    user_sid = r1.json()["id"]

    # Demo bulk load & reset MUST be blocked (403 Forbidden) outside isolated demo mode
    r_block_load = client.post("/api/demo/load-all", json={"confirm": True})
    assert r_block_load.status_code == 403

    r_block_reset = client.post("/api/demo/reset", json={"confirm": True})
    assert r_block_reset.status_code == 403

    # Existing user record must still exist untouched
    assert client.get(f"/api/screenings/{user_sid}").status_code == 200

    # Separate isolated demo database does not affect any non-demo DB file
    iso_dir = tmp_path / "isolated_demo"
    iso_db = iso_dir / "demo_veridoc.db"
    demo_pw = secrets.token_hex(16) + "Az9!"
    monkeypatch.setenv("VERIDOC_DATA_DIR", str(iso_dir))
    monkeypatch.setenv("VERIDOC_DB_PATH", str(iso_db))
    monkeypatch.setenv("VERIDOC_DEMO_MODE", "1")
    monkeypatch.setenv("PRAMAAN_DEMO_ADMIN_PASS", demo_pw)
    from app.config import get_settings
    get_settings.cache_clear()

    from app.main import app
    from tests.conftest import login_client
    with TestClient(app) as demo_client:
        login_client(demo_client, "demo_admin", demo_pw)
        health = demo_client.get("/api/health").json()
        assert health["demo_mode"] is True
        samples = demo_client.get("/api/demo/samples").json()
        assert len(samples) == 6
        loaded = demo_client.post("/api/demo/load-all", json={"confirm": False})
        assert loaded.status_code == 200
        assert len(loaded.json()) == 6

        # Even inside demo mode, destructive reset requires explicit confirm=true
        r_demo_no_confirm = demo_client.post("/api/demo/reset", json={"confirm": False})
        assert r_demo_no_confirm.status_code == 409

        r_demo_confirm = demo_client.post("/api/demo/reset", json={"confirm": True})
        assert r_demo_confirm.status_code == 200
        assert demo_client.get("/api/screenings").json() == []

    # Non-demo DB stayed untouched (user session still present)
    with sqlite3.connect(db_path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM screening_sessions").fetchone()[0] == 1
