-- PramaanLens AI — Migration 001: PostgreSQL Relational Schema for Supabase
-- Compatible with Supabase Free Plan PostgreSQL 15+
-- Notes:
--   * audit_events preserves canonical created_at (ISO-8601 UTC TEXT) and detail_json (TEXT)
--     so SHA-256 hash-chain verification matches the local SQLite ledger bit-for-bit.
--   * Biometric embeddings and face portraits are NEVER persisted in any table.

BEGIN;

CREATE TABLE IF NOT EXISTS screening_sessions (
    id TEXT PRIMARY KEY,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    status TEXT NOT NULL,
    doc_category_hint TEXT NOT NULL,
    original_filename TEXT NOT NULL,
    content_type TEXT,
    file_size_bytes BIGINT NOT NULL,
    sha256_hash TEXT NOT NULL,
    evidence_path TEXT NOT NULL,
    image_width INTEGER,
    image_height INTEGER,
    quality_json JSONB,
    error_message TEXT,
    created_by_user_id TEXT
);

CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    full_name TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('administrator', 'screening_officer', 'reviewer')),
    password_hash TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    must_change_password BOOLEAN NOT NULL DEFAULT FALSE,
    is_demo BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_login_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS auth_sessions (
    session_token_hash TEXT PRIMARY KEY,
    csrf_token TEXT NOT NULL,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at TIMESTAMPTZ NOT NULL,
    revoked_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    user_agent TEXT,
    ip_address TEXT
);

CREATE TABLE IF NOT EXISTS login_rate_limits (
    rate_key TEXT PRIMARY KEY,
    failure_count INTEGER NOT NULL DEFAULT 0,
    window_started_at TIMESTAMPTZ NOT NULL,
    locked_until TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS ocr_results (
    id BIGSERIAL PRIMARY KEY,
    session_id TEXT NOT NULL UNIQUE REFERENCES screening_sessions(id) ON DELETE CASCADE,
    engine_name TEXT NOT NULL,
    ocr_status TEXT NOT NULL,
    raw_text TEXT NOT NULL,
    mean_confidence DOUBLE PRECISION NOT NULL,
    line_count INTEGER NOT NULL,
    blocks_json JSONB NOT NULL,
    structured_fields_json JSONB NOT NULL,
    processing_ms INTEGER NOT NULL,
    note TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS document_metadata (
    id BIGSERIAL PRIMARY KEY,
    session_id TEXT NOT NULL UNIQUE REFERENCES screening_sessions(id) ON DELETE CASCADE,
    image_format TEXT NOT NULL,
    color_mode TEXT,
    exif_present BOOLEAN NOT NULL,
    exif_summary_json JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS classification_results (
    id BIGSERIAL PRIMARY KEY,
    session_id TEXT NOT NULL UNIQUE REFERENCES screening_sessions(id) ON DELETE CASCADE,
    detected_type TEXT NOT NULL,
    final_type TEXT NOT NULL,
    classification_source TEXT NOT NULL,
    confidence DOUBLE PRECISION NOT NULL,
    ml_classifier_used BOOLEAN NOT NULL,
    result_json JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS validation_results (
    id BIGSERIAL PRIMARY KEY,
    session_id TEXT NOT NULL UNIQUE REFERENCES screening_sessions(id) ON DELETE CASCADE,
    document_type TEXT NOT NULL,
    overall_status TEXT NOT NULL,
    mrz_detected BOOLEAN NOT NULL,
    checks_passed INTEGER NOT NULL,
    checks_failed INTEGER NOT NULL,
    checks_warned INTEGER NOT NULL,
    result_json JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS forensics_results (
    id BIGSERIAL PRIMARY KEY,
    session_id TEXT NOT NULL UNIQUE REFERENCES screening_sessions(id) ON DELETE CASCADE,
    overall_status TEXT NOT NULL,
    ela_status TEXT NOT NULL,
    heatmap_path TEXT,
    result_json JSONB NOT NULL,
    qr_json JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS risk_results (
    id BIGSERIAL PRIMARY KEY,
    session_id TEXT NOT NULL UNIQUE REFERENCES screening_sessions(id) ON DELETE CASCADE,
    review_priority_score INTEGER NOT NULL,
    category TEXT NOT NULL,
    completeness_ratio DOUBLE PRECISION NOT NULL,
    result_json JSONB NOT NULL,
    face_summary_json JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS human_reviews (
    id BIGSERIAL PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES screening_sessions(id) ON DELETE CASCADE,
    reviewer TEXT NOT NULL,
    decision TEXT NOT NULL,
    notes TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS registry_results (
    id BIGSERIAL PRIMARY KEY,
    session_id TEXT NOT NULL UNIQUE REFERENCES screening_sessions(id) ON DELETE CASCADE,
    status TEXT NOT NULL,
    record_id TEXT,
    result_json JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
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
    id BIGSERIAL PRIMARY KEY,
    seq_index BIGINT UNIQUE,
    prev_hash TEXT,
    event_hash TEXT,
    session_id TEXT,
    event_type TEXT NOT NULL,
    actor TEXT NOT NULL,
    status TEXT NOT NULL,
    detail_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_sessions_created ON screening_sessions (created_at DESC);
CREATE INDEX IF NOT EXISTS idx_sessions_owner ON screening_sessions (created_by_user_id);
CREATE INDEX IF NOT EXISTS idx_audit_session ON audit_events (session_id);
CREATE INDEX IF NOT EXISTS idx_audit_seq ON audit_events (seq_index ASC);
CREATE INDEX IF NOT EXISTS idx_reviews_session ON human_reviews (session_id);
CREATE INDEX IF NOT EXISTS idx_auth_sessions_user ON auth_sessions (user_id);

COMMIT;
