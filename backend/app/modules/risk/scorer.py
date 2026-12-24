"""Explainable Heuristic Review-Priority Risk Engine (Phase 3 + Phase 6/Hotfix).

Combines actual findings across OCR/Quality, Document Validation, MRZ Consistency,
QR Consistency, Image Forensics, Face Comparison, and Synthetic Registry Lookup.
Missing, optional, or NOT_FOUND registry records NEVER automatically lower risk
or act as proof of fraud. Poor-quality / unreadable scans are distinguished cleanly
as INSUFFICIENT EVIDENCE rather than reliable tampering inconsistencies.
"""
from __future__ import annotations

from typing import Any

DEFAULT_WEIGHTS = {
    "ocr_quality": 0.10,
    "document_validation": 0.22,
    "mrz_consistency": 0.15,
    "qr_consistency": 0.08,
    "image_forensics": 0.22,
    "face_comparison": 0.13,
    "synthetic_registry": 0.10,
}


def compute_explainable_risk(
    *,
    quality: dict[str, Any] | None,
    ocr: dict[str, Any] | None,
    validation: dict[str, Any] | None,
    qr_analysis: dict[str, Any] | None,
    forensics: dict[str, Any] | None,
    face_verification: dict[str, Any] | None,
    registry_check: dict[str, Any] | None = None,
    weights: dict[str, float] | None = None,
) -> dict[str, Any]:
    w = weights or DEFAULT_WEIGHTS
    contributions: list[dict[str, Any]] = []
    failed_checks: list[str] = []
    unavailable_checks: list[str] = []
    explanations: list[str] = []

    # 1. OCR & Document Quality
    q_rating = (quality or {}).get("quality_rating", "poor")
    ocr_status = (ocr or {}).get("ocr_status", "ENGINE_ERROR")
    if ocr is None or quality is None:
        contributions.append(
            _signal("ocr_quality", "OCR & Image Quality", False, None, w["ocr_quality"], "UNAVAILABLE", "OCR or quality report missing.")
        )
        unavailable_checks.append("OCR & Image Quality")
    else:
        raw = 0.0
        notes = []
        if q_rating == "poor":
            raw += 40.0
            notes.append("poor image quality")
        elif q_rating == "fair":
            raw += 15.0
            notes.append("fair image quality")
        if ocr_status == "NO_TEXT_DETECTED":
            raw += 60.0
            notes.append("no readable text detected")
            failed_checks.append("OCR extracted no readable text")
        elif ocr_status == "LOW_TEXT":
            raw += 30.0
            notes.append("low-confidence or sparse OCR text")
        elif ocr_status == "ENGINE_ERROR":
            raw += 50.0
            notes.append("OCR engine error")
            failed_checks.append("OCR engine failed")
        raw = min(100.0, raw)
        status = "ANOMALY" if raw >= 40 else ("WARN" if raw > 0 else "PASS")
        exp = f"Quality={q_rating}, OCR={ocr_status}" + (f" ({', '.join(notes)})" if notes else " (clean text extraction)")
        contributions.append(_signal("ocr_quality", "OCR & Image Quality", True, raw, w["ocr_quality"], status, exp))

    # 2. Document Validation (excluding MRZ rules counted in signal #3)
    val_findings = (validation or {}).get("findings") or []
    non_mrz_findings = [f for f in val_findings if not f["rule_name"].startswith(("ICAO_9303_", "OCR_VS_MRZ_"))]
    mrz_findings = [f for f in val_findings if f["rule_name"].startswith(("ICAO_9303_", "OCR_VS_MRZ_"))]

    doc_type = (validation or {}).get("document_type", "unknown")
    critical_failures = 0
    validation_fail_count = 0
    validation_warn_items: list[str] = []
    if not validation or doc_type == "unknown":
        contributions.append(
            _signal("document_validation", "Document Validation", False, None, w["document_validation"], "UNAVAILABLE", "Document type is unknown or validation did not run.")
        )
        unavailable_checks.append("Document Validation (unsupported/unknown document type)")
    elif ocr_status == "NO_TEXT_DETECTED":
        contributions.append(
            _signal(
                "document_validation",
                "Document Validation",
                False,
                None,
                w["document_validation"],
                "INCONCLUSIVE",
                "OCR extracted zero readable text; field and format validation could not be evaluated reliably.",
            )
        )
        unavailable_checks.append("Document Validation (insufficient OCR text)")
    else:
        raw = 0.0
        warn_names: list[str] = []
        fail_names: list[str] = []
        for f in non_mrz_findings:
            if f["status"] == "FAIL":
                raw += 35.0 if f["severity"] == "critical" else 15.0
                validation_fail_count += 1
                if f["severity"] == "critical":
                    critical_failures += 1
                failed_checks.append(f"{f['rule_name']}: {f['explanation']}")
                fail_names.append(f["rule_name"])
            elif f["status"] == "WARN":
                raw += 10.0
                warn_names.append(f["rule_name"])
                validation_warn_items.append(f"{f['rule_name']}: {f['explanation']}")
        raw = min(100.0, raw)
        status = "FAIL" if fail_names else ("WARN" if warn_names else "PASS")
        exp = f"{len(non_mrz_findings)} rule(s) evaluated for '{doc_type}'."
        if fail_names:
            exp += f" Failed: {', '.join(fail_names)}."
        if warn_names:
            exp += f" Warnings: {', '.join(warn_names)}."
        contributions.append(_signal("document_validation", "Document Validation", True, raw, w["document_validation"], status, exp))

    # 3. MRZ Consistency
    if ocr_status == "NO_TEXT_DETECTED" and not (validation or {}).get("mrz_detected"):
        contributions.append(
            _signal(
                "mrz_consistency",
                "MRZ & OCR Consistency",
                False,
                None,
                w["mrz_consistency"],
                "INCONCLUSIVE",
                "OCR extracted no text due to low quality; MRZ consistency could not be evaluated.",
            )
        )
        unavailable_checks.append("MRZ Consistency (insufficient OCR text)")
    elif mrz_findings:
        raw = 0.0
        mrz_warn_names: list[str] = []
        for f in mrz_findings:
            if f["status"] == "FAIL":
                raw += 45.0 if f["severity"] == "critical" else 15.0
                validation_fail_count += 1
                if f["severity"] == "critical":
                    critical_failures += 1
                failed_checks.append(f"{f['rule_name']}: {f['explanation']}")
            elif f["status"] == "WARN":
                raw += 12.0
                mrz_warn_names.append(f["rule_name"])
                validation_warn_items.append(f"{f['rule_name']}: {f['explanation']}")
        raw = min(100.0, raw)
        mrz_failed = any(f["status"] == "FAIL" for f in mrz_findings)
        status = "FAIL" if mrz_failed else ("WARN" if raw > 0 else "PASS")
        mrz_exp = f"Evaluated {len(mrz_findings)} ICAO 9303 / MRZ-vs-OCR rule(s)."
        if mrz_warn_names:
            mrz_exp += f" Warnings: {', '.join(mrz_warn_names)}."
        contributions.append(
            _signal("mrz_consistency", "MRZ & OCR Consistency", True, raw, w["mrz_consistency"], status, mrz_exp)
        )
    else:
        contributions.append(
            _signal("mrz_consistency", "MRZ & OCR Consistency", False, None, w["mrz_consistency"], "NOT_APPLICABLE", "No MRZ block checked (non-MRZ document or undetected).")
        )
        unavailable_checks.append("MRZ Consistency (not present or not detected)")

    # 4. QR & Barcode Consistency
    qr_status = (qr_analysis or {}).get("status", "NOT_APPLICABLE")
    if qr_analysis and qr_analysis.get("codes_detected", 0) > 0 and qr_status in ("MATCH", "MISMATCH"):
        if qr_status == "MISMATCH":
            raw = 90.0
            critical_failures += 1
            failed_checks.append("QR_OCR_MISMATCH: Decoded QR fields disagree with OCR text.")
        else:
            raw = 0.0
        contributions.append(_signal("qr_consistency", "QR / Barcode Consistency", True, raw, w["qr_consistency"], qr_status, qr_analysis.get("note", "")))
    else:
        contributions.append(_signal("qr_consistency", "QR / Barcode Consistency", False, None, w["qr_consistency"], "NOT_APPLICABLE", "No comparable QR/barcode fields decoded."))
        unavailable_checks.append("QR / Barcode Comparison")

    # 5. Image Forensics
    f_overall = (forensics or {}).get("overall_status", "NOT_APPLICABLE")
    anomaly_findings = [x for x in ((forensics or {}).get("findings") or []) if x.get("status") == "ANOMALY"]
    if forensics and f_overall in ("NO_STRONG_ANOMALIES", "ANOMALIES_DETECTED"):
        raw = min(100.0, len(anomaly_findings) * 35.0)
        for af in anomaly_findings:
            failed_checks.append(f"FORENSICS_{af['check'].upper().replace(' ', '_')}: {af['explanation']}")
        contributions.append(_signal("image_forensics", "Image Forensics", True, raw, w["image_forensics"], f_overall, f"{len(anomaly_findings)} forensic anomaly indicator(s) found."))
    else:
        contributions.append(_signal("image_forensics", "Image Forensics", False, None, w["image_forensics"], f_overall, "Forensics inconclusive or not applicable due to image quality/format."))
        unavailable_checks.append(f"Image Forensics ({f_overall})")

    # 6. Face Verification (when comparison photo is provided)
    fv = face_verification or {}
    fv_status = fv.get("execution_status", "NOT_RUN")
    sim = fv.get("similarity")
    if fv_status in ("MATCH_CANDIDATE", "MISMATCH_CANDIDATE", "INCONCLUSIVE"):
        if fv_status == "MISMATCH_CANDIDATE":
            raw = 95.0
            failed_checks.append(f"FACE_MISMATCH_CANDIDATE: SFace similarity {sim:.4f} below mismatch band.")
        elif fv_status == "INCONCLUSIVE":
            raw = 55.0
            failed_checks.append(f"FACE_INCONCLUSIVE: {fv.get('explanation', 'Uncertain face comparison.')}")
        else:
            raw = round(max(0.0, (1.0 - float(sim or 0.5)) * 20.0), 1)
        contributions.append(_signal("face_comparison", "Face Comparison", True, raw, w["face_comparison"], fv_status, fv.get("explanation", "")))
    else:
        contributions.append(_signal("face_comparison", "Face Comparison", False, None, w["face_comparison"], fv_status, fv.get("explanation", "Face comparison did not complete.")))
        unavailable_checks.append(f"Face Comparison ({fv_status})")

    # 7. Synthetic Demonstration Registry (MATCH or CONFLICT scored; NOT_FOUND & NOT_CHECKED strictly neutral)
    reg = registry_check or {}
    reg_status = reg.get("status", "NOT_CHECKED")
    reg_conflicts = reg.get("conflicts") or []
    if reg_status == "MATCH":
        contributions.append(
            _signal(
                "synthetic_registry",
                "Synthetic Registry Lookup",
                True,
                0.0,
                w["synthetic_registry"],
                "MATCH",
                reg.get("explanation", "Extracted fields align with fictional synthetic registry record."),
            )
        )
    elif reg_status == "CONFLICT":
        raw_reg = 90.0 if len(reg_conflicts) >= 2 else 75.0
        failed_checks.append(f"SYNTHETIC_REGISTRY_CONFLICT: {reg.get('explanation', 'Conflict with synthetic registry.')}")
        contributions.append(
            _signal(
                "synthetic_registry",
                "Synthetic Registry Lookup",
                True,
                raw_reg,
                w["synthetic_registry"],
                "CONFLICT",
                reg.get("explanation", "Extracted fields conflict with synthetic demo registry record."),
            )
        )
    else:
        neutral_status = "NOT_FOUND" if reg_status == "NOT_FOUND" else "NOT_CHECKED"
        neutral_exp = (
            "Record not found in local synthetic demo registry; missing records are neutral and never treated as proof of fraud."
            if neutral_status == "NOT_FOUND"
            else reg.get("explanation", "Synthetic registry lookup did not run (unknown category or missing identifier).")
        )
        contributions.append(
            _signal("synthetic_registry", "Synthetic Registry Lookup", False, None, w["synthetic_registry"], neutral_status, neutral_exp)
        )
        unavailable_checks.append(f"Synthetic Registry ({neutral_status} — neutral)")

    # Renormalize weights strictly over applicable signals so skipped/missing checks never dilute risk
    applicable_sigs = [c for c in contributions if c["applicable"]]
    total_w = sum(c["weight"] for c in applicable_sigs) or 1.0
    weighted_sum = 0.0
    for c in contributions:
        if c["applicable"]:
            eff = c["weight"] / total_w
            pts = (c["raw_risk"] or 0.0) * eff
            c["effective_weight"] = round(eff, 4)
            c["weighted_points"] = round(pts, 2)
            weighted_sum += pts

    score = int(round(min(100.0, max(0.0, weighted_sum))))

    # Escalation floors for reliable inconsistency, tampering, or registry conflict signals
    if fv_status == "MISMATCH_CANDIDATE" and score < 80:
        explanations.append(f"Raised score from {score} to 80 due to low facial similarity ({sim:.4f}).")
        score = 80
    if critical_failures > 0 and score < 65:
        explanations.append(f"Raised score from {score} to 65 due to {critical_failures} critical validation/QR failure(s).")
        score = 65
    if reg_status == "CONFLICT":
        target_floor = 65 if len(reg_conflicts) >= 2 else 55
        if score < target_floor:
            explanations.append(
                f"Raised score from {score} to {target_floor} due to synthetic registry conflict ({len(reg_conflicts)} mismatched attribute(s))."
            )
            score = target_floor
    anomaly_count = len(anomaly_findings)
    if anomaly_count >= 2 and score < 65:
        explanations.append(f"Raised score from {score} to 65 due to multiple ({anomaly_count}) forensic anomalies.")
        score = 65
    elif anomaly_count == 1 and score < 40:
        explanations.append(f"Raised score from {score} to 40 due to forensic anomaly indicator.")
        score = 40
    if fv_status in ("INCONCLUSIVE", "MULTIPLE_COMPARISON_FACES", "NO_COMPARISON_FACE") and fv.get("attempted") and score < 40:
        explanations.append(f"Raised score from {score} to 40 because attempted face check returned {fv_status}.")
        score = 40

    completed_count = len(applicable_sigs)
    total_count = len(contributions)
    completeness_ratio = round(completed_count / total_count, 2)

    for w_item in validation_warn_items:
        unavailable_checks.append(f"Unconfirmed Validation Rule ({w_item})")

    has_reliable_conflict = (
        critical_failures > 0
        or reg_status == "CONFLICT"
        or fv_status == "MISMATCH_CANDIDATE"
        or anomaly_count > 0
    )
    has_validation_attention = bool(validation_warn_items or validation_fail_count > 0 or failed_checks)

    # Strict category assignment — separate unreadable insufficient evidence from verified contradictions,
    # and never classify documents with material validation WARN / FAIL findings as anomaly-free.
    if (ocr_status == "NO_TEXT_DETECTED" or doc_type == "unknown" or completed_count < 3) and not has_reliable_conflict:
        if score >= 65:
            explanations.append(
                f"Capped score from {score} to 55 because zero text / poor image quality reflects insufficient evidence rather than verified inconsistency."
            )
            score = 55
        elif ocr_status == "NO_TEXT_DETECTED" and not explanations:
            explanations.append(
                "Poor image quality / unreadable text prevented validation and forensic checks; categorized as Insufficient Evidence rather than confirmed conflict."
            )
        category = "INSUFFICIENT EVIDENCE"
        recommended_action = "Obtain a clearer, higher-resolution document image and complete missing checks before any screening decision."
    elif score >= 65:
        category = "HIGH REVIEW PRIORITY"
        recommended_action = "Escalate to secondary manual inspection; verify failed validation rules, anomalies, registry conflicts, or biometric mismatch."
    elif score >= 30 or has_validation_attention:
        category = "REVIEW REQUIRED"
        if score < 30 and validation_warn_items and not failed_checks:
            explanations.append(
                f"Numerical priority remains low ({score}/100), but {len(validation_warn_items)} validation warning(s) "
                "prevent an anomaly-free categorization until an officer confirms the unverified rule(s); "
                "unconfirmed rules are not treated as proof of fraud."
            )
            recommended_action = (
                "Manual officer inspection required to verify validation warning(s) "
                "(e.g., missing/unparsed expiry or required fields); missing fields alone do not indicate fraud."
            )
        else:
            recommended_action = "Manual officer inspection required for flagged warnings, failed checks, inconclusive signals, or registry conflicts."
    else:
        category = "NO ANOMALIES DETECTED IN COMPLETED CHECKS"
        recommended_action = (
            "No anomalies detected in completed checks; confirm any optional/unavailable checks per checkpoint policy."
            if unavailable_checks
            else "All completed checks passed without detected anomalies; officer confirms final decision."
        )

    if not explanations:
        explanations.append(
            f"Weighted review-priority score {score}/100 computed across {completed_count} of {total_count} possible signals."
        )

    completeness_label = f"{completed_count}/{total_count} signals completed ({int(completeness_ratio * 100)}%)"
    if validation_warn_items:
        completeness_label += f" · {len(validation_warn_items)} rule warning(s)"

    return {
        "module": "risk_assessment",
        "status": "completed",
        "review_priority_score": score,
        "category": category,
        "evidence_completeness": {
            "completed_signals": completed_count,
            "total_signals": total_count,
            "ratio": completeness_ratio,
            "warning_count": len(validation_warn_items),
            "failed_rule_count": validation_fail_count,
            "warnings": validation_warn_items,
            "label": completeness_label,
        },
        "contributions": contributions,
        "failed_checks": failed_checks,
        "unavailable_checks": unavailable_checks,
        "explanations": explanations,
        "recommended_action": recommended_action,
        "disclaimer": (
            "Heuristic review-priority aid only — NOT a probability of fraud, NOT proof of authenticity, "
            "and NEVER an automatic rejection decision."
        ),
    }


def _signal(
    key: str,
    label: str,
    applicable: bool,
    raw_risk: float | None,
    weight: float,
    status: str,
    explanation: str,
) -> dict[str, Any]:
    return {
        "signal": key,
        "label": label,
        "applicable": applicable,
        "raw_risk": round(raw_risk, 1) if raw_risk is not None else None,
        "weight": weight,
        "effective_weight": 0.0,
        "weighted_points": 0.0,
        "status": status,
        "explanation": explanation,
    }


def assess_risk() -> dict[str, Any]:
    """Fallback when no context is passed."""
    return compute_explainable_risk(
        quality=None,
        ocr=None,
        validation=None,
        qr_analysis=None,
        forensics=None,
        face_verification=None,
        registry_check=None,
    )
