"""Phase 18 unit tests for OCR label-word guard, single-query session metadata, and PDF integrity scope."""
from __future__ import annotations

import hashlib
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import get_settings
from app.modules.audit.logger import verify_audit_and_evidence_integrity
from app.modules.ocr.extractor import extract_structured_fields
from tests.conftest import bootstrap_and_login_admin


def test_extractor_skips_standalone_label_words_before_name():
    raw = "PERMANENT ACCOUNT NUMBER\nHOLDER NAME\nName: AARAV SHARMA\nDate of Birth: 14/05/1992\nPAN: ABCDE1234F"
    fields = extract_structured_fields(raw, raw.splitlines())
    assert fields["name_candidate"] == "AARAV SHARMA"
    assert fields["pan_candidate"] == "ABCDE1234F"
    assert fields["dob_candidate"] == "14/05/1992"


def test_single_session_integrity_check_and_fast_login(tmp_path, monkeypatch):
    data_dir = tmp_path / "p18_data"
    db_path = data_dir / "p18.db"
    monkeypatch.setenv("PRAMAAN_STORAGE_BACKEND", "sqlite")
    monkeypatch.setenv("VERIDOC_DATA_DIR", str(data_dir))
    monkeypatch.setenv("VERIDOC_DB_PATH", str(db_path))
    monkeypatch.setenv("VERIDOC_DEMO_MODE", "0")
    monkeypatch.setenv("VERIDOC_ALLOW_WEB_BOOTSTRAP", "1")
    get_settings.cache_clear()

    from app.main import app

    sample_path = Path(__file__).resolve().parents[2] / "sample_data" / "synthetic_passport_specimen.jpg"
    with TestClient(app) as client:
        bootstrap_and_login_admin(client)
        r = client.post(
            "/api/screenings",
            data={"doc_category_hint": "passport"},
            files={"document": (sample_path.name, sample_path.read_bytes(), "image/jpeg")},
        )
        assert r.status_code == 201, r.text
        sid = r.json()["id"]

        # Verify chain-only check (check_evidence=False)
        r_chain = client.get("/api/audit-events/verify?check_evidence=false")
        assert r_chain.status_code == 200
        assert r_chain.json()["valid"] is True
        assert r_chain.json()["evidence_files_checked"] == 0

        # Verify single-session preloaded evidence check matches full check
        raw_bytes = sample_path.read_bytes()
        single = verify_audit_and_evidence_integrity(
            check_evidence=True,
            single_session_id=sid,
            preloaded_evidence_bytes=raw_bytes,
        )
        assert single["valid"] is True
        assert single["evidence_files_checked"] == 1

        # Corrupted preloaded bytes must fail closed
        bad_single = verify_audit_and_evidence_integrity(
            check_evidence=True,
            single_session_id=sid,
            preloaded_evidence_bytes=b"tampered",
        )
        assert bad_single["valid"] is False
        assert len(bad_single["evidence_mismatches"]) == 1

        # PDF download still succeeds
        pdf = client.get(f"/api/screenings/{sid}/report.pdf")
        assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF-1.")

    get_settings.cache_clear()
