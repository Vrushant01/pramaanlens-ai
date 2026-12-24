"""Phase 3 automated tests: YuNet/SFace verification, live challenge, risk engine, audit hash chain, and case deletion."""
from __future__ import annotations

import hashlib
import io
import json
import sqlite3
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFilter

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))


def _make_synthetic_portrait(seed: int = 100, *, bg_rgb=(225, 228, 232)) -> np.ndarray:
    """Create a procedural synthetic face image detected reliably by YuNet (no real PII)."""
    rng = np.random.default_rng(seed)
    h, w = 320, 280
    img = np.full((h, w, 3), (bg_rgb[2], bg_rgb[1], bg_rgb[0]), dtype=np.float32)
    yy, xx = np.mgrid[0:h, 0:w]
    cx, cy = 140, 155
    dist = ((xx - cx) / 72.0) ** 2 + ((yy - cy) / 96.0) ** 2
    face_mask = dist <= 1.0
    shade = np.clip(1.0 - 0.35 * dist, 0.5, 1.0)
    base = np.array([150, 178, 215], dtype=np.float32)
    for c in range(3):
        img[..., c] = np.where(face_mask, base[c] * shade, img[..., c])
    hair = ((xx - cx) / 78.0) ** 2 + ((yy - 85) / 55.0) ** 2 <= 1.0
    img[hair & (yy < 115)] = [32, 28, 25]
    out = np.clip(img + rng.normal(0, 2.0, img.shape), 0, 255).astype(np.uint8)
    ey = cy - 22
    for s in (-1, 1):
        cv2.ellipse(out, (cx + s * 35, ey - 16), (17, 4), 0, 0, 360, (25, 22, 20), -1, cv2.LINE_AA)
        cv2.ellipse(out, (cx + s * 35, ey), (13, 8), 0, 0, 360, (245, 245, 245), -1, cv2.LINE_AA)
        cv2.circle(out, (cx + s * 35, ey), 6, (35, 30, 25), -1, cv2.LINE_AA)
        cv2.circle(out, (cx + s * 35, ey), 3, (10, 10, 10), -1, cv2.LINE_AA)
    cv2.line(out, (cx, ey + 4), (cx, cy + 16), (80, 95, 125), 4, cv2.LINE_AA)
    cv2.ellipse(out, (cx, cy + 20), (12, 5), 0, 0, 180, (70, 85, 115), 2, cv2.LINE_AA)
    cv2.ellipse(out, (cx, cy + 46), (26, 7), 0, 0, 360, (85, 95, 165), -1, cv2.LINE_AA)
    return cv2.GaussianBlur(out, (3, 3), 0.7)


def _bgr_to_jpg_bytes(bgr: np.ndarray) -> bytes:
    ok, buf = cv2.imencode(".jpg", bgr, [cv2.IMWRITE_JPEG_QUALITY, 94])
    assert ok
    return buf.tobytes()


@pytest.fixture()
def phase3_client(tmp_path, monkeypatch):
    data_dir = tmp_path / "data"
    db_path = data_dir / "phase3_test.db"
    monkeypatch.setenv("VERIDOC_DATA_DIR", str(data_dir))
    monkeypatch.setenv("VERIDOC_DB_PATH", str(db_path))

    from app.config import get_settings
    get_settings.cache_clear()

    sys.path.insert(0, str(BACKEND_DIR / "scripts"))
    import generate_synthetic_samples as gen

    samples = tmp_path / "samples"
    samples.mkdir()
    passport_path = samples / "passport_with_face.jpg"
    gen.make_synthetic_passport(passport_path)

    # Embed the procedural synthetic portrait inside the passport photo box
    face_bgr = _make_synthetic_portrait(100)
    doc_img = Image.open(passport_path).convert("RGB")
    face_pil = Image.fromarray(cv2.cvtColor(face_bgr, cv2.COLOR_BGR2RGB)).resize((220, 280))
    doc_img.paste(face_pil, (50, 130))
    doc_img.save(passport_path, format="JPEG", quality=95)

    # Comparison faces
    match_face = _make_synthetic_portrait(101, bg_rgb=(205, 215, 225))
    cv2.imwrite(str(samples / "face_match.jpg"), match_face)

    # Two-face image
    two_faces = np.hstack([face_bgr, match_face])
    cv2.imwrite(str(samples / "face_multiple.jpg"), two_faces)

    # No-face image
    no_face = np.full((300, 300, 3), 235, dtype=np.uint8)
    cv2.imwrite(str(samples / "face_none.jpg"), no_face)

    # Low-quality blurry small face
    blurry = cv2.GaussianBlur(cv2.resize(face_bgr, (140, 160)), (15, 15), 5.0)
    cv2.imwrite(str(samples / "face_low_quality.jpg"), blurry)

    # Blank document for insufficient evidence testing
    gen.make_blank_unknown(samples / "blank.png")

    from app.main import app
    from tests.conftest import bootstrap_and_login_admin

    with TestClient(app) as client:
        bootstrap_and_login_admin(client)
        yield client, samples, data_dir, db_path

    get_settings.cache_clear()


def test_model_availability_and_fail_closed_integrity(tmp_path, monkeypatch):
    from app.modules.face import verifier

    res = verifier.verify_face_models_integrity()
    assert res["available"] is True
    assert res["status"] == "VERIFIED"

    # Tampered manifest must fail closed
    bad_manifest = tmp_path / "manifest.json"
    bad_manifest.write_text(json.dumps({
        "face_detection_yunet_2023mar.onnx": {"sha256": "0" * 64},
        "face_recognition_sface_2021dec.onnx": {"sha256": "0" * 64},
    }))
    monkeypatch.setattr(verifier, "MANIFEST_PATH", bad_manifest)
    tampered = verifier.verify_face_models_integrity()
    assert tampered["available"] is False
    assert tampered["status"] == "INTEGRITY_FAILURE"


def test_face_match_and_mismatch_logic(phase3_client, monkeypatch):
    client, samples, *_ = phase3_client
    doc_bytes = (samples / "passport_with_face.jpg").read_bytes()
    match_bytes = (samples / "face_match.jpg").read_bytes()

    # 1. Real YuNet + SFace match on synthetic face pair
    res = client.post(
        "/api/screenings",
        files={
            "document": ("passport_with_face.jpg", doc_bytes, "image/jpeg"),
            "comparison_face": ("face_match.jpg", match_bytes, "image/jpeg"),
        },
        data={"doc_category_hint": "passport"},
    )
    assert res.status_code == 201
    body = res.json()
    fv = body["face_verification"]
    assert fv["execution_status"] == "MATCH_CANDIDATE"
    assert fv["similarity"] >= 0.45
    assert fv["persisted_biometrics"] is False
    assert fv["portrait_preview_data_url"] is not None

    # Transient portrait preview is NOT persisted on subsequent GET
    fetched = client.get(f"/api/screenings/{body['id']}").json()
    assert fetched["face_verification"]["portrait_preview_data_url"] is None

    # 2. Verify MISMATCH_CANDIDATE path & risk escalation floor when similarity < 0.30
    from app.modules.risk.scorer import compute_explainable_risk
    risk_mismatch = compute_explainable_risk(
        quality={"quality_rating": "good"},
        ocr={"ocr_status": "SUCCESS"},
        validation={"document_type": "passport", "findings": []},
        qr_analysis=None,
        forensics={"overall_status": "NO_STRONG_ANOMALIES", "findings": []},
        face_verification={
            "execution_status": "MISMATCH_CANDIDATE",
            "attempted": True,
            "similarity": 0.142,
            "explanation": "Simulated mismatch below 0.30",
        },
    )
    assert risk_mismatch["review_priority_score"] >= 80
    assert risk_mismatch["category"] == "HIGH REVIEW PRIORITY"


def test_face_no_face_multiple_faces_low_quality_and_missing(phase3_client):
    client, samples, *_ = phase3_client
    doc_bytes = (samples / "passport_with_face.jpg").read_bytes()

    # Missing comparison face -> NOT_RUN
    r_none_supplied = client.post(
        "/api/screenings",
        files={"document": ("passport_with_face.jpg", doc_bytes, "image/jpeg")},
        data={"doc_category_hint": "passport"},
    )
    assert r_none_supplied.status_code == 201
    assert r_none_supplied.json()["face_verification"]["execution_status"] == "NOT_RUN"
    assert any("Face Comparison" in u for u in r_none_supplied.json()["risk_assessment"]["unavailable_checks"])

    # No face in comparison photo -> NO_COMPARISON_FACE
    r_no_face = client.post(
        "/api/screenings",
        files={
            "document": ("passport_with_face.jpg", doc_bytes, "image/jpeg"),
            "comparison_face": ("face_none.jpg", (samples / "face_none.jpg").read_bytes(), "image/jpeg"),
        },
        data={"doc_category_hint": "passport"},
    )
    assert r_no_face.status_code == 201
    assert r_no_face.json()["face_verification"]["execution_status"] == "NO_COMPARISON_FACE"

    # Multiple faces in comparison photo -> MULTIPLE_COMPARISON_FACES
    r_multi = client.post(
        "/api/screenings",
        files={
            "document": ("passport_with_face.jpg", doc_bytes, "image/jpeg"),
            "comparison_face": ("face_multiple.jpg", (samples / "face_multiple.jpg").read_bytes(), "image/jpeg"),
        },
        data={"doc_category_hint": "passport"},
    )
    assert r_multi.status_code == 201
    assert r_multi.json()["face_verification"]["execution_status"] == "MULTIPLE_COMPARISON_FACES"

    # Low-quality blurry comparison photo -> INCONCLUSIVE or NO_COMPARISON_FACE
    r_blur = client.post(
        "/api/screenings",
        files={
            "document": ("passport_with_face.jpg", doc_bytes, "image/jpeg"),
            "comparison_face": ("face_low_quality.jpg", (samples / "face_low_quality.jpg").read_bytes(), "image/jpeg"),
        },
        data={"doc_category_hint": "passport"},
    )
    assert r_blur.status_code == 201
    assert r_blur.json()["face_verification"]["execution_status"] in ("INCONCLUSIVE", "NO_COMPARISON_FACE")


def test_webcam_challenge_completion_cancel_and_timeout(phase3_client):
    client, samples, *_ = phase3_client
    from app.modules.face import challenge as ch_mod

    # 1. Cancel handling
    c1 = client.post("/api/face/challenge").json()
    ev_cancel = client.post(
        "/api/face/challenge/evaluate",
        data={"challenge_id": c1["challenge_id"], "cancelled": "true"},
    ).json()
    assert ev_cancel["status"] == "CANCELLED"
    assert ev_cancel["experimental"] is True

    # 2. Timeout handling
    c2 = client.post("/api/face/challenge?timeout_seconds=5").json()
    ch_mod._active_challenges[c2["challenge_id"]]["expires_at"] = time.time() - 10
    ev_to = client.post(
        "/api/face/challenge/evaluate",
        data={"challenge_id": c2["challenge_id"], "cancelled": "false"},
        files={
            "baseline_frame": ("b.jpg", (samples / "face_match.jpg").read_bytes(), "image/jpeg"),
            "challenge_frame": ("c.jpg", (samples / "face_match.jpg").read_bytes(), "image/jpeg"),
        },
    ).json()
    assert ev_to["status"] == "TIMEOUT"

    # 3. Successful movement check (force MOVE_CLOSER and scale frame up 1.3x)
    c3 = client.post("/api/face/challenge").json()
    ch_mod._active_challenges[c3["challenge_id"]]["prompt_code"] = "MOVE_CLOSER"
    base_bgr = cv2.imread(str(samples / "face_match.jpg"))
    zoomed = cv2.resize(base_bgr, None, fx=1.35, fy=1.35)
    ev_ok = client.post(
        "/api/face/challenge/evaluate",
        data={"challenge_id": c3["challenge_id"], "cancelled": "false"},
        files={
            "baseline_frame": ("b.jpg", _bgr_to_jpg_bytes(base_bgr), "image/jpeg"),
            "challenge_frame": ("c.jpg", _bgr_to_jpg_bytes(zoomed), "image/jpeg"),
        },
    ).json()
    assert ev_ok["status"] == "PRELIMINARY_CHALLENGE_COMPLETED"
    assert ev_ok["scale_ratio"] >= 1.15


def test_incomplete_evidence_never_produces_clean_risk_pass(phase3_client):
    client, samples, *_ = phase3_client
    res = client.post(
        "/api/screenings",
        files={"document": ("blank.png", (samples / "blank.png").read_bytes(), "image/png")},
        data={"doc_category_hint": "auto"},
    )
    assert res.status_code == 201
    risk = res.json()["risk_assessment"]
    assert risk["category"] != "NO ANOMALIES DETECTED IN COMPLETED CHECKS"
    assert risk["category"] in ("INSUFFICIENT EVIDENCE", "REVIEW REQUIRED", "HIGH REVIEW PRIORITY")
    assert risk["evidence_completeness"]["ratio"] < 0.6


def test_audit_integrity_verification_and_tamper_detection(phase3_client):
    client, samples, data_dir, db_path = phase3_client
    res = client.post(
        "/api/screenings",
        files={"document": ("passport_with_face.jpg", (samples / "passport_with_face.jpg").read_bytes(), "image/jpeg")},
        data={"doc_category_hint": "passport"},
    )
    sid = res.json()["id"]

    # Record a human review
    rev = client.post(
        f"/api/screenings/{sid}/review",
        json={"reviewer": "Officer Test", "decision": "SECONDARY_REVIEW", "notes": "Verify passport visually"},
    )
    assert rev.status_code == 201

    # Chain and evidence must be valid
    verify_ok = client.get("/api/audit-events/verify").json()
    assert verify_ok["valid"] is True
    assert verify_ok["chain_valid"] is True
    assert verify_ok["evidence_mismatches"] == []

    # Simulate database tampering: alter an audit_events row directly in SQLite
    with sqlite3.connect(db_path) as conn:
        conn.execute("UPDATE audit_events SET status = 'tampered_status' WHERE id = 1")
        conn.commit()

    verify_tampered = client.get("/api/audit-events/verify").json()
    assert verify_tampered["valid"] is False
    assert verify_tampered["chain_valid"] is False
    assert verify_tampered["broken_at_event_id"] == 1


def test_case_deletion_removes_db_and_files(phase3_client):
    client, samples, data_dir, db_path = phase3_client
    res = client.post(
        "/api/screenings",
        files={"document": ("passport_with_face.jpg", (samples / "passport_with_face.jpg").read_bytes(), "image/jpeg")},
        data={"doc_category_hint": "passport"},
    )
    sid = res.json()["id"]
    assert list((data_dir / "evidence").glob(f"{sid}_*"))
    assert list((data_dir / "forensics").glob(f"{sid}_*"))

    del_res = client.delete(f"/api/screenings/{sid}")
    assert del_res.status_code == 200
    assert del_res.json()["status"] == "deleted"

    assert client.get(f"/api/screenings/{sid}").status_code == 404
    assert not list((data_dir / "evidence").glob(f"{sid}_*"))
    assert not list((data_dir / "forensics").glob(f"{sid}_*"))
    with sqlite3.connect(db_path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM screening_sessions WHERE id = ?", (sid,)).fetchone()[0] == 0
