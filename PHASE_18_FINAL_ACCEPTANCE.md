# PHASE 18 — Final Acceptance & Performance Optimization Report

**Project Workspace:** `e:\study\hackathon\hack a throne 2026\final\PramaanLens_AI_V2`  
**Live Preview URL:** `http://127.0.0.1:5174` (proxying `/api` to Supabase-backed FastAPI on `http://127.0.0.1:8000`)  
**Private Demo Credentials File:** `.demo_credentials.local` (git-ignored; never printed or committed)  
**Date:** 2026-12-24

---

## 1. Performance Investigation & Before/After Benchmarks

### Root Causes Identified
1. **Unnecessary WAN DB Roundtrips in `fetch_session_row` (9 queries -> 1 query)**: Every case detail view, PDF export, and cross-document comparison previously ran 9 sequential `SELECT` statements (`~2.9–5.4s` over remote WAN RTT). Replaced with a single PostgreSQL `LEFT JOIN` + `row_to_json` / `json_agg` query in `backend/app/storage/supabase_adapter.py`.
2. **Per-Step Commits in Screening Upload (13 roundtrips -> 2 transactions + 1 fetch)**: `process_document_upload` previously opened ~12 sequential transactions across `document_metadata`, `ocr_results`, `classification_results`, `validation_results`, `registry_results`, `forensics_results`, `risk_results`, `screening_sessions`, and `audit_events`. Batched initial custody (`insert_session_with_audit`) into 1 transaction and all 8 pipeline outputs + completion audit event (`persist_screening_pipeline_results`) into 1 atomic PostgreSQL transaction.
3. **Full Storage Rescan on Every PDF Export & Dashboard Load (`23.1s` -> `5.1s`)**:
   - `generate_session_pdf_report` previously called `verify_audit_and_evidence_integrity()`, re-downloading every evidence image across all stored sessions on every PDF download. Updated to verify the **full SHA-256 audit hash chain** plus **the target session's own preserved evidence SHA-256** (`single_session_id` + `preloaded_evidence_bytes`), eliminating O(N) redundant Storage downloads without weakening cryptographic verification.
   - `useWorkspaceData` previously triggered a full evidence-byte Storage download via `/api/audit-events/verify` on every dashboard login/refresh. Added `?check_evidence=false` for fast background hash-chain verification on workspace load, while `AuditHealthPage` runs full evidence-byte verification (`check_evidence=true`) when opened or when **Verify Chain** is clicked.
4. **Redundant Auth & Artifact Queries (`Login: 7 -> 2 roundtrips`, `Evidence: 9 -> 1 query`)**:
   - `login_user()` now uses `fetch_login_context()` (1 query for user + rate-limit row) and `complete_login_tx()` (1 transaction for optional rate-limit clear, `auth_sessions` insert, `last_login_at` update, and `AUTH_LOGIN_SUCCESS` audit log), eliminating the redundant `fetch_user_by_id()` query.
   - `/api/screenings/{id}/image` and `/api/screenings/{id}/forensics-heatmap` use lightweight `fetch_session_artifact_meta()`.

### Actual Measured Before/After Timings (Live Supabase)

| Operation | Phase 17 (Before) | Phase 18 (After) | Speedup / Notes |
| :--- | :--- | :--- | :--- |
| **Login (`POST /api/auth/login`)** | `7,372 – 8,191 ms` | **`2,354 – 3,073 ms`** | **~2.8x faster** (7 -> 2 DB roundtrips; Argon2id + audit preserved) |
| **Dashboard List (`GET /api/screenings`)** | `1,432 – 1,843 ms` | **`1,330 – 1,638 ms`** | Background integrity check skips N Storage downloads |
| **Case Detail (`GET /api/screenings/{id}`)** | `~2,868+ ms` (9 queries) | **`1,407 ms`** (1 query) | **~2x+ faster** |
| **Evidence / Heatmap Load** | `5,373 – 6,512 ms` | **`2,280 – 3,559 ms`** | **~2x faster** (lightweight metadata + keep-alive HTTPS) |
| **PDF Report Export (`GET /report.pdf`)** | `23,135 ms` | **`5,139 ms`** | **~4.5x faster** (O(1) target evidence SHA check + full chain) |
| **End-to-End Screening Upload (`POST /api/screenings`)** | `18,953 – 22,631 ms` | **`13,624 ms`** | **~35% faster** (includes local OCR/CV + 2 Storage uploads) |

---

## 2. Risk Consistency Investigation (PAN Specimen `65/100` Despite Registry `MATCH`)

- **Why `ABCDE1234F` scores `65/100` (`HIGH REVIEW PRIORITY`) even with `SYN-REG-005` `MATCH`:**
  1. `backend/app/modules/validation/validator.py` enforces Indian PAN structure via `PAN_STRUCTURE_CHECK`, checking regex `[A-Z]{5}\d{4}[A-Z]` **and** validating the 4th character against `_PAN_HOLDER_CODES = {"A","B","C","F","G","H","J","L","P","T"}`.
  2. Synthetic registry entry `SYN-REG-005` uses the placeholder `ABCDE1234F`, whose 4th character is `'D'` (not a valid Indian Income Tax PAN entity category). Therefore `PAN_STRUCTURE_CHECK` emits `status="FAIL"`, `severity="critical"` (`critical_failures = 1`).
  3. `backend/app/modules/risk/scorer.py` deterministically enforces `score >= 65` whenever `critical_failures > 0`, placing the case into `HIGH REVIEW PRIORITY` for human inspection. This is **accurate validation behavior**, not an error, and scores were not artificially lowered.
- **Demonstrable Extractor Bug Fixed (`backend/app/modules/ocr/extractor.py`):**
  - Previously `_NAME_LABEL_RE` allowed an optional separator (`[:\-]?`), causing standalone uppercase sub-headers like `HOLDER NAME` to match `Holder` + `NAME` -> `name_candidate = "NAME"`.
  - Tightened `_NAME_LABEL_RE` to require an explicit `:` or `-` separator and added `_NAME_STOP_WORDS` filtering so standalone label headings are skipped cleanly and `Name: AARAV SHARMA` extracts accurately.

---

## 3. Security, Website & Final Verification Results

| Verification Check | Command / Scope | Observed Result |
| :--- | :--- | :--- |
| **Full Backend Regression + Phase 15/18 Suite** | `.\.venv\Scripts\python.exe -m pytest -q` (SQLite mode) | **56 passed, 1 skipped** (`test_phase16_supabase_live.py` skipped in SQLite mode) in `181.44s` |
| **Live Supabase Security & Timing Suite** | `scratch/measure_phase18_live.py` against live Supabase | **PASSED** (`10` demo cases preserved; `officer_demo` sees `6`, `admin`/`reviewer_demo` see `10`; cross-user `GET`/`image`/`report.pdf`/`DELETE` -> `403`; reviewer intake/admin -> `403`; bad CSRF -> `403`; logout revocation -> `401`) |
| **Frontend Production Build** | `npm run build` (`tsc --noEmit && vite build`) | **PASSED** in `2.75s` (`2271` modules, zero TS errors) |
| **Playwright Live Acceptance (`http://127.0.0.1:5174`)** | `scratch/run_phase18_live_acceptance.py` against running preview daemons | **`PHASE18_LIVE_ACCEPTANCE_PASS`** (`58s`, **`0` console errors**, **`0` HTTP `>= 400` errors**; tested login/logout, New Screening tabs, all 6 Screening Results tabs, PDF `%PDF-1.` download, Forensic Lab tabs + fullscreen, Cross-Document compare, Password modal, Reviewer restricted nav, Admin Audit `Verify Bytes`, Users & Roles directory, and `390×844` mobile responsiveness) |

---

## 4. Remaining Limitations & Deployment Readiness

- **Deployment Readiness**: Application is ready for manual acceptance on `http://127.0.0.1:5174` (backed by live Supabase PostgreSQL + private Storage buckets and 10 preserved fictional screening cases). All Supabase credentials remain strictly server-side in git-ignored `.env`, RLS is active across all 14 tables, and private buckets remain non-public.
- **Remaining Limitations**:
  - Live WAN RTT (~`900ms` per roundtrip to the remote Supabase region) bounds minimum login (`~2.4–3.1s`) and case-read (`~1.4s`) latency; deploying the FastAPI backend in the same cloud region as the Supabase project will reduce DB RTT from `~900ms` to `<10ms`.
  - Seeded Supabase PAN case `SCN-60D21CF7CF64` (created in Phase 17 before the `extractor.py` fix) is preserved untouched per strict retention requirements; newly uploaded PAN documents use the fixed `extractor.py` rule.
  - Heuristic forensic/priority indicators and experimental webcam liveness remain decision-support aids requiring human operator review.
