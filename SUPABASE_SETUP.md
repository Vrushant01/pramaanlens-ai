# Supabase Free-Plan Configuration & Migration Guide

PramaanLens AI V2 supports two storage modes without altering any existing local private SQLite database:

1. **Local SQLite Mode (`PRAMAAN_STORAGE_BACKEND=sqlite`, default)**  
   Stores relational state in `backend/data/veridoc.db` and preserved evidence/heatmaps on local disk (`backend/data/evidence`, `backend/data/forensics`).

2. **Hosted Supabase Mode (`PRAMAAN_STORAGE_BACKEND=supabase`)**  
   Stores relational state in Supabase PostgreSQL and stores preserved evidence images and derived forensic heatmaps in **private** Supabase Storage buckets (`public = false`).

---

## Free-Plan Resource Scope (No Paid Add-Ons Required)

- **Supabase Free Tier** includes:
  - 500 MB PostgreSQL database storage
  - 1 GB private object storage
  - Free-tier projects pause after 7 days of inactivity (no automatic paid upgrade unless you opt into Pro)
- Do **not** enable paid compute add-ons, point-in-time recovery, or custom domains unless desired later.

---

## Step 1 — Create a Free Supabase Project

1. Sign in to [Supabase](https://supabase.com/dashboard) and create a new **Free** organization/project.
2. Note from **Project Settings → API**:
   - `SUPABASE_URL` (e.g. `https://<project-ref>.supabase.co`)
   - `service_role` secret key (`SUPABASE_SERVICE_ROLE_KEY`) — **strictly server-side only**; never expose it in `frontend/` or any `VITE_*` variable.
3. Note from **Project Settings → Database → Connection string** (Session or Transaction Pooler, IPv4-compatible, with `?sslmode=require`):
   - `SUPABASE_DB_URL`

---

## Step 2 — Apply SQL Migrations

Open **SQL Editor** in your Supabase Dashboard (or run via `psql "$SUPABASE_DB_URL"`) and execute in order:

1. `backend/supabase/migrations/001_initial_schema.sql`  
   Creates all 14 relational tables (`users`, `auth_sessions`, `login_rate_limits`, `screening_sessions`, `ocr_results`, `document_metadata`, `classification_results`, `validation_results`, `forensics_results`, `risk_results`, `human_reviews`, `registry_results`, `synthetic_registry_records`, `audit_events`) and indexes.
2. `backend/supabase/migrations/002_rls_and_private_storage.sql`  
   - Enables Row Level Security (RLS) on all 14 tables with default-deny policies for `anon` and `authenticated` PostgREST roles (all access goes through the authenticated FastAPI backend).
   - Creates private Storage buckets `pramaanlens-evidence` and `pramaanlens-forensics` (`public = false`, 10 MiB limit, `image/jpeg` and `image/png`) with deny policies for `anon`/`authenticated`.

*(Optional)* For automated startup migration in controlled environments, set `PRAMAAN_AUTO_MIGRATE=1`.

---

## Step 3 — Configure Server-Side Environment Variables

In `PramaanLens_AI_V2/.env` (or `PramaanLens_AI_V2/backend/.env`, never committed to Git):

```env
PRAMAAN_STORAGE_BACKEND=supabase
SUPABASE_URL=https://YOUR_PROJECT_REF.supabase.co
SUPABASE_SERVICE_ROLE_KEY=YOUR_SERVICE_ROLE_KEY
SUPABASE_DB_URL=postgresql://postgres.YOUR_PROJECT_REF:YOUR_DB_PASSWORD@aws-0-REGION.pooler.supabase.com:6543/postgres?sslmode=require
SUPABASE_EVIDENCE_BUCKET=pramaanlens-evidence
SUPABASE_FORENSICS_BUCKET=pramaanlens-forensics
VERIDOC_COOKIE_SECURE=1
```

---

## Security Guarantees

- **Zero Frontend Exposure**: The React/Vite frontend only calls `/api/*` endpoints on FastAPI and never imports `@supabase/supabase-js` or sees `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, or `SUPABASE_DB_URL`.
- **Private Evidence Access**: `/api/screenings/{id}/image`, `/api/screenings/{id}/forensics-heatmap`, and `/api/screenings/{id}/report.pdf` verify the HttpOnly Argon2id session cookie, RBAC role, and per-case ownership (`created_by_user_id` for Screening Officers) before streaming bytes from the private bucket.
- **No Existing DB Overwrite**: Existing local `veridoc.db` files are untouched when switching modes.
