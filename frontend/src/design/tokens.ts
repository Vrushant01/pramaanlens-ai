export const APP_BRAND_NAME = 'PramaanLens AI';
export const APP_BRAND_SUBTITLE = 'Document Intelligence & Forensics';
export const APP_BRAND_TAGLINE = 'Verify with intelligence. Review with confidence.';

export type PageId =
  | 'overview'
  | 'new-screening'
  | 'screening-results'
  | 'forensic-lab'
  | 'cross-compare'
  | 'cases'
  | 'audit-health'
  | 'admin-users';

export const PAGE_META: Record<PageId, { title: string; subtitle: string; breadcrumb: string }> = {
  overview: {
    title: 'Operational Overview',
    subtitle: 'Live screening volume, priority distribution, and engine readiness from active storage.',
    breadcrumb: 'Overview',
  },
  'new-screening': {
    title: 'New Screening',
    subtitle: 'Guided evidence intake: preserve raw bytes, run optional facial comparison, and inspect findings.',
    breadcrumb: 'New Screening',
  },
  'screening-results': {
    title: 'Screening Results',
    subtitle: 'Split-panel evidence inspection, validation findings, facial similarity, and officer review.',
    breadcrumb: 'Screening Results',
  },
  'forensic-lab': {
    title: 'Forensic Lab',
    subtitle: 'Interactive ELA/noise-residual comparison, overlay opacity, zoom/pan, and metadata audit.',
    breadcrumb: 'Forensic Lab',
  },
  'cross-compare': {
    title: 'Cross-Document Consistency',
    subtitle: 'Compare extracted identity fields across two operator-selected demonstration documents.',
    breadcrumb: 'Cross-Document Check',
  },
  cases: {
    title: 'Case Management',
    subtitle: 'Searchable screening history with non-PII summaries and confirmed case deletion.',
    breadcrumb: 'Cases',
  },
  'audit-health': {
    title: 'Audit & System Health',
    subtitle: 'Local SHA-256 audit hash-chain verification, evidence integrity, and ONNX engine status.',
    breadcrumb: 'Audit & System Health',
  },
  'admin-users': {
    title: 'User & Role Management',
    subtitle: 'Create accounts, assign roles, activate or deactivate access, and issue password resets.',
    breadcrumb: 'Administration',
  },
};

export type SemanticTone = 'success' | 'warning' | 'danger' | 'neutral' | 'teal';

export function toneForStatus(status: string | null | undefined): SemanticTone {
  const s = (status || '').toUpperCase();
  if (
    [
      'PASS',
      'CHECKS_PASSED',
      'NO_STRONG_ANOMALIES',
      'MATCH',
      'MATCH_CANDIDATE',
      'NO ANOMALIES DETECTED IN COMPLETED CHECKS',
      'PRELIMINARY_CHALLENGE_COMPLETED',
      'VERIFIED',
      'CLEARED_FOR_ACCEPTANCE',
      'SUCCESS',
      'OK',
      'ACTIVE',
      'CONSISTENT',
      'ADMINISTRATOR',
    ].includes(s)
  ) {
    return 'success';
  }
  if (
    [
      'FAIL',
      'FAILED',
      'FAILED_CHECKS',
      'ANOMALY',
      'ANOMALIES_DETECTED',
      'MISMATCH',
      'MISMATCH_CANDIDATE',
      'CONFLICT',
      'INCONSISTENT',
      'HIGH REVIEW PRIORITY',
      'INTEGRITY_FAILURE',
      'ESCALATED',
      'ENGINE_ERROR',
      'DEACTIVATED',
      'BLOCKED',
      'DENIED',
    ].includes(s)
  ) {
    return 'danger';
  }
  if (
    [
      'WARN',
      'WARNINGS',
      'INCONCLUSIVE',
      'NOT_FOUND',
      'INSUFFICIENT_DATA',
      'REVIEW REQUIRED',
      'INSUFFICIENT EVIDENCE',
      'PRELIMINARY_REGION_FOUND',
      'MULTIPLE_COMPARISON_FACES',
      'SECONDARY_REVIEW',
      'LOW_TEXT',
      'NO_TEXT_DETECTED',
      'TIMEOUT',
    ].includes(s)
  ) {
    return 'warning';
  }
  return 'neutral';
}

export const TONE_CLASSES: Record<SemanticTone, string> = {
  success: 'bg-[#ECFDF5] text-[#047857] border-[#A7F3D0]',
  warning: 'bg-[#FFFBEB] text-[#B45309] border-[#FDE68A]',
  danger: 'bg-[#FEF2F2] text-[#B91C1C] border-[#FECACA]',
  teal: 'bg-[#F3F2FF] text-[#3730A3] border-[#C7D2FE]',
  neutral: 'bg-[#F1F5F9] text-[#334155] border-[#E6E5EF]',
};
