# Phase 14A · Vercel Hobby compatibility

**Decision — frontend ready for a controlled deployment test, complete backend unsuitable for Vercel Functions as released.** Base [v1.0.1-hackathon](https://github.com/Vrushant01/pramaanlens-ai/releases/tag/v1.0.1-hackathon), commit `2989b1b8c759f4453607cbc450aae59bbc5eb3d8`. Preparation branch `codex/vercel-hobby-prep`. No deployment, public tunnel, database migration or paid provisioning was performed.

## Capacity and state

The [Vercel Functions limits](https://vercel.com/docs/functions/limitations) distinguish Python from other runtimes and Functions from external rewrites. Limits and beta eligibility can change. Check the project settings again before publication.

| Constraint | Published limit | Assessment of this release |
|---|---|---|
| Uncompressed bundle | Python 500 MB standard. Eligible Fluid Compute projects with Active CPU can use the 5 GB large-functions beta. | Ten installed Windows distributions total 225,195,193 bytes before transitive dependencies, app and assets. The two face models add 38,928,942 bytes and the demo library 3,829,086. This subtotal is **not** a Linux bundle measurement. Linux native libraries and the final traced size remain untested. Size alone does not establish compatibility. |
| Memory and CPU | Hobby 2 GB and 1 vCPU | The local serial evaluation peaked at 422,297,600 bytes of Windows process working set (about 403 MiB). This does not bound concurrent requests, 40-megapixel inputs, cold starts or Linux native memory. |
| Duration | Hobby with Fluid Compute 300 s default and maximum | Local evaluation took 27.64 s including setup. Individual synthetic screenings ranged from 0.836 to 3.412 s. These are local measurements, not hosted latency guarantees. [External proxies](https://vercel.com/docs/limits#proxied-request-timeout) time out after 120 s, including slow batch requests. |
| Request and response bodies | Functions accept 4.5 MB requests on Hobby. The 20 MiB beta needs the paid 4 GB tier. Non-streamed function responses are limited to 4.5 MB. | The app accepts 10 MiB per file by default. Document and optional comparison face can approach 20 MiB plus multipart overhead. A function cannot preserve this contract. The proposed rewrite invokes no Function. Test the entire proxy path with large fictional inputs before promising parity. |
| Persistence | [Python hosting guidance](https://vercel.com/kb/guide/migrate-a-python-api-from-render-to-vercel) describes a read-only filesystem with up to 500 MB of instance-local temporary space. | **Blocking.** SQLite WAL holds users, sessions, case state, registry and audit history. Evidence and forensic files must survive restarts. Face challenge tokens are process-local. Temporary storage, multiple isolated instances and a bundled DB cannot preserve this behavior. |

Inspected [requirements](backend/requirements.txt), [model manifest](backend/models/face/manifest.json), [settings](backend/app/config.py), [API](backend/app/main.py), [challenge state](backend/app/modules/face/challenge.py) and [client](frontend/src/api.ts). The size sample includes OpenCV, NumPy, ONNX Runtime, RapidOCR (three packaged ONNX files), Pillow, ReportLab, FastAPI, Argon2, Pydantic and Uvicorn. Both local YuNet and SFace files matched their manifest hashes. Their weights are downloaded during setup, not shipped in Git. No model substitutes are proposed.

## Recommended architecture for a supervised demo

Browser → Vercel Hobby static Vite site → same-origin `/api/*` external HTTPS rewrite → Tailscale Funnel → one local Uvicorn worker → real CPU inference and dedicated persistent demo storage.

This uses existing hardware and connectivity. [Vercel Hobby](https://vercel.com/pricing) and [Tailscale Personal](https://tailscale.com/pricing) require eligible personal, non-commercial use. Confirm eligibility, including the event context, and stay within free allowances. Do not enable billing or trials. [Funnel](https://tailscale.com/docs/features/tailscale-funnel) is available on all plans, is public and bandwidth-limited, and needs a running device, MagicDNS, HTTPS and Funnel permission. No domain purchase is needed. This is not unattended always-on hosting. Without an available machine, use the existing local demo until separate persistent hosting is approved.

[frontend/vercel.mjs](frontend/vercel.mjs) uses [programmatic configuration](https://vercel.com/docs/project-configuration/vercel-ts) and [external rewrites](https://vercel.com/docs/routing/rewrites). Only the frontend is built. React uses internal page state. There is no catch-all rule to swallow API failures. The Vite development proxy is local only. The build requires a dedicated HTTPS Funnel hostname, disables rewrite caching and retains the API prefix. The hostname check validates syntax, not ownership. Never use another person's origin. Keep this configuration out of untrusted preview builds.

The browser continues using relative URLs, host-only session and CSRF cookies, and the existing X-CSRF-Token header. No cross-site cookie workaround, client secret, permissive CORS or replacement authentication is needed. Funnel exposes the backend directly as well as through Vercel. Only trusted operators should receive demo credentials. The original app accepts arbitrary uploads and webcam frames from permitted users. **Demo mode isolates storage but cannot prove an upload is fictional.** Use the bundled library only, never use a live webcam or real identity material, and do not distribute public upload credentials. If enforced specimen-only access is required for untrusted visitors, stop and request approval for a separate restricted access design.

## After approval only

1. Use the preparation branch from a clean checkout with the release prerequisites. Run `setup.bat` if necessary and verify the models with `backend\.venv\Scripts\python.exe backend\scripts\download_face_models.py`. Do not expose an existing workstation, use a shared data directory or reuse the normal demo launcher. Use a dedicated Windows user or device with a non-identifying Funnel hostname. Confirm that port 8787 is free and no existing Funnel configuration would be affected.
2. In a private PowerShell session at the repository root, create a fresh **local** demo workspace. Keep the directory path for later restarts. The CLI displays newly generated demo credentials once. Store them privately. Do not paste them into Vercel. Stop on any error.

```powershell
$ErrorActionPreference = 'Stop'
$python = (Resolve-Path .\backend\.venv\Scripts\python.exe).Path
$env:VERIDOC_DATA_DIR = Join-Path $env:LOCALAPPDATA ("PramaanLens-Demo-" + [guid]::NewGuid())
$env:VERIDOC_DB_PATH = Join-Path $env:VERIDOC_DATA_DIR 'demo.db'
$env:VERIDOC_DEMO_MODE = '1'
$env:VERIDOC_ALLOW_WEB_BOOTSTRAP = '0'
$env:VERIDOC_COOKIE_SECURE = '1'
$env:OPENCV_OPENCL_RUNTIME = 'disabled'
# Prevent inherited or dotenv passwords from seeding this new workspace.
& $python -c "import os,runpy,sys; os.environ.update({f'PRAMAAN_DEMO_{r}_PASS':'' for r in ('ADMIN','OFFICER','REVIEWER')}); sys.argv=['bootstrap_accounts.py','--demo']; runpy.run_path('backend/scripts/bootstrap_accounts.py',run_name='__main__')"
if ($LASTEXITCODE -ne 0) { throw 'Demo bootstrap failed' }
Write-Host $env:VERIDOC_DATA_DIR
& $python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8787 --workers 1 --no-proxy-headers
```

3. In another terminal, check `Invoke-RestMethod http://127.0.0.1:8787/api/health` and `Invoke-RestMethod http://127.0.0.1:8787/api/auth/bootstrap-status`. Require demo mode, OCR and face availability, three accounts, and disabled web bootstrap. Avoid trusting forwarded addresses from arbitrary clients. With proxy headers disabled, login attempts can share a loopback address. Check rate limiting during the rehearsal.
4. Only when authorized to make this demo public, use [Tailscale Funnel](https://tailscale.com/docs/reference/tailscale-cli/funnel) in the foreground with `tailscale funnel 8787`. Verify the returned HTTPS origin belongs to this device and both health checks agree. Stop if either check fails. Use only the origin, without a trailing slash, port, query or path.
5. Use a separate personal Hobby project with **frontend** as the effective [project root](https://vercel.com/docs/builds/configure-a-build). For a manual deployment, run the following from the repository root on this branch. Do not connect automatic Git deployments to main. Set the same non-secret `PRAMAAN_API_ORIGIN` in project settings for the target environment before building. If the configuration cannot read the origin, stop instead of bypassing validation.

```powershell
Set-Location frontend
$env:PRAMAAN_API_ORIGIN = Read-Host 'Verified HTTPS Funnel origin'
npx vercel login
npx vercel link
# Choose your personal Hobby scope and a new project rooted at the current directory.
# Configure PRAMAAN_API_ORIGIN in that project's Preview settings before this command.
npx vercel deploy
```

6. Verify the preview before approving production. Compare both health routes. Confirm the browser receives two Secure, SameSite=Lax cookies, only the session is HttpOnly, and API responses are not cached. Test three roles, login refresh and logout, a missing-CSRF rejection, cross-user denial, fictional screening, comparison, audit, image and PDF retrieval, and persistence after a worker restart using the same directory. Confirm multipart uploads with fictional files near the configured limits and total response times under 120 seconds. Do not perform live biometric checks. If any gate fails, stop. Production requires a separate decision and the same verified origin in Production settings.
7. End the public window by stopping the foreground Funnel with Ctrl+C, checking `tailscale funnel status` and confirming public access has ended before stopping Uvicorn. Never repoint that hostname to a personal workspace while the Vercel rewrite exists. Remove or disable the preview when no longer needed.

## Verification boundary

A clean temporary copy of the frontend passed npm ci, TypeScript and Vite 6.4.6 production build (2,271 modules). The built client retained relative login requests and did not embed the test origin. Node accepted the expected configuration and rejected ten malformed or unsafe origin inputs. The real evaluator returned 0 with all 12 fictional specimens and both comparisons passing. An isolated HTTPS TestClient check confirmed three demo accounts, disabled web bootstrap, working model health, Secure host-only cookie attributes, CSRF rejection, successful logout and post-logout denial. No live Vercel or Funnel request was made. Linux bundle size, proxy cookie behavior, large uploads and hosted latency remain unverified.
