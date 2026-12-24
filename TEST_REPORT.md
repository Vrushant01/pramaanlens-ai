# TEST REPORT — VeriDoc AI (Phase 6 Final Verification)

> Historical checkpoint. For the approved hackathon edition see [current setup](README.md), [project status](PROJECT_STATUS.md) and [Phase 12A results](PHASE_12A_FINAL_REPORT.md).

**Project:** VeriDoc AI — AI-Based Fake Identity & Document Screening System (PS 8)  
**Test Date:** 2026-12-22  
**Environment:** Windows, Python `3.12.5` (`backend\.venv\Scripts\python.exe`), Node/npm + Vite `6.4.6` + TypeScript `tsc --noEmit`

---

## 1. Automated Backend Suite (`pytest`)

**Command:** `.\backend\.venv\Scripts\python.exe -m pytest backend\tests\ -v`  
**Result:** **`31 passed, 0 failed, 0 skipped`** (`112.69s`, exit code `0`, 1 AnyIO deprecation warning from `starlette/testclient.py`)

| Test File | Scope | Passed / Total |
|---|---|---|
| `backend/tests/test_phase1_pipeline.py` | Health endpoint, JPG/PNG upload & raw byte SHA-256 preservation, RapidOCR extraction, blank/unknown, corrupt JPEG, unsupported `.txt`, empty & oversized upload rejection | **8 / 8** |
| `backend/tests/test_phase2_intelligence.py` | Heuristic 7-category classification & manual override, ICAO 9303 MRZ check digits, expired detection, impossible dates & Verhoeff Aadhaar, QR/OCR reconciliation, JPEG ELA + PNG `NOT_APPLICABLE`, poor-quality `INCONCLUSIVE` forensics | **7 / 7** |
| `backend/tests/test_phase3_face_risk_audit.py` | YuNet/SFace SHA-256 fail-closed integrity, facial match/mismatch scoring, no-face/multi-face/low-quality/missing edge cases, webcam movement challenge complete/cancel/timeout, incomplete-evidence risk floor, SQLite audit hash-chain tamper detection, cascading case & disk file deletion | **7 / 7** |
| `backend/tests/test_phase5_demo_registry_reports.py` | PII identifier/name/date masking, synthetic registry `MATCH`/`CONFLICT`/`NOT_FOUND`, 1:1 cross-document `CONSISTENT`/`INCONSISTENT`/`UNAVAILABLE`/duplicate validation, 6-signal transparent forensics breakdown, `%PDF-1.` report generation + `REPORT_EXPORTED` audit, strict `403` demo-mode isolation & `409` confirmation guard | **5 / 5** |
| `backend/tests/test_phase6_security_privacy.py` | Security headers & localhost CORS enforcement, traversal ID rejection & `403` storage-boundary protection on evidence read & delete, inline note/actor redaction & default redacted PDF thumbnail without modifying raw disk bytes, sanitized `500` error responses | **4 / 4** |

---

## 2. Frontend Static & Bundle Verification

**Command:** `cd frontend && npm run build` (`tsc --noEmit && vite build`)  
**Result:** **PASSED** (`5.98s`, exit code `0`, `2262` modules transformed)

- `dist/index.html` — `0.54 kB` (`gzip: 0.37 kB`)
- `dist/assets/index-DeRWV1XY.css` — `24.38 kB` (`gzip: 5.71 kB`)
- `dist/assets/index-hxe1fcvJ.js` — `332.25 kB` (`gzip: 96.39 kB`)

**Dependency Audit (`npm audit`):** **`0 vulnerabilities`**.

---

## 3. Live CPU Latency Measurements (Isolated Demo DB, `TestClient`)

Measured directly on host CPU prior to final documentation pass:
- Full Passport + Face Comparison Screening (`demo_face_comparison`): `5,640 ms` (`OCR = 3,728 ms`, `Face = 431 ms`)
- Warm Passport Screening (`demo_expired_document`): `3,451 ms`
- Masked PDF Report Export (`GET /api/screenings/{id}/report.pdf`): `231 ms` (`6,554` bytes)
- 1:1 Cross-Document Consistency (`POST /api/cross-document/compare`): `38 ms`

*(Note: A standalone one-liner `python -c` `TestClient` invocation stalled at interpreter teardown after printing those numbers; bounded-timeout pytest execution completed cleanly with exit code `0`.)*

---

## 4. Browser Visual QA Status (`1366x768` & `1920x1080`)

- **Status:** **PENDING / UNVERIFIED**
- **Reason:** Google Chrome remote debugging (`chrome://inspect/#remote-debugging`) is not enabled on this workstation (`ENOENT: %LOCALAPPDATA%\Google\Chrome\User Data\DevToolsActivePort`), and no headless Playwright/Puppeteer runtime is installed in the environment. See [DEMO_GUIDE.md](DEMO_GUIDE.md) Section 3 for the manual browser smoke-test checklist.
