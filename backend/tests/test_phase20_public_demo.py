"""Phase 20 automated security & functional test suite for restricted public demo access (`demo_visitor`)."""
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
    data_dir = tmp_path / "phase20_data"
    db_path = data_dir / "veridoc_public_demo.db"
    demo_lib = tmp_path / "demo_library"

    monkeypatch.setenv("PRAMAAN_STORAGE_BACKEND", "sqlite")
    monkeypatch.delenv("SUPABASE_DB_URL", raising=False)
    monkeypatch.setenv("VERIDOC_DATA_DIR", str(data_dir))
    monkeypatch.setenv("VERIDOC_DB_PATH", str(db_path))
    monkeypatch.setenv("VERIDOC_DEMO_MODE", "0")
    monkeypatch.setenv("VERIDOC_PUBLIC_DEMO_ENABLED", "1")
    monkeypatch.setenv("VERIDOC_PUBLIC_DEMO_USERNAME", "demo_visitor")
    monkeypatch.setenv("VERIDOC_PUBLIC_DEMO_PASSWORD", "PramaanDemo-Guest2026!")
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


def test_public_demo_bootstrap_visibility_and_toggle(public_demo_env, monkeypatch):
    app, _, _, _ = public_demo_env
    admin_pw = f"Admin-{secrets.token_urlsafe(8)}9!"

    with TestClient(app) as client:
        st_empty = client.get("/api/auth/bootstrap-status").json()
        assert st_empty["bootstrap_required"] is True
        assert st_empty["public_demo"] == {"enabled": False}

        boot = client.post(
            "/api/auth/bootstrap",
            json={"username": "admin_primary", "full_name": "Primary Admin", "password": admin_pw},
        )
        assert boot.status_code == 201

        from app.modules.auth.service import ensure_public_demo_account

        demo_acct = ensure_public_demo_account()
        assert demo_acct is not None
        assert demo_acct["username"] == "demo_visitor"
        assert demo_acct["role"] == "reviewer"
        assert demo_acct["is_demo"] is True

        st = client.get("/api/auth/bootstrap-status").json()
        assert st["bootstrap_required"] is False
        assert st["public_demo"]["enabled"] is True
        assert st["public_demo"]["username"] == "demo_visitor"
        assert st["public_demo"]["password"] == "PramaanDemo-Guest2026!"

        serialized = json.dumps(st)
        assert admin_pw not in serialized
        assert "admin_primary" not in serialized
        assert "officer_demo" not in serialized
        assert "reviewer_demo" not in serialized

        monkeypatch.setenv("VERIDOC_PUBLIC_DEMO_ENABLED", "0")
        from app.config import get_settings

        get_settings.cache_clear()
        st_disabled = client.get("/api/auth/bootstrap-status").json()
        assert st_disabled["public_demo"] == {"enabled": False}


def test_public_demo_scope_rate_limit_and_mutation_blocking(public_demo_env):
    app, _, db_path, _ = public_demo_env
    admin_pw = f"Admin-{secrets.token_urlsafe(8)}9!"

    with TestClient(app) as admin_client:
        assert (
            admin_client.post(
                "/api/auth/bootstrap",
                json={"username": "admin_owner", "full_name": "Owner Admin", "password": admin_pw},
            ).status_code
            == 201
        )
        assert _login(admin_client, "admin_owner", admin_pw).status_code == 200

        # Provision demo visitor explicitly (same as --public-demo script)
        from app.modules.auth.service import ensure_public_demo_account

        ensure_public_demo_account()

        # Run two approved demo cases and upload one private non-demo document
        r_a = admin_client.post("/api/demo/samples/demo_consistent_baseline/run")
        assert r_a.status_code == 201, r_a.text
        demo_a_id = r_a.json()["id"]

        r_b = admin_client.post("/api/demo/samples/demo_expired_document/run")
        assert r_b.status_code == 201, r_b.text
        demo_b_id = r_b.json()["id"]

        rev = admin_client.post(
            f"/api/screenings/{demo_a_id}/review",
            json={"reviewer": "admin_owner", "decision": "SECONDARY_REVIEW", "notes": "Seeded baseline note."},
        )
        assert rev.status_code == 201

        priv = admin_client.post(
            "/api/screenings",
            data={"doc_category_hint": "passport"},
            files={"document": ("private_real_citizen.png", _make_sample_png_bytes(), "image/png")},
        )
        assert priv.status_code == 201, priv.text
        private_id = priv.json()["id"]

    # Rate limit enforcement applies to demo_visitor logins too
    with TestClient(app) as rl_client:
        for _ in range(3):
            bad = rl_client.post(
                "/api/auth/login",
                json={"username": "demo_visitor", "password": "WrongPassword-999!"},
            )
            assert bad.status_code == 401
        fourth = rl_client.post(
            "/api/auth/login",
            json={"username": "demo_visitor", "password": "WrongPassword-999!"},
        )
        assert fourth.status_code == 401
        blocked = rl_client.post(
            "/api/auth/login",
            json={"username": "demo_visitor", "password": "PramaanDemo-Guest2026!"},
        )
        assert blocked.status_code == 429
        assert "Retry-After" in blocked.headers

    # Clear test rate limit row directly in SQLite so valid visitor login proceeds from another client key
    from app.database import clear_rate_limit_row

    clear_rate_limit_row("demo_visitor|testclient", db_path=db_path)

    with TestClient(app) as visitor_client:
        login_res = _login(visitor_client, "demo_visitor", "PramaanDemo-Guest2026!")
        assert login_res.status_code == 200, login_res.text
        user_payload = login_res.json()["user"]
        assert user_payload["role"] == "reviewer"
        assert user_payload["is_demo"] is True

        # Case list contains ONLY approved demo cases and NEVER private_id
        cases_res = visitor_client.get("/api/screenings?limit=100")
        assert cases_res.status_code == 200
        case_ids = {item["id"] for item in cases_res.json()}
        assert demo_a_id in case_ids
        assert demo_b_id in case_ids
        assert private_id not in case_ids

        # Approved inspection works
        assert visitor_client.get(f"/api/screenings/{demo_a_id}").status_code == 200
        assert visitor_client.get(f"/api/screenings/{demo_a_id}/image").status_code == 200
        assert visitor_client.get(f"/api/screenings/{demo_a_id}/forensics-heatmap").status_code == 200
        ev_verify = visitor_client.get(f"/api/screenings/{demo_a_id}/verify-evidence")
        assert ev_verify.status_code == 200
        assert ev_verify.json()["valid"] is True

        # Redacted PDF forced even when redacted=false is requested
        pdf_res = visitor_client.get(f"/api/screenings/{demo_a_id}/report.pdf?redacted=false")
        assert pdf_res.status_code == 200
        assert pdf_res.content.startswith(b"%PDF-")

        # Cross-document comparison allowed for two approved demo cases
        cmp_ok = visitor_client.post(
            "/api/cross-document/compare",
            json={"session_a_id": demo_a_id, "session_b_id": demo_b_id},
        )
        assert cmp_ok.status_code == 200, cmp_ok.text

        # Private real upload access DENIED everywhere
        assert visitor_client.get(f"/api/screenings/{private_id}").status_code == 403
        assert visitor_client.get(f"/api/screenings/{private_id}/image").status_code == 403
        assert visitor_client.get(f"/api/screenings/{private_id}/forensics-heatmap").status_code == 403
        assert visitor_client.get(f"/api/screenings/{private_id}/verify-evidence").status_code == 403
        assert visitor_client.get(f"/api/screenings/{private_id}/report.pdf").status_code == 403
        assert visitor_client.get(f"/api/audit-events?session_id={private_id}").status_code == 403
        assert (
            visitor_client.post(
                "/api/cross-document/compare",
                json={"session_a_id": demo_a_id, "session_b_id": private_id},
            ).status_code
            == 403
        )

        # Audit feed and integrity verification stay strictly scoped to approved demo cases
        audit_res = visitor_client.get("/api/audit-events?limit=100")
        assert audit_res.status_code == 200
        audit_rows = audit_res.json()
        assert len(audit_rows) > 0
        for evt in audit_rows:
            assert evt["session_id"] in {demo_a_id, demo_b_id}
            assert not evt["event_type"].startswith(("AUTH_", "USER_", "ADMIN_", "DEMO_ACCOUNTS_", "PUBLIC_DEMO_"))
            assert evt["actor"] in ("system", "demo_operator")
            if evt["event_type"] == "REPORT_EXPORTED":
                assert evt["detail"]["redacted_thumbnail"] is True

        verify_res = visitor_client.get("/api/audit-events/verify?check_evidence=true")
        assert verify_res.status_code == 200
        assert verify_res.json()["evidence_files_checked"] == 2

        # All write, review, password, user management, and demo management operations denied
        assert visitor_client.get("/api/admin/users").status_code == 403
        assert (
            visitor_client.post(
                "/api/admin/users",
                json={
                    "username": "rogue_new",
                    "full_name": "Rogue",
                    "role": "administrator",
                    "password": "StrongPassword-9!",
                },
            ).status_code
            == 403
        )
        assert (
            visitor_client.post(
                "/api/screenings",
                data={"doc_category_hint": "passport"},
                files={"document": ("test.png", _make_sample_png_bytes(), "image/png")},
            ).status_code
            == 403
        )
        assert (
            visitor_client.patch(
                f"/api/screenings/{demo_a_id}/document-type",
                json={"document_type": "visa"},
            ).status_code
            == 403
        )
        assert visitor_client.delete(f"/api/screenings/{demo_a_id}").status_code == 403
        assert (
            visitor_client.post(
                f"/api/screenings/{demo_a_id}/review",
                json={"reviewer": "demo_visitor", "decision": "CLEARED_FOR_ACCEPTANCE", "notes": "Blocked"},
            ).status_code
            == 403
        )
        assert (
            visitor_client.post(
                "/api/auth/change-password",
                json={
                    "current_password": "PramaanDemo-Guest2026!",
                    "new_password": "AnotherStrongPassword-9!",
                },
            ).status_code
            == 403
        )
        assert visitor_client.post("/api/demo/samples/demo_consistent_baseline/run").status_code == 403
        assert visitor_client.post("/api/demo/load-all", json={"confirm": True}).status_code == 403
        assert visitor_client.post("/api/demo/reset", json={"confirm": True}).status_code == 403
        assert visitor_client.post("/api/face/challenge").status_code == 403
