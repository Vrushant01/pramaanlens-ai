"""Phase 16 safe live Supabase verification, migration, private bucket setup, and role bootstrap.

Never prints secret values (SUPABASE_DB_URL, SUPABASE_SERVICE_ROLE_KEY, or passwords).
Refuses to touch any database containing tables or buckets belonging to another application.
"""
from __future__ import annotations

import os
import secrets
import sys
import uuid
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

from app.config import get_settings  # noqa: E402
from app.modules.auth.passwords import hash_password  # noqa: E402
from app.modules.auth.service import ROLE_ADMIN, ROLE_OFFICER, ROLE_REVIEWER  # noqa: E402
from app.storage import supabase_adapter  # noqa: E402
from app.storage.evidence_store import SupabaseObjectStorage  # noqa: E402

MIGRATIONS_DIR = BACKEND_ROOT / "supabase" / "migrations"


def _mask_host(supabase_url: str) -> str:
    clean = supabase_url.replace("https://", "").replace("http://", "")
    host = clean.split("/")[0]
    if "." in host:
        ref, rest = host.split(".", 1)
        masked_ref = f"{ref[:4]}***{ref[-3:]}" if len(ref) > 7 else "***"
        return f"{masked_ref}.{rest}"
    return "***"


def verify_project_identity_and_safety() -> dict:
    s = get_settings()
    if s.STORAGE_BACKEND != "supabase":
        raise RuntimeError(
            "PRAMAAN_STORAGE_BACKEND must be 'supabase' before running Phase 16 live setup."
        )
    s.validate_supabase_config()

    safety = supabase_adapter.inspect_target_project_safety()
    storage = SupabaseObjectStorage(s.SUPABASE_URL, s.SUPABASE_SERVICE_ROLE_KEY)
    buckets = storage.list_buckets()
    bucket_names = [b.get("name") or b.get("id") for b in buckets]
    expected_buckets = {s.SUPABASE_EVIDENCE_BUCKET, s.SUPABASE_FORENSICS_BUCKET}
    foreign_buckets = [b for b in bucket_names if b not in expected_buckets]

    if not safety["safe_for_pramaanlens"] or foreign_buckets:
        raise RuntimeError(
            "SAFETY STOP: Configured Supabase project appears to belong to another application "
            f"(foreign_tables={safety['foreign_tables']}, foreign_buckets={foreign_buckets}). "
            "Refusing to apply migrations or write records."
        )
    return {
        "project_host_masked": _mask_host(s.SUPABASE_URL),
        "existing_public_tables": safety["existing_public_tables"],
        "existing_buckets": bucket_names,
    }


def apply_migrations() -> list[str]:
    applied: list[str] = []
    with supabase_adapter._connect(autocommit=True) as conn:
        for fname in ("001_initial_schema.sql", "002_rls_and_private_storage.sql"):
            path = MIGRATIONS_DIR / fname
            sql_text = path.read_text(encoding="utf-8")
            conn.execute(sql_text)
            applied.append(fname)
    supabase_adapter.seed_synthetic_registry()
    return applied


def verify_schema_constraints_and_rls() -> dict:
    with supabase_adapter._connect() as conn:
        tbl_rows = conn.execute(
            """
            SELECT c.relname AS table_name, c.relrowsecurity AS rls_enabled
            FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = 'public' AND c.relkind = 'r'
            ORDER BY c.relname ASC
            """
        ).fetchall()
        idx_rows = conn.execute(
            """
            SELECT indexname
            FROM pg_indexes
            WHERE schemaname = 'public'
            ORDER BY indexname ASC
            """
        ).fetchall()
        constraint_rows = conn.execute(
            """
            SELECT conname, contype, conrelid::regclass::text AS table_name
            FROM pg_constraint
            WHERE connamespace = 'public'::regnamespace
            ORDER BY table_name, conname
            """
        ).fetchall()
        policy_rows = conn.execute(
            """
            SELECT tablename, policyname
            FROM pg_policies
            WHERE schemaname = 'public'
            ORDER BY tablename, policyname
            """
        ).fetchall()

    tables = {r["table_name"]: bool(r["rls_enabled"]) for r in tbl_rows}
    missing_tables = sorted(supabase_adapter.PRAMAAN_TABLES - set(tables.keys()))
    rls_disabled = sorted([t for t, enabled in tables.items() if not enabled])
    indexes = {r["indexname"] for r in idx_rows}
    required_indexes = {
        "idx_sessions_created",
        "idx_sessions_owner",
        "idx_audit_session",
        "idx_audit_seq",
        "idx_reviews_session",
        "idx_auth_sessions_user",
    }
    missing_indexes = sorted(required_indexes - indexes)
    policies_by_table = {r["tablename"]: r["policyname"] for r in policy_rows}
    missing_policies = sorted(supabase_adapter.PRAMAAN_TABLES - set(policies_by_table.keys()))

    return {
        "table_count": len(tables),
        "missing_tables": missing_tables,
        "rls_disabled": rls_disabled,
        "missing_indexes": missing_indexes,
        "constraint_count": len(constraint_rows),
        "missing_rls_policies": missing_policies,
    }


def ensure_and_verify_private_buckets() -> dict:
    s = get_settings()
    storage = SupabaseObjectStorage(s.SUPABASE_URL, s.SUPABASE_SERVICE_ROLE_KEY)
    ev = storage.ensure_private_bucket(
        s.SUPABASE_EVIDENCE_BUCKET,
        allowed_mime_types=["image/jpeg", "image/png"],
    )
    hm = storage.ensure_private_bucket(
        s.SUPABASE_FORENSICS_BUCKET,
        allowed_mime_types=["image/png"],
    )
    return {
        "evidence_bucket": {"name": ev.get("name"), "public": ev.get("public")},
        "forensics_bucket": {"name": hm.get("name"), "public": hm.get("public")},
    }


def bootstrap_roles_securely() -> dict:
    """Create standard application roles if absent without printing passwords."""
    created_roles: list[str] = []
    existing = {u["username"]: u for u in supabase_adapter.list_all_users()}

    specs = [
        (
            (os.getenv("PRAMAAN_BOOTSTRAP_ADMIN_USER") or "admin").strip().lower(),
            os.getenv("PRAMAAN_BOOTSTRAP_ADMIN_NAME") or "System Administrator",
            ROLE_ADMIN,
            os.getenv("PRAMAAN_BOOTSTRAP_ADMIN_PASS") or f"Admin-{secrets.token_urlsafe(12)}9!",
        ),
        (
            "officer_demo",
            "Screening Officer",
            ROLE_OFFICER,
            os.getenv("PRAMAAN_BOOTSTRAP_OFFICER_PASS") or f"Officer-{secrets.token_urlsafe(12)}9!",
        ),
        (
            "reviewer_demo",
            "Compliance Reviewer",
            ROLE_REVIEWER,
            os.getenv("PRAMAAN_BOOTSTRAP_REVIEWER_PASS") or f"Reviewer-{secrets.token_urlsafe(12)}9!",
        ),
    ]
    for uname, fname, role, pw in specs:
        if uname in existing:
            continue
        supabase_adapter.create_user_row(
            user_id=f"USR-{uuid.uuid4().hex[:10].upper()}",
            username=uname,
            full_name=fname,
            role=role,
            password_hash=hash_password(pw),
            is_active=True,
            must_change_password=True if role != ROLE_ADMIN and not os.getenv("PRAMAAN_BOOTSTRAP_OFFICER_PASS") else False,
            is_demo=False,
        )
        supabase_adapter.record_audit_event(
            event_type="ROLE_BOOTSTRAPPED",
            actor="phase16_setup",
            status="success",
            detail={"username": uname, "role": role},
        )
        created_roles.append(f"{uname}:{role}")
    return {"total_users": supabase_adapter.count_users(), "newly_bootstrapped": created_roles}


def main() -> int:
    get_settings.cache_clear()
    info = verify_project_identity_and_safety()
    print("Project safety check PASSED:", info)
    applied = apply_migrations()
    print("Applied migrations:", applied)
    schema = verify_schema_constraints_and_rls()
    print("Schema & RLS check:", schema)
    assert not schema["missing_tables"], schema
    assert not schema["rls_disabled"], schema
    assert not schema["missing_indexes"], schema
    assert not schema["missing_rls_policies"], schema
    buckets = ensure_and_verify_private_buckets()
    print("Private buckets verified:", buckets)
    assert buckets["evidence_bucket"]["public"] is False
    assert buckets["forensics_bucket"]["public"] is False
    roles = bootstrap_roles_securely()
    print("Roles status (secrets omitted):", roles)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
