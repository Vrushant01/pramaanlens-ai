"""Field masking utilities for privacy-preserving registry outputs and PDF reports."""
from __future__ import annotations

import re
from typing import Any


def mask_identifier(value: str | None) -> str:
    """Mask an alphanumeric document number, preserving at most prefix/last 2-4 characters."""
    if not value:
        return "Unavailable"
    clean = re.sub(r"\s+", "", str(value).strip())
    if len(clean) <= 4:
        return "*" * len(clean)
    if clean.isdigit() and len(clean) == 12:
        # 12-digit ID style masking: XXXX-XXXX-9012
        return f"XXXX-XXXX-{clean[-4:]}"
    if len(clean) >= 9 and clean[:5].isalpha():
        # PAN-like masking: ABC****34F -> show first 3 and last 2
        return f"{clean[:3]}{'*' * (len(clean) - 5)}{clean[-2:]}"
    keep_start = min(3, max(1, len(clean) // 4))
    keep_end = 2
    masked_mid = max(2, len(clean) - keep_start - keep_end)
    return f"{clean[:keep_start]}{'*' * masked_mid}{clean[-keep_end:]}"


def mask_person_name(name: str | None) -> str:
    """Mask middle characters of each name token (e.g. AARAV SHARMA -> A***V S****A)."""
    if not name:
        return "Unavailable"
    tokens = str(name).strip().split()
    out: list[str] = []
    for tok in tokens:
        if len(tok) <= 2:
            out.append(tok[0] + "*" * max(0, len(tok) - 1))
        else:
            out.append(f"{tok[0]}{'*' * (len(tok) - 2)}{tok[-1]}")
    return " ".join(out)


def mask_date(value: str | None) -> str:
    """Mask day/month while keeping birth/expiry year visible for review context."""
    if not value:
        return "Unavailable"
    s = str(value).strip()
    m_year = re.search(r"(19|20)\d{2}", s)
    if m_year:
        return f"**/**/{m_year.group(0)}"
    return "****"


def mask_extracted_fields(fields: dict[str, Any] | None) -> dict[str, str]:
    """Return masked presentation strings for sensitive structured OCR/MRZ fields."""
    if not fields:
        return {}
    masked: dict[str, str] = {}
    id_keys = {
        "passport_number_candidate",
        "aadhaar_candidate",
        "pan_candidate",
        "driving_license_candidate",
        "visa_number",
        "permit_number",
        "document_number",
    }
    name_keys = {"name_candidate", "full_name", "surname", "given_names"}
    date_keys = {"dob_candidate", "dob", "date_of_birth"}

    for key, val in fields.items():
        if key in {"field_count", "note", "mrz_candidate_lines", "date_candidates"} or val is None:
            continue
        if key in id_keys:
            masked[key] = mask_identifier(str(val))
        elif key in name_keys:
            masked[key] = mask_person_name(str(val))
        elif key in date_keys:
            masked[key] = mask_date(str(val))
        elif key == "pincode_candidate":
            s = str(val).strip()
            masked[key] = f"{s[:2]}****" if len(s) >= 2 else "****"
        else:
            masked[key] = str(val)
    return masked


def collect_sensitive_values(structured_fields: dict[str, Any] | None) -> list[str]:
    """Collect extracted identity values so inline validation/note explanations can also be scrubbed."""
    if not structured_fields:
        return []
    values: list[str] = []
    for key, raw in structured_fields.items():
        if raw is None or key in ("raw_line_count",):
            continue
        text = str(raw).strip()
        if len(text) >= 4:
            values.append(text)
        if "name" in key.lower() or "holder" in key.lower():
            for token in re.split(r"[\s,;/]+", text):
                if len(token) >= 4:
                    values.append(token)
    return sorted(set(values), key=len, reverse=True)


def redact_inline_identifiers(text: str | None, *, extra_values: list[str] | None = None) -> str:
    """Best-effort mask for IDs, PANs, Aadhaar, DLs, emails, phones, dates, and extracted PII values."""
    if not text:
        return ""
    scrubbed = str(text)
    if extra_values:
        for val in extra_values:
            if len(val) < 4:
                continue
            pat = re.escape(val)
            if val.isalpha() and len(val) < 6:
                scrubbed = re.sub(
                    rf"(?<![A-Za-z0-9]){pat}(?![A-Za-z0-9])",
                    "[REDACTED]",
                    scrubbed,
                    flags=re.IGNORECASE,
                )
            else:
                scrubbed = re.sub(pat, "[REDACTED]", scrubbed, flags=re.IGNORECASE)
    scrubbed = re.sub(
        r"\b(visual|mrz|extracted|expected|name|holder|dob|passport|aadhaar|pan|permit)\s*=\s*'[^']*'",
        r"\1='[REDACTED]'",
        scrubbed,
        flags=re.IGNORECASE,
    )
    scrubbed = re.sub(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}", "[REDACTED_EMAIL]", scrubbed)
    scrubbed = re.sub(r"(?<!\w)(?:\+?\d[\d\s\-]{8,14}\d)", "[REDACTED_PHONE]", scrubbed)
    scrubbed = re.sub(r"\b([2-9]\d{3}\s?\d{4}\s?\d{4})\b", lambda m: mask_identifier(m.group(1)), scrubbed)
    scrubbed = re.sub(r"\b([A-Z]{5}\d{4}[A-Z])\b", lambda m: mask_identifier(m.group(1)), scrubbed)
    scrubbed = re.sub(r"\b([A-Z]{2}[-\s]?\d{2}[-\s]?(?:19|20)\d{2}\d{7})\b", lambda m: mask_identifier(m.group(1)), scrubbed)
    scrubbed = re.sub(r"\b([A-Z]{1,4}[-/]?\d{5,}[A-Z0-9\-]*)\b", lambda m: mask_identifier(m.group(1)), scrubbed)
    scrubbed = re.sub(r"[A-Z0-9<]{9,}", "[REDACTED_TOKEN]", scrubbed)
    scrubbed = re.sub(r"\b((?:19|20)\d{2}-\d{2}-\d{2})\b", lambda m: mask_date(m.group(1)), scrubbed)
    scrubbed = re.sub(r"\b(\d{1,2}[/\-.]\d{1,2}[/\-.](?:19|20)\d{2})\b", lambda m: mask_date(m.group(1)), scrubbed)
    return scrubbed
