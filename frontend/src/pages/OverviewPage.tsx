import { ScrollTable } from '../components/ui/ScrollTable';
import React, { useMemo } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  ClipboardList,
  FileCheck2,
  FolderKanban,
  FolderOpen,
  GitCompareArrows,
  PlusCircle,
  ShieldAlert,
  ShieldCheck,
} from 'lucide-react';
import { EmptyState } from '../components/ui/EmptyState';
import { Panel } from '../components/ui/Panel';
import { StatusBadge } from '../components/ui/StatusBadge';
import { useCountUp } from '../hooks/useCountUp';
import { formatStatusLabel, formatDocTypeLabel, formatTimestampLocal } from '../design/formatters';
import type { PageId } from '../design/tokens';
import type { HealthStatus, IntegrityCheckResult, ScreeningSummary, UserRole } from '../types';

interface OverviewPageProps {
  sessions: ScreeningSummary[];
  health: HealthStatus | null;
  healthError: string | null;
  integrity: IntegrityCheckResult | null;
  userRole: UserRole;
  loading: boolean;
  onNavigate: (page: PageId) => void;
  onOpenCase: (sessionId: string) => void;
}

export const OverviewPage: React.FC<OverviewPageProps> = ({
  sessions,
  health,
  healthError,
  integrity,
  userRole,
  loading,
  onNavigate,
  onOpenCase,
}) => {
  const canIntake = userRole === 'administrator' || userRole === 'screening_officer';

  const stats = useMemo(() => {
    const total = sessions.length;
    const cleanCount = sessions.filter(
      (s) => s.risk_category === 'NO ANOMALIES DETECTED IN COMPLETED CHECKS',
    ).length;
    const reviewReq = sessions.filter(
      (s) => s.risk_category === 'REVIEW REQUIRED' || s.risk_category === 'INSUFFICIENT EVIDENCE',
    ).length;
    const highPriority = sessions.filter((s) => s.risk_category === 'HIGH REVIEW PRIORITY').length;
    const registryConflicts = sessions.filter((s) => s.registry_status === 'CONFLICT').length;

    const categoryCounts: Record<string, number> = {};
    for (const s of sessions) {
      const key = s.detected_document_type || 'unknown';
      categoryCounts[key] = (categoryCounts[key] || 0) + 1;
    }
    const categories = Object.entries(categoryCounts).sort((a, b) => b[1] - a[1]);

    const flaggedCases = sessions
      .filter(
        (s) =>
          s.risk_category === 'HIGH REVIEW PRIORITY' ||
          s.risk_category === 'REVIEW REQUIRED' ||
          s.risk_category === 'INSUFFICIENT EVIDENCE' ||
          s.registry_status === 'CONFLICT',
      )
      .sort((a, b) => (b.review_priority_score ?? 0) - (a.review_priority_score ?? 0))
      .slice(0, 5);

    return {
      total,
      cleanCount,
      reviewReq,
      highPriority,
      registryConflicts,
      categories,
      flaggedCases,
    };
  }, [sessions]);

  const pctOf = (count: number) => Math.round((count / Math.max(1, stats.total)) * 100);
  const animTotal = useCountUp(loading ? 0 : stats.total);
  const animReview = useCountUp(loading ? 0 : stats.reviewReq);
  const animHigh = useCountUp(loading ? 0 : stats.highPriority);

  return (
    <div className="space-y-5 lg:space-y-6">
      {healthError && (
        <div role="alert" className="rounded-lg border border-[#FECACA] bg-[#FEF2F2] px-4 py-2.5 text-xs text-[#991B1B] flex items-center gap-2 animate-pl-fade-up">
          <AlertCircle className="w-4 h-4 shrink-0" aria-hidden="true" />
          <span>Backend connection alert: {healthError}</span>
        </div>
      )}

      <section className="welcome flex flex-wrap items-center justify-between gap-5 rounded-2xl bg-[#4338CA] text-white p-6 lg:p-8">
        <div>
        <p className="flex items-center gap-2 text-xs sm:text-sm text-indigo-100">
          <ShieldCheck size={16} />{' '}
          {health
            ? health.demo_mode
              ? 'Isolated Demo Workspace'
              : health.storage_backend === 'supabase'
                ? 'Supabase Hosted Workspace'
                : 'Local Workstation'
            : 'Engine Unavailable'}
        </p>
          <h2 className="mt-2 text-2xl lg:text-3xl font-semibold tracking-tight">Welcome, {formatStatusLabel(userRole)}</h2>
        </div>
        <div className="flex flex-wrap gap-3 text-sm font-semibold">
          <button onClick={() => onNavigate('cases')} className="flex items-center gap-2 rounded-lg border border-indigo-300 px-4 py-3 hover:bg-indigo-800">
            <FolderKanban size={17} /> Browse cases
          </button>
          {canIntake && (
            <button onClick={() => onNavigate('new-screening')} className="flex items-center gap-2 rounded-lg bg-white text-indigo-800 px-4 py-3 hover:bg-indigo-50">
              <PlusCircle size={17} /> Start screening
            </button>
          )}
        </div>
      </section>

      <section aria-label="Operational metrics" className="grid grid-cols-2 xl:grid-cols-4 gap-3 lg:gap-5">
        {[
          { label: 'Total Screenings', value: animTotal, icon: ClipboardList, color: 'text-[#4338CA]', tint: 'bg-indigo-50', detail: 'Visible cases' },
          { label: 'No anomalies', value: stats.cleanCount, icon: CheckCircle2, color: 'text-emerald-700', tint: 'bg-emerald-50', detail: 'In completed checks' },
          { label: 'Review queue', value: animReview, icon: AlertCircle, color: 'text-amber-700', tint: 'bg-amber-50', detail: 'Review or insufficient evidence' },
          { label: 'High priority', value: animHigh, icon: ShieldAlert, color: 'text-red-700', tint: 'bg-red-50', detail: stats.registryConflicts + ' registry conflicts overall' },
        ].map(({ label, value, icon: Icon, color, tint, detail }) => (
          <article key={label} className="surface p-4 lg:p-5">
            <div className="flex items-center justify-between gap-1 text-sm font-medium text-slate-600">
              {label}
              <span className={`${color} ${tint} rounded-xl p-2 hidden sm:block`}><Icon size={19} /></span>
            </div>
            {loading ? <div className="my-2 h-8 w-14 rounded bg-slate-100 animate-pulse" /> : (
              <div className={`my-1 text-3xl font-semibold tabular-nums ${color}`}>{value}</div>
            )}
            <div className="text-xs text-slate-500">{detail}</div>
          </article>
        ))}
      </section>

      <Panel
        title="Recent Case Activity"
        subtitle="Select a case to review the evidence."
        noPadding
        action={
          <button
            type="button"
            onClick={() => onNavigate('cases')}
            className="text-xs font-medium text-[#3730A3] hover:underline cursor-pointer"
          >
            Open Case Registry
          </button>
        }
      >
        {loading && sessions.length === 0 ? (
          <div className="p-4 space-y-2.5" aria-label="Loading recent screening cases">
            {[0, 1, 2, 3].map((row) => (
              <div key={row} className="h-8 rounded-md bg-[#F2F1F8] animate-pulse" />
            ))}
          </div>
        ) : sessions.length === 0 ? (
          <EmptyState
            icon={FolderOpen}
            title="No screening cases recorded yet"
            description={
              canIntake
                ? 'Start a new document screening or run a demonstration specimen to populate the local custody ledger.'
                : 'No screening cases are available in this workspace yet.'
            }
            action={
              canIntake ? (
                <button
                  type="button"
                  onClick={() => onNavigate('new-screening')}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#3730A3] hover:bg-[#312E81] text-white text-xs font-medium cursor-pointer"
                >
                  <PlusCircle className="w-3.5 h-3.5" aria-hidden="true" />
                  Start New Screening
                </button>
              ) : undefined
            }
          />
        ) : (
          <ScrollTable label="Recent cases">
            <table className="w-full text-xs text-left">
              <thead className="bg-[#F8F8FC] border-b border-[#E6E5EF] text-[12px] uppercase tracking-wider text-[#60677C]">
                <tr>
                  <th className="py-2.5 px-4 font-semibold">Case ID</th>
                  <th className="py-2.5 px-3 font-semibold">Document Type</th>
                  <th className="py-2.5 px-3 font-semibold">Validation</th>
                  <th className="py-2.5 px-3 font-semibold">Forensics</th>
                  <th className="py-2.5 px-3 font-semibold">Registry</th>
                  <th className="py-2.5 px-4 font-semibold text-right">Priority</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E6E5EF]">
                {sessions.slice(0, 8).map((s) => (
                  <tr
                    key={s.id}
                    onClick={() => onOpenCase(s.id)}
                    className="hover:bg-[#F8F8FC] cursor-pointer transition-colors"
                  >
                    <td className="py-2.5 px-4 font-mono font-semibold text-[#4338CA] whitespace-nowrap">
                      <button type="button" className="hover:underline cursor-pointer">{s.id}</button>
                    </td>
                    <td className="py-2.5 px-3 text-[#334155] whitespace-nowrap">
                      {formatDocTypeLabel(s.detected_document_type)}
                    </td>
                    <td className="py-2.5 px-3">
                      <StatusBadge label={s.validation_status || 'NOT_CHECKED'} />
                    </td>
                    <td className="py-2.5 px-3">
                      <StatusBadge label={s.forensics_status || 'NOT_APPLICABLE'} />
                    </td>
                    <td className="py-2.5 px-3">
                      <StatusBadge label={s.registry_status || 'NOT_CHECKED'} />
                    </td>
                    <td className="py-2.5 px-4 text-right font-mono font-semibold text-[#1C2030] whitespace-nowrap">
                      {s.review_priority_score !== null ? `${s.review_priority_score}/100` : '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </ScrollTable>
        )}
      </Panel>
      {stats.flaggedCases.length > 0 && (
        <Panel
          title="Priority Review Queue"
          subtitle="Cases that need attention."
          noPadding
          action={
            <button
              type="button"
              onClick={() => onNavigate('cases')}
              className="text-xs font-medium text-[#3730A3] hover:underline cursor-pointer"
            >
              View All Cases →
            </button>
          }
        >
          <div className="divide-y divide-[#E6E5EF]">
            {stats.flaggedCases.map((fc) => (
              <button
                key={fc.id}
                type="button"
                onClick={() => onOpenCase(fc.id)}
                className="w-full px-4 py-3 flex flex-wrap items-center justify-between gap-2 text-left hover:bg-[#F8F8FC] transition-colors cursor-pointer"
              >
                <div className="flex items-center gap-3 min-w-0">
                  <span className="font-mono text-xs font-semibold text-[#4338CA]">{fc.id}</span>
                  <span className="text-xs text-[#334155] truncate">
                    {formatDocTypeLabel(fc.detected_document_type)}
                  </span>
                  <span className="text-[12px] text-[#60677C] hidden sm:inline">
                    {formatTimestampLocal(fc.created_at)}
                  </span>
                </div>
                <div className="flex items-center gap-2.5 shrink-0">
                  <span className="font-mono text-xs font-semibold text-[#1C2030]">
                    {fc.review_priority_score ?? '—'}/100
                  </span>
                  <StatusBadge
                    label={
                      fc.registry_status === 'CONFLICT' &&
                      fc.risk_category === 'NO ANOMALIES DETECTED IN COMPLETED CHECKS'
                        ? 'CONFLICT'
                        : fc.risk_category || fc.status
                    }
                  />
                </div>
              </button>
            ))}
          </div>
        </Panel>
      )}


      <div className="grid gap-5 lg:grid-cols-2">
        <Panel
          title="Priority & Category Distribution"
          subtitle="Based on visible screenings."
        >
          {stats.total === 0 ? (
            <p className="text-xs text-[#60677C] py-2 text-center">
              Distributions populate once cases are stored.
            </p>
          ) : (
            <div className="space-y-4 text-xs">
              <div className="space-y-2">
                <div className="text-[12px] font-semibold uppercase tracking-wider text-[#60677C]">
                  Priority Triage Split
                </div>
                <div className="h-2 w-full rounded-[2px] bg-[#E6E5EF] overflow-hidden flex">
                  {stats.cleanCount > 0 && (
                    <div
                      className="bg-[#059669] transition-[width] duration-500 ease-out"
                      style={{ width: `${pctOf(stats.cleanCount)}%` }}
                      title={`No Anomalies Detected: ${stats.cleanCount}`}
                    />
                  )}
                  {stats.reviewReq > 0 && (
                    <div
                      className="bg-[#D97706] transition-[width] duration-500 ease-out"
                      style={{ width: `${pctOf(stats.reviewReq)}%` }}
                      title={`Review Required / Insufficient: ${stats.reviewReq}`}
                    />
                  )}
                  {stats.highPriority > 0 && (
                    <div
                      className="bg-[#DC2626] transition-[width] duration-500 ease-out"
                      style={{ width: `${pctOf(stats.highPriority)}%` }}
                      title={`High Review Priority: ${stats.highPriority}`}
                    />
                  )}
                </div>
                <div className="space-y-1 text-[12px]">
                  <div className="flex items-center justify-between text-[#334155]">
                    <span className="inline-flex items-center gap-1.5">
                      <span className="w-2 h-2 rounded-full bg-[#059669]" />
                      No Anomalies Detected
                    </span>
                    <span className="font-mono font-medium">
                      {stats.cleanCount} ({pctOf(stats.cleanCount)}%)
                    </span>
                  </div>
                  <div className="flex items-center justify-between text-[#334155]">
                    <span className="inline-flex items-center gap-1.5">
                      <span className="w-2 h-2 rounded-full bg-[#D97706]" />
                      Review / Insufficient
                    </span>
                    <span className="font-mono font-medium">
                      {stats.reviewReq} ({pctOf(stats.reviewReq)}%)
                    </span>
                  </div>
                  <div className="flex items-center justify-between text-[#334155]">
                    <span className="inline-flex items-center gap-1.5">
                      <span className="w-2 h-2 rounded-full bg-[#DC2626]" />
                      High Review Priority
                    </span>
                    <span className="font-mono font-medium">
                      {stats.highPriority} ({pctOf(stats.highPriority)}%)
                    </span>
                  </div>
                </div>
              </div>

              <div className="border-t border-[#E6E5EF] pt-3 space-y-2">
                <div className="text-[12px] font-semibold uppercase tracking-wider text-[#60677C]">
                  Document Categories
                </div>
                {stats.categories.map(([cat, count]) => {
                  const pct = pctOf(count);
                  return (
                    <div key={cat} className="space-y-1">
                      <div className="flex items-center justify-between text-[12px]">
                        <span className="font-medium text-[#334155]">{formatDocTypeLabel(cat)}</span>
                        <span className="font-mono text-[#60677C]">
                          {count} ({pct}%)
                        </span>
                      </div>
                      <div className="h-2 bg-[#E6E5EF] rounded-full overflow-hidden">
                        <div className="h-full bg-[#4338CA] rounded-full transition-[width] duration-500 ease-out" style={{ width: `${pct}%` }} />
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </Panel>

        <div className="space-y-4">
          <Panel title="Engine status" subtitle="Processing and evidence checks">
            <div className="space-y-4 text-sm">
              <div className="flex justify-between">Engine readiness <StatusBadge raw tone={health ? 'success' : 'danger'} label={health ? 'Online' : 'Offline'} /></div>
              <div className="flex items-center justify-between">
                <span className="text-[#334155] flex items-center gap-1.5">
                  <FileCheck2 className="w-3.5 h-3.5 text-[#60677C]" aria-hidden="true" />
                  OCR (RapidOCR ONNX)
                </span>
                <StatusBadge
                  label={health?.ocr.available ? 'Ready' : 'Unavailable'}
                  raw
                  tone={health?.ocr.available ? 'success' : 'danger'}
                />
              </div>
              <div className="flex items-center justify-between">
                <span className="text-[#334155] flex items-center gap-1.5">
                  <CheckCircle2 className="w-3.5 h-3.5 text-[#60677C]" aria-hidden="true" />
                  Face (YuNet + SFace)
                </span>
                <StatusBadge
                  label={health?.face_models.available ? 'Verified' : health?.face_models.status || 'Unavailable'}
                  raw={Boolean(health?.face_models.available)}
                  tone={health?.face_models.available ? 'success' : 'danger'}
                />
              </div>
              <div className="flex items-center justify-between">
                <span className="text-[#334155] flex items-center gap-1.5">
                  <ShieldAlert className="w-3.5 h-3.5 text-[#60677C]" aria-hidden="true" />
                  Local Audit Chain
                </span>
                <StatusBadge
                  label={integrity ? (integrity.valid ? 'Verified' : 'Alert') : 'Role-Scoped'}
                  raw
                  tone={integrity ? (integrity.valid ? 'success' : 'danger') : 'neutral'}
                />
              </div>
            </div>
          </Panel>
          <div className="grid sm:grid-cols-2 gap-3 text-sm text-indigo-800 font-medium">
            <button className="surface p-4 flex items-center gap-2" onClick={() => onNavigate('cross-compare')}><GitCompareArrows size={18} /> Compare documents</button>
            <button className="surface p-4 flex items-center gap-2" onClick={() => onNavigate('audit-health')}><ShieldCheck size={18} /> Audit and health</button>
          </div>
        </div>
      </div>
    </div>
  );
};
