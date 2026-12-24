"""Case management & Phase 3 screening orchestration."""
from __future__ import annotations

import hashlib
import io
import json
import logging
import re
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile
from PIL import Image, UnidentifiedImageError

from app.config import get_settings
from app.database import (
    clear_sessions_and_return_paths,
    count_sessions,
    delete_session_row,
    fetch_recent_sessions,
    fetch_session_artifact_meta,
    fetch_session_row,
    insert_human_review,
    insert_session,
    insert_session_with_audit,
    lookup_registry_by_hash,
    persist_screening_pipeline_results,
    update_session_status,
    upsert_classification_result,
    upsert_document_metadata,
    upsert_forensics_result,
    upsert_ocr_result,
    upsert_registry_result,
    upsert_risk_and_face_summary,
    upsert_validation_result,
)
from app.models.schemas import (
    ClassificationReport,
    CrossDocumentCompareResponse,
    DocumentMetadataReport,
    FaceVerificationReport,
    ForensicsReport,
    HumanReviewItem,
    ImageQualityReport,
    OCRReport,
    QRAnalysisReport,
    RegistryCheckReport,
    RiskAssessmentReport,
    ScreeningSessionResponse,
    ScreeningSummaryItem,
    ValidationReport,
)
from app.modules.audit.logger import log_audit_event, verify_audit_and_evidence_integrity
from app.modules.auth.dependencies import AuthenticatedUser, assert_case_access, is_restricted_public_demo
from app.modules.auth.service import ROLE_ADMIN, ROLE_OFFICER
from app.modules.classification.classifier import SUPPORTED_DOC_TYPES, classify_document_heuristic, normalize_doc_type
from app.modules.cross_document.comparator import compare_two_documents
from app.modules.demo.library import DEMO_LIBRARY_DIR, DEMO_SCENARIOS, ensure_demo_library, get_demo_sample_spec
from app.modules.face.verifier import run_face_verification, verify_face
from app.modules.forensics.analyzer import analyze_document_forensics
from app.modules.forensics.qr_stamp import analyze_qr_and_barcodes
from app.modules.ocr.engine import run_ocr_extraction
from app.modules.ocr.quality import assess_image_quality, decode_image_bgr, extract_document_metadata
from app.modules.registry.service import check_synthetic_registry
from app.modules.reports.masking import redact_inline_identifiers
from app.modules.reports.pdf_generator import build_screening_pdf_bytes
from app.modules.risk.scorer import compute_explainable_risk
from app.modules.validation.validator import validate_document_data
from app.storage.evidence_store import (
    delete_stored_artifact,
    is_supabase_uri,
    read_evidence_bytes,
    read_heatmap_bytes,
    save_evidence_bytes,
)

logger = logging.getLogger(__name__)
_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{3,40}$")


def _validate_safe_id(value: str, label: str = "session_id") -> str:
    if not _SAFE_ID_RE.fullmatch(value or ""):
        raise HTTPException(status_code=400, detail=f"Invalid {label} format.")
    return value


def _assert_within_root(target: Path, root: Path, detail_msg: str) -> Path:
    resolved_target = target.resolve()
    resolved_root = root.resolve()
    if not resolved_target.is_relative_to(resolved_root):
        raise HTTPException(status_code=403, detail=detail_msg)
    return resolved_target


def _validate_upload_bytes(raw_bytes: bytes, filename: str, *, field_label: str = "document") -> tuple[str, str]:
    settings = get_settings()
    if not raw_bytes:
        log_audit_event(
            event_type="UPLOAD_REJECTED",
            status="rejected",
            detail={"reason": "empty_file", "filename": filename, "field": field_label},
        )
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    if len(raw_bytes) > max_bytes:
        log_audit_event(
            event_type="UPLOAD_REJECTED",
            status="rejected",
            detail={"reason": "file_too_large", "size_bytes": len(raw_bytes), "filename": filename, "field": field_label},
        )
        raise HTTPException(status_code=413, detail=f"File exceeds {settings.MAX_UPLOAD_MB} MB limit.")

    ext = Path(filename or "").suffix.lower()
    if ext and ext not in settings.ALLOWED_EXTENSIONS:
        log_audit_event(
            event_type="UPLOAD_REJECTED",
            status="rejected",
            detail={"reason": "unsupported_extension", "extension": ext, "filename": filename, "field": field_label},
        )
        raise HTTPException(
            status_code=415,
            detail=f"Unsupported file extension '{ext}'. Only JPG and PNG images are supported.",
        )

    Image.MAX_IMAGE_PIXELS = settings.MAX_IMAGE_PIXELS
    try:
        with Image.open(io.BytesIO(raw_bytes), formats=list(settings.ALLOWED_PIL_FORMATS)) as img:
            fmt = (img.format or "").upper()
            width, height = img.size
            if width * height > settings.MAX_IMAGE_PIXELS:
                raise HTTPException(status_code=413, detail="Image pixel dimensions exceed safety limit.")
            img.verify()
    except HTTPException:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError) as exc:
        log_audit_event(
            event_type="UPLOAD_REJECTED",
            status="rejected",
            detail={"reason": "corrupt_or_unreadable_image", "error": str(exc), "filename": filename, "field": field_label},
        )
        raise HTTPException(status_code=400, detail="Uploaded file is corrupt or not a readable JPG/PNG image.")

    if fmt not in settings.ALLOWED_PIL_FORMATS:
        log_audit_event(
            event_type="UPLOAD_REJECTED",
            status="rejected",
            detail={"reason": "unsupported_image_format", "detected_format": fmt, "filename": filename, "field": field_label},
        )
        raise HTTPException(
            status_code=415,
            detail=f"Unsupported image format '{fmt}'. Only JPG and PNG images are supported.",
        )

    canonical_ext = ".jpg" if fmt == "JPEG" else ".png"
    return fmt, canonical_ext


validate_upload_bytes = _validate_upload_bytes


async def read_upload_bounded(
    upload: UploadFile,
    *,
    field_label: str = "document",
    max_bytes: int | None = None,
    chunk_size: int = 262144,
) -> bytes:
    """Stream upload in fixed chunks and abort with HTTP 413 before holding oversized bodies in RAM."""
    settings = get_settings()
    limit = max_bytes if max_bytes is not None else (settings.MAX_UPLOAD_MB * 1024 * 1024)
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await upload.read(chunk_size)
        if not chunk:
            break
        total += len(chunk)
        if total > limit:
            log_audit_event(
                event_type="UPLOAD_REJECTED",
                status="rejected",
                detail={
                    "reason": "file_too_large_streaming",
                    "bytes_read": total,
                    "max_bytes": limit,
                    "filename": Path(upload.filename or "upload").name,
                    "field": field_label,
                },
            )
            raise HTTPException(
                status_code=413,
                detail=f"Upload '{field_label}' exceeds {settings.MAX_UPLOAD_MB} MB limit.",
            )
        chunks.append(chunk)
    return b"".join(chunks)


def _save_raw_evidence(session_id: str, sha256_hash: str, canonical_ext: str, raw_bytes: bytes) -> str:
    return save_evidence_bytes(session_id, sha256_hash, canonical_ext, raw_bytes)


async def process_document_upload(
    file: UploadFile,
    doc_category_hint: str = "auto",
    comparison_face: UploadFile | None = None,
    *,
    current_user: AuthenticatedUser | None = None,
) -> ScreeningSessionResponse:
    raw_bytes = await read_upload_bounded(file, field_label="document")
    filename = Path(file.filename or "upload").name
    _validate_upload_bytes(raw_bytes, filename, field_label="document")

    comp_bgr = None
    if comparison_face is not None and (comparison_face.filename or "").strip():
        comp_bytes = await read_upload_bounded(comparison_face, field_label="comparison_face")
        if comp_bytes:
            comp_name = Path(comparison_face.filename or "comparison.jpg").name
            _validate_upload_bytes(comp_bytes, comp_name, field_label="comparison_face")
            comp_bgr = decode_image_bgr(comp_bytes)

    return _process_raw_evidence(
        raw_bytes=raw_bytes,
        filename=filename,
        content_type=file.content_type,
        doc_category_hint=doc_category_hint,
        comp_bgr=comp_bgr,
        current_user=current_user,
    )


def _process_raw_evidence(
    *,
    raw_bytes: bytes,
    filename: str,
    content_type: str | None,
    doc_category_hint: str = "auto",
    comp_bgr=None,
    current_user: AuthenticatedUser | None = None,
) -> ScreeningSessionResponse:
    sha256_hash = hashlib.sha256(raw_bytes).hexdigest()
    session_id = f"SCN-{uuid.uuid4().hex[:12].upper()}"
    _, canonical_ext = _validate_upload_bytes(raw_bytes, filename, field_label="document")
    evidence_path = _save_raw_evidence(session_id, sha256_hash, canonical_ext, raw_bytes)
    actor_name = current_user.username if current_user else "local_operator"
    owner_id = current_user.id if current_user else None

    insert_session_with_audit(
        {
            "id": session_id,
            "status": "PROCESSING",
            "doc_category_hint": doc_category_hint,
            "original_filename": filename,
            "content_type": content_type,
            "file_size_bytes": len(raw_bytes),
            "sha256_hash": sha256_hash,
            "evidence_path": str(evidence_path),
            "created_by_user_id": owner_id,
        },
        actor=actor_name,
        audit_detail={
            "filename": filename,
            "size_bytes": len(raw_bytes),
            "sha256": sha256_hash,
            "doc_category_hint": doc_category_hint,
            "comparison_face_supplied": comp_bgr is not None,
        },
    )

    try:
        metadata = extract_document_metadata(raw_bytes)
        bgr = decode_image_bgr(raw_bytes)
        quality = assess_image_quality(bgr)
        ocr_report = run_ocr_extraction(bgr)

        classification = classify_document_heuristic(ocr_report.raw_text, doc_category_hint=doc_category_hint)
        validation = validate_document_data(
            classification["final_type"],
            ocr_report.raw_text,
            ocr_report.structured_fields,
        )
        registry_res = check_synthetic_registry(
            document_type=classification["final_type"],
            structured_fields=ocr_report.structured_fields,
            validation_report=validation,
            lookup_fn=lookup_registry_by_hash,
        )
        qr_analysis = analyze_qr_and_barcodes(bgr, ocr_report.structured_fields)
        forensics = analyze_document_forensics(
            session_id=session_id,
            raw_bytes=raw_bytes,
            bgr_image=bgr,
            image_format=metadata.image_format,
            exif_present=metadata.exif_present,
            exif_summary=metadata.exif_summary,
            quality_rating=quality.quality_rating,
            ocr_blocks=[b.model_dump() for b in ocr_report.blocks],
        )

        # Phase 3: Face Verification (transient in-memory) & Explainable Risk Engine
        face_res = run_face_verification(bgr, comp_bgr, include_portrait_thumb=True)
        risk_res = compute_explainable_risk(
            quality=quality.model_dump(),
            ocr=ocr_report.model_dump(),
            validation=validation,
            qr_analysis=qr_analysis,
            forensics=forensics,
            face_verification=face_res,
            registry_check=registry_res,
        )

        if ocr_report.ocr_status == "ENGINE_ERROR":
            final_status = "FAILED"
            error_msg = ocr_report.note
            audit_evt = "OCR_FAILED"
            audit_st = "error"
            audit_det = {"note": ocr_report.note}
        else:
            final_status = "COMPLETED"
            error_msg = None
            audit_evt = "SCREENING_COMPLETED"
            audit_st = "success"
            audit_det = {
                "ocr_status": ocr_report.ocr_status,
                "final_type": classification["final_type"],
                "validation_status": validation["overall_status"],
                "forensics_status": forensics["overall_status"],
                "qr_status": qr_analysis["status"],
                "face_status": face_res["execution_status"],
                "registry_status": registry_res["status"],
                "review_priority_score": risk_res["review_priority_score"],
                "risk_category": risk_res["category"],
                "persisted_biometrics": False,
            }

        persist_screening_pipeline_results(
            session_id=session_id,
            metadata={
                "image_format": metadata.image_format,
                "color_mode": metadata.color_mode,
                "exif_present": metadata.exif_present,
                "exif_summary": metadata.exif_summary,
            },
            ocr={
                "engine_name": ocr_report.engine_name,
                "ocr_status": ocr_report.ocr_status,
                "raw_text": ocr_report.raw_text,
                "mean_confidence": ocr_report.mean_confidence,
                "line_count": ocr_report.line_count,
                "blocks": [b.model_dump() for b in ocr_report.blocks],
                "structured_fields": ocr_report.structured_fields,
                "processing_ms": ocr_report.processing_ms,
                "note": ocr_report.note,
            },
            classification=classification,
            validation=validation,
            registry=registry_res,
            forensics=forensics,
            qr_analysis=qr_analysis,
            risk=risk_res,
            face_verification=face_res,
            final_status=final_status,
            image_width=quality.width,
            image_height=quality.height,
            quality=quality.model_dump(),
            error_message=error_msg,
            audit_event_type=audit_evt,
            audit_status=audit_st,
            audit_actor=actor_name,
            audit_detail=audit_det,
        )
    except Exception as exc:
        logger.exception("Screening pipeline failure for session %s", session_id)
        update_session_status(session_id, "FAILED", error_message=type(exc).__name__)
        log_audit_event(
            session_id=session_id,
            event_type="SCREENING_FAILED",
            actor=actor_name,
            status="error",
            detail={"error_type": type(exc).__name__},
        )
        raise HTTPException(
            status_code=500,
            detail="Document processing failed due to an internal processing error.",
        ) from exc

    resp = get_screening_case(session_id, current_user=current_user)
    # Attach transient portrait preview only for the active upload response (never persisted to disk/SQLite)
    if face_res.get("portrait_preview_data_url"):
        resp.face_verification.portrait_preview_data_url = face_res["portrait_preview_data_url"]
    return resp


def override_document_type(
    session_id: str,
    new_doc_type: str,
    *,
    current_user: AuthenticatedUser | None = None,
) -> ScreeningSessionResponse:
    _validate_safe_id(session_id)
    bundle = fetch_session_row(session_id)
    if not bundle:
        raise HTTPException(status_code=404, detail=f"Screening session '{session_id}' not found.")
    if current_user:
        assert_case_access(bundle, current_user, action="write")

    normalized = normalize_doc_type(new_doc_type)
    if normalized not in SUPPORTED_DOC_TYPES and normalized != "auto":
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported document_type '{new_doc_type}'. Choose one of {SUPPORTED_DOC_TYPES}.",
        )

    s = bundle["session"]
    o = bundle["ocr"]
    f = bundle.get("forensics")
    r = bundle.get("risk")

    raw_text = o["raw_text"] if o else ""
    structured = json.loads(o["structured_fields_json"]) if (o and o.get("structured_fields_json")) else {}

    classification = classify_document_heuristic(raw_text, doc_category_hint=normalized)
    upsert_classification_result(session_id, classification)

    validation = validate_document_data(classification["final_type"], raw_text, structured)
    upsert_validation_result(session_id, validation)

    registry_res = check_synthetic_registry(
        document_type=classification["final_type"],
        structured_fields=structured,
        validation_report=validation,
        lookup_fn=lookup_registry_by_hash,
    )
    upsert_registry_result(session_id, registry_res)

    quality_dict = json.loads(s["quality_json"]) if s.get("quality_json") else None
    ocr_dict = {
        "ocr_status": o["ocr_status"],
        "mean_confidence": o["mean_confidence"],
    } if o else None
    forn_dict = json.loads(f["result_json"]) if f and f.get("result_json") else None
    qr_dict = json.loads(f["qr_json"]) if f and f.get("qr_json") else None
    face_dict = json.loads(r["face_summary_json"]) if r and r.get("face_summary_json") else verify_face()

    risk_res = compute_explainable_risk(
        quality=quality_dict,
        ocr=ocr_dict,
        validation=validation,
        qr_analysis=qr_dict,
        forensics=forn_dict,
        face_verification=face_dict,
        registry_check=registry_res,
    )
    upsert_risk_and_face_summary(session_id, risk_res, face_dict)

    update_session_status(session_id, s["status"], doc_category_hint=normalized)
    log_audit_event(
        session_id=session_id,
        event_type="DOCUMENT_TYPE_OVERRIDDEN",
        actor=current_user.username if current_user else "local_operator",
        status="success",
        detail={
            "requested_type": new_doc_type,
            "final_type": classification["final_type"],
            "validation_status": validation["overall_status"],
            "review_priority_score": risk_res["review_priority_score"],
        },
    )
    return get_screening_case(session_id, current_user=current_user)


def submit_human_review(
    session_id: str,
    reviewer: str,
    decision: str,
    notes: str,
    *,
    current_user: AuthenticatedUser | None = None,
) -> HumanReviewItem:
    _validate_safe_id(session_id)
    bundle = fetch_session_row(session_id)
    if not bundle:
        raise HTTPException(status_code=404, detail=f"Screening session '{session_id}' not found.")
    if current_user:
        assert_case_access(bundle, current_user, action="review")
    effective_reviewer = reviewer or (current_user.full_name if current_user else "local_operator")

    saved = insert_human_review(session_id=session_id, reviewer=effective_reviewer, decision=decision, notes=notes)
    log_audit_event(
        session_id=session_id,
        event_type="HUMAN_REVIEW_RECORDED",
        actor=current_user.username if current_user else redact_inline_identifiers(reviewer),
        status="success",
        detail={
            "review_id": saved["id"],
            "decision": decision,
            "notes_length": len(notes or ""),
            "notes_redacted_preview": redact_inline_identifiers(notes)[:120],
        },
    )
    return HumanReviewItem(**saved)


def delete_screening_case(
    session_id: str,
    *,
    current_user: AuthenticatedUser | None = None,
) -> dict[str, str]:
    _validate_safe_id(session_id)
    existing = fetch_session_row(session_id)
    if not existing:
        raise HTTPException(status_code=404, detail=f"Screening session '{session_id}' not found.")
    if current_user:
        assert_case_access(existing, current_user, action="delete")

    ev_str = existing["session"].get("evidence_path")
    hm_str = (existing.get("forensics") or {}).get("heatmap_path")

    # Validate local paths before DB deletion (or validate supabase:// URI syntax)
    settings = get_settings()
    for path_str, allowed_root in (
        (ev_str, settings.EVIDENCE_DIR),
        (hm_str, settings.FORENSICS_DIR),
    ):
        if path_str and not is_supabase_uri(path_str):
            _assert_within_root(
                Path(path_str),
                allowed_root,
                "Refused deletion outside managed workspace storage.",
            )

    deleted = delete_session_row(session_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Screening session '{session_id}' not found.")

    delete_stored_artifact(ev_str, kind="evidence")
    delete_stored_artifact(hm_str, kind="forensics")

    log_audit_event(
        session_id=session_id,
        event_type="CASE_DELETED",
        actor=current_user.username if current_user else "local_operator",
        status="success",
        detail={"deleted_session_id": session_id},
    )
    return {"deleted_session_id": session_id, "status": "deleted"}


def _row_to_response(bundle: dict) -> ScreeningSessionResponse:
    s = bundle["session"]
    o = bundle["ocr"]
    m = bundle["metadata"]
    c = bundle.get("classification")
    v = bundle.get("validation")
    f = bundle.get("forensics")
    r = bundle.get("risk")
    rg = bundle.get("registry")
    revs = bundle.get("reviews") or []

    quality = ImageQualityReport(**json.loads(s["quality_json"])) if s.get("quality_json") else None
    metadata = (
        DocumentMetadataReport(
            image_format=m["image_format"],
            color_mode=m["color_mode"],
            exif_present=bool(m["exif_present"]),
            exif_summary=json.loads(m["exif_summary_json"]) if m.get("exif_summary_json") else {},
        )
        if m
        else None
    )
    ocr = (
        OCRReport(
            engine_name=o["engine_name"],
            ocr_status=o["ocr_status"],
            raw_text=o["raw_text"],
            mean_confidence=o["mean_confidence"],
            line_count=o["line_count"],
            blocks=json.loads(o["blocks_json"]) if o.get("blocks_json") else [],
            structured_fields=json.loads(o["structured_fields_json"]) if o.get("structured_fields_json") else {},
            processing_ms=o["processing_ms"],
            note=o.get("note"),
        )
        if o
        else None
    )

    classification = (
        ClassificationReport(**json.loads(c["result_json"]))
        if c and c.get("result_json")
        else ClassificationReport(**classify_document_heuristic(ocr.raw_text if ocr else "", s["doc_category_hint"]))
    )
    validation = (
        ValidationReport(**json.loads(v["result_json"]))
        if v and v.get("result_json")
        else ValidationReport(**validate_document_data(classification.final_type, ocr.raw_text if ocr else "", ocr.structured_fields if ocr else {}))
    )
    forensics = ForensicsReport(**json.loads(f["result_json"])) if f and f.get("result_json") else ForensicsReport(
        overall_status="NOT_APPLICABLE",
        ela_status="NOT_APPLICABLE",
        disclaimer="Forensic results unavailable for this record.",
    )
    qr_analysis = QRAnalysisReport(**json.loads(f["qr_json"])) if f and f.get("qr_json") else None

    face_dict = json.loads(r["face_summary_json"]) if (r and r.get("face_summary_json")) else verify_face()
    face_report = FaceVerificationReport(**face_dict)

    risk_report_fallback = lambda reg_dict: compute_explainable_risk(
        quality=quality.model_dump() if quality else None,
        ocr=ocr.model_dump() if ocr else None,
        validation=validation.model_dump(),
        qr_analysis=qr_analysis.model_dump() if qr_analysis else None,
        forensics=forensics.model_dump(),
        face_verification=face_report.model_dump(),
        registry_check=reg_dict,
    )
    registry_report = (
        RegistryCheckReport(**json.loads(rg["result_json"]))
        if rg and rg.get("result_json")
        else RegistryCheckReport(
            **check_synthetic_registry(
                document_type=classification.final_type,
                structured_fields=ocr.structured_fields if ocr else {},
                validation_report=validation.model_dump(),
                lookup_fn=lookup_registry_by_hash,
            )
        )
    )
    risk_dict = (
        json.loads(r["result_json"])
        if (r and r.get("result_json"))
        else risk_report_fallback(registry_report.model_dump())
    )
    risk_report = RiskAssessmentReport(**risk_dict)
    ocr_ms = ocr.processing_ms if ocr else 0
    face_ms = face_report.processing_ms or 0

    return ScreeningSessionResponse(
        id=s["id"],
        created_at=s["created_at"],
        updated_at=s["updated_at"],
        status=s["status"],
        doc_category_hint=s["doc_category_hint"],
        original_filename=s["original_filename"],
        content_type=s.get("content_type"),
        file_size_bytes=s["file_size_bytes"],
        sha256_hash=s["sha256_hash"],
        preview_url=f"/api/screenings/{s['id']}/image",
        error_message=s.get("error_message"),
        quality=quality,
        metadata=metadata,
        ocr=ocr,
        classification=classification,
        validation=validation,
        forensics=forensics,
        qr_analysis=qr_analysis,
        face_verification=face_report,
        risk_assessment=risk_report,
        registry_check=registry_report,
        processing_metrics={
            "ocr_ms": ocr_ms,
            "face_ms": face_ms,
            "measured_model_ms": ocr_ms + face_ms,
        },
        created_by_user_id=s.get("created_by_user_id"),
        human_reviews=[HumanReviewItem(**rv) for rv in revs],
    )


def get_screening_case(
    session_id: str,
    *,
    current_user: AuthenticatedUser | None = None,
) -> ScreeningSessionResponse:
    _validate_safe_id(session_id)
    bundle = fetch_session_row(session_id)
    if not bundle:
        raise HTTPException(status_code=404, detail=f"Screening session '{session_id}' not found.")
    if current_user:
        assert_case_access(bundle, current_user, action="read")
    return _row_to_response(bundle)


def get_evidence_content(
    session_id: str,
    *,
    current_user: AuthenticatedUser | None = None,
) -> tuple[Path | bytes, str]:
    _validate_safe_id(session_id)
    meta = fetch_session_artifact_meta(session_id)
    if not meta:
        raise HTTPException(status_code=404, detail=f"Screening session '{session_id}' not found.")
    if current_user:
        assert_case_access({"session": meta}, current_user, action="read")
    ev_path = meta["evidence_path"]
    if is_supabase_uri(ev_path):
        return read_evidence_bytes(ev_path)
    settings = get_settings()
    path = _assert_within_root(
        Path(ev_path),
        settings.EVIDENCE_DIR,
        "Access denied outside managed evidence directory.",
    )
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Preserved evidence file is missing on disk.")
    media_type = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
    return path, media_type


def get_evidence_file(
    session_id: str,
    *,
    current_user: AuthenticatedUser | None = None,
) -> tuple[Path, str]:
    content, media_type = get_evidence_content(session_id, current_user=current_user)
    if not isinstance(content, Path):
        raise HTTPException(status_code=500, detail="Expected local evidence file path.")
    return content, media_type


def get_forensics_heatmap_content(
    session_id: str,
    *,
    current_user: AuthenticatedUser | None = None,
) -> Path | bytes:
    _validate_safe_id(session_id)
    meta = fetch_session_artifact_meta(session_id)
    if not meta:
        raise HTTPException(status_code=404, detail=f"Screening session '{session_id}' not found.")
    if current_user:
        assert_case_access({"session": meta}, current_user, action="read")
    hpath = meta.get("heatmap_path")
    if not hpath:
        raise HTTPException(status_code=404, detail="Forensic heatmap image is not available for this session.")
    if is_supabase_uri(hpath):
        return read_heatmap_bytes(hpath)
    settings = get_settings()
    path = _assert_within_root(
        Path(hpath),
        settings.FORENSICS_DIR,
        "Access denied outside managed forensics directory.",
    )
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Forensic heatmap image is not available for this session.")
    return path


def get_forensics_heatmap_file(
    session_id: str,
    *,
    current_user: AuthenticatedUser | None = None,
) -> Path:
    content = get_forensics_heatmap_content(session_id, current_user=current_user)
    if not isinstance(content, Path):
        raise HTTPException(status_code=500, detail="Expected local heatmap file path.")
    return content


def list_screening_cases(
    limit: int = 25,
    *,
    current_user: AuthenticatedUser | None = None,
) -> list[ScreeningSummaryItem]:
    if current_user and is_restricted_public_demo(current_user):
        from app.modules.demo.library import is_approved_public_demo_case

        rows = fetch_recent_sessions(limit=max(limit, 200), owner_user_id=None)
        filtered = [r for r in rows if is_approved_public_demo_case(r.get("id"), r.get("sha256_hash"))]
        return [ScreeningSummaryItem(**r) for r in filtered[:limit]]

    owner_filter = current_user.id if (current_user and current_user.role == ROLE_OFFICER) else None
    rows = fetch_recent_sessions(limit=limit, owner_user_id=owner_filter)
    return [ScreeningSummaryItem(**r) for r in rows]


def compare_sessions_cross_document(
    session_a_id: str,
    session_b_id: str,
    *,
    current_user: AuthenticatedUser | None = None,
) -> CrossDocumentCompareResponse:
    if session_a_id == session_b_id:
        raise HTTPException(status_code=400, detail="Select two distinct screening cases for cross-document comparison.")
    sess_a = get_screening_case(session_a_id, current_user=current_user).model_dump()
    sess_b = get_screening_case(session_b_id, current_user=current_user).model_dump()
    result = compare_two_documents(sess_a, sess_b)
    log_audit_event(
        session_id=session_a_id,
        event_type="CROSS_DOCUMENT_COMPARED",
        actor=current_user.username if current_user else "local_operator",
        status="success",
        detail={
            "session_a_id": session_a_id,
            "session_b_id": session_b_id,
            "overall_status": result["overall_status"],
            "matched_count": result["matched_count"],
            "inconsistent_count": result["inconsistent_count"],
        },
    )
    return CrossDocumentCompareResponse(**result)


def generate_session_pdf_report(
    session_id: str,
    *,
    redacted: bool = True,
    current_user: AuthenticatedUser | None = None,
) -> bytes:
    _validate_safe_id(session_id)
    bundle = fetch_session_row(session_id)
    if not bundle:
        raise HTTPException(status_code=404, detail=f"Screening session '{session_id}' not found.")
    if current_user:
        assert_case_access(bundle, current_user, action="report")
        if is_restricted_public_demo(current_user):
            redacted = True
    session_resp = _row_to_response(bundle).model_dump()
    settings = get_settings()
    ev_str = bundle["session"].get("evidence_path")
    evidence_path: Path | None = None
    evidence_bytes: bytes | None = None
    if ev_str:
        if is_supabase_uri(ev_str):
            try:
                evidence_bytes, _ = read_evidence_bytes(ev_str)
            except HTTPException:
                evidence_bytes = None
        else:
            evidence_path = _assert_within_root(Path(ev_str), settings.EVIDENCE_DIR, "Invalid evidence path.")

    heatmap_str = (bundle.get("forensics") or {}).get("heatmap_path")
    heatmap_path: Path | None = None
    heatmap_bytes: bytes | None = None
    if heatmap_str:
        if is_supabase_uri(heatmap_str):
            try:
                heatmap_bytes = read_heatmap_bytes(heatmap_str)
            except HTTPException:
                heatmap_bytes = None
        else:
            heatmap_path = _assert_within_root(Path(heatmap_str), settings.FORENSICS_DIR, "Invalid heatmap path.")

    integrity = verify_audit_and_evidence_integrity(
        check_evidence=True,
        single_session_id=session_id,
        preloaded_evidence_bytes=evidence_bytes,
    )

    pdf_bytes = build_screening_pdf_bytes(
        session=session_resp,
        integrity=integrity,
        evidence_path=evidence_path,
        heatmap_path=heatmap_path,
        evidence_bytes=evidence_bytes,
        heatmap_bytes=heatmap_bytes,
        redacted=redacted,
    )
    log_audit_event(
        session_id=session_id,
        event_type="REPORT_EXPORTED",
        actor=current_user.username if current_user else "local_operator",
        status="success",
        detail={"format": "application/pdf", "redacted_thumbnail": redacted, "size_bytes": len(pdf_bytes)},
    )
    return pdf_bytes


def get_demo_sample_asset(sample_id: str, asset: str = "document") -> tuple[Path, str]:
    _validate_safe_id(sample_id, label="sample_id")
    spec = get_demo_sample_spec(sample_id)
    if not spec:
        raise HTTPException(status_code=404, detail=f"Demo sample '{sample_id}' not found.")
    lib_dir = ensure_demo_library()
    if asset == "comparison":
        comp_name = spec.get("comparison_filename")
        if not comp_name:
            raise HTTPException(status_code=404, detail="This demo sample does not have a comparison face image.")
        target = _assert_within_root(lib_dir / comp_name, lib_dir, "Invalid demo sample asset path.")
    else:
        target = _assert_within_root(lib_dir / spec["filename"], lib_dir, "Invalid demo sample asset path.")
    if not target.is_file():
        raise HTTPException(status_code=404, detail="Demo sample asset missing on disk.")
    media = "image/png" if target.suffix.lower() == ".png" else "image/jpeg"
    return target, media


def run_demo_sample(
    sample_id: str,
    *,
    current_user: AuthenticatedUser | None = None,
) -> ScreeningSessionResponse:
    _validate_safe_id(sample_id, label="sample_id")
    spec = get_demo_sample_spec(sample_id)
    if not spec:
        raise HTTPException(status_code=404, detail=f"Demo sample '{sample_id}' not found.")
    lib_dir = ensure_demo_library()
    doc_path = _assert_within_root(lib_dir / spec["filename"], lib_dir, "Invalid demo specimen path.")
    raw_bytes = doc_path.read_bytes()
    comp_bgr = None
    if spec.get("has_comparison_face") and spec.get("comparison_filename"):
        comp_path = _assert_within_root(lib_dir / spec["comparison_filename"], lib_dir, "Invalid demo comparison path.")
        if comp_path.is_file():
            comp_bgr = decode_image_bgr(comp_path.read_bytes())

    return _process_raw_evidence(
        raw_bytes=raw_bytes,
        filename=spec["filename"],
        content_type="image/png" if spec["filename"].lower().endswith(".png") else "image/jpeg",
        doc_category_hint=spec["category"],
        comp_bgr=comp_bgr,
        current_user=current_user,
    )


def _require_demo_mode_and_confirm(confirm: bool, action_label: str, *, always_confirm: bool = False) -> None:
    settings = get_settings()
    if not settings.DEMO_MODE:
        raise HTTPException(
            status_code=403,
            detail=(
                f"Operation '{action_label}' is restricted to isolated demo mode (launch start_demo.bat or set VERIDOC_DEMO_MODE=1) "
                "to protect standard workspace databases."
            ),
        )
    if (always_confirm or count_sessions() > 0) and not confirm:
        raise HTTPException(
            status_code=409,
            detail=f"Explicit confirmation (confirm=true) is required before {action_label}.",
        )


def load_demo_library_pack(
    confirm: bool = False,
    *,
    current_user: AuthenticatedUser | None = None,
) -> list[ScreeningSessionResponse]:
    _require_demo_mode_and_confirm(confirm, "loading demonstration scenarios", always_confirm=False)
    created: list[ScreeningSessionResponse] = []
    for spec in DEMO_SCENARIOS:
        created.append(run_demo_sample(spec["id"], current_user=current_user))
    log_audit_event(
        event_type="DEMO_LIBRARY_LOADED",
        actor=current_user.username if current_user else "local_operator",
        status="success",
        detail={"loaded_count": len(created), "demo_mode": get_settings().DEMO_MODE},
    )
    return created


def reset_demo_workspace(
    confirm: bool = False,
    *,
    current_user: AuthenticatedUser | None = None,
) -> dict[str, Any]:
    _require_demo_mode_and_confirm(confirm, "resetting demonstration workspace", always_confirm=True)
    settings = get_settings()
    paths = clear_sessions_and_return_paths()
    removed_files = 0
    for path_str in paths:
        if not path_str:
            continue
        if is_supabase_uri(path_str):
            kind = "forensics" if "/heatmaps/" in path_str else "evidence"
            if delete_stored_artifact(path_str, kind=kind):
                removed_files += 1
            continue
        p = Path(path_str)
        if not (
            p.resolve().is_relative_to(settings.EVIDENCE_DIR.resolve())
            or p.resolve().is_relative_to(settings.FORENSICS_DIR.resolve())
        ):
            continue
        if p.is_file():
            p.unlink(missing_ok=True)
            removed_files += 1
    log_audit_event(
        event_type="DEMO_WORKSPACE_RESET",
        actor=current_user.username if current_user else "local_operator",
        status="success",
        detail={"removed_files": removed_files, "demo_mode": settings.DEMO_MODE},
    )
    return {"status": "reset", "removed_files": removed_files, "demo_mode": settings.DEMO_MODE}
