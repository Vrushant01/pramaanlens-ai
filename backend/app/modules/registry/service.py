"""Local Synthetic Demonstration Document Registry (Phase 5).

Strictly fictional demonstration records stored locally in SQLite using keyed
HMAC-SHA256 digests and masked identifiers. Not connected to any government,
UIDAI, immigration, or Interpol database. Missing records are never treated
as proof of fraud.
"""
from __future__ import annotations

import hashlib
import hmac
import re
from difflib import SequenceMatcher
from typing import Any

from app.modules.reports.masking import mask_identifier, mask_person_name
from app.modules.validation.validator import parse_flexible_date

_DEMO_REGISTRY_HMAC_KEY = b"VERIDOC_DEMO_SYNTHETIC_REGISTRY_V1_NOT_GOV"


def _compute_verhoeff_demo_uid(prefix11: str = "98765432109") -> str:
    d_tbl = (
        (0,1,2,3,4,5,6,7,8,9),(1,2,3,4,0,6,7,8,9,5),(2,3,4,0,1,7,8,9,5,6),
        (3,4,0,1,2,8,9,5,6,7),(4,0,1,2,3,9,5,6,7,8),(5,9,8,7,6,0,4,3,2,1),
        (6,5,9,8,7,1,0,4,3,2),(7,6,5,9,8,2,1,0,4,3),(8,7,6,5,9,3,2,1,0,4),
        (9,8,7,6,5,4,3,2,1,0),
    )
    p_tbl = (
        (0,1,2,3,4,5,6,7,8,9),(1,5,7,6,2,8,3,0,9,4),(5,8,0,3,7,9,6,1,4,2),
        (8,9,1,6,0,4,3,5,2,7),(9,4,5,3,1,2,6,8,7,0),(4,2,8,6,5,7,3,9,0,1),
        (2,7,9,3,8,0,6,4,1,5),(7,0,4,6,9,1,3,2,5,8),
    )
    inv = (0,4,3,2,1,5,6,7,8,9)
    c = 0
    for i, ch in enumerate(reversed(prefix11)):
        c = d_tbl[c][p_tbl[(i + 1) % 8][int(ch)]]
    return prefix11 + str(inv[c])


DEMO_UID_VALID = _compute_verhoeff_demo_uid("98765432109")


def normalize_doc_identifier(raw: str | None) -> str:
    if not raw:
        return ""
    return re.sub(r"[^A-Z0-9]", "", str(raw).upper())


def compute_keyed_id_hash(doc_type: str, identifier: str) -> str:
    norm_id = normalize_doc_identifier(identifier)
    msg = f"{doc_type.lower()}:{norm_id}".encode("utf-8")
    return hmac.new(_DEMO_REGISTRY_HMAC_KEY, msg, hashlib.sha256).hexdigest()


def _normalize_name(name: str | None) -> str:
    if not name:
        return ""
    cleaned = re.sub(r"[^A-Z ]", " ", str(name).upper())
    return " ".join(sorted(tok for tok in cleaned.split() if len(tok) > 1))


def get_seed_registry_records() -> list[dict[str, str]]:
    """Deterministic fictional registry records (zero real PII)."""
    raw_seeds = [
        {
            "record_id": "SYN-REG-001",
            "document_type": "passport",
            "identifier": "Z9998887",
            "holder_name": "AARAV SHARMA",
            "dob": "1992-05-14",
            "nationality": "IND",
            "expiry_date": "2032-05-14",
            "synthetic_status": "ACTIVE",
            "issuer_label": "VeriDoc Fictional Authority (Demo Only)",
        },
        {
            "record_id": "SYN-REG-002",
            "document_type": "passport",
            "identifier": "A1234567",
            "holder_name": "MEERA PATEL",
            "dob": "1995-08-20",
            "nationality": "IND",
            "expiry_date": "2021-01-15",
            "synthetic_status": "EXPIRED",
            "issuer_label": "VeriDoc Fictional Authority (Demo Only)",
        },
        {
            "record_id": "SYN-REG-003",
            "document_type": "passport",
            "identifier": "R7776665",
            "holder_name": "KABIR VERMA",
            "dob": "1990-11-03",
            "nationality": "IND",
            "expiry_date": "2031-11-03",
            "synthetic_status": "ACTIVE",
            "issuer_label": "VeriDoc Fictional Authority (Demo Only)",
        },
        {
            "record_id": "SYN-REG-004",
            "document_type": "aadhaar",
            "identifier": DEMO_UID_VALID,
            "holder_name": "AARAV SHARMA",
            "dob": "1992-05-14",
            "nationality": "IND",
            "expiry_date": "",
            "synthetic_status": "ACTIVE",
            "issuer_label": "VeriDoc Fictional National ID Demo Registry",
        },
        {
            "record_id": "SYN-REG-005",
            "document_type": "pan",
            "identifier": "ABCDE1234F",
            "holder_name": "AARAV SHARMA",
            "dob": "1992-05-14",
            "nationality": "IND",
            "expiry_date": "",
            "synthetic_status": "ACTIVE",
            "issuer_label": "VeriDoc Fictional Tax ID Demo Registry",
        },
        {
            "record_id": "SYN-REG-006",
            "document_type": "driving_license",
            "identifier": "GJ0620200012345",
            "holder_name": "AARAV SHARMA",
            "dob": "1992-05-14",
            "nationality": "IND",
            "expiry_date": "2040-05-14",
            "synthetic_status": "ACTIVE",
            "issuer_label": "VeriDoc Fictional Transport Demo Registry",
        },
        {
            "record_id": "SYN-REG-007",
            "document_type": "visa",
            "identifier": "V9988776",
            "holder_name": "AARAV SHARMA",
            "dob": "1992-05-14",
            "nationality": "IND",
            "expiry_date": "2028-06-30",
            "synthetic_status": "ACTIVE",
            "issuer_label": "VeriDoc Fictional Visa Demo Registry",
        },
        {
            "record_id": "SYN-REG-008",
            "document_type": "permit",
            "identifier": "PRM20260042",
            "holder_name": "AARAV SHARMA",
            "dob": "1992-05-14",
            "nationality": "IND",
            "expiry_date": "2027-12-31",
            "synthetic_status": "ACTIVE",
            "issuer_label": "VeriDoc Fictional Permit Demo Registry",
        },
    ]
    out: list[dict[str, str]] = []
    for item in raw_seeds:
        out.append(
            {
                "record_id": item["record_id"],
                "document_type": item["document_type"],
                "keyed_id_hash": compute_keyed_id_hash(item["document_type"], item["identifier"]),
                "masked_identifier": mask_identifier(item["identifier"]),
                "holder_name": item["holder_name"],
                "dob": item["dob"],
                "nationality": item["nationality"],
                "expiry_date": item["expiry_date"],
                "synthetic_status": item["synthetic_status"],
                "issuer_label": item["issuer_label"],
            }
        )
    return out


def _extract_lookup_candidate(
    document_type: str,
    structured_fields: dict[str, Any],
    mrz_info: dict[str, Any] | None,
) -> tuple[str | None, str | None, str | None, str | None, str | None]:
    """Return (identifier, holder_name, dob_iso, expiry_iso, nationality)."""
    id_by_type = {
        "passport": structured_fields.get("passport_number_candidate") or (mrz_info or {}).get("document_number"),
        "aadhaar": structured_fields.get("aadhaar_candidate"),
        "pan": structured_fields.get("pan_candidate"),
        "driving_license": structured_fields.get("driving_license_candidate"),
        "visa": structured_fields.get("visa_number") or (mrz_info or {}).get("document_number"),
        "permit": structured_fields.get("permit_number"),
    }
    identifier = id_by_type.get(document_type)

    name = structured_fields.get("name_candidate")
    if not name and mrz_info:
        parts = [mrz_info.get("given_names") or "", mrz_info.get("surname") or ""]
        joined = " ".join(p for p in parts if p).strip()
        if joined:
            name = joined

    dob_raw = structured_fields.get("dob_candidate") or (mrz_info or {}).get("dob_iso")
    dob_dt, dob_bad = parse_flexible_date(dob_raw)
    dob_iso = dob_dt.isoformat() if (dob_dt and not dob_bad) else None

    exp_raw = (
        structured_fields.get("expiry_date_candidate")
        or structured_fields.get("valid_till")
        or (mrz_info or {}).get("expiry_iso")
    )
    exp_dt, exp_bad = parse_flexible_date(exp_raw)
    exp_iso = exp_dt.isoformat() if (exp_dt and not exp_bad) else None

    nat = structured_fields.get("nationality_candidate") or (mrz_info or {}).get("nationality")
    return identifier, name, dob_iso, exp_iso, nat


def check_synthetic_registry(
    *,
    document_type: str,
    structured_fields: dict[str, Any],
    validation_report: dict[str, Any] | None,
    lookup_fn,
) -> dict[str, Any]:
    """Compare extracted OCR/MRZ metadata against the local synthetic demonstration registry."""
    disclaimer = (
        "DEMONSTRATION ONLY — Local synthetic sample registry using keyed SHA-256 hashes. "
        "Not connected to government databases, UIDAI, passport authorities, Interpol, or immigration watchlists. "
        "A missing record is NEVER proof of fraud."
    )
    mrz_info = (validation_report or {}).get("mrz")
    identifier, ocr_name, ocr_dob, ocr_exp, ocr_nat = _extract_lookup_candidate(
        document_type, structured_fields, mrz_info
    )

    if document_type == "unknown" or not normalize_doc_identifier(identifier):
        return {
            "module": "synthetic_registry",
            "status": "NOT_CHECKED",
            "document_type": document_type,
            "masked_identifier": None,
            "keyed_lookup_hash": None,
            "record_id": None,
            "synthetic_document_status": None,
            "field_comparisons": [],
            "conflicts": [],
            "explanation": "Document category is unknown or no candidate identifier was extracted for lookup.",
            "disclaimer": disclaimer,
        }

    keyed_hash = compute_keyed_id_hash(document_type, identifier or "")
    masked_id = mask_identifier(identifier)
    rec = lookup_fn(keyed_hash)

    if not rec:
        return {
            "module": "synthetic_registry",
            "status": "NOT_FOUND",
            "document_type": document_type,
            "masked_identifier": masked_id,
            "keyed_lookup_hash": keyed_hash[:16],
            "record_id": None,
            "synthetic_document_status": None,
            "field_comparisons": [],
            "conflicts": [],
            "explanation": (
                f"No record found in local synthetic registry for {document_type} ({masked_id}). "
                "A missing record does not indicate forgery or invalid status."
            ),
            "disclaimer": disclaimer,
        }

    comparisons: list[dict[str, str]] = []
    conflicts: list[str] = []

    # 1. Synthetic Registry Status
    reg_status = rec["synthetic_status"]
    status_ok = reg_status == "ACTIVE"
    comparisons.append({
        "field": "Synthetic Record Status",
        "extracted_value": "Presented as active",
        "registry_value": reg_status,
        "status": "MATCH" if status_ok else "CONFLICT",
    })
    if not status_ok:
        conflicts.append(f"Synthetic demo registry status is '{reg_status}'.")

    # 2. Holder Name Consistency
    if ocr_name:
        norm_ocr = _normalize_name(ocr_name)
        norm_reg = _normalize_name(rec["holder_name"])
        sim = SequenceMatcher(None, norm_ocr, norm_reg).ratio()
        name_ok = norm_ocr == norm_reg or sim >= 0.85
        comparisons.append({
            "field": "Holder Name",
            "extracted_value": mask_person_name(ocr_name),
            "registry_value": mask_person_name(rec["holder_name"]),
            "status": "MATCH" if name_ok else "CONFLICT",
        })
        if not name_ok:
            conflicts.append("OCR/MRZ holder name conflicts with synthetic demo registry record.")
    else:
        comparisons.append({
            "field": "Holder Name",
            "extracted_value": "Not extracted",
            "registry_value": mask_person_name(rec["holder_name"]),
            "status": "NOT_CHECKED",
        })

    # 3. Date of Birth Consistency
    if rec.get("dob") and ocr_dob:
        dob_ok = ocr_dob == rec["dob"]
        comparisons.append({
            "field": "Date of Birth",
            "extracted_value": f"**/**/{ocr_dob[:4]}",
            "registry_value": f"**/**/{rec['dob'][:4]}",
            "status": "MATCH" if dob_ok else "CONFLICT",
        })
        if not dob_ok:
            conflicts.append("Extracted date of birth conflicts with synthetic demo registry record.")
    elif rec.get("dob"):
        comparisons.append({
            "field": "Date of Birth",
            "extracted_value": "Not extracted",
            "registry_value": f"**/**/{rec['dob'][:4]}",
            "status": "NOT_CHECKED",
        })

    # 4. Expiry Date Consistency
    if rec.get("expiry_date") and ocr_exp:
        exp_ok = ocr_exp == rec["expiry_date"]
        comparisons.append({
            "field": "Expiry Date",
            "extracted_value": ocr_exp,
            "registry_value": rec["expiry_date"],
            "status": "MATCH" if exp_ok else "CONFLICT",
        })
        if not exp_ok:
            conflicts.append("Extracted expiry date conflicts with synthetic demo registry record.")

    # 5. Nationality Consistency
    if rec.get("nationality") and ocr_nat:
        nat_ok = ocr_nat.upper()[:3] == rec["nationality"].upper()[:3]
        comparisons.append({
            "field": "Nationality",
            "extracted_value": ocr_nat.upper(),
            "registry_value": rec["nationality"].upper(),
            "status": "MATCH" if nat_ok else "CONFLICT",
        })
        if not nat_ok:
            conflicts.append("Extracted nationality conflicts with synthetic demo registry record.")

    final_status = "CONFLICT" if conflicts else "MATCH"
    explanation = (
        "; ".join(conflicts)
        if conflicts
        else f"Extracted fields align with fictional synthetic record {rec['record_id']} ({masked_id})."
    )

    return {
        "module": "synthetic_registry",
        "status": final_status,
        "document_type": document_type,
        "masked_identifier": masked_id,
        "keyed_lookup_hash": keyed_hash[:16],
        "record_id": rec["record_id"],
        "synthetic_document_status": reg_status,
        "field_comparisons": comparisons,
        "conflicts": conflicts,
        "explanation": explanation,
        "disclaimer": disclaimer,
    }
