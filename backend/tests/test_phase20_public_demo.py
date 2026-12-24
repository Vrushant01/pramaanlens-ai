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
    monkeypatch.delenv("VERIDOC_PUBLIC_DEMO_ENABLED", raising=False)
    monkeypatch.delenv("VERIDOC_PUBLIC_DEMO_CASE_IDS", raising=False)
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


def test_public_demo_disabled_by_default_and_bootstrap_visibility(public_demo_env, monkeypatch):
    app, _, db_path, _ = public_demo_env
    admin_pw = f"Admin-{secrets.token_urlsafe(8)}9!"
    from app.config import get_settings

    # Must default to disabled outside explicitly configured demo deployments
    assert get_settings().PUBLIC_DEMO_ENABLED is False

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

        # Must refuse to create while VERIDOC_PUBLIC_DEMO_ENABLED is disabled by default
        assert ensure_public_demo_account() is None

        # Enable explicitly for demonstration deployment and provision demo_visitor
        monkeypatch.setenv("VERIDOC_PUBLIC_DEMO_ENABLED", "1")
        get_settings.cache_clear()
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

        # Disabling flag blocks bootstrap autofill AND blocks active demo_visitor login (defense-in-depth)
        monkeypatch.setenv("VERIDOC_PUBLIC_DEMO_ENABLED", "0")
        get_settings.cache_clear()
        assert client.get("/api/auth/bootstrap-status").json()["public_demo"] == {"enabled": False}
        blocked_login = client.post(
            "/api/auth/login",
            json={"username": "demo_visitor", "password": "PramaanDemo-Guest2026!"},
        )
        assert blocked_login.status_code == 403

        # Re-enable flag and deactivate demo_visitor row -> login and bootstrap autofill stay disabled
        monkeypatch.setenv("VERIDOC_PUBLIC_DEMO_ENABLED", "1")
        get_settings.cache_clear()
        from app.modules.auth.service import deactivate_public_demo_account

        deactivated = deactivate_public_demo_account()
        assert deactivated is not None and deactivated["is_active"] is False
        assert client.get("/api/auth/bootstrap-status").json()["public_demo"] == {"enabled": False}
        assert (
            client.post(
                "/api/auth/login",
                json={"username": "demo_visitor", "password": "PramaanDemo-Guest2026!"},
            ).status_code
            == 403
        )


def test_public_demo_id_and_hash_allowlist_blocks_filename_spoof_and_mutations(public_demo_env, monkeypatch):
    app, _, db_path, demo_lib = public_demo_env
    admin_pw = f"Admin-{secrets.token_urlsafe(8)}9!"

    monkeypatch.setenv("VERIDOC_PUBLIC_DEMO_ENABLED", "1")
    from app.config import get_settings

    get_settings.cache_clear()

    with TestClient(app) as admin_client:
        assert (
            admin_client.post(
                "/api/auth/bootstrap",
                json={"username": "admin_owner", "full_name": "Owner Admin", "password": admin_pw},
            ).status_code
            == 201
        )
        assert _login(admin_client, "admin_owner", admin_pw).status_code == 200

        from app.modules.auth.service import ensure_public_demo_account

        ensure_public_demo_account()

        # Run two verified fictional demo specimens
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

        # 1. Private document uploaded with an APPROVED fictional filename (spoof attempt!)
        spoof_filename_res = admin_client.post(
            "/api/screenings",
            data={"doc_category_hint": "passport"},
            files={"document": ("01_passport_consistent_aarav.jpg", _make_sample_png_bytes(), "image/png")},
        )
        assert spoof_filename_res.status_code == 201, spoof_filename_res.text
        spoof_filename_id = spoof_filename_res.json()["id"]

        # 2. Private document uploaded with EXACT specimen bytes (matching specimen hash, NOT in allowlisted IDs)
        specimen_bytes = (demo_lib / "demo_01_consistent_passport.jpg").read_bytes()
        unlisted_hash_res = admin_client.post(
            "/api/screenings",
            data={"doc_category_hint": "passport"},
            files={"document": ("private_upload_copy.jpg", specimen_bytes, "image/jpeg")},
        )
        assert unlisted_hash_res.status_code == 201, unlisted_hash_res.text
        unlisted_hash_id = unlisted_hash_res.json()["id"]

        # 3. Allowlisted ID whose hash does NOT match verified specimen hashes must still fail
        monkeypatch.setenv("VERIDOC_PUBLIC_DEMO_CASE_IDS", f"{demo_a_id},{demo_b_id},{spoof_filename_id}")
        get_settings.cache_clear()

    # Rate limit enforcement applies to demo_visitor logins too
    with TestClient(app) as rl_client:
        for _ in range(4):
            bad = rl_client.post(
                "/api/auth/login",
                json={"username": "demo_visitor", "password": "WrongPassword-999!"},
            )
            assert bad.status_code == 401
        blocked = rl_client.post(
            "/api/auth/login",
            json={"username": "demo_visitor", "password": "PramaanDemo-Guest2026!"},
        )
        assert blocked.status_code == 429
        assert "Retry-After" in blocked.headers

    from app.database import clear_rate_limit_row

    clear_rate_limit_row("demo_visitor|testclient", db_path=db_path)

    with TestClient(app) as visitor_client:
        login_res = _login(visitor_client, "demo_visitor", "PramaanDemo-Guest2026!")
        assert login_res.status_code == 200, login_res.text
        user_payload = login_res.json()["user"]
        assert user_payload["role"] == "reviewer"
        assert user_payload["is_demo"] is True

        # Case list contains ONLY allowlisted cases with verified specimen hashes
        cases_res = visitor_client.get("/api/screenings?limit=100")
        assert cases_res.status_code == 200
        case_ids = {item["id"] for item in cases_res.json()}
        assert case_ids == {demo_a_id, demo_b_id}
        assert spoof_filename_id not in case_ids
        assert unlisted_hash_id not in case_ids

        # Approved inspection works
        assert visitor_client.get(f"/api/screenings/{demo_a_id}").status_code == 200
        assert visitor_client.get(f"/api/screenings/{demo_a_id}/image").status_code == 200
        assert visitor_client.get(f"/api/screenings/{demo_a_id}/forensics-heatmap").status_code == 200
        ev_verify = visitor_client.get(f"/api/screenings/{demo_a_id}/verify-evidence")
        assert ev_verify.status_code == 200
        assert ev_verify.json()["valid"] is True

        pdf_res = visitor_client.get(f"/api/screenings/{demo_a_id}/report.pdf?redacted=false")
        assert pdf_res.status_code == 200
        assert pdf_res.content.startswith(b"%PDF-")

        cmp_ok = visitor_client.post(
            "/api/cross-document/compare",
            json={"session_a_id": demo_a_id, "session_b_id": demo_b_id},
        )
        assert cmp_ok.status_code == 200, cmp_ok.text

        # Both spoof_filename_id AND unlisted_hash_id are DENIED everywhere
        for forbidden_id in (spoof_filename_id, unlisted_hash_id):
            assert visitor_client.get(f"/api/screenings/{forbidden_id}").status_code == 403
            assert visitor_client.get(f"/api/screenings/{forbidden_id}/image").status_code == 403
            assert visitor_client.get(f"/api/screenings/{forbidden_id}/forensics-heatmap").status_code == 403
            assert visitor_client.get(f"/api/screenings/{forbidden_id}/verify-evidence").status_code == 403
            assert visitor_client.get(f"/api/screenings/{forbidden_id}/report.pdf").status_code == 403
            assert visitor_client.get(f"/api/audit-events?session_id={forbidden_id}").status_code == 403
            assert (
                visitor_client.post(
                    "/api/cross-document/compare",
                    json={"session_a_id": demo_a_id, "session_b_id": forbidden_id},
                ).status_code
                == 403
            )

        # Audit feed and integrity verification remain strictly scoped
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

        # Direct unit check: tampering with sha256_hash on a hardcoded canonical ID must fail
        from app.modules.demo.library import APPROVED_DEMO_CASE_HASHES, is_approved_public_demo_case

        sample_id, sample_hash = next(iter(APPROVED_DEMO_CASE_HASHES.items()))
        assert is_approved_public_demo_case(sample_id, sample_hash) is True
        assert is_approved_public_demo_case(sample_id, "0" * 64) is False

        # All mutations denied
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
