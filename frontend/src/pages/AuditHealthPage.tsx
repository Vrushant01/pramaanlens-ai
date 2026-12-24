import React, { useEffect, useRef, useState } from 'react';
import {
  Activity,
  Check,
  CheckCircle2,
  Copy,
  Eye,
  EyeOff,
  FileCheck2,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
} from 'lucide-react';
import { verifySessionEvidence } from '../api';
import { EmptyState } from '../components/ui/EmptyState';
import { Panel } from '../components/ui/Panel';
import { StatusBadge } from '../components/ui/StatusBadge';
import { useToast } from '../components/ui/ToastProvider';
import { formatDocTypeLabel, formatStatusLabel, formatTimestampLocal } from '../design/formatters';
import type {
  AuditEvent,
  EvidenceVerifyResult,
  HealthStatus,
  IntegrityCheckResult,
  ScreeningSummary,
  UserRole,
} from '../types';

interface AuditHealthPageProps {
  auditEvents: AuditEvent[];
  integrity: IntegrityCheckResult | null;
  health: HealthStatus | null;
  healthError: string | null;
  sessions: ScreeningSummary[];
  userRole: UserRole;
  onVerifyIntegrity: () => Promise<IntegrityCheckResult>;
  onRefreshWorkspace: () => Promise<void>;
}

export const AuditHealthPage: React.FC<AuditHealthPageProps> = ({
  auditEvents,
  integrity,
  health,
  healthError,
  sessions,
  userRole,
  onVerifyIntegrity,
  onRefreshWorkspace,
}) => {
  const canVerifyChain = userRole === 'administrator' || userRole === 'reviewer';
  const [verifyingChain, setVerifyingChain] = useState(false);
  const [verifyError, setVerifyError] = useState<string | null>(null);
  const [selectedSessionId, setSelectedSessionId] = useState<string>(sessions[0]?.id ?? '');
  const [evidenceResult, setEvidenceResult] = useState<EvidenceVerifyResult | null>(null);
  const [checkingEvidence, setCheckingEvidence] = useState(false);
  const [evidenceError, setEvidenceError] = useState<string | null>(null);
  const [showFullHashes, setShowFullHashes] = useState(false);
  const [copiedHash, setCopiedHash] = useState<string | null>(null);
  const { pushToast } = useToast();
  const autoVerifiedRef = useRef(false);

  useEffect(() => {
    if (!canVerifyChain || autoVerifiedRef.current) return;
    autoVerifiedRef.current = true;
    void onVerifyIntegrity().catch(() => undefined);
  }, [canVerifyChain, onVerifyIntegrity]);

  const handleCopy = async (key: string, value: string) => {
    try {
      await navigator.clipboard.writeText(value);
      setCopiedHash(key);
      pushToast('Copied full SHA-256 digest to clipboard.', 'success');
      window.setTimeout(() => setCopiedHash((prev) => (prev === key ? null : prev)), 1500);
    } catch {
      pushToast('Clipboard API unavailable in this browser.', 'warning');
    }
  };

  const handleVerifyChain = async () => {
    setVerifyingChain(true);
    setVerifyError(null);
    try {
      const res = await onVerifyIntegrity();
      pushToast(
        res.valid
          ? `Audit chain verified cleanly (${res.total_audit_events} events).`
          : 'Audit hash chain alert detected!',
        res.valid ? 'success' : 'error',
      );
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Integrity verification failed.';
      setVerifyError(msg);
      pushToast(msg, 'error');
    } finally {
      setVerifyingChain(false);
    }
  };

  const handleCheckEvidence = async (sessionId: string) => {
    if (!sessionId) return;
    setCheckingEvidence(true);
    setEvidenceError(null);
    try {
      const result = await verifySessionEvidence(sessionId);
      setEvidenceResult(result);
      pushToast(
        result.valid ? `Preserved bytes verified for ${sessionId}.` : `Byte mismatch for ${sessionId}.`,
        result.valid ? 'success' : 'error',
      );
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Evidence hash verification failed.';
      setEvidenceError(msg);
      setEvidenceResult(null);
      pushToast(msg, 'error');
    } finally {
      setCheckingEvidence(false);
    }
  };

  const effectiveSessionId =
    selectedSessionId && sessions.some((s) => s.id === selectedSessionId)
      ? selectedSessionId
      : sessions[0]?.id ?? '';

  const formatDigest = (digest: string | null) => {
    if (!digest) return 'N/A';
    return showFullHashes ? digest : `${digest.slice(0, 14)}…${digest.slice(-10)}`;
  };

  return (
    <div className="grid grid-cols-1 gap-4 xl:grid-cols-12 items-start">
      {/* Left Column: Chain Custody, Evidence Verification & Runtime Diagnostics */}
      <div className="space-y-4 xl:col-span-5">
        <Panel
          title="Tamper-Evident Local Audit Integrity"
          subtitle="Check the audit log for changes."
          action={
            canVerifyChain ? (
              <button
                type="button"
                onClick={() => void handleVerifyChain()}
                disabled={verifyingChain}
                className="inline-flex items-center gap-1.5 rounded-lg bg-[#4338CA] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#3730A3] disabled:opacity-50 cursor-pointer transition-colors"
              >
                <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                {verifyingChain ? 'Verifying...' : 'Verify Chain'}
              </button>
            ) : undefined
          }
        >
          {verifyError && (
            <div className="mb-3 rounded-lg border border-[#FECACA] bg-[#FEF2F2] px-3 py-2 text-xs text-[#991B1B]" role="alert">
              {verifyError}
            </div>
          )}

          {integrity ? (
            <div className="space-y-3 text-xs">
              <div className="flex items-center justify-between rounded-lg border border-[#E6E5EF] bg-[#F8F8FC] px-3 py-2">
                <div className="flex items-center gap-2">
                  {integrity.valid ? (
                    <CheckCircle2 className="h-4 w-4 text-[#047857]" aria-hidden="true" />
                  ) : (
                    <ShieldAlert className="h-4 w-4 text-[#B91C1C]" aria-hidden="true" />
                  )}
                  <span className="font-semibold text-[#1C2030]">
                    {integrity.valid ? 'Hash Chain & Evidence Verified' : 'Integrity Mismatch Detected'}
                  </span>
                </div>
                <StatusBadge label={integrity.valid ? 'PASS' : 'FAIL'} />
              </div>

              <div className="grid grid-cols-3 divide-x divide-[#E6E5EF] border border-[#E6E5EF] rounded-xl text-center bg-white">
                <div className="p-2.5">
                  <div className="text-[11px] uppercase tracking-wider text-[#60677C]">Chained</div>
                  <div className="text-lg font-semibold font-mono text-[#1C2030] mt-0.5">
                    {integrity.total_audit_events}
                  </div>
                </div>
                <div className="p-2.5">
                  <div className="text-[11px] uppercase tracking-wider text-[#60677C]">Evidence</div>
                  <div className="text-lg font-semibold font-mono text-[#1C2030] mt-0.5">
                    {integrity.evidence_files_checked}
                  </div>
                </div>
                <div className="p-2.5">
                  <div className="text-[11px] uppercase tracking-wider text-[#60677C]">Mismatches</div>
                  <div
                    className={`text-lg font-semibold font-mono mt-0.5 ${
                      integrity.evidence_mismatches.length === 0 ? 'text-[#047857]' : 'text-[#B91C1C]'
                    }`}
                  >
                    {integrity.evidence_mismatches.length}
                  </div>
                </div>
              </div>

              {integrity.latest_hash && (
                <div className="rounded-lg border border-[#E6E5EF] bg-[#F8F8FC] p-3">
                  <div className="flex items-center justify-between text-[11px] font-semibold uppercase tracking-wider text-[#60677C]">
                    <span>Latest Chain Head Digest</span>
                    <button
                      type="button"
                      onClick={() => void handleCopy('latest-hash', integrity.latest_hash || '')}
                      className="inline-flex items-center gap-1 text-[#4338CA] hover:underline cursor-pointer normal-case font-medium"
                    >
                      {copiedHash === 'latest-hash' ? <Check className="w-3 h-3" /> : <Copy className="w-3 h-3" />}
                      {copiedHash === 'latest-hash' ? 'Copied' : 'Copy Full Hash'}
                    </button>
                  </div>
                  <div className="mt-1 break-all font-mono text-[12px] text-[#1C2030]">
                    {integrity.latest_hash}
                  </div>
                </div>
              )}

              {!integrity.valid && integrity.broken_reason && (
                <div className="rounded-lg border border-[#FECACA] bg-[#FEF2F2] p-2.5 text-[#991B1B]">
                  Broken at event #{integrity.broken_at_event_id ?? '—'}: {integrity.broken_reason}
                </div>
              )}
            </div>
          ) : (
            <p className="text-xs text-[#60677C]">
              {canVerifyChain
                ? 'Integrity verification status is loading or unavailable.'
                : 'Global chain verification is restricted to Reviewer and Administrator roles.'}
            </p>
          )}
        </Panel>

        <Panel
          title="Evidence Byte Verification"
          subtitle="Check saved files against their original hashes."
        >
          {sessions.length === 0 ? (
            <p className="text-xs text-[#60677C]">No accessible stored cases available for hash inspection.</p>
          ) : (
            <div className="space-y-3">
              <div className="flex flex-col gap-2 sm:flex-row">
                <label htmlFor="evidence-case-select" className="sr-only">
                  Select case for evidence hash verification
                </label>
                <select
                  id="evidence-case-select"
                  value={effectiveSessionId}
                  onChange={(e) => {
                    setSelectedSessionId(e.target.value);
                    setEvidenceResult(null);
                    setEvidenceError(null);
                  }}
                  className="flex-1 rounded-lg border border-[#CDD0DE] bg-white px-2.5 py-2 text-xs text-[#1C2030] font-mono"
                >
                  {sessions.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.id} · {formatDocTypeLabel(s.detected_document_type ?? s.doc_category_hint)}
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  disabled={checkingEvidence || !effectiveSessionId}
                  onClick={() => void handleCheckEvidence(effectiveSessionId)}
                  className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-[#CDD0DE] bg-white px-3 py-2 text-xs font-medium text-[#1C2030] hover:bg-[#F8F8FC] disabled:opacity-50 cursor-pointer"
                >
                  <FileCheck2 className="h-3.5 w-3.5 text-[#3730A3]" aria-hidden="true" />
                  {checkingEvidence ? 'Checking...' : 'Verify Bytes'}
                </button>
              </div>

              {evidenceError && (
                <div className="rounded-lg border border-[#FECACA] bg-[#FEF2F2] px-3 py-2 text-xs text-[#991B1B]">
                  {evidenceError}
                </div>
              )}

              {evidenceResult && (
                <div className="space-y-2 rounded-lg border border-[#E6E5EF] bg-[#F8F8FC] p-3 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-[#1C2030]">Stored File Verification</span>
                    <StatusBadge label={evidenceResult.valid ? 'PASS' : 'FAIL'} />
                  </div>
                  <p className="text-[#334155]">{evidenceResult.reason}</p>
                  {evidenceResult.expected_sha256 && (
                    <div className="break-all font-mono text-[11px] text-[#60677C]">
                      Expected: {evidenceResult.expected_sha256}
                    </div>
                  )}
                  {evidenceResult.actual_sha256 && (
                    <div className="break-all font-mono text-[11px] text-[#60677C]">
                      Actual: {evidenceResult.actual_sha256}
                    </div>
                  )}
                </div>
              )}
            </div>
          )}
        </Panel>

        <Panel
          title="System Health & ONNX Manifest"
          subtitle="Engine and model status."
          action={
            <button
              type="button"
              onClick={() => void onRefreshWorkspace()}
              className="inline-flex items-center gap-1 rounded-lg border border-[#CDD0DE] bg-white px-2.5 py-1 text-xs font-medium text-[#1C2030] hover:bg-[#F8F8FC] cursor-pointer"
            >
              <RefreshCw className="h-3 w-3" aria-hidden="true" />
              Refresh
            </button>
          }
        >
          {healthError && (
            <div className="mb-3 rounded-lg border border-[#FECACA] bg-[#FEF2F2] px-3 py-2 text-xs text-[#991B1B]">
              Backend unreachable: {healthError}
            </div>
          )}

          {health ? (
            <div className="space-y-3 text-xs">
              <div className="grid grid-cols-2 gap-2 rounded-lg border border-[#E6E5EF] bg-[#F8F8FC] p-3">
                <div>
                  <div className="text-[11px] uppercase tracking-wider text-[#60677C]">Backend</div>
                  <div className="mt-1">
                    <StatusBadge label="Online" raw tone="success" />
                  </div>
                </div>
                <div>
                  <div className="text-[11px] uppercase tracking-wider text-[#60677C]">Release / DB</div>
                  <div className="mt-1 font-medium font-mono text-[#1C2030]">
                    v{health.version} · {health.demo_mode ? 'Demo DB' : 'Standard DB'}
                  </div>
                </div>
                <div>
                  <div className="text-[11px] uppercase tracking-wider text-[#60677C]">OCR Engine</div>
                  <div className="mt-1 font-medium text-[#1C2030]">
                    {health.ocr.engine} ({health.ocr.available ? 'Ready' : 'Unavailable'})
                  </div>
                </div>
                <div>
                  <div className="text-[11px] uppercase tracking-wider text-[#60677C]">Face Models</div>
                  <div className="mt-1 font-medium text-[#1C2030]">
                    {health.face_models.available ? 'YuNet + SFace Ready' : health.face_models.status}
                  </div>
                </div>
              </div>

              {health.face_models.models && (
                <div className="space-y-2">
                  <div className="font-semibold text-[#1C2030]">Verified ONNX Model Manifest</div>
                  {Object.entries(health.face_models.models).map(([key, info]) => (
                    <div key={key} className="rounded-lg border border-[#E6E5EF] bg-white p-2.5">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-[#1C2030]">{key}</span>
                        <StatusBadge
                          label={info.verified ? 'SHA-256 Verified' : 'Unverified'}
                          raw
                          tone={info.verified ? 'success' : 'danger'}
                        />
                      </div>
                      <div className="mt-1 text-[12px] text-[#60677C]">License: {info.license}</div>
                      <div className="mt-0.5 break-all font-mono text-[11px] text-[#60677C]">{info.sha256}</div>
                    </div>
                  ))}
                </div>
              )}

              <div>
                <div className="mb-1.5 font-semibold text-[#1C2030]">Active Pipeline Modules</div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5">
                  {Object.entries(health.modules).map(([mod, state]) => (
                    <div
                      key={mod}
                      className="flex items-center justify-between rounded-md border border-[#E6E5EF] bg-white px-2.5 py-1.5"
                    >
                      <span className="capitalize text-[#334155] truncate pr-2">{mod.replace(/_/g, ' ')}</span>
                      <StatusBadge
                        label={
                          state.startsWith('active')
                            ? 'Active'
                            : state.startsWith('experimental')
                            ? 'Experimental'
                            : state
                        }
                        raw
                        tone={
                          state.startsWith('active')
                            ? 'success'
                            : state.startsWith('experimental')
                            ? 'warning'
                            : 'neutral'
                        }
                      />
                    </div>
                  ))}
                </div>
              </div>
            </div>
          ) : (
            <p className="text-xs text-[#60677C]">Awaiting backend /api/health response.</p>
          )}
        </Panel>
      </div>

      {/* Right Column: Chronological Hash-Chained Audit Timeline */}
      <div className="xl:col-span-7">
        <Panel
          title="Chronological Audit Timeline"
          subtitle="Screening and review history."
          action={
            <button
              type="button"
              onClick={() => setShowFullHashes((v) => !v)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#CDD0DE] bg-white px-2.5 py-1 text-xs font-medium text-[#1C2030] hover:bg-[#F8F8FC] cursor-pointer"
            >
              {showFullHashes ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
              {showFullHashes ? 'Shorten Hashes' : 'Show Full Hashes'}
            </button>
          }
        >
          {auditEvents.length === 0 ? (
            <EmptyState
              icon={Activity}
              title="No audit events recorded"
              description="Audit events append transactionally whenever screenings, reviews, user changes, exports, or deletions execute."
            />
          ) : (
            <ol className="relative border-l border-[#CDD0DE] ml-2.5 space-y-2.5 pl-4">
              {auditEvents.map((ev) => {
                const hashCopied = copiedHash === `ev-${ev.id}`;
                return (
                  <li key={ev.id} className="relative rounded-lg border border-[#E6E5EF] bg-white p-3 text-xs">
                    <span
                      aria-hidden="true"
                      className="absolute -left-[21px] top-4 h-2.5 w-2.5 rounded-full border-2 border-white bg-[#3730A3]"
                    />
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="rounded-md bg-[#F8F8FC] border border-[#E6E5EF] px-1.5 py-0.5 font-mono text-[12px] font-semibold text-[#1C2030]">
                          #{ev.seq_index ?? ev.id}
                        </span>
                        <span className="font-semibold text-[#1C2030]" title={ev.event_type}>
                          {formatStatusLabel(ev.event_type)}
                        </span>
                        <StatusBadge label={ev.status} />
                      </div>
                      <span className="text-[12px] text-[#60677C]">
                        {formatTimestampLocal(ev.created_at)} · {ev.actor}
                      </span>
                    </div>

                    {ev.session_id && (
                      <div className="mt-1 text-[12px] text-[#334155]">
                        Case ID: <span className="font-mono font-semibold text-[#3730A3]">{ev.session_id}</span>
                      </div>
                    )}

                    <div className="mt-2 rounded-md bg-[#F8F8FC] border border-[#E6E5EF] px-2.5 py-2 font-mono text-[11px] text-[#334155] space-y-1">
                      <div className="break-all">
                        <span className="text-[#60677C]">prev: </span>
                        {formatDigest(ev.prev_hash)}
                      </div>
                      <div className="flex items-start justify-between gap-2">
                        <div className="break-all">
                          <span className="text-[#60677C]">hash: </span>
                          {formatDigest(ev.event_hash)}
                        </div>
                        {ev.event_hash && (
                          <button
                            type="button"
                            onClick={() => void handleCopy(`ev-${ev.id}`, ev.event_hash || '')}
                            aria-label={`Copy full event hash for sequence ${ev.seq_index ?? ev.id}`}
                            title="Copy full SHA-256 event hash"
                            className="shrink-0 p-1 rounded text-[#60677C] hover:text-[#3730A3] cursor-pointer"
                          >
                            {hashCopied ? <Check className="w-3 h-3 text-[#047857]" /> : <Copy className="w-3 h-3" />}
                          </button>
                        )}
                      </div>
                    </div>
                  </li>
                );
              })}
            </ol>
          )}
        </Panel>
      </div>
    </div>
  );
};
