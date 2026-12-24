# PHASE 03 REPORT — Face Verification, Live Challenge, Risk Engine & Tamper-Evident Audit

**Project:** VeriDoc AI (HACK-A-THRONE 2027 · PS 8)  
**Date:** 2026-12-22  
**Status:** Phase 3 Complete (Verified Locally on Windows CPU)

---

## 1. Implemented Capabilities

### 1.1 Local CPU Face Verification ([verifier.py](backend/app/modules/face/verifier.py))
- **Pretrained Models:** Official OpenCV Zoo `face_detection_yunet_2023mar.onnx` (MIT, 232,589 bytes) and `face_recognition_sface_2021dec.onnx` (Apache-2.0, 38,696,353 bytes), downloaded via [download_face_models.py](backend/scripts/download_face_models.py) with fail-closed SHA-256 verification against [manifest.json](backend/models/face/manifest.json).
- **Pipeline:** Detects document portrait (filtering faint ghost photos by tonal range & sharpness), assesses face quality (minimum 42 px, Laplacian blur variance ≥ 40, tonal range ≥ 55, brightness 35–235), aligns crops with YuNet 5-point landmarks, extracts 128-D SFace embeddings, and computes cosine similarity (`FR_COSINE`).
- **Edge-Case Handling:** Explicit statuses for `MATCH_CANDIDATE` (≥ 0.45), `MISMATCH_CANDIDATE` (< 0.30), `INCONCLUSIVE` (0.30–0.45 or poor face quality), `NO_DOCUMENT_FACE`, `NO_COMPARISON_FACE`, `MULTIPLE_COMPARISON_FACES`, `NOT_RUN`, `MODEL_UNAVAILABLE`, and `INTEGRITY_FAILURE`.
- **Privacy:** Embeddings and comparison photos are processed strictly in-memory (`persisted_biometrics: false`) and never written to SQLite or disk. Cosine similarity is explicitly documented as a non-probabilistic distance metric.

### 1.2 Experimental Live Capture Challenge ([challenge.py](backend/app/modules/face/challenge.py))
- Optional randomized webcam movement challenge (`TURN_HEAD_LEFT`, `TURN_HEAD_RIGHT`, `MOVE_CLOSER`) via `POST /api/face/challenge` and `POST /api/face/challenge/evaluate`.
- Implements cancellation (`CANCELLED`), countdown/server expiry (`TIMEOUT`), and YuNet landmark shift / face-scale delta + SFace cross-frame continuity checks (`PRELIMINARY_CHALLENGE_COMPLETED` / `CHALLENGE_INCONCLUSIVE`).
- Explicitly labeled **experimental** — does not claim certified liveness, deepfake resistance, or presentation-attack security.

### 1.3 Explainable Risk Engine ([scorer.py](backend/app/modules/risk/scorer.py))
- Combines 6 signals with transparent weights (`ocr_quality` 0.10, `document_validation` 0.25, `mrz_consistency` 0.15, `qr_consistency` 0.10, `image_forensics` 0.25, `face_comparison` 0.15) renormalized over completed signals only.
- Applies escalation floors (80 for face mismatch, 65 for critical validation/QR failures or ≥ 2 forensic anomalies, 40 for single forensic anomaly or inconclusive attempted face check).
- Returns `review_priority_score` (0–100), `category` (`NO ANOMALIES DETECTED IN COMPLETED CHECKS`, `REVIEW REQUIRED`, `HIGH REVIEW PRIORITY`, `INSUFFICIENT EVIDENCE`), `evidence_completeness`, `contributions`, `failed_checks`, `unavailable_checks`, `explanations`, and `recommended_action`.
- Missing/skipped checks never dilute failed checks and never yield a clean pass when `evidence_completeness < 0.50` or core checks are absent.

### 1.4 Tamper-Evident Audit Chain, Human Review & Deletion ([logger.py](backend/app/modules/audit/logger.py), [database.py](backend/app/database.py))
- **SHA-256 Hash Chain:** `audit_events` appends `seq_index`, `prev_hash`, and `event_hash` inside `BEGIN IMMEDIATE` SQLite transactions (local tamper-evident log, not blockchain).
- **Integrity Endpoints:** `GET /api/audit-events/verify` verifies the entire audit hash chain and recomputes disk SHA-256 hashes for all preserved evidence files; `GET /api/screenings/{id}/verify-evidence` verifies one case's evidence file.
- **Human Review & Deletion:** `POST /api/screenings/{id}/review` records officer decisions into `human_reviews` + chained audit log; `DELETE /api/screenings/{id}` deletes DB rows (cascading), evidence files, and forensic heatmaps while recording `CASE_DELETED`.

### 1.5 Functional Workflow Frontend ([App.tsx](frontend/src/App.tsx))
- Extended with optional comparison photo upload, experimental webcam challenge widget (instructions, timer, cancel), portrait & comparison previews, face similarity readout, risk score & signal contribution breakdown, evidence completeness badge, human officer review form, case deletion, and audit chain verification badge.

---

## 2. Actual Test Results & Measured CPU Timings

### A. Automated Test Suite (`backend\.venv\Scripts\python.exe -m pytest backend\tests\ -v`)
- **Result:** **22 passed, 0 failed** (`40.91s` total across all 3 phases):
  - **8 Phase 1 regression tests** ([test_phase1_pipeline.py](backend/tests/test_phase1_pipeline.py))
  - **7 Phase 2 tests** ([test_phase2_intelligence.py](backend/tests/test_phase2_intelligence.py))
  - **7 Phase 3 tests** ([test_phase3_face_risk_audit.py](backend/tests/test_phase3_face_risk_audit.py)): model integrity + tampered manifest fail-closed check; synthetic face match (`MATCH_CANDIDATE`) + mismatch escalation floor; missing/no-face/multiple-face/low-quality face handling; webcam challenge cancel, timeout, and movement completion; incomplete evidence `!= NO ANOMALIES`; audit tamper detection via direct SQLite edit; and full DB + disk case deletion.

### B. Frontend Type-Check & Build (`cd frontend && npm run build`)
- **Result:** `tsc --noEmit && vite build` passed with **0 errors** in `779ms` (`dist/assets/index-B8mprYmX.js` 245.64 kB).

### C. Measured Live End-to-End CPU Execution (`127.0.0.1:5173` → `127.0.0.1:8000`, AMD Ryzen 7 7730U)
- **Full Screening Request (`POST /api/screenings` with synthetic passport + comparison face):**
  - Total end-to-end HTTP wall time: **`3,526 ms`**
  - RapidOCR ONNX CPU time: **`2,430 ms`**
  - YuNet + SFace CPU time: **`270 ms`**
  - Measured Face Output: `MATCH_CANDIDATE`, `similarity = 0.9422`, `persisted_biometrics = False`
  - Measured Risk Output: `40/100` (`REVIEW REQUIRED`, `5/6 signals completed (83%)`)
- **Human Review (`POST /review`):** `201` (`CLEARED_FOR_ACCEPTANCE`)
- **Audit + Evidence Verification (`GET /api/audit-events/verify`):** `valid = True`, `chain_valid = True`, `3` events, `1` evidence file verified
- **Case Deletion (`DELETE /api/screenings/{id}`):** `200 deleted`; post-delete `verify` remained `valid = True` (`4` events, `0` evidence files).

---

## 3. Limitations & Phase 4 Scope

- **Synthetic Face Evaluation Limitation:** SFace was trained on real photographs. On procedural geometric synthetic faces, distinct synthetic drawings still produce ~0.48–0.60 cosine similarity in embedding space; real-world false-accept / false-reject calibration requires authorized, consented real-photo benchmarks (and `MISMATCH_CANDIDATE` escalation was verified via unit scoring logic).
- **Liveness Limitation:** Webcam challenge is preliminary/experimental; it does not resist high-resolution video replay or deepfake injection.
- **UI Polish:** Minimal functional layout retained deliberately; full original UI design system is reserved for Phase 4.
- **No Active Blockers** for Phase 4.
