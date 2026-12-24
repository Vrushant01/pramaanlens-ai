# Demonstration Specimen Dataset Manifest — PramaanLens AI (`Phase 9C`)

**Workspace Directory:** `sample_data/demo_library/` (portraits in `sample_data/demo_library/portraits/`)  
**Regression Fixtures Separation:** Deterministic Phase 1/2 unit fixtures remain cleanly separated under `sample_data/synthetic_*`.  
**Disclaimer:** Every specimen in this dataset depicts **fictional non-existent individuals**, **fictional authorities (`PramaanLens Fictional Issuance Authority`)**, and **non-issued synthetic identifiers**, stamped explicitly with **`SPECIMEN — NOT VALID`**.

---

## 1. Photorealistic Fictional Portraits (`sample_data/demo_library/portraits/`)

| Portrait File | Fictional Persona | Usage Across Specimens | Measured YuNet / SFace Notes |
|---|---|---|---|
| `aarav_studio.jpg` | Aarav Sharma (Male, ~32) | Baseline Passport, Face Match Passport, Aadhaar, Visa, DL | Primary ID portrait (`doc_cnt=1`) |
| `aarav_selfie.jpg` | Aarav Sharma (Warm Indoor Selfie) | Paired selfie for `demo_face_comparison` | Cosine similarity vs `aarav_studio.jpg`: **`0.9184`** raw / **`0.8952`** embedded (`MATCH_CANDIDATE`) |
| `meera_studio.jpg` | Meera Patel / Ananya Rao (Female, ~30) | Expired Passport, MRZ Anomaly Passport, Entry Permit, Face Mismatch Passport | Distinct studio portrait (`doc_cnt=1`) |
| `vikram_studio.jpg` | Vikram Rao (Male, ~42) | Synthetic Registry Conflict Passport (`R7776665`) | Distinct studio portrait (`doc_cnt=1`) |
| `marcus_studio.jpg` | Marcus (Male, ~27) | Mismatched comparison selfie (`specimen_face_mismatch`) & Portrait Replacement splice (`specimen_11`) | Cosine similarity vs `meera_studio.jpg`: **`0.2608`–`0.2630`** (`MISMATCH_CANDIDATE < 0.30`) |
| `elena_studio.jpg` | Elena (Female, ~54) | Standalone portrait asset available for ad-hoc manual comparison | Studio evaluation portrait |

---

## 2. Realistic Document Specimen Catalog (All 5 Categories · 12 Evaluation Scenarios)

Measured CPU execution times (`wall` = FastAPI `TestClient` end-to-end, `ocr_ms` = RapidOCR, `face_ms` = YuNet+SFace) and actual pipeline outcomes recorded on `9c-v3+` specimen assets:

| ID | Category | Type | Filename | Intended Scenario | Measured Outcomes & Timings |
|---|---|---|---|---|---|
| `demo_consistent_baseline` | `passport` | Original | `demo_01_consistent_passport.jpg` | Consistent Passport (`Z9998887`) | `CHECKS_PASSED`, `NO_STRONG_ANOMALIES` (`copy_move=PASS`), Registry `MATCH` (`SYN-REG-001`), **`0/100`** (`3385ms` cold / `2652ms` OCR) |
| `demo_inconsistent_fields` | `passport` | Altered | `demo_02_inconsistent_mrz.jpg` | Altered MRZ Check Digit (`E1122334`) | `FAILED_CHECKS` (ICAO 9303 failure), `NOT_FOUND` (neutral registry), **`65/100 HIGH REVIEW PRIORITY`** (`1695ms`) |
| `demo_expired_document` | `passport` | Altered | `demo_03_expired_passport.jpg` | Expired Passport (`A1234567`, 2021) | `FAILED_CHECKS` (`EXPIRY_DATE`), Registry `CONFLICT` (`SYN-REG-002` `EXPIRED`), **`65/100 HIGH REVIEW PRIORITY`** (`2490ms`) |
| `demo_poor_quality` | `passport` | Degraded | `demo_04_poor_quality.jpg` | Poor-Quality Blurred Scan | `NO_TEXT_DETECTED`, Forensics **`INCONCLUSIVE`**, Registry `NOT_CHECKED`, **`55/100 INSUFFICIENT EVIDENCE`** (`853ms`) |
| `demo_registry_conflict` | `passport` | Altered | `demo_05_registry_conflict.jpg` | Synthetic Registry Conflict (`R7776665`) | Format `CHECKS_PASSED`, Forensics `PASS`, Registry **`CONFLICT`** (`SYN-REG-003`), **`65/100 HIGH REVIEW PRIORITY`** (`1560ms`) |
| `demo_face_comparison` | `passport` | Original | `demo_06_face_passport.jpg` + `demo_06_face_match.jpg` | Matching Face Comparison | `CHECKS_PASSED`, Registry `MATCH`, Face **`MATCH_CANDIDATE` (`0.8952`)**, **`0/100`** (`2022ms`, Face `259ms`) |
| `specimen_aadhaar_valid` | `aadhaar` | Original | `specimen_07_national_id_aarav.png` | National ID + QR + Verhoeff | `CHECKS_PASSED`, **QR `MATCH`**, Registry `MATCH` (`SYN-REG-004`), **`0/100`** (`2757ms`) |
| `specimen_visa_valid` | `visa` | Original | `specimen_08_visa_aarav.jpg` | Consistent Entry Visa (`V9988776`) | `CHECKS_PASSED`, `NO_STRONG_ANOMALIES`, Registry `MATCH` (`SYN-REG-007`), **`0/100`** (`2360ms`) |
| `specimen_dl_text_altered` | `driving_license` | Altered | `specimen_09_dl_text_altered.jpg` | Suspected Text Alteration (`GIMP` EXIF + Q45/Q94 splice) | `ANOMALIES_DETECTED` (`meta=ANOMALY`), Registry `CONFLICT` (holder discrepancy), **`65/100 HIGH REVIEW PRIORITY`** (`1671ms`) *(See ELA limitation in `PHASE_09C_REPORT.md`)* |
| `specimen_permit_stamp_anomaly` | `permit` | Altered | `specimen_10_permit_stamp_anomaly.png` | Stamp Anomaly + Cross-Doc Inconsistency | `stamp=PRELIMINARY_REGION_FOUND`, Registry `CONFLICT` (`SYN-REG-008`), **`65/100 HIGH REVIEW PRIORITY`** (`2212ms`) |
| `specimen_passport_portrait_replaced` | `passport` | Altered | `specimen_11_portrait_replaced.jpg` | Suspected Portrait Replacement (Marcus in Aarav Q74 base) | `ANOMALIES_DETECTED` (`meta=ANOMALY` Photoshop EXIF) + `FAILED_CHECKS` (MRZ OCR perturbation on Q74 base), **`65/100 HIGH REVIEW PRIORITY`** (`1512ms`) |
| `specimen_face_mismatch` | `passport` | Altered | `specimen_12_face_mismatch_passport.jpg` + `specimen_12_face_mismatch_other.jpg` | Mismatched Face Comparison (Meera vs Marcus) | `CHECKS_PASSED`, `NO_STRONG_ANOMALIES`, Registry `NOT_FOUND`, Face **`MISMATCH_CANDIDATE` (`0.2630`)**, **`80/100 HIGH REVIEW PRIORITY`** (`1679ms`, Face `137ms`) |

### Cross-Document Measured Runs
- **Consistent Pair (`demo_consistent_baseline` vs `specimen_aadhaar_valid`):** `CONSISTENT` (`matched_count=3`, `inconsistent_count=0`) — Name, Date of Birth, and Gender matched across Passport & National ID.
- **Inconsistent Pair (`demo_consistent_baseline` vs `specimen_permit_stamp_anomaly`):** `INCONSISTENT` (`matched_count=1` Nationality, `inconsistent_count=2` Name & DOB).
