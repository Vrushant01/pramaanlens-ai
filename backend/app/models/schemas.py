"""Pydantic API schemas for Phase 1–3 Document Screening."""
from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field


ProcessingStatus = Literal["UPLOADED", "PROCESSING", "COMPLETED", "FAILED"]
OCRStatus = Literal["SUCCESS", "LOW_TEXT", "NO_TEXT_DETECTED", "ENGINE_ERROR"]


class ImageQualityReport(BaseModel):
    width: int
    height: int
    megapixels: float
    aspect_ratio: float
    laplacian_blur_variance: float
    mean_brightness: float
    contrast_stddev: float
    quality_rating: Literal["good", "fair", "poor"]
    warnings: list[str] = Field(default_factory=list)


class DocumentMetadataReport(BaseModel):
    image_format: str
    color_mode: str | None = None
    exif_present: bool
    exif_summary: dict[str, Any] = Field(default_factory=dict)


class OCRTextBlock(BaseModel):
    text: str
    confidence: float
    bbox: list[list[float]] = Field(default_factory=list)


class OCRReport(BaseModel):
    engine_name: str
    ocr_status: OCRStatus
    raw_text: str
    mean_confidence: float
    line_count: int
    blocks: list[OCRTextBlock] = Field(default_factory=list)
    structured_fields: dict[str, Any] = Field(default_factory=dict)
    processing_ms: int
    note: str | None = None


class ClassificationReport(BaseModel):
    module: str = "document_classification"
    status: str = "completed"
    detected_type: str
    final_type: str
    operator_hint: str
    manual_override_applied: bool
    classification_source: str
    ml_classifier_used: bool = False
    confidence: float
    scores: dict[str, int] = Field(default_factory=dict)
    evidence: dict[str, list[str]] = Field(default_factory=dict)
    note: str


class ValidationFinding(BaseModel):
    rule_name: str
    status: str
    evidence: str
    severity: str
    explanation: str


class ValidationReport(BaseModel):
    module: str = "document_validation"
    status: str = "completed"
    document_type: str
    overall_status: str
    checks_passed: int
    checks_failed: int
    checks_warned: int
    mrz_detected: bool
    mrz: dict[str, Any] | None = None
    findings: list[ValidationFinding] = Field(default_factory=list)
    format_consistency_note: str


class ForensicsReport(BaseModel):
    module: str = "image_forensics"
    status: str = "completed"
    overall_status: str
    ela_status: str
    ela_mean: float | None = None
    ela_max: float | None = None
    heatmap_kind: str | None = None
    heatmap_url: str | None = None
    copy_move: dict[str, Any] = Field(default_factory=dict)
    metadata_anomalies: dict[str, Any] = Field(default_factory=dict)
    portrait_consistency: dict[str, Any] = Field(default_factory=dict)
    text_consistency: dict[str, Any] = Field(default_factory=dict)
    stamp_analysis: dict[str, Any] = Field(default_factory=dict)
    suspicious_regions: list[dict[str, Any]] = Field(default_factory=list)
    findings: list[dict[str, Any]] = Field(default_factory=list)
    signal_breakdown: list[dict[str, Any]] = Field(default_factory=list)
    unavailable_or_inconclusive: list[dict[str, Any]] = Field(default_factory=list)
    compression_quality_context: dict[str, Any] = Field(default_factory=dict)
    disclaimer: str


class QRAnalysisReport(BaseModel):
    status: str
    codes_detected: int
    codes: list[dict[str, Any]] = Field(default_factory=list)
    comparisons: list[dict[str, Any]] = Field(default_factory=list)
    digital_signature_verified: bool = False
    note: str


class FaceVerificationReport(BaseModel):
    module: str = "face_verification"
    status: str = "completed"
    execution_status: str
    model_name: str
    attempted: bool
    document_face_found: bool = False
    document_face_count: int = 0
    document_face_quality: dict[str, Any] | None = None
    comparison_face_found: bool = False
    comparison_face_count: int = 0
    comparison_face_quality: dict[str, Any] | None = None
    similarity: float | None = None
    reference_match_threshold: float = 0.45
    reference_mismatch_threshold: float = 0.30
    quality_warnings: list[str] = Field(default_factory=list)
    portrait_preview_data_url: str | None = None
    persisted_biometrics: bool = False
    processing_ms: int = 0
    explanation: str
    disclaimer: str


class RiskContribution(BaseModel):
    signal: str
    label: str
    applicable: bool
    raw_risk: float | None = None
    weight: float
    effective_weight: float
    weighted_points: float
    status: str
    explanation: str


class RiskAssessmentReport(BaseModel):
    module: str = "risk_assessment"
    status: str = "completed"
    review_priority_score: int
    category: str
    evidence_completeness: dict[str, Any]
    contributions: list[RiskContribution] = Field(default_factory=list)
    failed_checks: list[str] = Field(default_factory=list)
    unavailable_checks: list[str] = Field(default_factory=list)
    explanations: list[str] = Field(default_factory=list)
    recommended_action: str
    disclaimer: str


class HumanReviewItem(BaseModel):
    id: int
    session_id: str
    reviewer: str
    decision: str
    notes: str
    created_at: str


class HumanReviewRequest(BaseModel):
    reviewer: str = Field(default="local_operator", min_length=1, max_length=80)
    decision: Literal["CLEARED_FOR_ACCEPTANCE", "SECONDARY_REVIEW", "ESCALATED"]
    notes: str = Field(default="", max_length=1000)


class DocumentTypeOverrideRequest(BaseModel):
    document_type: str = Field(..., min_length=2, max_length=32)


class RegistryFieldComparison(BaseModel):
    field: str
    extracted_value: str
    registry_value: str
    status: str


class RegistryCheckReport(BaseModel):
    module: str = "synthetic_registry"
    status: str
    document_type: str
    masked_identifier: str | None = None
    keyed_lookup_hash: str | None = None
    record_id: str | None = None
    synthetic_document_status: str | None = None
    field_comparisons: list[RegistryFieldComparison] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)
    explanation: str
    disclaimer: str


class CrossDocumentCompareRequest(BaseModel):
    session_a_id: str = Field(..., min_length=4, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    session_b_id: str = Field(..., min_length=4, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")


class CrossDocumentCheckItem(BaseModel):
    field: str
    doc_a_value: str
    doc_b_value: str
    status: str
    detail: str


class CrossDocumentCompareResponse(BaseModel):
    session_a: dict[str, Any]
    session_b: dict[str, Any]
    overall_status: str
    matched_count: int
    inconsistent_count: int
    unavailable_count: int
    comparisons: list[CrossDocumentCheckItem] = Field(default_factory=list)
    summary: str
    note: str


class DemoActionRequest(BaseModel):
    confirm: bool = False


class DemoSampleItem(BaseModel):
    id: str
    title: str
    category: str
    specimen_kind: str = "original"
    suite: str = "core"
    filename: str
    expected_outcome: str
    description: str
    has_comparison_face: bool
    image_url: str
    comparison_image_url: str | None = None


class ScreeningSessionResponse(BaseModel):
    id: str
    created_at: str
    updated_at: str
    status: ProcessingStatus
    doc_category_hint: str
    original_filename: str
    content_type: str | None = None
    file_size_bytes: int
    sha256_hash: str
    preview_url: str
    error_message: str | None = None
    quality: ImageQualityReport | None = None
    metadata: DocumentMetadataReport | None = None
    ocr: OCRReport | None = None
    classification: ClassificationReport
    validation: ValidationReport
    forensics: ForensicsReport
    qr_analysis: QRAnalysisReport | None = None
    face_verification: FaceVerificationReport
    risk_assessment: RiskAssessmentReport
    registry_check: RegistryCheckReport | None = None
    processing_metrics: dict[str, Any] = Field(default_factory=dict)
    created_by_user_id: str | None = None
    human_reviews: list[HumanReviewItem] = Field(default_factory=list)
    authenticity_disclaimer: str = (
        "Heuristic document screening aid only. Combines OCR, format validation, forensics, and optional facial similarity "
        "into a review-priority score; a human officer remains responsible for all final decisions."
    )


class ScreeningSummaryItem(BaseModel):
    id: str
    created_at: str
    status: ProcessingStatus
    doc_category_hint: str
    original_filename: str
    file_size_bytes: int
    sha256_hash: str
    ocr_status: str | None = None
    mean_confidence: float | None = None
    line_count: int | None = None
    detected_document_type: str | None = None
    validation_status: str | None = None
    forensics_status: str | None = None
    review_priority_score: int | None = None
    risk_category: str | None = None
    registry_status: str | None = None
    created_by_user_id: str | None = None


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=64)
    password: str = Field(..., min_length=1, max_length=128)


class BootstrapAdminRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=64)
    full_name: str = Field(default="System Administrator", min_length=1, max_length=100)
    password: str = Field(..., min_length=10, max_length=128)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=10, max_length=128)


class AdminCreateUserRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=64)
    full_name: str = Field(..., min_length=1, max_length=100)
    role: Literal["administrator", "screening_officer", "reviewer"]
    password: str = Field(..., min_length=10, max_length=128)
    is_active: bool = True


class AdminUpdateStatusRequest(BaseModel):
    is_active: bool


class AdminUpdateRoleRequest(BaseModel):
    role: Literal["administrator", "screening_officer", "reviewer"]


class AdminResetPasswordRequest(BaseModel):
    temporary_password: str = Field(..., min_length=10, max_length=128)


class UserPublicItem(BaseModel):
    id: str
    username: str
    full_name: str
    role: str
    is_active: bool
    must_change_password: bool = False
    is_demo: bool = False
    created_at: str | None = None
    last_login_at: str | None = None


class AuditEventItem(BaseModel):
    id: int
    seq_index: int | None = None
    prev_hash: str | None = None
    event_hash: str | None = None
    session_id: str | None = None
    event_type: str
    actor: str
    status: str
    detail: dict[str, Any] = Field(default_factory=dict)
    created_at: str
