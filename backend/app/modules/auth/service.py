"""Authentication, server-side sessions, rate limiting, and user administration service (Phase 9A)."""
from __future__ import annotations

import hashlib
import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException

from app.config import get_settings
from app.database import (
    clear_rate_limit_row,
    complete_login_tx,
    count_users,
    create_user_row,
    fetch_login_context,
    fetch_rate_limit_row,
    fetch_user_by_id,
    fetch_user_by_username,
    insert_auth_session,
    list_all_users,
    revoke_auth_session,
    revoke_user_auth_sessions,
    touch_user_login,
    update_user_password_row,
    update_user_role_row,
    update_user_status_row,
    upsert_rate_limit_row,
)
from app.modules.audit.logger import log_audit_event
from app.modules.auth.passwords import hash_password, validate_password_strength, verify_password

ROLE_ADMIN = "administrator"
ROLE_OFFICER = "screening_officer"
ROLE_REVIEWER = "reviewer"
VALID_ROLES = (ROLE_ADMIN, ROLE_OFFICER, ROLE_REVIEWER)


def hash_session_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _format_user_public(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "username": row["username"],
        "full_name": row["full_name"],
        "role": row["role"],
        "is_active": bool(row["is_active"]),
        "must_change_password": bool(row.get("must_change_password", 0)),
        "is_demo": bool(row.get("is_demo", 0)),
        "created_at": row.get("created_at"),
        "last_login_at": row.get("last_login_at"),
    }


def bootstrap_accounts_from_env() -> None:
    """Optionally bootstrap initial admin or isolated demo users strictly from environment variables (never hardcoded)."""
    settings = get_settings()
    if count_users() > 0:
        return

    if settings.DEMO_MODE:
        demo_specs = [
            ("demo_admin", "Demo Administrator", ROLE_ADMIN, os.getenv("PRAMAAN_DEMO_ADMIN_PASS")),
            ("demo_officer", "Demo Screening Officer", ROLE_OFFICER, os.getenv("PRAMAAN_DEMO_OFFICER_PASS")),
            ("demo_reviewer", "Demo Reviewer", ROLE_REVIEWER, os.getenv("PRAMAAN_DEMO_REVIEWER_PASS")),
        ]
        created = 0
        for uname, fname, role, pw in demo_specs:
            if pw and len(pw) >= 10:
                create_user_row(
                    user_id=f"USR-{uuid.uuid4().hex[:10].upper()}",
                    username=uname,
                    full_name=fname,
                    role=role,
                    password_hash=hash_password(pw),
                    is_active=True,
                    must_change_password=False,
                    is_demo=True,
                )
                created += 1
        if created:
            log_audit_event(
                event_type="DEMO_ACCOUNTS_BOOTSTRAPPED",
                actor="system_bootstrap",
                status="success",
                detail={"count": created, "demo_mode": True},
            )
        return

    # Standard workspace optional env bootstrap (zero hardcoded defaults)
    admin_user = (os.getenv("PRAMAAN_BOOTSTRAP_ADMIN_USER") or "").strip()
    admin_pass = os.getenv("PRAMAAN_BOOTSTRAP_ADMIN_PASS") or ""
    admin_name = (os.getenv("PRAMAAN_BOOTSTRAP_ADMIN_NAME") or "System Administrator").strip()
    if admin_user and admin_pass:
        validate_password_strength(admin_pass)
        created = create_user_row(
            user_id=f"USR-{uuid.uuid4().hex[:10].upper()}",
            username=admin_user,
            full_name=admin_name,
            role=ROLE_ADMIN,
            password_hash=hash_password(admin_pass),
            is_active=True,
        )
        log_audit_event(
            event_type="ADMIN_BOOTSTRAPPED",
            actor=created["username"],
            status="success",
            detail={"method": "env"},
        )


def bootstrap_first_admin(
    username: str,
    full_name: str,
    password: str,
    *,
    from_web: bool = True,
) -> dict[str, Any]:
    """One-time initial admin creation strictly when zero users exist."""
    settings = get_settings()
    if settings.DEMO_MODE:
        raise HTTPException(status_code=403, detail="First-run bootstrap endpoint is disabled in Demo Mode.")
    if from_web and not settings.ALLOW_WEB_BOOTSTRAP:
        raise HTTPException(
            status_code=403,
            detail=(
                "Web-based administrator bootstrap is disabled (VERIDOC_ALLOW_WEB_BOOTSTRAP=0). "
                "Provision initial administrator via backend/scripts/bootstrap_accounts.py --admin or PRAMAAN_BOOTSTRAP_ADMIN_* env vars."
            ),
        )
    if count_users() > 0:
        raise HTTPException(status_code=403, detail="Administrator bootstrap already completed.")

    clean_user = username.strip().lower()
    if len(clean_user) < 3:
        raise HTTPException(status_code=400, detail="Username must be at least 3 characters.")
    validate_password_strength(password)

    try:
        created = create_user_row(
            user_id=f"USR-{uuid.uuid4().hex[:10].upper()}",
            username=clean_user,
            full_name=full_name.strip() or "Administrator",
            role=ROLE_ADMIN,
            password_hash=hash_password(password),
            is_active=True,
            require_empty=True,
        )
    except ValueError as exc:
        if "BOOTSTRAP_ALREADY_COMPLETED" in str(exc):
            raise HTTPException(status_code=403, detail="Administrator bootstrap already completed.") from exc
        raise
    log_audit_event(
        event_type="ADMIN_BOOTSTRAPPED",
        actor=created["username"],
        status="success",
        detail={"method": "first_run_setup"},
    )
    return _format_user_public(created)


def _check_rate_limit_row(row: dict[str, Any] | None) -> None:
    if not row or not row.get("locked_until"):
        return
    locked_dt = datetime.fromisoformat(row["locked_until"])
    now = _utc_now()
    if locked_dt > now:
        retry_sec = max(1, int((locked_dt - now).total_seconds()))
        raise HTTPException(
            status_code=429,
            detail=f"Too many failed login attempts. Try again in {retry_sec} seconds.",
            headers={"Retry-After": str(retry_sec)},
        )


def _check_rate_limit(rate_key: str) -> None:
    _check_rate_limit_row(fetch_rate_limit_row(rate_key))


def _register_login_failure(rate_key: str, username: str, ip_address: str) -> None:
    settings = get_settings()
    now = _utc_now()
    row = fetch_rate_limit_row(rate_key)
    count = 1
    window_start = now
    if row:
        prev_start = datetime.fromisoformat(row["window_started_at"])
        if (now - prev_start).total_seconds() <= settings.LOGIN_RATE_LIMIT_WINDOW_SEC:
            count = int(row["failure_count"]) + 1
            window_start = prev_start

    locked_until: str | None = None
    if count >= settings.LOGIN_RATE_LIMIT_MAX:
        locked_until = (now + timedelta(seconds=settings.LOGIN_LOCKOUT_SEC)).isoformat()
        log_audit_event(
            event_type="AUTH_RATE_LIMITED",
            actor=username[:40] or "anonymous",
            status="blocked",
            detail={"failure_count": count, "ip_address": ip_address},
        )

    upsert_rate_limit_row(
        rate_key=rate_key,
        failure_count=count,
        window_started_at=window_start.isoformat(),
        locked_until=locked_until,
    )


def login_user(
    *,
    username: str,
    password: str,
    ip_address: str = "127.0.0.1",
    user_agent: str | None = None,
) -> dict[str, Any]:
    norm_user = (username or "").strip().lower()
    rate_key = f"{norm_user}|{ip_address}"
    user, rate_row = fetch_login_context(norm_user, rate_key)
    _check_rate_limit_row(rate_row)

    if not user or not verify_password(password, user["password_hash"]):
        _register_login_failure(rate_key, norm_user, ip_address)
        log_audit_event(
            event_type="AUTH_LOGIN_FAILED",
            actor=norm_user[:40] or "anonymous",
            status="denied",
            detail={"reason": "invalid_credentials", "ip_address": ip_address},
        )
        raise HTTPException(status_code=401, detail="Invalid username or password.")

    if not user["is_active"]:
        log_audit_event(
            event_type="AUTH_LOGIN_FAILED",
            actor=user["username"],
            status="denied",
            detail={"reason": "account_deactivated", "ip_address": ip_address},
        )
        raise HTTPException(status_code=403, detail="User account is deactivated. Contact an administrator.")

    settings = get_settings()
    if bool(user.get("is_demo", 0)) and not settings.DEMO_MODE and not settings.PUBLIC_DEMO_ENABLED:
        log_audit_event(
            event_type="AUTH_LOGIN_FAILED",
            actor=user["username"],
            status="denied",
            detail={"reason": "public_demo_disabled", "ip_address": ip_address},
        )
        raise HTTPException(status_code=403, detail="Public demonstration access is disabled on this deployment.")

    raw_token = secrets.token_urlsafe(32)
    csrf_token = secrets.token_urlsafe(24)
    token_hash = hash_session_token(raw_token)
    expires_at = (_utc_now() + timedelta(seconds=settings.SESSION_TTL_SECONDS)).isoformat()

    login_at = complete_login_tx(
        rate_key=rate_key,
        clear_rate_limit=rate_row is not None,
        session_token_hash=token_hash,
        csrf_token=csrf_token,
        user_id=user["id"],
        username=user["username"],
        role=user["role"],
        expires_at=expires_at,
        user_agent=(user_agent or "")[:180],
        ip_address=ip_address,
    )
    user_copy = {**user, "last_login_at": login_at}
    return {
        "session_token": raw_token,
        "csrf_token": csrf_token,
        "expires_at": expires_at,
        "user": _format_user_public(user_copy),
    }


def logout_session(*, session_token_hash: str, username: str) -> None:
    revoke_auth_session(session_token_hash)
    log_audit_event(
        event_type="AUTH_LOGOUT",
        actor=username,
        status="success",
        detail={},
    )


def change_user_password(
    *,
    user_id: str,
    username: str,
    current_password: str,
    new_password: str,
    current_session_hash: str,
) -> None:
    user = fetch_user_by_id(user_id)
    if not user or not verify_password(current_password, user["password_hash"]):
        log_audit_event(
            event_type="AUTH_PASSWORD_CHANGE_FAILED",
            actor=username,
            status="denied",
            detail={"reason": "wrong_current_password"},
        )
        raise HTTPException(status_code=400, detail="Current password is incorrect.")
    if current_password == new_password:
        raise HTTPException(status_code=400, detail="New password must differ from the current password.")

    validate_password_strength(new_password)
    update_user_password_row(user_id, hash_password(new_password), must_change_password=False)
    revoke_user_auth_sessions(user_id, except_token_hash=current_session_hash)
    log_audit_event(
        event_type="AUTH_PASSWORD_CHANGED",
        actor=username,
        status="success",
        detail={},
    )


# --- Administrator User Management ---


def admin_list_users(*, public_demo_only: bool = False) -> list[dict[str, Any]]:
    rows = list_all_users()
    if public_demo_only:
        settings = get_settings()
        allowed_usernames = {
            settings.PUBLIC_DEMO_ADMIN_USERNAME.strip().lower(),
            settings.PUBLIC_DEMO_OFFICER_USERNAME.strip().lower(),
            settings.PUBLIC_DEMO_REVIEWER_USERNAME.strip().lower(),
        }
        rows = [u for u in rows if bool(u.get("is_demo", 0)) and u["username"] in allowed_usernames]
    return [_format_user_public(u) for u in rows]


def admin_create_user(
    *,
    actor_username: str,
    username: str,
    full_name: str,
    role: str,
    password: str,
    is_active: bool = True,
) -> dict[str, Any]:
    clean_user = username.strip().lower()
    if len(clean_user) < 3:
        raise HTTPException(status_code=400, detail="Username must be at least 3 characters.")
    if role not in VALID_ROLES:
        raise HTTPException(status_code=400, detail=f"Invalid role '{role}'. Choose one of {VALID_ROLES}.")
    if fetch_user_by_username(clean_user):
        raise HTTPException(status_code=409, detail=f"Username '{clean_user}' already exists.")
    validate_password_strength(password)

    created = create_user_row(
        user_id=f"USR-{uuid.uuid4().hex[:10].upper()}",
        username=clean_user,
        full_name=full_name.strip() or clean_user,
        role=role,
        password_hash=hash_password(password),
        is_active=is_active,
        is_demo=get_settings().DEMO_MODE,
    )
    log_audit_event(
        event_type="USER_CREATED",
        actor=actor_username,
        status="success",
        detail={"target_user": created["username"], "role": role, "is_active": is_active},
    )
    return _format_user_public(created)


def admin_set_user_status(
    *,
    actor_id: str,
    actor_username: str,
    target_user_id: str,
    is_active: bool,
) -> dict[str, Any]:
    target = fetch_user_by_id(target_user_id)
    if not target:
        raise HTTPException(status_code=404, detail="User not found.")
    if target["id"] == actor_id and not is_active:
        raise HTTPException(status_code=400, detail="Administrators cannot deactivate their own active account.")

    updated = update_user_status_row(target_user_id, is_active)
    if not is_active:
        revoke_user_auth_sessions(target_user_id)
    log_audit_event(
        event_type="USER_STATUS_CHANGED",
        actor=actor_username,
        status="success",
        detail={"target_user": target["username"], "is_active": is_active},
    )
    return _format_user_public(updated)  # type: ignore[arg-type]


def admin_set_user_role(
    *,
    actor_id: str,
    actor_username: str,
    target_user_id: str,
    role: str,
) -> dict[str, Any]:
    if role not in VALID_ROLES:
        raise HTTPException(status_code=400, detail=f"Invalid role '{role}'. Choose one of {VALID_ROLES}.")
    target = fetch_user_by_id(target_user_id)
    if not target:
        raise HTTPException(status_code=404, detail="User not found.")
    if target["id"] == actor_id and role != ROLE_ADMIN:
        raise HTTPException(status_code=400, detail="Administrators cannot demote their own role.")

    updated = update_user_role_row(target_user_id, role)
    revoke_user_auth_sessions(target_user_id)
    log_audit_event(
        event_type="USER_ROLE_CHANGED",
        actor=actor_username,
        status="success",
        detail={"target_user": target["username"], "new_role": role},
    )
    return _format_user_public(updated)  # type: ignore[arg-type]


def admin_reset_user_password(
    *,
    actor_username: str,
    target_user_id: str,
    temporary_password: str,
) -> dict[str, Any]:
    target = fetch_user_by_id(target_user_id)
    if not target:
        raise HTTPException(status_code=404, detail="User not found.")
    validate_password_strength(temporary_password)
    update_user_password_row(target_user_id, hash_password(temporary_password), must_change_password=True)
    revoke_user_auth_sessions(target_user_id)
    log_audit_event(
        event_type="USER_PASSWORD_RESET",
        actor=actor_username,
        status="success",
        detail={"target_user": target["username"]},
    )
    return {"status": "password_reset", "username": target["username"], "must_change_password": True}


def _public_demo_role_specs() -> list[tuple[str, str, str, str, str]]:
    settings = get_settings()
    return [
        (
            settings.PUBLIC_DEMO_ADMIN_USERNAME.strip().lower(),
            "Demo Administrator (Showcase)",
            ROLE_ADMIN,
            "Administrator",
            settings.PUBLIC_DEMO_ADMIN_PASSWORD,
        ),
        (
            settings.PUBLIC_DEMO_OFFICER_USERNAME.strip().lower(),
            "Demo Screening Officer (Showcase)",
            ROLE_OFFICER,
            "Screening Officer",
            settings.PUBLIC_DEMO_OFFICER_PASSWORD,
        ),
        (
            settings.PUBLIC_DEMO_REVIEWER_USERNAME.strip().lower(),
            "Demo Reviewer (Showcase)",
            ROLE_REVIEWER,
            "Reviewer",
            settings.PUBLIC_DEMO_REVIEWER_PASSWORD,
        ),
    ]


def ensure_public_demo_accounts() -> list[dict[str, Any]]:
    """Create or verify the three dedicated restricted public demo showcase accounts."""
    settings = get_settings()
    if settings.DEMO_MODE or not settings.PUBLIC_DEMO_ENABLED:
        return []

    provisioned: list[dict[str, Any]] = []
    for uname, full_name, role, _title, pw in _public_demo_role_specs():
        if len(uname) < 3:
            raise ValueError(f"Public demo username '{uname}' must be at least 3 characters.")
        validate_password_strength(pw)
        existing = fetch_user_by_username(uname)
        if existing:
            if not bool(existing.get("is_demo", 0)):
                raise ValueError(f"Refusing to repurpose non-demo user '{uname}' as public demo account.")
            if existing["role"] != role:
                update_user_role_row(existing["id"], role)
            if not bool(existing.get("is_active", 0)):
                update_user_status_row(existing["id"], True)
            if not verify_password(pw, existing["password_hash"]) or bool(existing.get("must_change_password", 0)):
                update_user_password_row(existing["id"], hash_password(pw), must_change_password=False)
            refreshed = fetch_user_by_id(existing["id"]) or existing
            provisioned.append(_format_user_public(refreshed))
        else:
            created = create_user_row(
                user_id=f"USR-{uuid.uuid4().hex[:10].upper()}",
                username=uname,
                full_name=full_name,
                role=role,
                password_hash=hash_password(pw),
                is_active=True,
                must_change_password=False,
                is_demo=True,
            )
            log_audit_event(
                event_type="PUBLIC_DEMO_ACCOUNT_PROVISIONED",
                actor="system_bootstrap",
                status="success",
                detail={"username": created["username"], "role": created["role"], "restricted_public_demo": True},
            )
            provisioned.append(_format_user_public(created))
    return provisioned


def ensure_public_demo_account() -> dict[str, Any] | None:
    """Backwards-compatible helper returning the primary Reviewer public demo account."""
    accounts = ensure_public_demo_accounts()
    for acct in accounts:
        if acct["role"] == ROLE_REVIEWER:
            return acct
    return accounts[0] if accounts else None


def get_public_demo_autofill() -> dict[str, Any]:
    """Return intentionally public restricted demo showcase credentials when provisioned and enabled."""
    settings = get_settings()
    if settings.DEMO_MODE or not settings.PUBLIC_DEMO_ENABLED:
        return {"enabled": False}

    accounts: list[dict[str, str]] = []
    for uname, _full_name, role, title, pw in _public_demo_role_specs():
        row = fetch_user_by_username(uname)
        if row and bool(row.get("is_active", 0)) and bool(row.get("is_demo", 0)) and row["role"] == role:
            accounts.append(
                {
                    "role": role,
                    "title": title,
                    "username": row["username"],
                    "password": pw,
                }
            )
    if not accounts:
        return {"enabled": False}
    return {
        "enabled": True,
        "accounts": accounts,
    }


def deactivate_public_demo_account() -> dict[str, Any] | None:
    """Deactivate all public demo showcase accounts and revoke their active sessions."""
    settings = get_settings()
    usernames = [
        settings.PUBLIC_DEMO_ADMIN_USERNAME.strip().lower(),
        settings.PUBLIC_DEMO_OFFICER_USERNAME.strip().lower(),
        settings.PUBLIC_DEMO_REVIEWER_USERNAME.strip().lower(),
        "demo_visitor",
    ]
    last_deactivated: dict[str, Any] | None = None
    seen: set[str] = set()
    for uname in usernames:
        if not uname or uname in seen:
            continue
        seen.add(uname)
        existing = fetch_user_by_username(uname)
        if not existing or not bool(existing.get("is_demo", 0)):
            continue
        updated = update_user_status_row(existing["id"], False)
        revoke_user_auth_sessions(existing["id"])
        log_audit_event(
            event_type="PUBLIC_DEMO_ACCOUNT_DEACTIVATED",
            actor="system_bootstrap",
            status="success",
            detail={"username": existing["username"]},
        )
        last_deactivated = _format_user_public(updated)  # type: ignore[arg-type]
    return last_deactivated
