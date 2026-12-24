"""Phase 15 tests for Supabase PostgreSQL + Private Storage adapter, migrations, and credential isolation."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.config import get_settings
from app.storage.common import GENESIS_AUDIT_HASH, compute_audit_event_hash
from app.storage.evidence_store import (
    SupabaseObjectStorage,
    delete_stored_artifact,
    is_supabase_uri,
    parse_supabase_uri,
    read_evidence_bytes,
    save_evidence_bytes,
)


def test_supabase_migrations_exist_and_enforce_rls_and_private_buckets():
    migrations_dir = Path(__file__).resolve().parents[1] / "supabase" / "migrations"
    m1 = (migrations_dir / "001_initial_schema.sql").read_text(encoding="utf-8")
    m2 = (migrations_dir / "002_rls_and_private_storage.sql").read_text(encoding="utf-8")

    expected_tables = [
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
    ]
    for tbl in expected_tables:
        assert f"CREATE TABLE IF NOT EXISTS {tbl}" in m1
        assert f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY" in m2

    assert "'pramaanlens-evidence'" in m2
    assert "'pramaanlens-forensics'" in m2
    assert "FALSE" in m2.upper()
    assert "deny_anon_all" in m2
    assert "pramaanlens_deny_public_objects" in m2


def test_supabase_config_validation_and_secret_non_exposure(tmp_path, monkeypatch):
    monkeypatch.setenv("VERIDOC_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("VERIDOC_DB_PATH", str(tmp_path / "data" / "test.db"))
    monkeypatch.setenv("PRAMAAN_STORAGE_BACKEND", "supabase")
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_SERVICE_ROLE_KEY", raising=False)
    monkeypatch.delenv("SUPABASE_DB_URL", raising=False)
    get_settings.cache_clear()

    s = get_settings()
    assert s.STORAGE_BACKEND == "supabase"
    with pytest.raises(RuntimeError) as exc:
        s.validate_supabase_config()
    assert "SUPABASE_URL" in str(exc.value)
    assert "SUPABASE_SERVICE_ROLE_KEY" in str(exc.value)
    assert "SUPABASE_DB_URL" in str(exc.value)

    # Verify /api/health in SQLite mode never leaks Supabase credentials
    monkeypatch.setenv("PRAMAAN_STORAGE_BACKEND", "sqlite")
    monkeypatch.setenv("SUPABASE_URL", "https://secret-proj.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "super-secret-service-role-token")
    monkeypatch.setenv("SUPABASE_DB_URL", "postgresql://user:supersecretpw@host:5432/postgres")
    get_settings.cache_clear()

    from app.main import app

    with TestClient(app) as client:
        res = client.get("/api/health")
        assert res.status_code == 200
        raw_text = res.text
        assert res.json()["storage_backend"] == "sqlite"
        assert "secret-proj" not in raw_text
        assert "super-secret-service-role-token" not in raw_text
        assert "supersecretpw" not in raw_text

    get_settings.cache_clear()


def test_invalid_storage_backend_rejected(monkeypatch):
    monkeypatch.setenv("PRAMAAN_STORAGE_BACKEND", "invalid_engine")
    get_settings.cache_clear()
    with pytest.raises(ValueError):
        get_settings()
    monkeypatch.delenv("PRAMAAN_STORAGE_BACKEND", raising=False)
    get_settings.cache_clear()


def test_supabase_uri_validation_blocks_traversal_and_bucket_mismatch(tmp_path, monkeypatch):
    assert is_supabase_uri("supabase://pramaanlens-evidence/sessions/SCN-1_abc.png")
    assert not is_supabase_uri(str(tmp_path / "local.png"))

    bucket, key = parse_supabase_uri("supabase://pramaanlens-evidence/sessions/SCN-1_abc.png")
    assert bucket == "pramaanlens-evidence"
    assert key == "sessions/SCN-1_abc.png"

    with pytest.raises(ValueError):
        parse_supabase_uri("supabase://pramaanlens-evidence/../secrets/key.png")

    monkeypatch.setenv("PRAMAAN_STORAGE_BACKEND", "supabase")
    monkeypatch.setenv("SUPABASE_URL", "https://demo.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "srv-role-secret")
    monkeypatch.setenv("SUPABASE_DB_URL", "postgresql://postgres:pw@localhost:5432/postgres")
    get_settings.cache_clear()

    with pytest.raises(HTTPException) as exc:
        read_evidence_bytes("supabase://wrong-bucket/sessions/SCN-1.png")
    assert exc.value.status_code == 403

    with pytest.raises(HTTPException) as exc_del:
        delete_stored_artifact("supabase://wrong-bucket/sessions/SCN-1.png", kind="evidence")
    assert exc_del.value.status_code == 403

    get_settings.cache_clear()


def test_supabase_object_storage_roundtrip_with_mocked_http(monkeypatch):
    store_mem: dict[str, bytes] = {}

    class _FakeResponse:
        def __init__(self, status_code: int, content: bytes = b""):
            self.status_code = status_code
            self.content = content

    class _FakeHttpxClient:
        def __init__(self, timeout: float = 30.0):
            self.timeout = timeout

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url: str, content: bytes, headers: dict):
            assert "/storage/v1/object/" in url
            assert "/public/" not in url
            assert headers["Authorization"] == "Bearer srv-role-secret"
            assert headers["apikey"] == "srv-role-secret"
            store_mem[url] = content
            return _FakeResponse(200)

        def get(self, url: str, headers: dict):
            assert headers["Authorization"] == "Bearer srv-role-secret"
            if url not in store_mem:
                return _FakeResponse(404)
            return _FakeResponse(200, store_mem[url])

        def delete(self, url: str, headers: dict):
            assert headers["Authorization"] == "Bearer srv-role-secret"
            store_mem.pop(url, None)
            return _FakeResponse(200)

    monkeypatch.setattr("app.storage.evidence_store.httpx.Client", _FakeHttpxClient)
    monkeypatch.setenv("PRAMAAN_STORAGE_BACKEND", "supabase")
    monkeypatch.setenv("SUPABASE_URL", "https://demo.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "srv-role-secret")
    monkeypatch.setenv("SUPABASE_DB_URL", "postgresql://postgres:pw@localhost:5432/postgres")
    get_settings.cache_clear()

    payload = b"\x89PNG\r\n\x1a\nsynthetic-evidence"
    sha = hashlib.sha256(payload).hexdigest()
    uri = save_evidence_bytes("SCN-TEST01", sha, ".png", payload)
    assert uri == f"supabase://pramaanlens-evidence/sessions/SCN-TEST01_{sha[:12]}.png"

    downloaded, media_type = read_evidence_bytes(uri)
    assert downloaded == payload
    assert media_type == "image/png"

    assert delete_stored_artifact(uri, kind="evidence") is True
    with pytest.raises(HTTPException) as exc404:
        read_evidence_bytes(uri)
    assert exc404.value.status_code == 404

    get_settings.cache_clear()


def test_supabase_adapter_audit_hash_chain_and_db_dispatch(monkeypatch):
    from app import database
    from app.storage import supabase_adapter

    queries: list[tuple[str, tuple | None]] = []
    audit_rows: list[dict] = []

    class _FakeCursor:
        def __init__(self, result=None):
            self._result = result

        def fetchone(self):
            return self._result

        def fetchall(self):
            return self._result or []

    class _FakeTx:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    class _FakePgConn:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def close(self):
            pass

        def transaction(self):
            return _FakeTx()

        def execute(self, sql: str, params=None):
            queries.append((sql.strip(), params))
            if "SELECT pg_advisory_xact_lock" in sql:
                return _FakeCursor()
            if "SELECT seq_index, event_hash FROM audit_events" in sql:
                return _FakeCursor(audit_rows[-1] if audit_rows else None)
            if "INSERT INTO audit_events" in sql:
                seq, prev_h, evt_h, sid, etype, actor, status, djson, cat = params
                row = {
                    "id": len(audit_rows) + 1,
                    "seq_index": seq,
                    "prev_hash": prev_h,
                    "event_hash": evt_h,
                    "session_id": sid,
                    "event_type": etype,
                    "actor": actor,
                    "status": status,
                    "detail_json": djson,
                    "created_at": cat,
                }
                audit_rows.append(row)
                return _FakeCursor({"id": row["id"]})
            if "SELECT * FROM audit_events ORDER BY id ASC" in sql:
                return _FakeCursor(list(audit_rows))
            if "SELECT COUNT(*) AS cnt FROM users" in sql:
                return _FakeCursor({"cnt": 3})
            return _FakeCursor()

    monkeypatch.setattr(supabase_adapter, "_connect", lambda: _FakePgConn())
    monkeypatch.setenv("PRAMAAN_STORAGE_BACKEND", "supabase")
    monkeypatch.setenv("SUPABASE_URL", "https://demo.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "srv-role-secret")
    monkeypatch.setenv("SUPABASE_DB_URL", "postgresql://postgres:pw@localhost:5432/postgres")
    get_settings.cache_clear()

    assert database.count_users() == 3

    id1 = database.record_audit_event(
        event_type="ADMIN_BOOTSTRAPPED",
        status="success",
        detail={"method": "test"},
        actor="admin",
    )
    id2 = database.record_audit_event(
        event_type="EVIDENCE_UPLOADED",
        status="success",
        detail={"size_bytes": 123},
        session_id="SCN-123",
        actor="officer",
    )
    assert id1 == 1 and id2 == 2
    assert any("pg_advisory_xact_lock" in q[0] for q in queries)

    rows = database.fetch_all_audit_rows_asc()
    assert len(rows) == 2
    assert rows[0]["prev_hash"] == GENESIS_AUDIT_HASH
    assert rows[1]["prev_hash"] == rows[0]["event_hash"]
    expected_h2 = compute_audit_event_hash(
        prev_hash=rows[0]["event_hash"],
        seq_index=2,
        session_id="SCN-123",
        event_type="EVIDENCE_UPLOADED",
        actor="officer",
        status="success",
        detail_json=json.dumps({"size_bytes": 123}, sort_keys=True),
        created_at=rows[1]["created_at"],
    )
    assert rows[1]["event_hash"] == expected_h2

    # Confirm timestamp/jsonb normalization helper preserves UTC ISO & JSON string shapes
    norm = supabase_adapter._normalize_row({
        "created_at": datetime(2026, 12, 23, 10, 0, 0, tzinfo=timezone.utc),
        "result_json": {"ok": True},
    })
    assert norm == {
        "created_at": "2026-12-23T10:00:00+00:00",
        "result_json": '{"ok": true}',
    }

    get_settings.cache_clear()
