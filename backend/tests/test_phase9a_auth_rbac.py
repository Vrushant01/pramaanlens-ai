"""Phase 9A automated test suite: Argon2id auth, sessions, expiration, CSRF, rate limiting, RBAC, and cross-user isolation."""
from __future__ import annotations

import sqlite3
import secrets
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))


@pytest.fixture()
def auth_env(tmp_path, monkeypatch):
    data_dir = tmp_path / "phase9a_data"
    db_path = data_dir / "veridoc_auth.db"
    demo_lib = tmp_path / "demo_library"

    monkeypatch.setenv("VERIDOC_DATA_DIR", str(data_dir))
    monkeypatch.setenv("VERIDOC_DB_PATH", str(db_path))
    monkeypatch.setenv("VERIDOC_DEMO_MODE", "0")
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


def test_argon2id_hashing_and_bootstrap_lockout(auth_env):
    valid_pw = secrets.token_hex(16) + "Az9!"
    wrong_pw = secrets.token_hex(16) + "Az9!"
    root_pw = secrets.token_hex(16) + "Az9!"
    second_pw = secrets.token_hex(16) + "Az9!"
    app, data_dir, db_path, _ = auth_env
    from app.modules.auth.passwords import hash_password, verify_password

    h = hash_password(valid_pw)
    assert h.startswith("$argon2id$")
    assert verify_password(valid_pw, h) is True
    assert verify_password(wrong_pw, h) is False

    with TestClient(app) as client:
        # Unauthenticated bootstrap status
        st = client.get("/api/auth/bootstrap-status").json()
        assert st["bootstrap_required"] is True

        # Weak password rejected
        bad = client.post(
            "/api/auth/bootstrap",
            json={"username": "admin", "full_name": "Admin", "password": secrets.token_hex(2)},
        )
        assert bad.status_code in (400, 422)

        # Valid initial admin bootstrap succeeds
        ok = client.post(
            "/api/auth/bootstrap",
            json={"username": "admin_root", "full_name": "Root Admin", "password": root_pw},
        )
        assert ok.status_code == 201
        assert ok.json()["role"] == "administrator"

        # Second bootstrap attempt blocked cleanly (403)
        second = client.post(
            "/api/auth/bootstrap",
            json={"username": "rogue_admin", "full_name": "Rogue", "password": second_pw},
        )
        assert second.status_code == 403


def test_unauthorized_api_access_rate_limiting_logout_and_expiration(auth_env, monkeypatch):
    admin_pw = secrets.token_hex(16) + "Az9!"
    wrong_pw = secrets.token_hex(16) + "Az9!"
    app, data_dir, db_path, _ = auth_env

    with TestClient(app) as anon:
        anon.post(
            "/api/auth/bootstrap",
            json={"username": "admin1", "full_name": "Admin 1", "password": admin_pw},
        )
        # All protected routes reject unauthenticated requests (401)
        for method, path in [
            ("GET", "/api/auth/me"),
            ("GET", "/api/screenings"),
            ("GET", "/api/screenings/SCN-000000000000"),
            ("GET", "/api/screenings/SCN-000000000000/image"),
            ("GET", "/api/screenings/SCN-000000000000/report.pdf"),
            ("GET", "/api/audit-events"),
            ("GET", "/api/audit-events/verify"),
            ("GET", "/api/admin/users"),
            ("GET", "/api/registry/records"),
            ("GET", "/api/demo/samples"),
            ("POST", "/api/demo/samples/demo_consistent_baseline/run"),
        ]:
            r = anon.request(method, path)
            assert r.status_code == 401, f"{method} {path} unexpectedly returned {r.status_code}"

        # Wrong credentials trigger rate limiting after 4 attempts
        for _ in range(4):
            bad = _login(anon, "admin1", wrong_pw)
            assert bad.status_code == 401
        locked = _login(anon, "admin1", admin_pw)
        assert locked.status_code == 429

    # Test valid login, CSRF enforcement, logout, and session expiration on a fresh client
    with TestClient(app) as client:
        # Clear lock for clean login test via user2 or wait -> bootstrap created admin1, check user created by admin1?
        # Wait: clear rate limit table in test DB to test normal login & logout cleanly
        with sqlite3.connect(db_path) as conn:
            conn.execute("DELETE FROM login_rate_limits")
            conn.commit()

        res_ok = _login(client, "admin1", admin_pw)
        assert res_ok.status_code == 200
        assert client.get("/api/auth/me").json()["username"] == "admin1"

        # CSRF check blocks state-changing requests missing X-CSRF-Token
        saved_csrf = client.headers.pop("X-CSRF-Token")
        csrf_fail = client.post("/api/demo/samples/demo_consistent_baseline/run")
        assert csrf_fail.status_code == 403
        client.headers["X-CSRF-Token"] = saved_csrf

        # Logout revokes session immediately
        out = client.post("/api/auth/logout")
        assert out.status_code == 200
        assert client.get("/api/auth/me").status_code == 401

        # Short TTL session expiration (1 second) over localhost HTTP
        monkeypatch.setenv("VERIDOC_SESSION_TTL_SECONDS", "1")
        from app.config import get_settings
        get_settings.cache_clear()
        res_short = _login(client, "admin1", admin_pw)
        assert res_short.status_code == 200
        assert client.get("/api/auth/me").status_code == 200
        time.sleep(1.25)
        assert client.get("/api/auth/me").status_code == 401

    # Verify VERIDOC_COOKIE_SECURE=1 emits Secure flag cleanly for HTTPS deployments
    monkeypatch.setenv("VERIDOC_COOKIE_SECURE", "1")
    monkeypatch.setenv("VERIDOC_SESSION_TTL_SECONDS", "60")
    get_settings.cache_clear()
    with TestClient(app, base_url="https://testserver") as https_c:
        res_https = _login(https_c, "admin1", admin_pw)
        assert res_https.status_code == 200
        assert "secure" in (res_https.headers.get("set-cookie") or "").lower()
        assert https_c.get("/api/auth/me").status_code == 200


def test_rbac_cross_user_isolation_deactivation_and_password_change(auth_env):
    admin_pw = secrets.token_hex(16) + "Az9!"
    officer_a_pw = secrets.token_hex(16) + "Az9!"
    officer_b_pw = secrets.token_hex(16) + "Az9!"
    reviewer_pw = secrets.token_hex(16) + "Az9!"
    changed_pw = secrets.token_hex(16) + "Az9!"
    app, data_dir, db_path, _ = auth_env

    with TestClient(app) as admin_c, TestClient(app) as off_a, TestClient(app) as off_b, TestClient(app) as rev_c:
        admin_c.post(
            "/api/auth/bootstrap",
            json={"username": "admin_main", "full_name": "Main Admin", "password": admin_pw},
        )
        assert _login(admin_c, "admin_main", admin_pw).status_code == 200

        # Create two screening officers + one reviewer
        u_a = admin_c.post(
            "/api/admin/users",
            json={"username": "officer_a", "full_name": "Officer A", "role": "screening_officer", "password": officer_a_pw},
        )
        assert u_a.status_code == 201
        u_b = admin_c.post(
            "/api/admin/users",
            json={"username": "officer_b", "full_name": "Officer B", "role": "screening_officer", "password": officer_b_pw},
        )
        assert u_b.status_code == 201
        u_r = admin_c.post(
            "/api/admin/users",
            json={"username": "reviewer_1", "full_name": "Reviewer One", "role": "reviewer", "password": reviewer_pw},
        )
        assert u_r.status_code == 201

        assert _login(off_a, "officer_a", officer_a_pw).status_code == 200
        assert _login(off_b, "officer_b", officer_b_pw).status_code == 200
        assert _login(rev_c, "reviewer_1", reviewer_pw).status_code == 200

        # Officer A creates Case A; Officer B creates Case B
        case_a = off_a.post("/api/demo/samples/demo_consistent_baseline/run").json()["id"]
        case_b = off_b.post("/api/demo/samples/demo_expired_document/run").json()["id"]

        # Cross-user isolation: Officer B sees ONLY Case B in list & gets 403 on all Case A routes
        list_b = [s["id"] for s in off_b.get("/api/screenings").json()]
        assert case_b in list_b
        assert case_a not in list_b

        assert off_b.get(f"/api/screenings/{case_a}").status_code == 403
        assert off_b.get(f"/api/screenings/{case_a}/image").status_code == 403
        assert off_b.get(f"/api/screenings/{case_a}/report.pdf").status_code == 403
        assert off_b.get(f"/api/screenings/{case_a}/verify-evidence").status_code == 403
        assert off_b.patch(f"/api/screenings/{case_a}/document-type", json={"document_type": "visa"}).status_code == 403
        assert off_b.delete(f"/api/screenings/{case_a}").status_code == 403
        assert off_b.post("/api/cross-document/compare", json={"session_a_id": case_a, "session_b_id": case_b}).status_code == 403
        assert off_b.get(f"/api/audit-events?session_id={case_a}").status_code == 403

        # Screening Officer cannot access admin users, record reviews, or verify global audit chain
        assert off_a.get("/api/admin/users").status_code == 403
        assert off_a.post(
            f"/api/screenings/{case_a}/review",
            json={"reviewer": "Officer A", "decision": "CLEARED_FOR_ACCEPTANCE", "notes": "self review blocked"},
        ).status_code == 403
        assert off_a.get("/api/audit-events/verify").status_code == 403

        # Reviewer CAN inspect both cases, review Case A, export PDF, compare cases, and verify audit chain
        assert len(rev_c.get("/api/screenings").json()) == 2
        assert rev_c.post(
            f"/api/screenings/{case_a}/review",
            json={"reviewer": "Reviewer One", "decision": "CLEARED_FOR_ACCEPTANCE", "notes": "Reviewed"},
        ).status_code == 201
        assert rev_c.get(f"/api/screenings/{case_a}/report.pdf").status_code == 200
        assert rev_c.post("/api/cross-document/compare", json={"session_a_id": case_a, "session_b_id": case_b}).status_code == 200
        assert rev_c.get("/api/audit-events/verify").status_code == 200

        # Reviewer CANNOT upload, run demo samples, override doc type, delete, or manage users
        assert rev_c.post("/api/demo/samples/demo_consistent_baseline/run").status_code == 403
        assert rev_c.patch(f"/api/screenings/{case_a}/document-type", json={"document_type": "visa"}).status_code == 403
        assert rev_c.delete(f"/api/screenings/{case_a}").status_code == 403
        assert rev_c.get("/api/admin/users").status_code == 403

        # Officer B changes password cleanly -> old password rejected, new password works
        pw_res = off_b.post(
            "/api/auth/change-password",
            json={"current_password": officer_b_pw, "new_password": changed_pw},
        )
        assert pw_res.status_code == 200
        with TestClient(app) as off_b_relogin:
            assert _login(off_b_relogin, "officer_b", officer_b_pw).status_code == 401
            assert _login(off_b_relogin, "officer_b", changed_pw).status_code == 200

        # Administrator deactivates Officer A -> existing session invalidated immediately & login blocked
        off_a_id = u_a.json()["id"]
        deact = admin_c.patch(f"/api/admin/users/{off_a_id}/status", json={"is_active": False})
        assert deact.status_code == 200
        assert deact.json()["is_active"] is False
        assert off_a.get("/api/auth/me").status_code == 401
        assert _login(off_a, "officer_a", officer_a_pw).status_code == 403

        # Admin cannot deactivate self
        me_id = admin_c.get("/api/auth/me").json()["id"]
        assert admin_c.patch(f"/api/admin/users/{me_id}/status", json={"is_active": False}).status_code == 400

        # Auth & RBAC events present in tamper-evident hash chain
        ev_types = {e["event_type"] for e in admin_c.get("/api/audit-events?limit=50").json()}
        assert {"ADMIN_BOOTSTRAPPED", "USER_CREATED", "AUTH_LOGIN_SUCCESS", "USER_STATUS_CHANGED", "AUTH_PASSWORD_CHANGED"} <= ev_types


def test_isolated_demo_accounts_bootstrap(tmp_path, monkeypatch):
    admin_pw = secrets.token_hex(16) + "Az9!"
    officer_pw = secrets.token_hex(16) + "Az9!"
    reviewer_pw = secrets.token_hex(16) + "Az9!"
    iso_dir = tmp_path / "iso_demo_auth"
    iso_db = iso_dir / "demo_veridoc.db"
    monkeypatch.setenv("VERIDOC_DATA_DIR", str(iso_dir))
    monkeypatch.setenv("VERIDOC_DB_PATH", str(iso_db))
    monkeypatch.setenv("VERIDOC_DEMO_MODE", "1")
    monkeypatch.setenv("PRAMAAN_DEMO_ADMIN_PASS", admin_pw)
    monkeypatch.setenv("PRAMAAN_DEMO_OFFICER_PASS", officer_pw)
    monkeypatch.setenv("PRAMAAN_DEMO_REVIEWER_PASS", reviewer_pw)

    from app.config import get_settings
    get_settings.cache_clear()
    from app.main import app

    with TestClient(app) as c:
        assert _login(c, "demo_admin", admin_pw).status_code == 200
        assert c.get("/api/auth/me").json()["is_demo"] is True
        assert _login(c, "demo_officer", officer_pw).status_code == 200
        assert c.get("/api/auth/me").json()["role"] == "screening_officer"
        assert _login(c, "demo_reviewer", reviewer_pw).status_code == 200
        assert c.get("/api/auth/me").json()["role"] == "reviewer"

    get_settings.cache_clear()
