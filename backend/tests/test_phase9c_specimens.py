"""Phase 9C tests: Realistic document specimens, photorealistic portraits, multi-type demo suite, and mismatch/cross-doc coverage."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))


@pytest.fixture()
def phase9c_client(tmp_path, monkeypatch):
    data_dir = tmp_path / "phase9c_data"
    db_path = data_dir / "veridoc_phase9c.db"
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
        yield client, demo_lib

    get_settings.cache_clear()


def test_extended_specimens_cover_all_categories_and_preserve_core_api(phase9c_client):
    client, demo_lib = phase9c_client

    # Default /api/demo/samples stays backwards-compatible (6 core scenarios)
    core = client.get("/api/demo/samples").json()
    assert len(core) == 6

    # Extended Phase 9C specimen suite covers all 5 document categories & original/altered distinction
    extended = client.get("/api/demo/samples?include_extended=true").json()
    assert len(extended) == 12
    categories = {item["category"] for item in extended}
    assert {"passport", "visa", "aadhaar", "driving_license", "permit"} <= categories
    assert any(item.get("specimen_kind") == "altered" for item in extended)
    assert any(item.get("specimen_kind") == "original" for item in extended)

    # Confirm thumbnails and assets resolve cleanly
    for item in extended:
        img_res = client.get(item["image_url"])
        assert img_res.status_code == 200
        assert len(img_res.content) > 1000


def test_realistic_specimens_aadhaar_permit_and_face_mismatch(phase9c_client):
    client, _ = phase9c_client

    # National ID (Aadhaar) with QR & realistic portrait
    r_nid = client.post("/api/demo/samples/specimen_aadhaar_valid/run")
    assert r_nid.status_code == 201
    b_nid = r_nid.json()
    assert b_nid["classification"]["final_type"] == "aadhaar"
    assert b_nid["qr_analysis"]["status"] == "MATCH"
    assert b_nid["registry_check"]["status"] == "MATCH"
    assert b_nid["risk_assessment"]["review_priority_score"] == 0

    # Entry Permit with stamp anomaly & cross-document mismatch vs Aarav Sharma baseline
    r_base = client.post("/api/demo/samples/demo_consistent_baseline/run")
    assert r_base.status_code == 201
    r_perm = client.post("/api/demo/samples/specimen_permit_stamp_anomaly/run")
    assert r_perm.status_code == 201
    b_perm = r_perm.json()
    assert b_perm["classification"]["final_type"] == "permit"
    assert b_perm["forensics"]["stamp_analysis"]["status"] == "PRELIMINARY_REGION_FOUND"

    cd = client.post(
        "/api/cross-document/compare",
        json={"session_a_id": r_base.json()["id"], "session_b_id": b_perm["id"]},
    )
    assert cd.status_code == 200
    assert cd.json()["overall_status"] == "INCONSISTENT"

    # Realistic Mismatched Face Comparison (Meera vs Marcus -> MISMATCH_CANDIDATE)
    r_mis = client.post("/api/demo/samples/specimen_face_mismatch/run")
    assert r_mis.status_code == 201
    b_mis = r_mis.json()
    assert b_mis["face_verification"]["execution_status"] == "MISMATCH_CANDIDATE"
    assert b_mis["face_verification"]["similarity"] < 0.30
    assert b_mis["risk_assessment"]["review_priority_score"] >= 65
    assert b_mis["risk_assessment"]["category"] == "HIGH REVIEW PRIORITY"
