# PramaanLens AI — Screening-Round Demo Guide (3-Minute Sequence)

**Subtitle:** Document Intelligence & Forensics · *Verify with intelligence. Review with confidence.*  
**Launcher:** `start_demo.bat` (`VERIDOC_DEMO_MODE=1`, isolated `backend/demo_data/demo_veridoc.db`)  
**URL:** `http://127.0.0.1:5173/`

---

## Capability Boundary Reference (For Demo Accuracy)

- **Implemented & Tested:** Local Argon2id auth + 3-role RBAC + officer case isolation, RapidOCR, 7-type heuristic classification + override, ICAO Doc 9303 MRZ + Indian validation + QR comparison, JPEG ELA / PNG noise / ORB copy-move / EXIF forensics, in-memory YuNet+SFace 1:1 matching, 7-signal explainable review-priority engine, keyed-hash local demo registry, 1:1 cross-document comparison, redacted PDF export, transactional SHA-256 SQLite audit chain.
- **Experimental:** Webcam movement live-capture challenge (`face/challenge.py`), preliminary HSV ink/stamp segmentation (`qr_stamp.py`).
- **Proposed / Future Work:** Trained deep pixel forgery localization (TruFor/CAT-Net), official cryptographic PKI/QR signatures, ISO 30107 liveness, real government/UIDAI/Interpol integrations.

---

## Recommended 3-Minute Presentation Sequence

### Beat 1 (0:00 – 0:25) — Secure Login & Operational Overview
1. Launch `start_demo.bat` and sign in at `http://127.0.0.1:5173/` using the ephemeral `demo_admin` password printed in the terminal (show password visibility toggle & split security artwork).
2. On **Overview**, highlight live SQLite counts, **Engine Ready**, **Isolated Demo**, and **Chain OK** indicators.

### Beat 2 (0:25 – 0:55) — Consistent Document Screening & OCR
1. Open **New Screening**. Filter **Demonstration Specimen Library** (`12` specimens marked `SPECIMEN — NOT VALID` across Passport, Visa, National ID, Driving Licence, Entry Permit).
2. Screen **6. Matching Face Comparison Pair** (`demo_face_comparison`: realistic studio portrait passport + indoor selfie of the same fictional person), noting raw-byte preservation and honest elapsed CPU timer.

### Beat 3 (0:55 – 1:25) — Validation, Forensics & Face Verification
1. Click **Inspect Results**. Show parsed ICAO MRZ lines, expandable validation checks, **`MATCH_CANDIDATE` (`~0.89`)** cosine meter with `persisted_biometrics: false`, and **`0/100`** triage gauge.
2. Open **Forensic Lab** (`Side-by-Side` / `Overlay` / Fullscreen `F`) showing separated forensic signals and heatmap scale caveat.

### Beat 4 (1:25 – 2:10) — Inconsistent Document, Registry Conflict & Risk Engine
1. Screen **5. Synthetic Registry Conflict** (`R7776665` -> valid format vs Registry `CONFLICT`, **`65/100 HIGH REVIEW PRIORITY`**) and **12. Mismatched Face Comparison Pair** (`MISMATCH_CANDIDATE` `~0.24–0.26`, **`80/100`**).
2. Briefly run **Cross-Document Check** comparing Aarav's Passport vs `specimen_aadhaar_valid` (`CONSISTENT 3/3`) vs `specimen_permit_stamp_anomaly` (`INCONSISTENT 2/3`).

### Beat 5 (2:10 – 3:00) — Human Decision, PDF Report & Audit Chain
1. On **Screening Results**, record an officer review decision (`CLEARED FOR ACCEPTANCE`) and click **Export PDF Report** showing masked fields and redacted thumbnail by default.
2. Open **Audit & System Health**, click **Verify Chain** and **Verify Bytes** on preserved disk evidence, and finish with **Users & Roles** role separation.
