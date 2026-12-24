"""Phase 10A Independent Audit Hotfix regression tests."""
from __future__ import annotations

import io
import json
import base64
import re
import secrets
import sys
import zlib
from pathlib import Path

import numpy as np
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))


def _pdf_text(pdf_bytes: bytes) -> str:
    """Extract readable PDF string literals from ReportLab ASCII85/Flate or plain streams using stdlib."""
    chunks: list[str] = [pdf_bytes.decode("latin-1", errors="ignore")]
    for match in re.finditer(rb"stream\r?\n(.*?)\r?\n?endstream", pdf_bytes, flags=re.DOTALL):
        raw_stream = match.group(1).strip()
        decoded = raw_stream
        if raw_stream.endswith(b"~>"):
            try:
                decoded = base64.a85decode(raw_stream[:-2], adobe=False, ignorechars=b" \t\n\r\v")
            except Exception:
                decoded = raw_stream
        try:
            decompressed = zlib.decompress(decoded)
            chunks.append(decompressed.decode("latin-1", errors="ignore"))
        except zlib.error:
            chunks.append(decoded.decode("latin-1", errors="ignore"))
    joined = "\n".join(chunks)
    literals = re.findall(r"\(([^()\\]*(?:\\.[^()\\]*)*)\)", joined)
    return " ".join(literals) + "\n" + joined


def _png_bytes(width: int = 120, height: int = 80, color: tuple[int, int, int] = (240, 244, 248)) -> bytes:
    im = Image.new("RGB", (width, height), color)
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture()
def isolated_app(tmp_path, monkeypatch):
    data_dir = tmp_path / "p10a_data"
    db_path = data_dir / "veridoc_p10a.db"
    monkeypatch.setenv("VERIDOC_DATA_DIR", str(data_dir))
    monkeypatch.setenv("VERIDOC_DB_PATH", str(db_path))
    monkeypatch.setenv("VERIDOC_DEMO_MODE", "0")
    monkeypatch.setenv("VERIDOC_ALLOW_WEB_BOOTSTRAP", "1")
    from app.config import get_settings

    get_settings.cache_clear()
    from app.main import app
    from tests.conftest import bootstrap_and_login_admin

    with TestClient(app) as client:
        bootstrap_and_login_admin(client)
        yield client, tmp_path, data_dir

    get_settings.cache_clear()


# --- 1. Risk Category Consistency on Validation WARN Findings ---


def test_risk_validation_warn_never_marked_no_anomalies():
    from app.modules.risk.scorer import compute_explainable_risk

    res = compute_explainable_risk(
        quality={"quality_rating": "good"},
        ocr={"ocr_status": "SUCCESS"},
        validation={
            "document_type": "permit",
            "mrz_detected": False,
            "findings": [
                {
                    "rule_name": "REQUIRED_FIELD_PERMIT_NUMBER",
                    "status": "PASS",
                    "severity": "info",
                    "explanation": "Extracted permit_number.",
                },
                {
                    "rule_name": "EXPIRY_DATE_CHECK",
                    "status": "WARN",
                    "severity": "warning",
                    "explanation": "Expiry date could not be established from permit OCR text.",
                },
            ],
        },
        qr_analysis={"status": "NOT_APPLICABLE", "codes_detected": 0},
        forensics={"overall_status": "NO_STRONG_ANOMALIES", "findings": []},
        face_verification={"execution_status": "NOT_RUN", "attempted": False},
        registry_check={"status": "NOT_FOUND"},
    )
    assert res["review_priority_score"] < 30
    assert res["category"] == "REVIEW REQUIRED"
    assert res["category"] != "NO ANOMALIES DETECTED IN COMPLETED CHECKS"
    assert res["evidence_completeness"]["warning_count"] == 1
    assert any("EXPIRY_DATE_CHECK" in w for w in res["evidence_completeness"]["warnings"])
    assert any("EXPIRY_DATE_CHECK" in u for u in res["unavailable_checks"])
    assert "warning" in res["recommended_action"].lower()
    # Optional checks remain non-fraudulent
    assert not any("NOT_FOUND" in f for f in res["failed_checks"])


# --- 2. PDF Privacy Hardening (Notes, Portraits, Heatmaps, Caveats) ---


def test_pdf_redacted_privacy_hides_notes_scrubs_portraits_and_heatmaps(isolated_app):
    client, tmp_path, _ = isolated_app
    from app.modules.reports.pdf_generator import _image_flowable, build_screening_pdf_bytes

    # Synthetic card with high-contrast face/text rectangles saved to disk
    card_path = tmp_path / "synthetic_card.jpg"
    img = Image.new("RGB", (600, 380), (242, 245, 249))
    draw = ImageDraw.Draw(img)
    draw.rectangle([(30, 80), (170, 260)], fill=(195, 130, 95))  # simulated portrait ROI
    draw.rectangle([(210, 120), (540, 165)], fill=(20, 30, 45))  # simulated text line missed by OCR
    img.save(card_path, format="JPEG", quality=92)
    raw_sha = card_path.read_bytes()

    heatmap_path = tmp_path / "synthetic_heatmap.png"
    img.save(heatmap_path, format="PNG")

    session_dict = {
        "id": "SCN-PRIVACYTEST1",
        "created_at": "2026-06-01T10:00:00+00:00",
        "sha256_hash": "a" * 64,
        "classification": {"final_type": "permit", "classification_source": "manual"},
        "ocr": {
            "blocks": [],
            "structured_fields": {
                "name_candidate": "Aaravender Krishnamurthy",
                "permit_number": "IND-PERMIT-2026-8899",
            },
        },
        "validation": {
            "findings": [
                {
                    "rule_name": "REQUIRED_FIELD_PERMIT_NUMBER",
                    "status": "PASS",
                    "explanation": "Matched permit='IND-PERMIT-2026-8899' held by Aaravender Krishnamurthy.",
                }
            ]
        },
        "forensics": {"overall_status": "NO_STRONG_ANOMALIES", "ela_status": "PASS", "heatmap_kind": "ela_overlay"},
        "face_verification": {
            "execution_status": "NOT_RUN",
            "document_face_quality": {"bbox": [30, 80, 140, 180]},
            "explanation": "Face detected for Aaravender Krishnamurthy.",
        },
        "registry_check": {"status": "NOT_FOUND", "explanation": "No entry for IND-PERMIT-2026-8899."},
        "risk_assessment": {
            "review_priority_score": 4,
            "category": "REVIEW REQUIRED",
            "evidence_completeness": {"completed_signals": 3, "total_signals": 7, "label": "3/7 signals", "warnings": []},
            "contributions": [],
            "failed_checks": [],
            "unavailable_checks": [],
            "explanations": ["Validation warning for IND-PERMIT-2026-8899."],
            "recommended_action": "Manual officer confirmation.",
        },
        "human_reviews": [
            {
                "id": 1,
                "reviewer": "officer.patel@example.org",
                "decision": "SECONDARY_REVIEW",
                "notes": "Confirmed address Block 42 Vadodara phone +91 9876543210 for Aaravender.",
                "created_at": "2026-06-01T10:05:00+00:00",
            }
        ],
    }

    redacted_pdf = build_screening_pdf_bytes(
        session=session_dict,
        integrity={"valid": True, "total_audit_events": 1, "storage_type": "local_sqlite_hash_chain"},
        evidence_path=card_path,
        heatmap_path=heatmap_path,
        redacted=True,
    )
    txt_red = _pdf_text(redacted_pdf)
    assert "Block 42 Vadodara" not in txt_red
    assert "9876543210" not in txt_red
    assert "officer.patel@example.org" not in txt_red
    assert "Aaravender" not in txt_red
    assert "IND-PERMIT-2026-8899" not in txt_red
    assert "withheld in redacted export" in txt_red.lower()
    assert "never guarantees complete pii removal" in txt_red.lower()

    # Verify raw evidence file on disk was NOT touched
    assert card_path.read_bytes() == raw_sha

    # Verify portrait ROI in rendered redacted flowable & masked PIL buffer is dark-masked (16, 24, 40)
    from app.modules.reports.pdf_generator import _build_masked_pil

    fl_ev = _image_flowable(
        card_path,
        240,
        150,
        redact_blocks=[],
        redact_portrait_bbox=[30, 80, 140, 180],
        is_heatmap=False,
        apply_redaction=True,
    )
    assert fl_ev is not None
    fl_hm = _image_flowable(
        heatmap_path,
        240,
        150,
        redact_blocks=[],
        redact_portrait_bbox=[30, 80, 140, 180],
        is_heatmap=True,
        apply_redaction=True,
    )
    assert fl_hm is not None
    hm_img = _build_masked_pil(
        heatmap_path,
        redact_blocks=[],
        redact_portrait_bbox=[30, 80, 140, 180],
        is_heatmap=True,
        apply_redaction=True,
    )
    assert hm_img is not None
    assert hm_img.getpixel((100, 170)) == (16, 24, 40)

    # Explicit unredacted export retains officer notes for authorized internal audit
    full_pdf = build_screening_pdf_bytes(
        session=session_dict,
        integrity={"valid": True, "total_audit_events": 1},
        evidence_path=card_path,
        heatmap_path=heatmap_path,
        redacted=False,
    )
    assert "Block 42 Vadodara" in _pdf_text(full_pdf)


# --- 3. Web Bootstrap Disable Option + .env Loading ---


def test_web_bootstrap_can_be_disabled_and_cli_provision_works(tmp_path, monkeypatch):
    admin_pw = secrets.token_hex(16) + "Az9!"
    data_dir = tmp_path / "no_web_bs"
    db_path = data_dir / "veridoc_nows.db"
    monkeypatch.setenv("VERIDOC_DATA_DIR", str(data_dir))
    monkeypatch.setenv("VERIDOC_DB_PATH", str(db_path))
    monkeypatch.setenv("VERIDOC_DEMO_MODE", "0")
    monkeypatch.setenv("VERIDOC_ALLOW_WEB_BOOTSTRAP", "0")

    from app.config import get_settings

    get_settings.cache_clear()
    from app.main import app
    from app.modules.auth.service import bootstrap_first_admin

    with TestClient(app) as client:
        st = client.get("/api/auth/bootstrap-status").json()
        assert st["bootstrap_required"] is False
        assert st["web_bootstrap_enabled"] is False
        assert st["cli_bootstrap_required"] is True

        blocked = client.post(
            "/api/auth/bootstrap",
            json={"username": "admin", "full_name": "Admin", "password": admin_pw},
        )
        assert blocked.status_code == 403
        assert "VERIDOC_ALLOW_WEB_BOOTSTRAP=0" in blocked.json()["detail"]

        # Trusted CLI/non-web provisioning path succeeds
        created = bootstrap_first_admin("cliadmin", "CLI Admin", admin_pw, from_web=False)
        assert created["username"] == "cliadmin"

    get_settings.cache_clear()


# --- 4. Bounded Upload Stream & Challenge Frame Validation ---


@pytest.mark.anyio
async def test_bounded_upload_reader_aborts_before_oversized_ram_read(tmp_path, monkeypatch):
    from app.config import get_settings
    from app.database import init_db
    from app.modules.cases.service import read_upload_bounded

    data_dir = tmp_path / "bounded_data"
    monkeypatch.setenv("VERIDOC_DATA_DIR", str(data_dir))
    monkeypatch.setenv("VERIDOC_DB_PATH", str(data_dir / "bounded.db"))
    get_settings.cache_clear()
    init_db()

    class _CountingUpload:
        filename = "oversized.png"

        def __init__(self, chunk_size: int = 1024, max_chunks: int = 100):
            self.chunk_size = chunk_size
            self.max_chunks = max_chunks
            self.reads = 0

        async def read(self, size: int = -1) -> bytes:
            if self.reads >= self.max_chunks:
                return b""
            self.reads += 1
            return b"A" * (self.chunk_size if size < 0 else min(size, self.chunk_size))

    try:
        fake = _CountingUpload(chunk_size=1024, max_chunks=200)
        with pytest.raises(HTTPException) as exc:
            await read_upload_bounded(fake, field_label="test", max_bytes=4096, chunk_size=1024)
        assert exc.value.status_code == 413
        # Aborted immediately on chunk #5 (5120 > 4096) instead of reading all 200 chunks
        assert fake.reads == 5
    finally:
        get_settings.cache_clear()


def test_challenge_evaluate_validates_image_type_and_size(isolated_app, monkeypatch):
    client, *_ = isolated_app
    c = client.post("/api/face/challenge").json()
    cid = c["challenge_id"]

    # Non-image payload rejected with 415/400 instead of silently falling through to OpenCV
    bad = client.post(
        "/api/face/challenge/evaluate",
        data={"challenge_id": cid, "cancelled": "false"},
        files={
            "baseline_frame": ("note.txt", b"not-an-image-payload", "text/plain"),
            "challenge_frame": ("ok.png", _png_bytes(), "image/png"),
        },
    )
    assert bad.status_code == 415

    # Corrupt PNG bytes rejected with 400
    corrupt = client.post(
        "/api/face/challenge/evaluate",
        data={"challenge_id": cid, "cancelled": "false"},
        files={
            "baseline_frame": ("bad.png", b"\x89PNG\r\n\x1a\ncorrupt-payload", "image/png"),
        },
    )
    assert corrupt.status_code == 400


# --- 5. Server-Side must_change_password Enforcement ---


def test_must_change_password_enforced_server_side(isolated_app):
    initial_pw = secrets.token_hex(16) + "Az9!"
    temporary_pw = secrets.token_hex(16) + "Az9!"
    updated_pw = secrets.token_hex(16) + "Az9!"
    admin_client, *_ = isolated_app
    admin_csrf = admin_client.headers["X-CSRF-Token"]

    u = admin_client.post(
        "/api/admin/users",
        json={
            "username": "reset_officer",
            "full_name": "Reset Officer",
            "role": "screening_officer",
            "password": initial_pw,
        },
    )
    assert u.status_code == 201
    uid = u.json()["id"]

    # Admin triggers forced password reset
    rp = admin_client.post(
        f"/api/admin/users/{uid}/reset-password",
        json={"temporary_password": temporary_pw},
    )
    assert rp.status_code == 200
    assert rp.json()["must_change_password"] is True

    # Log in as the officer in a separate client
    from app.main import app

    with TestClient(app) as officer_client:
        login = officer_client.post(
            "/api/auth/login",
            json={"username": "reset_officer", "password": temporary_pw},
        )
        assert login.status_code == 200
        assert login.json()["user"]["must_change_password"] is True
        officer_csrf = login.json()["csrf_token"]
        officer_client.headers.update({"X-CSRF-Token": officer_csrf})

        # Allowed endpoints: /api/auth/me and /api/health
        assert officer_client.get("/api/auth/me").status_code == 200
        assert officer_client.get("/api/health").status_code == 200

        # Blocked workspace endpoints until password is changed
        blocked_list = officer_client.get("/api/screenings")
        assert blocked_list.status_code == 403
        assert "Password change required" in blocked_list.json()["detail"]

        blocked_upload = officer_client.post(
            "/api/screenings",
            files={"document": ("test.png", _png_bytes(), "image/png")},
            data={"doc_category_hint": "auto"},
        )
        assert blocked_upload.status_code == 403

        # Change password clears restriction immediately
        chg = officer_client.post(
            "/api/auth/change-password",
            json={"current_password": temporary_pw, "new_password": updated_pw},
        )
        assert chg.status_code == 200
        assert officer_client.get("/api/auth/me").json()["must_change_password"] is False
        assert officer_client.get("/api/screenings").status_code == 200

    # Restore csrf header sanity check
    assert admin_csrf


# --- 6. OCR Self-Comparison Bug Fix ---


def test_ocr_enhanced_retry_compares_against_original_blocks(monkeypatch):
    from app.modules.ocr import engine as ocr_mod

    dummy_img = np.full((60, 180, 3), 240, dtype=np.uint8)
    box = [[0.0, 0.0], [40.0, 0.0], [40.0, 12.0], [0.0, 12.0]]

    # Case A: Equal block count (1 == 1) and higher confidence (0.48 > 0.40) -> MUST select enhanced
    calls_a = iter(
        [
            ([[box, "ORIG", 0.40]], None),
            ([[box, "ENHANCED", 0.48]], None),
        ]
    )
    monkeypatch.setattr(ocr_mod, "_get_ocr_engine", lambda: (lambda _img: next(calls_a)))
    res_a = ocr_mod.run_ocr_extraction(dummy_img)
    assert res_a.raw_text == "ENHANCED"
    assert res_a.mean_confidence == pytest.approx(0.48, abs=1e-4)

    # Case B: Enhanced drops a block (1 < 2) with tiny conf bump (0.43 vs 0.41, <= +0.05) -> MUST keep original
    calls_b = iter(
        [
            ([[box, "LINE1", 0.41], [box, "LINE2", 0.41]], None),
            ([[box, "ONLY1", 0.43]], None),
        ]
    )
    monkeypatch.setattr(ocr_mod, "_get_ocr_engine", lambda: (lambda _img: next(calls_b)))
    res_b = ocr_mod.run_ocr_extraction(dummy_img)
    assert len(res_b.blocks) == 2
    assert res_b.line_count == 2
    assert "LINE1" in res_b.raw_text and "LINE2" in res_b.raw_text


# --- 7. Reproducibility Scripts Present & Portable ---


def test_reproducibility_scripts_present_and_configurable():
    eval_script = BACKEND_DIR / "scripts" / "eval_phase9c.py"
    pw_script = BACKEND_DIR / "scripts" / "playwright_e2e_qa.py"
    assert eval_script.is_file()
    assert pw_script.is_file()
    pw_src = pw_script.read_text(encoding="utf-8")
    assert "PRAMAAN_PLAYWRIGHT_BROWSER_PATH" in pw_src
    assert 'r"e:\\study\\' not in eval_script.read_text(encoding="utf-8").lower()
