# KNOWN LIMITATIONS — PramaanLens AI V2

**Project:** PramaanLens AI — Document Intelligence & Forensics  
**Last Verified:** 2026-12-24 (`Phase 19B`)  

This document states verified technical, operational, and security boundaries of PramaanLens AI V2 accurately without omission.

---

## 1. Document Forensics, AI & Verification Boundaries

- **Heuristic Forensics (Not Deep Forgery Segmentation):** Pixel forensics (`backend/app/modules/forensics/analyzer.py`) uses JPEG Error Level Analysis (ELA), PNG noise residuals, ORB copy-move clustering (`nfeatures=8000, threshold=35, ncc>=0.88`), EXIF inspection, and ROI comparisons. Learned pixel-forgery segmentation networks (TruFor, CAT-Net) are excluded to stay CPU-only without PyTorch/CUDA weights.
- **High-Quality Re-Save ELA Dilution:** When spliced regions are re-saved cleanly at uniform high JPEG quality (`Q93–Q94`), single-scale ELA may read `PASS` while EXIF metadata (`meta=ANOMALY`), OCR/MRZ checks, or synthetic registry checks carry the escalation.
- **No Cryptographic Government Verification:** Format, ICAO 9303 check-digit, Verhoeff, PAN holder-code, and QR checks validate syntax and printed consistency only — never official PKI/CSCA/UIDAI cryptographic signatures.
- **Strict Synthetic PAN Rule Trigger (Specimen #13):** Fictional PAN specimen `ABCDE1234F` (`13_tax_id_pan_consistent_aarav.png`) matches `SYN-REG-005`, but its synthetic 4th letter `'D'` falls outside official Indian PAN holder-type codes (`{A, B, C, F, G, H, J, L, P, T}`), triggering `PAN_STRUCTURE_CHECK` (`FAIL`, critical) and yielding **`65/100` (`HIGH REVIEW PRIORITY`)**. Filename `13_tax_id_pan_consistent_aarav.png` is preserved for traceability with pre-existing Supabase case `SCN-60D21CF7CF64`.
- **Historical Seeded PAN Case Artifact:** Preserved demo case `SCN-60D21CF7CF64` (seeded prior to Phase 18's `extractor.py` `"HOLDER NAME"` fix and left untouched) retains `"NAME"` in its stored `name_candidate`, whereas newly evaluated `13_tax_id_pan_consistent_aarav.png` extracts `"AARAV SHARMA"`.
- **Heuristic Classifier (`ml_classifier_used: false`) & Fictional Registry:** Document type classification uses deterministic keyword/regex heuristics; synthetic registry lookups hash fictional identities only (`missing != fraud`).
- **Uncalibrated Biometrics & Experimental Liveness:** `OpenCV YuNet + SFace` computes uncalibrated 128-D cosine similarity in RAM (`persisted_biometrics: false`) and does not represent calibrated identity probability. Webcam challenge is experimental and not certified ISO 30107 presentation attack detection.

---

## 2. Infrastructure, Render Free Tier & Security Constraints

- **Render Free CPU Throttling (`0.1 vCPU`) Latency (Verified Live in Docker):** Inside a Linux container constrained to `--cpus=0.1 --memory=512m` (`cgroup v2`), memory remained safe (**`106.4 MiB` idle, `217.6 MiB` peak = `42.5%` of `512 MiB`**, `0` OOMs), and startup took **`54.98–71.97s`**. While Render's official platform limit allows HTTP responses up to **`100 minutes` (`6,000s`)**, CPU-bound OCR + forensics + face screening on `demo_consistent_baseline` required **`424.95s` (`~7m05s`)** under `0.1 vCPU` quota throttling (`5,051 / 5,331` throttled periods). Pre-seeded Supabase cases remain immediately accessible without running a slow scan, and multi-minute scans require keeping the browser tab open (or upgrading CPU tier for faster interactive OCR).
- **Render Free & Supabase Free Idle Pauses:** Render Free spins down after `15` minutes of inactivity (~`1 min` wake latency); Supabase Free pauses projects after `7` days of inactivity.
- **Hosted Intake Restricted by Default:** `deploy/render/hosted.py` and `render.yaml` set `PRAMAAN_HOSTED_ALLOW_UPLOADS="0"` so hosted deployments restrict screening inputs to authorized accounts and bundled fictional specimens. Local operation retains full JPG/PNG file upload + comparison portrait support.
- **Upstream `pillow==13.0.0` Advisory (`GHSA-rr9w-vmjp-9cg9` / `CVE-2026-137940`):** `pillow==13.0.0` is the latest upstream PyPI release (no patched wheel published yet). Application exposure is eliminated/mitigated because `PIL.ImageMath` is never used, `Image.open(..., formats=("JPEG", "PNG"))` blocks TIFF decoding at load time, and hosted uploads are disabled by default.
- **Best-Effort Redacted PDF Masking:** Default `redacted=True` PDF reports provide privacy defense-in-depth (withholding notes, mosaic thumbnails/heatmaps, obscured OCR/face/QR regions, and masked identifiers) rather than formal cryptographic PII sanitization.
