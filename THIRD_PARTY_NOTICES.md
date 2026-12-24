# THIRD-PARTY NOTICES — PramaanLens AI

PramaanLens AI is licensed under the MIT License ([LICENSE](LICENSE)) and incorporates or depends on the following permissively licensed third-party software and pretrained models. No code or assets from unlicensed repositories are included.

---

## 1. Pretrained AI Models

| Model / Artifact | Source | License | Integrity Verification |
|---|---|---|---|
| **OpenCV YuNet (`face_detection_yunet_2023mar.onnx`)** | [opencv/opencv_zoo](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet) (Copyright Shiqi Yu) | **MIT License** | SHA-256 verified in `backend/models/face/manifest.json` |
| **OpenCV SFace (`face_recognition_sface_2021dec.onnx`)** | [opencv/opencv_zoo](https://github.com/opencv/opencv_zoo/tree/main/models/face_recognition_sface) | **Apache License 2.0** | SHA-256 verified in `backend/models/face/manifest.json` |
| **RapidOCR PP-OCR ONNX Models** | [RapidAI/RapidOCR](https://github.com/RapidAI/RapidOCR) (bundled inside `rapidocr-onnxruntime`) | **Apache License 2.0** | Package wheel integrity |

---

## 2. Python Backend Dependencies (`backend/requirements.txt`)

| Package | License | Purpose |
|---|---|---|
| `fastapi` | MIT | HTTP API framework |
| `uvicorn` | BSD-3-Clause | ASGI server |
| `pydantic` | MIT | Schema validation |
| `python-multipart` | Apache-2.0 | Multipart file uploads |
| `opencv-python` | Apache-2.0 | Image processing, Haar/YuNet/SFace, QR/Barcode |
| `pillow` | HPND (MIT-style) | Image decoding & EXIF metadata inspection |
| `numpy` | BSD-3-Clause | Numerical array operations |
| `rapidocr-onnxruntime` | Apache-2.0 | CPU OCR inference |
| `onnxruntime` | MIT | ONNX model execution |
| `pytest` | MIT | Automated test runner |
| `httpx` | BSD-3-Clause | HTTP client for tests & model download |
| `reportlab` | BSD-3-Clause | Local demonstration PDF report generation |
| `argon2-cffi` | MIT | Argon2id password hashing and verification |

---

## 3. Frontend Dependencies (`frontend/package.json`)

| Package | License | Purpose |
|---|---|---|
| `react` / `react-dom` | MIT | UI library |
| `vite` | MIT | Frontend dev server & bundler |
| `typescript` | Apache-2.0 | Static type checking |
| `tailwindcss` / `@tailwindcss/vite` | MIT | Utility CSS styling |
| `lucide-react` | ISC | Workstation UI iconography |

---

## 4. Synthetic Demonstration Portraits & Security Card Assets (`sample_data/demo_library/`)

- **Photorealistic Fictional Portraits (`sample_data/demo_library/portraits/*.jpg`):** Synthetically generated fictional portraits representing non-existent individuals (`aarav_studio`, `aarav_selfie`, `meera_studio`, `vikram_studio`, `marcus_studio`, `elena_studio`) created strictly for offline YuNet/SFace evaluation. Contains zero real people, private biometric data, or third-party licensed stock photos.
- **Procedural Security Paper & Guilloche Wave Renderer (`backend/app/modules/demo/specimens.py`):** Original OpenCV/Pillow/NumPy algorithmic generator producing non-governmental evaluation specimens clearly stamped `SPECIMEN — NOT VALID`.
