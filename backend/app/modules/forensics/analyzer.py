"""Original Phase 2 Image Forensics Module.

Operates on preserved original uploaded bytes without altering the evidence file.
Accounts for compression, scanning artifacts, and poor image quality; emits
INCONCLUSIVE or NOT_APPLICABLE when evidence is insufficient and never claims
confirmed forgery from heuristics alone.
"""
from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image

from app.config import get_settings
from app.modules.forensics.qr_stamp import analyze_stamp_region_preliminary
from app.storage.evidence_store import save_heatmap_bytes

_EDITOR_SIGNATURES = (
    "photoshop",
    "gimp",
    "canva",
    "pixelmator",
    "affinity",
    "lightroom",
    "snapseed",
    "picsart",
    "paint.net",
    "facetune",
    "remove.bg",
)


def _compute_jpeg_ela(raw_bytes: bytes, quality: int = 90) -> tuple[np.ndarray, float, float]:
    """Recompress JPEG in-memory and return (diff_map_float32, mean_error, max_error)."""
    with Image.open(io.BytesIO(raw_bytes)) as orig_img:
        orig_rgb = orig_img.convert("RGB")
        buf = io.BytesIO()
        orig_rgb.save(buf, format="JPEG", quality=quality)
        buf.seek(0)
        with Image.open(buf) as recomp_img:
            recomp_rgb = recomp_img.convert("RGB")
            orig_arr = np.asarray(orig_rgb, dtype=np.float32)
            recomp_arr = np.asarray(recomp_rgb, dtype=np.float32)

    h = min(orig_arr.shape[0], recomp_arr.shape[0])
    w = min(orig_arr.shape[1], recomp_arr.shape[1])
    diff = np.abs(orig_arr[:h, :w] - recomp_arr[:h, :w]).mean(axis=2)
    return diff, round(float(diff.mean()), 3), round(float(diff.max()) if diff.size else 0.0, 2)


def _compute_noise_residual(gray: np.ndarray) -> np.ndarray:
    blurred = cv2.GaussianBlur(gray.astype(np.float32), (5, 5), 0)
    return np.abs(gray.astype(np.float32) - blurred)


def _save_heatmap(session_id: str, scalar_map: np.ndarray, title_kind: str) -> str:
    """Save colorized derived heatmap separately under managed forensics storage."""
    norm = scalar_map - float(scalar_map.min())
    p99 = float(np.percentile(norm, 99.5)) if norm.size else 0.0
    scale = p99 if p99 > 1e-6 else float(norm.max())
    if scale > 1e-6:
        scaled = np.clip((norm / scale) * 255.0, 0, 255).astype(np.uint8)
    else:
        scaled = np.zeros(norm.shape, dtype=np.uint8)

    colored = cv2.applyColorMap(scaled, cv2.COLORMAP_INFERNO)
    h, w = colored.shape[:2]
    if max(h, w) > 960:
        f = 960.0 / max(h, w)
        colored = cv2.resize(colored, (max(1, int(w * f)), max(1, int(h * f))), interpolation=cv2.INTER_AREA)

    ok, encoded = cv2.imencode(".png", colored)
    if not ok:
        raise RuntimeError("Failed to encode forensic heatmap PNG.")
    return save_heatmap_bytes(session_id, title_kind, encoded.tobytes())


def _localize_ela_regions(diff: np.ndarray, mean_err: float) -> list[dict[str, Any]]:
    h, w = diff.shape[:2]
    img_area = max(1, h * w)
    thresh = max(mean_err * 3.5, 16.0)
    mask = (diff > thresh).astype(np.uint8) * 255
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (7, 7))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)

    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    regions: list[dict[str, Any]] = []
    for cnt in contours:
        x, y, bw, bh = cv2.boundingRect(cnt)
        area = bw * bh
        if bw < 16 or bh < 16 or area < img_area * 0.0025:
            continue
        patch = diff[y:y + bh, x:x + bw]
        regions.append(
            {
                "bbox": [int(x), int(y), int(bw), int(bh)],
                "area_ratio": round(area / img_area, 4),
                "mean_error": round(float(patch.mean()), 2),
                "source": "ela_hotspot",
                "reason": "Localized region with elevated JPEG recompression error compared to image baseline.",
            }
        )
    regions.sort(key=lambda r: r["mean_error"] * r["area_ratio"], reverse=True)
    return regions[:8]


def _inspect_metadata_anomalies(
    raw_bytes: bytes,
    image_format: str,
    exif_present: bool,
    exif_summary: dict[str, Any],
) -> dict[str, Any]:
    flags: list[str] = []
    editor_matches: list[str] = []

    software = str(exif_summary.get("Software") or "").strip()
    if software:
        low = software.lower()
        for sig in _EDITOR_SIGNATURES:
            if sig in low:
                editor_matches.append(software)
                flags.append(f"EXIF Software tag identifies image editor '{software}'.")
                break

    dt_orig = exif_summary.get("DateTimeOriginal")
    dt_mod = exif_summary.get("DateTime")
    if dt_orig and dt_mod and str(dt_orig) != str(dt_mod):
        flags.append(f"EXIF DateTime ({dt_mod}) differs from DateTimeOriginal ({dt_orig}).")

    # Inspect PNG text chunks when format is PNG
    if image_format == "PNG":
        try:
            with Image.open(io.BytesIO(raw_bytes)) as img:
                for k, v in (img.info or {}).items():
                    if isinstance(v, str):
                        low_v = v.lower()
                        for sig in _EDITOR_SIGNATURES:
                            if sig in low_v:
                                editor_matches.append(f"{k}:{v[:80]}")
                                flags.append(f"PNG metadata chunk '{k}' references editing software.")
                                break
        except Exception:
            pass

    if editor_matches:
        status = "ANOMALY"
        note = "Image metadata contains editing-software signatures (corroborating indicator, not standalone proof)."
    elif flags:
        status = "ANOMALY"
        note = "Timestamp inconsistency detected in image metadata."
    elif not exif_present:
        status = "INCONCLUSIVE"
        note = "No EXIF metadata present (common in scans, screenshots, and web exports)."
    else:
        status = "PASS"
        note = "No known image-editor signatures or timestamp conflicts found in metadata."

    return {
        "status": status,
        "editor_signatures": editor_matches,
        "flags": flags,
        "note": note,
    }


def _detect_copy_move(gray: np.ndarray, quality_rating: str) -> dict[str, Any]:
    if quality_rating == "poor" or min(gray.shape[:2]) < 240:
        return {
            "status": "INCONCLUSIVE",
            "match_count": 0,
            "regions": [],
            "note": "Image resolution or quality is too low for reliable ORB copy-move clustering.",
        }

    h, w = gray.shape[:2]
    scale = 1.0
    work = gray
    if max(h, w) > 1000:
        scale = 1000.0 / max(h, w)
        work = cv2.resize(gray, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)

    orb = cv2.ORB_create(nfeatures=8000, fastThreshold=10)
    keypoints, descriptors = orb.detectAndCompute(work, None)
    if descriptors is None or len(keypoints) < 12:
        return {
            "status": "INCONCLUSIVE",
            "match_count": 0,
            "regions": [],
            "note": "Insufficient distinct keypoints for copy-move analysis.",
        }

    bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=False)
    matches = bf.knnMatch(descriptors, descriptors, k=3)

    clusters: dict[tuple[int, int], list[tuple[int, int]]] = {}
    seen: set[tuple[int, int]] = set()
    for grp in matches:
        for m in grp[1:]:
            if m.distance >= 32:
                continue
            a, b = m.queryIdx, m.trainIdx
            if a == b:
                continue
            (x1, y1), (x2, y2) = keypoints[a].pt, keypoints[b].pt
            if (y2, x2) < (y1, x1):
                a, b = b, a
                (x1, y1), (x2, y2) = (x2, y2), (x1, y1)
            if (a, b) in seen:
                continue
            seen.add((a, b))
            dx, dy = x2 - x1, y2 - y1
            if float(np.hypot(dx, dy)) <= 20.0:
                continue
            # Ignore horizontally or vertically aligned repeating form characters/labels
            if (abs(dy) < 5.0 and abs(dx) < 220.0) or (abs(dx) < 5.0 and abs(dy) < 220.0):
                continue
            key = (int(round(dx / 6.0)), int(round(dy / 6.0)))
            clusters.setdefault(key, []).append((a, b))

    threshold = 35
    h_full, w_full = gray.shape[:2]
    max_raw_count = 0
    for pairs in sorted(clusters.values(), key=len, reverse=True):
        count = len(pairs)
        max_raw_count = max(max_raw_count, count)
        if count < threshold:
            break
        src_pts = np.array([keypoints[a].pt for a, _ in pairs]) / scale
        dst_pts = np.array([keypoints[b].pt for _, b in pairs]) / scale
        x_min = max(0, int(src_pts[:, 0].min()))
        y_min = max(0, int(src_pts[:, 1].min()))
        x_max = min(w_full, int(src_pts[:, 0].max()))
        y_max = min(h_full, int(src_pts[:, 1].max()))
        bw, bh = x_max - x_min, y_max - y_min
        if bw < 20 or bh < 20:
            continue
        dx_full = int(round(float(np.median(dst_pts[:, 0] - src_pts[:, 0]))))
        dy_full = int(round(float(np.median(dst_pts[:, 1] - src_pts[:, 1]))))
        tx0, ty0 = x_min + dx_full, y_min + dy_full
        if tx0 < 0 or ty0 < 0 or tx0 + bw > w_full or ty0 + bh > h_full:
            continue
        patch_a = gray[y_min:y_max, x_min:x_max].astype(np.float32)
        patch_b = gray[ty0:ty0 + bh, tx0:tx0 + bw].astype(np.float32)
        if float(patch_a.std()) < 8.0 or float(patch_b.std()) < 8.0:
            continue
        ncc = float(cv2.matchTemplate(patch_a, patch_b, cv2.TM_CCOEFF_NORMED)[0, 0])
        if ncc >= 0.88:
            return {
                "status": "ANOMALY",
                "match_count": count,
                "patch_correlation": round(ncc, 4),
                "regions": [
                    {
                        "bbox": [x_min, y_min, bw, bh],
                        "source": "copy_move_cluster",
                        "reason": (
                            f"{count} self-similar ORB keypoint pairs share a uniform displacement "
                            f"(region pixel correlation {ncc:.2f})."
                        ),
                    }
                ],
                "note": f"Detected {count} displacement-clustered keypoint pairs with region correlation {ncc:.2f} (threshold {threshold}).",
            }
    return {
        "status": "PASS",
        "match_count": max_raw_count,
        "regions": [],
        "note": f"No verified cloned pixel patch found (max keypoint cluster {max_raw_count}, below alarm or region correlation criteria).",
    }


def _analyze_portrait_consistency(
    gray: np.ndarray,
    noise_map: np.ndarray,
    ela_map: np.ndarray | None,
    quality_rating: str,
) -> dict[str, Any]:
    cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
    detector = cv2.CascadeClassifier(cascade_path)
    faces = detector.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(48, 48))

    if len(faces) == 0:
        return {
            "status": "NOT_APPLICABLE",
            "face_detected": False,
            "note": "No portrait face region detected via Haar cascade for localized comparison.",
        }

    # Pick largest candidate face
    x, y, w, h = max((tuple(int(v) for v in f) for f in faces), key=lambda b: b[2] * b[3])
    mask = np.zeros(gray.shape[:2], dtype=bool)
    mask[y:y + h, x:x + w] = True

    in_noise = float(noise_map[mask].std())
    out_noise = float(noise_map[~mask].std()) if np.any(~mask) else in_noise
    noise_ratio = round(in_noise / max(0.5, out_noise), 3)

    ela_ratio = None
    in_ela = None
    out_ela = None
    if ela_map is not None:
        in_ela = round(float(ela_map[mask].mean()), 2)
        out_ela = round(float(ela_map[~mask].mean()) if np.any(~mask) else in_ela, 2)
        ela_ratio = round(in_ela / max(0.8, out_ela), 3)

    if quality_rating == "poor":
        status = "INCONCLUSIVE"
        note = "Image quality is poor; portrait vs background consistency cannot be reliably assessed."
    elif (ela_ratio is not None and ela_ratio >= 2.2 and (in_ela or 0.0) >= 6.0) or noise_ratio >= 2.4 or noise_ratio <= 0.35:
        status = "ANOMALY"
        note = (
            "Portrait ROI differs measurably from surrounding card background in compression/noise statistics; "
            "requires visual inspection for possible photo replacement."
        )
    else:
        status = "PASS"
        note = "Portrait region noise and compression statistics fall within normal bounds relative to card background."

    return {
        "status": status,
        "face_detected": True,
        "portrait_bbox": [x, y, w, h],
        "noise_ratio": noise_ratio,
        "portrait_ela_mean": in_ela,
        "background_ela_mean": out_ela,
        "ela_ratio": ela_ratio,
        "note": note,
    }


def _analyze_text_regions(
    noise_map: np.ndarray,
    ela_map: np.ndarray | None,
    ocr_blocks: list[dict[str, Any]],
    quality_rating: str,
) -> dict[str, Any]:
    if len(ocr_blocks) < 4:
        return {
            "status": "NOT_APPLICABLE",
            "blocks_analyzed": len(ocr_blocks),
            "anomalous_blocks": [],
            "note": "Fewer than 4 OCR text blocks available; peer text-region consistency skipped.",
        }

    h_img, w_img = noise_map.shape[:2]
    stats: list[dict[str, Any]] = []
    for blk in ocr_blocks:
        pts = blk.get("bbox") or []
        if len(pts) < 4:
            continue
        xs = [int(p[0]) for p in pts]
        ys = [int(p[1]) for p in pts]
        x0, y0 = max(0, min(xs)), max(0, min(ys))
        x1, y1 = min(w_img, max(xs)), min(h_img, max(ys))
        if x1 - x0 < 12 or y1 - y0 < 8:
            continue
        n_std = float(noise_map[y0:y1, x0:x1].std())
        e_mean = float(ela_map[y0:y1, x0:x1].mean()) if ela_map is not None else None
        stats.append(
            {
                "text": str(blk.get("text", ""))[:40],
                "bbox": [x0, y0, x1 - x0, y1 - y0],
                "noise_std": round(n_std, 2),
                "ela_mean": round(e_mean, 2) if e_mean is not None else None,
            }
        )

    if len(stats) < 4:
        return {
            "status": "NOT_APPLICABLE",
            "blocks_analyzed": len(stats),
            "anomalous_blocks": [],
            "note": "Insufficient valid text boxes for statistical peer comparison.",
        }

    if quality_rating == "poor":
        return {
            "status": "INCONCLUSIVE",
            "blocks_analyzed": len(stats),
            "anomalous_blocks": [],
            "note": "Image quality is poor; text-region visual consistency is inconclusive.",
        }

    anomalous: list[dict[str, Any]] = []
    if ela_map is not None:
        ela_vals = np.array([s["ela_mean"] for s in stats if s["ela_mean"] is not None], dtype=np.float32)
        med_ela = float(np.median(ela_vals))
        mad_ela = float(np.median(np.abs(ela_vals - med_ela)))
        ela_cutoff = max(med_ela * 2.5, med_ela + max(8.0, 4.5 * mad_ela))
        for s in stats:
            if s["ela_mean"] is not None and s["ela_mean"] > ela_cutoff:
                anomalous.append({**s, "reason": f"Text block ELA {s['ela_mean']} exceeds peer median {med_ela:.2f}."})
    else:
        noise_vals = np.array([s["noise_std"] for s in stats], dtype=np.float32)
        med_n = float(np.median(noise_vals))
        mad_n = float(np.median(np.abs(noise_vals - med_n)))
        noise_cutoff = max(med_n * 2.2, med_n + max(6.0, 4.5 * mad_n))
        for s in stats:
            if s["noise_std"] > noise_cutoff:
                anomalous.append({**s, "reason": f"Text block noise std {s['noise_std']} diverges from peer median {med_n:.2f}."})

    return {
        "status": "ANOMALY" if anomalous else "PASS",
        "blocks_analyzed": len(stats),
        "anomalous_blocks": anomalous[:6],
        "note": (
            f"{len(anomalous)} text region(s) showed elevated visual/compression divergence relative to peer text lines."
            if anomalous
            else "Text blocks exhibit consistent noise/compression characteristics across the document."
        ),
    }


def analyze_document_forensics(
    *,
    session_id: str,
    raw_bytes: bytes,
    bgr_image: np.ndarray,
    image_format: str,
    exif_present: bool,
    exif_summary: dict[str, Any],
    quality_rating: str,
    ocr_blocks: list[dict[str, Any]],
) -> dict[str, Any]:
    """Run non-destructive forensic checks on preserved bytes and derived image arrays."""
    gray = cv2.cvtColor(bgr_image, cv2.COLOR_BGR2GRAY)
    noise_map = _compute_noise_residual(gray)

    ela_map: np.ndarray | None = None
    ela_mean: float | None = None
    ela_max: float | None = None
    ela_regions: list[dict[str, Any]] = []

    if image_format == "JPEG":
        ela_map, ela_mean, ela_max = _compute_jpeg_ela(raw_bytes, quality=90)
        heatmap_path = _save_heatmap(session_id, ela_map, "ela_heatmap")
        heatmap_kind = "ela_jpeg"
        if quality_rating == "poor":
            ela_status = "INCONCLUSIVE"
            ela_note = "JPEG ELA computed, but poor image quality limits tampering interpretation."
        else:
            ela_regions = _localize_ela_regions(ela_map, ela_mean)
            hot_ratio = float((ela_map > max(ela_mean * 3.5, 16.0)).mean())
            if ela_regions and hot_ratio > 0.012 and ela_max > 28.0:
                ela_status = "ANOMALY"
                ela_note = (
                    f"Localized JPEG recompression disparity detected ({len(ela_regions)} region(s), "
                    f"max error {ela_max}); review heatmap for editing or scanning artifacts."
                )
            else:
                ela_status = "PASS"
                ela_note = "JPEG Error Level Analysis shows relatively uniform compression error."
    else:
        heatmap_path = _save_heatmap(session_id, noise_map, "noise_heatmap")
        heatmap_kind = "noise_residual_png"
        ela_status = "NOT_APPLICABLE"
        ela_note = (
            "JPEG Error Level Analysis is not applicable to lossless PNG images; "
            "generated a high-pass noise residual map instead."
        )

    metadata_res = _inspect_metadata_anomalies(raw_bytes, image_format, exif_present, exif_summary)
    copy_move_res = _detect_copy_move(gray, quality_rating)
    portrait_res = _analyze_portrait_consistency(gray, noise_map, ela_map, quality_rating)
    text_res = _analyze_text_regions(noise_map, ela_map, ocr_blocks, quality_rating)
    stamp_res = analyze_stamp_region_preliminary(bgr_image, ela_map, quality_rating)

    suspicious_regions: list[dict[str, Any]] = []
    if ela_status == "ANOMALY":
        suspicious_regions.extend(ela_regions)
    if copy_move_res["status"] == "ANOMALY":
        suspicious_regions.extend(copy_move_res["regions"])
    if portrait_res["status"] == "ANOMALY" and portrait_res.get("portrait_bbox"):
        suspicious_regions.append(
            {
                "bbox": portrait_res["portrait_bbox"],
                "source": "portrait_consistency",
                "reason": portrait_res["note"],
            }
        )
    if text_res["status"] == "ANOMALY":
        for blk in text_res["anomalous_blocks"]:
            suspicious_regions.append(
                {
                    "bbox": blk["bbox"],
                    "source": "text_consistency",
                    "reason": blk["reason"],
                }
            )

    findings = [
        {"check": "JPEG Error Level Analysis", "status": ela_status, "explanation": ela_note},
        {"check": "Image Metadata Inspection", "status": metadata_res["status"], "explanation": metadata_res["note"]},
        {"check": "Copy-Move Keypoint Clustering", "status": copy_move_res["status"], "explanation": copy_move_res["note"]},
        {"check": "Portrait Region Consistency", "status": portrait_res["status"], "explanation": portrait_res["note"]},
        {"check": "Text Region Visual Consistency", "status": text_res["status"], "explanation": text_res["note"]},
        {"check": "Preliminary Stamp Segmentation", "status": stamp_res["status"], "explanation": stamp_res["note"]},
    ]

    signal_breakdown = [
        {
            "signal_id": "ela",
            "check": "JPEG Error Level Analysis",
            "status": ela_status,
            "applicable": ela_status not in ("NOT_APPLICABLE", "INCONCLUSIVE"),
            "localized_region_count": len(ela_regions),
            "confidence_caveat": (
                "Disabled for lossless PNG inputs."
                if image_format != "JPEG"
                else ("Low input quality limits compression residual certainty." if quality_rating == "poor" else "Sensitive to prior re-saving or camera JPEG pipeline.")
            ),
            "metrics": {"ela_mean": ela_mean, "ela_max": ela_max, "heatmap_kind": heatmap_kind},
            "explanation": ela_note,
        },
        {
            "signal_id": "metadata",
            "check": "Image Metadata Inspection",
            "status": metadata_res["status"],
            "applicable": True,
            "localized_region_count": 0,
            "confidence_caveat": "EXIF headers are commonly stripped by browsers, messaging apps, and scanners.",
            "metrics": {"exif_present": exif_present, "anomalies": metadata_res.get("anomalies", [])},
            "explanation": metadata_res["note"],
        },
        {
            "signal_id": "copy_move",
            "check": "Copy-Move Keypoint Clustering",
            "status": copy_move_res["status"],
            "applicable": copy_move_res["status"] not in ("NOT_APPLICABLE", "INCONCLUSIVE"),
            "localized_region_count": len(copy_move_res.get("regions", [])),
            "confidence_caveat": "Requires sufficient resolution and textured corners; repetitive card borders can raise match count.",
            "metrics": {"match_count": copy_move_res.get("match_count", 0)},
            "explanation": copy_move_res["note"],
        },
        {
            "signal_id": "portrait_consistency",
            "check": "Portrait Region Consistency",
            "status": portrait_res["status"],
            "applicable": portrait_res["status"] not in ("NOT_APPLICABLE", "INCONCLUSIVE"),
            "localized_region_count": 1 if portrait_res["status"] == "ANOMALY" else 0,
            "confidence_caveat": "Heuristic relative noise/ELA comparison inside detected portrait box.",
            "metrics": {
                "face_detected": portrait_res.get("face_detected", False),
                "noise_ratio": portrait_res.get("noise_ratio"),
                "ela_ratio": portrait_res.get("ela_ratio"),
            },
            "explanation": portrait_res["note"],
        },
        {
            "signal_id": "text_consistency",
            "check": "Text Region Visual Consistency",
            "status": text_res["status"],
            "applicable": text_res["status"] not in ("NOT_APPLICABLE", "INCONCLUSIVE"),
            "localized_region_count": len(text_res.get("anomalous_blocks", [])),
            "confidence_caveat": "Evaluated across detected OCR bounding boxes; background printing patterns may vary.",
            "metrics": {"blocks_analyzed": text_res.get("blocks_analyzed", 0)},
            "explanation": text_res["note"],
        },
        {
            "signal_id": "stamp_segmentation",
            "check": "Preliminary Stamp Segmentation",
            "status": stamp_res["status"],
            "applicable": stamp_res["status"] != "NOT_APPLICABLE",
            "localized_region_count": len(stamp_res.get("regions", [])),
            "confidence_caveat": "Preliminary HSV color segmentation only; does not validate issuer seal authenticity.",
            "metrics": {},
            "explanation": stamp_res["note"],
        },
    ]

    unavailable_or_inconclusive = [
        {"check": s["check"], "status": s["status"], "reason": s["explanation"]}
        for s in signal_breakdown
        if s["status"] in ("NOT_APPLICABLE", "INCONCLUSIVE")
    ]

    compression_quality_context = {
        "image_format": image_format,
        "quality_rating": quality_rating,
        "ela_applicable": image_format == "JPEG",
        "learned_model_note": (
            "Heuristic signal suite active. Pretrained deep tampering models (e.g., TruFor/CAT-Net) "
            "require PyTorch/heavy weights and are deferred as Future Work."
        ),
        "interpretation_guidance": (
            "PNG inputs use high-pass noise residuals rather than JPEG ELA. Poor image blur or heavy compression "
            "forces affected checks into INCONCLUSIVE to avoid false tampering alarms."
        ),
    }

    statuses = [ela_status, metadata_res["status"], copy_move_res["status"], portrait_res["status"], text_res["status"]]
    if "ANOMALY" in statuses:
        overall_status = "ANOMALIES_DETECTED"
    elif quality_rating == "poor" or all(s in ("INCONCLUSIVE", "NOT_APPLICABLE") for s in statuses):
        overall_status = "INCONCLUSIVE"
    else:
        overall_status = "NO_STRONG_ANOMALIES"

    return {
        "module": "image_forensics",
        "status": "completed",
        "overall_status": overall_status,
        "ela_status": ela_status,
        "ela_mean": ela_mean,
        "ela_max": ela_max,
        "heatmap_kind": heatmap_kind,
        "heatmap_path": heatmap_path,
        "heatmap_url": f"/api/screenings/{session_id}/forensics-heatmap",
        "copy_move": copy_move_res,
        "metadata_anomalies": metadata_res,
        "portrait_consistency": portrait_res,
        "text_consistency": text_res,
        "stamp_analysis": stamp_res,
        "suspicious_regions": suspicious_regions,
        "findings": findings,
        "signal_breakdown": signal_breakdown,
        "unavailable_or_inconclusive": unavailable_or_inconclusive,
        "compression_quality_context": compression_quality_context,
        "disclaimer": (
            "Forensic checks are heuristic indicators sensitive to compression, re-scanning, and image quality. "
            "An anomaly flags regions for human inspection and does NOT confirm forgery."
        ),
    }
