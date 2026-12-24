"""Supabase PostgreSQL storage adapter for PramaanLens AI hosted operation.

Keeps all database and service-role credentials strictly server-side.
Uses psycopg v3 with parameterized queries and PostgreSQL advisory locks
to guarantee serialized SHA-256 hash-chaining on audit_events.
"""
from __future__ import annotations

import json
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

import psycopg
from psycopg.rows import dict_row

from app.config import get_settings
from app.storage.common import GENESIS_AUDIT_HASH, compute_audit_event_hash, utc_now_iso

_AUDIT_CHAIN_LOCK_ID = 70421001
_MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "supabase" / "migrations"
_TLS = threading.local()


def _normalize_value(val: Any) -> Any:
    if isinstance(val, datetime):
        dt = val if val.tzinfo is not None else val.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat()
    if isinstance(val, (dict, list)):
        return json.dumps(val)
    return val


def _normalize_row(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {k: _normalize_value(v) for k, v in row.items()}


def _normalize_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{k: _normalize_value(v) for k, v in r.items()} for r in rows]


def _open_pg_connection(db_url: str, *, autocommit: bool) -> psycopg.Connection[Any]:
    return psycopg.connect(
        db_url,
        row_factory=dict_row,
        connect_timeout=10,
        prepare_threshold=None,
        autocommit=autocommit,
    )


@contextmanager
def _connect(*, autocommit: bool = False) -> Iterator[psycopg.Connection[Any]]:
    settings = get_settings()
    settings.validate_supabase_config()
    if autocommit:
        conn = _open_pg_connection(settings.SUPABASE_DB_URL, autocommit=True)
        try:
            yield conn
        finally:
            conn.close()
        return

    cache: dict[str, psycopg.Connection[Any]] = getattr(_TLS, "conns", {})
    _TLS.conns = cache
    conn = cache.get(settings.SUPABASE_DB_URL)
    if conn is None or conn.closed:
        conn = _open_pg_connection(settings.SUPABASE_DB_URL, autocommit=False)
        cache[settings.SUPABASE_DB_URL] = conn
    else:
        try:
            if conn.info.transaction_status != psycopg.pq.TransactionStatus.IDLE:
                conn.rollback()
        except Exception:
            try:
                conn.close()
            except Exception:
                pass
            conn = _open_pg_connection(settings.SUPABASE_DB_URL, autocommit=False)
            cache[settings.SUPABASE_DB_URL] = conn

    try:
        yield conn
        if not conn.closed and conn.info.transaction_status == psycopg.pq.TransactionStatus.INTRANS:
            conn.commit()
    except psycopg.OperationalError:
        try:
            conn.close()
        except Exception:
            pass
        cache.pop(settings.SUPABASE_DB_URL, None)
        raise
    except Exception:
        try:
            if not conn.closed:
                conn.rollback()
        except Exception:
            pass
        raise


PRAMAAN_TABLES: frozenset[str] = frozenset({
    "screening_sessions",
    "users",
    "auth_sessions",
    "login_rate_limits",
    "ocr_results",
    "document_metadata",
    "classification_results",
    "validation_results",
    "forensics_results",
    "risk_results",
    "human_reviews",
    "registry_results",
    "synthetic_registry_records",
    "audit_events",
})


def inspect_target_project_safety() -> dict[str, Any]:
    """Verify the target Supabase DB is either empty or exclusively PramaanLens AI (never another app)."""
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT tablename
            FROM pg_tables
            WHERE schemaname = 'public'
            ORDER BY tablename ASC
            """
        ).fetchall()
    existing_tables = [r["tablename"] for r in rows]
    foreign_tables = [t for t in existing_tables if t not in PRAMAAN_TABLES]
    return {
        "existing_public_tables": existing_tables,
        "foreign_tables": foreign_tables,
        "safe_for_pramaanlens": len(foreign_tables) == 0,
    }


def init_db() -> None:
    settings = get_settings()
    settings.validate_supabase_config()
    safety = inspect_target_project_safety()
    if not safety["safe_for_pramaanlens"]:
        raise RuntimeError(
            "Refusing to initialize Supabase schema: target public schema contains unrelated tables "
            f"({', '.join(safety['foreign_tables'])}). Verify SUPABASE_DB_URL points to the dedicated PramaanLens AI project."
        )
    if settings.AUTO_MIGRATE_SUPABASE:
        with _connect(autocommit=True) as conn:
            for name in ("001_initial_schema.sql", "002_rls_and_private_storage.sql"):
                sql_path = _MIGRATIONS_DIR / name
                if sql_path.is_file():
                    conn.execute(sql_path.read_text(encoding="utf-8"))
    else:
        with _connect() as conn:
            row = conn.execute(
                "SELECT to_regclass('public.screening_sessions') AS tbl"
            ).fetchone()
            if not row or not row.get("tbl"):
                raise RuntimeError(
                    "Supabase PostgreSQL schema is not initialized. "
                    "Apply backend/supabase/migrations/001_initial_schema.sql and "
                    "002_rls_and_private_storage.sql (or set PRAMAAN_AUTO_MIGRATE=1)."
                )
    seed_synthetic_registry()


def seed_synthetic_registry() -> None:
    from app.modules.registry.service import get_seed_registry_records

    seeds = get_seed_registry_records()
    rows = [
        (
            rec["record_id"],
            rec["document_type"],
            rec["keyed_id_hash"],
            rec["masked_identifier"],
            rec["holder_name"],
            rec["dob"],
            rec["nationality"],
            rec["expiry_date"],
            rec["synthetic_status"],
            rec["issuer_label"],
        )
        for rec in seeds
    ]
    with _connect() as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.executemany(
                    """
                    INSERT INTO synthetic_registry_records (
                        record_id, document_type, keyed_id_hash, masked_identifier,
                        holder_name, dob, nationality, expiry_date, synthetic_status, issuer_label
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (record_id) DO UPDATE SET
                        document_type = EXCLUDED.document_type,
                        keyed_id_hash = EXCLUDED.keyed_id_hash,
                        masked_identifier = EXCLUDED.masked_identifier,
                        holder_name = EXCLUDED.holder_name,
                        dob = EXCLUDED.dob,
                        nationality = EXCLUDED.nationality,
                        expiry_date = EXCLUDED.expiry_date,
                        synthetic_status = EXCLUDED.synthetic_status,
                        issuer_label = EXCLUDED.issuer_label
                    """,
                    rows,
                )


def lookup_registry_by_hash(keyed_id_hash: str) -> dict[str, Any] | None:
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM synthetic_registry_records WHERE keyed_id_hash = %s",
            (keyed_id_hash,),
        ).fetchone()
        return _normalize_row(row)


def list_registry_records_masked() -> list[dict[str, Any]]:
    from app.modules.reports.masking import mask_person_name

    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT record_id, document_type, masked_identifier, holder_name,
                   nationality, expiry_date, synthetic_status, issuer_label
            FROM synthetic_registry_records
            ORDER BY record_id ASC
            """
        ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            d = _normalize_row(r) or {}
            d["holder_name_masked"] = mask_person_name(d.pop("holder_name"))
            out.append(d)
        return out


def upsert_registry_result(session_id: str, registry_res: dict[str, Any]) -> None:
    with _connect() as conn:
        with conn.transaction():
            conn.execute(
                """
                INSERT INTO registry_results (session_id, status, record_id, result_json, created_at)
                VALUES (%s, %s, %s, %s::jsonb, %s)
                ON CONFLICT (session_id) DO UPDATE SET
                    status = EXCLUDED.status,
                    record_id = EXCLUDED.record_id,
                    result_json = EXCLUDED.result_json
                """,
                (
                    session_id,
                    registry_res["status"],
                    registry_res.get("record_id"),
                    json.dumps(registry_res),
                    utc_now_iso(),
                ),
            )


def count_sessions() -> int:
    with _connect() as conn:
        row = conn.execute("SELECT COUNT(*) AS cnt FROM screening_sessions").fetchone()
        return int(row["cnt"]) if row else 0


def clear_sessions_and_return_paths() -> list[str]:
    paths: list[str] = []
    with _connect() as conn:
        with conn.transaction():
            for r in conn.execute("SELECT evidence_path FROM screening_sessions").fetchall():
                if r.get("evidence_path"):
                    paths.append(r["evidence_path"])
            for r in conn.execute("SELECT heatmap_path FROM forensics_results").fetchall():
                if r.get("heatmap_path"):
                    paths.append(r["heatmap_path"])
            conn.execute("DELETE FROM screening_sessions")
    return paths


def insert_session(record: dict[str, Any]) -> None:
    now = utc_now_iso()
    with _connect() as conn:
        with conn.transaction():
            conn.execute(
                """
                INSERT INTO screening_sessions (
                    id, created_at, updated_at, status, doc_category_hint,
                    original_filename, content_type, file_size_bytes, sha256_hash,
                    evidence_path, image_width, image_height, quality_json, error_message,
                    created_by_user_id
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s)
                """,
                (
                    record["id"],
                    now,
                    now,
                    record["status"],
                    record["doc_category_hint"],
                    record["original_filename"],
                    record.get("content_type"),
                    record["file_size_bytes"],
                    record["sha256_hash"],
                    record["evidence_path"],
                    record.get("image_width"),
                    record.get("image_height"),
                    json.dumps(record["quality"]) if record.get("quality") is not None else None,
                    record.get("error_message"),
                    record.get("created_by_user_id"),
                ),
            )


def update_session_status(
    session_id: str,
    status: str,
    *,
    image_width: int | None = None,
    image_height: int | None = None,
    quality: dict[str, Any] | None = None,
    doc_category_hint: str | None = None,
    error_message: str | None = None,
) -> None:
    with _connect() as conn:
        with conn.transaction():
            conn.execute(
                """
                UPDATE screening_sessions
                SET status = %s,
                    updated_at = %s,
                    image_width = COALESCE(%s, image_width),
                    image_height = COALESCE(%s, image_height),
                    quality_json = COALESCE(%s::jsonb, quality_json),
                    doc_category_hint = COALESCE(%s, doc_category_hint),
                    error_message = %s
                WHERE id = %s
                """,
                (
                    status,
                    utc_now_iso(),
                    image_width,
                    image_height,
                    json.dumps(quality) if quality is not None else None,
                    doc_category_hint,
                    error_message,
                    session_id,
                ),
            )


def upsert_document_metadata(
    session_id: str,
    *,
    image_format: str,
    color_mode: str | None,
    exif_present: bool,
    exif_summary: dict[str, Any],
) -> None:
    with _connect() as conn:
        with conn.transaction():
            conn.execute(
                """
                INSERT INTO document_metadata (
                    session_id, image_format, color_mode, exif_present, exif_summary_json, created_at
                ) VALUES (%s, %s, %s, %s, %s::jsonb, %s)
                ON CONFLICT (session_id) DO UPDATE SET
                    image_format = EXCLUDED.image_format,
                    color_mode = EXCLUDED.color_mode,
                    exif_present = EXCLUDED.exif_present,
                    exif_summary_json = EXCLUDED.exif_summary_json
                """,
                (
                    session_id,
                    image_format,
                    color_mode,
                    bool(exif_present),
                    json.dumps(exif_summary),
                    utc_now_iso(),
                ),
            )


def upsert_ocr_result(
    session_id: str,
    *,
    engine_name: str,
    ocr_status: str,
    raw_text: str,
    mean_confidence: float,
    line_count: int,
    blocks: list[dict[str, Any]],
    structured_fields: dict[str, Any],
    processing_ms: int,
    note: str | None,
) -> None:
    with _connect() as conn:
        with conn.transaction():
            conn.execute(
                """
                INSERT INTO ocr_results (
                    session_id, engine_name, ocr_status, raw_text, mean_confidence,
                    line_count, blocks_json, structured_fields_json, processing_ms, note, created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s, %s, %s)
                ON CONFLICT (session_id) DO UPDATE SET
                    engine_name = EXCLUDED.engine_name,
                    ocr_status = EXCLUDED.ocr_status,
                    raw_text = EXCLUDED.raw_text,
                    mean_confidence = EXCLUDED.mean_confidence,
                    line_count = EXCLUDED.line_count,
                    blocks_json = EXCLUDED.blocks_json,
                    structured_fields_json = EXCLUDED.structured_fields_json,
                    processing_ms = EXCLUDED.processing_ms,
                    note = EXCLUDED.note
                """,
                (
                    session_id,
                    engine_name,
                    ocr_status,
                    raw_text,
                    mean_confidence,
                    line_count,
                    json.dumps(blocks),
                    json.dumps(structured_fields),
                    processing_ms,
                    note,
                    utc_now_iso(),
                ),
            )


def upsert_classification_result(session_id: str, classification: dict[str, Any]) -> None:
    with _connect() as conn:
        with conn.transaction():
            conn.execute(
                """
                INSERT INTO classification_results (
                    session_id, detected_type, final_type, classification_source,
                    confidence, ml_classifier_used, result_json, created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s)
                ON CONFLICT (session_id) DO UPDATE SET
                    detected_type = EXCLUDED.detected_type,
                    final_type = EXCLUDED.final_type,
                    classification_source = EXCLUDED.classification_source,
                    confidence = EXCLUDED.confidence,
                    ml_classifier_used = EXCLUDED.ml_classifier_used,
                    result_json = EXCLUDED.result_json
                """,
                (
                    session_id,
                    classification["detected_type"],
                    classification["final_type"],
                    classification["classification_source"],
                    classification["confidence"],
                    bool(classification.get("ml_classifier_used")),
                    json.dumps(classification),
                    utc_now_iso(),
                ),
            )


def upsert_validation_result(session_id: str, validation: dict[str, Any]) -> None:
    with _connect() as conn:
        with conn.transaction():
            conn.execute(
                """
                INSERT INTO validation_results (
                    session_id, document_type, overall_status, mrz_detected,
                    checks_passed, checks_failed, checks_warned, result_json, created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s)
                ON CONFLICT (session_id) DO UPDATE SET
                    document_type = EXCLUDED.document_type,
                    overall_status = EXCLUDED.overall_status,
                    mrz_detected = EXCLUDED.mrz_detected,
                    checks_passed = EXCLUDED.checks_passed,
                    checks_failed = EXCLUDED.checks_failed,
                    checks_warned = EXCLUDED.checks_warned,
                    result_json = EXCLUDED.result_json
                """,
                (
                    session_id,
                    validation["document_type"],
                    validation["overall_status"],
                    bool(validation.get("mrz_detected")),
                    validation["checks_passed"],
                    validation["checks_failed"],
                    validation["checks_warned"],
                    json.dumps(validation),
                    utc_now_iso(),
                ),
            )


def upsert_forensics_result(
    session_id: str,
    forensics: dict[str, Any],
    qr_analysis: dict[str, Any],
) -> None:
    with _connect() as conn:
        with conn.transaction():
            conn.execute(
                """
                INSERT INTO forensics_results (
                    session_id, overall_status, ela_status, heatmap_path,
                    result_json, qr_json, created_at
                ) VALUES (%s, %s, %s, %s, %s::jsonb, %s::jsonb, %s)
                ON CONFLICT (session_id) DO UPDATE SET
                    overall_status = EXCLUDED.overall_status,
                    ela_status = EXCLUDED.ela_status,
                    heatmap_path = EXCLUDED.heatmap_path,
                    result_json = EXCLUDED.result_json,
                    qr_json = EXCLUDED.qr_json
                """,
                (
                    session_id,
                    forensics["overall_status"],
                    forensics["ela_status"],
                    forensics.get("heatmap_path"),
                    json.dumps(forensics),
                    json.dumps(qr_analysis),
                    utc_now_iso(),
                ),
            )


def upsert_risk_and_face_summary(
    session_id: str,
    risk: dict[str, Any],
    face_verification: dict[str, Any],
) -> None:
    sanitized_face = {
        k: v
        for k, v in face_verification.items()
        if k not in ("portrait_preview_data_url", "embedding")
    }
    sanitized_face["persisted_biometrics"] = False
    with _connect() as conn:
        with conn.transaction():
            conn.execute(
                """
                INSERT INTO risk_results (
                    session_id, review_priority_score, category, completeness_ratio,
                    result_json, face_summary_json, created_at
                ) VALUES (%s, %s, %s, %s, %s::jsonb, %s::jsonb, %s)
                ON CONFLICT (session_id) DO UPDATE SET
                    review_priority_score = EXCLUDED.review_priority_score,
                    category = EXCLUDED.category,
                    completeness_ratio = EXCLUDED.completeness_ratio,
                    result_json = EXCLUDED.result_json,
                    face_summary_json = EXCLUDED.face_summary_json
                """,
                (
                    session_id,
                    risk["review_priority_score"],
                    risk["category"],
                    risk["evidence_completeness"]["ratio"],
                    json.dumps(risk),
                    json.dumps(sanitized_face),
                    utc_now_iso(),
                ),
            )


def insert_human_review(
    *,
    session_id: str,
    reviewer: str,
    decision: str,
    notes: str,
) -> dict[str, Any]:
    now = utc_now_iso()
    with _connect() as conn:
        with conn.transaction():
            row = conn.execute(
                """
                INSERT INTO human_reviews (session_id, reviewer, decision, notes, created_at)
                VALUES (%s, %s, %s, %s, %s)
                RETURNING id
                """,
                (session_id, reviewer, decision, notes, now),
            ).fetchone()
            review_id = int(row["id"])
    return {
        "id": review_id,
        "session_id": session_id,
        "reviewer": reviewer,
        "decision": decision,
        "notes": notes,
        "created_at": now,
    }


def record_audit_event(
    *,
    event_type: str,
    status: str,
    detail: dict[str, Any],
    session_id: str | None = None,
    actor: str = "local_operator",
) -> int:
    now = utc_now_iso()
    detail_json = json.dumps(detail, sort_keys=True)
    with _connect() as conn:
        with conn.transaction():
            conn.execute("SELECT pg_advisory_xact_lock(%s)", (_AUDIT_CHAIN_LOCK_ID,))
            last = conn.execute(
                "SELECT seq_index, event_hash FROM audit_events ORDER BY id DESC LIMIT 1"
            ).fetchone()
            seq_index = (int(last["seq_index"]) + 1) if (last and last["seq_index"] is not None) else 1
            prev_hash = last["event_hash"] if (last and last["event_hash"]) else GENESIS_AUDIT_HASH

            event_hash = compute_audit_event_hash(
                prev_hash=prev_hash,
                seq_index=seq_index,
                session_id=session_id,
                event_type=event_type,
                actor=actor,
                status=status,
                detail_json=detail_json,
                created_at=now,
            )
            row = conn.execute(
                """
                INSERT INTO audit_events (
                    seq_index, prev_hash, event_hash, session_id, event_type,
                    actor, status, detail_json, created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id
                """,
                (seq_index, prev_hash, event_hash, session_id, event_type, actor, status, detail_json, now),
            ).fetchone()
            return int(row["id"])


def delete_session_row(session_id: str) -> dict[str, Any] | None:
    with _connect() as conn:
        with conn.transaction():
            sess = conn.execute(
                "SELECT id, evidence_path FROM screening_sessions WHERE id = %s",
                (session_id,),
            ).fetchone()
            if not sess:
                return None
            forn = conn.execute(
                "SELECT heatmap_path FROM forensics_results WHERE session_id = %s",
                (session_id,),
            ).fetchone()
            conn.execute("DELETE FROM screening_sessions WHERE id = %s", (session_id,))
            return {
                "id": sess["id"],
                "evidence_path": sess["evidence_path"],
                "heatmap_path": forn["heatmap_path"] if forn else None,
            }


def fetch_session_row(session_id: str) -> dict[str, Any] | None:
    with _connect() as conn:
        row = conn.execute(
            """
            SELECT
                row_to_json(s) AS session_json,
                row_to_json(o) AS ocr_json,
                row_to_json(m) AS metadata_json,
                row_to_json(c) AS classification_json,
                row_to_json(v) AS validation_json,
                row_to_json(f) AS forensics_json,
                row_to_json(r) AS risk_json,
                row_to_json(rg) AS registry_json,
                COALESCE(
                    (
                        SELECT json_agg(hr ORDER BY hr.id DESC)
                        FROM human_reviews hr
                        WHERE hr.session_id = s.id
                    ),
                    '[]'::json
                ) AS reviews_json
            FROM screening_sessions s
            LEFT JOIN ocr_results o ON o.session_id = s.id
            LEFT JOIN document_metadata m ON m.session_id = s.id
            LEFT JOIN classification_results c ON c.session_id = s.id
            LEFT JOIN validation_results v ON v.session_id = s.id
            LEFT JOIN forensics_results f ON f.session_id = s.id
            LEFT JOIN risk_results r ON r.session_id = s.id
            LEFT JOIN registry_results rg ON rg.session_id = s.id
            WHERE s.id = %s
            """,
            (session_id,),
        ).fetchone()
        if not row or not row.get("session_json"):
            return None
        reviews_raw = row.get("reviews_json") or []
        return {
            "session": _normalize_row(row["session_json"]),
            "ocr": _normalize_row(row.get("ocr_json")),
            "metadata": _normalize_row(row.get("metadata_json")),
            "classification": _normalize_row(row.get("classification_json")),
            "validation": _normalize_row(row.get("validation_json")),
            "forensics": _normalize_row(row.get("forensics_json")),
            "risk": _normalize_row(row.get("risk_json")),
            "registry": _normalize_row(row.get("registry_json")),
            "reviews": _normalize_rows(reviews_raw),
        }


def fetch_session_artifact_meta(session_id: str) -> dict[str, Any] | None:
    with _connect() as conn:
        row = conn.execute(
            """
            SELECT s.id, s.original_filename, s.created_by_user_id, s.evidence_path, s.sha256_hash, f.heatmap_path
            FROM screening_sessions s
            LEFT JOIN forensics_results f ON f.session_id = s.id
            WHERE s.id = %s
            """,
            (session_id,),
        ).fetchone()
        return _normalize_row(row)


def insert_session_with_audit(
    record: dict[str, Any],
    *,
    actor: str,
    audit_detail: dict[str, Any],
) -> None:
    now = utc_now_iso()
    detail_json = json.dumps(audit_detail, sort_keys=True)
    with _connect() as conn:
        with conn.transaction():
            conn.execute(
                """
                INSERT INTO screening_sessions (
                    id, created_at, updated_at, status, doc_category_hint,
                    original_filename, content_type, file_size_bytes, sha256_hash,
                    evidence_path, image_width, image_height, quality_json, error_message,
                    created_by_user_id
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s)
                """,
                (
                    record["id"],
                    now,
                    now,
                    record["status"],
                    record["doc_category_hint"],
                    record["original_filename"],
                    record.get("content_type"),
                    record["file_size_bytes"],
                    record["sha256_hash"],
                    record["evidence_path"],
                    record.get("image_width"),
                    record.get("image_height"),
                    json.dumps(record["quality"]) if record.get("quality") is not None else None,
                    record.get("error_message"),
                    record.get("created_by_user_id"),
                ),
            )
            conn.execute("SELECT pg_advisory_xact_lock(%s)", (_AUDIT_CHAIN_LOCK_ID,))
            last = conn.execute(
                "SELECT seq_index, event_hash FROM audit_events ORDER BY id DESC LIMIT 1"
            ).fetchone()
            seq_index = (int(last["seq_index"]) + 1) if (last and last["seq_index"] is not None) else 1
            prev_hash = last["event_hash"] if (last and last["event_hash"]) else GENESIS_AUDIT_HASH
            event_hash = compute_audit_event_hash(
                prev_hash=prev_hash,
                seq_index=seq_index,
                session_id=record["id"],
                event_type="EVIDENCE_UPLOADED",
                actor=actor,
                status="success",
                detail_json=detail_json,
                created_at=now,
            )
            conn.execute(
                """
                INSERT INTO audit_events (
                    seq_index, prev_hash, event_hash, session_id, event_type,
                    actor, status, detail_json, created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (seq_index, prev_hash, event_hash, record["id"], "EVIDENCE_UPLOADED", actor, "success", detail_json, now),
            )


def persist_screening_pipeline_results(
    *,
    session_id: str,
    metadata: dict[str, Any],
    ocr: dict[str, Any],
    classification: dict[str, Any],
    validation: dict[str, Any],
    registry: dict[str, Any],
    forensics: dict[str, Any],
    qr_analysis: dict[str, Any],
    risk: dict[str, Any],
    face_verification: dict[str, Any],
    final_status: str,
    image_width: int,
    image_height: int,
    quality: dict[str, Any],
    error_message: str | None,
    audit_event_type: str,
    audit_status: str,
    audit_actor: str,
    audit_detail: dict[str, Any],
) -> None:
    now = utc_now_iso()
    sanitized_face = {
        k: v
        for k, v in face_verification.items()
        if k not in ("portrait_preview_data_url", "embedding")
    }
    sanitized_face["persisted_biometrics"] = False
    detail_json = json.dumps(audit_detail, sort_keys=True)

    with _connect() as conn:
        with conn.transaction():
            conn.execute(
                """
                INSERT INTO document_metadata (
                    session_id, image_format, color_mode, exif_present, exif_summary_json, created_at
                ) VALUES (%s, %s, %s, %s, %s::jsonb, %s)
                ON CONFLICT (session_id) DO UPDATE SET
                    image_format = EXCLUDED.image_format,
                    color_mode = EXCLUDED.color_mode,
                    exif_present = EXCLUDED.exif_present,
                    exif_summary_json = EXCLUDED.exif_summary_json
                """,
                (session_id, metadata["image_format"], metadata.get("color_mode"), bool(metadata["exif_present"]), json.dumps(metadata["exif_summary"]), now),
            )
            conn.execute(
                """
                INSERT INTO ocr_results (
                    session_id, engine_name, ocr_status, raw_text, mean_confidence,
                    line_count, blocks_json, structured_fields_json, processing_ms, note, created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s, %s, %s)
                ON CONFLICT (session_id) DO UPDATE SET
                    engine_name = EXCLUDED.engine_name,
                    ocr_status = EXCLUDED.ocr_status,
                    raw_text = EXCLUDED.raw_text,
                    mean_confidence = EXCLUDED.mean_confidence,
                    line_count = EXCLUDED.line_count,
                    blocks_json = EXCLUDED.blocks_json,
                    structured_fields_json = EXCLUDED.structured_fields_json,
                    processing_ms = EXCLUDED.processing_ms,
                    note = EXCLUDED.note
                """,
                (
                    session_id,
                    ocr["engine_name"],
                    ocr["ocr_status"],
                    ocr["raw_text"],
                    ocr["mean_confidence"],
                    ocr["line_count"],
                    json.dumps(ocr["blocks"]),
                    json.dumps(ocr["structured_fields"]),
                    ocr["processing_ms"],
                    ocr.get("note"),
                    now,
                ),
            )
            conn.execute(
                """
                INSERT INTO classification_results (
                    session_id, detected_type, final_type, classification_source,
                    confidence, ml_classifier_used, result_json, created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s)
                ON CONFLICT (session_id) DO UPDATE SET
                    detected_type = EXCLUDED.detected_type,
                    final_type = EXCLUDED.final_type,
                    classification_source = EXCLUDED.classification_source,
                    confidence = EXCLUDED.confidence,
                    ml_classifier_used = EXCLUDED.ml_classifier_used,
                    result_json = EXCLUDED.result_json
                """,
                (
                    session_id,
                    classification["detected_type"],
                    classification["final_type"],
                    classification["classification_source"],
                    classification["confidence"],
                    bool(classification.get("ml_classifier_used")),
                    json.dumps(classification),
                    now,
                ),
            )
            conn.execute(
                """
                INSERT INTO validation_results (
                    session_id, document_type, overall_status, mrz_detected,
                    checks_passed, checks_failed, checks_warned, result_json, created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s)
                ON CONFLICT (session_id) DO UPDATE SET
                    document_type = EXCLUDED.document_type,
                    overall_status = EXCLUDED.overall_status,
                    mrz_detected = EXCLUDED.mrz_detected,
                    checks_passed = EXCLUDED.checks_passed,
                    checks_failed = EXCLUDED.checks_failed,
                    checks_warned = EXCLUDED.checks_warned,
                    result_json = EXCLUDED.result_json
                """,
                (
                    session_id,
                    validation["document_type"],
                    validation["overall_status"],
                    bool(validation.get("mrz_detected")),
                    validation["checks_passed"],
                    validation["checks_failed"],
                    validation["checks_warned"],
                    json.dumps(validation),
                    now,
                ),
            )
            conn.execute(
                """
                INSERT INTO registry_results (session_id, status, record_id, result_json, created_at)
                VALUES (%s, %s, %s, %s::jsonb, %s)
                ON CONFLICT (session_id) DO UPDATE SET
                    status = EXCLUDED.status,
                    record_id = EXCLUDED.record_id,
                    result_json = EXCLUDED.result_json
                """,
                (session_id, registry["status"], registry.get("record_id"), json.dumps(registry), now),
            )
            conn.execute(
                """
                INSERT INTO forensics_results (
                    session_id, overall_status, ela_status, heatmap_path,
                    result_json, qr_json, created_at
                ) VALUES (%s, %s, %s, %s, %s::jsonb, %s::jsonb, %s)
                ON CONFLICT (session_id) DO UPDATE SET
                    overall_status = EXCLUDED.overall_status,
                    ela_status = EXCLUDED.ela_status,
                    heatmap_path = EXCLUDED.heatmap_path,
                    result_json = EXCLUDED.result_json,
                    qr_json = EXCLUDED.qr_json
                """,
                (session_id, forensics["overall_status"], forensics["ela_status"], forensics.get("heatmap_path"), json.dumps(forensics), json.dumps(qr_analysis), now),
            )
            conn.execute(
                """
                INSERT INTO risk_results (
                    session_id, review_priority_score, category, completeness_ratio,
                    result_json, face_summary_json, created_at
                ) VALUES (%s, %s, %s, %s, %s::jsonb, %s::jsonb, %s)
                ON CONFLICT (session_id) DO UPDATE SET
                    review_priority_score = EXCLUDED.review_priority_score,
                    category = EXCLUDED.category,
                    completeness_ratio = EXCLUDED.completeness_ratio,
                    result_json = EXCLUDED.result_json,
                    face_summary_json = EXCLUDED.face_summary_json
                """,
                (session_id, risk["review_priority_score"], risk["category"], risk["evidence_completeness"]["ratio"], json.dumps(risk), json.dumps(sanitized_face), now),
            )
            conn.execute(
                """
                UPDATE screening_sessions
                SET status = %s,
                    updated_at = %s,
                    image_width = %s,
                    image_height = %s,
                    quality_json = %s::jsonb,
                    error_message = %s
                WHERE id = %s
                """,
                (final_status, now, image_width, image_height, json.dumps(quality), error_message, session_id),
            )
            conn.execute("SELECT pg_advisory_xact_lock(%s)", (_AUDIT_CHAIN_LOCK_ID,))
            last = conn.execute(
                "SELECT seq_index, event_hash FROM audit_events ORDER BY id DESC LIMIT 1"
            ).fetchone()
            seq_index = (int(last["seq_index"]) + 1) if (last and last["seq_index"] is not None) else 1
            prev_hash = last["event_hash"] if (last and last["event_hash"]) else GENESIS_AUDIT_HASH
            event_hash = compute_audit_event_hash(
                prev_hash=prev_hash,
                seq_index=seq_index,
                session_id=session_id,
                event_type=audit_event_type,
                actor=audit_actor,
                status=audit_status,
                detail_json=detail_json,
                created_at=now,
            )
            conn.execute(
                """
                INSERT INTO audit_events (
                    seq_index, prev_hash, event_hash, session_id, event_type,
                    actor, status, detail_json, created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (seq_index, prev_hash, event_hash, session_id, audit_event_type, audit_actor, audit_status, detail_json, now),
            )


def fetch_recent_sessions(
    limit: int = 25,
    *,
    owner_user_id: str | None = None,
) -> list[dict[str, Any]]:
    with _connect() as conn:
        where_clause = "WHERE s.created_by_user_id = %s" if owner_user_id is not None else ""
        params: tuple[Any, ...] = (owner_user_id, limit) if owner_user_id is not None else (limit,)
        rows = conn.execute(
            f"""
            SELECT s.id, s.created_at, s.status, s.doc_category_hint, s.original_filename,
                   s.file_size_bytes, s.sha256_hash, s.created_by_user_id,
                   o.ocr_status, o.mean_confidence, o.line_count,
                   c.final_type AS detected_document_type,
                   v.overall_status AS validation_status,
                   f.overall_status AS forensics_status,
                   r.review_priority_score,
                   r.category AS risk_category,
                   rg.status AS registry_status
            FROM screening_sessions s
            LEFT JOIN ocr_results o ON o.session_id = s.id
            LEFT JOIN classification_results c ON c.session_id = s.id
            LEFT JOIN validation_results v ON v.session_id = s.id
            LEFT JOIN forensics_results f ON f.session_id = s.id
            LEFT JOIN risk_results r ON r.session_id = s.id
            LEFT JOIN registry_results rg ON rg.session_id = s.id
            {where_clause}
            ORDER BY s.created_at DESC
            LIMIT %s
            """,
            params,
        ).fetchall()
        return _normalize_rows(rows)


def fetch_audit_events(
    session_id: str | None = None,
    limit: int = 50,
    *,
    owner_user_id: str | None = None,
) -> list[dict[str, Any]]:
    with _connect() as conn:
        if owner_user_id is not None:
            if session_id:
                rows = conn.execute(
                    """
                    SELECT a.* FROM audit_events a
                    INNER JOIN screening_sessions s ON s.id = a.session_id
                    WHERE a.session_id = %s AND s.created_by_user_id = %s
                    ORDER BY a.id DESC LIMIT %s
                    """,
                    (session_id, owner_user_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT a.* FROM audit_events a
                    INNER JOIN screening_sessions s ON s.id = a.session_id
                    WHERE s.created_by_user_id = %s
                    ORDER BY a.id DESC LIMIT %s
                    """,
                    (owner_user_id, limit),
                ).fetchall()
        elif session_id:
            rows = conn.execute(
                "SELECT * FROM audit_events WHERE session_id = %s ORDER BY id DESC LIMIT %s",
                (session_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM audit_events ORDER BY id DESC LIMIT %s",
                (limit,),
            ).fetchall()
        return _normalize_rows(rows)


def count_users() -> int:
    with _connect() as conn:
        row = conn.execute("SELECT COUNT(*) AS cnt FROM users").fetchone()
        return int(row["cnt"]) if row else 0


def create_user_row(
    *,
    user_id: str,
    username: str,
    full_name: str,
    role: str,
    password_hash: str,
    is_active: bool = True,
    must_change_password: bool = False,
    is_demo: bool = False,
    require_empty: bool = False,
) -> dict[str, Any]:
    now = utc_now_iso()
    norm_user = username.strip().lower()
    with _connect() as conn:
        with conn.transaction():
            if require_empty:
                conn.execute("SELECT pg_advisory_xact_lock(%s)", (_AUDIT_CHAIN_LOCK_ID + 1,))
                cnt_row = conn.execute("SELECT COUNT(*) AS cnt FROM users").fetchone()
                if cnt_row and int(cnt_row["cnt"]) > 0:
                    raise ValueError("BOOTSTRAP_ALREADY_COMPLETED")
            conn.execute(
                """
                INSERT INTO users (
                    id, username, full_name, role, password_hash,
                    is_active, must_change_password, is_demo, created_at, updated_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    user_id,
                    norm_user,
                    full_name.strip(),
                    role,
                    password_hash,
                    bool(is_active),
                    bool(must_change_password),
                    bool(is_demo),
                    now,
                    now,
                ),
            )
    return fetch_user_by_id(user_id)  # type: ignore[return-value]


def fetch_user_by_username(username: str) -> dict[str, Any] | None:
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE username = %s",
            (username.strip().lower(),),
        ).fetchone()
        return _normalize_row(row)


def fetch_user_by_id(user_id: str) -> dict[str, Any] | None:
    with _connect() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = %s", (user_id,)).fetchone()
        return _normalize_row(row)


def list_all_users() -> list[dict[str, Any]]:
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT id, username, full_name, role, is_active, must_change_password,
                   is_demo, created_at, updated_at, last_login_at
            FROM users
            ORDER BY created_at ASC
            """
        ).fetchall()
        return _normalize_rows(rows)


def update_user_status_row(user_id: str, is_active: bool) -> dict[str, Any] | None:
    now = utc_now_iso()
    with _connect() as conn:
        with conn.transaction():
            conn.execute(
                "UPDATE users SET is_active = %s, updated_at = %s WHERE id = %s",
                (bool(is_active), now, user_id),
            )
    return fetch_user_by_id(user_id)


def update_user_role_row(user_id: str, role: str) -> dict[str, Any] | None:
    now = utc_now_iso()
    with _connect() as conn:
        with conn.transaction():
            conn.execute(
                "UPDATE users SET role = %s, updated_at = %s WHERE id = %s",
                (role, now, user_id),
            )
    return fetch_user_by_id(user_id)


def update_user_password_row(
    user_id: str,
    password_hash: str,
    *,
    must_change_password: bool = False,
) -> None:
    now = utc_now_iso()
    with _connect() as conn:
        with conn.transaction():
            conn.execute(
                "UPDATE users SET password_hash = %s, must_change_password = %s, updated_at = %s WHERE id = %s",
                (password_hash, bool(must_change_password), now, user_id),
            )


def touch_user_login(user_id: str) -> None:
    now = utc_now_iso()
    with _connect() as conn:
        with conn.transaction():
            conn.execute("UPDATE users SET last_login_at = %s WHERE id = %s", (now, user_id))


def insert_auth_session(
    *,
    session_token_hash: str,
    csrf_token: str,
    user_id: str,
    expires_at: str,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> None:
    now = utc_now_iso()
    with _connect() as conn:
        with conn.transaction():
            conn.execute(
                """
                INSERT INTO auth_sessions (
                    session_token_hash, csrf_token, user_id, expires_at, created_at, user_agent, ip_address
                ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (session_token_hash, csrf_token, user_id, expires_at, now, user_agent, ip_address),
            )


def fetch_auth_session_with_user(session_token_hash: str) -> dict[str, Any] | None:
    with _connect() as conn:
        row = conn.execute(
            """
            SELECT s.session_token_hash, s.csrf_token, s.user_id, s.expires_at, s.revoked_at,
                   s.created_at AS session_created_at,
                   u.id, u.username, u.full_name, u.role, u.is_active, u.must_change_password,
                   u.is_demo, u.last_login_at
            FROM auth_sessions s
            INNER JOIN users u ON u.id = s.user_id
            WHERE s.session_token_hash = %s
            """,
            (session_token_hash,),
        ).fetchone()
        return _normalize_row(row)


def revoke_auth_session(session_token_hash: str) -> None:
    with _connect() as conn:
        with conn.transaction():
            conn.execute(
                "UPDATE auth_sessions SET revoked_at = %s WHERE session_token_hash = %s AND revoked_at IS NULL",
                (utc_now_iso(), session_token_hash),
            )


def revoke_user_auth_sessions(
    user_id: str,
    *,
    except_token_hash: str | None = None,
) -> None:
    now = utc_now_iso()
    with _connect() as conn:
        with conn.transaction():
            if except_token_hash:
                conn.execute(
                    "UPDATE auth_sessions SET revoked_at = %s WHERE user_id = %s AND session_token_hash != %s AND revoked_at IS NULL",
                    (now, user_id, except_token_hash),
                )
            else:
                conn.execute(
                    "UPDATE auth_sessions SET revoked_at = %s WHERE user_id = %s AND revoked_at IS NULL",
                    (now, user_id),
                )


def fetch_rate_limit_row(rate_key: str) -> dict[str, Any] | None:
    with _connect() as conn:
        row = conn.execute("SELECT * FROM login_rate_limits WHERE rate_key = %s", (rate_key,)).fetchone()
        return _normalize_row(row)


def upsert_rate_limit_row(
    *,
    rate_key: str,
    failure_count: int,
    window_started_at: str,
    locked_until: str | None,
) -> None:
    with _connect() as conn:
        with conn.transaction():
            conn.execute(
                """
                INSERT INTO login_rate_limits (rate_key, failure_count, window_started_at, locked_until)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (rate_key) DO UPDATE SET
                    failure_count = EXCLUDED.failure_count,
                    window_started_at = EXCLUDED.window_started_at,
                    locked_until = EXCLUDED.locked_until
                """,
                (rate_key, failure_count, window_started_at, locked_until),
            )


def clear_rate_limit_row(rate_key: str) -> None:
    with _connect() as conn:
        with conn.transaction():
            conn.execute("DELETE FROM login_rate_limits WHERE rate_key = %s", (rate_key,))


def fetch_login_context(username: str, rate_key: str) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    norm_user = (username or "").strip().lower()
    with _connect() as conn:
        row = conn.execute(
            """
            SELECT
                (SELECT row_to_json(u) FROM users u WHERE u.username = %s LIMIT 1) AS user_json,
                (SELECT row_to_json(r) FROM login_rate_limits r WHERE r.rate_key = %s LIMIT 1) AS rate_json
            """,
            (norm_user, rate_key),
        ).fetchone()
    if not row:
        return None, None
    return _normalize_row(row.get("user_json")), _normalize_row(row.get("rate_json"))


def complete_login_tx(
    *,
    rate_key: str,
    clear_rate_limit: bool,
    session_token_hash: str,
    csrf_token: str,
    user_id: str,
    username: str,
    role: str,
    expires_at: str,
    user_agent: str | None,
    ip_address: str,
) -> str:
    now = utc_now_iso()
    detail_json = json.dumps({"role": role, "ip_address": ip_address}, sort_keys=True)
    with _connect() as conn:
        with conn.transaction():
            if clear_rate_limit:
                conn.execute("DELETE FROM login_rate_limits WHERE rate_key = %s", (rate_key,))
            conn.execute(
                """
                INSERT INTO auth_sessions (
                    session_token_hash, csrf_token, user_id, expires_at, created_at, user_agent, ip_address
                ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (session_token_hash, csrf_token, user_id, expires_at, now, user_agent, ip_address),
            )
            conn.execute("UPDATE users SET last_login_at = %s WHERE id = %s", (now, user_id))
            conn.execute("SELECT pg_advisory_xact_lock(%s)", (_AUDIT_CHAIN_LOCK_ID,))
            last = conn.execute(
                "SELECT seq_index, event_hash FROM audit_events ORDER BY id DESC LIMIT 1"
            ).fetchone()
            seq_index = (int(last["seq_index"]) + 1) if (last and last["seq_index"] is not None) else 1
            prev_hash = last["event_hash"] if (last and last["event_hash"]) else GENESIS_AUDIT_HASH
            event_hash = compute_audit_event_hash(
                prev_hash=prev_hash,
                seq_index=seq_index,
                session_id=None,
                event_type="AUTH_LOGIN_SUCCESS",
                actor=username,
                status="success",
                detail_json=detail_json,
                created_at=now,
            )
            conn.execute(
                """
                INSERT INTO audit_events (
                    seq_index, prev_hash, event_hash, session_id, event_type,
                    actor, status, detail_json, created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (seq_index, prev_hash, event_hash, None, "AUTH_LOGIN_SUCCESS", username, "success", detail_json, now),
            )
    return now


def fetch_all_audit_rows_asc() -> list[dict[str, Any]]:
    with _connect() as conn:
        rows = conn.execute("SELECT * FROM audit_events ORDER BY id ASC").fetchall()
        return _normalize_rows(rows)


def fetch_all_session_evidence_rows() -> list[dict[str, Any]]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT id, original_filename, sha256_hash, evidence_path FROM screening_sessions ORDER BY created_at ASC"
        ).fetchall()
        return _normalize_rows(rows)
