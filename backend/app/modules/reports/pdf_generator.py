"""Demonstration Screening PDF Report Generator using ReportLab (BSD-licensed)."""
from __future__ import annotations

import io
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from PIL import Image as PILImage, ImageDraw as PILDraw
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image as RLImage, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.config import get_settings
from app.modules.reports.masking import (
    collect_sensitive_values,
    mask_extracted_fields,
    redact_inline_identifiers,
)

NAVY = colors.HexColor("#15171E")
TEAL = colors.HexColor("#4338CA")
SLATE = colors.HexColor("#334155")
MUTED = colors.HexColor("#60677C")
BORDER = colors.HexColor("#E6E5EF")
BG_ALT = colors.HexColor("#F8F8FC")


def _safe_para(text: Any, style: ParagraphStyle) -> Paragraph:
    raw = str(text if text is not None else "—")
    escaped = raw.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return Paragraph(escaped, style)


def _build_masked_pil(
    path: Path | None = None,
    *,
    raw_bytes: bytes | None = None,
    redact_blocks: list[dict[str, Any]] | None = None,
    redact_portrait_bbox: list[int] | tuple[int, ...] | None = None,
    is_heatmap: bool = False,
    apply_redaction: bool = False,
) -> PILImage.Image | None:
    src: Any
    if raw_bytes is not None:
        src = io.BytesIO(raw_bytes)
    elif path is not None and path.is_file():
        src = path
    else:
        return None
    with PILImage.open(src) as im:
        rgb = im.convert("RGB")
        w, h = rgb.size
        if w <= 0 or h <= 0:
            return None

        if apply_redaction:
            # Coarsen pixel grid first so underlying text missed by OCR and facial geometry
            # in both thumbnails and semi-transparent heatmaps cannot remain legible.
            mosaic_w = 20 if not is_heatmap else 22
            mosaic_h = max(12, int(mosaic_w * h / max(1, w)))
            rgb = rgb.resize((mosaic_w, mosaic_h), PILImage.Resampling.BILINEAR).resize(
                (w, h), PILImage.Resampling.NEAREST
            )

            draw = PILDraw.Draw(rgb)
            if redact_blocks:
                for blk in redact_blocks:
                    pts = blk.get("bbox") or []
                    if len(pts) >= 4:
                        xs = [float(p[0]) for p in pts]
                        ys = [float(p[1]) for p in pts]
                        draw.rectangle(
                            [(max(0, min(xs) - 4), max(0, min(ys) - 4)), (min(w, max(xs) + 4), min(h, max(ys) + 4))],
                            fill=(16, 24, 40),
                        )
            elif not is_heatmap:
                draw.rectangle([(int(w * 0.04), int(h * 0.60)), (int(w * 0.96), int(h * 0.96))], fill=(16, 24, 40))

            if redact_portrait_bbox and len(redact_portrait_bbox) == 4:
                px, py, pw, ph = [int(v) for v in redact_portrait_bbox]
                pad_x = max(6, int(pw * 0.25))
                pad_y = max(6, int(ph * 0.25))
                draw.rectangle(
                    [(max(0, px - pad_x), max(0, py - pad_y)), (min(w, px + pw + pad_x), min(h, py + ph + pad_y))],
                    fill=(16, 24, 40),
                )
            elif not is_heatmap:
                draw.rectangle([(int(w * 0.03), int(h * 0.16)), (int(w * 0.36), int(h * 0.86))], fill=(16, 24, 40))

            if not is_heatmap:
                draw.rectangle([(int(w * 0.68), int(h * 0.48)), (int(w * 0.97), int(h * 0.96))], fill=(16, 24, 40))
            banner_h = max(26, int(h * 0.09))
            draw.rectangle([(0, 0), (w, banner_h)], fill=(16, 24, 40))
            banner_txt = "PRIVACY-MASKED HEATMAP PREVIEW" if is_heatmap else "PRIVACY-MASKED EVIDENCE THUMBNAIL"
            draw.text((8, 6), banner_txt, fill=(255, 255, 255))

        return rgb


def _image_flowable(
    path: Path | None,
    max_w: float,
    max_h: float,
    *,
    raw_bytes: bytes | None = None,
    redact_blocks: list[dict[str, Any]] | None = None,
    redact_portrait_bbox: list[int] | tuple[int, ...] | None = None,
    is_heatmap: bool = False,
    apply_redaction: bool = False,
) -> RLImage | None:
    try:
        rgb = _build_masked_pil(
            path,
            raw_bytes=raw_bytes,
            redact_blocks=redact_blocks,
            redact_portrait_bbox=redact_portrait_bbox,
            is_heatmap=is_heatmap,
            apply_redaction=apply_redaction,
        )
        if rgb is None:
            return None
        w, h = rgb.size
        ratio = min(max_w / w, max_h / h)
        buf = io.BytesIO()
        rgb.save(buf, format="PNG")
        buf.seek(0)
        return RLImage(buf, width=w * ratio, height=h * ratio)
    except Exception:
        return None


def _kv_table(rows: list[tuple[str, Any]], body_style: ParagraphStyle, col1_w: float = 48 * mm, total_w: float = 176 * mm) -> Table:
    data = [[_safe_para(f"<b>{k}</b>", body_style), _safe_para(v, body_style)] for k, v in rows]
    tbl = Table(data, colWidths=[col1_w, total_w - col1_w])
    tbl.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
                ("BACKGROUND", (0, 0), (0, -1), BG_ALT),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    return tbl


def build_screening_pdf_bytes(
    *,
    session: dict[str, Any],
    integrity: dict[str, Any],
    evidence_path: Path | None = None,
    heatmap_path: Path | None = None,
    evidence_bytes: bytes | None = None,
    heatmap_bytes: bytes | None = None,
    redacted: bool = True,
) -> bytes:
    """Render an auditable, privacy-masked demonstration PDF screening report."""
    s = get_settings()
    brand_name = s.APP_DISPLAY_NAME
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=17 * mm,
        rightMargin=17 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title=f"{brand_name} — {s.APP_SUBTITLE} ({session.get('id', '')})",
        author=f"{brand_name} — {s.APP_SUBTITLE}",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "VDTitle",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=14,
        leading=18,
        textColor=colors.white,
    )
    sub_banner_style = ParagraphStyle(
        "VDBannerSub",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.5,
        leading=11,
        textColor=colors.HexColor("#CBD5E1"),
    )
    h2_style = ParagraphStyle(
        "VDH2",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=10.5,
        leading=14,
        textColor=NAVY,
        spaceBefore=8,
        spaceAfter=4,
    )
    body_style = ParagraphStyle(
        "VDBody",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.5,
        leading=11.5,
        textColor=SLATE,
    )
    small_style = ParagraphStyle(
        "VDSmall",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=7.5,
        leading=10,
        textColor=MUTED,
    )

    story: list[Any] = []
    generated_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    # Header banner (clearly non-governmental demonstration document)
    header_tbl = Table(
        [
            [_safe_para(f"{brand_name.upper()} — DEMONSTRATION SCREENING REPORT", title_style)],
            [
                _safe_para(
                    f"{s.APP_SUBTITLE.upper()} · {s.APP_TAGLINE.upper()} · NON-GOVERNMENTAL PROTOTYPE",
                    sub_banner_style,
                )
            ],
        ],
        colWidths=[176 * mm],
    )
    header_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), NAVY),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (0, 0), 9),
                ("BOTTOMPADDING", (0, 1), (0, 1), 8),
            ]
        )
    )
    story.append(header_tbl)
    story.append(Spacer(1, 5 * mm))

    cls = session.get("classification") or {}
    val = session.get("validation") or {}
    forn = session.get("forensics") or {}
    face = session.get("face_verification") or {}
    risk = session.get("risk_assessment") or {}
    reg = session.get("registry_check") or {}
    ocr = session.get("ocr") or {}
    reviews = session.get("human_reviews") or []
    sensitive_values = collect_sensitive_values(ocr.get("structured_fields") or {})
    portrait_bbox = ((face.get("document_face_quality") or {}).get("bbox") if isinstance(face.get("document_face_quality"), dict) else None)

    def _scrub(text: Any) -> str:
        raw_str = str(text if text is not None else "—")
        return redact_inline_identifiers(raw_str, extra_values=sensitive_values) if redacted else raw_str

    # 1. Case & Evidence Integrity Metadata
    story.append(_safe_para("1. Screening Reference & Evidence Integrity", h2_style))
    comp = risk.get("evidence_completeness") or {}
    story.append(
        _kv_table(
            [
                ("Screening Reference", session.get("id")),
                ("Screening Timestamp", session.get("created_at")),
                ("Report Generated", generated_utc),
                ("Document Category", f"{cls.get('final_type', 'unknown').upper()} (source: {cls.get('classification_source', 'N/A')})"),
                ("Evidence SHA-256", session.get("sha256_hash")),
                (
                    "Audit Chain Integrity",
                    f"{'VERIFIED' if integrity.get('valid') else 'MISMATCH'} "
                    f"({integrity.get('total_audit_events', 0)} events; {integrity.get('storage_type', 'local_sqlite_hash_chain')})",
                ),
            ],
            body_style,
        )
    )

    # 2. Risk & Completeness Summary + Signal Breakdown
    story.append(_safe_para("2. Review-Priority Score & Evidence Completeness", h2_style))
    contribs = risk.get("contributions") or []
    explanations = risk.get("explanations") or []
    val_warn_items = comp.get("warnings") or []
    flagged_summary_parts = [f"[FAIL] {_scrub(fc)}" for fc in (risk.get("failed_checks") or [])] + [
        f"[WARN] {_scrub(wv)}" for wv in val_warn_items
    ]
    story.append(
        _kv_table(
            [
                ("Review-Priority Score", f"{risk.get('review_priority_score', 'N/A')} / 100 — {risk.get('category', 'N/A')}"),
                ("Evidence Completeness", f"{comp.get('completed_signals', 0)}/{comp.get('total_signals', len(contribs) or 7)} ({comp.get('label', 'N/A')})"),
                ("Recommended Action", risk.get("recommended_action", "Human officer review")),
                ("Score Rationale", "; ".join(_scrub(e) for e in explanations) if explanations else "Standard weighted calculation"),
                ("Flagged Checks & Warnings", "; ".join(flagged_summary_parts) if flagged_summary_parts else "None"),
                ("Unavailable / Neutral Checks", ", ".join(_scrub(u) for u in (risk.get("unavailable_checks") or [])) or "None"),
            ],
            body_style,
        )
    )
    if contribs:
        story.append(Spacer(1, 2.5 * mm))
        sig_rows = [[
            _safe_para("<b>Signal</b>", body_style),
            _safe_para("<b>Status</b>", body_style),
            _safe_para("<b>Weight / Pts</b>", body_style),
            _safe_para("<b>Details</b>", body_style),
        ]]
        for c in contribs:
            pts_txt = (
                f"{int(round((c.get('effective_weight') or 0) * 100))}% -> {c.get('weighted_points', 0)}"
                if c.get("applicable")
                else "Neutral (0)"
            )
            sig_rows.append([
                _safe_para(c.get("label"), body_style),
                _safe_para(c.get("status"), body_style),
                _safe_para(pts_txt, body_style),
                _safe_para(_scrub(c.get("explanation")), body_style),
            ])
        stbl = Table(sig_rows, colWidths=[38 * mm, 28 * mm, 28 * mm, 82 * mm])
        stbl.setStyle(
            TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
                    ("BACKGROUND", (0, 0), (-1, 0), BG_ALT),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 5),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                    ("TOPPADDING", (0, 0), (-1, -1), 3),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ]
            )
        )
        story.append(stbl)

    # 3. Masked Extracted Fields
    story.append(_safe_para("3. Masked Extracted Information (PII Protected)", h2_style))
    masked = mask_extracted_fields(ocr.get("structured_fields") or {})
    if masked:
        masked_rows = [(k.replace("_", " ").title(), v) for k, v in masked.items()]
        story.append(_kv_table(masked_rows, body_style))
    else:
        story.append(_safe_para("No structured OCR fields extracted for masking.", body_style))

    # 4. Synthetic Registry Findings
    story.append(_safe_para("4. Synthetic Demonstration Registry Lookup", h2_style))
    story.append(
        _kv_table(
            [
                ("Registry Status", f"{reg.get('status', 'NOT_CHECKED')} (Record: {reg.get('record_id') or 'None'})"),
                ("Masked Lookup ID", reg.get('masked_identifier') or "Not extracted"),
                ("Synthetic Record State", reg.get("synthetic_document_status") or "N/A"),
                ("Summary", _scrub(reg.get("explanation") or "Not evaluated")),
            ],
            body_style,
        )
    )

    # 5. Validation Findings (PII scrubbed on redacted export)
    story.append(_safe_para("5. Document Validation Rules", h2_style))
    findings = val.get("findings") or []
    if findings:
        val_rows = [[_safe_para("<b>Rule</b>", body_style), _safe_para("<b>Status</b>", body_style), _safe_para("<b>Explanation</b>", body_style)]]
        for f in findings[:12]:
            val_rows.append([
                _safe_para(f.get("rule_name"), body_style),
                _safe_para(f.get("status"), body_style),
                _safe_para(_scrub(f.get("explanation")), body_style),
            ])
        vt = Table(val_rows, colWidths=[52 * mm, 24 * mm, 100 * mm])
        vt.setStyle(
            TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
                    ("BACKGROUND", (0, 0), (-1, 0), BG_ALT),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 5),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                    ("TOPPADDING", (0, 0), (-1, -1), 3),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ]
            )
        )
        story.append(vt)
    else:
        story.append(_safe_para("No validation rules applicable for this document category.", body_style))

    # 6. Forensic Evidence & Visual Snapshots
    story.append(_safe_para("6. Image Forensic Evidence", h2_style))
    story.append(
        _kv_table(
            [
                ("Forensics Status", f"{forn.get('overall_status', 'N/A')} (ELA: {forn.get('ela_status', 'N/A')})"),
                ("ELA Mean / Max", f"{forn.get('ela_mean', 'N/A')} / {forn.get('ela_max', 'N/A')}"),
                ("Localized Regions", str(len(forn.get("suspicious_regions") or []))),
                (
                    "Unavailable / Inconclusive",
                    ", ".join(u.get("check", "") for u in (forn.get("unavailable_or_inconclusive") or [])) or "None",
                ),
            ],
            body_style,
        )
    )
    img_a = (
        _image_flowable(
            evidence_path,
            80 * mm,
            52 * mm,
            raw_bytes=evidence_bytes,
            redact_blocks=ocr.get("blocks") or [],
            redact_portrait_bbox=portrait_bbox,
            is_heatmap=False,
            apply_redaction=redacted,
        )
        if (evidence_path or evidence_bytes)
        else None
    )
    img_b = (
        _image_flowable(
            heatmap_path,
            80 * mm,
            52 * mm,
            raw_bytes=heatmap_bytes,
            redact_blocks=ocr.get("blocks") or [],
            redact_portrait_bbox=portrait_bbox,
            is_heatmap=True,
            apply_redaction=redacted,
        )
        if (heatmap_path or heatmap_bytes)
        else None
    )
    if img_a or img_b:
        story.append(Spacer(1, 3 * mm))
        pic_tbl = Table(
            [
                [
                    img_a if img_a else _safe_para("Original image unavailable", small_style),
                    img_b if img_b else _safe_para("Heatmap unavailable", small_style),
                ],
                [
                    _safe_para(
                        "Privacy-Masked Evidence Preview (coarsened + portrait/OCR/QR zones obscured)"
                        if redacted
                        else "Preserved Evidence Image",
                        small_style,
                    ),
                    _safe_para(
                        f"Privacy-Masked Forensic Map ({forn.get('heatmap_kind') or 'N/A'})"
                        if redacted
                        else f"Derived Forensic Map ({forn.get('heatmap_kind') or 'N/A'})",
                        small_style,
                    ),
                ],
            ],
            colWidths=[88 * mm, 88 * mm],
        )
        pic_tbl.setStyle(
            TableStyle(
                [
                    ("BOX", (0, 0), (-1, -1), 0.5, BORDER),
                    ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(pic_tbl)

    # 7. Face Comparison Summary
    story.append(_safe_para("7. Facial Comparison Summary (Transient In-Memory)", h2_style))
    sim = face.get("similarity")
    story.append(
        _kv_table(
            [
                ("Execution Status", face.get("execution_status", "NOT_RUN")),
                ("Model", face.get("model_name", "YuNet + SFace")),
                ("Measured Similarity", f"{sim:.4f}" if isinstance(sim, (int, float)) else "N/A (not run or unavailable)"),
                ("Explanation", _scrub(face.get("explanation", "N/A"))),
            ],
            body_style,
        )
    )

    # 8. Human Review Notes (free-text notes withheld in default redacted export)
    story.append(_safe_para("8. Human Officer Review Records", h2_style))
    if reviews:
        rev_rows = []
        for r in reviews:
            reviewer_label = redact_inline_identifiers(r["reviewer"], extra_values=sensitive_values) if redacted else r["reviewer"]
            if redacted:
                note_summary = (
                    "[Free-text officer notes withheld in redacted export — recorded in authenticated audit workspace]"
                    if (r.get("notes") or "").strip()
                    else "No notes recorded"
                )
            else:
                note_summary = r.get("notes") or "No notes"
            rev_rows.append(
                (
                    f"{reviewer_label} ({r['created_at'][:19]})",
                    f"{r['decision']} — {note_summary}",
                )
            )
        story.append(_kv_table(rev_rows, body_style))
    else:
        story.append(_safe_para("No human officer review decision recorded yet.", body_style))

    # 9. Prototype Limitations & Disclaimer
    story.append(_safe_para("9. Prototype Limitations & Governance Notice", h2_style))
    story.append(
        _safe_para(
            f"1) This report is generated by {brand_name}, a local academic hackathon demonstration prototype. "
            "2) Heuristic scores (0–100) reflect screening review priority only, NOT calibrated fraud probability or identity proof. "
            "3) The synthetic registry contains fictional local records only and has NO connection to government authorities, UIDAI, Interpol, or watchlists; a missing record is never proof of fraud. "
            "4) Default redacted exports apply privacy-conservative masking (field masking, withholding free-text officer notes, obscuring detected portrait/OCR/MRZ zones, and coarsening thumbnail/heatmap previews); because OCR and face detection are heuristic, automated redaction is defense-in-depth and never guarantees complete PII removal. Raw original evidence on disk remains unmodified.",
            small_style,
        )
    )

    doc.build(story)
    return buffer.getvalue()
