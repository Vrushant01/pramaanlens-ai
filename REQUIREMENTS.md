# REQUIREMENTS — PS 8: AI-Based Fake Identity & Document Screening System

**Project:** VeriDoc AI (HACK-A-THRONE 2027, MSU Baroda)  
**Build Strategy:** 100% clean-room original MIT-licensed implementation using CPU-compatible open-source libraries (`FastAPI`, `RapidOCR`, `ONNX Runtime`, `OpenCV`, `Pillow`, `React`, `Vite`, `Tailwind CSS`).  
**Last Updated:** 2026-12-22 (End of Phase 5)

---

## 1. Functional Requirements Status

### FR-1: Document Ingestion & Classification
| ID | Requirement | Current Status | Implementation Reference |
|---|---|---|---|
| FR-1.1 | JPG & PNG validation, raw byte preservation, SHA-256 hash | **IMPLEMENTED (Phase 1)** | `backend/app/modules/cases/service.py` |
| FR-1.2 | Heuristic classification (Passport, Visa, Aadhaar, PAN, DL, Permit, Unknown) + manual override | **IMPLEMENTED (Phase 2)** | `backend/app/modules/classification/classifier.py`, `PATCH /document-type` |
| FR-1.3 | Optional lightweight ML visual classifier | **PENDING (Phase 4+ / Optional)** | — |

### FR-2: Module 1 — OCR & Machine-Readable Data Extraction
| ID | Requirement | Current Status | Implementation Reference |
|---|---|---|---|
| FR-2.1 | Image quality assessment + RapidOCR extraction | **IMPLEMENTED (Phase 1)** | `backend/app/modules/ocr/quality.py`, `engine.py` |
| FR-2.2 | Structured field extraction (Passport, Visa, Aadhaar, PAN, DL, Permit) | **IMPLEMENTED (Phase 2)** | `backend/app/modules/ocr/extractor.py` |
| FR-2.3 | QR Code & 1D Barcode decoding + OCR cross-verification | **IMPLEMENTED (Phase 2)** | `backend/app/modules/forensics/qr_stamp.py` |
| FR-2.4 | Official cryptographic PKI signature verification on Secure QR | **NOT IMPLEMENTED (Documented)** | Requires official issuer public keys |

### FR-3: Module 2 — Document Validation Rules
| ID | Requirement | Current Status | Implementation Reference |
|---|---|---|---|
| FR-3.1 | ICAO Doc 9303 MRZ parsing & check-digit validation (TD3, MRV-A/B, TD1) | **IMPLEMENTED (Phase 2)** | `backend/app/modules/validation/mrz.py` |
| FR-3.2 | Indian format checks (Aadhaar Verhoeff, PAN structure, DL RTO codes) | **IMPLEMENTED (Phase 2)** | `backend/app/modules/validation/validator.py` |
| FR-3.3 | Expiry, impossible dates, issue≤expiry, DOB plausibility, OCR vs MRZ consistency | **IMPLEMENTED (Phase 2)** | `backend/app/modules/validation/validator.py` |

### FR-4: Module 3 — Image Forensics & Tampering Indicators
| ID | Requirement | Current Status | Implementation Reference |
|---|---|---|---|
| FR-4.1 | JPEG ELA + separate colorized heatmap + PNG `NOT_APPLICABLE` handling | **IMPLEMENTED (Phase 2)** | `backend/app/modules/forensics/analyzer.py` |
| FR-4.2 | Suspicious region localization, ORB copy-move, EXIF/PNG metadata, portrait/text ROIs | **IMPLEMENTED (Phase 2 & 5)** | `backend/app/modules/forensics/analyzer.py` (with Phase 5 signal breakdown & quality context) |
| FR-4.3 | Preliminary colored-ink stamp segmentation (non-template) | **PARTIAL / PRELIMINARY (Phase 2)** | `backend/app/modules/forensics/qr_stamp.py` |
| FR-4.4 | Learned deep tampering localization (e.g., TruFor / CAT-Net) | **DEFERRED / FUTURE WORK** | CPU-only constraint without PyTorch/heavy weights |

### FR-5: Module 4 — Face Verification & Live Capture
| ID | Requirement | Current Status | Implementation Reference |
|---|---|---|---|
| FR-5.1 | YuNet portrait detection + quality assessment + ghost-photo filtering | **IMPLEMENTED (Phase 3)** | `backend/app/modules/face/verifier.py` |
| FR-5.2 | SFace 1:1 facial similarity comparison (in-memory only, fail-closed SHA-256 manifest) | **IMPLEMENTED (Phase 3)** | `backend/app/modules/face/verifier.py` |
| FR-5.3 | No-face, multiple-face, and low-quality `INCONCLUSIVE` handling | **IMPLEMENTED (Phase 3)** | `backend/app/modules/face/verifier.py` |
| FR-5.4 | Experimental webcam randomized movement challenge with cancel & timeout | **EXPERIMENTAL (Phase 3)** | `backend/app/modules/face/challenge.py` |
| FR-5.5 | Certified ISO 30107 anti-spoofing / deepfake detection | **NOT IMPLEMENTED (Documented)** | Marked experimental only |

### FR-6: Risk Scoring, Registry, Cross-Document, Reporting, Audit Trail & UI
| ID | Requirement | Current Status | Implementation Reference |
|---|---|---|---|
| FR-6.1 | Explainable 6-signal review-priority score (0–100) + completeness + human review | **IMPLEMENTED (Phase 3)** | `backend/app/modules/risk/scorer.py`, `POST /review` |
| FR-6.2 | Transactional SHA-256 hash-chained SQLite audit trail + integrity verification | **IMPLEMENTED (Phase 3)** | `backend/app/database.py`, `backend/app/modules/audit/logger.py` |
| FR-6.3 | No biometric persistence + case deletion (DB + disk evidence/heatmap) | **IMPLEMENTED (Phase 3)** | `DELETE /api/screenings/{id}` |
| FR-6.4 | Production original 6-page + cross-doc UI design system | **IMPLEMENTED (Phase 4 & 5)** | `frontend/src/` (`tsc --noEmit && vite build` clean; live Chrome DevTools walkthrough blocked by environment) |
| FR-6.5 | Synthetic demonstration registry (keyed hash lookup, masked IDs, non-gov disclaimer) | **IMPLEMENTED (Phase 5)** | `backend/app/modules/registry/service.py`, `synthetic_registry_records` |
| FR-6.6 | Explicit 1:1 cross-document identity consistency comparison | **IMPLEMENTED (Phase 5)** | `backend/app/modules/cross_document/comparator.py`, `POST /api/cross-document/compare` |
| FR-6.7 | Masked downloadable PDF screening report | **IMPLEMENTED (Phase 5)** | `backend/app/modules/reports/pdf_generator.py`, `masking.py` |
| FR-6.8 | Reproducible 6-case demonstration library & isolated demo DB (`start_demo.bat`) | **IMPLEMENTED (Phase 5)** | `backend/app/modules/demo/library.py`, `start_demo.bat` |
