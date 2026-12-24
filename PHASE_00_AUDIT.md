# PHASE 00 — Technical Audit of Reference Repository (`ScholarlyAdeeb/Pehchaan`)

**Project:** HACK-A-THRONE 2027, MSU Baroda  
**Problem Statement:** PS 8 — AI-Based Fake Identity & Document Screening System  
**Reference Inspected:** `https://github.com/ScholarlyAdeeb/Pehchaan` (HEAD commit `6bad202bddfcbd224129dcff8f48f1c543c2aa0d`)  
**Audit Date:** 2026-12-22  
**Status Classification:** `IMPLEMENTED` | `PARTIAL` | `MISSING` | `UNVERIFIED`

> **Verification Scope Note:** This is a static source-code and repository audit only. No dependencies were installed, no models were trained, and no runtime tests or builds from the reference repository were executed in this workspace. Any runtime test counts reported in the reference `README.md` or `docs/TECHNICAL_ARCHITECTURE.md` are cited as **author-claimed / UNVERIFIED**.

---

## 1. Repository License & Reuse Permissions

- **Status:** `MISSING` (No open-source license present)
- **Findings:**
  - GitHub repository metadata (`https://api.github.com/repos/ScholarlyAdeeb/Pehchaan`) returns `license: null`.
  - No `LICENSE`, `COPYING`, or `NOTICE` file exists anywhere in the repository tree.
  - No SPDX license identifier or copyright grant appears in `README.md`, `Pehchaan/package.json` (`"private": true`), `mobile/package.json` (`"private": true`), `backend/requirements.txt`, or source headers.
- **Legal & Hackathon Conclusion:** Under default copyright law, code published without an explicit license is **"All Rights Reserved."** Copying, modifying, or redistributing the source code, UI components, synthetic card templates, or assets is **not permitted**.
- **Recommendation:** Build an **independent, clean-room original implementation** for HACK-A-THRONE 2027 using appropriately licensed open-source libraries (MIT, Apache-2.0, BSD-3-Clause), using `Pehchaan` solely as external architectural research.

---

## 2. Complete Architecture & Technology Stack

- **Status:** `IMPLEMENTED` (Architecture present in repo; runtime `UNVERIFIED`)
- **Topology:** 3-tier web + AI engine + database + optional Hyperledger Fabric ledger + Capacitor Android wrapper:

| Layer | Directory | Tech Stack | Role |
|---|---|---|---|
| **Frontend Dashboard** | `Pehchaan/src/` | React 19, TypeScript, Vite 6, Tailwind CSS 4, Motion, Recharts, PWA (`public/sw.js`) | Role-based UI, camera/file capture, reports, admin & security consoles |
| **API Gateway** | `Pehchaan/server.ts`, `Pehchaan/server/` | Express 4, TypeScript (`tsx`/`esbuild`), `pg`, `bcryptjs`, `jsonwebtoken`, `helmet`, `@hyperledger/fabric-gateway` | Auth/RBAC, CSRF, mTLS proxy to AI engine, hash-chain, Merkle batches, offline outbox |
| **AI Screening Engine** | `backend/app/` | Python 3.11+, FastAPI, Uvicorn, Pydantic v2, PyTorch, torchvision, OpenCV headless, Pillow, NumPy, `pytesseract`, `psycopg`, `cryptography` | Document classification, Faster R-CNN localization, Tesseract OCR, validation, ELA/ORB/EXIF, YuNet/SFace, risk scoring |
| **Databases** | `Pehchaan/server/neon.ts`, `backend/app/modules/records/` | PostgreSQL (Neon serverless) + local SQLite (`issued_documents.sqlite`) + disk JSON outbox (`Pehchaan/server/outbox.ts`) | Scans, audit logs, users, checkpoints, Merkle batches, forgery registry, synthetic issued-docs reference |
| **Blockchain Ledger** | `fabric/` | Hyperledger Fabric 2.5 (Docker), Go chaincode (`fabric/chaincode/auditledger/auditledger.go`) | Immutable anchoring of Merkle batch roots (`AnchorBatch`, `GetBatch`, `VerifyRoot`, `ListBatches`) |
| **Mobile Wrapper** | `mobile/` | Capacitor 8 Android shell (`mobile/capacitor.config.json`, `MainActivity.java`) | Thin WebView pointing to `https://tumharipehchaan.vercel.app` with `www/offline.html` fallback |

---

## 3. Frontend, Gateway, Backend, Database & Mobile Architecture

- **Frontend (`Pehchaan/src/`):** State-driven SPA mirroring pathname in `Pehchaan/src/App.tsx` (`parsePath`, `AuthenticatedApp`). Communicates with Express gateway over `/api/*` via `Pehchaan/src/services/apiFetch.ts` (auto-attaches `X-CSRF-Token`, auto-refreshes expired 15-minute access cookies via `/api/auth/refresh`).
- **Gateway (`Pehchaan/server.ts`):** Serves Vite middleware in dev (`npm run dev`) or static `dist/` in production, and exports `createApp()` for Vercel (`Pehchaan/api/index.js`, `Pehchaan/vercel.json`). Calls the Python engine over **mutual TLS + `x-engine-key`** (`Pehchaan/server/engine-transport.ts`, `Pehchaan/server/screening.ts`).
- **Backend (`backend/app/main.py`, `backend/run_engine.py`):** FastAPI service enforcing `x-engine-key` (`require_engine_key`) and optional `x-checkpoint-id` (`enforce_checkpoint_access`). `POST /api/documents/scan` (`backend/app/api/routes_documents.py`) runs classifier, OCR, tampering, and face detection concurrently via `ThreadPoolExecutor(max_workers=4)`.
  - *Architectural Duplication:* `backend/app/modules/security/` (`auth.py`, `timestamping.py`, `signed_batches.py`, `incident.py`, `insider_threat.py`, `retention.py`) duplicates features implemented in TypeScript inside `Pehchaan/server/`. `routes_documents.py` still invokes `create_scan_receipt` locally (`routes_documents.py:422`).
- **Database (`Pehchaan/server/neon.ts`):** Auto-creates 13+ PostgreSQL tables (`pehchaan_scans`, `pehchaan_audit_logs`, `pehchaan_users`, `pehchaan_checkpoints`, `pehchaan_decisions`, `pehchaan_forgery_registry`, `pehchaan_anchor_batches`, `pehchaan_refresh_tokens`, `pehchaan_system_logs`, `pehchaan_ref_*`). Falls back to in-memory arrays or disk outbox (`Pehchaan/server/outbox.ts`) when DB is unreachable on a checkpoint machine (`localStateEnabled()`).
- **Mobile (`mobile/`):** Thin Capacitor 8 Android wrapper (`appId: in.gov.pehchaan.app`). Does not embed the AI engine or frontend bundle; requires live hosted URL (`mobile/README.md` notes it has **not been tested on a physical phone**).

---

## 4. OCR Extraction (Passport, Visa, National ID, Driving Licence, Permits)

- **Overall Status:** `PARTIAL`
- **Pipeline (`backend/app/modules/ocr/engine.py`):**
  1. Preprocessing (`preprocessing.py`): Tesseract OSD orientation, deskew, denoise, contrast enhancement (primary + lightly processed `light_text` fallback).
  2. Faster R-CNN Region Localization (`backend/app/modules/localization/detector.py`) + single-line crop OCR (`backend/app/modules/ocr/region_fields.py`).
  3. Layout guard (`assess_layout` in `region_fields.py`): merges region reads only if ≥75% of detected boxes parse as valid field types and instance counts match the known template; otherwise falls back to full-page regex extraction.
- **Per-Document Breakdown:**
  - **Passport:** `IMPLEMENTED` (for ICAO TD3/TD1 + synthetic Indian template) — `mrz_parser.py` parses 2×44 TD3 / 3×30 TD1 MRZ (`_find_td3_lines`, `_repair_by_check_digits`), `indian_extractors.py` (`extract_passport_visual_fields`) extracts visual zone fields.
  - **Aadhaar / National ID:** `IMPLEMENTED` for Indian Aadhaar (`indian_extractors.py` `extract_aadhaar_fields`: 12-digit Aadhaar & 16-digit VID, DOB/YOB, gender, address, pincode); generic `national_id` aliases `aadhar` (`routes_documents.py:_EQUIVALENT_TYPES`). Non-Aadhaar national IDs are `PARTIAL` (generic fallback).
  - **PAN Card:** `IMPLEMENTED` (`indian_extractors.py` `extract_pan_fields`, `_find_pan` with look-alike character correction).
  - **Driving Licence:** `IMPLEMENTED` for Indian RTO format (`indian_extractors.py` `extract_dl_fields`: `_DL_PATTERNS`, `_INDIAN_STATES_RTO`, `_COV_TYPES`, `valid_till`).
  - **Visa & Border Permit:** `PARTIAL` — `field_extractors.py` (`extract_visa_fields`, `extract_permit_fields`) uses simple label regexes on full-page OCR only; neither MobileNetV2 classifier (`classifier.py`) nor Faster R-CNN (`region_fields.py:_KEYS`) supports visa or permit layouts.
  - **QR / Barcode Extraction:** `MISSING` at scan runtime (`region_fields.py:TEXT_CLASSES` excludes `qr_code` and `barcode`; no QR/PDF417 decoder runs in `routes_documents.py`).

---

## 5. Document Validation Rules

- **Status:** `PARTIAL` (`backend/app/modules/validation/rules_engine.py`, `schemas.py`, `backend/app/modules/reference/lookup.py`)
- **Implemented Rules:**
  - **Passport (`validate_passport`):** MRZ presence, ICAO 9303 7-3-1 check digits (`passport_number`, `date_of_birth`, `date_of_expiry`, `personal_number` as warning, `composite_valid`), expiry check, implausible age (<0 or >120), `KNOWN_COUNTRY_CODES` (partial 30-country list in `schemas.py`), MRZ vs visual name (`SequenceMatcher < 0.55`), visual-vs-MRZ mismatch (`VIZ_MRZ_MISMATCH_*`), PSK code check (`psk_directory.json`).
  - **Aadhaar / PAN / DL (`validate_generic`):** Aadhaar Verhoeff checksum (`verhoeff_checksum`), PAN regex (`ABCDE1234F`), DL state-RTO code (`dl_format_valid`, warning only), required fields, `expiry_date`/`valid_till`, `issue_date > expiry_date`.
  - **Reference Lookups (`lookup.py`):** Pincode vs state (`pincodes_sample.json` — sample only; missing pincodes return `True`), e-Visa eligibility (`evisa_countries.json`), visa plausibility (`visa_nationality_matrix.json`).
- **Gaps:** `backend/data/reference/datasets_catalog.json` lists 45 `data.gov.in` datasets, of which **only 7 are `seeded` and 38 remain `pending`**. No full ISO-3166 country list (`KNOWN_COUNTRY_CODES` has 30 entries) and no international DL/visa format validation.

---

## 6. Tampering Detection (Photo Replacement, Text Manipulation, Stamp Forgery, Metadata)

- **Overall Status:** `PARTIAL` (`backend/app/modules/tampering/`)
- **Photo Replacement:** `PARTIAL`
  - Current `main` branch runs only page-wide ELA (`ela.py`: JPEG quality 90 recompression, flags if >1.5% of image exceeds `max(mean*4, 25)` and `max_error > 72`). Because a passport/ID portrait is a small fraction of the card, global ELA averages out localized photo swaps.
  - Note: An **unapplied patch file** (`0001-Catch-swapped-photos-and-one-face-carrying-two-ident (1).patch`) sits uncommitted/unapplied at repo root containing a portrait-vs-rest ELA check (`eval_portrait_ela.py`), confirming this gap exists in active code.
- **Text Manipulation:** `PARTIAL`
  - Detected primarily when printed text disagrees with MRZ (`VIZ_MRZ_MISMATCH_*` in `rules_engine.py`) or triggers global ELA. No font/kerning anomaly detector, noise-map (SRM/Noiseprint), or localized text-patch forensics exist.
- **Stamp Forgery:** `MISSING`
  - `localization/detector.py` lists `"stamp"` (class 11) and `get_stamp_region()`, and `synthetic_generator.py` draws a red `"STAMP"` oval, **but** `train_region_detector.py` does not train on stamps (`region_detector_metrics.json` evaluates 15 classes with no `stamp`), and no stamp verification/ink/template module exists.
  - `copy_move.py` (ORB self-matching with displacement binning) uses `COPY_MOVE_MATCH_THRESHOLD = 100`, which `README.md` acknowledges misses small cloned stamps/patches.
- **Metadata Detection:** `IMPLEMENTED` with **major client-side flaw** (`metadata_analysis.py` + `NewScanView.tsx`).
  - `metadata_analysis.py` checks EXIF `Software` against 11 editor signatures (`photoshop`, `gimp`, `canva`, etc.) and `DateTimeOriginal != DateTime`.
  - **Flaw:** `Pehchaan/src/components/NewScanView.tsx` (`fitToBudget`, `prepareImage`) re-encodes non-JPEG, oversized (>3000px / >2.9MB), or camera-captured images via HTML5 `<canvas>` (`canvas.toDataURL('image/jpeg', ...)`), which **strips EXIF metadata** before upload and introduces client-side JPEG recompression prior to ELA.

---

## 7. Face Detection, Face Matching & Liveness Capabilities

- **Face Detection:** `IMPLEMENTED` (`backend/app/modules/face/detector.py`) — OpenCV YuNet (`face_detection_yunet_2023mar.onnx`) with Haar cascade fallback; `pick_portrait` filters out passport ghost/watermark faces using tonal range (`>= 70`) and Laplacian sharpness.
- **Face Matching:** `IMPLEMENTED` (`backend/app/modules/face/verifier.py`) — OpenCV SFace (`face_recognition_sface_2021dec.onnx`, cosine similarity: match ≥ 0.45, mismatch < 0.30, uncertain in between), optional `face_recognition` (dlib), and a weak histogram+ORB fallback when ONNX models are missing.
  - Note: Cross-scan face deduplication ("one face carrying two identities", `face_index.py`) is **MISSING** from active code (present only inside the unapplied `.patch` file).
- **Liveness / Presentation Attack Detection:** `MISSING` — No blink/head-pose challenge, passive anti-spoofing CNN, depth/texture analysis, or screen/print replay detection. Live capture (`NewScanView.tsx`) grabs a single static webcam frame.

---

## 8. Risk Scoring, Database Checks & Audit Trail

- **Risk Scoring:** `IMPLEMENTED` (`backend/app/modules/risk/risk_engine.py`, `evaluation.py`)
  - Weighted score across applicable signals (Validation `0.30`, Tampering `0.35`, Face `0.20`, Records `0.15`), renormalized when optional signals (e.g., live selfie, unknown record) do not run.
  - Hard floors: `66` (critical validation fail / `"tampered"` forensics / records conflict), `85` or `90` (face mismatch), `45` (uncertain face or unreadable identity). Bands: `0–30 CLEAR`, `31–65 REVIEW`, `66–100 REJECT` (mapped to `HIGH RISK` in gateway).
- **Database Checks:** `PARTIAL`
  - *Local Synthetic Reference (`issued_documents.py`):* SQLite DB built from synthetic cardgen (`1,200` cards / `300` invented people) using keyed HMAC hashes (`PII_HASH_KEY`).
  - *Earlier Screenings (`crosscheck.py`):* Queries `pehchaan_scans` by `doc_number_hash` for name/DOB conflicts or officer-confirmed prior rejections.
  - *Forgery Registry (`forgery_registry.py`):* 256-bit page + 64-bit portrait DCT perceptual hashes stored in `pehchaan_forgery_registry`.
  - *Missing:* External government APIs (UIDAI/DigiLocker, Passport Seva, Vahan/Sarathi, Income Tax), Interpol SLTD, or immigration watchlists.
- **Audit Trail & Tamper Evidence:** `IMPLEMENTED` (with caveats)
  - Layer 1: PostgreSQL SHA-256 hash chain (`neon.ts`, `hashchain.ts`).
  - Layer 2: HMAC-SHA256 signed audit logs (`signAuditLog`, verified on read in `server.ts`).
  - Layer 3: Ed25519-signed Merkle batches (`trust.ts`, `sealBatch`) + standalone verifiable receipts (`receiptFor`, `verifyReceipt`).
  - Layer 4: Hyperledger Fabric 2.5 anchoring (`fabric.ts`, `auditledger.go`) — **single-org (`SSBMSP`), single-orderer** local Docker setup; RFC 3161 TSA unimplemented/unconfigured and OpenTimestamps off by default (`ANCHOR_OPENTIMESTAMPS`).

---

## 9. Actual Implementation vs Mocked / Simulated / Incomplete

| Component | Classification | Details |
|---|---|---|
| Auth, RBAC, CSRF, Session Rotation | `IMPLEMENTED` | Full Express + Postgres implementation (`server.ts`, `session.ts`, `security.ts`) |
| Offline Outbox & Sealed Auth Cache | `IMPLEMENTED` | Disk queue & HMAC-sealed `auth-cache.json` (`outbox.ts`, `offline-auth.ts`); checkpoint host only |
| Hash Chain, Merkle Batches, Receipts, UEBA, CERT-In Report | `IMPLEMENTED` | Working logic in `trust.ts`, `neon.ts`, `hashchain.ts` |
| Hyperledger Fabric Anchoring | `PARTIAL` | Real chaincode & gateway client, but 1-org/1-orderer only (`fabric/network/`) |
| Document Classifier & Region Detector | `PARTIAL` | Real PyTorch training/inference code, trained/evaluated **solely on single-template synthetic cards** (`cardgen`); real-world generalization `UNVERIFIED` |
| OCR + MRZ + Indian Rules | `IMPLEMENTED` / `PARTIAL` | Strong on synthetic Passport/Aadhaar/PAN/DL; weak/generic on Visa/Permit and unfamiliar real layouts |
| Tampering Forensics | `PARTIAL` | Global ELA + conservative ORB + EXIF; portrait ELA & face-dedup index sitting unapplied in `.patch`; no stamp forgery |
| Face Verification & Liveness | `PARTIAL` / `MISSING` | YuNet+SFace implemented; **no liveness/anti-spoofing** |
| Reference Data & Watchlists | `PARTIAL` / `MISSING` | 7/45 datasets seeded (sample JSONs); 38 pending; no watchlists |
| Model Integrity Verification | `PARTIAL` (Broken) | `provenance.py` checks `backend/model_manifest.json`, which **does not exist in repo** (fails open) |
| Multilingual UI | `PARTIAL` | `I18nContext.tsx` translates login/nav/overview; working views remain English |
| Mobile Android App | `PARTIAL` / `UNVERIFIED` | Thin Capacitor WebView shell; author states untested on physical device |

---

## 10. Model Weights, Missing Datasets, Dependencies & Hardware Requirements

- **Artifacts Missing from Git (git-ignored or generated locally):**
  - `backend/training/document_classifier.pth` (MobileNetV2, 4 classes)
  - `backend/models/localization/region_detector.pt` (Faster R-CNN ResNet-50 FPN, 15 field classes)
  - `backend/models/face/face_detection_yunet_2023mar.onnx` & `face_recognition_sface_2021dec.onnx` (OpenCV Zoo)
  - `backend/training/data_generated/` (1,200 synthetic cards) & `backend/data/registry/issued_documents.sqlite`
  - `backend/model_manifest.json`, `backend/certs/*`, `.env` files
- **Hardware Requirements:**
  - *Training:* Faster R-CNN trained on NVIDIA RTX 4070 GPU (`docs/TECHNICAL_ARCHITECTURE.md`).
  - *Inference:* ~110 ms/image on CUDA GPU vs ~2,000 ms/image on CPU for Faster R-CNN (`README.md`). Runs on standard Windows CPU (8+ GB RAM recommended for PyTorch + FastAPI + Node + Tesseract).
  - *Fabric:* Requires Docker Desktop (adds significant RAM/CPU overhead).

---

## 11. Windows Installation Requirements & Zero-Cost Local Execution

- **Host Prerequisites (Windows):**
  - Python 3.11+ (workspace currently has Python 3.12.5)
  - Node.js 20+ & npm
  - Tesseract OCR 5 binary (`winget install --id UB-Mannheim.TesseractOCR -e`, configured via `TESSERACT_CMD`)
  - Git Bash + Docker Desktop (only if running Hyperledger Fabric)
  - JDK 21 + Android SDK Platform 36 (only if building Capacitor APK)
- **Zero-Cost Local Execution Options:**
  - All AI models (Tesseract, OpenCV YuNet/SFace, PyTorch CPU wheels) run 100% locally at zero API cost.
  - Database can run on local PostgreSQL or SQLite (eliminating Neon cloud dependency), and the gateway/frontend can run locally on `localhost:3000` without Vercel.
  - Note: `Pehchaan`'s `start_all.bat` automates Windows setup, but `Pehchaan` code cannot be reused due to missing license.

---

## 12. Security & Privacy Issues

| Severity | Finding | File Reference |
|---|---|---|
| **High** | **Fail-open model integrity check:** `backend/model_manifest.json` is missing from repo; `model_trusted()` logs a warning and returns `True` when manifest entry is `None`, allowing unverified `.pt`/`.pth`/`.onnx` loading. | `backend/app/modules/provenance.py:66-76` |
| **Medium** | **Client-side EXIF stripping & JPEG recompression:** `fitToBudget()` / `prepareImage()` draws non-JPEG, >3000px, or camera images onto HTML5 `<canvas>`, stripping EXIF metadata before `metadata_analysis.py` sees it and altering compression history before ELA. | `Pehchaan/src/components/NewScanView.tsx:35-65` |
| **Medium** | **Postgres TLS verification disabled:** `rejectUnauthorized: false` on `Pool` accepts self-signed/MITM DB certificates. | `Pehchaan/server/neon.ts:91-93` |
| **Medium** | **Permissive CSP:** Helmet `scriptSrc` allows `'unsafe-inline'` and `'unsafe-eval'`, reducing XSS protection around `pehchaan_csrf` cookie access. | `Pehchaan/server.ts:165-167` |
| **Medium** | **Hardcoded demo accounts & published credentials:** Three demo accounts are protected against password changes/deactivation by default (`DEFAULT_DEMO_ACCOUNTS`) with passwords published in `README.md`. | `Pehchaan/server/security.ts:25-39` |
| **Medium** | **Ephemeral/Optional backend keys:** `AUTH_SECRET_KEY` and `AUDIT_SIGNING_KEY` auto-generate per process if unset; missing `PII_HASH_KEY` causes `hash_document_number()` to return `None` silently. | `backend/app/config.py:72-76`, `backend/app/modules/records/pii.py:24-29` |
| **Low/Design** | **In-memory rate limiter on serverless:** `RateLimiter` stores attempts in process memory, which resets across serverless cold starts. | `Pehchaan/server/hashchain.ts:121-155` |

---

## 13. Missing Features Compared with PS 8

1. **Multi-template Real-World Generalization:** Models only validated on 1 synthetic template per doc type; fails on varied state DLs, foreign passports, visas, permits, and real-world lighting/glare/holograms.
2. **Visa & Border Permit AI Support:** No trained classifier class, region detector layout, or visa/permit-specific validation beyond generic regexes.
3. **Stamp & Seal Forgery Detection:** Listed in design/schemas, not trained or implemented.
4. **Face Liveness / Anti-Spoofing:** No active or passive presentation-attack detection (photo-of-photo, screen replay, mask).
5. **Localized Photo-Swap & Text-Splice Forensics:** Portrait-vs-background ELA and cross-identity face deduplication are unapplied (`.patch`); no deepfake/GAN/frequency-domain splice detection.
6. **Machine-Readable Code Verification:** No QR/PDF417 decoding or cryptographic signature verification (e.g., Aadhaar Secure QR, PAN QR) cross-checked against OCR text.
7. **External Watchlist / Blacklist / Revocation Screening:** Only local synthetic SQLite + earlier PEHCHAAN scans.
8. **Multi-Page / PDF Document Ingestion & Batch Queue:** `NewScanView.tsx` rejects PDFs; single-document UI flow only.

---

## 14. Existing UI Routes & Frontend Components

- **Routing Mechanism (`Pehchaan/src/App.tsx`):** Pathname-synced React state (`parsePath`, `KNOWN_SCREENS`) with role-gated access (`canAccess`).
- **Routes & Views:**
  - `/` (`overview`) → `OverviewView.tsx`, `RiskDistributionVisualizer.tsx`, `LiveClock.tsx`
  - `/new-scan` (`new-scan`) → `NewScanView.tsx`
  - `/screening-report` (`screening-report`) → `ScreeningReportView.tsx`, `screening/DecisionsAndReceipt.tsx`, `screening/ScreeningParts.tsx`
  - `/audit-trail` (`audit-trail`) → `AuditTrailView.tsx`
  - `/system-health-and-docs` (`system-health-and-docs`) → `SystemHealthDocsView.tsx`
  - `/admin-portal` (`admin-portal`) → `AdminPortalView.tsx`
  - `/officer-status` (`officer-status`) → `OfficerStatusView.tsx`
  - `/system-logs` (`system-logs`) → `SystemLogsView.tsx`
  - `/security` (`security`) → `SecurityView.tsx`
  - `/privacy`, `/terms`, `*` → `PrivacyPolicyView.tsx`, `TermsView.tsx`, `NotFoundView.tsx`
- **Pre-Auth & Chrome:** `GateScreen.tsx`, `TricolorBackdrop.tsx`, `LoginView.tsx`, `DemoLoginsNote.tsx`, `ChangePasswordView.tsx`, `CheckpointSelector.tsx`, `Header.tsx`, `Sidebar.tsx`, `MobileBottomNav.tsx`, `CheckpointSwitcher.tsx`, `RemoteLocationSyncBar.tsx`, `PWAInstallButton.tsx`, `CookieConsent.tsx`.

---

## 15. Opportunities for Independent Original Implementation & Innovation (HACK-A-THRONE 2027)

Because `ScholarlyAdeeb/Pehchaan` lacks a permissive license, we should build an **original, MIT-licensed system** from scratch that directly solves the audited gaps:

1. **Raw-Byte Multipart Upload (Preserving Forensics):** Send raw image files (`multipart/form-data`) directly without browser `<canvas>` re-encoding so EXIF metadata, JPEG quantization tables, and ELA error maps remain intact.
2. **True Core AI Tampering Innovation:**
   - **Region-Aware Forensics:** Compare ELA, noise residual (SRM high-pass filters), and JPEG double-compression artifacts specifically inside detected **portrait**, **date/number text**, and **stamp** ROIs versus card background.
   - **Stamp & Seal Verification Module:** Color/ink segmentation + structural/feature similarity + edge-blending detection to flag pasted or forged visa/entry stamps.
3. **Liveness & Anti-Spoofing (Zero-Cost Local):** Lightweight client/server active challenge (MediaPipe FaceMesh / landmark blink & head-pose) + passive moiré/glare/screen-replay detection.
4. **Layout-Agnostic OCR + QR Cross-Verification:** Use Apache-2.0 **RapidOCR / PaddleOCR (ONNX)** or Tesseract with layout-independent key-value extraction, plus **QR/Barcode decoding (`pyzbar` / OpenCV)** to cross-verify Aadhaar/PAN/Visa QR payloads against printed text and MRZ check digits.
5. **Cross-Identity Face Index:** Maintain local anonymized face embeddings (e.g., InsightFace / OpenCV SFace in SQLite/FAISS) to flag one person presenting multiple distinct identities (`FACE_MULTI_IDENTITY_CONFLICT`).
6. **Lean Local-First Stack:** Consolidate into a clean **FastAPI (Python) + SQLite/PostgreSQL + React/Vite** architecture with cryptographic SHA-256 hash-chained + Ed25519-signed Merkle audit logs, running 100% locally on Windows CPU at zero cloud/API cost (avoiding unnecessary Docker Fabric/Vercel split-brain complexity unless multi-node anchoring is demonstrated).
