export type ProcessingStatus = 'UPLOADED' | 'PROCESSING' | 'COMPLETED' | 'FAILED';
export type OCRStatus = 'SUCCESS' | 'LOW_TEXT' | 'NO_TEXT_DETECTED' | 'ENGINE_ERROR';

export interface ImageQualityReport {
  width: number;
  height: number;
  megapixels: number;
  aspect_ratio: number;
  laplacian_blur_variance: number;
  mean_brightness: number;
  contrast_stddev: number;
  quality_rating: 'good' | 'fair' | 'poor';
  warnings: string[];
}

export interface DocumentMetadataReport {
  image_format: string;
  color_mode: string | null;
  exif_present: boolean;
  exif_summary: Record<string, unknown>;
}

export interface OCRTextBlock {
  text: string;
  confidence: number;
  bbox: number[][];
}

export interface OCRReport {
  engine_name: string;
  ocr_status: OCRStatus;
  raw_text: string;
  mean_confidence: number;
  line_count: number;
  blocks: OCRTextBlock[];
  structured_fields: Record<string, unknown>;
  processing_ms: number;
  note: string | null;
}

export interface ClassificationReport {
  module: string;
  status: string;
  detected_type: string;
  final_type: string;
  operator_hint: string;
  manual_override_applied: boolean;
  classification_source: string;
  ml_classifier_used: boolean;
  confidence: number;
  scores: Record<string, number>;
  evidence: Record<string, string[]>;
  note: string;
}

export interface ValidationFinding {
  rule_name: string;
  status: string;
  evidence: string;
  severity: string;
  explanation: string;
}

export interface MRZFieldCheck {
  name: string;
  value: string;
  printed_check_digit: string | number | null;
  computed_check_digit: number | null;
  valid: boolean;
  note?: string | null;
}

export interface ValidationReport {
  module: string;
  status: string;
  document_type: string;
  overall_status: string;
  checks_passed: number;
  checks_failed: number;
  checks_warned: number;
  mrz_detected: boolean;
  mrz: {
    detected?: boolean;
    format?: string;
    document_code?: string;
    issuing_state?: string;
    surname?: string;
    given_names?: string;
    document_number?: string;
    nationality?: string;
    sex?: string;
    date_of_birth?: string;
    date_of_expiry?: string;
    raw_lines?: string[];
    fields?: MRZFieldCheck[];
    composite_check?: {
      printed_check_digit: string | number | null;
      computed_check_digit: number | null;
      valid: boolean;
    } | null;
  } | null;
  findings: ValidationFinding[];
  format_consistency_note: string;
}

export interface SuspiciousRegion {
  bbox: number[];
  source: string;
  reason: string;
  area_ratio?: number;
  mean_error?: number;
}

export interface ForensicsReport {
  module: string;
  status: string;
  overall_status: string;
  ela_status: string;
  ela_mean: number | null;
  ela_max: number | null;
  heatmap_kind: string | null;
  heatmap_url: string | null;
  copy_move: {
    status?: string;
    match_count?: number;
    note?: string;
  };
  metadata_anomalies: {
    status?: string;
    editor_signatures?: string[];
    flags?: string[];
    note?: string;
  };
  portrait_consistency: {
    status?: string;
    face_detected?: boolean;
    portrait_bbox?: number[];
    noise_ratio?: number;
    portrait_ela_mean?: number | null;
    background_ela_mean?: number | null;
    ela_ratio?: number | null;
    note?: string;
  };
  text_consistency: {
    status?: string;
    blocks_analyzed?: number;
    anomalous_blocks?: { text: string; bbox: number[]; reason: string }[];
    note?: string;
  };
  stamp_analysis: {
    status?: string;
    candidate_stamps?: number;
    note?: string;
    limitation?: string;
  };
  suspicious_regions: SuspiciousRegion[];
  findings: { check: string; status: string; explanation: string }[];
  signal_breakdown?: {
    signal_id: string;
    check: string;
    status: string;
    applicable: boolean;
    localized_region_count: number;
    confidence_caveat: string;
    metrics: Record<string, unknown>;
    explanation: string;
  }[];
  unavailable_or_inconclusive?: { check: string; status: string; reason: string }[];
  compression_quality_context?: {
    image_format?: string;
    quality_rating?: string;
    ela_applicable?: boolean;
    learned_model_note?: string;
    interpretation_guidance?: string;
  };
  disclaimer: string;
}

export interface RegistryFieldComparison {
  field: string;
  extracted_value: string;
  registry_value: string;
  status: string;
}

export interface RegistryCheckReport {
  module: string;
  status: string;
  document_type: string;
  masked_identifier: string | null;
  keyed_lookup_hash: string | null;
  record_id: string | null;
  synthetic_document_status: string | null;
  field_comparisons: RegistryFieldComparison[];
  conflicts: string[];
  explanation: string;
  disclaimer: string;
}

export interface CrossDocumentCheckItem {
  field: string;
  doc_a_value: string;
  doc_b_value: string;
  status: string;
  detail: string;
}

export interface CrossDocumentCompareResponse {
  session_a: { id: string; document_type: string; masked_identifier: string | null };
  session_b: { id: string; document_type: string; masked_identifier: string | null };
  overall_status: string;
  matched_count: number;
  inconsistent_count: number;
  unavailable_count: number;
  comparisons: CrossDocumentCheckItem[];
  summary: string;
  note: string;
}

export interface DemoSampleItem {
  id: string;
  title: string;
  category: string;
  specimen_kind?: string;
  suite?: string;
  filename: string;
  expected_outcome: string;
  description: string;
  has_comparison_face: boolean;
  image_url: string;
  comparison_image_url: string | null;
}

export interface QRAnalysisReport {
  status: string;
  codes_detected: number;
  codes: { format: string; raw_payload: string; parsed: Record<string, unknown> }[];
  comparisons: { field: string; qr_value: string; matches_ocr: boolean; status: string; explanation: string }[];
  digital_signature_verified: boolean;
  note: string;
}

export interface FaceVerificationReport {
  module: string;
  status: string;
  execution_status: string;
  model_name: string;
  attempted: boolean;
  document_face_found: boolean;
  document_face_count: number;
  document_face_quality?: Record<string, unknown> | null;
  comparison_face_found: boolean;
  comparison_face_count: number;
  comparison_face_quality?: Record<string, unknown> | null;
  similarity: number | null;
  reference_match_threshold: number;
  reference_mismatch_threshold: number;
  quality_warnings: string[];
  portrait_preview_data_url: string | null;
  persisted_biometrics: boolean;
  processing_ms: number;
  explanation: string;
  disclaimer: string;
}

export interface RiskContribution {
  signal: string;
  label: string;
  applicable: boolean;
  raw_risk: number | null;
  weight: number;
  effective_weight: number;
  weighted_points: number;
  status: string;
  explanation: string;
}

export interface RiskAssessmentReport {
  module: string;
  status: string;
  review_priority_score: number;
  category: string;
  evidence_completeness: {
    completed_signals: number;
    total_signals: number;
    ratio: number;
    label: string;
  };
  contributions: RiskContribution[];
  failed_checks: string[];
  unavailable_checks: string[];
  explanations: string[];
  recommended_action: string;
  disclaimer: string;
}

export interface HumanReviewItem {
  id: number;
  session_id: string;
  reviewer: string;
  decision: string;
  notes: string;
  created_at: string;
}

export interface ScreeningSession {
  id: string;
  created_at: string;
  updated_at: string;
  status: ProcessingStatus;
  doc_category_hint: string;
  original_filename: string;
  content_type: string | null;
  file_size_bytes: number;
  sha256_hash: string;
  preview_url: string;
  error_message: string | null;
  quality: ImageQualityReport | null;
  metadata: DocumentMetadataReport | null;
  ocr: OCRReport | null;
  classification: ClassificationReport;
  validation: ValidationReport;
  forensics: ForensicsReport;
  qr_analysis: QRAnalysisReport | null;
  face_verification: FaceVerificationReport;
  risk_assessment: RiskAssessmentReport;
  registry_check?: RegistryCheckReport | null;
  processing_metrics?: { ocr_ms?: number; face_ms?: number; measured_model_ms?: number };
  human_reviews: HumanReviewItem[];
  authenticity_disclaimer: string;
}

export interface ScreeningSummary {
  id: string;
  created_at: string;
  status: ProcessingStatus;
  doc_category_hint: string;
  original_filename: string;
  file_size_bytes: number;
  sha256_hash: string;
  ocr_status: string | null;
  mean_confidence: number | null;
  line_count: number | null;
  detected_document_type: string | null;
  validation_status: string | null;
  forensics_status: string | null;
  review_priority_score: number | null;
  risk_category: string | null;
  registry_status?: string | null;
}

export interface AuditEvent {
  id: number;
  seq_index: number | null;
  prev_hash: string | null;
  event_hash: string | null;
  session_id: string | null;
  event_type: string;
  actor: string;
  status: string;
  detail: Record<string, unknown>;
  created_at: string;
}

export interface IntegrityCheckResult {
  valid: boolean;
  storage_type: string;
  chain_valid: boolean;
  total_audit_events: number;
  genesis_hash?: string;
  latest_hash?: string;
  broken_at_event_id: number | null;
  broken_reason: string | null;
  evidence_files_checked: number;
  evidence_mismatches: { session_id: string; reason: string }[];
}

export interface ChallengeStartResult {
  challenge_id: string;
  prompt_code: string;
  instruction: string;
  timeout_seconds: number;
}

export interface ChallengeEvalResult {
  challenge_id: string;
  experimental: boolean;
  status: string;
  prompt_code?: string;
  explanation: string;
  disclaimer: string;
  landmark_shift?: number;
  scale_ratio?: number;
  frame_continuity_similarity?: number;
}

export interface EvidenceVerifyResult {
  session_id: string;
  valid: boolean;
  expected_sha256?: string;
  actual_sha256?: string;
  reason: string;
}

export type UserRole = 'administrator' | 'screening_officer' | 'reviewer';

export interface UserPublicItem {
  id: string;
  username: string;
  full_name: string;
  role: UserRole;
  is_active: boolean;
  must_change_password: boolean;
  is_demo: boolean;
  created_at?: string | null;
  last_login_at?: string | null;
}

export interface PublicDemoAccount {
  role: UserRole;
  title: string;
  username: string;
  password: string;
}

export interface PublicDemoAutofill {
  enabled: boolean;
  accounts?: PublicDemoAccount[];
}

export interface BootstrapStatus {
  bootstrap_required: boolean;
  web_bootstrap_enabled?: boolean;
  cli_bootstrap_required?: boolean;
  demo_mode: boolean;
  user_count: number;
  authenticated?: boolean;
  public_demo?: PublicDemoAutofill;
}

export interface HealthStatus {
  status: string;
  brand_name?: string;
  subtitle?: string;
  tagline?: string;
  app: string;
  version: string;
  phase: string;
  demo_mode?: boolean;
  uploads_enabled?: boolean;
  storage_backend?: string;
  auth?: {
    bootstrap_required: boolean;
    authenticated: boolean;
  };
  ocr: { engine: string; available: boolean; onnxruntime_version?: string; error?: string };
  face_models: {
    available: boolean;
    status: string;
    reason?: string;
    models?: Record<string, { sha256: string; license: string; verified: boolean }>;
  };
  modules: Record<string, string>;
}
