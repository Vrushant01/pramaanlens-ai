"""Local CPU Face Verification using official OpenCV Zoo YuNet + SFace ONNX models (Phase 3).

Models:
  - YuNet (face_detection_yunet_2023mar.onnx, MIT License)
  - SFace (face_recognition_sface_2021dec.onnx, Apache-2.0 License)

Privacy: Embeddings and comparison photographs are processed strictly in-memory
and are NEVER persisted to SQLite or disk.
"""
from __future__ import annotations

import base64
import hashlib
import json
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from app.config import BACKEND_ROOT

MODEL_DIR = BACKEND_ROOT / "models" / "face"
YUNET_PATH = MODEL_DIR / "face_detection_yunet_2023mar.onnx"
SFACE_PATH = MODEL_DIR / "face_recognition_sface_2021dec.onnx"
MANIFEST_PATH = MODEL_DIR / "manifest.json"

MODEL_DISPLAY_NAME = "OpenCV YuNet (2023mar) + SFace (2021dec)"
MATCH_REFERENCE_THRESHOLD = 0.45
MISMATCH_REFERENCE_THRESHOLD = 0.30

_model_lock = threading.Lock()
_cached_recognizer: Any = None


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_face_models_integrity() -> dict[str, Any]:
    """Fail-closed SHA-256 verification against backend/models/face/manifest.json."""
    if not MANIFEST_PATH.is_file():
        return {"available": False, "status": "MODEL_UNAVAILABLE", "reason": "Model manifest.json is missing."}
    try:
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    except Exception as exc:
        return {"available": False, "status": "INTEGRITY_FAILURE", "reason": f"Manifest unreadable: {exc}"}

    details: dict[str, Any] = {}
    for fname, path in (
        ("face_detection_yunet_2023mar.onnx", YUNET_PATH),
        ("face_recognition_sface_2021dec.onnx", SFACE_PATH),
    ):
        expected = (manifest.get(fname) or {}).get("sha256")
        if not path.is_file():
            return {"available": False, "status": "MODEL_UNAVAILABLE", "reason": f"Missing model file: {fname}"}
        if not expected:
            return {"available": False, "status": "INTEGRITY_FAILURE", "reason": f"Missing SHA-256 entry in manifest for {fname}"}
        actual = _sha256_file(path)
        if actual != expected:
            return {
                "available": False,
                "status": "INTEGRITY_FAILURE",
                "reason": f"SHA-256 mismatch for {fname}: expected {expected[:12]}, got {actual[:12]}",
            }
        details[fname] = {
            "sha256": actual,
            "license": (manifest.get(fname) or {}).get("license", "unknown"),
            "verified": True,
        }

    return {"available": True, "status": "VERIFIED", "models": details}


def _get_yunet_detector(width: int, height: int, score_threshold: float = 0.65):
    """Create a per-call YuNet detector instance (avoids shared input-size state across threads)."""
    return cv2.FaceDetectorYN.create(str(YUNET_PATH), "", (width, height), score_threshold, 0.3, 5000)


def _get_sface_recognizer():
    global _cached_recognizer
    with _model_lock:
        if _cached_recognizer is None:
            _cached_recognizer = cv2.FaceRecognizerSF.create(str(SFACE_PATH), "")
        return _cached_recognizer


@dataclass
class DetectedFaceInfo:
    row: np.ndarray
    bbox: list[int]
    score: float
    sharpness: float
    tonal_range: float
    brightness: float
    quality_ok: bool
    quality_warnings: list[str]


def _assess_face_row(bgr: np.ndarray, row: np.ndarray) -> DetectedFaceInfo:
    h_img, w_img = bgr.shape[:2]
    x, y, w, h = [int(round(v)) for v in row[:4]]
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(w_img, x + max(1, w)), min(h_img, y + max(1, h))
    crop = bgr[y0:y1, x0:x1]

    warnings: list[str] = []
    if crop.size == 0 or min(x1 - x0, y1 - y0) < 42:
        warnings.append("Detected face region is smaller than 42 px.")
        return DetectedFaceInfo(row, [x0, y0, x1 - x0, y1 - y0], float(row[14]), 0.0, 0.0, 0.0, False, warnings)

    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    sharpness = float(cv2.Laplacian(cv2.resize(gray, (112, 112)), cv2.CV_64F).var())
    p5, p95 = np.percentile(gray, (5, 95))
    tonal_range = float(p95 - p5)
    brightness = float(gray.mean())

    if sharpness < 40.0:
        warnings.append(f"Face crop is blurry (Laplacian variance {sharpness:.1f} < 40).")
    if tonal_range < 55.0:
        warnings.append(f"Low tonal contrast ({tonal_range:.1f} < 55; may be washed-out or ghost image).")
    if brightness < 35.0 or brightness > 235.0:
        warnings.append(f"Extreme face exposure (brightness {brightness:.1f}).")

    return DetectedFaceInfo(
        row=row,
        bbox=[x0, y0, x1 - x0, y1 - y0],
        score=round(float(row[14]), 4),
        sharpness=round(sharpness, 2),
        tonal_range=round(tonal_range, 2),
        brightness=round(brightness, 2),
        quality_ok=len(warnings) == 0,
        quality_warnings=warnings,
    )


def detect_faces_yunet(bgr: np.ndarray, score_threshold: float = 0.65) -> list[DetectedFaceInfo]:
    """Run YuNet on an image (downscaling oversized images proportionally for speed)."""
    h, w = bgr.shape[:2]
    max_side = 1280
    scale = min(1.0, max_side / max(h, w))
    resized = cv2.resize(bgr, (int(w * scale), int(h * scale))) if scale < 1.0 else bgr

    detector = _get_yunet_detector(resized.shape[1], resized.shape[0], score_threshold=score_threshold)
    _, raw_faces = detector.detect(resized)
    if raw_faces is None or len(raw_faces) == 0:
        return []

    out: list[DetectedFaceInfo] = []
    for r in raw_faces:
        scaled_row = r.copy()
        scaled_row[:14] = scaled_row[:14] / scale
        out.append(_assess_face_row(bgr, scaled_row))
    return out


def _pick_document_portrait(faces: list[DetectedFaceInfo]) -> tuple[DetectedFaceInfo, bool]:
    """Select the primary document portrait by quality & size (skipping faint ghost photos)."""
    if len(faces) == 1:
        return faces[0], False
    real_candidates = [f for f in faces if f.tonal_range >= 65.0] or faces
    max_area = max(f.bbox[2] * f.bbox[3] for f in real_candidates)
    best = max(
        real_candidates,
        key=lambda f: (min(1.0, f.tonal_range / 150.0) * 0.5 + min(1.0, f.sharpness / 300.0) * 0.25 + (f.bbox[2] * f.bbox[3] / max(1, max_area)) * 0.25),
    )
    multiple_real = len([f for f in faces if f.tonal_range >= 65.0 and f.sharpness >= 40.0]) > 1
    return best, multiple_real


def _encode_thumb_data_url(bgr: np.ndarray, bbox: list[int]) -> str | None:
    x, y, w, h = bbox
    crop = bgr[max(0, y):y + h, max(0, x):x + w]
    if crop.size == 0:
        return None
    scale = 128.0 / max(crop.shape[:2])
    small = cv2.resize(crop, (max(1, int(crop.shape[1] * scale)), max(1, int(crop.shape[0] * scale))))
    ok, buf = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 85])
    return ("data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode("ascii")) if ok else None


def run_face_verification(
    doc_bgr: np.ndarray,
    comparison_bgr: np.ndarray | None = None,
    *,
    include_portrait_thumb: bool = True,
) -> dict[str, Any]:
    """Detect document portrait and optionally run 1:1 SFace comparison (in-memory only)."""
    started = time.perf_counter()
    integrity = verify_face_models_integrity()
    if not integrity["available"]:
        return {
            "module": "face_verification",
            "status": "completed",
            "execution_status": integrity["status"],
            "model_name": MODEL_DISPLAY_NAME,
            "attempted": comparison_bgr is not None,
            "document_face_found": False,
            "document_face_count": 0,
            "comparison_face_found": False,
            "comparison_face_count": 0,
            "similarity": None,
            "reference_match_threshold": MATCH_REFERENCE_THRESHOLD,
            "reference_mismatch_threshold": MISMATCH_REFERENCE_THRESHOLD,
            "quality_warnings": [],
            "portrait_preview_data_url": None,
            "persisted_biometrics": False,
            "processing_ms": int((time.perf_counter() - started) * 1000),
            "explanation": f"Face verification halted: {integrity['reason']}",
            "disclaimer": "Cosine similarity is not a calibrated probability of identity.",
        }

    doc_faces = detect_faces_yunet(doc_bgr)
    if not doc_faces:
        return {
            "module": "face_verification",
            "status": "completed",
            "execution_status": "NO_DOCUMENT_FACE",
            "model_name": MODEL_DISPLAY_NAME,
            "attempted": comparison_bgr is not None,
            "document_face_found": False,
            "document_face_count": 0,
            "comparison_face_found": False,
            "comparison_face_count": 0,
            "similarity": None,
            "reference_match_threshold": MATCH_REFERENCE_THRESHOLD,
            "reference_mismatch_threshold": MISMATCH_REFERENCE_THRESHOLD,
            "quality_warnings": ["No portrait face was detected on the document image."],
            "portrait_preview_data_url": None,
            "persisted_biometrics": False,
            "processing_ms": int((time.perf_counter() - started) * 1000),
            "explanation": "YuNet could not locate a human face portrait on the document.",
            "disclaimer": "Cosine similarity is not a calibrated probability of identity.",
        }

    doc_portrait, multi_doc_real = _pick_document_portrait(doc_faces)
    portrait_thumb = _encode_thumb_data_url(doc_bgr, doc_portrait.bbox) if include_portrait_thumb else None
    doc_quality_info = {
        "bbox": doc_portrait.bbox,
        "detection_score": doc_portrait.score,
        "sharpness": doc_portrait.sharpness,
        "tonal_range": doc_portrait.tonal_range,
        "brightness": doc_portrait.brightness,
        "quality_ok": doc_portrait.quality_ok,
    }

    if comparison_bgr is None:
        warnings = list(doc_portrait.quality_warnings)
        if multi_doc_real:
            warnings.append(f"Multiple high-contrast faces ({len(doc_faces)}) detected on document; primary portrait selected by quality/size.")
        return {
            "module": "face_verification",
            "status": "completed",
            "execution_status": "NOT_RUN",
            "model_name": MODEL_DISPLAY_NAME,
            "attempted": False,
            "document_face_found": True,
            "document_face_count": len(doc_faces),
            "document_face_quality": doc_quality_info,
            "comparison_face_found": False,
            "comparison_face_count": 0,
            "similarity": None,
            "reference_match_threshold": MATCH_REFERENCE_THRESHOLD,
            "reference_mismatch_threshold": MISMATCH_REFERENCE_THRESHOLD,
            "quality_warnings": warnings,
            "portrait_preview_data_url": portrait_thumb,
            "persisted_biometrics": False,
            "processing_ms": int((time.perf_counter() - started) * 1000),
            "explanation": (
                f"Located {len(doc_faces)} face candidate(s) on the document. "
                "No comparison photo was supplied, so 1:1 facial similarity did not run."
            ),
            "disclaimer": "Cosine similarity is not a calibrated probability of identity.",
        }

    comp_faces = detect_faces_yunet(comparison_bgr)
    if not comp_faces:
        return {
            "module": "face_verification",
            "status": "completed",
            "execution_status": "NO_COMPARISON_FACE",
            "model_name": MODEL_DISPLAY_NAME,
            "attempted": True,
            "document_face_found": True,
            "document_face_count": len(doc_faces),
            "document_face_quality": doc_quality_info,
            "comparison_face_found": False,
            "comparison_face_count": 0,
            "similarity": None,
            "reference_match_threshold": MATCH_REFERENCE_THRESHOLD,
            "reference_mismatch_threshold": MISMATCH_REFERENCE_THRESHOLD,
            "quality_warnings": ["No face detected in the comparison photograph."],
            "portrait_preview_data_url": portrait_thumb,
            "persisted_biometrics": False,
            "processing_ms": int((time.perf_counter() - started) * 1000),
            "explanation": "YuNet detected no face in the comparison photo; comparison could not proceed.",
            "disclaimer": "Cosine similarity is not a calibrated probability of identity.",
        }

    if len(comp_faces) > 1:
        return {
            "module": "face_verification",
            "status": "completed",
            "execution_status": "MULTIPLE_COMPARISON_FACES",
            "model_name": MODEL_DISPLAY_NAME,
            "attempted": True,
            "document_face_found": True,
            "document_face_count": len(doc_faces),
            "document_face_quality": doc_quality_info,
            "comparison_face_found": True,
            "comparison_face_count": len(comp_faces),
            "similarity": None,
            "reference_match_threshold": MATCH_REFERENCE_THRESHOLD,
            "reference_mismatch_threshold": MISMATCH_REFERENCE_THRESHOLD,
            "quality_warnings": [f"Detected {len(comp_faces)} faces in the comparison photo; expected exactly 1 person."],
            "portrait_preview_data_url": portrait_thumb,
            "persisted_biometrics": False,
            "processing_ms": int((time.perf_counter() - started) * 1000),
            "explanation": (
                f"Comparison photograph contains {len(comp_faces)} faces. "
                "Marked INCONCLUSIVE to avoid matching the wrong individual."
            ),
            "disclaimer": "Cosine similarity is not a calibrated probability of identity.",
        }

    comp_face = comp_faces[0]
    combined_warnings = list(doc_portrait.quality_warnings) + [f"Comparison photo: {w}" for w in comp_face.quality_warnings]
    if multi_doc_real:
        combined_warnings.append(f"Multiple high-contrast faces ({len(doc_faces)}) detected on document.")

    # Align and extract 128-D SFace embeddings in memory only
    recognizer = _get_sface_recognizer()
    aligned_doc = recognizer.alignCrop(doc_bgr, doc_portrait.row)
    aligned_comp = recognizer.alignCrop(comparison_bgr, comp_face.row)
    feat_doc = recognizer.feature(aligned_doc)
    feat_comp = recognizer.feature(aligned_comp)
    similarity = round(float(recognizer.match(feat_doc, feat_comp, cv2.FaceRecognizerSF_FR_COSINE)), 4)

    comp_quality_info = {
        "bbox": comp_face.bbox,
        "detection_score": comp_face.score,
        "sharpness": comp_face.sharpness,
        "tonal_range": comp_face.tonal_range,
        "brightness": comp_face.brightness,
        "quality_ok": comp_face.quality_ok,
    }

    if not doc_portrait.quality_ok or not comp_face.quality_ok:
        exec_status = "INCONCLUSIVE"
        explanation = (
            f"Measured SFace cosine similarity is {similarity:.4f}, but face image quality warnings prevent reliable interpretation."
        )
    elif similarity >= MATCH_REFERENCE_THRESHOLD:
        exec_status = "MATCH_CANDIDATE"
        explanation = (
            f"Measured SFace cosine similarity is {similarity:.4f} (>= reference band {MATCH_REFERENCE_THRESHOLD:.2f}). "
            "Indicates high facial similarity between document portrait and comparison image."
        )
    elif similarity < MISMATCH_REFERENCE_THRESHOLD:
        exec_status = "MISMATCH_CANDIDATE"
        explanation = (
            f"Measured SFace cosine similarity is {similarity:.4f} (< reference band {MISMATCH_REFERENCE_THRESHOLD:.2f}). "
            "Indicates low facial similarity; requires manual identity review."
        )
    else:
        exec_status = "INCONCLUSIVE"
        explanation = (
            f"Measured SFace cosine similarity is {similarity:.4f} (between {MISMATCH_REFERENCE_THRESHOLD:.2f} and {MATCH_REFERENCE_THRESHOLD:.2f}). "
            "Falls in the uncertain band and requires human comparison."
        )

    return {
        "module": "face_verification",
        "status": "completed",
        "execution_status": exec_status,
        "model_name": MODEL_DISPLAY_NAME,
        "attempted": True,
        "document_face_found": True,
        "document_face_count": len(doc_faces),
        "document_face_quality": doc_quality_info,
        "comparison_face_found": True,
        "comparison_face_count": 1,
        "comparison_face_quality": comp_quality_info,
        "similarity": similarity,
        "reference_match_threshold": MATCH_REFERENCE_THRESHOLD,
        "reference_mismatch_threshold": MISMATCH_REFERENCE_THRESHOLD,
        "quality_warnings": combined_warnings,
        "portrait_preview_data_url": portrait_thumb,
        "persisted_biometrics": False,
        "processing_ms": int((time.perf_counter() - started) * 1000),
        "explanation": explanation,
        "disclaimer": (
            "Cosine similarity is an embedding distance metric, NOT a calibrated probability of identity "
            "and NOT an automated decision."
        ),
    }


def verify_face() -> dict[str, Any]:
    """Backwards-compatible helper when no image pair was passed."""
    return {
        "module": "face_verification",
        "status": "completed",
        "execution_status": "NOT_RUN",
        "model_name": MODEL_DISPLAY_NAME,
        "attempted": False,
        "persisted_biometrics": False,
        "explanation": "No comparison image provided.",
        "disclaimer": "Cosine similarity is not a calibrated probability of identity.",
    }
