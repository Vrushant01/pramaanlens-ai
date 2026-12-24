"""QR / Barcode decoding and preliminary stamp-region anomaly analysis (Phase 2)."""
from __future__ import annotations

import json
import re
from typing import Any

import cv2
import numpy as np


def _decode_qr_codes(bgr_image: np.ndarray) -> list[dict[str, Any]]:
    """Decode QR payloads using OpenCV's built-in QRCodeDetector (multi + upscale fallback)."""
    detector = cv2.QRCodeDetector()
    decoded_items: list[str] = []

    gray = cv2.cvtColor(bgr_image, cv2.COLOR_BGR2GRAY)
    for variant in (bgr_image, gray):
        try:
            ok, texts, _, _ = detector.detectAndDecodeMulti(variant)
            if ok and texts:
                for t in texts:
                    if t and t.strip() and t.strip() not in decoded_items:
                        decoded_items.append(t.strip())
        except cv2.error:
            pass
        if not decoded_items:
            try:
                text, _, _ = detector.detectAndDecode(variant)
                if text and text.strip() and text.strip() not in decoded_items:
                    decoded_items.append(text.strip())
            except cv2.error:
                pass
        if decoded_items:
            break

    return [{"format": "QR_CODE", "raw_payload": txt, "parsed": _parse_qr_payload(txt)} for txt in decoded_items]


def _decode_barcodes(bgr_image: np.ndarray) -> list[dict[str, Any]]:
    """Decode 1D barcodes using OpenCV BarcodeDetector when available."""
    if not hasattr(cv2, "barcode") or not hasattr(cv2.barcode, "BarcodeDetector"):
        return []
    detector = cv2.barcode.BarcodeDetector()
    items: list[dict[str, Any]] = []
    try:
        ok, decoded_info, decoded_type, _ = detector.detectAndDecodeWithType(bgr_image)
        if ok and decoded_info:
            for val, btype in zip(decoded_info, decoded_type):
                if val and val.strip():
                    items.append({"format": str(btype or "BARCODE"), "raw_payload": val.strip(), "parsed": _parse_qr_payload(val.strip())})
    except cv2.error:
        pass
    return items


def _parse_qr_payload(payload: str) -> dict[str, Any]:
    """Parse JSON or key=value / key:value QR payloads safely."""
    stripped = payload.strip()
    if stripped.startswith("{") and stripped.endswith("}"):
        try:
            obj = json.loads(stripped)
            if isinstance(obj, dict):
                return {str(k).lower(): v for k, v in obj.items()}
        except json.JSONDecodeError:
            pass

    parsed: dict[str, Any] = {}
    for line in re.split(r"[;\n|]+", stripped):
        if ":" in line:
            k, v = line.split(":", 1)
        elif "=" in line:
            k, v = line.split("=", 1)
        else:
            continue
        k_clean = re.sub(r"[^a-z0-9_]", "_", k.strip().lower()).strip("_")
        v_clean = v.strip()
        if k_clean and v_clean:
            parsed[k_clean] = v_clean
    return parsed


def analyze_qr_and_barcodes(
    bgr_image: np.ndarray,
    structured_fields: dict[str, Any],
) -> dict[str, Any]:
    """Decode QR/barcodes and compare decoded fields against OCR extracted fields."""
    codes = _decode_qr_codes(bgr_image) + _decode_barcodes(bgr_image)

    if not codes:
        return {
            "status": "NOT_APPLICABLE",
            "codes_detected": 0,
            "codes": [],
            "comparisons": [],
            "digital_signature_verified": False,
            "note": "No readable QR code or 1D barcode detected in the document image.",
        }

    comparisons: list[dict[str, Any]] = []
    ocr_norm_text = " ".join(
        str(v) for k, v in structured_fields.items() if k != "field_count" and v
    ).upper()
    ocr_compact = re.sub(r"[^A-Z0-9]", "", ocr_norm_text)

    for idx, code in enumerate(codes):
        parsed = code.get("parsed") or {}
        if parsed:
            for key in ("name", "uid", "aadhaar", "pan", "id", "passport", "passport_no", "dob"):
                if key in parsed and parsed[key]:
                    qr_val = str(parsed[key]).strip()
                    qr_compact = re.sub(r"[^A-Z0-9]", "", qr_val.upper())
                    if len(qr_compact) < 3:
                        continue
                    matched = qr_compact in ocr_compact
                    comparisons.append(
                        {
                            "code_index": idx,
                            "field": key,
                            "qr_value": qr_val,
                            "matches_ocr": matched,
                            "status": "MATCH" if matched else "MISMATCH",
                            "explanation": (
                                f"QR field '{key}' ({qr_val}) matches OCR extracted content."
                                if matched
                                else f"QR field '{key}' ({qr_val}) was not matched in OCR extracted fields."
                            ),
                        }
                    )
        else:
            raw_compact = re.sub(r"[^A-Z0-9]", "", code["raw_payload"].upper())
            if len(raw_compact) >= 4:
                matched = raw_compact in ocr_compact
                comparisons.append(
                    {
                        "code_index": idx,
                        "field": "raw_payload",
                        "qr_value": code["raw_payload"][:120],
                        "matches_ocr": matched,
                        "status": "MATCH" if matched else "UNVERIFIED_FORMAT",
                        "explanation": (
                            "Decoded payload matches OCR extracted text."
                            if matched
                            else "Decoded payload does not directly match extracted OCR fields (may be opaque/encoded)."
                        ),
                    }
                )

    has_mismatch = any(c["status"] == "MISMATCH" for c in comparisons)
    return {
        "status": "MISMATCH" if has_mismatch else ("MATCH" if comparisons else "DECODED_ONLY"),
        "codes_detected": len(codes),
        "codes": codes,
        "comparisons": comparisons,
        "digital_signature_verified": False,
        "note": (
            "QR/barcode payload decoded and compared with OCR fields. "
            "Official cryptographic digital signature verification (e.g., UIDAI PKI/RSA) is not implemented in Phase 2."
        ),
    }


def analyze_stamp_region_preliminary(
    bgr_image: np.ndarray,
    ela_diff_map: np.ndarray | None,
    quality_rating: str,
) -> dict[str, Any]:
    """
    Preliminary colored ink stamp segmentation check.

    Honest limitation: Reliable stamp authentication requires known official stamp
    templates or multi-spectral capture. Phase 2 only segments saturated ink contours
    and checks local compression variance when JPEG ELA is available.
    """
    if quality_rating == "poor":
        return {
            "status": "INCONCLUSIVE",
            "candidate_stamps": 0,
            "note": "Image quality is poor; preliminary stamp segmentation is inconclusive.",
            "limitation": "Reliable official seal verification requires template matching (Phase 3+).",
        }

    hsv = cv2.cvtColor(bgr_image, cv2.COLOR_BGR2HSV)
    # Typical red / blue / violet stamp ink ranges with moderate-to-high saturation
    red1 = cv2.inRange(hsv, np.array([0, 75, 50]), np.array([12, 255, 255]))
    red2 = cv2.inRange(hsv, np.array([165, 75, 50]), np.array([180, 255, 255]))
    blue_violet = cv2.inRange(hsv, np.array([95, 75, 50]), np.array([145, 255, 255]))
    mask = cv2.bitwise_or(cv2.bitwise_or(red1, red2), blue_violet)

    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)

    contours, _ = cv2.findContours(mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    h_img, w_img = bgr_image.shape[:2]
    img_area = h_img * w_img

    candidates: list[dict[str, Any]] = []
    for cnt in contours:
        area = cv2.contourArea(cnt)
        if area < max(900.0, img_area * 0.002) or area > img_area * 0.18:
            continue
        x, y, w, h = cv2.boundingRect(cnt)
        aspect = w / max(1, h)
        if not (0.45 <= aspect <= 2.2):
            continue
        local_ela = None
        if ela_diff_map is not None:
            patch = ela_diff_map[y:y + h, x:x + w]
            local_ela = round(float(patch.mean()), 2) if patch.size else None
        candidates.append({"bbox": [int(x), int(y), int(w), int(h)], "area": int(area), "local_ela_mean": local_ela})

    if not candidates:
        return {
            "status": "NOT_APPLICABLE",
            "candidate_stamps": 0,
            "note": "No prominent colored ink stamp region segmented.",
            "limitation": "Preliminary HSV segmentation does not detect faint/black stamps or authenticate genuine seals.",
        }

    return {
        "status": "PRELIMINARY_REGION_FOUND",
        "candidate_stamps": len(candidates),
        "candidates": candidates[:5],
        "note": (
            f"Segmented {len(candidates)} candidate colored ink region(s). "
            "Preliminary heuristic only — cannot determine whether a stamp is official or forged without reference seal templates."
        ),
        "limitation": "Official stamp template & ink-consistency authentication is not implemented in Phase 2.",
    }
