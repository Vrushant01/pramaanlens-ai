# FINAL POLISH REPORT — PramaanLens AI (Document Intelligence & Forensics)

**Project:** PramaanLens AI — Document Intelligence & Forensics (*Verify with intelligence. Review with confidence.*)  
**Checkpoint:** Final UI Polish, Functional Forensics Fix & Screening Demo Quality  
**Date:** 2026-12-22

---

## 1. Critical Functional Investigation & Bug Fix (`40/100` Consistent Passport Result)

### Root Cause Diagnosed
On `demo_consistent_baseline` (where Validation = `CHECKS_PASSED`, MRZ = `PASS`, JPEG ELA = `PASS`, Synthetic Registry = `MATCH`), the score previously resolved to `40/100` (`REVIEW REQUIRED`) with a weighted forensic contribution of `11.67`:
1. **Triggering Forensic Signal:** `Copy-Move Keypoint Clustering` (`_detect_copy_move()` in [backend/app/modules/forensics/analyzer.py](backend/app/modules/forensics/analyzer.py)) flagged `89–92` ORB keypoint pairs at displacement `(dx = 0.0 px, dy ≈ 76 px)` (`threshold = 35`).
2. **False Positive Cause (Genuine Algorithmic Bug):** `_detect_copy_move()` ignored horizontal repeating printed typography (`abs(dy) < 5.0 and abs(dx) < 220.0`), **but failed to ignore vertically column-aligned printed form labels** (`abs(dx) < 5.0` — matching `"Date of Birth:"` vs `"Date of Issue:"` at identical column offsets) and **did not verify region pixel correlation** across the bounding patch (`NCC = 0.7539` on clean text rows vs `0.9768` on genuine pixel clones).
3. **Escalation Floor Explanation:** [backend/app/modules/risk/scorer.py](backend/app/modules/risk/scorer.py) (`weighted_sum = 35.0 × 0.3333 = 11.67`) then applied the documented single-anomaly escalation floor (`elif anomaly_count == 1 and score < 40: score = 40`).

### Algorithmic Fix & Regression Coverage
- Added canonical scan-order orientation (`(y, x)` ordering of paired keypoints so source and target patches never mix), symmetric vertical column-label filtering (`abs(dx) < 5.0 and abs(dy) < 220.0`), and Normalized Cross-Correlation verification (`cv2.matchTemplate` `TM_CCOEFF_NORMED >= 0.88` with non-flat `std >= 8.0`).
- **Added Regression Test:** `test_consistent_passport_zero_false_copy_move_and_true_clone_detection` in [backend/tests/test_phase6_security_privacy.py](backend/tests/test_phase6_security_privacy.py) verifies:
  - `demo_consistent_baseline` scores **`0/100`** (`NO ANOMALIES DETECTED IN COMPLETED CHECKS`, `copy_move = PASS`).
  - Genuine pixel cloning (copied portrait block re-saved at JPEG Q90) is still caught as **`ANOMALY`** (`patch_correlation = 0.9768`).

---

## 2. Final Hotfix — Risk Engine & Registry Consistency

### Root Causes Fixed
1. **Synthetic Registry Exclusion (`demo_registry_conflict` previously `0/100`):** `compute_explainable_risk()` in [scorer.py](backend/app/modules/risk/scorer.py) originally accepted only the 6 Phase 3 signals, ignoring `registry_check`. Integrated `synthetic_registry` cleanly as Signal #7 (`weight = 0.10`, weights normalized across `ocr_quality`, `document_validation`, `mrz_consistency`, `qr_consistency`, `image_forensics`, `face_comparison`, `synthetic_registry` = `1.00`) and wired it through all call sites in [service.py](backend/app/modules/cases/service.py).
   - `CONFLICT`: Active risk signal (`75.0`/`90.0`), logged in `failed_checks`, and enforces an escalation floor (`>= 55` single conflict / `>= 65` for 2+ conflicting fields or revoked status) with visible rationale.
   - `NOT_FOUND` & `NOT_CHECKED`: Strictly neutral (`applicable = False`, zero penalty, zero dilution) — explicitly stating missing records are **never** proof of fraud.
2. **Poor-Quality vs Reliable Conflict Separation (`demo_poor_quality`):** When OCR extracted zero readable text (`NO_TEXT_DETECTED`), `ICAO_9303_MRZ_PRESENT` in [validator.py](backend/app/modules/validation/validator.py) previously fired as a critical `FAIL`, pushing unreadable scans into `65/100 HIGH REVIEW PRIORITY`. Updated [validator.py](backend/app/modules/validation/validator.py) (`WARN` when zero OCR text exists vs `FAIL` when readable passport lacks MRZ) and [scorer.py](backend/app/modules/risk/scorer.py) so poor-quality/unreadable scans with zero verified contradictions evaluate cleanly as **`INSUFFICIENT EVIDENCE`** (`55/100`, `1/7` signals completed), and aligned the minimum completeness floor to `< 3` signals so valid 3-signal non-MRZ IDs (`NOT_FOUND`) remain `0/100`.
3. **PDF & Frontend Consistency:** Updated [pdf_generator.py](backend/app/modules/reports/pdf_generator.py) Section 2 to include `Score Rationale` / escalation explanations and the full `contributions` signal breakdown table matching the backend JSON; updated [ScreeningResultsPage.tsx](frontend/src/pages/ScreeningResultsPage.tsx) completeness bar from fixed `grid-cols-6` to dynamic length (`7` signals) and labeled `NOT_FOUND`/`NOT_CHECKED` registry rows as `Neutral (Not Flagged)`.

---

## 3. Global & Per-Page UI Polish Completed

| Surface | Improvements Implemented |
|---|---|
| **Global Branding, Labels & Sidebar** | Widened uncollapsed sidebar (`w-64`), removed subtitle truncation so **Document Intelligence & Forensics** displays cleanly; centralized human-readable label mapping in [formatters.ts](frontend/src/design/formatters.ts) and [StatusBadge.tsx](frontend/src/components/ui/StatusBadge.tsx) (e.g., `Checks Passed`, `No Strong Anomalies`, `Not Applicable`, `Optional / Not Run`) while preserving raw API values in tooltips and requests. |
| **Overview Dashboard** ([OverviewPage.tsx](frontend/src/pages/OverviewPage.tsx)) | Prominent KPI typography (`text-3xl font-bold`), compact activity table with Registry column, **Review-Priority Breakdown** bar computed from stored sessions, **Flagged & Priority Cases**, **Document Categories**, and **Quick Operator Actions**. |
| **New Screening** ([NewScreeningPage.tsx](frontend/src/pages/NewScreeningPage.tsx)) | Compact **Quick Demonstration Specimens** strip near the top for fast demo walkthroughs; reduced blank dropzone padding; explicit **Processing** and **Completed** state banners; raw-byte upload preserved untouched. |
| **Screening Results** ([ScreeningResultsPage.tsx](frontend/src/pages/ScreeningResultsPage.tsx)) | Compact `0–100` visual **Review-Priority Gauge**, 6-segment **Evidence Completeness** indicator, explicit **Score Rationale & Escalation Floors**, clear badges distinguishing `Optional (Not Run)`, `Not Applicable`, and `Inconclusive`, grouped validation/forensic/face/registry sections, and redacted PDF export link. |
| **Forensic Lab** ([ForensicLabPage.tsx](frontend/src/pages/ForensicLabPage.tsx)) | Retained `side-by-side`, `overlay`, `original`, and `heatmap` modes; added **Heatmap Color Scale Legend**, compression artifact disclaimer, unavailable/inconclusive check banner, and readable forensic signal labels on highlighted boxes. |
| **Cross-Document Check** ([CrossDocumentPage.tsx](frontend/src/pages/CrossDocumentPage.tsx)) | Actionable `< 2` cases empty state routing directly to Demo Sample Library / Case Management; formatted document labels & status pills for `Matching`, `Inconsistent Fields`, and `Unavailable` rows. |
| **Case Management** ([CasesPage.tsx](frontend/src/pages/CasesPage.tsx)) | Compact dense table, readable priority/check/registry badges, consistent local timezone formatting (`formatTimestampLocal`), one-click **Copy full Case ID** & **Copy full SHA-256 Digest**, and `ConfirmDialog` delete confirmation. |
| **Audit & System Health** ([AuditHealthPage.tsx](frontend/src/pages/AuditHealthPage.tsx)) | Vertical chronological timeline rail with readable event titles & local timestamps, shortened digests with **Show Full Hashes** toggle and copy action, integrity summary counters, ONNX model readiness, and accurate local hash-chain wording. |

---

## 4. Verified Validation Results (Post-Hotfix)

- **All 6 Existing Synthetic Demo Samples (Isolated Demo DB):**
  - `demo_consistent_baseline` → **`0/100`** (`NO ANOMALIES DETECTED IN COMPLETED CHECKS`, `5/7` `71%`, `Validation=CHECKS_PASSED`, `Forensics=NO_STRONG_ANOMALIES`, `Registry=MATCH`)
  - `demo_inconsistent_fields` → **`65/100`** (`HIGH REVIEW PRIORITY`, `4/7` `56%`, `Validation=FAILED_CHECKS`, `Forensics=NO_STRONG_ANOMALIES`, `Registry=NOT_FOUND` neutral)
  - `demo_expired_document` → **`65/100`** (`HIGH REVIEW PRIORITY`, `5/7` `71%`, `Validation=FAILED_CHECKS`, `Registry=CONFLICT`)
  - `demo_poor_quality` → **`55/100`** (`INSUFFICIENT EVIDENCE`, `1/7` `14%`, `Validation=WARNINGS`, `Forensics=INCONCLUSIVE`, `Registry=NOT_CHECKED`)
  - `demo_registry_conflict` → **`65/100`** (`HIGH REVIEW PRIORITY`, `5/7` `71%`, `Validation=CHECKS_PASSED`, `Forensics=NO_STRONG_ANOMALIES`, `Registry=CONFLICT`)
  - `demo_face_comparison` → **`0/100`** (`NO ANOMALIES DETECTED IN COMPLETED CHECKS`, `6/7` `86%`, `Validation=CHECKS_PASSED`, `Forensics=NO_STRONG_ANOMALIES`, `Registry=MATCH`, `Face=MATCH_CANDIDATE`)
- **Backend Automated Suite (`pytest backend\tests\ -v`):** **`32 passed, 0 failed, 0 skipped`** (`114.16s`, exit code `0`, including regression tests in `test_phase5_demo_registry_reports.py` covering registry conflict escalation, `NOT_FOUND` `0/100` neutrality, and poor-quality `INSUFFICIENT EVIDENCE` categorization).
- **Frontend Production Build (`tsc --noEmit && vite build`):** **PASSED** (`5.93s`, exit code `0`: `2264` modules transformed; `dist/index.html` `0.55 kB`, `CSS` `26.61 kB`, `JS` `350.46 kB`).
- **Manual Visual Checks Remaining:** Interactive browser rendering inspection (`1366x768` & `1920x1080`) remains pending manual launch of `start_demo.bat` in Chrome or Edge using the checklist in [DEMO_GUIDE.md](DEMO_GUIDE.md) (`DevToolsActivePort` remote debugging unavailable on build host).
