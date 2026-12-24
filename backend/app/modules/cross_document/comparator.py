"""Cross-Document Identity Consistency Checker (Phase 5).

Compares extracted identity fields strictly between two operator-selected
screening sessions within a demonstration case. Never performs bulk face
searches or biometric watchlist matching.
"""
from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import Any

from app.modules.reports.masking import mask_date, mask_identifier, mask_person_name
from app.modules.validation.validator import parse_flexible_date


def _norm_name(name: str | None) -> str:
    if not name:
        return ""
    cleaned = re.sub(r"[^A-Z ]", " ", str(name).upper())
    return " ".join(sorted(tok for tok in cleaned.split() if len(tok) > 1))


def _extract_identity_profile(session: dict[str, Any]) -> dict[str, Any]:
    ocr = session.get("ocr") or {}
    fields = ocr.get("structured_fields") or {}
    val = session.get("validation") or {}
    mrz = val.get("mrz") or {}
    cls = session.get("classification") or {}

    name = fields.get("name_candidate")
    if not name and mrz:
        joined = " ".join(p for p in [mrz.get("given_names") or "", mrz.get("surname") or ""] if p).strip()
        if joined:
            name = joined

    dob_raw = fields.get("dob_candidate") or mrz.get("dob_iso")
    dob_dt, dob_bad = parse_flexible_date(dob_raw)
    dob_iso = dob_dt.isoformat() if (dob_dt and not dob_bad) else None

    nationality = fields.get("nationality_candidate") or mrz.get("nationality")
    if nationality:
        nationality = str(nationality).upper().strip()

    gender = fields.get("gender_candidate") or mrz.get("sex")
    if gender:
        g_up = str(gender).upper().strip()
        gender = "Male" if g_up in ("M", "MALE") else ("Female" if g_up in ("F", "FEMALE") else str(gender))

    doc_num = (
        fields.get("passport_number_candidate")
        or fields.get("aadhaar_candidate")
        or fields.get("pan_candidate")
        or fields.get("driving_license_candidate")
        or fields.get("visa_number")
        or fields.get("permit_number")
        or mrz.get("document_number")
    )

    return {
        "session_id": session["id"],
        "document_type": cls.get("final_type") or session.get("doc_category_hint", "unknown"),
        "full_name": name,
        "date_of_birth": dob_iso,
        "nationality": nationality,
        "gender": gender,
        "masked_identifier": mask_identifier(doc_num) if doc_num else None,
        "issuing_country": mrz.get("issuing_country"),
    }


def compare_two_documents(session_a: dict[str, Any], session_b: dict[str, Any]) -> dict[str, Any]:
    """Compare identity attributes across two explicitly selected screening sessions."""
    prof_a = _extract_identity_profile(session_a)
    prof_b = _extract_identity_profile(session_b)

    checks: list[dict[str, Any]] = []

    # 1. Full Name
    if prof_a["full_name"] and prof_b["full_name"]:
        na, nb = _norm_name(prof_a["full_name"]), _norm_name(prof_b["full_name"])
        sim = round(SequenceMatcher(None, na, nb).ratio(), 3)
        matched = na == nb or sim >= 0.85
        checks.append({
            "field": "Full Name",
            "doc_a_value": mask_person_name(prof_a["full_name"]),
            "doc_b_value": mask_person_name(prof_b["full_name"]),
            "status": "MATCH" if matched else "INCONSISTENT",
            "detail": f"Normalized token similarity: {sim:.2f}",
        })
    else:
        checks.append({
            "field": "Full Name",
            "doc_a_value": mask_person_name(prof_a["full_name"]) if prof_a["full_name"] else "Unavailable",
            "doc_b_value": mask_person_name(prof_b["full_name"]) if prof_b["full_name"] else "Unavailable",
            "status": "UNAVAILABLE",
            "detail": "Holder name was not extracted from both documents.",
        })

    # 2. Date of Birth
    if prof_a["date_of_birth"] and prof_b["date_of_birth"]:
        matched = prof_a["date_of_birth"] == prof_b["date_of_birth"]
        checks.append({
            "field": "Date of Birth",
            "doc_a_value": mask_date(prof_a["date_of_birth"]),
            "doc_b_value": mask_date(prof_b["date_of_birth"]),
            "status": "MATCH" if matched else "INCONSISTENT",
            "detail": "Calendar dates match exactly." if matched else "Extracted dates of birth disagree across documents.",
        })
    else:
        checks.append({
            "field": "Date of Birth",
            "doc_a_value": mask_date(prof_a["date_of_birth"]) if prof_a["date_of_birth"] else "Unavailable",
            "doc_b_value": mask_date(prof_b["date_of_birth"]) if prof_b["date_of_birth"] else "Unavailable",
            "status": "UNAVAILABLE",
            "detail": "Date of birth unavailable on one or both documents.",
        })

    # 3. Nationality
    if prof_a["nationality"] and prof_b["nationality"]:
        matched = prof_a["nationality"][:3] == prof_b["nationality"][:3]
        checks.append({
            "field": "Nationality",
            "doc_a_value": prof_a["nationality"],
            "doc_b_value": prof_b["nationality"],
            "status": "MATCH" if matched else "INCONSISTENT",
            "detail": "Nationality code matches." if matched else "Nationality codes differ between documents.",
        })
    else:
        checks.append({
            "field": "Nationality",
            "doc_a_value": prof_a["nationality"] or "Unavailable",
            "doc_b_value": prof_b["nationality"] or "Unavailable",
            "status": "UNAVAILABLE",
            "detail": "Nationality applies primarily to passports/visas or was not extracted.",
        })

    # 4. Gender
    if prof_a["gender"] and prof_b["gender"]:
        matched = prof_a["gender"].lower() == prof_b["gender"].lower()
        checks.append({
            "field": "Gender",
            "doc_a_value": prof_a["gender"],
            "doc_b_value": prof_b["gender"],
            "status": "MATCH" if matched else "INCONSISTENT",
            "detail": "Gender attributes agree." if matched else "Gender attributes disagree.",
        })
    else:
        checks.append({
            "field": "Gender",
            "doc_a_value": prof_a["gender"] or "Unavailable",
            "doc_b_value": prof_b["gender"] or "Unavailable",
            "status": "UNAVAILABLE",
            "detail": "Gender field unavailable on one or both documents.",
        })

    inconsistent = [c["field"] for c in checks if c["status"] == "INCONSISTENT"]
    matched_fields = [c["field"] for c in checks if c["status"] == "MATCH"]
    unavailable_fields = [c["field"] for c in checks if c["status"] == "UNAVAILABLE"]

    if inconsistent:
        overall = "INCONSISTENT"
        summary = f"Inconsistent identity attributes detected across selected pair: {', '.join(inconsistent)}."
    elif matched_fields:
        overall = "CONSISTENT"
        summary = f"{len(matched_fields)} comparable attribute(s) matched with zero conflicts ({len(unavailable_fields)} unavailable)."
    else:
        overall = "INSUFFICIENT_DATA"
        summary = "Insufficient extracted identity fields to perform cross-document comparison."

    return {
        "session_a": {
            "id": prof_a["session_id"],
            "document_type": prof_a["document_type"],
            "masked_identifier": prof_a["masked_identifier"],
        },
        "session_b": {
            "id": prof_b["session_id"],
            "document_type": prof_b["document_type"],
            "masked_identifier": prof_b["masked_identifier"],
        },
        "overall_status": overall,
        "matched_count": len(matched_fields),
        "inconsistent_count": len(inconsistent),
        "unavailable_count": len(unavailable_fields),
        "comparisons": checks,
        "summary": summary,
        "note": (
            "Explicit 1:1 document comparison only. Masked values shown; minor OCR punctuation/order "
            "differences are normalized, and unavailable fields never count as matches."
        ),
    }
