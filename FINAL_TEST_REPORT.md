# FINAL TEST REPORT — PramaanLens AI (`Phase 19B`)

**Project:** PramaanLens AI — Document Intelligence & Forensics  
**Verification Date:** 2026-12-24  
**Repository:** [https://github.com/Vrushant01/pramaanlens-ai](https://github.com/Vrushant01/pramaanlens-ai)

---

## 1. Automated Backend Suites (`pytest`)

| Suite Command | Mode & Environment | Actual Result (Post-Final Edit) | Duration |
|---|---|---|---|
| `.\.venv\Scripts\python.exe -m pytest -q` *(from `backend/`)* | Isolated SQLite local DB (`OPENCV_OPENCL_RUNTIME=disabled`) | **`60 passed, 1 skipped`** (`test_phase16_supabase_live.py` skipped when `PRAMAAN_STORAGE_BACKEND` unset) | `370.02s` (`0:06:10`) |
| `.\.venv\Scripts\python.exe -m pytest tests/test_phase16_supabase_live.py -v` *(`.env` loaded)* | Live Supabase PostgreSQL (`:6543`) + private Storage buckets | **`1 passed`** (executed in Phase 19A prior to final Phase 19B docs/library lock; live Supabase persistence re-verified in Phase 19B Docker container tests below) | `440.11s` (`0:07:20`) |
| `backend/tests/test_phase19b_security_hosted.py` *(included in 60-test run)* | Pillow `ImageMath` absence, spoofed TIFF rejection (`400`), hosted upload lockout (`uploads_enabled: false`) | **`2 passed`** | Included above |

---

## 2. Specimen & Cross-Document AI Evaluations (Post-Final Edit)

| Evaluator | Coverage | Result | Duration |
|---|---|---|---|
| `.\backend\.venv\Scripts\python.exe backend\scripts\eval_phase9c.py` | 12 bundled scenarios (`core` + `extended`) + 2 Cross-Document checks | **`EVAL_ALL_PASSED`** (`12/12` + `CONSISTENT 3/0` & `INCONSISTENT 1/2`) | ~`51s` |
| `eval_14_specimens.py` | All 14 `DEMO_TEST_DOCUMENTS/` files + comparison portraits + 2 Cross-Doc checks | **`EVAL_14_PASS`** (`0/100` on `01,06,07,08`; `40/100` on `11`; `55/100` on `04`; `65/100` on `02,03,05,09,10,13,14`; `80/100` on `12` mismatch `0.2430`; CrossDoc `3/0` & `1/2`) | ~`60s` |

---

## 3. Linux Docker Production Verification (`Dockerfile.render` + Live Supabase)

Executed `.\backend\.venv\Scripts\python.exe deploy\render\verify_supabase_container.py` (`--cpus=0.1 --memory=512m --memory-swap=512m`) and `verify_docker_playwright.py` against `pramaanlens:render19b` (post-final edit):
- **Docker Build:** Uncached cold build `273.47s`; final rebuilt image size **`339,212,606` bytes (`323.5 MiB` compressed content; `1.26 GB` expanded disk usage)**.
- **Startup Latency to `/healthz` (`204`):** **`71.97s`** (Container 1), **`54.98s`** (Container 2 replacement).
- **Linux Cgroup v2 RAM (`536,870,912` byte cap):** **`106.4 MiB`** idle (`110.5 MiB` startup peak) → **`217.6 MiB` (`228,126,720` bytes) peak** during screening + PDF + evidence retrieval (`42.5%` of `512 MiB`, `0` OOMs), settling to `115.0 MiB` (`120,586,240` bytes).
- **Specimen Screening Time under `0.1 vCPU`:** **`424.95s`** (`5,051 / 5,331` periods CPU-throttled) for `demo_consistent_baseline` (`SCN-91E04387BBA8`).
- **Functional & Security Assertions Passed Inside Docker:**
  - Single-origin React UI (`/` + `/assets/index-CNWImXkk.js`) + `uploads_enabled: false` (`PRAMAAN_HOSTED_ALLOW_UPLOADS=0`).
  - `POST /api/screenings`, `POST /api/face/challenge`, `POST /api/auth/bootstrap` rejected (`403/404/405`).
  - `officer_demo`, `reviewer_demo`, `admin` login (`HttpOnly; SameSite=lax; Secure`), CSRF `403` without `X-CSRF-Token`, RBAC (`reviewer` blocked `403` from screening creation, `officer` blocked `403` from admin users), private `/image` & `/forensics-heatmap` PNG retrieval, ReportLab `%PDF-1.` export, container replacement persistence (`SCN-91E04387BBA8` persisted across Container 1 → Container 2), and clean temporary case deletion.
- **Playwright Chromium Against Docker Container (`http://localhost:18081`):** **`DOCKER_PLAYWRIGHT_PASS`** (`0` console errors, `0` HTTP `>= 400` errors; verified hosted banner, hidden upload tab, `Case Registry (11)`, and `Hash Chain & Evidence Verified`).

---

## 4. Frontend Build, Dependency Audits & Live Local Playwright E2E

| Verification | Actual Result |
|---|---|
| `cd frontend && npm run build` (`tsc --noEmit && vite build`) | **PASSED** (`9.97s`, `2,271` modules, `409.02 kB` JS / `116.04 kB` gzip) |
| `npm --prefix frontend audit` | **`0` vulnerabilities** |
| `.\backend\.venv\Scripts\python.exe -m pip check` | **`No broken requirements found.`** |
| Live Local 4-Viewport Playwright (`run_phase19a_e2e.py http://127.0.0.1:5174`) | **`PHASE19A_PLAYWRIGHT_E2E_PASS`** (`1m42s`, **`0` console errors**, **`0` page errors**, **`0` unexpected HTTP >= 400**, `0px` horizontal overflow across `1920x1080`, `1366x768`, `768x1024`, `390x844`) |
| **Live Supabase Final Preserved Counts** | `users: 3`, `screening_sessions: 11`, `human_reviews: 1`, `audit_events: 358` |
