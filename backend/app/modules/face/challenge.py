"""Experimental Webcam Randomized Movement Challenge (Phase 3).

Provides a short-lived randomized challenge token and evaluates baseline vs
challenge webcam frames using YuNet facial landmarks + SFace consistency.
Explicitly labeled experimental/preliminary — NOT certified anti-spoofing.
"""
from __future__ import annotations

import secrets
import threading
import time
from typing import Any

import cv2
import numpy as np

from app.modules.face.verifier import (
    MODEL_DISPLAY_NAME,
    _get_sface_recognizer,
    detect_faces_yunet,
    verify_face_models_integrity,
)

CHALLENGE_PROMPTS = {
    "TURN_HEAD_LEFT": "Turn your head slightly to the LEFT while staying in frame.",
    "TURN_HEAD_RIGHT": "Turn your head slightly to the RIGHT while staying in frame.",
    "MOVE_CLOSER": "Move slightly CLOSER to the camera.",
}

_challenge_lock = threading.Lock()
_active_challenges: dict[str, dict[str, Any]] = {}


def create_challenge(timeout_seconds: int = 20) -> dict[str, Any]:
    """Create a short-lived randomized movement challenge."""
    now = time.time()
    challenge_id = f"CHL-{secrets.token_hex(6).upper()}"
    prompt_code = secrets.choice(list(CHALLENGE_PROMPTS.keys()))
    expires_at = now + max(5, min(60, timeout_seconds))

    record = {
        "challenge_id": challenge_id,
        "prompt_code": prompt_code,
        "instruction": CHALLENGE_PROMPTS[prompt_code],
        "created_at": now,
        "expires_at": expires_at,
        "timeout_seconds": timeout_seconds,
    }
    with _challenge_lock:
        # Prune expired entries
        expired = [k for k, v in _active_challenges.items() if v["expires_at"] + 60 < now]
        for k in expired:
            _active_challenges.pop(k, None)
        _active_challenges[challenge_id] = record
    return record


def evaluate_challenge_frames(
    challenge_id: str,
    baseline_bgr: np.ndarray | None,
    challenge_bgr: np.ndarray | None,
    *,
    cancelled: bool = False,
) -> dict[str, Any]:
    """Evaluate baseline vs challenge webcam frames transiently in-memory."""
    if cancelled:
        with _challenge_lock:
            _active_challenges.pop(challenge_id, None)
        return {
            "challenge_id": challenge_id,
            "experimental": True,
            "status": "CANCELLED",
            "instruction": None,
            "explanation": "Operator cancelled the webcam movement challenge.",
            "disclaimer": "Experimental live-capture aid only; not certified anti-spoofing.",
        }

    with _challenge_lock:
        rec = _active_challenges.pop(challenge_id, None)

    if rec is None:
        return {
            "challenge_id": challenge_id,
            "experimental": True,
            "status": "INVALID_OR_EXPIRED",
            "explanation": "Challenge token is unknown or already consumed.",
            "disclaimer": "Experimental live-capture aid only; not certified anti-spoofing.",
        }

    if time.time() > rec["expires_at"]:
        return {
            "challenge_id": challenge_id,
            "experimental": True,
            "status": "TIMEOUT",
            "prompt_code": rec["prompt_code"],
            "instruction": rec["instruction"],
            "explanation": f"Challenge timed out after {rec['timeout_seconds']}s before completion.",
            "disclaimer": "Experimental live-capture aid only; not certified anti-spoofing.",
        }

    if baseline_bgr is None or challenge_bgr is None:
        return {
            "challenge_id": challenge_id,
            "experimental": True,
            "status": "INCOMPLETE",
            "prompt_code": rec["prompt_code"],
            "explanation": "Both baseline and challenge webcam frames are required.",
            "disclaimer": "Experimental live-capture aid only; not certified anti-spoofing.",
        }

    integrity = verify_face_models_integrity()
    if not integrity["available"]:
        return {
            "challenge_id": challenge_id,
            "experimental": True,
            "status": "MODEL_UNAVAILABLE",
            "explanation": integrity["reason"],
            "disclaimer": "Experimental live-capture aid only; not certified anti-spoofing.",
        }

    base_faces = detect_faces_yunet(baseline_bgr)
    chal_faces = detect_faces_yunet(challenge_bgr)
    if len(base_faces) != 1 or len(chal_faces) != 1:
        return {
            "challenge_id": challenge_id,
            "experimental": True,
            "status": "CHALLENGE_INCONCLUSIVE",
            "prompt_code": rec["prompt_code"],
            "explanation": f"Expected exactly 1 face in both frames (baseline={len(base_faces)}, challenge={len(chal_faces)}).",
            "disclaimer": "Experimental live-capture aid only; not certified anti-spoofing.",
        }

    b_row, c_row = base_faces[0].row, chal_faces[0].row

    # Check same-person continuity across the two frames
    recog = _get_sface_recognizer()
    sim = float(
        recog.match(
            recog.feature(recog.alignCrop(baseline_bgr, b_row)),
            recog.feature(recog.alignCrop(challenge_bgr, c_row)),
            cv2.FaceRecognizerSF_FR_COSINE,
        )
    )

    # YuNet landmarks: [4,5]=right_eye, [6,7]=left_eye, [8,9]=nose_tip
    def _nose_ratio(row: np.ndarray) -> float:
        eye_mid_x = 0.5 * (float(row[4]) + float(row[6]))
        eye_span = max(8.0, abs(float(row[6]) - float(row[4])))
        return (float(row[8]) - eye_mid_x) / eye_span

    base_ratio = _nose_ratio(b_row)
    chal_ratio = _nose_ratio(c_row)
    delta_ratio = chal_ratio - base_ratio
    scale_ratio = float(c_row[2]) / max(8.0, float(b_row[2]))

    prompt = rec["prompt_code"]
    moved = False
    if prompt == "TURN_HEAD_LEFT":
        moved = abs(delta_ratio) >= 0.14  # accounts for mirrored/non-mirrored webcam orientation
    elif prompt == "TURN_HEAD_RIGHT":
        moved = abs(delta_ratio) >= 0.14
    elif prompt == "MOVE_CLOSER":
        moved = scale_ratio >= 1.15

    if sim < 0.40:
        status = "CHALLENGE_INCONCLUSIVE"
        explanation = f"Face continuity across frames was low (SFace similarity {sim:.3f})."
    elif moved:
        status = "PRELIMINARY_CHALLENGE_COMPLETED"
        explanation = (
            f"Observed expected movement for '{prompt}' (landmark shift={delta_ratio:+.3f}, "
            f"scale={scale_ratio:.2f}x, continuity={sim:.3f})."
        )
    else:
        status = "CHALLENGE_INCONCLUSIVE"
        explanation = (
            f"Insufficient movement observed for '{prompt}' (landmark shift={delta_ratio:+.3f}, "
            f"scale={scale_ratio:.2f}x)."
        )

    return {
        "challenge_id": challenge_id,
        "experimental": True,
        "model_name": MODEL_DISPLAY_NAME,
        "status": status,
        "prompt_code": prompt,
        "instruction": rec["instruction"],
        "landmark_shift": round(delta_ratio, 4),
        "scale_ratio": round(scale_ratio, 3),
        "frame_continuity_similarity": round(sim, 4),
        "explanation": explanation,
        "disclaimer": (
            "Preliminary experimental movement evidence only. Does NOT certify liveness, "
            "deepfake resistance, or presentation-attack security."
        ),
    }
