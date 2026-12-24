"""Shared storage constants and deterministic SHA-256 audit hash helpers."""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone

GENESIS_AUDIT_HASH = hashlib.sha256(b"VERIDOC_AI_AUDIT_GENESIS_V1").hexdigest()


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def compute_audit_event_hash(
    *,
    prev_hash: str,
    seq_index: int,
    session_id: str | None,
    event_type: str,
    actor: str,
    status: str,
    detail_json: str,
    created_at: str,
) -> str:
    payload = "|".join([
        prev_hash,
        str(seq_index),
        session_id or "",
        event_type,
        actor,
        status,
        detail_json,
        created_at,
    ])
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
