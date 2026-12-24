# FINAL REQUIREMENTS MATRIX — PramaanLens AI (`Phase 9E`)

**Project:** PramaanLens AI — Document Intelligence & Forensics (PS 8)  
**Audit Date:** 2026-12-23  

**Classification Legend:**
- **IMPLEMENTED AND TESTED** — Functional implementation verified by passing automated pytest tests, Vite/TS build, and isolated Playwright E2E browser checks.
- **PARTIALLY IMPLEMENTED** — Heuristic or experimental capability present with documented scope limitations.
- **MISSING** — Intentionally out of scope or deferred future work for zero-cost local prototype.
- **UNVERIFIED** — Not directly executed in an automated check on target hardware.

---

## Traceability Against Problem Statement 8 & Phases 1–9E

| ID | Capability / Requirement | Classification | Implementation & Verification Evidence |
|---|---|---|---|
| **R-01** | Clean-room MIT codebase & permissive dependencies | **IMPLEMENTED AND TESTED** | `LICENSE`, `THIRD_PARTY_NOTICES.md`, zero unauthorized reference source assets. |
| **R-02** | Raw JPG/PNG validation, SHA-256 evidence digest & byte preservation | **IMPLEMENTED AND TESTED** | `cases/service.py` (`test_phase1_pipeline.py`). |
| **R-03** | RapidOCR CPU text extraction & image quality assessment | **IMPLEMENTED AND TESTED** | `ocr/engine.py`, `ocr/quality.py`. |
| **R-04** | Multi-category document classification (7 categories) + manual override | **IMPLEMENTED AND TESTED** | `classification/classifier.py` (`ml_classifier_used: false`), `PATCH /document-type`. |
| **R-05** | ICAO Doc 9303 MRZ parsing, check digits & OCR-vs-MRZ reconciliation | **IMPLEMENTED AND TESTED** | `validation/mrz.py`, `test_phase2_intelligence.py`. |
| **R-06** | Indian document validation rules (Verhoeff Aadhaar, PAN, DL RTO, dates) | **IMPLEMENTED AND TESTED** | `validation/validator.py`, impossible calendar & expiry checks. |
| **R-07** | QR/1D barcode decoding & OCR comparison | **IMPLEMENTED AND TESTED** | OpenCV `QRCodeDetector` + `BarcodeDetector` (`qr_stamp.py`, `test_phase9c_specimens.py`). |
| **R-08** | Official cryptographic PKI / issuer digital signature verification | **MISSING** | Out of scope; documented honestly in UI, PDF, and `KNOWN_LIMITATIONS.md`. |
| **R-09** | Heuristic image forensics (JPEG ELA heatmap, PNG noise map, ORB copy-move, EXIF, portrait/text ROIs) | **IMPLEMENTED AND TESTED** | `forensics/analyzer.py`, `nfeatures=8000` portrait clone coverage (`test_phase6_security_privacy.py`). |
| **R-10** | Preliminary HSV color ink stamp segmentation | **PARTIALLY IMPLEMENTED** | `qr_stamp.py`; color segmentation only, never verifies official stamp authenticity. |
| **R-11** | Deep learned forgery/tampering localization (TruFor / CAT-Net) | **MISSING** | Deferred future work due to CPU-only / minimal dependency constraints. |
| **R-12** | Local CPU face detection & 1:1 facial comparison (YuNet + SFace, RAM only) | **IMPLEMENTED AND TESTED** | `face/verifier.py`, fail-closed SHA-256 manifest, realistic match (`0.8874`) & mismatch (`0.2430`). |
| **R-13** | Optional webcam randomized movement challenge | **PARTIALLY IMPLEMENTED** | `face/challenge.py`; experimental live-capture cue only (`test_phase3_face_risk_audit.py`). |
| **R-14** | Certified ISO 30107 liveness / deepfake anti-spoofing | **MISSING** | Explicit limitation in UI, reports, and documentation. |
| **R-15** | Explainable 7-signal review-priority score (0–100), completeness & human review | **IMPLEMENTED AND TESTED** | `risk/scorer.py`, `POST /review`. |
| **R-16** | Local keyed-hash synthetic demonstration registry | **IMPLEMENTED AND TESTED** | `registry/service.py` (`MATCH`, `CONFLICT`, `NOT_FOUND`, `NOT_CHECKED`). |
| **R-17** | Official UIDAI, passport office, transport, or Interpol integration | **MISSING** | Out of scope; demonstration uses fictional local records only. |
| **R-18** | Operator-selected 1:1 cross-document consistency comparison | **IMPLEMENTED AND TESTED** | `POST /api/cross-document/compare` (`test_phase5`, `test_phase9c`). |
| **R-19** | Masked downloadable PDF forensic report with redacted thumbnails | **IMPLEMENTED AND TESTED** | `reports/pdf_generator.py`, `masking.py` (`/report.pdf`). |
| **R-20** | Transactional SQLite SHA-256 audit hash chain & verification | **IMPLEMENTED AND TESTED** | `database.py`, `audit/logger.py` (`GET /api/audit-events/verify`). |
| **R-21** | Realistic 12-specimen suite (`SPECIMEN — NOT VALID`) + isolated demo DB | **IMPLEMENTED AND TESTED** | `specimens.py`, `library.py`, `start_demo.bat`, strict `403`/`409` guards. |
| **R-22** | Argon2id auth, atomic admin bootstrap, HttpOnly sessions, CSRF, rate limit, 3-role RBAC & officer case isolation | **IMPLEMENTED AND TESTED** | `auth/*`, `database.py`, `main.py`, `bootstrap_accounts.py` (`test_phase9a_auth_rbac.py`). |
| **R-23** | Security headers, CORS lockdown, path traversal protection, `VERIDOC_COOKIE_SECURE` | **IMPLEMENTED AND TESTED** | `main.py`, `config.py`, `cases/service.py` (`test_phase6`, `test_phase9a`). |
| **R-24** | Premium UI redesign + lightweight CPU-safe motion + reduced-motion accessibility | **IMPLEMENTED AND TESTED** | `tsc --noEmit && vite build` (`3.51s`, `0` npm vulns) + Playwright Edge E2E across `1920x1080`, `1366x768`, `390x844` (`0` console errors, `0` HTTP `>=400` errors). |
| **R-25** | Reproducible fresh clean-room Windows `setup.bat` install on secondary machine | **UNVERIFIED** | Verified syntax & fixed `start_dev.bat` path quoting; fresh separate-PC install not executed in CI. |
