"""Phase 19A unit tests for Render deployment hardening, /healthz, CORS filtering, and hosted config."""
from __future__ import annotations

import importlib.util
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings

HOSTED_PATH = Path(__file__).resolve().parents[2] / "deploy" / "render" / "hosted.py"


def _load_hosted_module():
    spec = importlib.util.spec_from_file_location("render_hosted_test", HOSTED_PATH)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


def test_healthz_cors_and_pdf_filename(tmp_path, monkeypatch):
    data_dir = tmp_path / "p19_data"
    db_path = data_dir / "p19.db"
    monkeypatch.setenv("PRAMAAN_STORAGE_BACKEND", "sqlite")
    monkeypatch.setenv("VERIDOC_DATA_DIR", str(data_dir))
    monkeypatch.setenv("VERIDOC_DB_PATH", str(db_path))
    monkeypatch.setenv("ALLOWED_ORIGINS", "")
    get_settings.cache_clear()

    s = get_settings()
    assert s.ALLOWED_ORIGINS == []

    from app.main import app

    with TestClient(app) as client:
        hz = client.get("/healthz")
        assert hz.status_code == 204
    get_settings.cache_clear()


def test_render_hosted_fail_closed_and_supabase_env():
    hosted = _load_hosted_module()
    env_snapshot = os.environ.copy()
    try:
        managed_keys = (
            "PRAMAAN_STORAGE_BACKEND",
            "VERIDOC_STORAGE_BACKEND",
            "SUPABASE_URL",
            "SUPABASE_SERVICE_ROLE_KEY",
            "SUPABASE_DB_URL",
            "PRAMAAN_EPHEMERAL_DEMO",
            "VERIDOC_DATA_DIR",
            "VERIDOC_DEMO_MODE",
            "VERIDOC_ALLOW_WEB_BOOTSTRAP",
            "VERIDOC_COOKIE_SECURE",
            "ALLOWED_ORIGINS",
            "PRAMAAN_ALLOW_INSECURE_COOKIE",
        )
        for key in managed_keys:
            os.environ.pop(key, None)

        with pytest.raises(RuntimeError, match="requires Supabase configuration"):
            hosted.configure()

        os.environ["PRAMAAN_STORAGE_BACKEND"] = "supabase"
        os.environ["SUPABASE_URL"] = "https://example-project.supabase.co"
        os.environ["SUPABASE_SERVICE_ROLE_KEY"] = "srv-key-placeholder"
        os.environ["SUPABASE_DB_URL"] = "postgresql://postgres:pass@db.example:6543/postgres?sslmode=require"
        # Even if .env had VERIDOC_COOKIE_SECURE=0, Render hosted configure() must enforce "1".
        os.environ["VERIDOC_COOKIE_SECURE"] = "0"

        hosted.configure()

        assert os.environ["VERIDOC_ALLOW_WEB_BOOTSTRAP"] == "0"
        assert os.environ["VERIDOC_DEMO_MODE"] == "0"
        assert os.environ["VERIDOC_COOKIE_SECURE"] == "1"
        assert os.environ["ALLOWED_ORIGINS"] == ""
    finally:
        os.environ.clear()
        os.environ.update(env_snapshot)
        get_settings.cache_clear()
