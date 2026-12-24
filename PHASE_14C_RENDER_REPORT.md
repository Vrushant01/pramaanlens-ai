# Phase 14C · PramaanLens AI on Render Free

## Status — deployment paused

Render authentication and workspace selection succeeded. GitHub CLI confirmed repository access. No branch was pushed, service provisioned or billing activated. Render's repository authorization, live HTTPS, cold start, peak memory, OCR, forensics, comparison, PDF and role workflows remain unverified. There is no public URL.

The pre-simplification Linux image built successfully (853,063,710 bytes). The Docker cgroup reported 512,000,000 bytes, zero swap and 10,000/100,000 CPU quota. React, the JS bundle and health check were ready in 29.24 seconds including client overhead. A health probe during screening took 60 ms. Admin login, CSRF and blocked intake checks passed locally. The baseline and inconsistent-field specimens returned successful OCR and forensic results in 254.72 and 117.59 seconds. The third request exceeded the test client's 300-second timeout. Peak memory observed before failure was at least 259,366,912 bytes. CPU throttling occurred in almost every period. This does not establish a Render provider timeout.

Separate experimental runs under the same limits produced these results. Neither change was applied to the Dockerfile.

| Experiment | Baseline | Second sample | Peak bytes |
|---|---:|---|---:|
| 4 MiB allocation thresholds | 324.11 s | Face comparison 84.40 s | 302907392 |
| jemalloc | 218.57 s | Expired passport 188.40 s | 364998656 |

These were partial tests. The full suite, PDF, cross-document and restart checks did not finish under the target limits. Rerun the combined build and compatibility suite after UI changes before publishing.

**Fictional demo only. Cases, sessions, evidence, reviews and account changes reset on restart, redeploy or spin-down.** A new temporary directory and database are created at each process start. There is no persistent disk. The demo login page displays the reset warning. Keep all real documents and personal data out of this service, including free-text fields.

## Deployment

The isolated branch is `codex/render-free`. The release tag and main branch remain unchanged. One Docker service builds React with Node 22 and serves the generated files from the same FastAPI origin as `/api`. It runs as UID 10001, listens on the injected PORT and answers GET /healthz outside the screening queue. A single worker serializes API operations. No external frontend host, paid database, laptop tunnel or migration is needed.

The hosted entry point disables public administrator setup, arbitrary document ingestion and camera submissions. Only bundled fictional samples can enter screening. Existing OCR, ONNX, forensic analysis, face comparison, synthetic registry, heuristic review priority, authentication, role checks and CSRF validation are retained. Local upload controls may remain visible but the hosted server rejects those requests.

## Reproduction

From the repository root on Linux amd64 with Docker and cgroup v2, run

```sh
docker build -f Dockerfile.render -t lens:render .
python3 deploy/render/verify.py
```

The test client uses isolated loopback with no ports published. It forwards Secure cookies manually for local HTTP only. The public HTTPS verifier uses the normal cookie jar. To rerun it with backend dependencies installed, set PRAMAAN_DEMO_OFFICER_PASS privately and run `python deploy/render/live.py https://YOUR-SERVICE.onrender.com`. This creates two fictional cases.

## Account and GitHub setup

1. Sign in at [Render](https://dashboard.render.com/). In Account Settings → Git Deployment Credentials connect GitHub and allow only Vrushant01/pramaanlens-ai. See [Render GitHub integration](https://render.com/docs/github). Stop if asked for payment.
2. For a new installation only, select New → Blueprint, that repository, branch `codex/render-free` and `render.yaml`. Review one Free web service, no disk and no other resources. Avoid a duplicate if a service already exists. The equivalent direct service uses Dockerfile.render, repository root, health check /healthz and auto-deploy off.
3. The three PRAMAAN_DEMO_*_PASS variables must be distinct random secrets. The Blueprint generates them. In the service Environment tab, use the OFFICER value with demo_officer, REVIEWER with demo_reviewer and ADMIN with demo_admin. Keep privileged access private. Never paste credentials into chat or source control.
4. Verify the returned HTTPS URL, health, login and a single fictional screening before demonstrations. Avoid batch screening and simultaneous users. [Render Free](https://render.com/docs/free) spins down after 15 minutes without incoming traffic and shares usage allowances across the workspace.
