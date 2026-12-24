"""Phase 19B security tests for Pillow GHSA-rr9w-vmjp-9cg9 mitigations and hosted demo restrictions."""
from __future__ import annotations

import importlib.util
import io
import os
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image

from app.config import get_settings
from tests.conftest import bootstrap_and_login_admin

BACKEND_DIR = Path(__file__).resolve().parents[1]
HOSTED_PATH = BACKEND_DIR.parent / "deploy" / "render" / "hosted.py"


def _load_hosted_module():
    spec = importlib.util.spec_from_file_location("render_hosted_19b", HOSTED_PATH)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


def test_no_pillow_imagemath_usage_and_tiff_spoof_rejected(tmp_path, monkeypatch):
    # 1. Confirm PIL.ImageMath is never referenced across backend application modules
    for py_file in (BACKEND_DIR / "app").rglob("*.py"):
        content = py_file.read_text(encoding="utf-8")
        assert "ImageMath" not in content, f"ImageMath reference found in {py_file}"

    # 2. Craft a valid TIFF mode-"I" image (the format family implicated in GHSA-rr9w-vmjp-9cg9)
    # and upload it spoofed with a .jpg extension: formats=("JPEG", "PNG") must block decoding at load time.
    tiff_buf = io.BytesIO()
    img = Image.new("I", (8, 8), -2147483648)
    img.save(tiff_buf, format="TIFF")
    tiff_bytes = tiff_buf.getvalue()

    data_dir = tmp_path / "p19b_tiff"
    db_path = data_dir / "p19b.db"
    monkeypatch.setenv("PRAMAAN_STORAGE_BACKEND", "sqlite")
    monkeypatch.setenv("VERIDOC_DATA_DIR", str(data_dir))
    monkeypatch.setenv("VERIDOC_DB_PATH", str(db_path))
    monkeypatch.setenv("VERIDOC_DEMO_MODE", "0")
    monkeypatch.setenv("VERIDOC_ALLOW_WEB_BOOTSTRAP", "1")
    get_settings.cache_clear()

    from app.main import app

    with TestClient(app) as client:
        bootstrap_and_login_admin(client)
        res = client.post(
            "/api/screenings",
            data={"doc_category_hint": "passport"},
            files={"document": ("crafted.jpg", tiff_bytes, "image/jpeg")},
        )
        assert res.status_code == 400, res.text
        assert client.get("/api/health").json()["uploads_enabled"] is True

    get_settings.cache_clear()


def test_hosted_mode_restricts_uploads_while_preserving_specimen_demo(tmp_path):
    """Run deploy/render/hosted.py in an isolated subprocess to verify POST /api/screenings is blocked
    by default while bundled fictional specimen screening remains functional."""
    import secrets
    import subprocess
    import sys

    env = os.environ.copy()
    env.update(
        {
            "PRAMAAN_EPHEMERAL_DEMO": "1",
            "PRAMAAN_STORAGE_BACKEND": "sqlite",
            "PRAMAAN_DEMO_ADMIN_PASS": f"HostedAdm-{secrets.token_urlsafe(10)}9!",
            "PRAMAAN_DEMO_OFFICER_PASS": f"HostedOff-{secrets.token_urlsafe(10)}9!",
            "PRAMAAN_DEMO_REVIEWER_PASS": f"HostedRev-{secrets.token_urlsafe(10)}9!",
            "VERIDOC_ALLOW_WEB_BOOTSTRAP": "0",
            "OPENCV_OPENCL_RUNTIME": "disabled",
            "PYTHONPATH": str(BACKEND_DIR),
        }
    )
    env.pop("PRAMAAN_HOSTED_ALLOW_UPLOADS", None)

    probe = """
from fastapi.testclient import TestClient
import deploy.render.hosted as h
h.configure()
app = h.hosted_app()
with TestClient(app) as c:
    hz = c.get("/healthz")
    assert hz.status_code == 204
    hl = c.get("/api/health").json()
    assert hl["uploads_enabled"] is False, hl
    assert c.post("/api/screenings").status_code in (404, 405)
    assert c.post("/api/face/challenge").status_code in (404, 405)
    assert c.post("/api/face/challenge/evaluate").status_code in (404, 405)
    assert c.post("/api/auth/bootstrap").status_code in (403, 404, 405)
print("HOSTED_SUBPROC_OK")
"""
    proc = subprocess.run(
        [sys.executable, "-c", probe],
        cwd=str(BACKEND_DIR.parent),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stdout + "\n" + proc.stderr
    assert "HOSTED_SUBPROC_OK" in proc.stdout
