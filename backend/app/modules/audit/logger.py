"""Phase 3 tamper-evident SHA-256 hash-chained audit logging and evidence integrity verification."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from app.config import get_settings
from app.database import (
    GENESIS_AUDIT_HASH,
    compute_audit_event_hash,
    fetch_all_audit_rows_asc,
    fetch_all_session_evidence_rows,
    fetch_audit_events,
    fetch_recent_sessions,
    fetch_session_row,
    record_audit_event,
)
from app.models.schemas import AuditEventItem
from app.storage.evidence_store import is_supabase_uri, read_evidence_bytes


def log_audit_event(
    *,
    event_type: str,
    status: str,
    detail: dict[str, Any],
    session_id: str | None = None,
    actor: str = "local_operator",
) -> int:
    return record_audit_event(
        event_type=event_type,
        status=status,
        detail=detail,
        session_id=session_id,
        actor=actor,
    )


_REDACTED_PUBLIC_DEMO_EVENT_PREFIXES = (
    "AUTH_",
    "USER_",
    "ADMIN_",
    "DEMO_ACCOUNTS_",
    "PUBLIC_DEMO_",
    "UPLOAD_REJECTED",
)


def get_audit_events(
    session_id: str | None = None,
    limit: int = 50,
    *,
    owner_user_id: str | None = None,
    public_demo_only: bool = False,
) -> list[AuditEventItem]:
    if public_demo_only:
        from app.modules.demo.library import is_approved_public_demo_case

        demo_rows = fetch_recent_sessions(limit=200, owner_user_id=None)
        approved_ids = {
            r["id"] for r in demo_rows if is_approved_public_demo_case(r.get("id"), r.get("sha256_hash"))
        }
        if session_id and session_id not in approved_ids:
            return []
        rows = fetch_audit_events(session_id=session_id, limit=max(limit * 4, 200), owner_user_id=None)
        scoped_items: list[AuditEventItem] = []
        for r in rows:
            sid = r.get("session_id")
            evt_type = str(r.get("event_type") or "")
            if not sid or sid not in approved_ids:
                continue
            if evt_type.startswith(_REDACTED_PUBLIC_DEMO_EVENT_PREFIXES):
                continue
            raw_actor = str(r.get("actor") or "")
            masked_actor = (
                "system"
                if raw_actor in ("system", "system_bootstrap", "demo_seeder")
                else "demo_operator"
            )
            scoped_items.append(
                AuditEventItem(
                    id=r["id"],
                    session_id=sid,
                    event_type=evt_type,
                    actor=masked_actor,
                    status=r["status"],
                    detail=json.loads(r["detail_json"]) if r["detail_json"] else {},
                    seq_index=r.get("seq_index"),
                    prev_hash=r.get("prev_hash"),
                    event_hash=r.get("event_hash"),
                    created_at=r["created_at"],
                )
            )
            if len(scoped_items) >= limit:
                break
        return scoped_items

    rows = fetch_audit_events(session_id=session_id, limit=limit, owner_user_id=owner_user_id)
    return [
        AuditEventItem(
            id=r["id"],
            session_id=r["session_id"],
            event_type=r["event_type"],
            actor=r["actor"],
            status=r["status"],
            detail=json.loads(r["detail_json"]) if r["detail_json"] else {},
            seq_index=r.get("seq_index"),
            prev_hash=r.get("prev_hash"),
            event_hash=r.get("event_hash"),
            created_at=r["created_at"],
        )
        for r in rows
    ]


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_evidence_for_session(session_id: str) -> dict[str, Any]:
    bundle = fetch_session_row(session_id)
    if not bundle:
        return {"session_id": session_id, "valid": False, "reason": "Session not found"}
    s = bundle["session"]
    ev_path = s["evidence_path"]
    if is_supabase_uri(ev_path):
        try:
            raw, _ = read_evidence_bytes(ev_path)
        except HTTPException:
            return {"session_id": session_id, "valid": False, "reason": "Preserved evidence file missing in private storage"}
        actual = hashlib.sha256(raw).hexdigest()
    else:
        path = Path(ev_path)
        if not path.is_file():
            return {"session_id": session_id, "valid": False, "reason": "Preserved evidence file missing on disk"}
        actual = _sha256_file(path)
    expected = s["sha256_hash"]
    return {
        "session_id": session_id,
        "valid": actual == expected,
        "expected_sha256": expected,
        "actual_sha256": actual,
        "reason": "Preserved evidence file matches stored SHA-256." if actual == expected else "Evidence file SHA-256 mismatch!",
    }


def verify_audit_and_evidence_integrity(
    *,
    check_evidence: bool = True,
    single_session_id: str | None = None,
    preloaded_evidence_bytes: bytes | None = None,
    public_demo_only: bool = False,
) -> dict[str, Any]:
    """Verify the SHA-256 audit hash chain and preserved evidence files."""
    rows = fetch_all_audit_rows_asc()
    expected_prev = GENESIS_AUDIT_HASH
    expected_seq = 1
    chain_valid = True
    broken_at_id: int | None = None
    broken_reason: str | None = None

    for row in rows:
        seq = row.get("seq_index")
        prev_h = row.get("prev_hash")
        evt_h = row.get("event_hash")

        if seq != expected_seq:
            chain_valid = False
            broken_at_id = row["id"]
            broken_reason = f"Sequence gap or reorder at event id={row['id']}: expected seq {expected_seq}, found {seq}."
            break

        if prev_h != expected_prev:
            chain_valid = False
            broken_at_id = row["id"]
            broken_reason = f"Previous hash link broken at event id={row['id']} (seq {seq})."
            break

        recomputed = compute_audit_event_hash(
            prev_hash=prev_h,
            seq_index=seq,
            session_id=row.get("session_id"),
            event_type=row["event_type"],
            actor=row["actor"],
            status=row["status"],
            detail_json=row["detail_json"],
            created_at=row["created_at"],
        )
        if evt_h != recomputed:
            chain_valid = False
            broken_at_id = row["id"]
            broken_reason = f"Audit payload hash mismatch at event id={row['id']} (seq {seq}): record was modified after logging."
            break

        expected_prev = evt_h
        expected_seq += 1

    evidence_mismatches: list[dict[str, str]] = []
    evidence_checked = 0
    if check_evidence:
        evidence_rows = fetch_all_session_evidence_rows()
        if public_demo_only:
            from app.modules.demo.library import is_approved_public_demo_case

            evidence_rows = [
                er for er in evidence_rows if is_approved_public_demo_case(er.get("id"), er.get("sha256_hash"))
            ]
        if single_session_id is not None:
            evidence_rows = [er for er in evidence_rows if er["id"] == single_session_id]
        evidence_checked = len(evidence_rows)
        for er in evidence_rows:
            ev_path = er["evidence_path"]
            if single_session_id is not None and preloaded_evidence_bytes is not None and er["id"] == single_session_id:
                actual = hashlib.sha256(preloaded_evidence_bytes).hexdigest()
                if actual != er["sha256_hash"]:
                    evidence_mismatches.append({
                        "session_id": er["id"],
                        "reason": f"SHA-256 mismatch (stored {er['sha256_hash'][:12]} != storage {actual[:12]})",
                    })
                continue
            if is_supabase_uri(ev_path):
                try:
                    raw, _ = read_evidence_bytes(ev_path)
                    actual = hashlib.sha256(raw).hexdigest()
                    if actual != er["sha256_hash"]:
                        evidence_mismatches.append({
                            "session_id": er["id"],
                            "reason": f"SHA-256 mismatch (stored {er['sha256_hash'][:12]} != storage {actual[:12]})",
                        })
                except HTTPException:
                    evidence_mismatches.append({"session_id": er["id"], "reason": "Evidence file missing in private storage"})
            else:
                p = Path(ev_path)
                if not p.is_file():
                    evidence_mismatches.append({"session_id": er["id"], "reason": "Evidence file missing on disk"})
                else:
                    actual = _sha256_file(p)
                    if actual != er["sha256_hash"]:
                        evidence_mismatches.append({
                            "session_id": er["id"],
                            "reason": f"SHA-256 mismatch (stored {er['sha256_hash'][:12]} != disk {actual[:12]})",
                        })

    overall_valid = chain_valid and len(evidence_mismatches) == 0
    storage_label = (
        "Supabase PostgreSQL tamper-evident SHA-256 hash chain"
        if get_settings().STORAGE_BACKEND == "supabase"
        else "Local SQLite tamper-evident SHA-256 hash chain (not blockchain)"
    )
    return {
        "valid": overall_valid,
        "storage_type": storage_label,
        "chain_valid": chain_valid,
        "total_audit_events": len(rows),
        "genesis_hash": GENESIS_AUDIT_HASH,
        "latest_hash": rows[-1]["event_hash"] if rows else GENESIS_AUDIT_HASH,
        "broken_at_event_id": None if public_demo_only else broken_at_id,
        "broken_reason": (
            "Audit hash chain anomaly detected."
            if (public_demo_only and not chain_valid)
            else broken_reason
        ),
        "evidence_files_checked": evidence_checked,
        "evidence_mismatches": evidence_mismatches,
    }
