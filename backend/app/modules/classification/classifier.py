"""Heuristic OCR-and-structure document classification (Phase 2).

Distinguishes explicitly between deterministic OCR/layout heuristics and ML
classification (ml_classifier_used = False). Supports manual operator override.
"""
from __future__ import annotations

import re
from typing import Any

SUPPORTED_DOC_TYPES = (
    "passport",
    "visa",
    "aadhaar",
    "pan",
    "driving_license",
    "permit",
    "unknown",
)

_HINT_ALIASES = {
    "national_id": "aadhaar",
    "aadhar": "aadhaar",
    "driving-licence": "driving_license",
    "dl": "driving_license",
}

_RULES: dict[str, list[tuple[re.Pattern[str], int, str]]] = {
    "passport": [
        (re.compile(r"P<[A-Z<]{3}"), 5, "ICAO TD3/TD1 passport MRZ prefix (P<...)"),
        (re.compile(r"\bPASSPORT\b"), 3, "Keyword 'PASSPORT'"),
        (re.compile(r"SURNAME|GIVEN\s*NAMES?"), 1, "Passport visual zone labels"),
        (re.compile(r"REPUBLIC\s*OF\s*INDIA|PLACE\s*OF\s*(?:BIRTH|ISSUE)"), 1, "Passport authority/birthplace wording"),
        (re.compile(r"\b[A-Z]\d{7}\b"), 2, "Passport number pattern [A-Z]#######"),
    ],
    "visa": [
        (re.compile(r"V<[A-Z<]{3}"), 5, "ICAO MRV visa prefix (V<...)"),
        (re.compile(r"\bVISA\b"), 3, "Keyword 'VISA'"),
        (re.compile(r"VISA\s*(?:NO|NUMBER|TYPE)|DURATION\s*OF\s*STAY|NO\.?\s*OF\s*ENTRIES"), 2, "Visa field labels"),
    ],
    "aadhaar": [
        (re.compile(r"AADHAAR|AADHAR|UIDAI"), 4, "Aadhaar / UIDAI wording"),
        (re.compile(r"UNIQUE\s*IDENTIFICATION"), 3, "'Unique Identification' authority wording"),
        (re.compile(r"\b[2-9]\d{3}\s?\d{4}\s?\d{4}\b"), 3, "12-digit Aadhaar-shaped number"),
        (re.compile(r"GOVERNMENT\s*OF\s*INDIA"), 1, "'Government of India' header"),
        (re.compile(r"\bVID\b"), 1, "Virtual ID (VID) marker"),
    ],
    "pan": [
        (re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"), 5, "PAN number format AAAAA9999A"),
        (re.compile(r"INCOME\s*TAX\s*DEPARTMENT|PERMANENT\s*ACCOUNT\s*NUMBER"), 3, "PAN / Income Tax Department wording"),
    ],
    "driving_license": [
        (re.compile(r"DRIVING\s*LICEN[CS]E"), 4, "Keyword 'DRIVING LICENCE/LICENSE'"),
        (re.compile(r"\b[A-Z]{2}[-\s]?\d{2}[-\s]?(?:19|20)\d{2}\d{7}\b"), 4, "Indian DL number pattern"),
        (re.compile(r"\b(MCWG|MCWOG|LMV|HMV|TRANSPORT|VALIDITY|RTO)\b"), 2, "Vehicle class / RTO wording"),
    ],
    "permit": [
        (re.compile(r"\b(?:BORDER|ENTRY|TRANSIT|INNER\s*LINE)\s*(?:PERMIT|PASS)\b"), 4, "Border/entry/transit permit wording"),
        (re.compile(r"\bPERMIT\b"), 3, "Keyword 'PERMIT'"),
        (re.compile(r"PERMIT\s*(?:NO|NUMBER|TYPE)|VALID\s*(?:FROM|TILL|UPTO)"), 2, "Permit validity/number labels"),
    ],
}


def normalize_doc_type(value: str | None) -> str:
    raw = (value or "auto").strip().lower()
    if raw in _HINT_ALIASES:
        return _HINT_ALIASES[raw]
    if raw in SUPPORTED_DOC_TYPES or raw == "auto":
        return raw
    return "unknown"


def classify_document_heuristic(
    raw_text: str,
    doc_category_hint: str = "auto",
) -> dict[str, Any]:
    """Identify document type via OCR keywords and structural patterns (non-ML)."""
    text = (raw_text or "").upper()
    scores: dict[str, int] = {}
    evidence: dict[str, list[str]] = {}

    for doc_type, rules in _RULES.items():
        for pattern, weight, desc in rules:
            if pattern.search(text):
                scores[doc_type] = scores.get(doc_type, 0) + weight
                evidence.setdefault(doc_type, []).append(desc)

    if scores:
        best_type, best_score = max(scores.items(), key=lambda kv: kv[1])
        total_score = sum(scores.values())
        confidence = round(min(0.98, (best_score / max(1, total_score)) * (0.65 + 0.05 * min(best_score, 7))), 3)
        if best_score < 2:
            detected_type = "unknown"
            confidence = round(min(0.35, confidence), 3)
        else:
            detected_type = best_type
    else:
        detected_type = "unknown"
        confidence = 0.0

    normalized_hint = normalize_doc_type(doc_category_hint)
    manual_override = normalized_hint != "auto"
    final_type = normalized_hint if manual_override else detected_type
    source = "manual_override" if manual_override else "heuristic_ocr_structure"

    note = (
        f"Operator manually selected '{final_type}' (heuristic detected '{detected_type}')."
        if manual_override
        else (
            f"Heuristic OCR/structure identified '{detected_type}' using {len(evidence.get(detected_type, []))} marker(s). "
            "No ML image classifier was used."
            if detected_type != "unknown"
            else "Insufficient OCR structural markers to classify document; categorized as 'unknown'."
        )
    )

    return {
        "detected_type": detected_type,
        "final_type": final_type,
        "operator_hint": doc_category_hint,
        "manual_override_applied": manual_override,
        "classification_source": source,
        "ml_classifier_used": False,
        "confidence": confidence,
        "scores": scores,
        "evidence": evidence,
        "note": note,
    }
