"""FastAPI authentication, CSRF enforcement, and RBAC dependencies (Phase 9A)."""
from __future__ import annotations

import hmac
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable

from fastapi import Depends, HTTPException, Request

from app.config import get_settings
from app.database import fetch_auth_session_with_user, revoke_auth_session
from app.modules.auth.service import (
    ROLE_ADMIN,
    ROLE_OFFICER,
    ROLE_REVIEWER,
    hash_session_token,
)


@dataclass(frozen=True)
class AuthenticatedUser:
    id: str
    username: str
    full_name: str
    role: str
    is_active: bool
    must_change_password: bool
    is_demo: bool
    session_token_hash: str
    csrf_token: str
    expires_at: str


def _resolve_session(request: Request) -> dict[str, Any] | None:
    settings = get_settings()
    raw_token = request.cookies.get(settings.SESSION_COOKIE_NAME)
    if not raw_token:
        return None
    token_hash = hash_session_token(raw_token)
    row = fetch_auth_session_with_user(token_hash)
    if not row:
        return None
    if row.get("revoked_at"):
        return None
    exp_dt = datetime.fromisoformat(row["expires_at"])
    if exp_dt <= datetime.now(timezone.utc):
        revoke_auth_session(token_hash)
        return None
    if not row.get("is_active"):
        return None
    if bool(row.get("is_demo", 0)) and not settings.DEMO_MODE and not settings.PUBLIC_DEMO_ENABLED:
        return None
    return row


def get_optional_user(request: Request) -> AuthenticatedUser | None:
    row = _resolve_session(request)
    if not row:
        return None
    return AuthenticatedUser(
        id=row["id"],
        username=row["username"],
        full_name=row["full_name"],
        role=row["role"],
        is_active=bool(row["is_active"]),
        must_change_password=bool(row.get("must_change_password", 0)),
        is_demo=bool(row.get("is_demo", 0)),
        session_token_hash=row["session_token_hash"],
        csrf_token=row["csrf_token"],
        expires_at=row["expires_at"],
    )


_PASSWORD_RESET_ALLOWED_PATHS = frozenset({
    "/api/auth/me",
    "/api/auth/logout",
    "/api/auth/change-password",
})


def get_current_user(request: Request) -> AuthenticatedUser:
    user = get_optional_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Authentication required or session expired.")

    if request.method in ("POST", "PATCH", "PUT", "DELETE"):
        settings = get_settings()
        header_csrf = request.headers.get("X-CSRF-Token") or ""
        cookie_csrf = request.cookies.get(settings.CSRF_COOKIE_NAME) or ""
        if (
            not header_csrf
            or not hmac.compare_digest(header_csrf, user.csrf_token)
            or (cookie_csrf and not hmac.compare_digest(cookie_csrf, user.csrf_token))
        ):
            raise HTTPException(status_code=403, detail="CSRF verification failed.")

    if user.must_change_password and request.url.path not in _PASSWORD_RESET_ALLOWED_PATHS:
        raise HTTPException(
            status_code=403,
            detail="Password change required before accessing protected workstation operations.",
        )

    return user


def require_roles(*allowed_roles: str) -> Callable[[AuthenticatedUser], AuthenticatedUser]:
    def _dep(user: AuthenticatedUser = Depends(get_current_user)) -> AuthenticatedUser:
        if user.role not in allowed_roles:
            raise HTTPException(
                status_code=403,
                detail=f"Insufficient permissions for role '{user.role}'.",
            )
        return user

    return _dep


def is_restricted_public_demo(user: AuthenticatedUser | None) -> bool:
    """True when authenticated as a restricted public demo showcase account outside isolated DEMO_MODE."""
    return bool(user and user.is_demo and not get_settings().DEMO_MODE)


def assert_non_public_demo(
    user: AuthenticatedUser,
    detail: str = "Public demonstration accounts cannot perform write or administrative mutations.",
) -> None:
    """Reject destructive, administrative, or case-mutating endpoints for public demo accounts."""
    if is_restricted_public_demo(user):
        raise HTTPException(status_code=403, detail=detail)


def assert_case_access(bundle: dict[str, Any], user: AuthenticatedUser, *, action: str = "read") -> None:
    """Enforce role and per-case ownership permissions."""
    if is_restricted_public_demo(user):
        from app.modules.demo.library import is_approved_public_demo_case

        sess = bundle.get("session") or {}
        if not is_approved_public_demo_case(sess.get("id"), sess.get("sha256_hash")):
            raise HTTPException(
                status_code=403,
                detail="Public demonstration access is restricted to verified allowlisted demo cases.",
            )
        if action not in ("read", "report"):
            raise HTTPException(
                status_code=403,
                detail="Public demonstration account has read-only inspection permissions.",
            )
        return

    owner_id = bundle["session"].get("created_by_user_id")

    if user.role == ROLE_ADMIN:
        return

    if user.role == ROLE_REVIEWER:
        if action in ("read", "review", "report"):
            return
        raise HTTPException(
            status_code=403,
            detail="Reviewer accounts have read and review permissions only.",
        )

    if user.role == ROLE_OFFICER:
        if action == "review":
            raise HTTPException(
                status_code=403,
                detail="Only reviewers or administrators may record formal officer review decisions.",
            )
        if owner_id != user.id:
            raise HTTPException(
                status_code=403,
                detail="Access denied: screening case belongs to another user or is unassigned.",
            )
        return

    raise HTTPException(status_code=403, detail="Unauthorized role.")
