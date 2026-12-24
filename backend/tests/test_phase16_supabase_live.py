"""Phase 16 real live Supabase PostgreSQL & private Storage integration tests.

Skipped automatically during standard local SQLite test runs.
Runs end-to-end against live Supabase when PRAMAAN_STORAGE_BACKEND=supabase is configured.
"""
from __future__ import annotations

import os
import secrets
import sys
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

if sys.platform == "win32":
    os.environ.setdefault("OPENCV_OPENCL_RUNTIME", "disabled")

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.database import count_users, fetch_session_row, init_db, record_audit_event
from app.modules.audit.logger import verify_audit_and_evidence_integrity
from app.modules.cross_document.comparator import compare_two_documents
from app.modules.demo.library import ALL_SCENARIOS
from app.storage import supabase_adapter

_LIVE_ENABLED = os.getenv("PRAMAAN_STORAGE_BACKEND", "").strip().lower() == "supabase"
pytestmark = pytest.mark.skipif(
    not _LIVE_ENABLED,
    reason="Live Supabase integration tests require PRAMAAN_STORAGE_BACKEND=supabase and configured server env vars.",
)


def _login(client: TestClient, username: str, password: str) -> dict:
    res = client.post("/api/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    body = res.json()
    client.headers["X-CSRF-Token"] = body["csrf_token"]
    return body


def test_live_supabase_end_to_end_security_ai_and_persistence(monkeypatch):
    get_settings.cache_clear()
    s = get_settings()
    s.validate_supabase_config()
    assert s.STORAGE_BACKEND == "supabase"

    # 1. Verify project identity safety & RLS + private buckets
    safety = supabase_adapter.inspect_target_project_safety()
    assert safety["safe_for_pramaanlens"], f"Foreign tables detected: {safety['foreign_tables']}"
    init_db()

    created_case_ids: list[str] = []
    temp_usernames: list[str] = []

    admin_pw = f"P16Admin-{secrets.token_urlsafe(8)}9!"
    off_a_pw = f"P16OffA-{secrets.token_urlsafe(8)}9!"
    off_b_pw = f"P16OffB-{secrets.token_urlsafe(8)}9!"
    rev_pw = f"P16Rev-{secrets.token_urlsafe(8)}9!"

    with TestClient(app := __import__("app.main", fromlist=["app"]).app) as client:
        # Health endpoint never leaks credentials
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["storage_backend"] == "supabase"
        assert s.SUPABASE_SERVICE_ROLE_KEY not in health.text
        assert s.SUPABASE_DB_URL not in health.text

        # Unauthenticated rejection
        assert client.get("/api/screenings").status_code == 401
        assert client.get("/api/audit-events/verify").status_code == 401

        # Bootstrap or use temporary admin if users already exist
        if count_users() == 0:
            admin_user = f"p16_admin_{secrets.token_hex(3)}"
            temp_usernames.append(admin_user)
            b_res = client.post(
                "/api/auth/bootstrap",
                json={"username": admin_user, "full_name": "Phase16 Admin", "password": admin_pw},
            )
            assert b_res.status_code == 201, b_res.text
        else:
            # Create a temporary admin directly via adapter for isolated live testing
            import uuid
            from app.modules.auth.passwords import hash_password

            admin_user = f"p16_admin_{secrets.token_hex(3)}"
            temp_usernames.append(admin_user)
            supabase_adapter.create_user_row(
                user_id=f"USR-{uuid.uuid4().hex[:10].upper()}",
                username=admin_user,
                full_name="Phase16 Temp Admin",
                role="administrator",
                password_hash=hash_password(admin_pw),
                is_active=True,
            )

        _login(client, admin_user, admin_pw)

        # Provision Officer A, Officer B, Reviewer
        off_a = f"p16_offa_{secrets.token_hex(3)}"
        off_b = f"p16_offb_{secrets.token_hex(3)}"
        rev_u = f"p16_rev_{secrets.token_hex(3)}"
        temp_usernames.extend([off_a, off_b, rev_u])

        for uname, fname, role, pw in (
            (off_a, "Officer Alpha", "screening_officer", off_a_pw),
            (off_b, "Officer Beta", "screening_officer", off_b_pw),
            (rev_u, "Reviewer One", "reviewer", rev_pw),
        ):
            r = client.post(
                "/api/admin/users",
                json={"username": uname, "full_name": fname, "role": role, "password": pw, "is_active": True},
            )
            assert r.status_code == 201, r.text

        # Run all 12 fictional specimen scenarios as Admin
        specimen_sessions: dict[str, str] = {}
        for spec in ALL_SCENARIOS:
            r = client.post(f"/api/demo/samples/{spec['id']}/run")
            assert r.status_code == 201, f"{spec['id']}: {r.text}"
            body = r.json()
            sid = body["id"]
            specimen_sessions[spec["id"]] = sid
            created_case_ids.append(sid)

        # Verify evidence & heatmap stored in private Supabase Storage (supabase:// URI)
        sample_sid = specimen_sessions["demo_consistent_baseline"]
        bundle = fetch_session_row(sample_sid)
        assert bundle is not None
        ev_uri = bundle["session"]["evidence_path"]
        hm_uri = bundle["forensics"]["heatmap_path"]
        assert ev_uri.startswith(f"supabase://{s.SUPABASE_EVIDENCE_BUCKET}/")
        assert hm_uri.startswith(f"supabase://{s.SUPABASE_FORENSICS_BUCKET}/")

        # Verify direct public Supabase Storage URL is denied
        _, ev_key = ev_uri.replace("supabase://", "").split("/", 1)
        public_url = f"{s.SUPABASE_URL}/storage/v1/object/public/{s.SUPABASE_EVIDENCE_BUCKET}/{urllib.parse.quote(ev_key, safe='/')}"
        with httpx.Client(timeout=15.0) as raw_http:
            pub_res = raw_http.get(public_url)
            assert pub_res.status_code in (400, 401, 403, 404), f"Public storage access unexpectedly succeeded: {pub_res.status_code}"

        # Authenticated evidence, heatmap & PDF download
        img_res = client.get(f"/api/screenings/{sample_sid}/image")
        assert img_res.status_code == 200 and len(img_res.content) > 1000
        hm_res = client.get(f"/api/screenings/{sample_sid}/forensics-heatmap")
        assert hm_res.status_code == 200 and hm_res.content.startswith(b"\x89PNG")
        pdf_res = client.get(f"/api/screenings/{sample_sid}/report.pdf")
        assert pdf_res.status_code == 200 and pdf_res.content.startswith(b"%PDF-1.")

        # Verify both Cross-Document comparisons
        cd_match = client.post(
            "/api/cross-document/compare",
            json={
                "session_a_id": specimen_sessions["demo_consistent_baseline"],
                "session_b_id": specimen_sessions["specimen_aadhaar_valid"],
            },
        )
        assert cd_match.status_code == 200 and cd_match.json()["overall_status"] == "CONSISTENT"

        cd_diff = client.post(
            "/api/cross-document/compare",
            json={
                "session_a_id": specimen_sessions["demo_consistent_baseline"],
                "session_b_id": specimen_sessions["specimen_permit_stamp_anomaly"],
            },
        )
        assert cd_diff.status_code == 200 and cd_diff.json()["overall_status"] == "INCONSISTENT"

        # Logout and verify revoked session rejected
        assert client.post("/api/auth/logout").status_code == 200
        assert client.get("/api/auth/me").status_code == 401

        # Cross-user case isolation: Officer A creates case, Officer B cannot access it
        with TestClient(app) as client_a, TestClient(app) as client_b, TestClient(app) as client_rev:
            _login(client_a, off_a, off_a_pw)
            _login(client_b, off_b, off_b_pw)
            _login(client_rev, rev_u, rev_pw)

            ra = client_a.post("/api/demo/samples/demo_consistent_baseline/run")
            assert ra.status_code == 201
            off_a_sid = ra.json()["id"]
            created_case_ids.append(off_a_sid)

            # Officer A cannot submit formal review or access admin users
            assert client_a.post(
                f"/api/screenings/{off_a_sid}/review",
                json={"reviewer": "Officer A", "decision": "SECONDARY_REVIEW", "notes": "self review attempt"},
            ).status_code == 403
            assert client_a.get("/api/admin/users").status_code == 403

            # Officer B cannot read, delete, download image, or download PDF of Officer A's case
            assert client_b.get(f"/api/screenings/{off_a_sid}").status_code == 403
            assert client_b.get(f"/api/screenings/{off_a_sid}/image").status_code == 403
            assert client_b.get(f"/api/screenings/{off_a_sid}/report.pdf").status_code == 403
            assert client_b.delete(f"/api/screenings/{off_a_sid}").status_code == 403

            # Reviewer can read & review, cannot create or delete cases or manage users
            assert client_rev.get(f"/api/screenings/{off_a_sid}").status_code == 200
            assert client_rev.post("/api/demo/samples/demo_consistent_baseline/run").status_code == 403
            assert client_rev.delete(f"/api/screenings/{off_a_sid}").status_code == 403
            assert client_rev.get("/api/admin/users").status_code == 403
            rev_post = client_rev.post(
                f"/api/screenings/{off_a_sid}/review",
                json={"reviewer": "Reviewer One", "decision": "CLEARED_FOR_ACCEPTANCE", "notes": "Live Supabase check"},
            )
            assert rev_post.status_code == 201

    # Persistence after backend restart (clear settings cache & fresh TestClient)
    get_settings.cache_clear()
    with TestClient(__import__("app.main", fromlist=["app"]).app) as restarted_client:
        _login(restarted_client, admin_user, admin_pw)
        persisted = restarted_client.get(f"/api/screenings/{sample_sid}")
        assert persisted.status_code == 200
        assert persisted.json()["id"] == sample_sid

        # Concurrent audit writes via advisory lock
        def _write_audit(idx: int) -> int:
            return record_audit_event(
                event_type="PHASE16_CONCURRENT_TEST",
                actor=admin_user,
                status="success",
                detail={"worker": idx},
            )

        with ThreadPoolExecutor(max_workers=6) as pool:
            ids = list(pool.map(_write_audit, range(8)))
        assert len(ids) == 8

        # Audit hash-chain & live evidence integrity verification
        integrity = verify_audit_and_evidence_integrity()
        assert integrity["valid"] is True, integrity
        assert integrity["chain_valid"] is True, integrity
        assert integrity["evidence_mismatches"] == [], integrity

        # Evidence deletion & DB + private Storage consistency
        for cid in list(created_case_ids):
            del_res = restarted_client.delete(f"/api/screenings/{cid}")
            assert del_res.status_code == 200
            assert restarted_client.get(f"/api/screenings/{cid}").status_code == 404
            assert restarted_client.get(f"/api/screenings/{cid}/image").status_code == 404

    # Session expiration check (TTL=1s)
    monkeypatch.setenv("VERIDOC_SESSION_TTL_SECONDS", "1")
    get_settings.cache_clear()
    with TestClient(__import__("app.main", fromlist=["app"]).app) as exp_client:
        _login(exp_client, admin_user, admin_pw)
        time.sleep(1.5)
        assert exp_client.get("/api/auth/me").status_code == 401
    monkeypatch.delenv("VERIDOC_SESSION_TTL_SECONDS", raising=False)
    get_settings.cache_clear()

    # Clean up temporary test users created for this live test run
    with supabase_adapter._connect() as conn:
        with conn.transaction():
            for uname in temp_usernames:
                conn.execute("DELETE FROM users WHERE username = %s", (uname,))
