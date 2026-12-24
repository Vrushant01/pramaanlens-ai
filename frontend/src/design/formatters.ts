/**
 * Operator-friendly label formatters for backend enum values.
 * Underlying API values are always preserved cleanly for requests and debugging tooltips.
 */

const STATUS_LABELS: Record<string, string> = {
  // Risk & priority categories
  'NO ANOMALIES DETECTED IN COMPLETED CHECKS': 'No Anomalies Detected',
  'REVIEW REQUIRED': 'Review Required',
  'HIGH REVIEW PRIORITY': 'High Review Priority',
  'INSUFFICIENT EVIDENCE': 'Insufficient Evidence',

  // Validation & Forensics
  CHECKS_PASSED: 'Checks Passed',
  WARNINGS: 'Warnings Found',
  FAILED_CHECKS: 'Checks Failed',
  ANOMALIES_DETECTED: 'Anomalies Detected',
  NO_STRONG_ANOMALIES: 'No Strong Anomalies',
  INCONCLUSIVE: 'Inconclusive',
  NOT_APPLICABLE: 'Not Applicable',
  NOT_RUN: 'Not Run',
  PRELIMINARY_REGION_FOUND: 'Preliminary Ink Region',
  PASS: 'Passed',
  WARN: 'Warning',
  FAIL: 'Failed',
  ANOMALY: 'Anomaly Flagged',

  SUCCESS: 'Success',

  // OCR statuses
  LOW_TEXT: 'Sparse / Low-Confidence Text',
  NO_TEXT_DETECTED: 'No Text Detected',
  ENGINE_ERROR: 'OCR Engine Error',

  // Face comparison & challenge
  MATCH_CANDIDATE: 'High Similarity Candidate',
  MISMATCH_CANDIDATE: 'Low Similarity Mismatch',
  NO_DOCUMENT_FACE: 'No Document Portrait',
  NO_COMPARISON_FACE: 'No Comparison Face',
  MULTIPLE_COMPARISON_FACES: 'Multiple Faces Detected',
  PRELIMINARY_CHALLENGE_COMPLETED: 'Preliminary Check Completed',
  CANCELLED: 'Cancelled',
  TIMEOUT: 'Timed Out',

  // Synthetic Registry & Cross-Document
  MATCH: 'Consistent Match',
  CONFLICT: 'Conflict Detected',
  NOT_FOUND: 'Not in Demo Registry',
  NOT_CHECKED: 'Not Checked',
  CONSISTENT: 'Consistent',
  INCONSISTENT: 'Inconsistent Fields',
  INSUFFICIENT_DATA: 'Insufficient Data',
  UNAVAILABLE: 'Unavailable',

  // Human review decisions & roles / auth events
  CLEARED_FOR_ACCEPTANCE: 'Cleared for Acceptance',
  SECONDARY_REVIEW: 'Secondary Review Requested',
  ESCALATED: 'Escalated to Supervisor',
  administrator: 'Administrator',
  screening_officer: 'Screening Officer',
  reviewer: 'Reviewer',
  AUTH_LOGIN_SUCCESS: 'User Signed In',
  AUTH_LOGIN_FAILED: 'Failed Sign-In Attempt',
  AUTH_RATE_LIMITED: 'Login Rate-Limited',
  AUTH_LOGOUT: 'User Signed Out',
  AUTH_PASSWORD_CHANGED: 'Password Changed',
  AUTH_PASSWORD_CHANGE_FAILED: 'Password Change Denied',
  ADMIN_BOOTSTRAPPED: 'Administrator Bootstrapped',
  DEMO_ACCOUNTS_BOOTSTRAPPED: 'Demo Accounts Initialized',
  USER_CREATED: 'User Account Created',
  USER_STATUS_CHANGED: 'Account Status Updated',
  USER_ROLE_CHANGED: 'User Role Updated',
  USER_PASSWORD_RESET: 'Temporary Password Issued',
};

export function formatOcrStatus(value: string | null | undefined): string {
  return value?.trim().toUpperCase() === 'SUCCESS' ? 'Readable Text Extracted' : formatStatusLabel(value);
}

export function formatStatusLabel(value: string | null | undefined): string {
  if (!value) return 'Unknown';
  const trimmed = value.trim();
  const mapped = STATUS_LABELS[trimmed] ?? STATUS_LABELS[trimmed.toUpperCase()];
  if (mapped) return mapped;
  return trimmed
    .replace(/_/g, ' ')
    .toLowerCase()
    .replace(/\b\w/g, (ch) => ch.toUpperCase());
}

const DOC_TYPE_LABELS: Record<string, string> = {
  auto: 'Auto-Detect',
  passport: 'Passport',
  visa: 'Visa',
  aadhaar: 'National ID (Aadhaar)',
  pan: 'Tax ID (PAN)',
  driving_license: 'Driving Licence',
  permit: 'Permit',
  unknown: 'Unknown Document',
};

export function formatDocTypeLabel(value: string | null | undefined): string {
  if (!value) return 'Unknown Document';
  const key = value.trim().toLowerCase();
  return DOC_TYPE_LABELS[key] ?? formatStatusLabel(value);
}

export function formatTimestampLocal(isoString: string | null | undefined): string {
  if (!isoString) return '—';
  const parsed = new Date(isoString);
  if (Number.isNaN(parsed.getTime())) return isoString;
  return parsed.toLocaleString(undefined, {
    year: 'numeric',
    month: 'short',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: true,
  });
}
