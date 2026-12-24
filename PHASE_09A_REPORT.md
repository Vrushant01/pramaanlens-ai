# PHASE 9A REPORT — Secure Authentication & Role Management

**Project:** PramaanLens AI (`Document Intelligence & Forensics`)  
**Phase:** Phase 9A — Secure Authentication, Sessions, CSRF & Role-Based Access Control  
**Date:** 2026-12-23  
**Status:** **COMPLETE** *(Backend 36/36 pytest + Frontend `tsc --noEmit && vite build` passed; Phase 9B visual login redesign deferred intentionally)*

---

## 1. Implemented Capabilities

### 1.1 Argon2id Hashing & Zero Hardcoded Secrets (`backend/app/modules/auth/passwords.py`, `service.py`, `scripts/bootstrap_accounts.py`)
- Uses `argon2-cffi==25.1.0` (`argon2.PasswordHasher(type=Type.ID)`) producing `$argon2id$` hashes.
- Enforces password strength checks (minimum 10 characters, maximum 128 characters, must contain letters and at least one digit/symbol).
- Provides one-time standard Administrator bootstrap via `POST /api/auth/bootstrap`, `python backend/scripts/bootstrap_accounts.py --admin`, or `PRAMAAN_BOOTSTRAP_ADMIN_USER` / `PRAMAAN_BOOTSTRAP_ADMIN_PASS`. Permanently returns `403` once at least one user exists (`count_users() > 0`).

### 1.2 Server-Side Sessions, Expiration, Rate Limiting & CSRF (`backend/app/database.py`, `dependencies.py`, `config.py`)
- **Sessions:** `POST /api/auth/login` creates a random token stored as its SHA-256 hex digest in SQLite `auth_sessions`, delivered via `HttpOnly; SameSite=Lax` cookie `pramaanlens_session` (configurable TTL via `VERIDOC_SESSION_TTL_SECONDS`, default `28800`s / `480` min).
- **Expiration & Logout:** Expired sessions are invalidated and revoked upon access; `POST /api/auth/logout` revokes the session immediately and clears session/CSRF cookies.
- **Rate Limiting:** Persistent SQLite `login_rate_limits` tracks failed attempts per `(username, ip_address)` (`VERIDOC_LOGIN_MAX_ATTEMPTS=5`, `VERIDOC_LOGIN_WINDOW_SEC=300`, `VERIDOC_LOGIN_LOCKOUT_SEC=180`), returning HTTP `429` with `Retry-After`.
- **CSRF Protection:** `POST`, `PATCH`, `PUT`, and `DELETE` on authenticated routes require `X-CSRF-Token` matching both the session's `csrf_token` and `pramaanlens_csrf` cookie via constant-time `hmac.compare_digest` (HTTP `403` otherwise).

### 1.3 Role-Based Access Control (RBAC) & Cross-User Case Isolation
Three roles are enforced on the backend via `require_roles(...)` and `assert_case_access(...)`:
- **`administrator`**: Full screening, case read/write/delete across all users, review actions, audit integrity verification, isolated demo workspace bulk actions, and `/api/admin/users/*` management.
- **`screening_officer`**: Upload documents, run individual demo samples, override document types, launch face challenges, and read/export/compare/delete **only cases where `created_by_user_id == user.id`** (`403` across other officers' cases, `/review`, `/audit-events/verify`, `/api/demo/load-all`, `/api/demo/reset`, and `/api/admin/users`).
- **`reviewer`**: Inspect all cases, view images/heatmaps, download PDF reports, run 1:1 cross-document comparisons, submit human review decisions, and verify the global SHA-256 audit hash chain. Blocked (`403`) from document uploads, demo sample execution, overrides, deletions, and user admin.

### 1.4 User Administration, Password Changes & Audit Logging
- **Admin Endpoints (`/api/admin/users`):** List users, create user, activate/deactivate (`PATCH .../status` immediately revokes all active sessions for the target user and blocks self-deactivation with `400`), change role (`PATCH .../role` prevents self-demotion and revokes sessions), and reset temporary passwords (`POST .../reset-password` sets `must_change_password=1` and revokes active sessions).
- **Self-Service Password Change (`POST /api/auth/change-password`):** Verifies current password before updating Argon2id hash, clears `must_change_password`, and revokes sibling active sessions.
- **Audit Chain:** Auth lifecycle and user management events (`ADMIN_BOOTSTRAPPED`, `DEMO_ACCOUNTS_BOOTSTRAPPED`, `USER_CREATED`, `AUTH_LOGIN_SUCCESS`, `AUTH_LOGIN_FAILED`, `AUTH_LOGOUT`, `AUTH_PASSWORD_CHANGED`, `USER_STATUS_CHANGED`, `USER_ROLE_CHANGED`, `USER_PASSWORD_RESET`) are appended to the transactional SHA-256 audit hash chain (`audit_events`). Screening officer audit queries are filtered to their own cases plus their own username events.

### 1.5 Isolated Demo Mode (`start_demo.bat`, `DEMO_ACCOUNTS.md`)
- `start_demo.bat` invokes `backend/scripts/bootstrap_accounts.py --demo` against `backend/demo_data/demo_veridoc.db` (`VERIDOC_DEMO_MODE=1`), creating `demo_admin`, `demo_officer`, and `demo_reviewer` using env overrides or freshly generated ephemeral passwords.

### 1.6 Protected Frontend Routes (`frontend/src/`)
- Added `useAuth.ts`, `LoginPage.tsx` (handles both normal login and one-time initial admin bootstrap), `AdminUsersPage.tsx`, `PasswordModal.tsx`, and an authenticated profile/role/logout dropdown in `AppShell.tsx`.
- Updated `api.ts` to use `credentials: 'include'` and automatic `X-CSRF-Token` headers read from `pramaanlens_csrf`.
- Navigation and action buttons (`New Screening`, `Run Demo Sample`, `Submit Review`, `User Management`, `Delete Case`) filter cleanly by `user.role`, backed strictly by backend enforcement.

---

## 2. Verification Results

- **Backend Automated Test Suite (`backend\.venv\Scripts\python.exe -m pytest backend\tests\ -v`):**
  - **Result:** **`36 passed, 0 failed, 0 skipped`** in **`143.84s`** (`test_phase1_pipeline.py`, `test_phase2_intelligence.py`, `test_phase3_face_risk_audit.py`, `test_phase5_demo_registry_reports.py`, `test_phase6_security_privacy.py`, plus 4 new multi-scenario test functions in `test_phase9a_auth_rbac.py`).
  - Phase 9A tests explicitly verified: Argon2id `$argon2id$` hashing, bootstrap lockout (`403`), `401` on protected endpoints, login rate limiting (`429`), CSRF rejection (`403`), immediate session logout revocation, short-TTL expiration (`401`), 3-role RBAC rules, cross-user `screening_officer` case isolation across reads/images/PDFs/evidence/overrides/deletes/cross-doc/audit, password change invalidating old password, admin deactivation invalidating active sessions (`401`/`403`) & blocking self-deactivation (`400`), audit hash-chain logging, and isolated demo accounts.
- **Frontend TypeScript & Production Build (`cd frontend && npm run build`):**
  - **Result:** **PASSED** (`tsc --noEmit && vite build`, `2268` modules transformed, `dist/assets/index-BixFs9U-.js` 375.57 kB, exit code `0`, `6.91s`).

---

## 3. Known Limitations & Remaining Work

- **Phase 9B UI Redesign Pending:** `LoginPage.tsx` and auth/user-management surfaces are intentionally functional only; visual design alignment/redesign is reserved for Phase 9B.
- **Live Browser QA Pending:** Interactive browser verification (`start_demo.bat` login flow, CSRF cookies across `<img>`/PDF download, role UI guards) awaits manual or Phase 9B browser execution.
- **Local HTTP Cookie Attribute:** Session cookies use `secure=False` for localhost HTTP (`http://127.0.0.1:5173` / `:8000`); any future HTTPS deployment behind a TLS reverse proxy must enable `secure=True`.
- **Legacy Cases Without Owner:** Existing pre-Phase-9A cases have `created_by_user_id = NULL`; `administrator` and `reviewer` roles can access them, while `screening_officer` accounts only access cases they created (`created_by_user_id == user.id`).
