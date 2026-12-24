"""Single-origin Render production entrypoint (Supabase PostgreSQL + Private Storage)."""
from __future__ import annotations

import asyncio
import gc
import os
import tempfile
from pathlib import Path

from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
import uvicorn

ROLES = ("ADMIN", "OFFICER", "REVIEWER")
HEAVY_PREFIXES = ("/api/screenings", "/api/demo/samples/", "/api/demo/load-all", "/api/face/challenge/evaluate")


def configure() -> None:
    os.umask(0o077)
    # Auto-detect Supabase backend when SUPABASE_DB_URL is supplied unless explicitly overridden.
    backend = (os.getenv("PRAMAAN_STORAGE_BACKEND") or os.getenv("VERIDOC_STORAGE_BACKEND") or "").strip().lower()
    if not backend and os.getenv("SUPABASE_DB_URL"):
        backend = "supabase"

    if backend == "supabase":
        missing = [k for k in ("SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY", "SUPABASE_DB_URL") if not (os.getenv(k) or "").strip()]
        if missing:
            raise RuntimeError(f"Supabase mode requires environment variables: {', '.join(missing)}")
        temp_scratch = Path(tempfile.mkdtemp(prefix="pramaan-scratch-"))
        os.environ["PRAMAAN_STORAGE_BACKEND"] = "supabase"
        os.environ["VERIDOC_DATA_DIR"] = str(temp_scratch)
        os.environ["VERIDOC_DEMO_MODE"] = "0"
        os.environ["VERIDOC_ALLOW_WEB_BOOTSTRAP"] = "0"
        # Always enforce Secure cookies behind Render HTTPS termination unless explicitly bypassed for HTTP harness.
        if os.getenv("PRAMAAN_ALLOW_INSECURE_COOKIE", "").strip().lower() not in ("1", "true", "yes"):
            os.environ["VERIDOC_COOKIE_SECURE"] = "1"
        os.environ["ALLOWED_ORIGINS"] = ""
        return

    if os.getenv("PRAMAAN_EPHEMERAL_DEMO", "").strip() in ("1", "true", "yes"):
        passwords = [os.environ.get(f"PRAMAAN_DEMO_{role}_PASS", "") for role in ROLES]
        if len(set(passwords)) != 3 or not all(20 <= len(p) <= 128 for p in passwords):
            raise RuntimeError("Supply three distinct, randomly generated demo secrets of 20-128 characters")
        data = Path(tempfile.mkdtemp(prefix="pramaan-demo-"))
        os.environ.update(
            PRAMAAN_STORAGE_BACKEND="sqlite",
            VERIDOC_DATA_DIR=str(data),
            VERIDOC_DB_PATH=str(data / "demo.db"),
            VERIDOC_DEMO_MODE="1",
            VERIDOC_ALLOW_WEB_BOOTSTRAP="0",
            ALLOWED_ORIGINS="",
        )
        os.environ.setdefault("VERIDOC_COOKIE_SECURE", "1")
        from app.modules.auth.passwords import validate_password_strength

        for password in passwords:
            validate_password_strength(password)
        return

    raise RuntimeError(
        "Render hosted mode requires Supabase configuration (PRAMAAN_STORAGE_BACKEND=supabase, "
        "SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY, SUPABASE_DB_URL) or explicit PRAMAAN_EPHEMERAL_DEMO=1."
    )


def _is_heavy_request(method: str, path: str) -> bool:
    if method == "POST" and any(path.startswith(prefix) for prefix in HEAVY_PREFIXES):
        return True
    if method == "GET" and path.startswith("/api/screenings/") and path.endswith("/report.pdf"):
        return True
    return False


def hosted_app():
    import cv2
    from rapidocr_onnxruntime import RapidOCR
    from app.config import get_settings
    from app.main import app
    from app.modules.demo.library import ALL_SCENARIOS, DEMO_LIBRARY_DIR
    from app.modules.face.verifier import verify_face_models_integrity
    from app.modules.ocr import engine

    settings = get_settings()
    if not verify_face_models_integrity()["available"]:
        raise RuntimeError("Face model verification failed")
    for spec in ALL_SCENARIOS:
        for key in ("filename", "comparison_filename"):
            if spec.get(key) and not (DEMO_LIBRARY_DIR / spec[key]).is_file():
                raise RuntimeError("Incomplete fictional specimen library")

    # Constrain native thread pools on fractional CPU tiers to bound RAM and context switching.
    cv2.setNumThreads(1)
    engine._ocr_instance = RapidOCR(intra_op_num_threads=1, inter_op_num_threads=1)

    # Specimen-only restriction lock: default "0" in hosted Render deployments so arbitrary
    # uploads cannot enter screening; set PRAMAAN_HOSTED_ALLOW_UPLOADS=1 only if uploads are intended.
    if settings.ALLOW_WEB_BOOTSTRAP:
        raise RuntimeError("Web bootstrap must be disabled in hosted production mode.")

    if os.getenv("PRAMAAN_HOSTED_ALLOW_UPLOADS", "0").strip().lower() in ("0", "false", "no"):
        os.environ["PRAMAAN_HOSTED_SPECIMEN_ONLY"] = "1"
        blocked = {"/api/screenings", "/api/face/challenge", "/api/face/challenge/evaluate"}
        app.router.routes[:] = [
            route
            for route in app.router.routes
            if not (route.path in blocked and "POST" in (route.methods or set()))
        ]
    else:
        os.environ["PRAMAAN_HOSTED_SPECIMEN_ONLY"] = "0"

    # Never keep public web bootstrap route active in hosted production.
    app.router.routes[:] = [
        route
        for route in app.router.routes
        if not (route.path == "/api/auth/bootstrap" and "POST" in (route.methods or set()))
    ]

    # Serialize only heavy ML/PDF operations so health, auth, and metadata reads stay responsive.
    inference_gate = asyncio.Lock()

    @app.middleware("http")
    async def bounded_inference(request, call_next):
        if request.url.path == "/healthz" and request.method == "GET":
            return Response(status_code=204)
        if not _is_heavy_request(request.method.upper(), request.url.path):
            return await call_next(request)
        async with inference_gate:
            try:
                return await call_next(request)
            finally:
                gc.collect()

    ui_env = (os.getenv("PRAMAAN_FRONTEND_DIST") or "").strip()
    ui_candidates = [
        *( [Path(ui_env)] if ui_env else [] ),
        Path("/srv/ui"),
        Path(__file__).resolve().parents[2] / "frontend" / "dist",
    ]
    ui_dir = next((p for p in ui_candidates if p.is_dir()), None)
    if ui_dir is not None:
        app.mount("/", StaticFiles(directory=str(ui_dir), html=True), name="frontend")
    return app


if __name__ == "__main__":
    configure()
    uvicorn.run(
        hosted_app(),
        host="0.0.0.0",
        port=int(os.getenv("PORT", "8080")),
        workers=1,
        proxy_headers=True,
        forwarded_allow_ips="*",
        limit_concurrency=32,
        timeout_keep_alive=600,
        access_log=False,
    )
