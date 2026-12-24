"""Phase 20/21 automated security & functional test suite for restricted 3-role public demo access."""
from __future__ import annotations

import io
import json
import secrets
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))


def _make_sample_png_bytes() -> bytes:
    img = Image.new("RGB", (640, 420), color=(240, 244, 248))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture()
def public_demo_env(tmp_path, monkeypatch):
    data_dir = tmp_path / "phase21_data"
    db_path = data_dir / "veridoc_public_demo.db"
    demo_lib = tmp_path / "demo_library"

    monkeypatch.setenv("PRAMAAN_STORAGE_BACKEND", "sqlite")
    monkeypatch.delenv("SUPABASE_DB_URL", raising=False)
    monkeypatch.setenv("VERIDOC_DATA_DIR", str(data_dir))
    monkeypatch.setenv("VERIDOC_DB_PATH", str(db_path))
    monkeypatch.setenv("VERIDOC_DEMO_MODE", "0")
    monkeypatch.delenv("VERIDOC_PUBLIC_DEMO_ENABLED", raising=False)
    monkeypatch.delenv("VERIDOC_PUBLIC_DEMO_CASE_IDS", raising=False)
    monkeypatch.setenv("VERIDOC_PUBLIC_DEMO_ADMIN_PASS", "PramaanDemo-Admin2027!")
    monkeypatch.setenv("VERIDOC_PUBLIC_DEMO_OFFICER_PASS", "PramaanDemo-Officer2027!")
    monkeypatch.setenv("VERIDOC_PUBLIC_DEMO_REVIEWER_PASS", "PramaanDemo-Reviewer2027!")
    monkeypatch.setenv("VERIDOC_LOGIN_MAX_ATTEMPTS", "4")
    monkeypatch.setenv("VERIDOC_LOGIN_WINDOW_SEC", "300")
    monkeypatch.setenv("VERIDOC_LOGIN_LOCKOUT_SEC", "120")

    from app.config import get_settings

    get_settings.cache_clear()

    from app.modules.demo import library as demo_mod

    monkeypatch.setattr(demo_mod, "DEMO_LIBRARY_DIR", demo_lib)
    demo_mod.ensure_demo_library(demo_lib)

    from app.main import app

    yield app, data_dir, db_path, demo_lib
    get_settings.cache_clear()


def _login(client: TestClient, username: str, password: str):
    res = client.post("/api/auth/login", json={"username": username, "password": password})
    if res.status_code == 200:
        client.headers["X-CSRF-Token"] = res.json()["csrf_token"]
    return res


def test_public_demo_disabled_by_default_and_three_role_bootstrap_visibility(public_demo_env, monkeypatch):
    app, _, db_path, _ = public_demo_env
    admin_pw = f"Admin-{secrets.token_urlsafe(8)}9!"
    from app.config import get_settings

    assert get_settings().PUBLIC_DEMO_ENABLED is False

    with TestClient(app) as client:
        st_empty = client.get("/api/auth/bootstrap-status").json()
        assert st_empty["bootstrap_required"] is True
        assert st_empty["public_demo"] == {"enabled": False}

        boot = client.post(
            "/api/auth/bootstrap",
            json={"username": "real_admin", "full_name": "Real Admin", "password": admin_pw},
        )
        assert boot.status_code == 201

        from app.modules.auth.service import ensure_public_demo_accounts

        assert ensure_public_demo_accounts() == []

        monkeypatch.setenv("VERIDOC_PUBLIC_DEMO_ENABLED", "1")
        get_settings.cache_clear()
        accounts = ensure_public_demo_accounts()
        assert len(accounts) == 3
        assert [(a["username"], a["role"], a["is_demo"]) for a in accounts] == [
            ("demo_admin", "administrator", True),
            ("demo_officer", "screening_officer", True),
            ("demo_reviewer", "reviewer", True),
        ]

        st = client.get("/api/auth/bootstrap-status").json()
        assert st["bootstrap_required"] is False
        assert st["public_demo"]["enabled"] is True
        pub_accts = st["public_demo"]["accounts"]
        assert [a["role"] for a in pub_accts] == ["administrator", "screening_officer", "reviewer"]
        assert [a["title"] for a in pub_accts] == ["Administrator", "Screening Officer", "Reviewer"]
        assert [a["username"] for a in pub_accts] == ["demo_admin", "demo_officer", "demo_reviewer"]

        # Never leak real admin / private accounts
        serialized = json.dumps(st)
        assert admin_pw not in serialized
        assert "real_admin" not in serialized
        assert "officer_demo" not in serialized
        assert "reviewer_demo" not in serialized

        # Disabling flag disables both bootstrap autofill AND active demo logins
        monkeypatch.setenv("VERIDOC_PUBLIC_DEMO_ENABLED", "0")
        get_settings.cache_clear()
        assert client.get("/api/auth/bootstrap-status").json()["public_demo"] == {"enabled": False}
        for uname, pw in (
            ("demo_admin", "PramaanDemo-Admin2027!"),
            ("demo_officer", "PramaanDemo-Officer2027!"),
            ("demo_reviewer", "PramaanDemo-Reviewer2027!"),
        ):
            assert client.post("/api/auth/login", json={"username": uname, "password": pw}).status_code == 403

        # Re-enable flag and deactivate all public demo accounts -> login and autofill stay disabled
        monkeypatch.setenv("VERIDOC_PUBLIC_DEMO_ENABLED", "1")
        get_settings.cache_clear()
        from app.modules.auth.service import deactivate_public_demo_account

        deactivate_public_demo_account()
        assert client.get("/api/auth/bootstrap-status").json()["public_demo"] == {"enabled": False}
        assert (
            client.post(
                "/api/auth/login",
                json={"username": "demo_admin", "password": "PramaanDemo-Admin2027!"},
            ).status_code
            == 403
        )


def test_public_demo_three_roles_id_hash_allowlist_and_restrictions(public_demo_env, monkeypatch):
    app, _, db_path, demo_lib = public_demo_env
    real_admin_pw = f"Admin-{secrets.token_urlsafe(8)}9!"

    monkeypatch.setenv("VERIDOC_PUBLIC_DEMO_ENABLED", "1")
    from app.config import get_settings

    get_settings.cache_clear()

    with TestClient(app) as admin_client:
        assert (
            admin_client.post(
                "/api/auth/bootstrap",
                json={"username": "real_admin_acct", "full_name": "Private Root Admin", "password": real_admin_pw},
            ).status_code
            == 201
        )
        assert _login(admin_client, "real_admin_acct", real_admin_pw).status_code == 200

        from app.modules.auth.service import ensure_public_demo_accounts

        ensure_public_demo_accounts()

        r_a = admin_client.post("/api/demo/samples/demo_consistent_baseline/run")
        assert r_a.status_code == 201
        demo_a_id = r_a.json()["id"]

        r_b = admin_client.post("/api/demo/samples/demo_expired_document/run")
        assert r_b.status_code == 201
        demo_b_id = r_b.json()["id"]

        # Private upload spoofing an approved specimen filename AND exact-byte copy with unlisted ID
        spoof_filename_id = admin_client.post(
            "/api/screenings",
            data={"doc_category_hint": "passport"},
            files={"document": ("01_passport_consistent_aarav.jpg", _make_sample_png_bytes(), "image/png")},
        ).json()["id"]

        specimen_bytes = (demo_lib / "demo_01_consistent_passport.jpg").read_bytes()
        unlisted_hash_id = admin_client.post(
            "/api/screenings",
            data={"doc_category_hint": "passport"},
            files={"document": ("private_upload_copy.jpg", specimen_bytes, "image/jpeg")},
        ).json()["id"]

        monkeypatch.setenv("VERIDOC_PUBLIC_DEMO_CASE_IDS", f"{demo_a_id},{demo_b_id},{spoof_filename_id}")
        get_settings.cache_clear()

    # Verify all 3 roles + rate limit + strict security scoping
    with TestClient(app) as rl_client:
        for _ in range(4):
            assert rl_client.post("/api/auth/login", json={"username": "demo_reviewer", "password": "BadPassword-1!"}).status_code == 401
        blocked = rl_client.post("/api/auth/login", json={"username": "demo_reviewer", "password": "PramaanDemo-Reviewer2027!"})
        assert blocked.status_code == 429
    from app.database import clear_rate_limit_row
    clear_rate_limit_row("demo_reviewer|testclient", db_path=db_path)

    # 1. Demo Administrator: sees ONLY demo accounts in /api/admin/users, cannot mutate users or cases
    with TestClient(app) as d_admin:
        lg = _login(d_admin, "demo_admin", "PramaanDemo-Admin2027!")
        assert lg.status_code == 200
        assert lg.json()["user"]["role"] == "administrator"
        assert lg.json()["user"]["is_demo"] is True

        users_res = d_admin.get("/api/admin/users")
        assert users_res.status_code == 200
        usernames = {u["username"] for u in users_res.json()}
        assert usernames == {"demo_admin", "demo_officer", "demo_reviewer"}
        assert "real_admin_acct" not in usernames

        # Destructive & mutating endpoints must fail cleanly (403)
        target_id = next(u["id"] for u in users_res.json() if u["username"] == "demo_officer")
        assert d_admin.post("/api/admin/users", json={"username": "bad_u", "full_name": "Bad", "role": "reviewer", "password": "StrongPassword-9!"}).status_code == 403
        assert d_admin.patch(f"/api/admin/users/{target_id}/status", json={"is_active": False}).status_code == 403
        assert d_admin.patch(f"/api/admin/users/{target_id}/role", json={"role": "administrator"}).status_code == 403
        assert d_admin.post(f"/api/admin/users/{target_id}/reset-password", json={"temporary_password": "TempPassword-99!"}).status_code == 403
        assert d_admin.delete(f"/api/screenings/{demo_a_id}").status_code == 403
        assert d_admin.post("/api/demo/reset", json={"confirm": True}).status_code == 403
        assert d_admin.post("/api/demo/load-all", json={"confirm": True}).status_code == 403
        assert d_admin.post("/api/demo/samples/demo_consistent_baseline/run").status_code == 403
        assert d_admin.post("/api/auth/change-password", json={"current_password": "PramaanDemo-Admin2027!", "new_password": "NewPassword-999!"}).status_code == 403
        assert {item["id"] for item in d_admin.get("/api/screenings?limit=100").json()} == {demo_a_id, demo_b_id}
        assert d_admin.get(f"/api/screenings/{spoof_filename_id}").status_code == 403
        assert d_admin.get(f"/api/screenings/{unlisted_hash_id}").status_code == 403

    # 2. Demo Screening Officer: can browse 11 approved cases & samples, blocked from admin & uploads & mutations
    with TestClient(app) as d_officer:
        lg = _login(d_officer, "demo_officer", "PramaanDemo-Officer2027!")
        assert lg.status_code == 200
        assert lg.json()["user"]["role"] == "screening_officer"
        assert {item["id"] for item in d_officer.get("/api/screenings?limit=100").json()} == {demo_a_id, demo_b_id}
        assert d_officer.get("/api/demo/samples?include_extended=true").status_code == 200
        assert d_officer.get("/api/admin/users").status_code == 403
        assert d_officer.post("/api/screenings", data={"doc_category_hint": "passport"}, files={"document": ("test.png", _make_sample_png_bytes(), "image/png")}).status_code == 403
        assert d_officer.post("/api/demo/samples/demo_consistent_baseline/run").status_code == 403
        assert d_officer.delete(f"/api/screenings/{demo_a_id}").status_code == 403
        assert d_officer.post("/api/face/challenge").status_code == 403
        assert d_officer.get(f"/api/screenings/{spoof_filename_id}/image").status_code == 403

    # 3. Demo Reviewer: read-only approved case inspection, redacted PDF, cross-doc compare, audit verify
    with TestClient(app) as d_rev:
        lg = _login(d_rev, "demo_reviewer", "PramaanDemo-Reviewer2027!")
        assert lg.status_code == 200
        assert lg.json()["user"]["role"] == "reviewer"
        assert {item["id"] for item in d_rev.get("/api/screenings?limit=100").json()} == {demo_a_id, demo_b_id}
        assert d_rev.get(f"/api/screenings/{demo_a_id}/image").status_code == 200
        assert d_rev.get(f"/api/screenings/{demo_a_id}/forensics-heatmap").status_code == 200
        pdf = d_rev.get(f"/api/screenings/{demo_a_id}/report.pdf?redacted=false")
        assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF-")
        assert d_rev.post("/api/cross-document/compare", json={"session_a_id": demo_a_id, "session_b_id": demo_b_id}).status_code == 200
        assert d_rev.post("/api/cross-document/compare", json={"session_a_id": demo_a_id, "session_b_id": spoof_filename_id}).status_code == 403
        assert d_rev.post(f"/api/screenings/{demo_a_id}/review", json={"reviewer": "demo_reviewer", "decision": "ESCALATED", "notes": "Blocked"}).status_code == 403
        assert d_rev.get("/api/audit-events/verify?check_evidence=true").json()["evidence_files_checked"] == 2
