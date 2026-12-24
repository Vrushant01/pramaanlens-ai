import React, { useEffect, useMemo, useState } from 'react';
import {
  Check,
  ChevronDown,
  ChevronRight,
  ClipboardCheck,
  Clock,
  Copy,
  Database,
  Download,
  Eye,
  GitCompareArrows,
  Microscope,
  RotateCcw,
  ShieldAlert,
  UserCheck,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';
import { getScreeningReportPdfUrl } from '../api';
import { EmptyState } from '../components/ui/EmptyState';
import { Panel } from '../components/ui/Panel';
import { StatusBadge } from '../components/ui/StatusBadge';
import { useToast } from '../components/ui/ToastProvider';
import { useCountUp } from '../hooks/useCountUp';
import { formatDocTypeLabel, formatOcrStatus, formatStatusLabel, formatTimestampLocal } from '../design/formatters';
import type { PageId } from '../design/tokens';
import type { ScreeningSession, UserRole } from '../types';

interface ScreeningResultsPageProps {
  session: ScreeningSession | null;
  userRole: UserRole;
  isPublicDemo?: boolean;
  onOverrideType: (sessionId: string, docType: string) => Promise<unknown>;
  onSubmitReview: (sessionId: string, payload: { reviewer: string; decision: string; notes: string }) => Promise<unknown>;
  onNavigate: (page: PageId) => void;
}

const DOC_OPTIONS = [
  { value: 'auto', label: 'Auto-Detect' },
  { value: 'passport', label: 'Passport' },
  { value: 'visa', label: 'Visa' },
  { value: 'aadhaar', label: 'National ID (Aadhaar)' },
  { value: 'pan', label: 'Tax ID (PAN)' },
  { value: 'driving_license', label: 'Driving Licence' },
  { value: 'permit', label: 'Border Permit' },
  { value: 'unknown', label: 'Unknown' },
];

export const ScreeningResultsPage: React.FC<ScreeningResultsPageProps> = ({
  session,
  userRole,
  isPublicDemo = false,
  onOverrideType,
  onSubmitReview,
  onNavigate,
}) => {
  const canOverride = !isPublicDemo && (userRole === 'administrator' || userRole === 'screening_officer');
  const canReview = !isPublicDemo && (userRole === 'administrator' || userRole === 'reviewer');
  const { pushToast } = useToast();

  const [section, setSection] = useState('risk');
  useEffect(() => setSection('risk'), [session?.id]);
  const [zoom, setZoom] = useState(1);
  const [showHeatmapOverlay, setShowHeatmapOverlay] = useState(false);
  const [overlayOpacity, setOverlayOpacity] = useState(0.55);
  const [showRegionBoxes, setShowRegionBoxes] = useState(true);
  const [selectedRegionIdx, setSelectedRegionIdx] = useState<number | null>(null);
  const [gaugeArmed, setGaugeArmed] = useState(false);
  const [expandedFindings, setExpandedFindings] = useState<Record<number, boolean>>({});

  const [overrideType, setOverrideType] = useState('auto');
  const [overriding, setOverriding] = useState(false);
  const [reviewer, setReviewer] = useState('Operator');
  const [decision, setDecision] = useState('SECONDARY_REVIEW');
  const [notes, setNotes] = useState('');
  const [savingReview, setSavingReview] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [copiedId, setCopiedId] = useState(false);
  const [showRawOcr, setShowRawOcr] = useState(false);

  const orderedFindings = useMemo(() => {
    if (!session) return [];
    const weight = (status: string) => {
      const s = status.toUpperCase();
      if (s === 'FAIL' || s === 'ANOMALY' || s === 'CONFLICT') return 0;
      if (s === 'WARN' || s === 'INCONCLUSIVE') return 1;
      return 2;
    };
    return [...session.validation.findings].sort((a, b) => weight(a.status) - weight(b.status));
  }, [session]);

  useEffect(() => {
    if (session?.classification?.final_type) {
      setOverrideType(session.classification.final_type);
      setSelectedRegionIdx(null);
      setZoom(1);
      // Expand non-passing rules by default; keep passed rules collapsed cleanly
      const nextExpanded: Record<number, boolean> = {};
      orderedFindings.forEach((f, idx) => {
        nextExpanded[idx] = f.status.toUpperCase() !== 'PASS';
      });
      setExpandedFindings(nextExpanded);

      setGaugeArmed(false);
      const raf = requestAnimationFrame(() => setGaugeArmed(true));
      return () => cancelAnimationFrame(raf);
    }
  }, [session?.id, session?.classification?.final_type, orderedFindings]);

  const structuredEntries = useMemo(() => {
    if (!session?.ocr?.structured_fields) return [];
    return Object.entries(session.ocr.structured_fields).filter(
      ([, v]) => v !== null && v !== undefined && String(v).trim() !== '',
    );
  }, [session?.ocr?.structured_fields]);

  const targetScore = session?.risk_assessment.review_priority_score ?? 0;
  const animScore = useCountUp(targetScore, 620, 0);
  const completenessPct = Math.round((session?.risk_assessment.evidence_completeness.ratio ?? 0) * 100);
  const animCompleteness = useCountUp(completenessPct, 480, 0);
  const rawSim = session?.face_verification.similarity ?? 0;
  const animSim = useCountUp(rawSim, 540, 4);

  if (!session) {
    return (
      <Panel>
        <EmptyState
          icon={ClipboardCheck}
          title="No screening case selected"
          description="Select a stored case from Case Management or run a new document screening to open the evidence review workspace."
          action={
            <div className="flex flex-wrap justify-center gap-2">
              {canOverride && (
                <button
                  type="button"
                  onClick={() => onNavigate('new-screening')}
                  className="px-3 py-1.5 rounded-lg bg-[#3730A3] text-white text-xs font-medium cursor-pointer"
                >
                  New Screening
                </button>
              )}
              <button
                type="button"
                onClick={() => onNavigate('cases')}
                className="px-3 py-1.5 rounded-lg bg-white border border-[#CDD0DE] text-xs font-medium text-[#1C2030] cursor-pointer"
              >
                Browse Cases
              </button>
            </div>
          }
        />
      </Panel>
    );
  }

  const handleCopyDigest = async () => {
    try {
      await navigator.clipboard.writeText(session.sha256_hash);
      setCopiedId(true);
      pushToast(`Copied SHA-256 evidence digest for ${session.id}.`, 'success');
      window.setTimeout(() => setCopiedId(false), 1500);
    } catch {
      pushToast('Clipboard unavailable in this browser context.', 'warning');
    }
  };

  const handleApplyOverride = async () => {
    setOverriding(true);
    setActionError(null);
    try {
      await onOverrideType(session.id, overrideType);
      pushToast(`Document type updated to ${formatDocTypeLabel(overrideType)}.`, 'success');
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Override failed';
      setActionError(msg);
      pushToast(msg, 'error');
    } finally {
      setOverriding(false);
    }
  };

  const handleReview = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingReview(true);
    setActionError(null);
    try {
      await onSubmitReview(session.id, { reviewer, decision, notes });
      setNotes('');
      pushToast(`Recorded officer decision (${formatStatusLabel(decision)}) to local audit chain.`, 'success');
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Review failed';
      setActionError(msg);
      pushToast(msg, 'error');
    } finally {
      setSavingReview(false);
    }
  };

  const toggleFinding = (idx: number) => {
    setExpandedFindings((prev) => ({ ...prev, [idx]: !prev[idx] }));
  };

  const expandAllFindings = (expand: boolean) => {
    const next: Record<number, boolean> = {};
    orderedFindings.forEach((_, idx) => {
      next[idx] = expand;
    });
    setExpandedFindings(next);
  };

  const imgW = session.quality?.width || 1;
  const imgH = session.quality?.height || 1;
  const score = session.risk_assessment.review_priority_score;
  const scoreStroke = score >= 65 ? '#B91C1C' : score >= 30 ? '#B45309' : '#047857';
  const radius = 26;
  const circumference = 2 * Math.PI * radius;
  const targetOffset = circumference - (Math.max(0, Math.min(100, score)) / 100) * circumference;
  const dashOffset = gaugeArmed ? targetOffset : circumference;

  const forensicsSignals =
    session.forensics.signal_breakdown && session.forensics.signal_breakdown.length > 0
      ? session.forensics.signal_breakdown
      : session.forensics.findings.map((f, idx) => ({
          signal_id: String(idx),
          check: f.check,
          status: f.status,
          explanation: f.explanation,
        }));

  const simPct = session.face_verification.similarity !== null
    ? Math.max(0, Math.min(100, Math.round(session.face_verification.similarity * 100)))
    : 0;

  return (
    <div className="space-y-4">
      {/* Top Evidence & Priority Triage Bar */}
      <section className="bg-white border border-[#E6E5EF] rounded-xl shadow-[0_1px_3px_rgba(15,23,42,0.04)] p-4 sm:p-5">
        <div className="flex flex-col xl:flex-row xl:items-center justify-between gap-4">
          <div className="flex items-center gap-4 min-w-0">
            <div className="relative w-16 h-16 shrink-0 flex items-center justify-center">
              <svg viewBox="0 0 64 64" className="w-16 h-16 -rotate-90" aria-hidden="true">
                <circle cx="32" cy="32" r={radius} fill="none" stroke="#E6E5EF" strokeWidth="5.5" />
                <circle
                  cx="32"
                  cy="32"
                  r={radius}
                  fill="none"
                  stroke={scoreStroke}
                  strokeWidth="5.5"
                  strokeDasharray={circumference}
                  strokeDashoffset={dashOffset}
                  strokeLinecap="round"
                  className="transition-[stroke-dashoffset] duration-700 ease-out"
                />
              </svg>
              <div className="absolute inset-0 flex flex-col items-center justify-center leading-none">
                <span className="text-base font-bold font-mono text-[#1C2030]">{animScore}</span>
                <span className="text-[9px] text-[#60677C] font-mono">/100</span>
              </div>
            </div>

            <div className="min-w-0 space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-mono text-sm font-semibold text-[#1C2030]">{session.id}</span>
                <StatusBadge label={formatDocTypeLabel(session.classification.final_type)} raw tone="teal" />
                <StatusBadge label={session.risk_assessment.category} />
              </div>
              <details className="text-xs text-slate-600">
                <summary className="cursor-pointer text-indigo-700 font-medium">Recommended action &amp; case details</summary>
                <p className="my-2">{session.risk_assessment.recommended_action}</p>
              <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[12px] text-[#60677C]">
                <span>{formatTimestampLocal(session.created_at)}</span>
                <button
                  type="button"
                  onClick={() => void handleCopyDigest()}
                  className="inline-flex items-center gap-1 font-mono hover:text-[#4338CA] transition-colors cursor-pointer"
                  title="Copy full evidence SHA-256 hash"
                >
                  <span>SHA-256: {session.sha256_hash.slice(0, 14)}…</span>
                  {copiedId ? <Check className="w-3 h-3 text-[#047857]" /> : <Copy className="w-3 h-3" />}
                </button>
                <span className="inline-flex items-center gap-1 font-mono">
                  <Clock className="w-3 h-3 text-[#4338CA]" aria-hidden="true" />
                  OCR {session.processing_metrics?.ocr_ms ?? session.ocr?.processing_ms ?? 0}ms · Face{' '}
                  {session.processing_metrics?.face_ms ?? session.face_verification.processing_ms ?? 0}ms
                </span>
              </div>
              </details>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 shrink-0">
            <a
              href={getScreeningReportPdfUrl(session.id)}
              target="_blank"
              rel="noopener noreferrer"
              onClick={() => pushToast(`Preparing masked PDF report for ${session.id}...`, 'info')}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-[#4338CA] hover:bg-[#3730A3] text-white text-xs font-semibold shadow-2xs transition-colors"
            >
              <Download className="w-3.5 h-3.5" aria-hidden="true" />
              Export PDF Report
            </a>
            <button
              type="button"
              onClick={() => onNavigate('forensic-lab')}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-white border border-[#CDD0DE] hover:bg-[#F8F8FC] text-[#1C2030] text-xs font-medium transition-colors cursor-pointer"
            >
              <Microscope className="w-3.5 h-3.5 text-[#4338CA]" aria-hidden="true" />
              Forensic Lab
            </button>
            <button
              type="button"
              onClick={() => onNavigate('cross-compare')}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-white border border-[#CDD0DE] hover:bg-[#F8F8FC] text-[#1C2030] text-xs font-medium transition-colors cursor-pointer"
            >
              <GitCompareArrows className="w-3.5 h-3.5 text-[#4338CA]" aria-hidden="true" />
              Compare Document
            </button>
          </div>
        </div>

        {/* Animated Evidence Completeness Segments */}
        <div className="mt-3.5 pt-3.5 border-t border-[#E6E5EF] flex flex-wrap items-center justify-between gap-3 text-[12px]">
          <div className="flex items-center gap-2.5 flex-1 min-w-[240px]">
            <span className="font-semibold text-[#334155] whitespace-nowrap">
              Evidence Completeness ({session.risk_assessment.evidence_completeness.completed_signals}/
              {session.risk_assessment.evidence_completeness.total_signals})
            </span>
            <div
              className="grid gap-1 flex-1 max-w-xs"
              style={{
                gridTemplateColumns: `repeat(${Math.max(1, session.risk_assessment.contributions.length)}, minmax(0, 1fr))`,
              }}
            >
              {session.risk_assessment.contributions.map((sig, i) => (
                <div
                  key={sig.signal}
                  title={`${sig.label}: ${formatStatusLabel(sig.status)}`}
                  style={{ transitionDelay: `${i * 45}ms` }}
                  className={`h-2 rounded-full transition-colors duration-300 ${
                    gaugeArmed && sig.applicable ? 'bg-[#4338CA]' : 'bg-[#CDD0DE]'
                  }`}
                />
              ))}
            </div>
            <span className="font-mono text-[#4338CA] font-semibold">{animCompleteness}%</span>
          </div>
          <span className="text-[#60677C]">
            Review priority only. Verify findings manually.
          </span>
        </div>
      </section>

      {actionError && (
        <div role="alert" className="bg-[#FEF2F2] border border-[#FECACA] text-[#991B1B] rounded-lg px-3 py-2 text-xs">
          {actionError}
        </div>
      )}

      {/* Main Split Evidence Inspection Workspace */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
        <div className="lg:col-span-5 min-w-0 space-y-4">
          <Panel
            title="Original document"
            subtitle={`${session.original_filename} · ${session.quality ? `${imgW}×${imgH} px` : 'Loaded'}`}
            action={
              <div className="flex items-center gap-1">
                <button
                  type="button"
                  onClick={() => setZoom((z) => Math.max(0.5, Number((z - 0.25).toFixed(2))))}
                  aria-label="Zoom out"
                  className="p-1.5 rounded-md border border-[#CDD0DE] bg-white hover:bg-[#F8F8FC] cursor-pointer"
                >
                  <ZoomOut className="w-3.5 h-3.5" />
                </button>
                <span className="text-[12px] font-mono px-1.5 text-[#334155]">{Math.round(zoom * 100)}%</span>
                <button
                  type="button"
                  onClick={() => setZoom((z) => Math.min(2.5, Number((z + 0.25).toFixed(2))))}
                  aria-label="Zoom in"
                  className="p-1.5 rounded-md border border-[#CDD0DE] bg-white hover:bg-[#F8F8FC] cursor-pointer"
                >
                  <ZoomIn className="w-3.5 h-3.5" />
                </button>
                <button
                  type="button"
                  onClick={() => setZoom(1)}
                  aria-label="Reset zoom"
                  className="p-1.5 rounded-md border border-[#CDD0DE] bg-white hover:bg-[#F8F8FC] cursor-pointer"
                >
                  <RotateCcw className="w-3.5 h-3.5" />
                </button>
              </div>
            }
          >
            <div className="space-y-3">
              <div className="border border-[#292C38] rounded-lg forensic-stage-grid overflow-auto min-h-[240px] max-h-[440px] flex p-3">
                <div
                  className="relative inline-block m-auto origin-top-left transition-transform duration-150 ease-out"
                  style={{ transform: `scale(${zoom})` }}
                >
                  <img
                    src={session.preview_url}
                    alt={`Preserved document ${session.id}`}
                    className="max-w-full max-h-[400px] block select-none"
                  />
                  {showHeatmapOverlay && session.forensics.heatmap_url && (
                    <img
                      src={session.forensics.heatmap_url}
                      alt="Forensic heatmap overlay"
                      style={{ opacity: overlayOpacity }}
                      className="absolute inset-0 w-full h-full object-contain pointer-events-none transition-opacity duration-150"
                    />
                  )}
                  {showRegionBoxes &&
                    session.forensics.suspicious_regions.map((reg, idx) => {
                      const [x, y, w, h] = reg.bbox;
                      const active = selectedRegionIdx === idx;
                      return (
                        <button
                          key={idx}
                          type="button"
                          onClick={() => setSelectedRegionIdx(active ? null : idx)}
                          aria-label={`Inspect anomaly region ${idx + 1}: ${reg.source}`}
                          style={{
                            left: `${(x / imgW) * 100}%`,
                            top: `${(y / imgH) * 100}%`,
                            width: `${(w / imgW) * 100}%`,
                            height: `${(h / imgH) * 100}%`,
                          }}
                          className={`absolute border-2 transition-all duration-150 cursor-pointer ${
                            active
                              ? 'border-[#6366F1] bg-[#6366F1]/25 animate-pl-highlight'
                              : 'border-[#EF4444] bg-[#EF4444]/10 hover:bg-[#EF4444]/20'
                          }`}
                        />
                      );
                    })}
                </div>
              </div>

              <div className="bg-[#F8F8FC] border border-[#E6E5EF] rounded-lg p-2.5 space-y-2 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <label className="inline-flex items-center gap-2 font-medium text-[#334155] cursor-pointer">
                    <input
                      type="checkbox"
                      checked={showHeatmapOverlay}
                      onChange={(e) => setShowHeatmapOverlay(e.target.checked)}
                      disabled={!session.forensics.heatmap_url}
                    />
                    <span>Overlay Heatmap ({session.forensics.heatmap_kind || 'N/A'})</span>
                  </label>
                  <label className="inline-flex items-center gap-1.5 text-[#60677C] cursor-pointer">
                    <input
                      type="checkbox"
                      checked={showRegionBoxes}
                      onChange={(e) => setShowRegionBoxes(e.target.checked)}
                    />
                    <span>Anomaly Boxes ({session.forensics.suspicious_regions.length})</span>
                  </label>
                </div>
                {showHeatmapOverlay && (
                  <div className="flex items-center gap-3 animate-pl-fade-in">
                    <span className="text-[12px] text-[#60677C]">Opacity</span>
                    <input
                      type="range"
                      min={0.1}
                      max={1}
                      step={0.05}
                      value={overlayOpacity}
                      onChange={(e) => setOverlayOpacity(Number(e.target.value))}
                      aria-label="Forensic heatmap overlay opacity"
                      className="flex-1 accent-[#3730A3]"
                    />
                    <span className="font-mono text-[12px] text-[#334155] w-9 text-right">
                      {Math.round(overlayOpacity * 100)}%
                    </span>
                  </div>
                )}
              </div>

              {selectedRegionIdx !== null && session.forensics.suspicious_regions[selectedRegionIdx] && (
                <div className="bg-[#FEF2F2] border border-[#FECACA] rounded-lg p-2.5 text-xs text-[#991B1B] animate-pl-fade-up">
                  <div className="font-semibold font-mono">
                    Region #{selectedRegionIdx + 1} ·{' '}
                    {formatStatusLabel(session.forensics.suspicious_regions[selectedRegionIdx].source)}
                  </div>
                  <div className="mt-0.5">{session.forensics.suspicious_regions[selectedRegionIdx].reason}</div>
                </div>
              )}
            </div>
          </Panel>

          <Panel
            title="Document type"
          >
            <div className="space-y-2.5 text-xs">
              <details className="text-slate-600">
                <summary className="cursor-pointer text-indigo-700">{formatStatusLabel(session.classification.classification_source)}</summary>
                <p className="mt-2">{session.classification.note}</p>
              </details>
              {canOverride && (
                <div className="flex flex-wrap items-center gap-2 pt-1">
                  <select
                    aria-label="Manual document type override"
                    value={overrideType}
                    onChange={(e) => setOverrideType(e.target.value)}
                    className="flex-1 border border-[#CDD0DE] rounded-lg px-2.5 py-1.5 bg-white text-[#1C2030]"
                  >
                    {DOC_OPTIONS.map((o) => (
                      <option key={o.value} value={o.value}>
                        {o.label}
                      </option>
                    ))}
                  </select>
                  <button
                    type="button"
                    onClick={handleApplyOverride}
                    disabled={overriding}
                    className="px-3 py-1.5 rounded-lg bg-[#3730A3] hover:bg-[#312E81] text-white font-medium cursor-pointer"
                  >
                    {overriding ? 'Updating...' : 'Apply Type'}
                  </button>
                </div>
              )}
            </div>
          </Panel>
        </div>

        {/* Right Investigation Dossier */}
        <div className="order-first lg:order-none lg:col-span-7 min-w-0 space-y-4 text-xs">
          <nav aria-label="Case sections" className="grid grid-cols-3 xl:grid-cols-6 gap-1 bg-white border border-indigo-100 rounded-xl p-1">
            {Object.entries({risk: 'Summary', 'registry-face': 'Identity', validation: 'Validation', forensics: 'Forensics', extracted: 'Fields', review: 'Review'}).map(([key, label]) => (
              <button key={key} type="button" aria-controls={'sec-' + key} aria-pressed={section === key}
                onClick={() => setSection(key)}
                className="rounded-lg px-1 py-2 text-xs font-semibold text-slate-600 hover:bg-indigo-50 aria-pressed:bg-indigo-700 aria-pressed:text-white cursor-pointer">
                {label}
              </button>
            ))}
          </nav>

          {/* 1. Explainable Signal Contributions */}
          <div style={{display: section === 'risk' ? undefined : 'none'}} id="sec-risk">
            <Panel
              title="Screening checks"
            >
              <div className="space-y-3">
                {session.risk_assessment.explanations && session.risk_assessment.explanations.length > 0 && (
                  <div className="bg-[#F8F8FC] border border-[#E6E5EF] rounded-lg p-3 space-y-1">
                    <div className="font-semibold text-[#1C2030] flex items-center gap-1.5">
                      <ShieldAlert className="w-3.5 h-3.5 text-[#3730A3]" aria-hidden="true" />
                      Why this score?
                    </div>
                    {session.risk_assessment.explanations.map((ex, i) => (
                      <div key={i} className="text-[#334155]">• {ex}</div>
                    ))}
                  </div>
                )}

                <div className="border border-[#E6E5EF] rounded-lg divide-y divide-[#E6E5EF]">
                  {session.risk_assessment.contributions.map((c) => {
                    const isOptionalSkip = c.status === 'NOT_RUN';
                    const isNotApp = c.status === 'NOT_APPLICABLE';
                    const isNotFound = c.status === 'NOT_FOUND' || c.status === 'NOT_CHECKED';
                    return (
                      <details key={c.signal} className="p-3">
                        <summary className="cursor-pointer font-medium text-[#1C2030] marker:text-indigo-500">
                          <span className="inline-flex flex-wrap gap-2 items-center justify-between align-middle w-[calc(100%-1.5rem)]">
                            {c.label}<StatusBadge label={c.status} />
                          </span>
                        </summary>
                        <p className="mt-2 text-slate-600 break-words">{c.explanation}</p>
                        <div className="mt-1 text-xs text-slate-600 font-mono">
                          {c.applicable
                            ? `${c.raw_risk} × ${Math.round(c.effective_weight * 100)}% = ${c.weighted_points}`
                            : isOptionalSkip
                            ? 'Optional (Not Run)'
                            : isNotFound
                            ? 'Neutral'
                            : isNotApp
                            ? 'Not Applicable'
                            : 'Inconclusive'}
                        </div>
                      </details>
                    );
                  })}
                </div>

                {session.risk_assessment.unavailable_checks.length > 0 && (
                  <div className="bg-[#FFFBEB] border border-[#FDE68A] text-[#92400E] rounded-lg px-3 py-2 text-[12px]">
                    <strong>Incomplete / Optional Signals:</strong> {session.risk_assessment.unavailable_checks.join(' · ')}
                  </div>
                )}
              </div>
            </Panel>
          </div>

          {/* 2. Registry Consistency & Side-by-Side Face Verification */}
          <div style={{display: section === 'registry-face' ? undefined : 'none'}} id="sec-registry-face" className="grid grid-cols-1 md:grid-cols-2 gap-4 items-start">
            {session.registry_check && (
              <Panel
                title="Synthetic Registry Check"
                subtitle="Keyed SHA-256 fictional lookup (missing != fraud)."
                action={<StatusBadge label={session.registry_check.status} />}
              >
                <div className="space-y-2.5">
                  <div className="flex items-start gap-2 text-[#1C2030]">
                    <Database className="w-3.5 h-3.5 text-[#3730A3] shrink-0 mt-0.5" aria-hidden="true" />
                    <span>{session.registry_check.explanation}</span>
                  </div>
                  {session.registry_check.masked_identifier && (
                    <div className="font-mono text-[12px] text-[#60677C] bg-[#F8F8FC] border border-[#E6E5EF] rounded-md px-2.5 py-1.5">
                      ID: {session.registry_check.masked_identifier} · Status:{' '}
                      {session.registry_check.synthetic_document_status || 'N/A'}
                    </div>
                  )}
                  {session.registry_check.field_comparisons.length > 0 && (
                    <div className="border border-[#E6E5EF] rounded-lg divide-y divide-[#E6E5EF]">
                      {session.registry_check.field_comparisons.map((fc, idx) => (
                        <div key={idx} className="p-2 flex items-center justify-between gap-2">
                          <div className="min-w-0">
                            <div className="font-semibold text-[#1C2030]">{fc.field}</div>
                            <div className="font-mono text-[11px] text-[#60677C] truncate">
                              {fc.extracted_value} vs {fc.registry_value}
                            </div>
                          </div>
                          <StatusBadge label={fc.status} />
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </Panel>
            )}

            <Panel
              title="Facial Similarity (1:1)"
              subtitle={`${session.face_verification.model_name} · Persisted: ${String(session.face_verification.persisted_biometrics)}`}
              action={<StatusBadge label={session.face_verification.execution_status} />}
            >
              <div className="space-y-3">
                <div className="flex items-start gap-3">
                  {session.face_verification.portrait_preview_data_url ? (
                    <img
                      src={session.face_verification.portrait_preview_data_url}
                      alt="Transient document portrait crop"
                      className="w-16 h-20 object-cover border border-[#CDD0DE] rounded-md shrink-0 animate-pl-fade-in"
                    />
                  ) : (
                    <div className="w-16 h-20 border border-dashed border-[#CDD0DE] rounded-md flex flex-col items-center justify-center text-[11px] text-[#60677C] text-center p-1 shrink-0 bg-[#F8F8FC]">
                      <UserCheck className="w-4 h-4 mb-0.5 text-[#3730A3]" aria-hidden="true" />
                      <span>Transient only</span>
                    </div>
                  )}
                  <div className="space-y-1.5 min-w-0 flex-1">
                    <div className="font-mono text-sm font-semibold text-[#1C2030]">
                      {session.face_verification.similarity !== null
                        ? `Cosine: ${animSim.toFixed(4)}`
                        : 'Similarity Not Computed'}
                    </div>
                    {session.face_verification.similarity !== null && (
                      <div className="space-y-1">
                        <div className="relative h-2 w-full rounded-[2px] bg-[#E6E5EF] overflow-hidden">
                          <div
                            className={`h-full transition-[width] duration-700 ease-out ${
                              session.face_verification.execution_status === 'MATCH_CANDIDATE'
                                ? 'bg-[#047857]'
                                : session.face_verification.execution_status === 'MISMATCH_CANDIDATE'
                                ? 'bg-[#B91C1C]'
                                : 'bg-[#B45309]'
                            }`}
                            style={{ width: `${gaugeArmed ? simPct : 0}%` }}
                          />
                        </div>
                        <div className="flex justify-between font-mono text-[9.5px] text-[#60677C]">
                          <span>0.00</span>
                          <span>Mismatch &lt;0.30</span>
                          <span>Match ≥0.45</span>
                          <span>1.00</span>
                        </div>
                      </div>
                    )}
                    <p className="text-[#334155]">{session.face_verification.explanation}</p>
                  </div>
                </div>
                {session.face_verification.quality_warnings.length > 0 && (
                  <div className="bg-[#FFFBEB] border border-[#FDE68A] text-[#92400E] rounded-lg p-2 text-[12px]">
                    {session.face_verification.quality_warnings.join(' · ')}
                  </div>
                )}
                <p className="text-[12px] text-[#60677C]">{session.face_verification.disclaimer}</p>
              </div>
            </Panel>
          </div>

          {/* 3. Expandable Validation Rules, MRZ & QR Consistency */}
          <div style={{display: section === 'validation' ? undefined : 'none'}} id="sec-validation">
            <Panel
              title={`Validation Rules (${session.validation.checks_passed} pass · ${session.validation.checks_failed} fail · ${session.validation.checks_warned} warn)`}
              subtitle={session.validation.format_consistency_note}
              action={
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => expandAllFindings(true)}
                    className="text-[12px] font-medium text-[#3730A3] hover:underline cursor-pointer"
                  >
                    Expand All
                  </button>
                  <span className="text-[#CDD0DE]">|</span>
                  <button
                    type="button"
                    onClick={() => expandAllFindings(false)}
                    className="text-[12px] font-medium text-[#60677C] hover:underline cursor-pointer"
                  >
                    Collapse All
                  </button>
                  <StatusBadge label={session.validation.overall_status} />
                </div>
              }
            >
              <div className="space-y-3">
                {session.validation.mrz_detected && session.validation.mrz && (
                  <div className="border border-[#292C38] rounded-lg bg-[#0E172A] p-3 text-white space-y-1.5">
                    <div className="text-[12px] font-semibold text-[#94A3B8]">
                      Parsed ICAO Doc 9303 MRZ ({session.validation.mrz.format})
                    </div>
                    <pre className="font-mono text-[12px] text-[#E6E5EF] overflow-x-auto leading-relaxed">
                      {(session.validation.mrz.raw_lines || []).join('\n')}
                    </pre>
                  </div>
                )}

                <div className="border border-[#E6E5EF] rounded-lg divide-y divide-[#E6E5EF] max-h-80 overflow-y-auto">
                  {orderedFindings.map((f, idx) => {
                    const isOpen = Boolean(expandedFindings[idx]);
                    return (
                      <div key={idx} className="bg-white">
                        <button
                          type="button"
                          onClick={() => toggleFinding(idx)}
                          aria-expanded={isOpen}
                          className="w-full p-2.5 flex items-center justify-between gap-3 text-left hover:bg-[#F8F8FC] transition-colors cursor-pointer"
                        >
                          <div className="flex items-center gap-2 min-w-0">
                            {isOpen ? (
                              <ChevronDown className="w-3.5 h-3.5 text-[#60677C] shrink-0" />
                            ) : (
                              <ChevronRight className="w-3.5 h-3.5 text-[#60677C] shrink-0" />
                            )}
                            <span className="font-mono font-semibold text-[#1C2030] truncate">{f.rule_name}</span>
                          </div>
                          <StatusBadge label={f.status} />
                        </button>
                        {isOpen && (
                          <div className="px-8 pb-2.5 space-y-1 text-xs animate-pl-fade-in">
                            <div className="text-[#334155]">{f.explanation}</div>
                            <div className="font-mono text-[12px] text-[#60677C] break-all">
                              Evidence: {f.evidence} · Severity: {f.severity}
                            </div>
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>

                {session.qr_analysis && (
                  <div className="border border-[#E6E5EF] rounded-lg p-3 bg-[#F8F8FC] space-y-2">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-[#1C2030]">
                        QR / Barcode Consistency ({session.qr_analysis.codes_detected} decoded)
                      </span>
                      <StatusBadge label={session.qr_analysis.status} />
                    </div>
                    <p className="text-[#60677C]">{session.qr_analysis.note}</p>
                    {session.qr_analysis.comparisons.map((c, i) => (
                      <div key={i} className="flex items-center justify-between bg-white border border-[#E6E5EF] px-2.5 py-1.5 rounded-md">
                        <span>{c.explanation}</span>
                        <StatusBadge label={c.status} />
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </Panel>
          </div>

          {/* 4. Image Forensics Breakdown */}
          <div style={{display: section === 'forensics' ? undefined : 'none'}} id="sec-forensics">
            <Panel
              title="Forensic Signal Findings"
              subtitle="Heuristic compression & pixel cues — open Forensic Lab for synchronized viewport tools."
              action={<StatusBadge label={session.forensics.overall_status} />}
            >
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                {forensicsSignals.map((sig) => (
                  <div key={sig.signal_id} className="border border-[#E6E5EF] bg-[#F8F8FC] rounded-lg p-2.5 flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="font-semibold text-[#1C2030]">{sig.check}</div>
                      <div className="text-[12px] text-[#60677C] mt-0.5 leading-snug">{sig.explanation}</div>
                    </div>
                    <StatusBadge label={sig.status} />
                  </div>
                ))}
              </div>
            </Panel>
          </div>

          {/* 5. Organized Extracted Document Fields & OCR */}
          <div style={{display: section === 'extracted' ? undefined : 'none'}} id="sec-extracted">
            <Panel
              title="Document fields"
              subtitle={`${formatOcrStatus(session.ocr?.ocr_status)} · ${session.ocr?.line_count ?? 0} lines · Mean confidence ${((session.ocr?.mean_confidence ?? 0) * 100).toFixed(1)}%`}
              action={
                <button
                  type="button"
                  onClick={() => setShowRawOcr((v) => !v)}
                  className="px-2.5 py-1 rounded-md border border-[#CDD0DE] bg-white hover:bg-[#F8F8FC] text-[12px] font-medium text-[#1C2030] cursor-pointer"
                >
                  {showRawOcr ? 'Hide Raw OCR' : 'Show Raw OCR'}
                </button>
              }
            >
              <div className="space-y-3">
                {structuredEntries.length === 0 ? (
                  <p className="text-[#60677C]">No structured fields parsed from this document image.</p>
                ) : (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                    {structuredEntries.map(([key, value]) => (
                      <div key={key} className="border border-[#E6E5EF] bg-[#F8F8FC] rounded-lg px-3 py-2">
                        <div className="text-[11px] font-semibold uppercase tracking-wider text-[#60677C]">
                          {key.replace(/_/g, ' ')}
                        </div>
                        <div className="font-mono text-xs text-[#1C2030] mt-0.5 break-all">
                          {typeof value === 'object' ? JSON.stringify(value) : String(value)}
                        </div>
                      </div>
                    ))}
                  </div>
                )}

                {showRawOcr && (
                  <pre className="bg-[#0E172A] text-[#E6E5EF] rounded-lg p-3 font-mono text-[12px] whitespace-pre-wrap max-h-52 overflow-y-auto border border-[#292C38] animate-pl-fade-in">
                    {session.ocr?.raw_text || '(No text extracted)'}
                  </pre>
                )}
              </div>
            </Panel>
          </div>

          {/* 6. Human Officer Review & Audit Custody */}
          <div style={{display: section === 'review' ? undefined : 'none'}} id="sec-review">
            <Panel
              title="Officer decision"
              subtitle="Decisions are saved in the audit log."
            >
              {canReview ? (
                <form onSubmit={handleReview} className="space-y-3">
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div>
                      <label htmlFor="reviewer-input" className="block font-semibold text-[#334155] mb-1">
                        Reviewer Name
                      </label>
                      <input
                        id="reviewer-input"
                        type="text"
                        required
                        value={reviewer}
                        onChange={(e) => setReviewer(e.target.value)}
                        className="w-full border border-[#CDD0DE] rounded-lg px-2.5 py-1.5"
                      />
                    </div>
                    <div>
                      <label htmlFor="decision-select" className="block font-semibold text-[#334155] mb-1">
                        Officer Decision
                      </label>
                      <select
                        id="decision-select"
                        value={decision}
                        onChange={(e) => setDecision(e.target.value)}
                        className="w-full border border-[#CDD0DE] rounded-lg px-2.5 py-1.5 bg-white"
                      >
                        <option value="CLEARED_FOR_ACCEPTANCE">CLEARED FOR ACCEPTANCE</option>
                        <option value="SECONDARY_REVIEW">SECONDARY REVIEW</option>
                        <option value="ESCALATED">ESCALATED</option>
                      </select>
                    </div>
                  </div>

                  <div>
                    <label htmlFor="review-notes" className="block font-semibold text-[#334155] mb-1">
                      Review Justification Notes
                    </label>
                    <textarea
                      id="review-notes"
                      rows={2}
                      value={notes}
                      onChange={(e) => setNotes(e.target.value)}
                      placeholder="Document observations from manual inspection..."
                      className="w-full border border-[#CDD0DE] rounded-lg px-2.5 py-1.5"
                    />
                  </div>

                  <button
                    type="submit"
                    disabled={savingReview}
                    className="px-4 py-2 rounded-lg bg-[#3730A3] hover:bg-[#312E81] text-white font-semibold cursor-pointer"
                  >
                    {savingReview ? 'Recording...' : 'Record Officer Decision'}
                  </button>
                </form>
              ) : (
                <div className="rounded-lg border border-[#E6E5EF] bg-[#F8F8FC] px-3 py-2 text-[#60677C]">
                  {isPublicDemo
                    ? 'Public demonstration access is read-only. Case inspection, forensics, and redacted PDF export are enabled, while submitting or modifying human review decisions is disabled.'
                    : 'Separation of duties: Screening Officers cannot record final review decisions. A Reviewer or Administrator must review this case.'}
                </div>
              )}

              {session.human_reviews.length > 0 && (
                <div className="pt-3 mt-3 border-t border-[#E6E5EF] space-y-1.5">
                  <div className="font-semibold text-[#334155] flex items-center gap-1.5">
                    <Eye className="w-3.5 h-3.5 text-[#3730A3]" aria-hidden="true" />
                    Recorded Decisions ({session.human_reviews.length})
                  </div>
                  {session.human_reviews.map((rv) => (
                    <div
                      key={rv.id}
                      className="bg-[#F8F8FC] border border-[#E6E5EF] rounded-lg p-2.5 flex items-center justify-between gap-2 animate-pl-fade-up"
                    >
                      <div>
                        <span className="font-semibold text-[#1C2030]">{rv.reviewer}</span>:{' '}
                        <span className="text-[#334155]">{rv.notes || '(No notes)'}</span>
                        <div className="text-[12px] text-[#60677C] mt-0.5">{formatTimestampLocal(rv.created_at)}</div>
                      </div>
                      <StatusBadge label={rv.decision} />
                    </div>
                  ))}
                </div>
              )}
            </Panel>
          </div>
        </div>
      </div>
    </div>
  );
};
