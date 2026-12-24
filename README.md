# PramaanLens AI — Document Intelligence & Forensics

> **Verify with intelligence. Review with confidence.**  
> **HACK-A-THRONE 2027 · MSU Baroda · Problem Statement 8**  
> **License:** MIT ([LICENSE](LICENSE)) · Clean-room original implementation · [GitHub Repository](https://github.com/Vrushant01/pramaanlens-ai)

**Use fictional specimen documents only.** The `0–100` review-priority score combines heuristic and deterministic signals to help human operators prioritize manual inspection. It does **not** estimate fraud probability, verify government PKI signatures, or replace human judgment.

---

## 1. Architecture Overview

```mermaid
flowchart LR
  UI["React 19 + TypeScript + Vite + Tailwind CSS v4"] -->|"Same-Origin /api (HttpOnly Cookie + X-CSRF-Token)"| API["FastAPI Workstation API"]
  API --> AUTH["Argon2id + Sessions + Rate Limiter + 3-Role RBAC"]
  API --> PIPE["Bounded Upload -> Raw SHA-256 -> RapidOCR ONNX -> Classifier -> ICAO/Indian Validation -> QR -> ELA/ORB/EXIF -> In-Memory YuNet+SFace -> Synthetic Registry"]
  PIPE --> RISK["Explainable 7-Signal Scorer (0-100) + ReportLab Redacted PDF"]
  API --> STORE["Dual Storage Backend:\n1) Local SQLite WAL + Disk Evidence\n2) Supabase PostgreSQL (RLS) + Private Storage Buckets"]
```

---

## 2. Core Features

- **Document Ingestion & OCR:** Chunk-bounded streaming uploads (`<= 10 MB`), JPG/PNG magic-byte & pixel-bomb verification, exact raw SHA-256 preservation, CPU `RapidOCR` ONNX extraction (`~1.1–4.4s` local), and 7-category heuristic classification with operator override.
- **Deterministic Document Validation:** ICAO Doc 9303 MRZ parsing & check digits (`TD3`/`MRV`/`TD1`), Indian Aadhaar Verhoeff checksum, strict Indian PAN holder-type syntax validation, Driving Licence syntax, expiry/impossible date checks, OCR-vs-MRZ reconciliation, and OpenCV QR/1D barcode decoding.
- **Image Forensics & Evidence Inspection:** JPEG Error Level Analysis (ELA) + heatmap, PNG high-pass noise residuals, ORB copy-move clustering (`NCC >= 0.88`), EXIF software anomaly inspection, portrait/text ROI checks, and interactive **Forensic Lab** (Side-by-Side, Overlay, Original, Heatmap, keyboard zoom/pan & fullscreen).
- **Transient 1:1 Facial Similarity:** Fail-closed SHA-256-verified OpenCV Zoo `YuNet` + `SFace` ONNX comparison strictly in RAM (`persisted_biometrics: false`) plus an experimental randomized webcam challenge.
- **Synthetic Registry & Cross-Document Check:** Keyed HMAC-SHA256 fictional registry (`missing != fraud`) and 1:1 cross-document identity consistency matrix.
- **Explainable Triage, Audit Custody & Reporting:** 7-signal weighted priority score (`0–100`) with evidence-completeness separation, transactional SHA-256 hash-chained `audit_events`, and privacy-masked ReportLab PDF exports.
- **Authentication & Role Isolation:** Argon2id password hashing, disabled web bootstrap option, `HttpOnly` + `Secure` + `SameSite=Lax` sessions, `X-CSRF-Token` validation, persistent brute-force rate limiting (`429`), forced password reset enforcement, and 3-role RBAC (`administrator`, `screening_officer` isolated per creator, `reviewer`).

---

## 3. Quick Start (Local & Hosted)

1. **Install & Setup:** Run `.\setup.bat` on Windows (or create Python 3.12 venv, `pip install -r backend/requirements.txt`, `python backend/scripts/download_face_models.py`, and `npm --prefix frontend ci && npm --prefix frontend run build`).
2. **Environment Configuration:** Copy `config.example` to `.env` (never commit `.env`). Keep `PRAMAAN_STORAGE_BACKEND=sqlite` for offline local operation, or set `PRAMAAN_STORAGE_BACKEND=supabase` with `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, and `SUPABASE_DB_URL` (IPv4 pooler `:6543`).
3. **Bootstrap Admin Account (if DB empty):**
   ```powershell
   .\backend\.venv\Scripts\python.exe backend\scripts\bootstrap_accounts.py --admin --username admin --full-name "System Administrator"
   ```
4. **Launch:** Run backend (`uvicorn app.main:app --host 127.0.0.1 --port 8000` inside `backend/`) and frontend (`npm --prefix frontend run dev`), or use `.\start_dev.bat`.

For detailed **Supabase Free** + **Render Free Docker** production instructions, see [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md).

---

## 4. Demonstration Specimen Kit (`DEMO_TEST_DOCUMENTS`)

Upload-ready `SPECIMEN — NOT VALID` test images across all 6 document categories (Passport, National ID/Aadhaar, Tax ID/PAN, Visa, Driving Licence, Border Permit) plus 5 synthetic portraits are indexed with a 3-minute hackathon walkthrough in [DEMO_TEST_DOCUMENTS/README.md](DEMO_TEST_DOCUMENTS/README.md).

---

## 5. Documentation Index

- **Security & Privacy Audit:** [SECURITY_REVIEW.md](SECURITY_REVIEW.md)
- **Supabase & Render Deployment Guide:** [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md)
- **Known Limitations:** [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md)
- **Test Verification Report:** [FINAL_TEST_REPORT.md](FINAL_TEST_REPORT.md)
- **Production & Docker Verification Report:** [PHASE_19B_REPORT.md](PHASE_19B_REPORT.md)
- **Supabase Setup Details:** [SUPABASE_SETUP.md](SUPABASE_SETUP.md)
- **Third-Party Licenses:** [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)
