# PHASE 9C REPORT — Professional Document Specimens & Realistic Demonstration Data

**Project:** PramaanLens AI — Document Intelligence & Forensics  
**Phase:** Phase 9C — Realistic Specimens, Photorealistic Portraits & Evaluation Scenarios  
**Date:** 2026-12-23  
**Status:** **COMPLETE** *(38/38 Backend Tests & Vite Build Verified)*

---

## 1. Delivered Capabilities

### 1.1 High-Resolution Security Card & Booklet Renderer (`backend/app/modules/demo/specimens.py`)
- Replaced flat cartoon mockups in the demonstration library with realistic card/booklet generators across **Passport**, **Visa**, **National Identity Card (Aadhaar)**, **Driving Licence**, and **Border Entry Permit**.
- Added algorithmic multi-frequency guilloche background waves, subtle cotton-paper noise grain, non-uniform scanner illumination roll-off, engraved security corner seal rosettes + portrait micro-caption strips, faint ghost portrait watermarks (`alpha=0.22`), and unmistakable **`SPECIMEN — NOT VALID`** banners and diagonal translucent markings.
- Deterministic regression assets (`sample_data/synthetic_*`) remain completely separate so unit tests remain fast and predictable.

### 1.2 Photorealistic Fictional Portraits & Verified Biometrics (`sample_data/demo_library/portraits/`)
- Replaced geometric cartoon faces across the entire demonstration library with 6 synthetically generated photorealistic portraits representing non-existent fictional personas (`aarav_studio.jpg`, `aarav_selfie.jpg`, `meera_studio.jpg`, `vikram_studio.jpg`, `marcus_studio.jpg`, `elena_studio.jpg`).
- Verified unmodified YuNet + SFace pipeline behavior:
  - Genuine same-person pair (`aarav_studio` vs `aarav_selfie`): **`MATCH_CANDIDATE`** (`similarity = 0.8952–0.9184`)
  - Distinct individual pair (`meera_studio` vs `marcus_studio`): **`MISMATCH_CANDIDATE`** (`similarity = 0.2608–0.2630 < 0.30`)

### 1.3 Complete 12-Specimen Evaluation Suite & UI Integration (`library.py`, `NewScreeningPage.tsx`)
- Expanded `backend/app/modules/demo/library.py` with `EXTENDED_SPECIMENS` (`include_extended=true` query on `/api/demo/samples`) covering all 11 required evaluation scenarios while preserving `/api/demo/samples` (`len=6`) and `/api/demo/load-all` (`len=6`) backwards compatibility.
- Upgraded `NewScreeningPage.tsx` Demonstration Specimen Library with category filter pills (`Passport`, `Visa`, `National ID`, `Driving Licence`, `Permit`), evaluation filters (`Original Baseline`, `Altered / Anomaly`, `Degraded Quality`), thumbnail + selfie pairing previews, and one-click execution.

### 1.4 Forensic Engineering Fix Identified During Realistic Specimen Testing (`analyzer.py`)
- Testing horizontal cloning (`test_consistent_passport_zero_false_copy_move_and_true_clone_detection`) on the realistic studio passport revealed that dense crisp black typography exhausted `ORB_create(nfeatures=3000)` before smoother photographic face/shirt gradients received sufficient keypoints (`14–17` vs `35` threshold).
- Increased keypoint budget to `cv2.ORB_create(nfeatures=8000, fastThreshold=10)` in `_detect_copy_move` while leaving **all alarm thresholds (`threshold = 35`, `ncc >= 0.88`) completely untouched**. Verified `0` false positives across all 20 synthetic and realistic specimens while restoring clone detection on photographic portraits.

---

## 2. Verification Results

- **Backend Automated Test Suite (`& ".\backend\.venv\Scripts\python.exe" -m pytest backend\tests\ -v`):**
  - **`38 passed, 0 failed, 0 skipped`** in **`126.40s`** (all 36 existing Phase 1–9A regression tests plus 2 new Phase 9C multi-category/mismatch/cross-doc tests in [test_phase9c_specimens.py](backend/tests/test_phase9c_specimens.py)).
- **Frontend Production Build (`cd frontend && npm run build` -> `tsc --noEmit && vite build`):**
  - **Passed** (`2268` modules transformed, `dist/assets/index-VikXbRPy.js` `395.03 kB`, built in **`3.79s`**, exit code **`0`**).
- **12-Specimen CPU Evaluation & Cross-Document Checks:** Full observed metrics documented in [DEMO_DATASET_MANIFEST.md](DEMO_DATASET_MANIFEST.md).

---

## 3. Honestly Documented Pipeline Limitations Observed in Testing

- **Heuristic ELA Under Uniform High-Quality Re-Save (`specimen_09_dl_text_altered.jpg`, `specimen_11_portrait_replaced.jpg`):** When an altered JPEG spliced from Q45/Q74 is re-saved once at Q93–Q94, single-scale JPEG ELA diverges mildly across the whole image rather than crossing the localized 3.5× hotspot alarm threshold (`ela=PASS`, `txt=PASS`), while metadata inspection (`GIMP` / `Photoshop` EXIF tags -> `meta=ANOMALY`), OCR/MRZ consistency, and registry conflict checks surface the case for review. Trained pixel forgery networks (e.g., TruFor) remain deferred future work.
- **SFace Generative Manifold Clustering:** Without modifying `MATCH_REFERENCE_THRESHOLD = 0.45` or `MISMATCH_REFERENCE_THRESHOLD = 0.30`, AI-generated portraits sharing close demographic/studio priors exhibited higher baseline cosine similarity (`0.56–0.73`), whereas distinct individuals (`Meera` vs `Marcus`) produced genuine `MISMATCH_CANDIDATE` (`0.2630`).
- **OCR Sensitivity on Pre-Compressed MRZ (`specimen_11_portrait_replaced.jpg`):** Pre-compressing a baseline document image at Q74 before portrait splicing slightly perturbed fine monospace MRZ characters for RapidOCR, causing MRZ check-digit validation failure alongside `meta=ANOMALY`.
- **Preliminary Ink Stamp Detection Sensitivity:** Weak pastel diagonal watermarks (`alpha=28/255`) or teal border strips can still fall into broad HSV saturation bands (`PRELIMINARY_REGION_FOUND`), reinforcing why stamp output remains informational and never escalates risk scores independently.
