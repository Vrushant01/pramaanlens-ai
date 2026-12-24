import type {
  AuditEvent,
  BootstrapStatus,
  ChallengeEvalResult,
  ChallengeStartResult,
  CrossDocumentCompareResponse,
  DemoSampleItem,
  EvidenceVerifyResult,
  HealthStatus,
  HumanReviewItem,
  IntegrityCheckResult,
  ScreeningSession,
  ScreeningSummary,
  UserPublicItem,
  UserRole,
} from './types';

let memoryCsrfToken: string | null = null;

function readCsrfCookie(): string | null {
  if (typeof document === 'undefined') return null;
  const match = document.cookie.match(/(?:^|;\s*)pramaanlens_csrf=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : null;
}

export function setCsrfToken(token: string | null): void {
  memoryCsrfToken = token;
}

async function apiFetch(input: RequestInfo | URL, init: RequestInit = {}): Promise<Response> {
  const method = (init.method || 'GET').toUpperCase();
  const headers = new Headers(init.headers || {});
  if (['POST', 'PATCH', 'PUT', 'DELETE'].includes(method)) {
    const csrf = readCsrfCookie() || memoryCsrfToken;
    if (csrf && !headers.has('X-CSRF-Token')) {
      headers.set('X-CSRF-Token', csrf);
    }
  }
  const response = await fetch(input, {
    ...init,
    headers,
    credentials: 'include',
  }).catch((error) => {
    if (error instanceof TypeError) throw new Error('Connection lost. Check the server and refresh before trying again.');
    throw error;
  });
  if (response.status >= 500 && !response.headers.get('content-type')?.includes('application/json')) {
    throw new Error('Service unavailable. Check the server and refresh.');
  }
  return response;
}

async function parseJsonOrThrow<T>(res: Response): Promise<T> {
  const payload = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = (payload as { detail?: string }).detail || `HTTP ${res.status}`;
    throw new Error(detail);
  }
  return payload as T;
}

// --- Auth & Admin ---

export async function fetchBootstrapStatus(): Promise<BootstrapStatus> {
  const res = await apiFetch('/api/auth/bootstrap-status');
  return parseJsonOrThrow<BootstrapStatus>(res);
}

export async function bootstrapFirstAdmin(payload: {
  username: string;
  full_name: string;
  password: string;
}): Promise<UserPublicItem> {
  const res = await apiFetch('/api/auth/bootstrap', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  return parseJsonOrThrow<UserPublicItem>(res);
}

export async function loginAccount(username: string, password: string): Promise<{
  user: UserPublicItem;
  csrf_token: string;
  expires_at: string;
}> {
  const res = await apiFetch('/api/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password }),
  });
  const data = await parseJsonOrThrow<{
    user: UserPublicItem;
    csrf_token: string;
    expires_at: string;
  }>(res);
  setCsrfToken(data.csrf_token);
  return data;
}

export async function logoutAccount(): Promise<void> {
  try {
    const res = await apiFetch('/api/auth/logout', { method: 'POST' });
    if (!res.ok && res.status !== 401) {
      await parseJsonOrThrow<unknown>(res);
    }
  } finally {
    setCsrfToken(null);
  }
}

export async function fetchCurrentUser(): Promise<UserPublicItem> {
  const res = await apiFetch('/api/auth/me');
  return parseJsonOrThrow<UserPublicItem>(res);
}

export async function changeOwnPassword(currentPassword: string, newPassword: string): Promise<void> {
  const res = await apiFetch('/api/auth/change-password', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
  });
  await parseJsonOrThrow<unknown>(res);
}

export async function fetchAdminUsers(): Promise<UserPublicItem[]> {
  const res = await apiFetch('/api/admin/users');
  return parseJsonOrThrow<UserPublicItem[]>(res);
}

export async function createAdminUser(payload: {
  username: string;
  full_name: string;
  role: UserRole;
  password: string;
  is_active: boolean;
}): Promise<UserPublicItem> {
  const res = await apiFetch('/api/admin/users', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  return parseJsonOrThrow<UserPublicItem>(res);
}

export async function setUserActiveStatus(userId: string, isActive: boolean): Promise<UserPublicItem> {
  const res = await apiFetch(`/api/admin/users/${encodeURIComponent(userId)}/status`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ is_active: isActive }),
  });
  return parseJsonOrThrow<UserPublicItem>(res);
}

export async function setUserRole(userId: string, role: UserRole): Promise<UserPublicItem> {
  const res = await apiFetch(`/api/admin/users/${encodeURIComponent(userId)}/role`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ role }),
  });
  return parseJsonOrThrow<UserPublicItem>(res);
}

export async function resetUserPassword(userId: string, temporaryPassword: string): Promise<void> {
  const res = await apiFetch(`/api/admin/users/${encodeURIComponent(userId)}/reset-password`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ temporary_password: temporaryPassword }),
  });
  await parseJsonOrThrow<unknown>(res);
}

// --- Screening & Forensics ---

export async function fetchHealth(): Promise<HealthStatus> {
  const res = await apiFetch('/api/health');
  return parseJsonOrThrow<HealthStatus>(res);
}

export async function uploadDocumentForScreening(
  file: File,
  docCategoryHint: string,
  comparisonFace?: File | null,
): Promise<ScreeningSession> {
  const form = new FormData();
  form.append('document', file);
  form.append('doc_category_hint', docCategoryHint);
  if (comparisonFace) {
    form.append('comparison_face', comparisonFace);
  }

  const res = await apiFetch('/api/screenings', { method: 'POST', body: form });
  return parseJsonOrThrow<ScreeningSession>(res);
}

export async function overrideDocumentType(
  sessionId: string,
  documentType: string,
): Promise<ScreeningSession> {
  const res = await apiFetch(`/api/screenings/${encodeURIComponent(sessionId)}/document-type`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ document_type: documentType }),
  });
  return parseJsonOrThrow<ScreeningSession>(res);
}

export async function submitHumanReview(
  sessionId: string,
  payload: { reviewer: string; decision: string; notes: string },
): Promise<HumanReviewItem> {
  const res = await apiFetch(`/api/screenings/${encodeURIComponent(sessionId)}/review`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  return parseJsonOrThrow<HumanReviewItem>(res);
}

export async function deleteScreeningCase(sessionId: string): Promise<void> {
  const res = await apiFetch(`/api/screenings/${encodeURIComponent(sessionId)}`, {
    method: 'DELETE',
  });
  await parseJsonOrThrow<unknown>(res);
}

export async function fetchRecentScreenings(limit = 20): Promise<ScreeningSummary[]> {
  const res = await apiFetch(`/api/screenings?limit=${limit}`);
  return parseJsonOrThrow<ScreeningSummary[]>(res);
}

export async function fetchScreeningDetail(sessionId: string): Promise<ScreeningSession> {
  const res = await apiFetch(`/api/screenings/${encodeURIComponent(sessionId)}`);
  return parseJsonOrThrow<ScreeningSession>(res);
}

export async function fetchAuditEvents(limit = 30): Promise<AuditEvent[]> {
  const res = await apiFetch(`/api/audit-events?limit=${limit}`);
  return parseJsonOrThrow<AuditEvent[]>(res);
}

export async function verifyIntegrity(checkEvidence = true): Promise<IntegrityCheckResult> {
  const res = await apiFetch(`/api/audit-events/verify?check_evidence=${String(checkEvidence)}`);
  return parseJsonOrThrow<IntegrityCheckResult>(res);
}

export async function verifySessionEvidence(sessionId: string): Promise<EvidenceVerifyResult> {
  const res = await apiFetch(`/api/screenings/${encodeURIComponent(sessionId)}/verify-evidence`);
  return parseJsonOrThrow<EvidenceVerifyResult>(res);
}

export async function startFaceChallenge(): Promise<ChallengeStartResult> {
  const res = await apiFetch('/api/face/challenge', { method: 'POST' });
  return parseJsonOrThrow<ChallengeStartResult>(res);
}

export async function evaluateFaceChallenge(
  challengeId: string,
  opts: { cancelled?: boolean; baselineBlob?: Blob | null; challengeBlob?: Blob | null },
): Promise<ChallengeEvalResult> {
  const form = new FormData();
  form.append('challenge_id', challengeId);
  form.append('cancelled', String(Boolean(opts.cancelled)));
  if (opts.baselineBlob) form.append('baseline_frame', opts.baselineBlob, 'baseline.jpg');
  if (opts.challengeBlob) form.append('challenge_frame', opts.challengeBlob, 'challenge.jpg');
  const res = await apiFetch('/api/face/challenge/evaluate', { method: 'POST', body: form });
  return parseJsonOrThrow<ChallengeEvalResult>(res);
}

export async function compareCrossDocuments(
  sessionAId: string,
  sessionBId: string,
): Promise<CrossDocumentCompareResponse> {
  const res = await apiFetch('/api/cross-document/compare', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ session_a_id: sessionAId, session_b_id: sessionBId }),
  });
  return parseJsonOrThrow<CrossDocumentCompareResponse>(res);
}

export function getScreeningReportPdfUrl(sessionId: string): string {
  return `/api/screenings/${encodeURIComponent(sessionId)}/report.pdf`;
}

export async function fetchDemoSamples(includeExtended = true): Promise<DemoSampleItem[]> {
  const res = await apiFetch(`/api/demo/samples?include_extended=${String(includeExtended)}`);
  return parseJsonOrThrow<DemoSampleItem[]>(res);
}

export async function runDemoSample(sampleId: string): Promise<ScreeningSession> {
  const res = await apiFetch(`/api/demo/samples/${encodeURIComponent(sampleId)}/run`, {
    method: 'POST',
  });
  return parseJsonOrThrow<ScreeningSession>(res);
}

export async function loadDemoLibraryPack(confirm: boolean): Promise<ScreeningSession[]> {
  const res = await apiFetch('/api/demo/load-all', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ confirm }),
  });
  return parseJsonOrThrow<ScreeningSession[]>(res);
}

export async function resetDemoWorkspace(confirm: boolean): Promise<{ status: string; removed_files: number }> {
  const res = await apiFetch('/api/demo/reset', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ confirm }),
  });
  return parseJsonOrThrow<{ status: string; removed_files: number }>(res);
}
