# SECURITY & PRIVACY REVIEW — PramaanLens AI V2

**Project:** PramaanLens AI — Document Intelligence & Forensics (`V2`)  
**Audit Date:** 2026-12-24 (`Phase 19B`)  
**Scope:** Full-stack audit covering React 19 frontend, FastAPI backend, local SQLite mode, live Supabase PostgreSQL + private Storage mode, and single-origin Render Linux Docker container (`Dockerfile.render` + `deploy/render/hosted.py`).

---

## 1. Authentication, Session & RBAC Controls

| Control Area | Verification & Implementation | Code Reference |
|---|---|---|
| **Password Hashing & Policy** | `argon2-cffi` (`Type.ID`, `$argon2id$`); enforces `10–128` characters with letters and digit/symbol complexity; zero hardcoded production passwords. | `backend/app/modules/auth/passwords.py`, `service.py` |
| **Bootstrap Lockout & Host Guard** | `VERIDOC_ALLOW_WEB_BOOTSTRAP=0` disables public `POST /api/auth/bootstrap` (`403`), enforced unconditionally by `deploy/render/hosted.py` (removes route and checks `settings.ALLOW_WEB_BOOTSTRAP`). Atomic DB constraint (`create_user_row(..., require_empty=True)`) prevents TOCTOU duplicate bootstrap. | `backend/app/config.py`, `deploy/render/hosted.py`, `backend/app/modules/auth/service.py` |
| **Hosted Input Restriction** | **Phase 19B:** `deploy/render/hosted.py` & `render.yaml` default `PRAMAAN_HOSTED_ALLOW_UPLOADS="0"`, removing `POST /api/screenings`, `POST /api/face/challenge`, and `POST /api/face/challenge/evaluate` before multipart parsing (`404/405`) and setting `uploads_enabled: false` in `/api/health`. Public/external users cannot submit arbitrary files; authenticated accounts (`officer_demo`, `admin`) screen bundled fictional specimens only, while local deployments retain full dual upload + sample capability. | `deploy/render/hosted.py`, `render.yaml`, `backend/app/main.py`, `frontend/src/pages/NewScreeningPage.tsx` |
| **Server-Side Forced Reset** | `get_current_user()` blocks protected operations (`403`) while `must_change_password` is set, permitting only `/api/auth/me`, `/api/auth/logout`, and `/api/auth/change-password`. | `backend/app/modules/auth/dependencies.py` |
| **Server-Side Sessions & Cookies** | Session tokens stored strictly as SHA-256 hex digests in `auth_sessions`; cookies set `HttpOnly`, `SameSite=Lax`, configurable TTL (`480m` default), and `Secure` via `VERIDOC_COOKIE_SECURE=1` (explicitly enforced in `hosted.py`, overriding any `.env` `0`). Verified inside live Docker Linux container. | `backend/app/main.py`, `deploy/render/hosted.py` |
| **CSRF Protection** | Mutating authenticated endpoints require `X-CSRF-Token` matching both session `csrf_token` and `pramaanlens_csrf` via `hmac.compare_digest` (`403` confirmed inside live container before token attachment). | `backend/app/modules/auth/dependencies.py`, `frontend/src/api.ts` |
| **Brute-Force Rate Limiting** | Persistent `login_rate_limits` table (`MAX=5` failures per `300s` window -> `180s` lockout, returning `429` with `Retry-After`). `hosted.py` enables `proxy_headers=True` for Render TLS proxy IP extraction. | `backend/app/modules/auth/service.py`, `deploy/render/hosted.py` |
| **3-Role RBAC & Case Isolation** | `administrator`, `screening_officer`, and `reviewer` permissions enforced server-side. `assert_case_access` isolates `screening_officer` accounts to `created_by_user_id == user.id` (`403` on cross-officer reads/images/heatmaps/PDFs/deletes). | `backend/app/main.py`, `dependencies.py`, `cases/service.py` |

---

## 2. Pillow Security Advisory Assessment (`GHSA-rr9w-vmjp-9cg9` / `CVE-2026-137940`)

- **Advisory Summary (OSV / GitHub Advisory Database):** Integer overflow (`CWE-190`) in `PIL.ImageMath` `DIV_I` and `MOD_I` (`src/_imagingmath.c:86,89`) fails to guard `INT32_MIN / -1` and `INT32_MIN % -1`, causing a `SIGFPE` crash when running `ImageMath` arithmetic on mode-`"I"` signed 32-bit images (reachable from crafted TIFF files with `SampleFormat=2`, `BitsPerSample=32`).
- **Package Status:** `pillow==13.0.0` is the latest upstream PyPI release (`last_affected: 13.0.0`; upstream PR `#10641` / commit `f1d7ae17507a9131ee5f7599dd045a6ef4d40e08` has no released PyPI wheel yet).
- **Applicability & Applied Mitigations:**
  1. **Zero `ImageMath` usage:** Verified across all `backend/app/**/*.py` files (`test_no_pillow_imagemath_usage_and_tiff_spoof_rejected` enforces zero references).
  2. **Loader-Level Format Lock (`Phase 19B`):** Updated `Image.open(..., formats=list(settings.ALLOWED_PIL_FORMATS))` in `backend/app/modules/cases/service.py` and `Image.open(..., formats=("JPEG", "PNG"))` in `backend/app/modules/ocr/quality.py` so Pillow's TIFF/PSD/EPS decoders never initialize even on crafted TIFF bytes spoofed as `.jpg`/`.png` (`HTTP 400` verified by test).
  3. **Hosted Multipart Intake Restriction:** Hosted Render deployment blocks arbitrary uploads (`PRAMAAN_HOSTED_ALLOW_UPLOADS="0"`).

---

## 3. Supabase RLS, Private Storage & Dependency Audit

- **Row Level Security (RLS) & Private Buckets:** All `14` PostgreSQL tables enforce RLS `deny_anon_all` for PostgREST `anon`/`authenticated`; `pramaanlens-evidence` and `pramaanlens-forensics` are `public = FALSE`, `10 MiB` max, restricted to `image/jpeg` and `image/png`.
- **Frontend Bundle Secret Scan:** `0` occurrences of `SUPABASE_*`, `service_role`, `postgres://`, `postgresql://`, `127.0.0.1`, or `localhost` in `frontend/dist/`.
- **Frontend `npm audit`:** **`0` vulnerabilities** (`2026-12-24`).
- **Python `pip check` & OSV.dev Audit:** `No broken requirements found.` FastAPI `0.168.4` (`starlette==1.11.2`), `python-multipart==0.0.37`, `pytest==9.2.0` clear all prior OSV advisories (`1` remaining upstream unpatched advisory: `pillow==13.0.0` `GHSA-rr9w-vmjp-9cg9`, mitigated as documented above).
