# CODEX CONTINUATION & AUDIT HANDOFF — PramaanLens AI (PS 8)

> Historical checkpoint. For the approved hackathon edition see [current setup](README.md), [project status](PROJECT_STATUS.md) and [Phase 12A results](PHASE_12A_FINAL_REPORT.md).

**Project:** PramaanLens AI — Document Intelligence & Forensics (*Verify with intelligence. Review with confidence.*)  
**Repository Root:** `.`
**Checkpoint:** **Phase 9E Complete — Ready for Independent Source Code Audit**  
**License:** MIT ([`LICENSE`](LICENSE), third-party attributions in [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md))

---

## 1. Startup & Account Bootstrap Instructions (Windows)

- **First-Time Install:** `setup.bat` creates `backend\.venv`, installs `backend\requirements.txt`, downloads & SHA-256 verifies `YuNet`/`SFace` weights (`backend\scripts\download_face_models.py`), builds synthetic/realistic specimens, and installs `frontend\node_modules`.
- **Isolated Demo Mode (Recommended for Evaluation):**
  ```bat
  start_demo.bat
  ```
  Sets `VERIDOC_DEMO_MODE=1`, binds backend (`127.0.0.1:8000`) to `backend\demo_data\demo_veridoc.db`, bootstraps ephemeral credentials (`demo_admin`, `demo_officer`, `demo_reviewer`) printed once to console, and launches `http://127.0.0.1:5173`.
- **Standard Local Workspace:**
  ```bat
  start_dev.bat
  ```
  Binds to `backend\data\veridoc.db` (`VERIDOC_DEMO_MODE=0`) and presents the first-run **Initial Administrator Setup** UI (`/api/auth/bootstrap`) when `users` is empty (or CLI `python backend\scripts\bootstrap_accounts.py --admin`). Demo bulk load/reset stay blocked (`403`).

---

## 2. Final Verification Results (After Last Code Edit)

- **Backend Regression Suite (`38 / 38 PASSED` in `126.64s`, exit code `0`):**
  ```bat
  backend\.venv\Scripts\python.exe -m pytest backend\tests\ -v
  ```
- **Frontend Production Build (`PASSED` in `3.51s`, exit code `0`, `npm audit`: `0` vulnerabilities):**
  ```bat
  cd frontend && npm run build
  ```
- **Automated Browser QA (`PLAYWRIGHT_QA_PASS`, `27s`, `0` console errors, `0` HTTP `>=400` errors):**
  Verified isolated headless Microsoft Edge via Playwright across `1920x1080`, `1366x768`, `390x844` mobile, and `prefers-reduced-motion: reduce`.
- **Source Code Export:** `..\PramaanLens_AI_COMPLETE_PROJECT.zip` (hash/size/file-count logged in `PHASE_09E_REPORT.md` & verified clean).

---

## 3. Codebase Map for Independent Auditors

- **Backend Core & Security (`backend/app/`):**
  - `main.py` — Authenticated FastAPI routes, security headers, localized CORS (`allow_credentials=False` + Vite same-origin proxy), `VERIDOC_COOKIE_SECURE`.
  - `config.py`, `database.py` — Settings, SQLite WAL with transactional `BEGIN IMMEDIATE` hash-chaining & atomic bootstrap (`require_empty=True`), `users` / `auth_sessions` / `login_rate_limits` / `screening_sessions` (`created_by_user_id`).
  - `modules/auth/` — Argon2id hashing (`passwords.py`), rate-limited login/logout/RBAC/admin (`service.py`), cookie + `X-CSRF-Token` + `assert_case_access` (`dependencies.py`).
  - `modules/ocr/`, `classification/`, `validation/`, `forensics/`, `face/`, `risk/`, `registry/`, `cross_document/`, `reports/`, `demo/` (`specimens.py`, `library.py`), `audit/`.
- **Frontend (`frontend/src/`):**
  - `App.tsx`, `api.ts` (with `X-CSRF-Token` + `credentials: 'include'`), `hooks/useAuth.ts`, `hooks/useWorkspaceData.ts`, `hooks/useCountUp.ts`.
  - `layouts/AppShell.tsx`, `components/ui/*` (`ToastProvider`, `ConfirmDialog`, `PasswordModal`, `Panel`, `StatusBadge`), `pages/*` (`LoginPage`, `OverviewPage`, `NewScreeningPage`, `ScreeningResultsPage`, `ForensicLabPage`, `CrossDocumentPage`, `CasesPage`, `AuditHealthPage`, `AdminUsersPage`).

---

## 4. Open Notes for Auditors

- Look at [`KNOWN_LIMITATIONS.md`](KNOWN_LIMITATIONS.md) and [`FINAL_REQUIREMENTS_MATRIX.md`](FINAL_REQUIREMENTS_MATRIX.md) for explicit classification of heuristic vs experimental vs deferred features (learned TruFor localization, issuer PKI verification, ISO 30107 liveness, real government registries).
- Offline `pip-audit` was not installed in `.venv`; `npm audit` reported `0` vulnerabilities. Note that `playwright` Python QA driver was used for testing in `.venv` without bloating `backend/requirements.txt`.
