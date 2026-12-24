"""Image quality assessment and raw metadata extraction (non-destructive)."""
from __future__ import annotations

import io
from typing import Any

import cv2
import numpy as np
from PIL import Image
from PIL.ExifTags import TAGS

from app.models.schemas import DocumentMetadataReport, ImageQualityReport


def decode_image_bgr(raw_bytes: bytes) -> np.ndarray:
    """Decode raw image bytes into an OpenCV BGR array without modifying the source bytes."""
    arr = np.frombuffer(raw_bytes, dtype=np.uint8)
    bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if bgr is None or bgr.size == 0:
        raise ValueError("OpenCV could not decode the uploaded image bytes.")
    return bgr


def extract_document_metadata(raw_bytes: bytes) -> DocumentMetadataReport:
    """Inspect image format and EXIF metadata directly from the original uploaded bytes."""
    with Image.open(io.BytesIO(raw_bytes), formats=("JPEG", "PNG")) as img:
        image_format = (img.format or "UNKNOWN").upper()
        color_mode = img.mode
        exif_raw = img.getexif()

    if not exif_raw:
        return DocumentMetadataReport(
            image_format=image_format,
            color_mode=color_mode,
            exif_present=False,
            exif_summary={},
        )

    interesting_keys = {
        "Make",
        "Model",
        "Software",
        "DateTime",
        "DateTimeOriginal",
        "DateTimeDigitized",
        "Orientation",
    }
    summary: dict[str, Any] = {}
    for tag_id, value in exif_raw.items():
        name = str(TAGS.get(tag_id, tag_id))
        if name in interesting_keys:
            summary[name] = str(value)[:200]

    return DocumentMetadataReport(
        image_format=image_format,
        color_mode=color_mode,
        exif_present=True,
        exif_summary=summary,
    )


def assess_image_quality(bgr_image: np.ndarray) -> ImageQualityReport:
    """Measure resolution, blur (Laplacian variance), brightness, and contrast."""
    height, width = bgr_image.shape[:2]
    gray = cv2.cvtColor(bgr_image, cv2.COLOR_BGR2GRAY)

    laplacian_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    mean_brightness = float(np.mean(gray))
    contrast_stddev = float(np.std(gray))
    megapixels = round((width * height) / 1_000_000.0, 3)
    aspect_ratio = round(width / max(1, height), 3)

    warnings: list[str] = []
    if min(width, height) < 400:
        warnings.append("Low resolution: shortest side is under 400 px; OCR accuracy may degrade.")
    if laplacian_var < 60.0:
        warnings.append("Image appears blurry or soft (low Laplacian variance).")
    if mean_brightness < 45.0:
        warnings.append("Image is very dark; lighting enhancement recommended.")
    elif mean_brightness > 235.0:
        warnings.append("Image is overexposed / washed out.")
    if contrast_stddev < 22.0:
        warnings.append("Low contrast between text and background.")

    if len(warnings) >= 2 or laplacian_var < 35.0 or min(width, height) < 250:
        rating = "poor"
    elif warnings:
        rating = "fair"
    else:
        rating = "good"

    return ImageQualityReport(
        width=width,
        height=height,
        megapixels=megapixels,
        aspect_ratio=aspect_ratio,
        laplacian_blur_variance=round(laplacian_var, 2),
        mean_brightness=round(mean_brightness, 2),
        contrast_stddev=round(contrast_stddev, 2),
        quality_rating=rating,
        warnings=warnings,
    )
