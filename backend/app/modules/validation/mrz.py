"""Clean-room ICAO Doc 9303 MRZ parser and check-digit validator (Part 3 & Part 4)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any

_WEIGHTS = (7, 3, 1)


def _char_value(ch: str) -> int:
    if ch == "<":
        return 0
    if "0" <= ch <= "9":
        return ord(ch) - ord("0")
    if "A" <= ch <= "Z":
        return ord(ch) - ord("A") + 10
    raise ValueError(f"Invalid MRZ character: {ch!r}")


def compute_icao_check_digit(data: str) -> int:
    """ICAO Doc 9303 Part 3 Section 4.9 check digit (weights 7, 3, 1 mod 10)."""
    total = 0
    for idx, ch in enumerate(data):
        total += _char_value(ch) * _WEIGHTS[idx % 3]
    return total % 10


def _verify_field(name: str, data: str, printed_check: str) -> dict[str, Any]:
    if printed_check == "<" and not data.strip("<"):
        return {
            "name": name,
            "value": data.replace("<", ""),
            "printed_check_digit": "<",
            "computed_check_digit": 0,
            "valid": True,
            "note": "Empty optional field with filler '<'.",
        }
    if not printed_check.isdigit():
        return {
            "name": name,
            "value": data.replace("<", ""),
            "printed_check_digit": printed_check,
            "computed_check_digit": None,
            "valid": False,
            "note": "Check digit is not a numeric digit (possible OCR error or tampering).",
        }
    try:
        computed = compute_icao_check_digit(data)
        expected = int(printed_check)
        return {
            "name": name,
            "value": data.replace("<", ""),
            "printed_check_digit": expected,
            "computed_check_digit": computed,
            "valid": computed == expected,
            "note": None,
        }
    except ValueError as exc:
        return {
            "name": name,
            "value": data.replace("<", ""),
            "printed_check_digit": printed_check,
            "computed_check_digit": None,
            "valid": False,
            "note": str(exc),
        }


def _yymmdd_to_iso(raw: str, *, is_expiry: bool) -> tuple[str | None, bool]:
    """Convert YYMMDD MRZ date to ISO yyyy-mm-dd; returns (iso_or_none, impossible_flag)."""
    if len(raw) != 6 or not raw.isdigit():
        return None, False
    yy, mm, dd = int(raw[0:2]), int(raw[2:4]), int(raw[4:6])
    current_yy = date.today().year % 100
    if is_expiry:
        year = 2000 + yy if yy <= current_yy + 40 else 1900 + yy
    else:
        year = 2000 + yy if yy <= current_yy else 1900 + yy
    try:
        return date(year, mm, dd).isoformat(), False
    except ValueError:
        return None, True


def _clean_mrz_line(line: str) -> str:
    return re.sub(r"[^A-Z0-9<]", "", line.upper())


def _parse_names(raw_name_field: str) -> tuple[str | None, str | None]:
    parts = raw_name_field.split("<<", 1)
    surname = parts[0].replace("<", " ").strip() or None
    given = parts[1].replace("<", " ").strip() if len(parts) > 1 else ""
    given_clean = re.sub(r"\s+", " ", given).strip() or None
    return surname, given_clean


@dataclass
class MRZParseOutput:
    detected: bool
    format: str | None = None
    document_code: str | None = None
    issuing_state: str | None = None
    surname: str | None = None
    given_names: str | None = None
    document_number: str | None = None
    nationality: str | None = None
    sex: str | None = None
    date_of_birth: str | None = None
    date_of_expiry: str | None = None
    dob_impossible: bool = False
    expiry_impossible: bool = False
    fields: list[dict[str, Any]] = field(default_factory=list)
    composite_check: dict[str, Any] | None = None
    raw_lines: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "detected": self.detected,
            "format": self.format,
            "document_code": self.document_code,
            "issuing_state": self.issuing_state,
            "surname": self.surname,
            "given_names": self.given_names,
            "document_number": self.document_number,
            "nationality": self.nationality,
            "sex": self.sex,
            "date_of_birth": self.date_of_birth,
            "date_of_expiry": self.date_of_expiry,
            "dob_impossible": self.dob_impossible,
            "expiry_impossible": self.expiry_impossible,
            "fields": self.fields,
            "composite_check": self.composite_check,
            "raw_lines": self.raw_lines,
            "warnings": self.warnings,
        }


def parse_mrz_lines(lines: list[str]) -> MRZParseOutput:
    """Detect and parse TD3 (2x44), MRV-B (2x36), or TD1 (3x30) MRZ blocks."""
    cleaned = [_clean_mrz_line(l) for l in lines if l and _clean_mrz_line(l)]

    # 1. Try 2-line TD3 (44 chars) or MRV-B (36 chars)
    for i in range(len(cleaned) - 1):
        l1, l2 = cleaned[i], cleaned[i + 1]
        if re.match(r"^[PVI][A-Z<][A-Z<]{3}", l1) and "<" in l1 and "<" in l2:
            if len(l2) >= 40:
                l1_pad = (l1 + "<" * 44)[:44]
                l2_pad = (l2 + "<" * 44)[:44]
                return _parse_td3_or_mrva(l1_pad, l2_pad)
            if 34 <= len(l2) <= 38 and l1.startswith("V"):
                l1_pad = (l1 + "<" * 36)[:36]
                l2_pad = (l2 + "<" * 36)[:36]
                return _parse_mrvb(l1_pad, l2_pad)

    # 2. Try 3-line TD1 (30 chars each)
    for i in range(len(cleaned) - 2):
        l1, l2, l3 = cleaned[i], cleaned[i + 1], cleaned[i + 2]
        if (
            re.match(r"^[IAC][A-Z<][A-Z<]{3}", l1)
            and 28 <= len(l1) <= 32
            and 28 <= len(l2) <= 32
            and 28 <= len(l3) <= 32
            and "<" in l3
        ):
            return _parse_td1(
                (l1 + "<" * 30)[:30],
                (l2 + "<" * 30)[:30],
                (l3 + "<" * 30)[:30],
            )

    return MRZParseOutput(detected=False)


def _parse_td3_or_mrva(l1: str, l2: str) -> MRZParseOutput:
    doc_code = l1[0:2].replace("<", "")
    issuing_state = l1[2:5].replace("<", "")
    surname, given = _parse_names(l1[5:44])

    doc_num_raw = l2[0:9]
    doc_num_chk = l2[9]
    nationality = l2[10:13].replace("<", "")
    dob_raw = l2[13:19]
    dob_chk = l2[19]
    sex = l2[20].replace("<", "") or None
    exp_raw = l2[21:27]
    exp_chk = l2[27]
    opt_raw = l2[28:42]
    opt_chk = l2[42]
    comp_chk = l2[43]

    fields = [
        _verify_field("document_number", doc_num_raw, doc_num_chk),
        _verify_field("date_of_birth", dob_raw, dob_chk),
        _verify_field("date_of_expiry", exp_raw, exp_chk),
    ]
    is_visa = doc_code.startswith("V")
    if not is_visa:
        fields.append(_verify_field("optional_data", opt_raw, opt_chk))
        composite_input = l2[0:10] + l2[13:20] + l2[21:43]
        composite = _verify_field("composite", composite_input, comp_chk)
    else:
        composite = None

    dob_iso, dob_bad = _yymmdd_to_iso(dob_raw, is_expiry=False)
    exp_iso, exp_bad = _yymmdd_to_iso(exp_raw, is_expiry=True)

    return MRZParseOutput(
        detected=True,
        format="MRV-A (2x44)" if is_visa else "TD3 (2x44)",
        document_code=doc_code or None,
        issuing_state=issuing_state or None,
        surname=surname,
        given_names=given,
        document_number=doc_num_raw.replace("<", "") or None,
        nationality=nationality or None,
        sex=sex,
        date_of_birth=dob_iso,
        date_of_expiry=exp_iso,
        dob_impossible=dob_bad,
        expiry_impossible=exp_bad,
        fields=fields,
        composite_check=composite,
        raw_lines=[l1, l2],
    )


def _parse_mrvb(l1: str, l2: str) -> MRZParseOutput:
    doc_code = l1[0:2].replace("<", "")
    issuing_state = l1[2:5].replace("<", "")
    surname, given = _parse_names(l1[5:36])

    doc_num_raw, doc_num_chk = l2[0:9], l2[9]
    nationality = l2[10:13].replace("<", "")
    dob_raw, dob_chk = l2[13:19], l2[19]
    sex = l2[20].replace("<", "") or None
    exp_raw, exp_chk = l2[21:27], l2[27]

    dob_iso, dob_bad = _yymmdd_to_iso(dob_raw, is_expiry=False)
    exp_iso, exp_bad = _yymmdd_to_iso(exp_raw, is_expiry=True)

    return MRZParseOutput(
        detected=True,
        format="MRV-B (2x36)",
        document_code=doc_code or None,
        issuing_state=issuing_state or None,
        surname=surname,
        given_names=given,
        document_number=doc_num_raw.replace("<", "") or None,
        nationality=nationality or None,
        sex=sex,
        date_of_birth=dob_iso,
        date_of_expiry=exp_iso,
        dob_impossible=dob_bad,
        expiry_impossible=exp_bad,
        fields=[
            _verify_field("document_number", doc_num_raw, doc_num_chk),
            _verify_field("date_of_birth", dob_raw, dob_chk),
            _verify_field("date_of_expiry", exp_raw, exp_chk),
        ],
        composite_check=None,
        raw_lines=[l1, l2],
    )


def _parse_td1(l1: str, l2: str, l3: str) -> MRZParseOutput:
    doc_code = l1[0:2].replace("<", "")
    issuing_state = l1[2:5].replace("<", "")
    doc_num_raw, doc_num_chk = l1[5:14], l1[14]

    dob_raw, dob_chk = l2[0:6], l2[6]
    sex = l2[7].replace("<", "") or None
    exp_raw, exp_chk = l2[8:14], l2[14]
    nationality = l2[15:18].replace("<", "")
    comp_chk = l2[29]

    surname, given = _parse_names(l3[0:30])
    dob_iso, dob_bad = _yymmdd_to_iso(dob_raw, is_expiry=False)
    exp_iso, exp_bad = _yymmdd_to_iso(exp_raw, is_expiry=True)

    composite_input = l1[5:30] + l2[0:7] + l2[8:15] + l2[18:29]
    return MRZParseOutput(
        detected=True,
        format="TD1 (3x30)",
        document_code=doc_code or None,
        issuing_state=issuing_state or None,
        surname=surname,
        given_names=given,
        document_number=doc_num_raw.replace("<", "") or None,
        nationality=nationality or None,
        sex=sex,
        date_of_birth=dob_iso,
        date_of_expiry=exp_iso,
        dob_impossible=dob_bad,
        expiry_impossible=exp_bad,
        fields=[
            _verify_field("document_number", doc_num_raw, doc_num_chk),
            _verify_field("date_of_birth", dob_raw, dob_chk),
            _verify_field("date_of_expiry", exp_raw, exp_chk),
        ],
        composite_check=_verify_field("composite", composite_input, comp_chk),
        raw_lines=[l1, l2, l3],
    )
