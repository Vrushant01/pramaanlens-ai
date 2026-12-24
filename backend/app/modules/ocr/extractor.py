"""Structured field extraction for Passport, Aadhaar, PAN, DL, Visa, and Permit (Phase 2)."""
from __future__ import annotations

import re
from typing import Any

_DATE_RE = re.compile(r"\b(\d{1,2}[/\-.]\d{1,2}[/\-.]\d{4}|\d{4}[/\-.]\d{1,2}[/\-.]\d{1,2})\b")
_PAN_RE = re.compile(r"\b([A-Z]{5}\d{4}[A-Z])\b")
_AADHAAR_RE = re.compile(r"\b([2-9]\d{3}\s?\d{4}\s?\d{4})\b")
_PASSPORT_NO_RE = re.compile(r"\b([A-Z]\d{7})\b")
_DL_RE = re.compile(r"\b([A-Z]{2}[-\s]?\d{2}[-\s]?(?:19|20)\d{2}\d{7})\b")
_PINCODE_RE = re.compile(r"(?<!\d)([1-9]\d{5})(?!\d)")
_NAME_LABEL_RE = re.compile(
    r"(?:^|\b)(?:Name|Given\s*Names?|Surname|Holder|Issued\s*To)\s*[:\-]\s*([A-Za-z][A-Za-z .'-]{1,50})",
    re.IGNORECASE,
)
_NAME_STOP_WORDS = frozenset({
    "NAME",
    "FULL NAME",
    "HOLDER",
    "HOLDER NAME",
    "CARDHOLDER",
    "FATHER",
    "SURNAME",
    "GIVEN NAME",
    "GIVEN NAMES",
})


def _find_mrz_candidates(lines: list[str]) -> list[str]:
    candidates: list[str] = []
    for line in lines:
        compact = re.sub(r"[^A-Z0-9<]", "", line.upper())
        if "<" in compact and len(compact) >= 28:
            candidates.append(compact)
    return candidates


def _extract_after_label(lines: list[str], label_pattern: str, value_pattern: str = r"([A-Za-z0-9/\-., ]{2,48})") -> str | None:
    regex = re.compile(rf"(?:{label_pattern})\s*[:\-]?\s*{value_pattern}", re.IGNORECASE)
    for line in lines:
        if m := regex.search(line):
            val = m.group(1).strip(" :-")
            if val:
                return val
    return None


def extract_structured_fields(raw_text: str, lines: list[str]) -> dict[str, Any]:
    """
    Extract structured candidate fields from OCR output across supported document types.

    NOTE: Extracted fields are unverified OCR candidates only. Presence of a
    pattern does NOT verify document authenticity.
    """
    if not raw_text.strip():
        return {"field_count": 0, "note": "No OCR text available for structured extraction."}

    upper = raw_text.upper()
    fields: dict[str, Any] = {}

    mrz_lines = _find_mrz_candidates(lines)
    if mrz_lines:
        fields["mrz_candidate_lines"] = mrz_lines

    if m := _PAN_RE.search(upper):
        fields["pan_candidate"] = m.group(1)

    if m := _AADHAAR_RE.search(upper):
        fields["aadhaar_candidate"] = m.group(1)

    if m := _PASSPORT_NO_RE.search(upper):
        fields["passport_number_candidate"] = m.group(1)

    if m := _DL_RE.search(upper):
        fields["driving_license_candidate"] = m.group(1)

    # Labeled date extraction (DOB, Issue, Expiry, Valid From/Till)
    date_pat = r"(\d{1,2}[/\-.]\d{1,2}[/\-.]\d{4}|\d{4}[/\-.]\d{1,2}[/\-.]\d{1,2})"
    if dob := _extract_after_label(lines, r"Date\s*of\s*Birth|DOB", date_pat):
        fields["dob_candidate"] = dob
    if doi := _extract_after_label(lines, r"Date\s*of\s*Issue|Issue\s*Date|DOI", date_pat):
        fields["issue_date_candidate"] = doi
    if doe := _extract_after_label(lines, r"Date\s*of\s*Expiry|Expiry\s*Date|Valid\s*(?:Till|Until|Upto)|DOE", date_pat):
        fields["expiry_date_candidate"] = doe
    if vfrom := _extract_after_label(lines, r"Valid\s*From", date_pat):
        fields["valid_from"] = vfrom
    if vtill := _extract_after_label(lines, r"Valid\s*(?:Till|Upto|To)", date_pat):
        fields["valid_till"] = vtill

    dates = _DATE_RE.findall(raw_text)
    if dates:
        fields["date_candidates"] = list(dict.fromkeys(dates))[:8]

    # Visa & Permit fields
    if visa_no := _extract_after_label(lines, r"Visa\s*(?:No|Number|#)", r"([A-Z0-9\-]{5,20})"):
        fields["visa_number"] = visa_no.upper()
    if visa_type := _extract_after_label(lines, r"Visa\s*Type|Category", r"([A-Za-z0-9 \-]{2,32})"):
        fields["visa_type"] = visa_type
    if entries := _extract_after_label(lines, r"No\.?\s*of\s*Entries|Entries", r"([A-Za-z0-9]{1,16})"):
        fields["entries"] = entries
    if stay := _extract_after_label(lines, r"Duration\s*of\s*Stay|Stay\s*Duration", r"([A-Za-z0-9 ]{2,24})"):
        fields["stay_duration"] = stay

    if permit_no := _extract_after_label(lines, r"Permit\s*(?:No|Number|#)", r"([A-Z0-9\-/]{4,24})"):
        fields["permit_number"] = permit_no.upper()
    if permit_type := _extract_after_label(lines, r"Permit\s*Type", r"([A-Za-z0-9 \-]{2,32})"):
        fields["permit_type"] = permit_type
    if nat := _extract_after_label(lines, r"Nationality|Country\s*Code", r"([A-Za-z]{2,20})"):
        fields["nationality_candidate"] = nat.upper()

    # Pincode outside long IDs and MRZ lines
    text_for_pin = _AADHAAR_RE.sub(" ", raw_text)
    text_for_pin = _DL_RE.sub(" ", text_for_pin)
    for line in text_for_pin.splitlines():
        if "<" in line:
            continue
        if m := _PINCODE_RE.search(line):
            fields["pincode_candidate"] = m.group(1)
            break

    # Holder name candidate (prefer Given Names + Surname when both appear, else first Name label)
    surname = _extract_after_label(lines, r"Surname", r"([A-Za-z][A-Za-z .'-]{1,35})")
    given = _extract_after_label(lines, r"Given\s*Names?", r"([A-Za-z][A-Za-z .'-]{1,35})")
    if surname or given:
        fields["name_candidate"] = " ".join(filter(None, [given, surname]))
    else:
        for line in lines:
            if m := _NAME_LABEL_RE.search(line):
                candidate = m.group(1).strip()
                if len(candidate) >= 3 and candidate.upper() not in _NAME_STOP_WORDS:
                    fields["name_candidate"] = candidate
                    break

    if re.search(r"\bFEMALE\b", upper):
        fields["gender_candidate"] = "Female"
    elif re.search(r"\bMALE\b", upper):
        fields["gender_candidate"] = "Male"

    fields["field_count"] = sum(
        1 for k in fields if k not in {"field_count", "note"}
    )
    return fields
