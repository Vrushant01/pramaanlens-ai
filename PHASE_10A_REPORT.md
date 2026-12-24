# PHASE 10A REPORT — INDEPENDENT SOURCE CODE AUDIT HOTFIX

**Project:** PramaanLens AI — Document Intelligence & Forensics (HACK-A-THRONE 2027 · PS 8)  
**Scope:** Targeted remediation of 7 findings from the independent source audit of the 155-file Phase 9E export.  
**Date:** 2026-12-23  

---

## 1. Seven Audit Issues Fixed

| # | Audit Finding | Verified Fix Implemented | Files Modified |
|---|---|---|---|
| **1** | **Risk Category Consistency (`WARN` vs `NO ANOMALIES`)** | Tracked all validation/MRZ `WARN` and non-critical `FAIL` rules explicitly in `compute_explainable_risk`. Documents with validation warnings (such as an unestablished permit expiry date) no longer return `NO ANOMALIES DETECTED IN COMPLETED CHECKS` when numerical score is low; they resolve to `REVIEW REQUIRED` with `warning_count`/`warnings` in `evidence_completeness`, warning notes in `unavailable_checks`, a clear `recommended_action`, and `[FAIL]`/`[WARN]` summaries in PDF Section 2. Optional checks (`Face`, `QR`, `Registry NOT_FOUND`) remain neutral. | `backend/app/modules/risk/scorer.py`, `backend/app/modules/reports/pdf_generator.py` |
| **2** | **Redacted PDF Privacy & Pre-Existing Image Bug** | Default `redacted=True` PDF exports now withhold raw free-text human review notes, pass explanations/reviews/validation text through enhanced `redact_inline_identifiers(..., extra_values=collect_sensitive_values(...))`, coarsen evidence and derived heatmap thumbnails (`20px`/`22px` mosaic grid) + solid-fill OCR boxes, detected `document_face_quality.bbox` (+25% margin) or default portrait ROI, QR zone, and top header band, and update Section 9 governance text so it never claims complete PII removal from OCR boxes alone. Discovered and fixed a pre-existing ReportLab bug (`RLImage(ImageReader(buf))` throwing `TypeError` silently and showing `"Original image unavailable"`) by passing `BytesIO` directly (`RLImage(buf, ...)`). Raw disk evidence stays unmodified. | `backend/app/modules/reports/masking.py`, `backend/app/modules/reports/pdf_generator.py` |
| **3** | **Administrator Bootstrap Lockout & TLS Config** | Added `VERIDOC_ALLOW_WEB_BOOTSTRAP` (`config.py`, default `1` for local first-run web UI; set `0` before shared/reverse-proxy exposure). When disabled, `POST /api/auth/bootstrap` returns `403`, `/api/auth/bootstrap-status` reports `cli_bootstrap_required: true`, `LoginPage.tsx` displays CLI/env provisioning guidance, while `backend/scripts/bootstrap_accounts.py --admin` (`from_web=False`) or `PRAMAAN_BOOTSTRAP_ADMIN_*` still works. Added lightweight stdlib `.env` auto-loading (`.env` / `backend/.env`, skipped under `pytest`) and documented `VERIDOC_COOKIE_SECURE=1` + reverse-proxy TLS configuration. | `backend/app/config.py`, `backend/app/modules/auth/service.py`, `backend/app/main.py`, `backend/scripts/bootstrap_accounts.py`, `frontend/src/types.ts`, `frontend/src/pages/LoginPage.tsx`, `config.example` |
| **4** | **Bounded Upload Streaming & Challenge Validation** | Added chunked `read_upload_bounded()` (`256 KB` chunks, HTTP `413` abort once cumulative bytes exceed `MAX_UPLOAD_MB` without buffering full oversized bodies in RAM) and enforced it on `document`, `comparison_face`, and `/api/face/challenge/evaluate` frames (`baseline_frame`, `challenge_frame`), alongside `validate_upload_bytes()` image format/magic-header/pixel validation parity. Added reverse-proxy sizing & timeout guidance (`client_max_body_size 12m; proxy_read_timeout 60s;`). | `backend/app/modules/cases/service.py`, `backend/app/main.py`, `config.example` |
| **5** | **Server-Side `must_change_password` Enforcement** | Updated `get_current_user()` in `auth/dependencies.py` to enforce `user.must_change_password` on the backend (`403 Password change required before accessing protected workstation operations.`) across all protected routes except `/api/auth/me`, `/api/auth/logout`, and `/api/auth/change-password`. Public endpoints (`/api/health`, `/api/auth/bootstrap-status`) remain reachable. | `backend/app/modules/auth/dependencies.py` |
| **6** | **OCR CLAHE Self-Comparison Bug** | Fixed `len(enh_blocks) == len(enh_blocks)` tautology in `ocr/engine.py` to compare `len(enh_blocks)` against original `len(blocks)` (`len(enh_blocks) > len(blocks) or (len(enh_blocks) == len(blocks) and enh_conf > mean_conf) or enh_conf > mean_conf + 0.05`). | `backend/app/modules/ocr/engine.py` |
| **7** | **Portable Scripts & Reproducibility Docs** | Restored portable `backend/scripts/eval_phase9c.py` (`ROOT = Path(__file__).resolve().parents[2]`, clean exit), updated `backend/scripts/playwright_e2e_qa.py` to resolve `PRAMAAN_PLAYWRIGHT_BROWSER_PATH`, `PATH` browsers, Windows/Linux locations, bundled Playwright Chromium fallback, and conflict-free ephemeral ports (`vite.config.ts` `VITE_API_PROXY_TARGET`). Documented `.env` usage, dependencies, and model verification in `config.example` and `README.md`. | `backend/scripts/eval_phase9c.py`, `backend/scripts/playwright_e2e_qa.py`, `frontend/vite.config.ts`, `README.md` |

---

## 2. Final Verification Results (Post-Final Edit)

| Check | Command | Result | Timing / Notes |
|---|---|---|---|
| **Backend Pytest Suite** | `.\backend\.venv\Scripts\python.exe -m pytest backend\tests\ -v` | **`46 passed, 0 failed`** | `240.37s`, exit code `0` (38 prior + 8 new tests in `test_phase10a_audit_hotfix.py`) |
| **12-Specimen Evaluation** | `.\backend\.venv\Scripts\python.exe backend\scripts\eval_phase9c.py` | **`12/12 + 2 CrossDoc PASSED`** | `46s`, exit code `0` (Clean/Match `0/100`; Poor Quality `55 INSUFFICIENT EVIDENCE`; Anomalies/Conflicts/Mismatches `65–80 HIGH REVIEW PRIORITY`) |
| **Frontend TypeScript & Build** | `cd frontend ; npx tsc --noEmit ; npm run build` | **`PASSED`** | `6.36s`, exit code `0` (`408.95 kB` JS, `37.92 kB` CSS) |
| **Playwright Live Browser E2E QA** | `.\backend\.venv\Scripts\python.exe backend\scripts\playwright_e2e_qa.py` | **`PLAYWRIGHT_QA_PASS`** | `44s`, exit code `0`, **`0` console errors**, **`0` unexpected HTTP `>=400` errors**, `1920x1080`, `1366x768`, `390x844`, `prefers-reduced-motion` |
| **npm Production Audit** | `cd frontend ; npm audit --omit=dev` | **`0 vulnerabilities`** | Exit code `0` |
| **Python CVE Audit** | `.\backend\.venv\Scripts\python.exe -m pip_audit` | **`UNAVAILABLE LOCALLY`** | `No module named pip_audit` in `.venv` |
