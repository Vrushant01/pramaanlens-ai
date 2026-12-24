# PHASE 16 — Live Supabase Integration & Verification Report

**Project Workspace:** `e:\study\hackathon\hack a throne 2026\final\PramaanLens_AI_V2`  
**Target Supabase Host (Masked):** `veuw***fas.supabase.co` (Dedicated Free-Plan PramaanLens AI Project)  
**Verification Date:** 2026-12-23  
**Secret Exposure Check:** Zero credentials, DB passwords, connection strings, or service-role keys printed or committed. `.env` remains local and git-ignored.

---

## 1. Safety & Project Isolation Verification

- Before applying any DDL or seeding data, `supabase_phase16_setup.py` executed `inspect_target_project_safety()` and `SupabaseObjectStorage.list_buckets()`:
  - **Existing `public` tables prior to migration:** `[]` (empty schema — confirmed dedicated project, not CafeBits or any pre-existing app).
  - **Existing storage buckets prior to setup:** `[]`.
  - **Original Baseline Project (`msuhackathon 2026`):** Untouched.
  - **Free-Plan Scope:** Only free-tier PostgreSQL + 2 private Storage buckets used; zero paid add-ons activated; no deployment or GitHub push performed.

---

## 2. Database Migrations, Schema, Constraints & RLS

Executed via `backend/scripts/supabase_phase16_setup.py`:
- Applied `backend/supabase/migrations/001_initial_schema.sql`
- Applied `backend/supabase/migrations/002_rls_and_private_storage.sql`
- Seeded `synthetic_registry_records` with fictional demonstration entries.

**Verified PostgreSQL State (`verify_schema_constraints_and_rls()`):**
- **Tables created & verified:** `14` (`screening_sessions`, `users`, `auth_sessions`, `login_rate_limits`, `ocr_results`, `document_metadata`, `classification_results`, `validation_results`, `forensics_results`, `risk_results`, `human_reviews`, `registry_results`, `synthetic_registry_records`, `audit_events`) — `missing_tables: []`
- **Indexes verified:** `idx_sessions_created`, `idx_sessions_owner`, `idx_audit_session`, `idx_audit_seq`, `idx_reviews_session`, `idx_auth_sessions_user` — `missing_indexes: []`
- **Constraints verified:** `34` PostgreSQL constraints (`PRIMARY KEY`, `UNIQUE`, `CHECK`, `FOREIGN KEY ... ON DELETE CASCADE`)
- **Row Level Security (RLS):** Enabled on all `14/14` tables (`rls_disabled: []`, `missing_rls_policies: []`) with `deny_anon_all` policies blocking direct `anon` and `authenticated` PostgREST access.
- **Live Anonymous Rejection Check:**
  - `GET /rest/v1/users` (without service role) -> **HTTP `401`**
  - `GET /storage/v1/object/public/pramaanlens-evidence/test.png` -> **HTTP `400`**

---

## 3. Private Evidence & Forensics Storage Buckets

Created and verified via Supabase Storage Admin API (`ensure_private_bucket()`):
- `pramaanlens-evidence`: `public: False`, MIME allowlist `["image/jpeg", "image/png"]`, max size `10 MiB`.
- `pramaanlens-forensics`: `public: False`, MIME allowlist `["image/png"]`, max size `10 MiB`.
- All uploaded session evidence and derived heatmaps are stored under `supabase://<bucket>/...` URIs and served solely through authenticated, RBAC- and ownership-checked FastAPI endpoints (`/api/screenings/{id}/image`, `/api/screenings/{id}/forensics-heatmap`, `/api/screenings/{id}/report.pdf`).

---

## 4. Secure Role Bootstrap

Bootstrapped via `bootstrap_roles_securely()` (secrets omitted; ephemeral passwords generated locally for demo accounts with `must_change_password=True` on non-admin defaults):
- `admin` (`administrator`, `is_active=True`)
- `officer_demo` (`screening_officer`, `is_active=True`)
- `reviewer_demo` (`reviewer`, `is_active=True`)

---

## 5. Defects Discovered & Fixed During Verification

1. **Supabase Direct Host IPv6-Only DNS (`[Errno 11001] getaddrinfo failed`)**:
   - The initial `.env` used `db.<ref>.supabase.co:5432`, which has only an IPv6 `AAAA` record on Supabase Free Tier. Switching `SUPABASE_DB_URL` to the IPv4-compatible Supabase **Transaction Pooler** (`port 6543`) resolved connectivity cleanly, supported by `prepare_threshold=None` in `supabase_adapter.py`.
2. **Hosted Latency Bottleneck (~21m -> ~10.5m) & Windows OpenCL Teardown**:
   - Un-pooled per-query `psycopg.connect()` TLS/SCRAM handshakes and per-call `httpx.Client()` creation initially caused the 12-specimen + cross-doc live suite to take `1286.91s` and hang after completion on Windows OpenCL teardown.
   - Added thread-local PostgreSQL connection reuse (`_TLS.conns`), batched `executemany` seeding in `seed_synthetic_registry()`, thread-local keep-alive `httpx.Client` reuse (`_client_ctx()`) in `SupabaseObjectStorage`, and `OPENCV_OPENCL_RUNTIME=disabled` on Windows in `test_phase16_supabase_live.py`.
3. **Mocked `httpx.Client` Context-Manager Regression in `evidence_store.py`**:
   - Initial `_get_client()` called `client.close()` on transient mocked clients that only implemented `__enter__`/`__exit__`, caught immediately by `test_supabase_object_storage_roundtrip_with_mocked_http`. Replaced with `@contextmanager def _client_ctx()` using `with client_cls(...) as client:` for mocked/transient clients.
4. **Disposable Local Evaluation Scripts Inheriting Live Supabase `.env`**:
   - `eval_phase9c.py` and `playwright_e2e_qa.py` create disposable temp SQLite databases via `VERIDOC_DB_PATH`, but `config.py` loaded `PRAMAAN_STORAGE_BACKEND=supabase` from `.env`, causing `eval_phase9c.py` to fail bootstrap against the live Supabase `users` table (`HTTP 403` -> `401`). Fixed both scripts to explicitly set `PRAMAAN_STORAGE_BACKEND=sqlite` and `VERIDOC_STORAGE_BACKEND=sqlite` for disposable local runs.

---

## 6. Actual Test & Verification Results

| Check | Scope / Target | Result | Timing / Details |
| :--- | :--- | :--- | :--- |
| `scripts/supabase_phase16_setup.py` | Live Supabase safety, migrations, RLS, private buckets, role bootstrap | **PASSED** | `14/14` tables, `34` constraints, `0` missing indexes/RLS, `2` private buckets (`public=False`), `3` roles bootstrapped |
| `pytest tests/test_phase16_supabase_live.py -v` | Live Supabase PostgreSQL + Private Storage end-to-end (non-mocked) | **1 passed** | `632.42s` (`0:10:32`); verified `/api/health` secret non-exposure, `401`/`403` auth & RBAC, cross-user case isolation (`off_a` vs `off_b` vs `reviewer`), all `12` fictional specimens, `2` cross-doc comparisons (`CONSISTENT` / `INCONSISTENT`), private bucket URI & public URL denial, authenticated image/heatmap/PDF (`%PDF-1.`) export, logout revocation, restart persistence across fresh `TestClient`, `8` concurrent advisory-locked audit writes, SHA-256 chain verification, case + object deletion consistency, and `1s` session TTL expiration |
| Post-edit Live Storage & Audit Check | Direct `save_evidence_bytes` -> `read_evidence_bytes` -> `delete_stored_artifact` + `verify_audit_and_evidence_integrity()` after `_client_ctx` fix | **PASSED** | `11s`; `LIVE_STORAGE_AND_CHAIN_OK`, `125` chained audit events, `valid: True`, `0` mismatches, `0` leftover sessions (`Sessions: 0`) |
| `pytest -q` (SQLite local mode) | Full local regression + Phase 15 adapter unit tests (`test_phase16_supabase_live.py` skipped when `PRAMAAN_STORAGE_BACKEND != supabase`) | **54 passed, 1 skipped** | `322.39s` (`0:05:22`); all 48 baseline regression tests + all 6 Phase 15 unit tests passed after final edits |
| `scripts/eval_phase9c.py` | All 12 fictional specimens + 2 cross-doc scenarios (local isolated SQLite) | **PASSED** | `47s`; `EVAL_ALL_PASSED: 12/12 specimens + 2 cross-doc checks verified` |
| `npm run build` (`tsc --noEmit && vite build`) | Frontend TypeScript check & Vite production bundle | **PASSED** | `6.49s`; `2271` modules transformed (`dist/index.html` 0.87 kB, CSS 54.78 kB, JS 408.45 kB) |

---

## 7. Remaining Limitations & Operational Notes

1. **Remote Supabase Per-Check Latency**: Even with thread-local PostgreSQL and HTTPS keep-alive pooling, running 12 full multi-signal specimen pipelines + 13 full-image integrity downloads sequentially over remote TLS took ~10.5 minutes (vs ~47s on local SQLite). Production use screens one document at a time (~5–10s per document), while `verify_audit_and_evidence_integrity()` scales linearly with stored evidence files because it downloads every preserved object to recompute SHA-256.
2. **Thread-Local Pooling Bound**: `_TLS.conns` holds one open PostgreSQL connection per Uvicorn worker thread; in high-concurrency multi-worker deployments, consider `psycopg_pool.ConnectionPool` sized within Supabase Free Tier's pooler limits.
3. **Storage `storage.objects` Policy Privilege**: As documented in `002_rls_and_private_storage.sql`, creating RLS policies on `storage.objects` requires `supabase_storage_admin` ownership (Supabase Dashboard SQL Editor) and logs a `NOTICE` when applied via the `postgres` role; private buckets (`public = FALSE`) still block unauthenticated public URL access (`HTTP 400`).
4. **Heuristic & Prototype Boundaries**: OCR, forensic ELA/ORB/metadata checks, synthetic registry matching, and 0–100 review-priority scores remain screening aids requiring human decision-making; webcam liveness remains experimental and was not exercised in headless tests.
5. **No Deployment / No GitHub Push**: All changes remain strictly inside `PramaanLens_AI_V2` awaiting your review and approval.
