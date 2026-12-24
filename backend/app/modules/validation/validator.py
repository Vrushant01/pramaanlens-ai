"""Clean-room deterministic document validation rules (Phase 2).

Validates structural formats, ICAO Doc 9303 check digits, Verhoeff checksums,
temporal consistency, impossible calendar dates, and OCR vs MRZ consistency.
Format consistency and checksum validation do NOT prove document authenticity.
"""
from __future__ import annotations

import re
from datetime import date, datetime
from difflib import SequenceMatcher
from typing import Any

from app.modules.validation.mrz import MRZParseOutput, parse_mrz_lines

# Verhoeff tables (public mathematical specification used by UIDAI Aadhaar)
_VERHOEFF_D = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
    (1, 2, 3, 4, 0, 6, 7, 8, 9, 5),
    (2, 3, 4, 0, 1, 7, 8, 9, 5, 6),
    (3, 4, 0, 1, 2, 8, 9, 5, 6, 7),
    (4, 0, 1, 2, 3, 9, 5, 6, 7, 8),
    (5, 9, 8, 7, 6, 0, 4, 3, 2, 1),
    (6, 5, 9, 8, 7, 1, 0, 4, 3, 2),
    (7, 6, 5, 9, 8, 2, 1, 0, 4, 3),
    (8, 7, 6, 5, 9, 3, 2, 1, 0, 4),
    (9, 8, 7, 6, 5, 4, 3, 2, 1, 0),
)
_VERHOEFF_P = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
    (1, 5, 7, 6, 2, 8, 3, 0, 9, 4),
    (5, 8, 0, 3, 7, 9, 6, 1, 4, 2),
    (8, 9, 1, 6, 0, 4, 3, 5, 2, 7),
    (9, 4, 5, 3, 1, 2, 6, 8, 7, 0),
    (4, 2, 8, 6, 5, 7, 3, 9, 0, 1),
    (2, 7, 9, 3, 8, 0, 6, 4, 1, 5),
    (7, 0, 4, 6, 9, 1, 3, 2, 5, 8),
)

_PAN_HOLDER_CODES = {"A", "B", "C", "F", "G", "H", "J", "L", "P", "T"}
_INDIAN_STATE_CODES = {
    "AN", "AP", "AR", "AS", "BR", "CG", "CH", "DD", "DL", "DN", "GA", "GJ",
    "HP", "HR", "JH", "JK", "KA", "KL", "LA", "LD", "MH", "ML", "MN", "MP",
    "MZ", "NL", "OD", "OR", "PB", "PY", "RJ", "SK", "TN", "TR", "TS", "UK",
    "UP", "WB",
}


def verhoeff_valid(number_str: str) -> bool:
    digits = [int(ch) for ch in reversed(number_str) if ch.isdigit()]
    if len(digits) < 2:
        return False
    c = 0
    for idx, d in enumerate(digits):
        c = _VERHOEFF_D[c][_VERHOEFF_P[idx % 8][d]]
    return c == 0


def parse_flexible_date(raw: str | None) -> tuple[date | None, bool]:
    return _parse_flexible_date(raw)


def _parse_flexible_date(raw: str | None) -> tuple[date | None, bool]:
    """Parse DD/MM/YYYY or YYYY-MM-DD; returns (date_obj, is_impossible_calendar_date)."""
    if not raw:
        return None, False
    s = raw.strip()
    m_dmy = re.fullmatch(r"(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4})", s)
    if m_dmy:
        d, mo, y = int(m_dmy.group(1)), int(m_dmy.group(2)), int(m_dmy.group(3))
        try:
            return date(y, mo, d), False
        except ValueError:
            return None, True
    m_ymd = re.fullmatch(r"(\d{4})[/\-.](\d{1,2})[/\-.](\d{1,2})", s)
    if m_ymd:
        y, mo, d = int(m_ymd.group(1)), int(m_ymd.group(2)), int(m_ymd.group(3))
        try:
            return date(y, mo, d), False
        except ValueError:
            return None, True
    return None, False


def _finding(
    rule_name: str,
    status: str,
    evidence: str,
    severity: str,
    explanation: str,
) -> dict[str, Any]:
    return {
        "rule_name": rule_name,
        "status": status,
        "evidence": evidence,
        "severity": severity,
        "explanation": explanation,
    }


def validate_document_data(
    document_type: str,
    raw_text: str,
    structured_fields: dict[str, Any],
) -> dict[str, Any]:
    """Run deterministic validation rules for the resolved document type."""
    lines = raw_text.splitlines() if raw_text else []
    mrz: MRZParseOutput = parse_mrz_lines(lines)
    findings: list[dict[str, Any]] = []

    if document_type == "unknown":
        findings.append(
            _finding(
                "DOCUMENT_TYPE_SUPPORTED",
                "NOT_APPLICABLE",
                "Resolved type: unknown",
                "warning",
                "Document type could not be identified; format-specific validation rules were skipped.",
            )
        )
        return _summarize_validation(document_type, mrz, findings, overall_override="INCONCLUSIVE")

    # 1. Required fields check
    required_map = {
        "passport": [("name_or_surname", ("name_candidate", "surname", "given_names")), ("document_number", ("passport_number_candidate",))],
        "visa": [("visa_number_or_mrz", ("visa_number", "passport_number_candidate"))],
        "aadhaar": [("name", ("name_candidate",)), ("aadhaar_number", ("aadhaar_candidate",))],
        "pan": [("name", ("name_candidate",)), ("pan_number", ("pan_candidate",))],
        "driving_license": [("name", ("name_candidate",)), ("dl_number", ("driving_license_candidate",))],
        "permit": [("permit_number", ("permit_number",))],
    }
    for req_label, keys in required_map.get(document_type, []):
        present_val = next((structured_fields.get(k) for k in keys if structured_fields.get(k)), None)
        if not present_val and document_type in ("passport", "visa") and mrz.detected:
            if req_label == "name_or_surname" and (mrz.surname or mrz.given_names):
                present_val = f"{mrz.given_names or ''} {mrz.surname or ''}".strip()
            elif req_label in ("document_number", "visa_number_or_mrz") and mrz.document_number:
                present_val = mrz.document_number
        if present_val:
            findings.append(
                _finding(
                    f"REQUIRED_FIELD_{req_label.upper()}",
                    "PASS",
                    f"{req_label}={present_val}",
                    "info",
                    f"Required field '{req_label}' was extracted.",
                )
            )
        else:
            findings.append(
                _finding(
                    f"REQUIRED_FIELD_{req_label.upper()}",
                    "WARN",
                    f"Missing '{req_label}'",
                    "warning",
                    f"Expected field '{req_label}' could not be extracted from OCR.",
                )
            )

    # 2. Passport / Visa MRZ checks (ICAO Doc 9303)
    if document_type == "passport":
        if not mrz.detected:
            if not raw_text.strip():
                findings.append(
                    _finding(
                        "ICAO_9303_MRZ_PRESENT",
                        "WARN",
                        "No OCR text extracted",
                        "warning",
                        "OCR extracted no readable text (blur or low quality); passport MRZ presence could not be evaluated.",
                    )
                )
            else:
                findings.append(
                    _finding(
                        "ICAO_9303_MRZ_PRESENT",
                        "FAIL",
                        "No TD3/TD1 MRZ detected",
                        "critical",
                        "Passport MRZ block was not detected despite readable text; ICAO 9303 check-digit validation failed.",
                    )
                )
        else:
            findings.append(
                _finding(
                    "ICAO_9303_MRZ_PRESENT",
                    "PASS",
                    f"Format={mrz.format}",
                    "info",
                    f"Detected ICAO 9303 MRZ ({mrz.format}).",
                )
            )
            _append_mrz_checks(findings, mrz, structured_fields)
    elif document_type == "visa" and mrz.detected:
        findings.append(
            _finding(
                "ICAO_9303_VISA_MRZ",
                "PASS",
                f"Format={mrz.format}",
                "info",
                f"Detected ICAO 9303 visa MRZ ({mrz.format}).",
            )
        )
        _append_mrz_checks(findings, mrz, structured_fields)

    # 3. Indian identity document format checks
    if document_type == "aadhaar":
        aadhaar_val = structured_fields.get("aadhaar_candidate") or ""
        digits = re.sub(r"\D", "", aadhaar_val)
        if not digits:
            findings.append(
                _finding("AADHAAR_FORMAT", "WARN", "No 12-digit number found", "warning", "Aadhaar number was not extracted.")
            )
        else:
            lead_ok = len(digits) == 12 and digits[0] not in ("0", "1")
            chk_ok = verhoeff_valid(digits) if len(digits) == 12 else False
            findings.append(
                _finding(
                    "AADHAAR_VERHOEFF_CHECKSUM",
                    "PASS" if (lead_ok and chk_ok) else "FAIL",
                    f"digits_len={len(digits)}, leading_digit={digits[0]}, verhoeff={chk_ok}",
                    "info" if (lead_ok and chk_ok) else "critical",
                    (
                        "12-digit Aadhaar number passes leading-digit and Verhoeff checksum rules."
                        if (lead_ok and chk_ok)
                        else "Aadhaar number fails Verhoeff checksum or leading-digit rules (synthetic/invalid/OCR error)."
                    ),
                )
            )

    if document_type == "pan":
        pan_val = (structured_fields.get("pan_candidate") or "").upper()
        if not pan_val:
            findings.append(_finding("PAN_FORMAT", "WARN", "No PAN pattern found", "warning", "PAN number was not extracted."))
        else:
            shape_ok = bool(re.fullmatch(r"[A-Z]{5}\d{4}[A-Z]", pan_val))
            holder_ok = len(pan_val) == 10 and pan_val[3] in _PAN_HOLDER_CODES
            findings.append(
                _finding(
                    "PAN_STRUCTURE_CHECK",
                    "PASS" if (shape_ok and holder_ok) else "FAIL",
                    f"pan={pan_val}, holder_code={pan_val[3] if len(pan_val) >= 4 else '?'}",
                    "info" if (shape_ok and holder_ok) else "critical",
                    (
                        "PAN matches AAAAA9999A structure and valid entity category code."
                        if (shape_ok and holder_ok)
                        else "PAN fails structural format or 4th-character holder code check."
                    ),
                )
            )

    if document_type == "driving_license":
        dl_val = re.sub(r"[^A-Z0-9]", "", (structured_fields.get("driving_license_candidate") or "").upper())
        if not dl_val:
            findings.append(
                _finding("DL_FORMAT_CHECK", "WARN", "No DL number found", "warning", "Driving licence number was not extracted.")
            )
        else:
            state_code = dl_val[:2]
            ok = state_code in _INDIAN_STATE_CODES and len(dl_val) >= 13
            findings.append(
                _finding(
                    "INDIAN_DL_RTO_FORMAT",
                    "PASS" if ok else "FAIL",
                    f"dl={dl_val}, state_code={state_code}",
                    "info" if ok else "critical",
                    (
                        f"Driving licence prefix '{state_code}' matches recognized Indian state/UT RTO codes."
                        if ok
                        else f"Driving licence number '{dl_val}' does not match Indian state-RTO format."
                    ),
                )
            )

    # 4. Date parsing, impossible dates, expiry, and logical date consistency
    _check_dates_and_expiry(findings, document_type, structured_fields, mrz)

    return _summarize_validation(document_type, mrz, findings)


def _append_mrz_checks(
    findings: list[dict[str, Any]],
    mrz: MRZParseOutput,
    structured_fields: dict[str, Any],
) -> None:
    for f in mrz.fields:
        is_opt = f["name"] == "optional_data"
        status = "PASS" if f["valid"] else ("WARN" if is_opt else "FAIL")
        severity = "info" if f["valid"] else ("warning" if is_opt else "critical")
        findings.append(
            _finding(
                f"ICAO_9303_CHECK_{f['name'].upper()}",
                status,
                f"value='{f['value']}', printed={f['printed_check_digit']}, computed={f['computed_check_digit']}",
                severity,
                (
                    f"ICAO 9303 check digit for '{f['name']}' matches."
                    if f["valid"]
                    else f"ICAO 9303 check digit mismatch on '{f['name']}'."
                ),
            )
        )

    if mrz.composite_check is not None:
        comp_ok = bool(mrz.composite_check["valid"])
        findings.append(
            _finding(
                "ICAO_9303_COMPOSITE_CHECK",
                "PASS" if comp_ok else "FAIL",
                f"printed={mrz.composite_check['printed_check_digit']}, computed={mrz.composite_check['computed_check_digit']}",
                "info" if comp_ok else "critical",
                (
                    "ICAO 9303 composite check digit matches."
                    if comp_ok
                    else "ICAO 9303 composite check digit failed."
                ),
            )
        )

    # OCR visual zone vs MRZ consistency
    vis_num = re.sub(r"[^A-Z0-9]", "", (structured_fields.get("passport_number_candidate") or "").upper())
    mrz_num = re.sub(r"[^A-Z0-9]", "", (mrz.document_number or "").upper())
    if vis_num and mrz_num:
        match = vis_num == mrz_num
        findings.append(
            _finding(
                "OCR_VS_MRZ_DOCUMENT_NUMBER",
                "PASS" if match else "FAIL",
                f"visual='{vis_num}', mrz='{mrz_num}'",
                "info" if match else "critical",
                "Printed document number matches MRZ." if match else "Printed document number disagrees with MRZ.",
            )
        )

    vis_dob, _ = _parse_flexible_date(structured_fields.get("dob_candidate"))
    mrz_dob, _ = _parse_flexible_date(mrz.date_of_birth)
    if vis_dob and mrz_dob:
        match = vis_dob == mrz_dob
        findings.append(
            _finding(
                "OCR_VS_MRZ_DATE_OF_BIRTH",
                "PASS" if match else "FAIL",
                f"visual={vis_dob.isoformat()}, mrz={mrz_dob.isoformat()}",
                "info" if match else "critical",
                "Printed date of birth matches MRZ." if match else "Printed date of birth disagrees with MRZ.",
            )
        )

    vis_exp, _ = _parse_flexible_date(structured_fields.get("expiry_date_candidate"))
    mrz_exp, _ = _parse_flexible_date(mrz.date_of_expiry)
    if vis_exp and mrz_exp:
        match = vis_exp == mrz_exp
        findings.append(
            _finding(
                "OCR_VS_MRZ_EXPIRY_DATE",
                "PASS" if match else "FAIL",
                f"visual={vis_exp.isoformat()}, mrz={mrz_exp.isoformat()}",
                "info" if match else "critical",
                "Printed expiry date matches MRZ." if match else "Printed expiry date disagrees with MRZ.",
            )
        )

    vis_name = (structured_fields.get("name_candidate") or "").strip().upper()
    mrz_full = " ".join(filter(None, [mrz.given_names, mrz.surname])).strip().upper()
    if vis_name and mrz_full:
        sim = max(
            SequenceMatcher(None, vis_name, mrz_full).ratio(),
            SequenceMatcher(None, vis_name, (mrz.surname or "").upper()).ratio(),
        )
        ok = sim >= 0.65
        findings.append(
            _finding(
                "OCR_VS_MRZ_HOLDER_NAME",
                "PASS" if ok else "FAIL",
                f"visual='{vis_name}', mrz='{mrz_full}', similarity={sim:.2f}",
                "info" if ok else "critical",
                "Printed holder name aligns with MRZ name." if ok else "Printed holder name differs significantly from MRZ name.",
            )
        )


def _check_dates_and_expiry(
    findings: list[dict[str, Any]],
    document_type: str,
    structured_fields: dict[str, Any],
    mrz: MRZParseOutput,
) -> None:
    today = date.today()

    # Detect any impossible calendar dates in raw candidates or MRZ
    impossible_raw = []
    for raw_d in structured_fields.get("date_candidates", []):
        _, bad = _parse_flexible_date(raw_d)
        if bad:
            impossible_raw.append(raw_d)
    if mrz.detected and mrz.dob_impossible:
        impossible_raw.append("MRZ_DOB")
    if mrz.detected and mrz.expiry_impossible:
        impossible_raw.append("MRZ_EXPIRY")

    if impossible_raw:
        findings.append(
            _finding(
                "CALENDAR_DATE_VALIDITY",
                "FAIL",
                f"impossible_dates={impossible_raw}",
                "critical",
                f"Detected impossible calendar date(s): {', '.join(impossible_raw)}.",
            )
        )

    # Resolve DOB, Issue, Expiry
    dob, _ = _parse_flexible_date(mrz.date_of_birth if mrz.detected and mrz.date_of_birth else structured_fields.get("dob_candidate"))
    issue_d, _ = _parse_flexible_date(structured_fields.get("issue_date_candidate") or structured_fields.get("valid_from"))
    exp_d, _ = _parse_flexible_date(
        mrz.date_of_expiry if mrz.detected and mrz.date_of_expiry else (
            structured_fields.get("expiry_date_candidate") or structured_fields.get("valid_till")
        )
    )

    if exp_d:
        expired = exp_d < today
        findings.append(
            _finding(
                "DOCUMENT_EXPIRY_CHECK",
                "FAIL" if expired else "PASS",
                f"expiry={exp_d.isoformat()}, reference_date={today.isoformat()}",
                "critical" if expired else "info",
                (
                    f"Document expired on {exp_d.isoformat()}."
                    if expired
                    else f"Document expiry date {exp_d.isoformat()} is in the future."
                ),
            )
        )
    elif document_type in ("passport", "visa", "driving_license", "permit"):
        findings.append(
            _finding(
                "DOCUMENT_EXPIRY_CHECK",
                "WARN",
                "No expiry date resolved",
                "warning",
                "Could not extract a valid expiry/validity date for an expirable document type.",
            )
        )

    if issue_d and exp_d:
        order_ok = issue_d <= exp_d
        findings.append(
            _finding(
                "ISSUE_BEFORE_EXPIRY",
                "PASS" if order_ok else "FAIL",
                f"issue={issue_d.isoformat()}, expiry={exp_d.isoformat()}",
                "info" if order_ok else "critical",
                "Issue date precedes expiry date." if order_ok else "Issue date is after expiry date (impossible sequence).",
            )
        )

    if dob:
        age_years = (today - dob).days / 365.25
        plausible = 0 <= age_years <= 120 and (not issue_d or dob <= issue_d)
        findings.append(
            _finding(
                "DOB_PLAUSIBILITY_CHECK",
                "PASS" if plausible else "FAIL",
                f"dob={dob.isoformat()}, implied_age={age_years:.1f}",
                "info" if plausible else "critical",
                "Date of birth implies a plausible holder age." if plausible else "Date of birth is in the future, >120y, or after issue date.",
            )
        )


def _summarize_validation(
    document_type: str,
    mrz: MRZParseOutput,
    findings: list[dict[str, Any]],
    overall_override: str | None = None,
) -> dict[str, Any]:
    passed = sum(1 for f in findings if f["status"] == "PASS")
    failed = sum(1 for f in findings if f["status"] == "FAIL")
    warned = sum(1 for f in findings if f["status"] == "WARN")

    if overall_override:
        overall_status = overall_override
    elif failed > 0:
        overall_status = "FAILED_CHECKS"
    elif warned > 0:
        overall_status = "WARNINGS"
    elif passed > 0:
        overall_status = "CHECKS_PASSED"
    else:
        overall_status = "INCONCLUSIVE"

    return {
        "module": "document_validation",
        "status": "completed",
        "document_type": document_type,
        "overall_status": overall_status,
        "checks_passed": passed,
        "checks_failed": failed,
        "checks_warned": warned,
        "mrz_detected": mrz.detected,
        "mrz": mrz.to_dict() if mrz.detected else None,
        "findings": findings,
        "format_consistency_note": (
            "Format consistency and checksum validation verify structural conformance only "
            "and do NOT prove document authenticity."
        ),
    }
