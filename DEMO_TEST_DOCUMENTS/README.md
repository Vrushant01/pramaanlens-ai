# PramaanLens AI — Fictional Demonstration Test Documents (`DEMO_TEST_DOCUMENTS`)

> **Disclaimer:** Every document and portrait in this folder is **100% fictional (`SPECIMEN — NOT VALID`)** for academic hackathon demonstration only. No real personal data or usable government credentials exist here.

---

## Specimen Index (14 Upload-Ready Documents + Comparison Portraits)

| # | File | Category | Portrait Pair (Optional) | Scenario Demonstrated |
| :--- | :--- | :--- | :--- | :--- |
| 01 | `01_passport_consistent_aarav.jpg` | Passport | — | **Consistent baseline passport**: all ICAO 9303 MRZ checks pass, forensics clean, `SYN-REG-001` MATCH |
| 02 | `02_passport_mrz_inconsistency_ananya.jpg` | Passport | — | **MRZ inconsistency**: altered ICAO 9303 MRZ check digit (`FAILED_CHECKS`, High Review Priority) |
| 03 | `03_passport_expired_meera.jpg` | Passport | — | **Expired document**: expiry date in 2021 (`FAILED_CHECKS`) + synthetic registry `EXPIRED` (`SYN-REG-002`) |
| 04 | `04_passport_poor_quality_scan.jpg` | Passport | — | **Poor-quality document scan**: low-resolution blur safely gated as `INCONCLUSIVE` forensics / `INSUFFICIENT EVIDENCE` |
| 05 | `05_passport_registry_conflict_vikram.jpg` | Passport | — | **Synthetic registry conflict**: syntactically valid passport over `R7776665` registered to Kabir Verma (`SYN-REG-003`) |
| 06 | `06_passport_face_match_aarav.jpg` | Passport | `portraits/06_aarav_selfie.jpg` | **Portrait match**: YuNet + SFace 1:1 comparison (`MATCH_CANDIDATE`, studio vs warm indoor selfie) |
| 07 | `07_national_id_aadhaar_qr_aarav.png` | National ID (Aadhaar) | — | **Aadhaar + QR consistency & Consistent Cross-Doc**: Verhoeff PASS, QR `MATCH`, `SYN-REG-004` MATCH; matches #01 in Cross-Document Check |
| 08 | `08_visa_consistent_aarav.jpg` | Visa | — | **Consistent Entry Visa**: business multiple-entry visa (`V9988776`) matching `SYN-REG-007` |
| 09 | `09_driving_licence_altered_text.jpg` | Driving Licence | — | **Altered text region**: Q45->Q98 text splice + GIMP EXIF trace + `SYN-REG-006` conflict |
| 10 | `10_border_permit_stamp_crossdoc_conflict.png` | Border Permit | — | **Stamp anomaly & Inconsistent Cross-Doc**: crimson seal segmentation + `SYN-REG-008` conflict; disagrees with #01 in Cross-Document Check |
| 11 | `11_passport_portrait_replaced.jpg` | Passport | — | **Suspected portrait replacement**: spliced portrait over Q68 passport + Photoshop EXIF anomaly |
| 12 | `12_passport_face_mismatch_meera.jpg` | Passport | `portraits/12_marcus_portrait.jpg` | **Portrait mismatch**: Meera Patel passport compared against Marcus portrait (`MISMATCH_CANDIDATE`, High Review Priority) |
| 13 | `13_tax_id_pan_consistent_aarav.png` | Tax ID (PAN) | — | **Tax ID (PAN) + Strict Holder Rule (`65/100` Expected)**: `ABCDE1234F` matches `SYN-REG-005` cleanly, while synthetic 4th letter `D` fails `PAN_STRUCTURE_CHECK` (`{A,B,C,F,G,H,J,L,P,T}` required) |
| 14 | `14_passport_inconsistent_fields_elena.jpg` | Passport | `portraits/elena_studio.jpg` | **Inconsistent document fields**: printed visual Name/DOB (`ELENA ROSTOVA`, `12/04/1991`) disagrees with valid-checksum MRZ (`MEERA KULKARNI`, `880922`) |

> **Why Specimen 13 (`13_tax_id_pan_consistent_aarav.png`) Scores `65/100` (`HIGH REVIEW PRIORITY`):**  
> Even though synthetic PAN `ABCDE1234F` matches local registry entry `SYN-REG-005` (`MATCH`), official Indian Income Tax PAN rules require the **4th character** to identify the taxpayer category (`A, B, C, F, G, H, J, L, P, T`; e.g., `P` = Individual Person). Because the fictional placeholder `ABCDE1234F` uses `'D'` in the 4th position, `PAN_STRUCTURE_CHECK` in `validator.py` records `status="FAIL"` (`severity="critical"`), activating the scorer's deterministic `critical_failures >= 1` floor (`>= 65/100`). This is expected rule behavior rather than an OCR or registry failure. *(Note: the filename `13_tax_id_pan_consistent_aarav.png` is preserved for traceability with the pre-existing Supabase record `SCN-60D21CF7CF64`.)*

---

## 3-Minute Live Hackathon Demonstration Sequence

### Minute 0:00 – 0:40 | Sign In & Operational Overview (`officer_demo` or `admin`)
1. Open the local workstation URL (default Vite port `http://127.0.0.1:5173`, or your hosted origin) — highlight the **PramaanLens AI** workstation login, Supabase cloud storage mode indicator in the dark sidebar, and compact KPI overview (`Total Screenings`, `No Anomalies`, `Review Queue`, `High Priority`).
2. Note **case isolation**: `officer_demo` sees only their assigned cases, whereas `admin` and `reviewer_demo` see all preserved cases across the post.

### Minute 0:40 – 1:40 | Live Upload Screening + Face Comparison (`New Screening` -> `Upload document`)
1. Upload `06_passport_face_match_aarav.jpg` (or `11_passport_portrait_replaced.jpg` / `03_passport_expired_meera.jpg`) alongside `portraits/06_aarav_selfie.jpg` (or `12_passport_face_mismatch_meera.jpg` + `portraits/12_marcus_portrait.jpg`).
2. Click **Run Screening** to execute real RapidOCR ONNX, ICAO 9303 validation, ELA/ORB/metadata forensics, YuNet+SFace transient face comparison, synthetic registry check, and explainable 0–100 priority scoring.
3. Open **Screening Results** to show the score gauge, evidence completeness bar, rule-by-rule breakdown, and **Export PDF Report** (privacy-masked ReportLab export).

### Minute 1:40 – 2:30 | Forensic Lab & Cross-Document Verification
1. Click **Forensic Lab** on `09_driving_licence_altered_text.jpg` (or `11_passport_portrait_replaced.jpg`) — toggle **Side-by-Side** and **Overlay** opacity slider to inspect the ELA/noise map and metadata/EXIF telemetry.
2. Open **Cross-Document Check**:
   - Pair **`01` (Aarav Passport) vs `07` (Aarav Aadhaar)** -> **`CONSISTENT`** (`3` matching fields).
   - Pair **`01` (Aarav Passport) vs `10` (Meera Permit)** -> **`INCONSISTENT`** (Name & DOB conflict).

### Minute 2:30 – 3:00 | Reviewer Sign-Off & Tamper-Evident Audit Chain
1. Switch to `reviewer_demo`, record a human decision (**`SECONDARY_REVIEW`**) on a flagged case (demonstrating that human operators remain in control).
2. Open **Audit & System Health**, click **Verify Chain** and **Verify Bytes** to confirm the PostgreSQL SHA-256 hash chain and private Supabase Storage evidence hashes match `100%`.
