# PHASE 19B — FINAL PRODUCTION VERIFICATION & SOURCE EXPORT REPORT

**Product:** PramaanLens AI — Document Intelligence & Forensics (`V2`)  
**Workspace:** `E:\study\hackathon\hack a throne 2026\final\PramaanLens_AI_V2`  
**Verification Date:** 2026-12-24  
**Isolation Verified:** Original project (`msuhackathon 2026`), `Pehchaan-main.zip`, `reference_pehchaan`, and CafeBits untouched; existing live Supabase demo records preserved (`3` users, `11` screening cases, `1` human review, `358` audit events).

---

## 1. Deployment Readiness Verdict

**Verdict:** **VERIFIED FOR PRODUCTION SOURCE EXPORT & CONTROLLED DEPLOYMENT; CONDITIONAL FOR RENDER FREE TIER (`0.1 vCPU` CPU THROTTLING)**

- **What Passed Live in Linux Docker + Supabase:** Building `Dockerfile.render`, single-origin React `dist/` + FastAPI serving, strict `512 MiB` RAM compliance (**`217.6 MiB` peak = `42.5%`**, `0` OOMs), Render `$PORT` binding, `PRAMAAN_HOSTED_ALLOW_UPLOADS="0"` specimen restriction, disabled web bootstrap, enforced `Secure; HttpOnly; SameSite=Lax` cookies, CSRF protection, all 3 roles, specimen screening, private Supabase Storage retrieval, ReportLab PDF export, container replacement persistence, and live Playwright browser checks (`0` console errors, `0` HTTP `>= 400`).
- **Genuine Render Free Operational Caveat Measured:** Under Render Free's exact `0.1 vCPU` (`cpu.max: 10000 100000`) limit, RapidOCR + OpenCV inference on `demo_consistent_baseline` was throttled to **`424.95s`** (`~7.1 min`). Render's official documentation permits HTTP responses up to **`100 minutes` (`6,000s`)**, so the platform supports long responses, though browser/intermediary idle behavior and UX latency mean pre-seeded Supabase cases should remain preserved for immediate inspection while live hosted scans show elapsed progress cleanly.

---

## 2. Actual Docker Verification Results & CPU/Memory Telemetry (`Dockerfile.render`)

Verified via `deploy/render/verify_supabase_container.py` (`--cpus=0.1 --memory=512m --memory-swap=512m`, Linux `docker 29.5.2`, `cgroup v2`) and `verify_docker_playwright.py`:

| Metric | Measured Result |
|---|---|
| **Image Tag & Build** | `pramaanlens:render19b` (`Dockerfile.render` cold uncached build: `273.47s`; incremental rebuild: `2.81s`) |
| **Image Size** | **`339,212,606` bytes (`323.5 MiB` content size)**; **`1.26 GB` expanded disk usage** (`docker images`) |
| **Container Startup Latency (`/healthz` `204`)** | **`71.97s`** (Container 1), **`54.98s`** (replacement Container 2) |
| **Idle Cgroup Memory (`512 MiB` swapless cap)** | `111,517,696` bytes (**`106.4 MiB`**) current / `115,867,648` bytes (`110.5 MiB`) startup peak (`docker stats`: `106.1 MiB / 512 MiB`, `20.71%`) |
| **Peak Cgroup Memory During/After Screening & PDF** | **`228,126,720` bytes (`217.6 MiB` = `42.5%` of `512 MiB`)**, dropping to `120,586,240` bytes (`115.0 MiB`) |
| **CPU Quota & Throttling (`cpu.max`: `10000 100000`)** | Idle: `714 / 748` throttled periods (`65.50s` throttled); Screening: **`5,051 / 5,331` throttled periods (`473.47s` throttled)** |
| **Specimen Screening Duration (`demo_consistent_baseline`)** | **`424.95s`** (`SCN-91E04387BBA8` created in Supabase DB + private Storage, retrieved via `/image`, `/forensics-heatmap`, `/report.pdf`) |
| **Container Replacement Persistence** | Container 1 removed -> Container 2 booted (`54.98s`) -> `SCN-91E04387BBA8` JSON, private evidence image, and PDF all persisted and verified from Supabase before cleanup (`CONTAINER_REPLACEMENT_PERSISTENCE_OK`) |
| **Auth, Cookies, CSRF, RBAC & Hosted Lockout** | `PRAMAAN_HOSTED_ALLOW_UPLOADS=0` blocked `POST /api/screenings` (`404/405`), `POST /api/face/challenge` (`404/405`), `POST /api/auth/bootstrap` (`403/404/405`); `Set-Cookie` verified `Secure; HttpOnly; SameSite=lax`; CSRF `403` without `X-CSRF-Token`; all 3 roles enforced (`officer_demo`, `reviewer_demo`, `admin`); Playwright Chromium UI passed (`DOCKER_PLAYWRIGHT_PASS`) |

### Genuine Docker Defect Found & Fixed During Phase 19B
- **Concurrent Specimen Directory PermissionError (`backend/app/modules/demo/library.py` & `Dockerfile.render`):** Playwright hitting `GET /api/demo/samples/*/image` concurrently inside the non-root `USER lens` Linux container triggered `HTTP 500 PermissionError` because `ensure_demo_library()` unconditionally overwrote `.specimen_version` on every read (causing parallel readers to observe an empty `0`-byte file during truncation and attempt to rewrite root-owned `.jpg`s). Fixed by adding `_DEMO_LIBRARY_LOCK` (`threading.Lock`), writing `.specimen_version` only when assets are actually updated/missing, and changing `Dockerfile.render` to `chown -R lens:lens sample_data/demo_library`. Verified via `DOCKER_PLAYWRIGHT_PASS`.

---

## 3. Security Advisory (`GHSA-rr9w-vmjp-9cg9`) & Hosted Input Assessment

- **Advisory Verification (`GHSA-rr9w-vmjp-9cg9` / `CVE-2026-137940`):** Verified against OSV.dev and GitHub Security Advisory (`python-pillow/Pillow`). Affects `PIL.ImageMath` integer division/modulo (`DIV_I`/`MOD_I` in `src/_imagingmath.c`) when processing signed 32-bit mode-`"I"` images (`INT32_MIN / -1` or `% -1`), such as from crafted TIFF files.
- **Upstream Availability:** `pillow==13.0.0` is the latest PyPI release (`last_affected: 13.0.0`); no patched PyPI wheel has been published yet.
- **Impact & Applied Mitigations:**
  1. `PIL.ImageMath` is **never** imported or called anywhere in `backend/app/` (enforced by automated test).
  2. Restricted Pillow decoding at load time (`formats=("JPEG", "PNG")`) in `backend/app/modules/cases/service.py` and `backend/app/modules/ocr/quality.py` so Pillow's TIFF plugin never executes even on spoofed extensions (`HTTP 400` verified in `test_phase19b_security_hosted.py`).
  3. Restricted hosted Render screening inputs strictly to authorized accounts and bundled fictional specimens (`PRAMAAN_HOSTED_ALLOW_UPLOADS="0"` default in `deploy/render/hosted.py` & `render.yaml`, reflected cleanly in `NewScreeningPage.tsx`), while preserving full upload functionality in local deployments (`uploads_enabled: true`).
- **Audits Rerun:** `npm --prefix frontend audit` (`0` vulnerabilities), `pip check` (`No broken requirements found.`), OSV.dev (`54/55` clean; `pillow==13.0.0` documented and mitigated).

---

## 4. Specimen Clarification & Final Test Results (Post-Final Edit)

- **PAN Specimen #13 (`13_tax_id_pan_consistent_aarav.png`, `65/100`):** Documented clearly in `DEMO_TEST_DOCUMENTS/README.md` and `KNOWN_LIMITATIONS.md`: `ABCDE1234F` matches synthetic registry `SYN-REG-005` (`MATCH`), while its synthetic 4th character `'D'` violates Indian PAN holder-type codes (`{A, B, C, F, G, H, J, L, P, T}`), triggering `PAN_STRUCTURE_CHECK` (`FAIL`, critical -> `>= 65/100` score). No scores or historical audit records were altered.
- **Post-Edit Test Summary:**
  - `pytest -q` (SQLite isolated suite): **`60 passed, 1 skipped`** (`test_phase16_supabase_live.py`, which passed live in Phase 19A in `440.11s`) in **`370.02s` (`0:06:10`)**.
  - `eval_phase9c.py`: **`EVAL_ALL_PASSED`** (`12/12` specimens + `2` cross-document checks).
  - `eval_14_specimens.py`: **`EVAL_14_PASS`** (`14/14` `DEMO_TEST_DOCUMENTS` specimens + `2` cross-document checks).
  - `frontend` (`tsc --noEmit && vite build`): **PASSED** (`9.97s`, `409.02 kB` JS / `116.04 kB` gzip).
  - Playwright live browser QA: **`DOCKER_PLAYWRIGHT_PASS`** (`http://localhost:18081` Docker production container) & **`PHASE19A_PLAYWRIGHT_E2E_PASS`** (`http://127.0.0.1:5174` across 4 viewports, `0` console errors, `0` HTTP `>= 400`).

---

## 5. Remaining Limitations

1. **Render Free `0.1 vCPU` OCR Speed:** `424.95s` (~7 minutes) synchronous execution due to `0.1 vCPU` throttling (within Render's `100-minute` HTTP limit, subject to client/proxy keep-alive stability).
2. **Upstream `pillow==13.0.0`:** Upgrade when Pillow `13.0.1+` / `13.1.0+` ships to PyPI (no current exploit path in PramaanLens AI).
3. **Seeded PAN Row `SCN-60D21CF7CF64`:** Intentionally preserved untouched in Supabase with its original Phase 17 `name_candidate='NAME'`.
4. **Prototype AI Boundaries:** Heuristic forensics (`ELA`/`ORB`/`EXIF`), heuristic OCR classifier, fictional HMAC-SHA256 registry, uncalibrated YuNet+SFace cosine similarity, and experimental webcam challenge remain non-certified triage aids.

---

## 6. Clean Source Archive (`PramaanLens_AI_V2_FINAL.zip`)

Verified clean release export generated at `E:\study\hackathon\hack a throne 2026\final\PramaanLens_AI_V2\PramaanLens_AI_V2_FINAL.zip`:

- **Included Files:** **`339`** files (complete frontend/backend source, `Dockerfile`, `Dockerfile.render`, `render.yaml`, `deploy/render/`, Supabase migrations & adapters, lockfiles, tests & verification scripts, fictional demo documents & portraits, docs & final audit reports, `README.md`, `LICENSE`, `THIRD_PARTY_NOTICES.md`)
- **Exclusions Verified:** Zero `.env*`, `.demo_credentials*`, API keys/passwords, runtime databases/uploads, `.git`, `.venv`, `node_modules`, `frontend/dist`, caches, logs, nested `.zip` archives, or `.onnx` binary weights
- **Archive Size:** **`37,713,878` bytes** (`36.0 MiB`)
- **SHA-256 Checksum:** `2b09040a71d561524d4d12d52e15fb244ffc606d0fd2c84733b230f35743e918`
- **Verification Status:** **`ZIP_VERIFY_PASS`** (CRC `testzip()`, full extraction to temp directory, required-file assertions, and secret-pattern / live-`.env` leak scan all passed). *(Note: the checksum above is recorded in `PHASE_19B_REPORT.md` on disk post-build because an archive cannot embed its own SHA-256.)*
