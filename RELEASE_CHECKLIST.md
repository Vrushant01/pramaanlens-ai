# RELEASE CHECKLIST — PramaanLens AI (Document Intelligence & Forensics)

> Historical checkpoint. For the approved hackathon edition see [current setup](README.md), [project status](PROJECT_STATUS.md) and [Phase 12A results](PHASE_12A_FINAL_REPORT.md).

**Target:** HACK-A-THRONE 2027 Screening Round · Independent Source Audit (`Phase 9E`)  
**Last Verified:** 2026-12-23

---

## Automated Checks Verified

- [x] Source code audit: `0` `console.log`/`dangerouslySetInnerHTML`/`eval(`/shell=True issues; `0` hardcoded secrets; quoted path bug fixed in [`start_dev.bat`](start_dev.bat); atomic bootstrap guard & `VERIDOC_COOKIE_SECURE` added for HTTPS reverse-proxy readiness.
- [x] Git configuration verified: [`.gitignore`](.gitignore) excludes `.venv`, `node_modules`, `frontend/dist`, Python/Vite caches, `.env`/keys, SQLite DBs (`*.db*`), `backend/data/`, `backend/demo_data/`, uploads, and `*.onnx` weights.
- [x] Licenses preserved: [`LICENSE`](LICENSE) (MIT) + [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) (`argon2-cffi`, `reportlab`, `lucide-react`, `RapidOCR`, `YuNet`, `SFace`, and generated fictional portraits).
- [x] ONNX model integrity verified (`backend\scripts\download_face_models.py`).
- [x] Backend suite passing: **`38 / 38` tests** (`126.64s`, exit code `0`).
- [x] Frontend build passing: `tsc --noEmit && vite build` (`3.51s`, exit code `0`), **`npm audit`: `0` vulnerabilities**.
- [x] Playwright isolated headless Edge QA passing across all screens at `1920x1080`, `1366x768`, `390x844` mobile, and `prefers-reduced-motion: reduce` (**`0` console errors**, **`0` unexpected HTTP `>= 400` errors**).
- [x] Clean source export archive created and verified outside workspace (`PramaanLens_AI_COMPLETE_PROJECT.zip`).

---

## Remaining Manual Steps Before Public Push

1. Optional physical-device webcam check for the experimental movement challenge in Chrome/Edge (`New Screening -> Start Webcam`).
2. Commit & Push only when approved by repository owner:
   ```bat
   git add .
   git status
   git commit -m "Complete PramaanLens AI Phase 9A-9E release build"
   ```
