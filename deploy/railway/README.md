# Phase 14B · Railway backend and Vercel Hobby frontend

This branch replaces the Phase 14A laptop tunnel with a Railway HTTPS origin. The released application and local launchers are unchanged. Nothing in this procedure requires a paid plan. The steps below publish the demo only when deliberately executed in your own accounts.

## Local compatibility results

Linux amd64 Docker, one CPU, swap disabled. Peak memory is the backend container's cgroup v2 memory.peak during the serial test suite. See [run logs](measurements.txt).

| Limit | Peak bytes | Peak MiB | Specimens | Cross-document | OOM kills |
|---|---:|---:|---:|---:|---:|
| 512 MiB | 376696832 | 359.25 | 12/12 | 2/2 | 0 |
| 1024 MiB | 376426496 | 358.99 | 12/12 | 2/2 | 0 |
| 476 MiB | 376565760 | 359.12 | 12/12 | 2/2 | 0 |

The 476 MiB cap is below 500 million bytes. An earlier 512 MiB build was killed on specimen eight. Keep the final allocator settings, thread limits and single worker. Screening took 1.79–15.90 seconds per specimen. After container replacement at every limit, 12 cases, the first evidence image and audit chain were verified on the same volume. The demo used about 14.4 MiB after 12 screenings.

Role restrictions, cookie attributes, CSRF, logout, blocked endpoints and PDF output passed locally. The API refused startup without the mount or required secrets. The Railway schema check, Vercel origin checks and frontend build passed. No cloud project was linked or deployed. Browser cookie forwarding over hosted HTTPS, cold starts, concurrency and monthly resource consumption remain unverified.

## Hosting limits and decision

Use [Railway Free](https://docs.railway.com/pricing/free-plan) and [Vercel Hobby](https://vercel.com/pricing) only if eligible. Verify the dashboard still shows a zero-dollar plan with no payment method required. Stop at any billing or upgrade prompt. Railway currently lists 1 vCPU, 0.5 GB RAM, one 0.5 GB volume, one public domain per service and $5 in monthly included resource usage on Free. Trial has different limits, including 1 GB RAM. Do not depend on trial capacity. If a trial ends, confirm the workspace is on Free and redeploy if required.

Free is suitable for an intermittent supervised demonstration. A sleeping service can have cold starts. Usage draws down the allowance, including CPU, memory, persistent storage and egress. Service stops when the allowance is exhausted. Check [pricing and image limits](https://docs.railway.com/pricing/plans) and the dashboard before each event. There is no uptime or throughput guarantee. Avoid synthetic keep-alive traffic. No laptop needs to remain online once both services are hosted.

## Before publication

1. Use branch `codex/vercel-hobby-prep`. From its root, verify `git status --short`. Only use a clean source export for upload. Never upload an existing workspace, .env, virtual environment, database, evidence directory, archive or local model cache.
2. With Linux Docker on amd64, reproduce the tests from the root:

```powershell
docker build --platform linux/amd64 -t pramaanlens:14b .
python deploy/railway/verify.py 512 1024 476
```

The verifier requires Docker with cgroup v2, swap controls and Python 3 on the host. Limits are in MiB. It creates random test credentials and temporary named volumes, uses a second container on private loopback, and checks the original data after replacing the server container. It removes only its own test containers and volumes. No public ports are published.

## Railway

1. In an eligible Railway workspace, create an empty project, an empty service named `pramaan-api` in `production`, and a **new, dedicated volume** attached to that service at **`/data`**. Use the project canvas or command palette as described in [Using volumes](https://docs.railway.com/volumes). The volume is provisioned separately from `railway.json`. Use one region, one replica and no custom start command. Set the service memory ceiling to the free allowance. Leave sleeping enabled.
2. In the service Variables tab set `PRAMAAN_DEMO_ADMIN_PASS`, `PRAMAAN_DEMO_OFFICER_PASS` and `PRAMAAN_DEMO_REVIEWER_PASS` to **three different** random strings from a password manager, each 32 characters with letters and digits. Use sealed values if available. Do not commit or expose them to Vercel, a browser build or a public chat. Do not set bootstrap credentials. Use the Dockerfile default user at startup so it can prepare the root-owned volume. The worker drops to UID/GID 10001 before importing the API. The service binds the injected `PORT`. Do not configure a pre-deploy database command.
3. Create a minimal upload from the local branch commit. Use the [Railway CLI](https://docs.railway.com/cli/up) after verifying the Free workspace. In PowerShell from the repository root:

```powershell
$export = Join-Path $env:TEMP ("pramaan-release-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $export | Out-Null
git archive --format=zip --output="$export.zip" HEAD Dockerfile .dockerignore railway.json deploy/railway/hosted.py backend/app backend/requirements.txt backend/models/face/manifest.json backend/scripts/download_face_models.py sample_data/demo_library frontend
if ($LASTEXITCODE -ne 0) { throw 'Source export failed' }
Expand-Archive -LiteralPath "$export.zip" -DestinationPath $export
Set-Location $export
npm.cmd install -g @railway/cli
railway login
railway link
railway status
```

Select only the previously configured Free project and production environment. Verify project, service, variables and volume before running the next command. Do not accept an automatic project creation prompt.

```powershell
railway up --service pramaan-api --environment production
```

4. Confirm [Dockerfile build, health check and restart settings](https://docs.railway.com/config-as-code/reference) were read from the repository root. The build needs the Debian, Python and OpenCV Zoo downloads. Both face weights are checked against the shipped SHA-256 manifest. If a limited trial blocks downloads, stop. Never disable integrity checks. Wait for `/api/health` to pass. Use Settings → Networking → [Generate Domain](https://docs.railway.com/networking/public-networking) with the service port. Use the generated HTTPS origin without a path, port or trailing slash.
5. From the same terminal:

```powershell
$origin = Read-Host 'Your Railway HTTPS origin'
$health = Invoke-RestMethod "$origin/api/health"
$auth = Invoke-RestMethod "$origin/api/auth/bootstrap-status"
if (!$health.demo_mode -or !$health.face_models.available -or !$health.ocr.available -or !$auth.demo_mode -or $auth.web_bootstrap_enabled -or $auth.bootstrap_required -or $auth.user_count -ne 3) { throw 'Demo readiness failed' }
```

Only the first initialization seeds accounts. Changing a variable does not change an existing password. Use the app's authenticated account controls. Keep admin and officer access private. The hosted API removes web bootstrap, raw uploads and both camera endpoints. Only built-in samples can enter the real screening pipeline. The unchanged UI can still show disabled-by-server operations. Never type real personal data into notes or account fields. Use only fictional accounts and notes. Keep both origins private to your intended participants even though the URLs are publicly reachable.

## Vercel

1. In the same PowerShell session, use the exported `frontend` as the **entire** project root. Use a separate personal Hobby project. Do not link production builds to the release branch.

```powershell
Set-Location (Join-Path $export frontend)
$env:PRAMAAN_API_ORIGIN = $origin
npx vercel login
npx vercel link
```

2. Select the personal Hobby scope, create or link the intended frontend project and choose the current directory. Set the non-secret `PRAMAAN_API_ORIGIN` in Vercel project settings for Preview and Production to the same verified Railway origin. Verify you own that hostname. Do not prefix it with VITE_. `frontend/vercel.mjs` accepts only the generated HTTPS *.up.railway.app format and [rewrites](https://vercel.com/docs/routing/rewrites) `/api/:path*` to the same path, preserving the browser origin and opting out of proxy caching. Leave npm ci, npm run build and dist as configured.
3. Run `npx vercel deploy` to obtain a preview. Open its `/api/health` and `/api/auth/bootstrap-status`, then verify the three demo roles in separate browser contexts. Confirm two Secure, SameSite=Lax cookies, HttpOnly on the session only, a valid CSRF header on mutations, no cached API data, login refresh, logout and officer isolation. Verify raw uploads, webcam and bootstrap remain unavailable, and use the fictional library for screening, comparison, PDF and evidence review. Check persistence after a Railway restart. Test cold startup and batch timing before judging. [Vercel external rewrites](https://vercel.com/docs/limits#proxied-request-timeout) time out at 120 seconds. Prefer individual specimens when slow.
4. Only after the preview passes and publication is approved, run `npx vercel deploy --prod` from the same directory. Recheck cookies, health, demo isolation and quota. If any gate fails, stop, remove public access and investigate. Keep the volume attached and never delete or reset existing data as a troubleshooting step.

## Operational boundaries

The volume stores SQLite WAL, audit events, login sessions and fictional evidence under `/data/pramaan-demo`. It must stay attached across releases. Monitor available storage before each demo. Backups, where available, consume resources. Multiple replicas would split the writable database and process-local state. API requests are serialized for a low-traffic demo. Do not treat these checks as a load test or as certification for real identity documents. The registry is synthetic and scores are heuristic review priorities.
