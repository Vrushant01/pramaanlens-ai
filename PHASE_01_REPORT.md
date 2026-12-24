# PHASE 01 REPORT — Original Application Foundation

**Project:** VeriDoc AI (HACK-A-THRONE 2027 · PS 8)  
**Date:** 2026-12-22  
**Status:** Phase 1 Complete (Verified Locally)

---

## 1. Environment Verification (Observed on Host)

| Component | Verified Value | Notes |
|---|---|---|
| OS | Windows | Local CPU execution target |
| CPU | AMD Ryzen 7 7730U (8 cores / 16 threads) | Sufficient for ONNX Runtime CPU OCR |
| RAM | ~15.34 GiB (`16,474,550,272` bytes) | Ample headroom |
| GPU | Integrated AMD Radeon Graphics (512 MB) | No NVIDIA CUDA GPU; CPU ONNX selected |
| Python | `3.12.5` (`pip 26.2.1`) | Virtualenv created at `backend/.venv` |
| Node.js / npm | `v22.17.0` / `10.9.2` | Clean React + Vite build |
| Git | `2.50.0.windows.2` | Clean-room workspace |
| Tesseract OCR | **Not installed** | Avoided external binary requirement by selecting `rapidocr-onnxruntime` |

---

## 2. Implemented Features & Project Structure

- **Licensing & Hygiene:** Added MIT [LICENSE](LICENSE) and [.gitignore](.gitignore) excluding `.venv/`, `node_modules/`, `.env`, `backend/data/`, and SQLite files.
- **Backend (`backend/app/`):**
  - `config.py`, `database.py` (SQLite WAL with `screening_sessions`, `ocr_results`, `document_metadata`, `audit_events`), `models/schemas.py`, `main.py`.
  - `modules/ocr/quality.py`: Image decoding, EXIF metadata extraction, resolution/Laplacian blur/brightness/contrast scoring.
  - `modules/ocr/engine.py`: Thread-safe `RapidOCR` (`rapidocr-onnxruntime 1.4.3`, `onnxruntime 1.20.1`) with in-memory CLAHE fallback.
  - `modules/ocr/extractor.py`: Candidate field extraction (MRZ lines, Passport/PAN/Aadhaar/DL/Pincode/Date/Gender/Name regexes).
  - `modules/cases/service.py`: Raw-byte validation (JPG/PNG only, magic-byte/Pillow verification, 10 MB & 40 MP bounds), SHA-256 hashing, untouched evidence storage (`backend/data/evidence/`), status transitions (`UPLOADED` -> `PROCESSING` -> `COMPLETED`/`FAILED`).
  - `modules/audit/logger.py`: SQLite audit event persistence.
  - Honest Phase 2 stubs (`classification/classifier.py`, `validation/validator.py`, `forensics/analyzer.py`, `face/verifier.py`, `risk/scorer.py`) returning `status: "not_implemented"`.
- **Frontend (`frontend/`):**
  - React 19 + TypeScript + Vite 6 + Tailwind CSS v4 (`src/App.tsx`, `src/api.ts`, `src/types.ts`).
  - Raw `FormData` upload (no `<canvas>` recompression), document preview, quality metrics, raw OCR text, structured candidates, Phase 2 stub matrix, SQLite session history, and audit log viewer.
- **Synthetic Test Data (`backend/scripts/generate_synthetic_samples.py` -> `sample_data/`):**
  - `synthetic_passport_specimen.jpg`, `synthetic_id_specimen.png`, `synthetic_blank_unknown.png`, `corrupt_image.jpg`, `unsupported_document.txt`.

---

## 3. Actual Verification Results

### A. Automated Backend Test Suite (`pytest backend\tests\ -v`)
- **Result:** **8 passed, 0 failed** (5.72s)
  - `test_health_endpoint`: Verified `/api/health` (`ocr.available == True`, Phase 2 stubs reported honestly).
  - `test_valid_jpg_passport_preserves_bytes_and_extracts_ocr`: Verified SHA-256 hash match, EXIF `Software` preservation, bit-for-bit raw bytes on disk and `/image` preview, `OCRStatus == "SUCCESS"`, MRZ & passport number extraction, and SQLite row persistence across all 4 tables.
  - `test_valid_png_id_extraction`: Verified PNG upload, `PAN` (`ABCDE1234F`), and `pincode` (`390002`) extraction.
  - `test_blank_unknown_image_graceful_no_text`: Verified `NO_TEXT_DETECTED` and `field_count == 0` with zero fabricated fields.
  - `test_corrupt_image_rejected_and_audited`: Verified HTTP `400` + `UPLOAD_REJECTED` audit event.
  - `test_unsupported_file_type_rejected`: Verified HTTP `415` on `.txt`.
  - `test_empty_file_rejected`: Verified HTTP `400` on 0-byte upload.
  - `test_oversized_file_rejected`: Verified HTTP `413` when exceeding `MAX_UPLOAD_MB`.

### B. Frontend Type-Check & Build (`cd frontend && npm run build`)
- **Result:** `tsc --noEmit && vite build` passed with **0 errors** (30 modules transformed; bundle `dist/assets/index-BgoYAvOY.js` 237.41 kB, `index-5ROML2EW.css` 15.73 kB).

### C. Live End-to-End Proxy Verification (`127.0.0.1:5173` -> `127.0.0.1:8000`)
- Verified Vite dev server (`HTTP 200`), proxied `/api/health` (`status: ok`, `engine: rapidocr-onnxruntime`), proxied `POST /api/screenings` with `sample_data/synthetic_passport_specimen.jpg` (`HTTP 201`, `SCN-C761339EEBFF`, `OCR: SUCCESS`, `mean_confidence: 0.9728`, `processing_ms: 2405`, extracted MRZ + 5 fields), plus proxied `400` on `corrupt_image.jpg` and `415` on `unsupported_document.txt`.

---

## 4. Remaining Gaps & Blockers (Scheduled for Phase 2+)

- **Remaining Gaps:** Automated document classification, ICAO 9303 & Indian document rule validation, QR/barcode decoding, ROI-localized tampering forensics (ELA/copy-move/stamp forgery/metadata checks), face detection/matching/liveness, composite risk scoring, and production UI/design system.
- **Observed Bug Fixed During Phase 1:** `Settings` in `backend/app/config.py` initially evaluated `os.getenv` at class-definition time (ignoring runtime env overrides), and `_PINCODE_RE` failed when RapidOCR omitted spaces before a pincode (`VadodaraGujarat390002`). Both were fixed and verified via `pytest`.
- **No Active Blockers** for entering Phase 2.
