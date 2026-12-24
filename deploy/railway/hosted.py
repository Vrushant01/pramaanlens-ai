"""Single-worker, fictional-library-only entry point for the Railway image."""
import asyncio
import os
from pathlib import Path

import uvicorn

VOLUME = Path("/data")
DATA = VOLUME / "pramaan-demo"
ROLES = ("ADMIN", "OFFICER", "REVIEWER")


def configure():
    if not any(line.split()[4] == str(VOLUME) for line in Path("/proc/self/mountinfo").read_text().splitlines()):
        raise RuntimeError("Attach a dedicated persistent volume at /data")
    passwords = [os.environ.get(f"PRAMAAN_DEMO_{role}_PASS", "") for role in ROLES]
    if len(set(passwords)) != 3 or not all(20 <= len(p) <= 128 for p in passwords):
        raise RuntimeError("Supply three distinct, randomly generated demo secrets of 20–128 characters")
    os.umask(0o077)
    if DATA.is_symlink():
        raise RuntimeError("Invalid data directory")
    DATA.mkdir(mode=0o700, exist_ok=True)
    if os.getuid() == 0:
        # Railway mounts the new volume as root. Drop privileges before loading the app.
        os.chown(DATA, 10001, 10001)
        os.setgroups([])
        os.setgid(10001)
        os.setuid(10001)
    os.environ.update(
        VERIDOC_DATA_DIR=str(DATA),
        VERIDOC_DB_PATH=str(DATA / "demo.db"),
        VERIDOC_DEMO_MODE="1",
        VERIDOC_ALLOW_WEB_BOOTSTRAP="0",
        VERIDOC_COOKIE_SECURE="1",
        ALLOWED_ORIGINS="",
    )
    from app.modules.auth.passwords import validate_password_strength
    for password in passwords:
        validate_password_strength(password)


def hosted_app():
    import cv2
    from rapidocr_onnxruntime import RapidOCR
    from app.main import app
    from app.modules.ocr import engine
    from app.modules.face.verifier import verify_face_models_integrity
    from app.modules.demo.library import ALL_SCENARIOS, DEMO_LIBRARY_DIR

    if not verify_face_models_integrity()["available"]:
        raise RuntimeError("Face model verification failed")
    for spec in ALL_SCENARIOS:
        for key in ("filename", "comparison_filename"):
            if spec.get(key) and not (DEMO_LIBRARY_DIR / spec[key]).is_file():
                raise RuntimeError("Incomplete fictional specimen library")

    # A one-vCPU quota may still expose all host cores to native thread pools.
    cv2.setNumThreads(1)
    engine._ocr_instance = RapidOCR(intra_op_num_threads=1, inter_op_num_threads=1)

    # Remove intake routes before FastAPI parses any multipart body. Keep GET /screenings.
    blocked = {"/api/screenings", "/api/auth/bootstrap", "/api/face/challenge",
               "/api/face/challenge/evaluate"}
    app.router.routes[:] = [
        route for route in app.router.routes
        if not (route.path in blocked and "POST" in (route.methods or set()))
    ]

    # Serialize memory-intensive work including Argon2 and the cached face recognizer.
    gate = asyncio.Lock()

    @app.middleware("http")
    async def single_operation(request, call_next):
        async with gate:
            return await call_next(request)

    return app


if __name__ == "__main__":
    configure()
    uvicorn.run(hosted_app(), host="0.0.0.0", port=int(os.getenv("PORT", "8080")),
                workers=1, proxy_headers=False, limit_concurrency=16, access_log=False)
