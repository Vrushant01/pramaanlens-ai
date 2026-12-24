# PHASE 02 REPORT — Document Intelligence and Forensics

**Project:** VeriDoc AI (HACK-A-THRONE 2027 · PS 8)  
**Date:** 2026-12-22  
**Status:** Phase 2 Complete (Verified Locally)

---

## 1. Implemented Features

### 1.1 Document Classification (`backend/app/modules/classification/classifier.py`)
- Heuristic OCR-and-structure identification across 7 categories: `passport`, `visa`, `aadhaar`, `pan`, `driving_license`, `permit`, and `unknown`.
- Explicitly flags `classification_source` (`"heuristic_ocr_structure"` vs `"manual_override"`) and `ml_classifier_used: false` so heuristic classification is never misrepresented as ML classification.
- Supports manual document type override via upload `doc_category_hint` or post-upload `PATCH /api/screenings/{id}/document-type` (re-running validation and logging `DOCUMENT_TYPE_OVERRIDDEN`).

### 1.2 Document Validation (`backend/app/modules/validation/mrz.py`, `validator.py`)
- **ICAO Doc 9303 MRZ Parser:** Clean-room implementation for TD3 (`2×44`), MRV-A (`2×44`), MRV-B (`2×36`), and TD1 (`3×30`) with exact 7-3-1 check digits and composite check verification.
- **Indian Document Rules:** Aadhaar 12-digit leading-digit + Verhoeff checksum (`verhoeff_valid`), PAN `AAAAA9999A` + 4th-character entity code check, Indian state/UT RTO prefix check for Driving Licences.
- **Visa & Permit Support:** Structured field extraction (`visa_number`, `visa_type`, `entries`, `stay_duration`, `permit_number`, `permit_type`, `valid_from`, `valid_till`) plus MRZ checks when MRV lines are present.
- **Dates & Consistency:** Impossible calendar date detection (e.g. `31/02/2020`), expiry checks, `issue_date <= expiry_date`, DOB plausibility, and visual OCR vs MRZ consistency (`document_number`, `date_of_birth`, `date_of_expiry`, `name`).
- **Unknown Document Handling:** Explicit `NOT_APPLICABLE` / `INCONCLUSIVE` validation output without claiming validity.
- Every finding includes `rule_name`, `status`, `evidence`, `severity`, and `explanation`, accompanied by an explicit non-authenticity disclaimer.

### 1.3 Image Forensics (`backend/app/modules/forensics/analyzer.py`)
- Runs non-destructively on preserved original uploaded bytes (`backend/data/evidence/`) and saves derived heatmaps separately under `backend/data/forensics/`.
- **JPEG Error Level Analysis (ELA):** In-memory JPEG quality-90 recompression, localized hotspot bounding-box detection, and colorized `COLORMAP_INFERNO` heatmap PNG. Marks PNG uploads as `NOT_APPLICABLE` for JPEG ELA (emitting a high-pass noise residual heatmap instead).
- **Copy-Move Detection:** ORB keypoint self-matching (`nfeatures=3000`) with displacement clustering, ignoring close neighbors and horizontal repeated text.
- **Metadata Anomaly Inspection:** EXIF `Software` editor-signature checks, `DateTimeOriginal != DateTime`, and PNG text-chunk inspection (`INCONCLUSIVE` when EXIF is stripped).
- **Portrait-Region & Text-Region Consistency:** Compares Haar-detected portrait ROI and peer OCR text boxes against card/peer baselines using ELA and noise-residual variance.
- **Quality Awareness:** Returns `INCONCLUSIVE` when `quality_rating == "poor"` or resolution is insufficient.

### 1.4 QR / Barcode & Preliminary Stamp Analysis (`backend/app/modules/forensics/qr_stamp.py`)
- Built-in OpenCV `QRCodeDetector` + `BarcodeDetector` decoding with structured JSON / key-value payload parsing and OCR cross-comparison (`MATCH` / `MISMATCH` / `UNVERIFIED_FORMAT`).
- Explicitly reports `digital_signature_verified: false` (official UIDAI/PKI signature verification is not implemented).
- Preliminary HSV colored-ink stamp segmentation (`PRELIMINARY_REGION_FOUND` / `NOT_APPLICABLE` / `INCONCLUSIVE`), with explicit documentation that genuine vs forged seal authentication requires official stamp templates (Phase 3+).

### 1.5 Persistence & Functional Frontend
- Extended SQLite schema (`classification_results`, `validation_results`, `forensics_results`) in `backend/app/database.py`.
- Extended [App.tsx](frontend/src/App.tsx) to display detected type + manual correction controls, validation rules table, parsed MRZ, QR decoding results, side-by-side original document vs forensic heatmap, localized anomaly regions, and Phase 3 stubs (`face_verification`, `risk_assessment`).

---

## 2. Actual Verification Results

### A. Automated Tests (`backend\.venv\Scripts\python.exe -m pytest backend\tests\ -v`)
- **Result:** **15 passed, 0 failed** (`25.73s`)
  - **8 Phase 1 regression tests** ([test_phase1_pipeline.py](backend/tests/test_phase1_pipeline.py)): Health, raw-byte/SHA-256/EXIF preservation, PNG ID extraction, blank/no-text, corrupt JPG (`400`), unsupported `.txt` (`415`), empty (`400`), oversized (`413`).
  - **7 Phase 2 tests** ([test_phase2_intelligence.py](backend/tests/test_phase2_intelligence.py)): Auto-classification across all 7 types + `PATCH` manual override, valid vs corrupted ICAO 9303 MRZ, expired passport detection, visual-vs-MRZ mismatch + `31/02/2020` impossible date + issue-after-expiry + invalid Verhoeff, QR match & mismatch, JPEG spliced patch + Photoshop EXIF + separate heatmap storage + PNG ELA `NOT_APPLICABLE` + visa stamp segmentation, and poor-quality `INCONCLUSIVE` forensics.

### B. Frontend Type-Check & Build (`cd frontend && npm run build`)
- **Result:** `tsc --noEmit && vite build` passed with **0 errors** (30 modules transformed; `dist/assets/index-CviBqVmk.js` 242.83 kB, `index-G6IoA-hy.css` 15.99 kB).

### C. Live End-to-End Proxy Run (`127.0.0.1:5173` → `127.0.0.1:8000`)
- Verified Vite HTML (`200`), `/api/health` (`Phase 2 — Classification, Validation, QR & Forensics`), `POST /api/screenings` for `synthetic_passport_specimen.jpg` (`201`, `passport`, `CHECKS_PASSED`, `P: 15 F: 0`, `ELA: PASS`), `GET` forensic heatmap (`200`, `image/png`, `480,300` bytes), `PATCH /document-type` (`200`, re-validated as `visa`), and `synthetic_id_specimen.png` (`201`, `aadhaar`, `CHECKS_PASSED`, `QR: MATCH`).

---

## 3. Missing Functionality & Honest Limitations (Scheduled for Phase 3+)

- **Face Verification & Liveness:** Still stubbed (`not_implemented`, Phase 3).
- **Composite Risk Scoring:** Still stubbed (`not_implemented`, Phase 3).
- **Official Cryptographic QR/PKI Verification:** Not implemented (`digital_signature_verified: false`).
- **Official Stamp Template Authentication:** Preliminary HSV contour segmentation only; faint/black stamps and seal authenticity cannot yet be verified.
- **ML Visual Document Classifier:** Not trained yet; Phase 2 uses transparent OCR-and-structure heuristics.
- **Observed Packaging Issue Resolved:** Removed duplicate `opencv-python-headless` / `opencv-python 5.1` wheel collision and pinned `opencv-python==4.10.0.84` in `backend/requirements.txt` so `cv2.CascadeClassifier`, `QRCodeDetector`, and `BarcodeDetector` work cleanly together.
- **No Active Blockers** for Phase 3.
