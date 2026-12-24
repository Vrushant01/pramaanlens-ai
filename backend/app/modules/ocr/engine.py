"""RapidOCR (ONNX Runtime) extraction module for Phase 1."""
from __future__ import annotations

import logging
import os
import threading
import time
from typing import Any

import cv2
import numpy as np

from app.models.schemas import OCRReport, OCRTextBlock
from app.modules.ocr.extractor import extract_structured_fields

logger = logging.getLogger(__name__)

_engine_lock = threading.Lock()
_ocr_instance: Any = None


def _get_ocr_engine():
    global _ocr_instance
    with _engine_lock:
        if _ocr_instance is None:
            from rapidocr_onnxruntime import RapidOCR

            single_thread = (
                os.getenv("OMP_NUM_THREADS", "").strip() == "1"
                or os.getenv("PRAMAAN_SINGLE_THREAD_INFERENCE", "0").strip() in ("1", "true", "yes")
            )
            if single_thread:
                _ocr_instance = RapidOCR(intra_op_num_threads=1, inter_op_num_threads=1)
            else:
                _ocr_instance = RapidOCR()
        return _ocr_instance


def ocr_engine_status() -> dict[str, Any]:
    try:
        import onnxruntime
        import rapidocr_onnxruntime  # noqa: F401

        return {
            "engine": "rapidocr-onnxruntime",
            "available": True,
            "onnxruntime_version": onnxruntime.__version__,
        }
    except Exception as exc:
        return {
            "engine": "rapidocr-onnxruntime",
            "available": False,
            "error": str(exc),
        }


def _enhance_contrast_in_memory(bgr_image: np.ndarray) -> np.ndarray:
    """In-memory CLAHE contrast enhancement for low-contrast scans (original bytes untouched)."""
    lab = cv2.cvtColor(bgr_image, cv2.COLOR_BGR2LAB)
    l_chan, a_chan, b_chan = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    enhanced_l = clahe.apply(l_chan)
    return cv2.cvtColor(cv2.merge((enhanced_l, a_chan, b_chan)), cv2.COLOR_LAB2BGR)


def _parse_rapidocr_output(raw_result: list | None) -> tuple[list[OCRTextBlock], list[str], float]:
    if not raw_result:
        return [], [], 0.0
    blocks: list[OCRTextBlock] = []
    lines: list[str] = []
    scores: list[float] = []
    for entry in raw_result:
        if not entry or len(entry) < 3:
            continue
        box, text, score = entry[0], str(entry[1]).strip(), float(entry[2])
        if not text:
            continue
        clean_box = [[round(float(pt[0]), 1), round(float(pt[1]), 1)] for pt in box] if box else []
        blocks.append(OCRTextBlock(text=text, confidence=round(score, 4), bbox=clean_box))
        lines.append(text)
        scores.append(score)
    mean_conf = round(sum(scores) / len(scores), 4) if scores else 0.0
    return blocks, lines, mean_conf


def run_ocr_extraction(bgr_image: np.ndarray) -> OCRReport:
    """Run RapidOCR on the decoded image array and extract structured candidate fields."""
    started = time.perf_counter()
    try:
        ocr = _get_ocr_engine()
        with _engine_lock:
            primary_raw, _ = ocr(bgr_image)
        blocks, lines, mean_conf = _parse_rapidocr_output(primary_raw)

        used_enhanced = False
        if not blocks or mean_conf < 0.55:
            enhanced = _enhance_contrast_in_memory(bgr_image)
            with _engine_lock:
                enh_raw, _ = ocr(enhanced)
            enh_blocks, enh_lines, enh_conf = _parse_rapidocr_output(enh_raw)
            if enh_blocks and (
                len(enh_blocks) > len(blocks)
                or (len(enh_blocks) == len(blocks) and enh_conf > mean_conf)
                or enh_conf > mean_conf + 0.05
            ):
                blocks, lines, mean_conf = enh_blocks, enh_lines, enh_conf
                used_enhanced = True

        elapsed_ms = int((time.perf_counter() - started) * 1000)
        raw_text = "\n".join(lines)
        structured = extract_structured_fields(raw_text, lines)

        if not lines:
            ocr_status = "NO_TEXT_DETECTED"
            note = "No readable text was detected in the image (may be blank, non-document, or severely degraded)."
        elif len(lines) < 2 or mean_conf < 0.55:
            ocr_status = "LOW_TEXT"
            note = "Limited or low-confidence text extracted; verify image sharpness and framing."
        else:
            ocr_status = "SUCCESS"
            note = "Extracted using in-memory CLAHE contrast fallback." if used_enhanced else None

        return OCRReport(
            engine_name="rapidocr-onnxruntime",
            ocr_status=ocr_status,
            raw_text=raw_text,
            mean_confidence=mean_conf,
            line_count=len(lines),
            blocks=blocks,
            structured_fields=structured,
            processing_ms=elapsed_ms,
            note=note,
        )
    except Exception as exc:
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        logger.exception("OCR engine failure")
        return OCRReport(
            engine_name="rapidocr-onnxruntime",
            ocr_status="ENGINE_ERROR",
            raw_text="",
            mean_confidence=0.0,
            line_count=0,
            blocks=[],
            structured_fields={"field_count": 0},
            processing_ms=elapsed_ms,
            note=f"OCR engine error: {exc}",
        )
