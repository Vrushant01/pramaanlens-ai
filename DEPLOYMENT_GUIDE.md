# DEPLOYMENT GUIDE — PramaanLens AI V2 (Local, Supabase & Render Docker)

**Architecture:** Single-container Render Web Service (FastAPI serving built React `dist/` on the same origin) backed by **Supabase PostgreSQL** and **private Supabase Storage**.

```mermaid
flowchart LR
  User["Browser (HTTPS)"] --> Render["Render Web Service ($PORT)\nReact Production UI + FastAPI API"]
  Render --> Auth["Argon2id Auth + HttpOnly Secure Cookies + CSRF"]
  Render --> SupaDB["Supabase PostgreSQL (Pooler :6543, TLS + RLS)"]
  Render --> SupaStore["Supabase Private Storage\n(pramaanlens-evidence, pramaanlens-forensics)"]
```

---

## 1. Local Development Startup (SQLite or Supabase)

- **Automated Setup:** Run `.\setup.bat` from `PramaanLens_AI_V2\` (creates `backend\.venv`, installs `backend\requirements.txt`, downloads/verifies `YuNet`+`SFace` ONNX models, generates demo assets, installs `frontend\node_modules`).
- **Start Local SQLite Mode (default):**
  - Backend: `cd backend && .\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000`
  - Frontend: `npm --prefix frontend run dev` (proxies `/api` to `http://127.0.0.1:8000`)
- **Start Local Supabase Mode:** Copy `config.example` to `.env`, set `PRAMAAN_STORAGE_BACKEND=supabase`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_DB_URL` (`:6543?sslmode=require`), and keep `VERIDOC_COOKIE_SECURE=0` ONLY for local HTTP `127.0.0.1` testing. Local mode keeps full file-upload + face-comparison + demo-sample workflows enabled (`uploads_enabled: true`).

---

## 2. Supabase Free-Plan Setup

1. Create a **Free** Supabase project (`500 MB` DB, `1 GB` private Storage).
2. Run SQL migrations in order (`backend/supabase/migrations/001_initial_schema.sql`, then `002_rls_and_private_storage.sql`).
3. Bootstrap initial Administrator via CLI before exposing traffic:
   ```powershell
   .\backend\.venv\Scripts\python.exe backend\scripts\bootstrap_accounts.py --admin --username admin --full-name "System Administrator"
   ```
   Use the **Transaction Pooler** (`port 6543`, `?sslmode=require`) for IPv4 compatibility (`supabase_adapter.py` configures `prepare_threshold=None`).

---

## 3. Render Docker Production Configuration (`render.yaml`, `Dockerfile.render`, `deploy/render/hosted.py`)

### Container Security & Resource Controls
- Multi-stage `Dockerfile.render` builds React (`npm run build`) into `/srv/ui` inside `python:3.12-slim-bookworm` running as non-root `USER lens` (`UID 10001`), with `chown -R lens:lens sample_data/demo_library`.
- `deploy/render/hosted.py` enforces:
  - `PRAMAAN_STORAGE_BACKEND=supabase` with fail-closed env verification (`SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_DB_URL`).
  - `VERIDOC_ALLOW_WEB_BOOTSTRAP="0"` (deletes `POST /api/auth/bootstrap`).
  - `VERIDOC_DEMO_MODE="0"` (uses durable Supabase accounts & data; zero demo auto-reset).
  - `VERIDOC_COOKIE_SECURE="1"` (explicitly enforced even if `.env` had `0`), `proxy_headers=True`, `ALLOWED_ORIGINS=""`.
  - `PRAMAAN_HOSTED_ALLOW_UPLOADS="0"` (default in `hosted.py` & `render.yaml`, disabling `POST /api/screenings` and `/api/face/challenge*` so hosted usage is strictly restricted to authenticated accounts and bundled fictional specimens).
  - `GET /healthz` (`204 No Content`) outside `inference_gate`, with `cv2.setNumThreads(1)`, `RapidOCR(intra_op_num_threads=1, inter_op_num_threads=1)`, `OMP_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1`, `MALLOC_ARENA_MAX=2`, and `gc.collect()` after heavy inference.

### Measured Linux Container Telemetry (`pramaanlens:render19b`, `--cpus=0.1 --memory=512m`)
- **Image Size:** `339,212,606` bytes (`323.5 MiB` compressed content; `1.26 GB` expanded Docker disk usage).
- **Startup to `/healthz` ready:** `54.98s–71.97s` under `0.1 vCPU` (cold build took `273.47s`).
- **Linux Cgroup v2 Memory:** **`106.4 MiB` idle**, **`217.6 MiB` peak (`228,126,720` bytes = `42.5%` of `512 MiB` cap)** after OCR + Forensics + YuNet + Registry + Storage + PDF (`0` OOMs).
- **CPU Budget Notice:** Render's platform allows HTTP responses up to `100 minutes` (`6,000s`), and memory fits safely within `512 MiB`, while `0.1 vCPU` throttled `demo_consistent_baseline` screening to **`424.95s` (~7 minutes)**. Keep pre-seeded Supabase cases available for instant judge inspection without waiting on a fresh scan, and expect live Free-tier scans to take several minutes.
