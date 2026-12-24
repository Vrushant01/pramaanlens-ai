"""Centralized configuration for PramaanLens AI (preserving internal env keys & storage defaults)."""
from __future__ import annotations

import os
import sys
from functools import lru_cache
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent.parent
WORKSPACE_ROOT = BACKEND_ROOT.parent


def _load_dotenv_defaults() -> None:
    """Apply key=value pairs from local .env files without overriding explicit env vars or pytest."""
    if "pytest" in sys.modules or os.getenv("PYTEST_CURRENT_TEST"):
        return
    for candidate in (WORKSPACE_ROOT / ".env", BACKEND_ROOT / ".env"):
        if not candidate.is_file():
            continue
        try:
            for raw_line in candidate.read_text(encoding="utf-8").splitlines():
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, val = line.split("=", 1)
                key = key.strip()
                val = val.strip()
                if len(val) >= 2 and ((val[0] == val[-1] == '"') or (val[0] == val[-1] == "'")):
                    val = val[1:-1]
                if key:
                    os.environ.setdefault(key, val)
        except OSError:
            continue


class Settings:
    def __init__(self) -> None:
        _load_dotenv_defaults()
        self.APP_DISPLAY_NAME: str = os.getenv("VERIDOC_BRAND_NAME", "PramaanLens AI")
        self.APP_SUBTITLE: str = "Document Intelligence & Forensics"
        self.APP_TAGLINE: str = "Verify with intelligence. Review with confidence."
        self.APP_NAME: str = f"{self.APP_DISPLAY_NAME} — {self.APP_SUBTITLE}"
        self.APP_VERSION: str = "2.0.0"

        self.DATA_DIR: Path = Path(os.getenv("VERIDOC_DATA_DIR") or (BACKEND_ROOT / "data"))
        self.EVIDENCE_DIR: Path = self.DATA_DIR / "evidence"
        self.FORENSICS_DIR: Path = self.DATA_DIR / "forensics"
        self.DB_PATH: Path = Path(os.getenv("VERIDOC_DB_PATH") or (self.DATA_DIR / "veridoc.db"))
        self.DEMO_MODE: bool = os.getenv("VERIDOC_DEMO_MODE", "0").strip().lower() in ("1", "true", "yes")
        self.ALLOW_WEB_BOOTSTRAP: bool = os.getenv("VERIDOC_ALLOW_WEB_BOOTSTRAP", "1").strip().lower() in (
            "1",
            "true",
            "yes",
        )

        # Storage backend selection ("sqlite" default local mode, "supabase" hosted PostgreSQL + private buckets)
        raw_backend = (
            os.getenv("PRAMAAN_STORAGE_BACKEND")
            or os.getenv("VERIDOC_STORAGE_BACKEND")
            or "sqlite"
        ).strip().lower()
        if raw_backend not in ("sqlite", "supabase"):
            raise ValueError(f"Unsupported storage backend '{raw_backend}'. Expected 'sqlite' or 'supabase'.")
        self.STORAGE_BACKEND: str = raw_backend

        # Server-side-only Supabase configuration (NEVER exposed to frontend or /api/health)
        self.SUPABASE_URL: str = (os.getenv("SUPABASE_URL") or "").strip().rstrip("/")
        self.SUPABASE_SERVICE_ROLE_KEY: str = (os.getenv("SUPABASE_SERVICE_ROLE_KEY") or "").strip()
        self.SUPABASE_DB_URL: str = (os.getenv("SUPABASE_DB_URL") or "").strip()
        self.SUPABASE_EVIDENCE_BUCKET: str = (
            os.getenv("SUPABASE_EVIDENCE_BUCKET") or "pramaanlens-evidence"
        ).strip()
        self.SUPABASE_FORENSICS_BUCKET: str = (
            os.getenv("SUPABASE_FORENSICS_BUCKET") or "pramaanlens-forensics"
        ).strip()
        self.AUTO_MIGRATE_SUPABASE: bool = os.getenv("PRAMAAN_AUTO_MIGRATE", "0").strip().lower() in (
            "1",
            "true",
            "yes",
        )

        self.MAX_UPLOAD_MB: int = int(os.getenv("MAX_UPLOAD_MB", "10"))
        self.MAX_IMAGE_PIXELS: int = int(os.getenv("MAX_IMAGE_PIXELS", "40000000"))

        self.ALLOWED_EXTENSIONS: frozenset[str] = frozenset({".jpg", ".jpeg", ".png"})
        self.ALLOWED_PIL_FORMATS: frozenset[str] = frozenset({"JPEG", "PNG"})

        self.ALLOWED_ORIGINS: list[str] = [
            origin.strip()
            for origin in os.getenv(
                "ALLOWED_ORIGINS",
                "http://localhost:5173,http://127.0.0.1:5173",
            ).split(",")
            if origin.strip()
        ]

        # Phase 9A Authentication & Session Hardening
        self.SESSION_TTL_MINUTES: int = int(os.getenv("VERIDOC_SESSION_TTL_MINUTES", "480"))
        self.SESSION_TTL_SECONDS: int = int(
            os.getenv("VERIDOC_SESSION_TTL_SECONDS", str(self.SESSION_TTL_MINUTES * 60))
        )
        self.LOGIN_RATE_LIMIT_MAX: int = int(os.getenv("VERIDOC_LOGIN_MAX_ATTEMPTS", "5"))
        self.LOGIN_RATE_LIMIT_WINDOW_SEC: int = int(os.getenv("VERIDOC_LOGIN_WINDOW_SEC", "300"))
        self.LOGIN_LOCKOUT_SEC: int = int(os.getenv("VERIDOC_LOGIN_LOCKOUT_SEC", "180"))
        self.SESSION_COOKIE_NAME: str = "pramaanlens_session"
        self.CSRF_COOKIE_NAME: str = "pramaanlens_csrf"
        self.COOKIE_SECURE: bool = os.getenv("VERIDOC_COOKIE_SECURE", "0").strip().lower() in ("1", "true", "yes")
        self.PUBLIC_DEMO_ENABLED: bool = os.getenv("VERIDOC_PUBLIC_DEMO_ENABLED", "0").strip().lower() in (
            "1",
            "true",
            "yes",
        )
        self.PUBLIC_DEMO_ADMIN_USERNAME: str = os.getenv("VERIDOC_PUBLIC_DEMO_ADMIN_USER", "demo_admin").strip() or "demo_admin"
        self.PUBLIC_DEMO_ADMIN_PASSWORD: str = os.getenv("VERIDOC_PUBLIC_DEMO_ADMIN_PASS", "PramaanDemo-Admin2027!").strip() or "PramaanDemo-Admin2027!"
        self.PUBLIC_DEMO_OFFICER_USERNAME: str = os.getenv("VERIDOC_PUBLIC_DEMO_OFFICER_USER", "demo_officer").strip() or "demo_officer"
        self.PUBLIC_DEMO_OFFICER_PASSWORD: str = os.getenv("VERIDOC_PUBLIC_DEMO_OFFICER_PASS", "PramaanDemo-Officer2027!").strip() or "PramaanDemo-Officer2027!"
        self.PUBLIC_DEMO_REVIEWER_USERNAME: str = os.getenv("VERIDOC_PUBLIC_DEMO_REVIEWER_USER", "demo_reviewer").strip() or "demo_reviewer"
        self.PUBLIC_DEMO_REVIEWER_PASSWORD: str = os.getenv("VERIDOC_PUBLIC_DEMO_REVIEWER_PASS", "PramaanDemo-Reviewer2027!").strip() or "PramaanDemo-Reviewer2027!"
        self.PUBLIC_DEMO_USERNAME: str = self.PUBLIC_DEMO_REVIEWER_USERNAME
        self.PUBLIC_DEMO_PASSWORD: str = self.PUBLIC_DEMO_REVIEWER_PASSWORD
        raw_demo_ids = os.getenv("VERIDOC_PUBLIC_DEMO_CASE_IDS", "").strip()
        self.PUBLIC_DEMO_ALLOWED_CASE_IDS: tuple[str, ...] = tuple(
            cid.strip() for cid in raw_demo_ids.split(",") if cid.strip()
        )

    def validate_supabase_config(self) -> None:
        missing = []
        if not self.SUPABASE_URL:
            missing.append("SUPABASE_URL")
        if not self.SUPABASE_SERVICE_ROLE_KEY:
            missing.append("SUPABASE_SERVICE_ROLE_KEY")
        if not self.SUPABASE_DB_URL:
            missing.append("SUPABASE_DB_URL")
        if missing:
            raise RuntimeError(
                f"Supabase storage backend selected, but required server-side environment variables are missing: {', '.join(missing)}"
            )


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.DATA_DIR.mkdir(parents=True, exist_ok=True)
    settings.EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    settings.FORENSICS_DIR.mkdir(parents=True, exist_ok=True)
    return settings
