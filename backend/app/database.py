"""SQLite & Supabase PostgreSQL persistence facade with transactional SHA-256 hash-chained audit events."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.config import get_settings
from app.storage.common import GENESIS_AUDIT_HASH, compute_audit_event_hash, utc_now_iso


def _use_supabase(db_path: Path | None) -> bool:
    return db_path is None and get_settings().STORAGE_BACKEND == "supabase"


def _sb():
    from app.storage import supabase_adapter
    return supabase_adapter


def _connect(db_path: Path | None = None) -> sqlite3.Connection:
    path = db_path or get_settings().DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=15.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


def init_db(db_path: Path | None = None) -> None:
    if _use_supabase(db_path):
        _sb().init_db()
        return
    with _connect(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS screening_sessions (
                id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                status TEXT NOT NULL,
                doc_category_hint TEXT NOT NULL,
                original_filename TEXT NOT NULL,
                content_type TEXT,
                file_size_bytes INTEGER NOT NULL,
                sha256_hash TEXT NOT NULL,
                evidence_path TEXT NOT NULL,
                image_width INTEGER,
                image_height INTEGER,
                quality_json TEXT,
                error_message TEXT,
                created_by_user_id TEXT
            );

            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                username TEXT NOT NULL UNIQUE,
                full_name TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('administrator','screening_officer','reviewer')),
                password_hash TEXT NOT NULL,
                is_active INTEGER NOT NULL DEFAULT 1,
                must_change_password INTEGER NOT NULL DEFAULT 0,
                is_demo INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                last_login_at TEXT
            );

            CREATE TABLE IF NOT EXISTS auth_sessions (
                session_token_hash TEXT PRIMARY KEY,
                csrf_token TEXT NOT NULL,
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                expires_at TEXT NOT NULL,
                revoked_at TEXT,
                created_at TEXT NOT NULL,
                user_agent TEXT,
                ip_address TEXT
            );

            CREATE TABLE IF NOT EXISTS login_rate_limits (
                rate_key TEXT PRIMARY KEY,
                failure_count INTEGER NOT NULL DEFAULT 0,
                window_started_at TEXT NOT NULL,
                locked_until TEXT
            );

            CREATE TABLE IF NOT EXISTS ocr_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL UNIQUE REFERENCES screening_sessions(id) ON DELETE CASCADE,
                engine_name TEXT NOT NULL,
                ocr_status TEXT NOT NULL,
                raw_text TEXT NOT NULL,
                mean_confidence REAL NOT NULL,
                line_count INTEGER NOT NULL,
                blocks_json TEXT NOT NULL,
                structured_fields_json TEXT NOT NULL,
                processing_ms INTEGER NOT NULL,
                note TEXT,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS document_metadata (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL UNIQUE REFERENCES screening_sessions(id) ON DELETE CASCADE,
                image_format TEXT NOT NULL,
                color_mode TEXT,
                exif_present INTEGER NOT NULL,
                exif_summary_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS classification_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL UNIQUE REFERENCES screening_sessions(id) ON DELETE CASCADE,
                detected_type TEXT NOT NULL,
                final_type TEXT NOT NULL,
                classification_source TEXT NOT NULL,
                confidence REAL NOT NULL,
                ml_classifier_used INTEGER NOT NULL,
                result_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS validation_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL UNIQUE REFERENCES screening_sessions(id) ON DELETE CASCADE,
                document_type TEXT NOT NULL,
                overall_status TEXT NOT NULL,
                mrz_detected INTEGER NOT NULL,
                checks_passed INTEGER NOT NULL,
                checks_failed INTEGER NOT NULL,
                checks_warned INTEGER NOT NULL,
                result_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS forensics_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL UNIQUE REFERENCES screening_sessions(id) ON DELETE CASCADE,
                overall_status TEXT NOT NULL,
                ela_status TEXT NOT NULL,
                heatmap_path TEXT,
                result_json TEXT NOT NULL,
                qr_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS risk_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL UNIQUE REFERENCES screening_sessions(id) ON DELETE CASCADE,
                review_priority_score INTEGER NOT NULL,
                category TEXT NOT NULL,
                completeness_ratio REAL NOT NULL,
                result_json TEXT NOT NULL,
                face_summary_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS human_reviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL REFERENCES screening_sessions(id) ON DELETE CASCADE,
                reviewer TEXT NOT NULL,
                decision TEXT NOT NULL,
                notes TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS registry_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL UNIQUE REFERENCES screening_sessions(id) ON DELETE CASCADE,
                status TEXT NOT NULL,
                record_id TEXT,
                result_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS synthetic_registry_records (
                record_id TEXT PRIMARY KEY,
                document_type TEXT NOT NULL,
                keyed_id_hash TEXT NOT NULL UNIQUE,
                masked_identifier TEXT NOT NULL,
                holder_name TEXT NOT NULL,
                dob TEXT NOT NULL,
                nationality TEXT NOT NULL,
                expiry_date TEXT NOT NULL,
                synthetic_status TEXT NOT NULL,
                issuer_label TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS audit_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                seq_index INTEGER,
                prev_hash TEXT,
                event_hash TEXT,
                session_id TEXT,
                event_type TEXT NOT NULL,
                actor TEXT NOT NULL,
                status TEXT NOT NULL,
                detail_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_sessions_created ON screening_sessions(created_at DESC);
            CREATE INDEX IF NOT EXISTS idx_audit_session ON audit_events(session_id);
            CREATE INDEX IF NOT EXISTS idx_audit_seq ON audit_events(seq_index ASC);
            CREATE INDEX IF NOT EXISTS idx_reviews_session ON human_reviews(session_id);
            CREATE INDEX IF NOT EXISTS idx_auth_sessions_user ON auth_sessions(user_id);
            """
        )

        # Safe additive migration for pre-Phase-3 audit_events tables
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(audit_events)").fetchall()}
        if "seq_index" not in cols:
            conn.execute("ALTER TABLE audit_events ADD COLUMN seq_index INTEGER")
        if "prev_hash" not in cols:
            conn.execute("ALTER TABLE audit_events ADD COLUMN prev_hash TEXT")
        if "event_hash" not in cols:
            conn.execute("ALTER TABLE audit_events ADD COLUMN event_hash TEXT")

        # Safe additive migration for pre-Phase-9A screening_sessions ownership column
        sess_cols = {row["name"] for row in conn.execute("PRAGMA table_info(screening_sessions)").fetchall()}
        if "created_by_user_id" not in sess_cols:
            conn.execute("ALTER TABLE screening_sessions ADD COLUMN created_by_user_id TEXT")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_sessions_owner ON screening_sessions(created_by_user_id)")

    seed_synthetic_registry(db_path=db_path)


def seed_synthetic_registry(db_path: Path | None = None) -> None:
    """Idempotently populate fictional local demonstration registry records."""
    if _use_supabase(db_path):
        _sb().seed_synthetic_registry()
        return
    from app.modules.registry.service import get_seed_registry_records

    seeds = get_seed_registry_records()
    with _connect(db_path) as conn:
        for rec in seeds:
            conn.execute(
                """
                INSERT INTO synthetic_registry_records (
                    record_id, document_type, keyed_id_hash, masked_identifier,
                    holder_name, dob, nationality, expiry_date, synthetic_status, issuer_label
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(record_id) DO UPDATE SET
                    document_type = excluded.document_type,
                    keyed_id_hash = excluded.keyed_id_hash,
                    masked_identifier = excluded.masked_identifier,
                    holder_name = excluded.holder_name,
                    dob = excluded.dob,
                    nationality = excluded.nationality,
                    expiry_date = excluded.expiry_date,
                    synthetic_status = excluded.synthetic_status,
                    issuer_label = excluded.issuer_label
                """,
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
                ),
            )


def lookup_registry_by_hash(keyed_id_hash: str, db_path: Path | None = None) -> dict[str, Any] | None:
    if _use_supabase(db_path):
        return _sb().lookup_registry_by_hash(keyed_id_hash)
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM synthetic_registry_records WHERE keyed_id_hash = ?",
            (keyed_id_hash,),
        ).fetchone()
        return dict(row) if row else None


def list_registry_records_masked(db_path: Path | None = None) -> list[dict[str, Any]]:
    if _use_supabase(db_path):
        return _sb().list_registry_records_masked()
    from app.modules.reports.masking import mask_person_name

    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT record_id, document_type, masked_identifier, holder_name, nationality, expiry_date, synthetic_status, issuer_label FROM synthetic_registry_records ORDER BY record_id ASC"
        ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d["holder_name_masked"] = mask_person_name(d.pop("holder_name"))
            out.append(d)
        return out


def upsert_registry_result(session_id: str, registry_res: dict[str, Any], db_path: Path | None = None) -> None:
    if _use_supabase(db_path):
        _sb().upsert_registry_result(session_id, registry_res)
        return
    with _connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO registry_results (session_id, status, record_id, result_json, created_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(session_id) DO UPDATE SET
                status = excluded.status,
                record_id = excluded.record_id,
                result_json = excluded.result_json
            """,
            (
                session_id,
                registry_res["status"],
                registry_res.get("record_id"),
                json.dumps(registry_res),
                utc_now_iso(),
            ),
        )


def count_sessions(db_path: Path | None = None) -> int:
    if _use_supabase(db_path):
        return _sb().count_sessions()
    with _connect(db_path) as conn:
        row = conn.execute("SELECT COUNT(*) AS cnt FROM screening_sessions").fetchone()
        return int(row["cnt"]) if row else 0


def clear_sessions_and_return_paths(db_path: Path | None = None) -> list[str]:
    """Delete all screening sessions (cascading to analysis tables) and return disk artifact paths."""
    if _use_supabase(db_path):
        return _sb().clear_sessions_and_return_paths()
    paths: list[str] = []
    with _connect(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            for r in conn.execute("SELECT evidence_path FROM screening_sessions").fetchall():
                if r["evidence_path"]:
                    paths.append(r["evidence_path"])
            for r in conn.execute("SELECT heatmap_path FROM forensics_results").fetchall():
                if r["heatmap_path"]:
                    paths.append(r["heatmap_path"])
            conn.execute("DELETE FROM screening_sessions")
            conn.execute("COMMIT")
            return paths
        except Exception:
            conn.execute("ROLLBACK")
            raise


def insert_session(record: dict[str, Any], db_path: Path | None = None) -> None:
    if _use_supabase(db_path):
        _sb().insert_session(record)
        return
    now = utc_now_iso()
    with _connect(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            conn.execute(
                """
                INSERT INTO screening_sessions (
                    id, created_at, updated_at, status, doc_category_hint,
                    original_filename, content_type, file_size_bytes, sha256_hash,
                    evidence_path, image_width, image_height, quality_json, error_message,
                    created_by_user_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record["id"], now, now, record["status"], record["doc_category_hint"],
                    record["original_filename"], record.get("content_type"), record["file_size_bytes"],
                    record["sha256_hash"], record["evidence_path"], record.get("image_width"),
                    record.get("image_height"),
                    json.dumps(record["quality"]) if record.get("quality") is not None else None,
                    record.get("error_message"),
                    record.get("created_by_user_id"),
                ),
            )
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise


def update_session_status(
    session_id: str,
    status: str,
    *,
    image_width: int | None = None,
    image_height: int | None = None,
    quality: dict[str, Any] | None = None,
    doc_category_hint: str | None = None,
    error_message: str | None = None,
    db_path: Path | None = None,
) -> None:
    if _use_supabase(db_path):
        _sb().update_session_status(
            session_id,
            status,
            image_width=image_width,
            image_height=image_height,
            quality=quality,
            doc_category_hint=doc_category_hint,
            error_message=error_message,
        )
        return
    with _connect(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            conn.execute(
                """
                UPDATE screening_sessions
                SET status = ?,
                    updated_at = ?,
                    image_width = COALESCE(?, image_width),
                    image_height = COALESCE(?, image_height),
                    quality_json = COALESCE(?, quality_json),
                    doc_category_hint = COALESCE(?, doc_category_hint),
                    error_message = ?
                WHERE id = ?
                """,
                (
                    status, utc_now_iso(), image_width, image_height,
                    json.dumps(quality) if quality is not None else None,
                    doc_category_hint, error_message, session_id,
                ),
            )
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise


def upsert_document_metadata(
    session_id: str,
    *,
    image_format: str,
    color_mode: str | None,
    exif_present: bool,
    exif_summary: dict[str, Any],
    db_path: Path | None = None,
) -> None:
    if _use_supabase(db_path):
        _sb().upsert_document_metadata(
            session_id,
            image_format=image_format,
            color_mode=color_mode,
            exif_present=exif_present,
            exif_summary=exif_summary,
        )
        return
    with _connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO document_metadata (
                session_id, image_format, color_mode, exif_present, exif_summary_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(session_id) DO UPDATE SET
                image_format = excluded.image_format,
                color_mode = excluded.color_mode,
                exif_present = excluded.exif_present,
                exif_summary_json = excluded.exif_summary_json
            """,
            (session_id, image_format, color_mode, 1 if exif_present else 0, json.dumps(exif_summary), utc_now_iso()),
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
    db_path: Path | None = None,
) -> None:
    if _use_supabase(db_path):
        _sb().upsert_ocr_result(
            session_id,
            engine_name=engine_name,
            ocr_status=ocr_status,
            raw_text=raw_text,
            mean_confidence=mean_confidence,
            line_count=line_count,
            blocks=blocks,
            structured_fields=structured_fields,
            processing_ms=processing_ms,
            note=note,
        )
        return
    with _connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO ocr_results (
                session_id, engine_name, ocr_status, raw_text, mean_confidence,
                line_count, blocks_json, structured_fields_json, processing_ms, note, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(session_id) DO UPDATE SET
                engine_name = excluded.engine_name,
                ocr_status = excluded.ocr_status,
                raw_text = excluded.raw_text,
                mean_confidence = excluded.mean_confidence,
                line_count = excluded.line_count,
                blocks_json = excluded.blocks_json,
                structured_fields_json = excluded.structured_fields_json,
                processing_ms = excluded.processing_ms,
                note = excluded.note
            """,
            (
                session_id, engine_name, ocr_status, raw_text, mean_confidence, line_count,
                json.dumps(blocks), json.dumps(structured_fields), processing_ms, note, utc_now_iso(),
            ),
        )


def upsert_classification_result(session_id: str, classification: dict[str, Any], db_path: Path | None = None) -> None:
    if _use_supabase(db_path):
        _sb().upsert_classification_result(session_id, classification)
        return
    with _connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO classification_results (
                session_id, detected_type, final_type, classification_source,
                confidence, ml_classifier_used, result_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(session_id) DO UPDATE SET
                detected_type = excluded.detected_type,
                final_type = excluded.final_type,
                classification_source = excluded.classification_source,
                confidence = excluded.confidence,
                ml_classifier_used = excluded.ml_classifier_used,
                result_json = excluded.result_json
            """,
            (
                session_id, classification["detected_type"], classification["final_type"],
                classification["classification_source"], classification["confidence"],
                1 if classification.get("ml_classifier_used") else 0,
                json.dumps(classification), utc_now_iso(),
            ),
        )


def upsert_validation_result(session_id: str, validation: dict[str, Any], db_path: Path | None = None) -> None:
    if _use_supabase(db_path):
        _sb().upsert_validation_result(session_id, validation)
        return
    with _connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO validation_results (
                session_id, document_type, overall_status, mrz_detected,
                checks_passed, checks_failed, checks_warned, result_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(session_id) DO UPDATE SET
                document_type = excluded.document_type,
                overall_status = excluded.overall_status,
                mrz_detected = excluded.mrz_detected,
                checks_passed = excluded.checks_passed,
                checks_failed = excluded.checks_failed,
                checks_warned = excluded.checks_warned,
                result_json = excluded.result_json
            """,
            (
                session_id, validation["document_type"], validation["overall_status"],
                1 if validation.get("mrz_detected") else 0,
                validation["checks_passed"], validation["checks_failed"], validation["checks_warned"],
                json.dumps(validation), utc_now_iso(),
            ),
        )


def upsert_forensics_result(
    session_id: str,
    forensics: dict[str, Any],
    qr_analysis: dict[str, Any],
    db_path: Path | None = None,
) -> None:
    if _use_supabase(db_path):
        _sb().upsert_forensics_result(session_id, forensics, qr_analysis)
        return
    with _connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO forensics_results (
                session_id, overall_status, ela_status, heatmap_path,
                result_json, qr_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(session_id) DO UPDATE SET
                overall_status = excluded.overall_status,
                ela_status = excluded.ela_status,
                heatmap_path = excluded.heatmap_path,
                result_json = excluded.result_json,
                qr_json = excluded.qr_json
            """,
            (
                session_id, forensics["overall_status"], forensics["ela_status"],
                forensics.get("heatmap_path"), json.dumps(forensics), json.dumps(qr_analysis), utc_now_iso(),
            ),
        )


def upsert_risk_and_face_summary(
    session_id: str,
    risk: dict[str, Any],
    face_verification: dict[str, Any],
    db_path: Path | None = None,
) -> None:
    """Persist risk breakdown and non-biometric face summary (never store embeddings or face images)."""
    if _use_supabase(db_path):
        _sb().upsert_risk_and_face_summary(session_id, risk, face_verification)
        return
    sanitized_face = {
        k: v
        for k, v in face_verification.items()
        if k not in ("portrait_preview_data_url", "embedding")
    }
    sanitized_face["persisted_biometrics"] = False
    with _connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO risk_results (
                session_id, review_priority_score, category, completeness_ratio,
                result_json, face_summary_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(session_id) DO UPDATE SET
                review_priority_score = excluded.review_priority_score,
                category = excluded.category,
                completeness_ratio = excluded.completeness_ratio,
                result_json = excluded.result_json,
                face_summary_json = excluded.face_summary_json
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
    db_path: Path | None = None,
) -> dict[str, Any]:
    if _use_supabase(db_path):
        return _sb().insert_human_review(session_id=session_id, reviewer=reviewer, decision=decision, notes=notes)
    now = utc_now_iso()
    with _connect(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            cur = conn.execute(
                """
                INSERT INTO human_reviews (session_id, reviewer, decision, notes, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (session_id, reviewer, decision, notes, now),
            )
            review_id = int(cur.lastrowid)
            conn.execute("COMMIT")
            return {
                "id": review_id,
                "session_id": session_id,
                "reviewer": reviewer,
                "decision": decision,
                "notes": notes,
                "created_at": now,
            }
        except Exception:
            conn.execute("ROLLBACK")
            raise


def record_audit_event(
    *,
    event_type: str,
    status: str,
    detail: dict[str, Any],
    session_id: str | None = None,
    actor: str = "local_operator",
    db_path: Path | None = None,
) -> int:
    """Append an audit event inside an immediate SQLite transaction with SHA-256 hash chaining."""
    if _use_supabase(db_path):
        return _sb().record_audit_event(
            event_type=event_type,
            status=status,
            detail=detail,
            session_id=session_id,
            actor=actor,
        )
    now = utc_now_iso()
    detail_json = json.dumps(detail, sort_keys=True)
    with _connect(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            last = conn.execute(
                "SELECT seq_index, event_hash FROM audit_events ORDER BY id DESC LIMIT 1"
            ).fetchone()
            seq_index = (int(last["seq_index"]) + 1) if (last and last["seq_index"] is not None) else 1
            prev_hash = (last["event_hash"] if (last and last["event_hash"]) else GENESIS_AUDIT_HASH)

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
            cur = conn.execute(
                """
                INSERT INTO audit_events (
                    seq_index, prev_hash, event_hash, session_id, event_type,
                    actor, status, detail_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (seq_index, prev_hash, event_hash, session_id, event_type, actor, status, detail_json, now),
            )
            conn.execute("COMMIT")
            return int(cur.lastrowid)
        except Exception:
            conn.execute("ROLLBACK")
            raise


def delete_session_row(session_id: str, db_path: Path | None = None) -> dict[str, Any] | None:
    """Delete a screening session and all cascading records transactionally, returning deleted paths."""
    if _use_supabase(db_path):
        return _sb().delete_session_row(session_id)
    with _connect(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            sess = conn.execute(
                "SELECT id, evidence_path FROM screening_sessions WHERE id = ?",
                (session_id,),
            ).fetchone()
            if not sess:
                conn.execute("ROLLBACK")
                return None
            forn = conn.execute(
                "SELECT heatmap_path FROM forensics_results WHERE session_id = ?",
                (session_id,),
            ).fetchone()
            conn.execute("DELETE FROM screening_sessions WHERE id = ?", (session_id,))
            conn.execute("COMMIT")
            return {
                "id": sess["id"],
                "evidence_path": sess["evidence_path"],
                "heatmap_path": forn["heatmap_path"] if forn else None,
            }
        except Exception:
            conn.execute("ROLLBACK")
            raise


def fetch_session_row(session_id: str, db_path: Path | None = None) -> dict[str, Any] | None:
    if _use_supabase(db_path):
        return _sb().fetch_session_row(session_id)
    with _connect(db_path) as conn:
        session = conn.execute("SELECT * FROM screening_sessions WHERE id = ?", (session_id,)).fetchone()
        if not session:
            return None
        ocr = conn.execute("SELECT * FROM ocr_results WHERE session_id = ?", (session_id,)).fetchone()
        meta = conn.execute("SELECT * FROM document_metadata WHERE session_id = ?", (session_id,)).fetchone()
        cls = conn.execute("SELECT * FROM classification_results WHERE session_id = ?", (session_id,)).fetchone()
        val = conn.execute("SELECT * FROM validation_results WHERE session_id = ?", (session_id,)).fetchone()
        forn = conn.execute("SELECT * FROM forensics_results WHERE session_id = ?", (session_id,)).fetchone()
        risk = conn.execute("SELECT * FROM risk_results WHERE session_id = ?", (session_id,)).fetchone()
        reg = conn.execute("SELECT * FROM registry_results WHERE session_id = ?", (session_id,)).fetchone()
        reviews = conn.execute("SELECT * FROM human_reviews WHERE session_id = ? ORDER BY id DESC", (session_id,)).fetchall()
        return {
            "session": dict(session),
            "ocr": dict(ocr) if ocr else None,
            "metadata": dict(meta) if meta else None,
            "classification": dict(cls) if cls else None,
            "validation": dict(val) if val else None,
            "forensics": dict(forn) if forn else None,
            "risk": dict(risk) if risk else None,
            "registry": dict(reg) if reg else None,
            "reviews": [dict(r) for r in reviews],
        }


def fetch_recent_sessions(
    limit: int = 25,
    *,
    owner_user_id: str | None = None,
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    if _use_supabase(db_path):
        return _sb().fetch_recent_sessions(limit=limit, owner_user_id=owner_user_id)
    with _connect(db_path) as conn:
        where_clause = "WHERE s.created_by_user_id = ?" if owner_user_id is not None else ""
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
            LIMIT ?
            """,
            params,
        ).fetchall()
        return [dict(r) for r in rows]


def fetch_audit_events(
    session_id: str | None = None,
    limit: int = 50,
    *,
    owner_user_id: str | None = None,
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    if _use_supabase(db_path):
        return _sb().fetch_audit_events(session_id=session_id, limit=limit, owner_user_id=owner_user_id)
    with _connect(db_path) as conn:
        if owner_user_id is not None:
            if session_id:
                rows = conn.execute(
                    """
                    SELECT a.* FROM audit_events a
                    INNER JOIN screening_sessions s ON s.id = a.session_id
                    WHERE a.session_id = ? AND s.created_by_user_id = ?
                    ORDER BY a.id DESC LIMIT ?
                    """,
                    (session_id, owner_user_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT a.* FROM audit_events a
                    INNER JOIN screening_sessions s ON s.id = a.session_id
                    WHERE s.created_by_user_id = ?
                    ORDER BY a.id DESC LIMIT ?
                    """,
                    (owner_user_id, limit),
                ).fetchall()
        elif session_id:
            rows = conn.execute(
                "SELECT * FROM audit_events WHERE session_id = ? ORDER BY id DESC LIMIT ?",
                (session_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM audit_events ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]


# --- Phase 9A Authentication & User Persistence ---


def count_users(db_path: Path | None = None) -> int:
    if _use_supabase(db_path):
        return _sb().count_users()
    with _connect(db_path) as conn:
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
    db_path: Path | None = None,
) -> dict[str, Any]:
    if _use_supabase(db_path):
        return _sb().create_user_row(
            user_id=user_id,
            username=username,
            full_name=full_name,
            role=role,
            password_hash=password_hash,
            is_active=is_active,
            must_change_password=must_change_password,
            is_demo=is_demo,
            require_empty=require_empty,
        )
    now = utc_now_iso()
    norm_user = username.strip().lower()
    with _connect(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            if require_empty:
                cnt_row = conn.execute("SELECT COUNT(*) AS cnt FROM users").fetchone()
                if cnt_row and int(cnt_row["cnt"]) > 0:
                    raise ValueError("BOOTSTRAP_ALREADY_COMPLETED")
            conn.execute(
                """
                INSERT INTO users (
                    id, username, full_name, role, password_hash,
                    is_active, must_change_password, is_demo, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    user_id,
                    norm_user,
                    full_name.strip(),
                    role,
                    password_hash,
                    1 if is_active else 0,
                    1 if must_change_password else 0,
                    1 if is_demo else 0,
                    now,
                    now,
                ),
            )
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    return fetch_user_by_id(user_id, db_path=db_path)  # type: ignore[return-value]


def fetch_user_by_username(username: str, db_path: Path | None = None) -> dict[str, Any] | None:
    if _use_supabase(db_path):
        return _sb().fetch_user_by_username(username)
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE username = ?",
            (username.strip().lower(),),
        ).fetchone()
        return dict(row) if row else None


def fetch_user_by_id(user_id: str, db_path: Path | None = None) -> dict[str, Any] | None:
    if _use_supabase(db_path):
        return _sb().fetch_user_by_id(user_id)
    with _connect(db_path) as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return dict(row) if row else None


def list_all_users(db_path: Path | None = None) -> list[dict[str, Any]]:
    if _use_supabase(db_path):
        return _sb().list_all_users()
    with _connect(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, username, full_name, role, is_active, must_change_password,
                   is_demo, created_at, updated_at, last_login_at
            FROM users
            ORDER BY created_at ASC
            """
        ).fetchall()
        return [dict(r) for r in rows]


def update_user_status_row(user_id: str, is_active: bool, db_path: Path | None = None) -> dict[str, Any] | None:
    if _use_supabase(db_path):
        return _sb().update_user_status_row(user_id, is_active)
    now = utc_now_iso()
    with _connect(db_path) as conn:
        conn.execute(
            "UPDATE users SET is_active = ?, updated_at = ? WHERE id = ?",
            (1 if is_active else 0, now, user_id),
        )
    return fetch_user_by_id(user_id, db_path=db_path)


def update_user_role_row(user_id: str, role: str, db_path: Path | None = None) -> dict[str, Any] | None:
    if _use_supabase(db_path):
        return _sb().update_user_role_row(user_id, role)
    now = utc_now_iso()
    with _connect(db_path) as conn:
        conn.execute(
            "UPDATE users SET role = ?, updated_at = ? WHERE id = ?",
            (role, now, user_id),
        )
    return fetch_user_by_id(user_id, db_path=db_path)


def update_user_password_row(
    user_id: str,
    password_hash: str,
    *,
    must_change_password: bool = False,
    db_path: Path | None = None,
) -> None:
    if _use_supabase(db_path):
        _sb().update_user_password_row(user_id, password_hash, must_change_password=must_change_password)
        return
    now = utc_now_iso()
    with _connect(db_path) as conn:
        conn.execute(
            "UPDATE users SET password_hash = ?, must_change_password = ?, updated_at = ? WHERE id = ?",
            (password_hash, 1 if must_change_password else 0, now, user_id),
        )


def touch_user_login(user_id: str, db_path: Path | None = None) -> None:
    if _use_supabase(db_path):
        _sb().touch_user_login(user_id)
        return
    now = utc_now_iso()
    with _connect(db_path) as conn:
        conn.execute("UPDATE users SET last_login_at = ? WHERE id = ?", (now, user_id))


def insert_auth_session(
    *,
    session_token_hash: str,
    csrf_token: str,
    user_id: str,
    expires_at: str,
    user_agent: str | None = None,
    ip_address: str | None = None,
    db_path: Path | None = None,
) -> None:
    if _use_supabase(db_path):
        _sb().insert_auth_session(
            session_token_hash=session_token_hash,
            csrf_token=csrf_token,
            user_id=user_id,
            expires_at=expires_at,
            user_agent=user_agent,
            ip_address=ip_address,
        )
        return
    now = utc_now_iso()
    with _connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO auth_sessions (
                session_token_hash, csrf_token, user_id, expires_at, created_at, user_agent, ip_address
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (session_token_hash, csrf_token, user_id, expires_at, now, user_agent, ip_address),
        )


def fetch_auth_session_with_user(session_token_hash: str, db_path: Path | None = None) -> dict[str, Any] | None:
    if _use_supabase(db_path):
        return _sb().fetch_auth_session_with_user(session_token_hash)
    with _connect(db_path) as conn:
        row = conn.execute(
            """
            SELECT s.session_token_hash, s.csrf_token, s.user_id, s.expires_at, s.revoked_at,
                   s.created_at AS session_created_at,
                   u.id, u.username, u.full_name, u.role, u.is_active, u.must_change_password,
                   u.is_demo, u.last_login_at
            FROM auth_sessions s
            INNER JOIN users u ON u.id = s.user_id
            WHERE s.session_token_hash = ?
            """,
            (session_token_hash,),
        ).fetchone()
        return dict(row) if row else None


def revoke_auth_session(session_token_hash: str, db_path: Path | None = None) -> None:
    if _use_supabase(db_path):
        _sb().revoke_auth_session(session_token_hash)
        return
    with _connect(db_path) as conn:
        conn.execute(
            "UPDATE auth_sessions SET revoked_at = ? WHERE session_token_hash = ? AND revoked_at IS NULL",
            (utc_now_iso(), session_token_hash),
        )


def revoke_user_auth_sessions(
    user_id: str,
    *,
    except_token_hash: str | None = None,
    db_path: Path | None = None,
) -> None:
    if _use_supabase(db_path):
        _sb().revoke_user_auth_sessions(user_id, except_token_hash=except_token_hash)
        return
    now = utc_now_iso()
    with _connect(db_path) as conn:
        if except_token_hash:
            conn.execute(
                "UPDATE auth_sessions SET revoked_at = ? WHERE user_id = ? AND session_token_hash != ? AND revoked_at IS NULL",
                (now, user_id, except_token_hash),
            )
        else:
            conn.execute(
                "UPDATE auth_sessions SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL",
                (now, user_id),
            )


def fetch_rate_limit_row(rate_key: str, db_path: Path | None = None) -> dict[str, Any] | None:
    if _use_supabase(db_path):
        return _sb().fetch_rate_limit_row(rate_key)
    with _connect(db_path) as conn:
        row = conn.execute("SELECT * FROM login_rate_limits WHERE rate_key = ?", (rate_key,)).fetchone()
        return dict(row) if row else None


def upsert_rate_limit_row(
    *,
    rate_key: str,
    failure_count: int,
    window_started_at: str,
    locked_until: str | None,
    db_path: Path | None = None,
) -> None:
    if _use_supabase(db_path):
        _sb().upsert_rate_limit_row(
            rate_key=rate_key,
            failure_count=failure_count,
            window_started_at=window_started_at,
            locked_until=locked_until,
        )
        return
    with _connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO login_rate_limits (rate_key, failure_count, window_started_at, locked_until)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(rate_key) DO UPDATE SET
                failure_count = excluded.failure_count,
                window_started_at = excluded.window_started_at,
                locked_until = excluded.locked_until
            """,
            (rate_key, failure_count, window_started_at, locked_until),
        )


def clear_rate_limit_row(rate_key: str, db_path: Path | None = None) -> None:
    if _use_supabase(db_path):
        _sb().clear_rate_limit_row(rate_key)
        return
    with _connect(db_path) as conn:
        conn.execute("DELETE FROM login_rate_limits WHERE rate_key = ?", (rate_key,))


def fetch_all_audit_rows_asc(db_path: Path | None = None) -> list[dict[str, Any]]:
    if _use_supabase(db_path):
        return _sb().fetch_all_audit_rows_asc()
    with _connect(db_path) as conn:
        rows = conn.execute("SELECT * FROM audit_events ORDER BY id ASC").fetchall()
        return [dict(r) for r in rows]


def fetch_all_session_evidence_rows(db_path: Path | None = None) -> list[dict[str, Any]]:
    if _use_supabase(db_path):
        return _sb().fetch_all_session_evidence_rows()
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT id, original_filename, sha256_hash, evidence_path FROM screening_sessions ORDER BY created_at ASC"
        ).fetchall()
        return [dict(r) for r in rows]


def fetch_session_artifact_meta(session_id: str, db_path: Path | None = None) -> dict[str, Any] | None:
    if _use_supabase(db_path):
        return _sb().fetch_session_artifact_meta(session_id)
    with _connect(db_path) as conn:
        row = conn.execute(
            """
            SELECT s.id, s.original_filename, s.created_by_user_id, s.evidence_path, s.sha256_hash, f.heatmap_path
            FROM screening_sessions s
            LEFT JOIN forensics_results f ON f.session_id = s.id
            WHERE s.id = ?
            """,
            (session_id,),
        ).fetchone()
        return dict(row) if row else None


def insert_session_with_audit(
    record: dict[str, Any],
    *,
    actor: str,
    audit_detail: dict[str, Any],
    db_path: Path | None = None,
) -> None:
    if _use_supabase(db_path):
        _sb().insert_session_with_audit(record, actor=actor, audit_detail=audit_detail)
        return
    insert_session(record, db_path=db_path)
    record_audit_event(
        session_id=record["id"],
        event_type="EVIDENCE_UPLOADED",
        actor=actor,
        status="success",
        detail=audit_detail,
        db_path=db_path,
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
    db_path: Path | None = None,
) -> None:
    if _use_supabase(db_path):
        _sb().persist_screening_pipeline_results(
            session_id=session_id,
            metadata=metadata,
            ocr=ocr,
            classification=classification,
            validation=validation,
            registry=registry,
            forensics=forensics,
            qr_analysis=qr_analysis,
            risk=risk,
            face_verification=face_verification,
            final_status=final_status,
            image_width=image_width,
            image_height=image_height,
            quality=quality,
            error_message=error_message,
            audit_event_type=audit_event_type,
            audit_status=audit_status,
            audit_actor=audit_actor,
            audit_detail=audit_detail,
        )
        return
    upsert_document_metadata(
        session_id,
        image_format=metadata["image_format"],
        color_mode=metadata.get("color_mode"),
        exif_present=bool(metadata["exif_present"]),
        exif_summary=metadata["exif_summary"],
        db_path=db_path,
    )
    upsert_ocr_result(
        session_id,
        engine_name=ocr["engine_name"],
        ocr_status=ocr["ocr_status"],
        raw_text=ocr["raw_text"],
        mean_confidence=ocr["mean_confidence"],
        line_count=ocr["line_count"],
        blocks=ocr["blocks"],
        structured_fields=ocr["structured_fields"],
        processing_ms=ocr["processing_ms"],
        note=ocr.get("note"),
        db_path=db_path,
    )
    upsert_classification_result(session_id, classification, db_path=db_path)
    upsert_validation_result(session_id, validation, db_path=db_path)
    upsert_registry_result(session_id, registry, db_path=db_path)
    upsert_forensics_result(session_id, forensics, qr_analysis, db_path=db_path)
    upsert_risk_and_face_summary(session_id, risk, face_verification, db_path=db_path)
    update_session_status(
        session_id,
        final_status,
        image_width=image_width,
        image_height=image_height,
        quality=quality,
        error_message=error_message,
        db_path=db_path,
    )
    record_audit_event(
        session_id=session_id,
        event_type=audit_event_type,
        actor=audit_actor,
        status=audit_status,
        detail=audit_detail,
        db_path=db_path,
    )


def fetch_login_context(
    username: str,
    rate_key: str,
    db_path: Path | None = None,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    if _use_supabase(db_path):
        return _sb().fetch_login_context(username, rate_key)
    return (
        fetch_user_by_username(username, db_path=db_path),
        fetch_rate_limit_row(rate_key, db_path=db_path),
    )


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
    db_path: Path | None = None,
) -> str:
    if _use_supabase(db_path):
        return _sb().complete_login_tx(
            rate_key=rate_key,
            clear_rate_limit=clear_rate_limit,
            session_token_hash=session_token_hash,
            csrf_token=csrf_token,
            user_id=user_id,
            username=username,
            role=role,
            expires_at=expires_at,
            user_agent=user_agent,
            ip_address=ip_address,
        )
    if clear_rate_limit:
        clear_rate_limit_row(rate_key, db_path=db_path)
    insert_auth_session(
        session_token_hash=session_token_hash,
        csrf_token=csrf_token,
        user_id=user_id,
        expires_at=expires_at,
        user_agent=user_agent,
        ip_address=ip_address,
        db_path=db_path,
    )
    touch_user_login(user_id, db_path=db_path)
    record_audit_event(
        event_type="AUTH_LOGIN_SUCCESS",
        actor=username,
        status="success",
        detail={"role": role, "ip_address": ip_address},
        db_path=db_path,
    )
    return utc_now_iso()
