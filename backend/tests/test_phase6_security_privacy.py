"""Phase 6 security & privacy regression tests: path traversal, headers, redaction, error sanitization, and CORS."""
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
def phase6_client(tmp_path, monkeypatch):
    data_dir = tmp_path / "phase6_data"
    db_path = data_dir / "veridoc_phase6.db"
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


def test_security_headers_and_cors_policy(phase6_client):
    client, *_ = phase6_client
    res = client.get("/api/health", headers={"Origin": "https://untrusted.example.com"})
    assert res.status_code == 200
    assert res.headers.get("x-content-type-options") == "nosniff"
    assert res.headers.get("x-frame-options") == "DENY"
    assert res.headers.get("referrer-policy") == "no-referrer"
    assert res.headers.get("cache-control") == "no-store"
    assert res.headers.get("access-control-allow-origin") != "https://untrusted.example.com"
    assert res.headers.get("access-control-allow-origin") != "*"


def test_path_traversal_and_storage_boundary_protection(phase6_client, tmp_path):
    client, demo_lib, data_dir, db_path = phase6_client

    # Malformed / traversal session identifiers rejected cleanly
    for bad_id in ("..%2F..%2Fetc%2Fpasswd", "bad;id", "SCN$123"):
        r = client.get(f"/api/screenings/{bad_id}")
        assert r.status_code in (400, 404)

    # Create valid screening, then simulate a tampered DB path pointing outside managed EVIDENCE_DIR
    created = client.post("/api/demo/samples/demo_consistent_baseline/run").json()
    sid = created["id"]
    outside_file = tmp_path / "secret_outside.txt"
    outside_file.write_text("TOP_SECRET_DO_NOT_SERVE", encoding="utf-8")

    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "UPDATE screening_sessions SET evidence_path = ? WHERE id = ?",
            (str(outside_file), sid),
        )
        conn.commit()

    img_res = client.get(f"/api/screenings/{sid}/image")
    assert img_res.status_code == 403
    assert "TOP_SECRET_DO_NOT_SERVE" not in img_res.text

    del_res = client.delete(f"/api/screenings/{sid}")
    assert del_res.status_code == 403
    assert outside_file.exists()


def test_privacy_review_note_redaction_and_default_pdf_redacted_thumbnail(phase6_client):
    client, demo_lib, data_dir, db_path = phase6_client
    from app.modules.reports.masking import redact_inline_identifiers

    scrubbed = redact_inline_identifiers(
        "Officer noted PAN ABCDE1234F, Aadhaar 9876 5432 1098, Passport Z9998887 on 14/05/1992."
    )
    assert "ABCDE1234F" not in scrubbed
    assert "9876 5432 1098" not in scrubbed
    assert "Z9998887" not in scrubbed
    assert "14/05/1992" not in scrubbed

    created = client.post("/api/demo/samples/demo_consistent_baseline/run").json()
    sid = created["id"]
    expected_sha = created["sha256_hash"]

    # Record review with accidental inline sensitive patterns
    rev = client.post(
        f"/api/screenings/{sid}/review",
        json={
            "reviewer": "Auditor Z9998887",
            "decision": "SECONDARY_REVIEW",
            "notes": "Cross-check ABCDE1234F and 9876 5432 1098 manually",
        },
    )
    assert rev.status_code == 201

    # Verify audit event scrubbed inline IDs and did not retain unredacted note text
    events = client.get(f"/api/audit-events?session_id={sid}&limit=20").json()
    review_ev = [e for e in events if e["event_type"] == "HUMAN_REVIEW_RECORDED"][0]
    assert "ABCDE1234F" not in str(review_ev)
    assert "9876 5432 1098" not in str(review_ev)
    assert "Z9998887" not in review_ev["actor"]

    # Default PDF export uses redacted thumbnail without altering raw disk evidence
    pdf_res = client.get(f"/api/screenings/{sid}/report.pdf")
    assert pdf_res.status_code == 200
    assert pdf_res.content.startswith(b"%PDF-1.")

    ev_path = list((data_dir / "evidence").glob(f"{sid}_*"))[0]
    assert hashlib.sha256(ev_path.read_bytes()).hexdigest() == expected_sha
    assert client.get(f"/api/screenings/{sid}/verify-evidence").json()["valid"] is True


def test_sanitized_internal_error_response(phase6_client, monkeypatch):
    client, *_ = phase6_client
    from app.modules.cases import service as case_svc

    def _boom(*_args, **_kwargs):
        raise RuntimeError(r"C:\Secret\Internal\Path\boom_stack_detail")

    monkeypatch.setattr(case_svc, "extract_document_metadata", _boom)
    res = client.post("/api/demo/samples/demo_consistent_baseline/run")
    assert res.status_code == 500
    assert r"C:\Secret\Internal\Path" not in res.text
    assert "boom_stack_detail" not in res.text


def test_consistent_passport_zero_false_copy_move_and_true_clone_detection(phase6_client):
    import cv2
    from app.modules.forensics.analyzer import _detect_copy_move

    client, demo_lib, *_ = phase6_client

    # 1. Clean consistent synthetic passport must not false-positive on aligned form text
    res = client.post("/api/demo/samples/demo_consistent_baseline/run")
    assert res.status_code == 201
    body = res.json()
    assert body["forensics"]["copy_move"]["status"] == "PASS"
    assert body["forensics"]["overall_status"] == "NO_STRONG_ANOMALIES"
    assert body["risk_assessment"]["review_priority_score"] == 0
    assert body["risk_assessment"]["category"] == "NO ANOMALIES DETECTED IN COMPLETED CHECKS"

    # 2. Genuine cloned patch (portrait box copied horizontally & JPEG recompressed) MUST be caught
    clean = cv2.imread(str(demo_lib / "demo_01_consistent_passport.jpg"), cv2.IMREAD_GRAYSCALE)
    cloned = clean.copy()
    cloned[125:420, 760:990] = cloned[125:420, 45:275]
    ok, enc = cv2.imencode(".jpg", cloned, [cv2.IMWRITE_JPEG_QUALITY, 90])
    assert ok
    cm_res = _detect_copy_move(cv2.imdecode(enc, cv2.IMREAD_GRAYSCALE), "good")
    assert cm_res["status"] == "ANOMALY"
    assert cm_res.get("patch_correlation", 0.0) >= 0.88
