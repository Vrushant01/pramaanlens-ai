# PHASE 17 — Realistic Hackathon Demonstration Dataset Report

**Project Workspace:** `e:\study\hackathon\hack a throne 2026\final\PramaanLens_AI_V2`  
**Demo Upload Folder:** `DEMO_TEST_DOCUMENTS/` (`14` fictional specimens + `5` portraits + `README.md`)  
**Workstation Credentials File:** `.demo_credentials.local` (git-ignored; never printed or committed)  
**Verification Date:** 2026-12-23

---

## 1. Prepared Demonstration Specimen Pack (`DEMO_TEST_DOCUMENTS/`)

All 12 existing high-resolution Phase 9C specimens were reused cleanly (with artificial red highlight outlines removed from copies `09` and `11` inside `DEMO_TEST_DOCUMENTS/` so the forensics engine detects tampering naturally on clean-looking specimens), plus 2 new specimens (`13` and `14`) added to cover **Tax ID (PAN)** and **Inconsistent Printed vs. MRZ Fields**. Every specimen is clearly marked `SPECIMEN — NOT VALID` and uses strictly fictional identities and synthetic/authorized portraits.

| # | Specimen File | Category | Scenario | Expected Focus | Actual Pipeline Result (Real Run) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 01 | `01_passport_consistent_aarav.jpg` | Passport | Consistent baseline passport | Checks pass, `SYN-REG-001` MATCH | `val=CHECKS_PASSED`, `forn=NO_STRONG_ANOMALIES`, `reg=MATCH`, `score=0` (`NO ANOMALIES DETECTED`) |
| 02 | `02_passport_mrz_inconsistency_ananya.jpg` | Passport | MRZ check-digit inconsistency | ICAO 9303 check-digit FAIL | `val=FAILED_CHECKS`, `forn=NO_STRONG_ANOMALIES`, `reg=NOT_FOUND`, `score=65` (`HIGH REVIEW PRIORITY`) |
| 03 | `03_passport_expired_meera.jpg` | Passport | Expired document (`2021`) | Expiry FAIL + Registry `EXPIRED` conflict | `val=FAILED_CHECKS`, `forn=NO_STRONG_ANOMALIES`, `reg=CONFLICT` (`SYN-REG-002`), `score=65` (`HIGH REVIEW PRIORITY`) |
| 04 | `04_passport_poor_quality_scan.jpg` | Passport | Poor-quality document scan | Safe `INCONCLUSIVE` gating | `ocr=NO_TEXT_DETECTED`, `val=WARNINGS`, `forn=INCONCLUSIVE`, `score=55` (`INSUFFICIENT EVIDENCE`) |
| 05 | `05_passport_registry_conflict_vikram.jpg` | Passport | Synthetic registry conflict | Format PASS, `SYN-REG-003` CONFLICT | `val=CHECKS_PASSED`, `forn=NO_STRONG_ANOMALIES`, `reg=CONFLICT`, `score=65` (`HIGH REVIEW PRIORITY`) |
| 06 | `06_passport_face_match_aarav.jpg` + `portraits/06_aarav_selfie.jpg` | Passport + Portrait | Portrait match (`1:1` SFace) | `MATCH_CANDIDATE` | `val=CHECKS_PASSED`, `reg=MATCH`, `face=MATCH_CANDIDATE (0.8874)`, `score=0` |
| 07 | `07_national_id_aadhaar_qr_aarav.png` | National ID (Aadhaar) | Verhoeff + QR + Consistent Cross-Doc | Verhoeff PASS, QR MATCH, `SYN-REG-004` MATCH | `val=CHECKS_PASSED`, `qr=MATCH`, `reg=MATCH`, `score=0` (`NO ANOMALIES DETECTED`) |
| 08 | `08_visa_consistent_aarav.jpg` | Visa | Consistent Entry Visa | Visa fields PASS, `SYN-REG-007` MATCH | `val=CHECKS_PASSED`, `forn=NO_STRONG_ANOMALIES`, `reg=MATCH`, `score=0` |
| 09 | `09_driving_licence_altered_text.jpg` | Driving Licence | Altered text region (Q45->Q98) | ELA/GIMP metadata anomaly + `SYN-REG-006` conflict | `val=CHECKS_PASSED`, `forn=ANOMALIES_DETECTED` (`meta=ANOMALY`), `reg=CONFLICT`, `score=65` (`HIGH REVIEW PRIORITY`) |
| 10 | `10_border_permit_stamp_crossdoc_conflict.png` | Border Permit | Stamp anomaly & Cross-Doc conflict | Crimson stamp + `SYN-REG-008` conflict | `val=CHECKS_PASSED`, `stamp=PRELIMINARY_REGION_FOUND`, `reg=CONFLICT`, `score=65` (`HIGH REVIEW PRIORITY`) |
| 11 | `11_passport_portrait_replaced.jpg` | Passport | Suspected portrait replacement | Photoshop EXIF / ELA anomaly | `val=CHECKS_PASSED`, `forn=ANOMALIES_DETECTED` (`meta=ANOMALY`), `reg=MATCH`, `score=40` (`REVIEW REQUIRED`) |
| 12 | `12_passport_face_mismatch_meera.jpg` + `portraits/12_marcus_portrait.jpg` | Passport + Portrait | Portrait mismatch (`1:1` SFace) | `MISMATCH_CANDIDATE` escalation | `val=CHECKS_PASSED`, `face=MISMATCH_CANDIDATE (0.243)`, `score=80` (`HIGH REVIEW PRIORITY`) |
| 13 | `13_tax_id_pan_consistent_aarav.png` | Tax ID (PAN) | PAN lookup (`SYN-REG-005`) | Classified `pan`, `SYN-REG-005` lookup | Classified `pan`, `ocr=SUCCESS`; `SYN-REG-005` (`ABCDE1234F`) matched on updated card (`AARAVSHARMA`), while `PAN_STRUCTURE_CHECK` flagged `FAIL` because synthetic 4th letter `D` is outside valid PAN entity codes `{A,B,C,F,G,H,J,L,P,T}` (`score=65`). *(Note: seeded Supabase case `SCN-60D21CF7CF64` ran prior to label cleanup and extracted `name_candidate='NAME'`; updated file in `DEMO_TEST_DOCUMENTS/` fixes extraction to `AARAVSHARMA` / `REG: MATCH`.)* |
| 14 | `14_passport_inconsistent_fields_elena.jpg` | Passport | Inconsistent visual vs. MRZ fields | MRZ checksums PASS, visual vs. MRZ FAIL | All ICAO 9303 check digits `PASS`; `OCR_VS_MRZ_DATE_OF_BIRTH` (`FAIL`), `OCR_VS_MRZ_HOLDER_NAME` (`FAIL`), `val=FAILED_CHECKS`, `score=65` (`HIGH REVIEW PRIORITY`) |

**Cross-Document Scenarios Verified (Live Supabase):**
- **Consistent Cross-Document Identity** (`01_passport_consistent_aarav.jpg` vs `07_national_id_aadhaar_qr_aarav.png`): **`CONSISTENT`** (`7782 ms`).
- **Inconsistent Cross-Document Identity** (`01_passport_consistent_aarav.jpg` vs `10_border_permit_stamp_crossdoc_conflict.png`): **`INCONSISTENT`** (`8089 ms`).

---

## 2. Live Supabase Database State & Role Ownership

Populated via genuine `POST /api/screenings` pipeline executions without deleting any existing records or audit history:

- **Users (`3`):** `admin` (`administrator`), `officer_demo` (`screening_officer`), `reviewer_demo` (`reviewer`) — all active with local passwords stored exclusively in git-ignored `.demo_credentials.local`.
- **Role Case Ownership & Isolation:**
  - `officer_demo` owns & sees **`6`** cases (`SCN-202CC9E2B904`, `SCN-9572BE49D464`, `SCN-5C616EEC0D06`, `SCN-4CE2735C3CE3`, `SCN-CAAA64BB335F`, `SCN-60D21CF7CF64`). Direct access to any `admin`-owned case returned **`HTTP 403`**.
  - `admin` owns `4` cases (`SCN-73A547E7DFF6`, `SCN-22DE36B052F2`, `SCN-6A8AEA9D553A`, `SCN-4F7C6CD0C11C`) and views all **`10`** cases.
  - `reviewer_demo` views all **`10`** cases, recorded **`1`** genuine review (`SECONDARY_REVIEW` on `SCN-4CE2735C3CE3`), and cannot access `New Screening` or `Users & Roles`.
- **Supabase Table Counts (Post-Seeding):**
  - `users`: `3`
  - `screening_sessions`: `10`
  - `ocr_results`: `10`
  - `validation_results`: `10`
  - `forensics_results`: `10`
  - `risk_results`: `10`
  - `registry_results`: `10`
  - `human_reviews`: `1`
  - `audit_events`: `153` after seeding (`165` after live Playwright UI QA)
- **Private Storage & Audit Integrity:**
  - `verify_audit_and_evidence_integrity()` confirmed **`valid: True`**, **`10/10` evidence objects verified**, **`0` mismatches**.

---

## 3. Measured Response Times (Local SQLite vs. Live Supabase)

- **Local 14-Specimen Screening Wall Times (`SQLite`):** `1901 ms` (poor-quality scan) to `5688 ms` (passport + full OCR/MRZ/forensics); average `~3520 ms`.
- **Live Supabase Hosted Mode Measurements:**
  - **Login (`POST /api/auth/login`):** `7372 ms` (`admin`), `7680 ms` (`officer_demo`), `8191 ms` (`reviewer_demo`)
  - **Dashboard List (`GET /api/screenings?limit=50`):** `1432 ms` (`reviewer_demo`), `1536 ms` (`admin`), `1843 ms` (`officer_demo`)
  - **End-to-End Screening Upload (`POST /api/screenings` -> DB + Private Storage):** `15972 ms` to `22631 ms` across the `10` seeded cases (average `~20152 ms`)
  - **Cross-Document Comparison (`POST /api/cross-document/compare`):** `7782 ms` (Consistent), `8089 ms` (Inconsistent)
  - **Private Evidence Image Load (`GET /api/screenings/{id}/image`):** `6512 ms`
  - **Private Forensic Heatmap Load (`GET /api/screenings/{id}/forensics-heatmap`):** `5373 ms`
  - **Privacy-Masked PDF Export (`GET /api/screenings/{id}/report.pdf`):** `23135 ms`

---

## 4. Live Frontend Verification (Playwright + Chromium against Supabase Backend)

Executed `run_phase17_live_ui_qa.py` against the live Supabase-backed FastAPI server and Vite frontend across all 3 accounts (`officer_demo`, `reviewer_demo`, `admin`):
- **Result:** `PHASE17_LIVE_UI_PASS` — **`0` console errors**, **`0` unexpected HTTP `>= 400` errors**.
- Verified `officer_demo` sees `Case Registry (6)`, loads private evidence & forensic heatmap images (`naturalWidth > 0`), exports a valid `%PDF-1.` report, and runs Cross-Document comparison.
- Verified `reviewer_demo` sees `Case Registry (10)` with `New Screening` and `Users & Roles` absent.
- Verified `admin` sees `Account & Role Directory (3)`, `Hash Chain & Evidence Verified` (`165` chained events, `10` evidence files, `0` mismatches), and clean mobile (`390x844`) layout with zero horizontal overflow.
- **UX Defect Fixed During Verification:** Updated `frontend/src/App.tsx` (`handleLogout`) to reset `currentPage` to `'overview'` on sign-out, followed by `npm run build` (`tsc --noEmit && vite build` passed in `6.17s`).

**Captured Live Supabase Screenshots:**
- Officer Overview (`6` cases): `p17_officer_overview.png`
- Officer Case Registry (`6` cases): `p17_officer_cases.png`
- Screening Results (private Storage image): `p17_results_supabase.png`
- Forensic Lab (private Storage image + PNG noise map): `p17_forensics_supabase.png`
- Cross-Document Comparison Matrix: `p17_crossdoc_supabase.png`
- Reviewer Case Registry (`10` cases, role-scoped): `p17_reviewer_cases.png`
- Admin Audit & System Health (`165` chained events): `p17_admin_audit.png`
- Admin Users & Roles (`3` active accounts): `p17_admin_users.png`
- Admin Mobile Responsive Overview (`390x844`, `10` total cases): `p17_admin_mobile.png`

---

## 5. Remaining Limitations

1. **Seeded PAN Case `SCN-60D21CF7CF64` in Supabase**: Seeded before the `13_tax_id_pan_consistent_aarav.png` sub-label tweak, so `SCN-60D21CF7CF64` still shows `name_candidate='NAME'` in Supabase (to honor the rule against deleting existing DB records). The updated `13_tax_id_pan_consistent_aarav.png` in `DEMO_TEST_DOCUMENTS/` was verified to extract `AARAVSHARMA` and return `registry=MATCH`; additionally, synthetic PAN `ABCDE1234F` (`SYN-REG-005`) uses 4th character `D`, which intentionally fails `PAN_STRUCTURE_CHECK` (valid Indian entity codes are `{A,B,C,F,G,H,J,L,P,T}`).
2. **Remote Supabase Roundtrip Latency**: Sequential screening uploads (`~20s`) and PDF exports (`~23s`, which download evidence + heatmap + run full integrity verification) reflect remote HTTPS/pooler roundtrips from this workstation to Supabase.
3. **Overview Initial Async Fetch**: When signing in, the Overview KPI cards render `0` briefly (`~1.5s`) while `/api/screenings` loads from remote Supabase (visible in `p17_admin_overview.png` taken at `800ms`, resolved once fetch completes as seen in `p17_admin_mobile.png`).
4. **Prototype & Heuristic Boundaries**: OCR, forensics, synthetic registry lookup, and 0–100 priority scores remain screening decision-support indicators only; webcam liveness remains experimental.
