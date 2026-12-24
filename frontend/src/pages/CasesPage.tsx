import { ScrollTable } from '../components/ui/ScrollTable';
import React, { useMemo, useState } from 'react';
import { Check, Copy, Eye, FolderKanban, PlusCircle, Search, Trash2 } from 'lucide-react';
import { ConfirmDialog } from '../components/ui/ConfirmDialog';
import { EmptyState } from '../components/ui/EmptyState';
import { Panel } from '../components/ui/Panel';
import { StatusBadge } from '../components/ui/StatusBadge';
import { useToast } from '../components/ui/ToastProvider';
import { formatDocTypeLabel, formatStatusLabel, formatTimestampLocal } from '../design/formatters';
import type { PageId } from '../design/tokens';
import type { ScreeningSession, ScreeningSummary, UserRole } from '../types';

interface CasesPageProps {
  sessions: ScreeningSummary[];
  activeSession: ScreeningSession | null;
  userRole: UserRole;
  isPublicDemo?: boolean;
  loading: boolean;
  onOpenCase: (sessionId: string) => Promise<void>;
  onDeleteCase: (sessionId: string) => Promise<void>;
  onNavigate: (page: PageId) => void;
}

export const CasesPage: React.FC<CasesPageProps> = ({
  sessions,
  activeSession,
  userRole,
  isPublicDemo = false,
  loading,
  onOpenCase,
  onDeleteCase,
  onNavigate,
}) => {
  const canCreateOrDelete = !isPublicDemo && (userRole === 'administrator' || userRole === 'screening_officer');
  const [query, setQuery] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('ALL');
  const [riskFilter, setRiskFilter] = useState('ALL');
  const [pendingDelete, setPendingDelete] = useState<ScreeningSummary | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);
  const { pushToast } = useToast();

  const handleCopy = async (key: string, text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedKey(key);
      pushToast(key.startsWith('id-') ? `Copied Case ID ${text}` : 'Copied full SHA-256 evidence digest.', 'success');
      window.setTimeout(() => setCopiedKey((prev) => (prev === key ? null : prev)), 1500);
    } catch {
      pushToast('Clipboard API unavailable in this browser.', 'warning');
    }
  };

  const documentCategories = useMemo(() => {
    const set = new Set<string>();
    sessions.forEach((s) => {
      if (s.detected_document_type) set.add(s.detected_document_type);
    });
    return ['ALL', ...Array.from(set).sort()];
  }, [sessions]);

  const riskCategories = useMemo(() => {
    const set = new Set<string>();
    sessions.forEach((s) => {
      if (s.risk_category) set.add(s.risk_category);
    });
    return ['ALL', ...Array.from(set).sort()];
  }, [sessions]);

  const filteredSessions = useMemo(() => {
    const q = query.trim().toLowerCase();
    return sessions.filter((s) => {
      if (categoryFilter !== 'ALL' && s.detected_document_type !== categoryFilter) {
        return false;
      }
      if (riskFilter !== 'ALL' && s.risk_category !== riskFilter) {
        return false;
      }
      if (!q) return true;
      return (
        s.id.toLowerCase().includes(q) ||
        s.sha256_hash.toLowerCase().includes(q) ||
        (s.detected_document_type ?? '').toLowerCase().includes(q) ||
        (s.risk_category ?? '').toLowerCase().includes(q)
      );
    });
  }, [sessions, query, categoryFilter, riskFilter]);

  const handleConfirmDelete = async () => {
    if (!pendingDelete) return;
    setDeleting(true);
    setActionError(null);
    try {
      const targetId = pendingDelete.id;
      await onDeleteCase(targetId);
      setPendingDelete(null);
      pushToast(`Deleted case ${targetId} and its preserved local evidence.`, 'info');
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Failed to delete screening case.';
      setActionError(msg);
      pushToast(msg, 'error');
    } finally {
      setDeleting(false);
    }
  };

  return (
    <div className="space-y-4">
      <Panel
        title={`Case Registry (${filteredSessions.length}${filteredSessions.length !== sessions.length ? ` of ${sessions.length}` : ''})`}
        subtitle="Select a case to see its results."
        action={
          canCreateOrDelete ? (
            <button
              type="button"
              onClick={() => onNavigate('new-screening')}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#4338CA] px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-[#3730A3] cursor-pointer transition-colors"
            >
              <PlusCircle className="h-3.5 w-3.5" aria-hidden="true" />
              New Screening
            </button>
          ) : undefined
        }
      >
        <div className="mb-3.5 grid grid-cols-1 gap-2.5 md:grid-cols-12">
          <div className="relative md:col-span-6">
            <Search
              className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#60677C]"
              aria-hidden="true"
            />
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search Case ID, SHA-256 digest, or priority..."
              aria-label="Search screening cases"
              className="w-full rounded-lg border border-[#CDD0DE] bg-white py-2 pl-8.5 pr-3 text-xs text-[#1C2030] placeholder:text-[#94A3B8]"
            />
          </div>

          <div className="md:col-span-3">
            <label htmlFor="case-category-filter" className="sr-only">
              Filter by document category
            </label>
            <select
              id="case-category-filter"
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
              className="w-full rounded-lg border border-[#CDD0DE] bg-white px-3 py-2 text-xs text-[#1C2030]"
            >
              {documentCategories.map((cat) => (
                <option key={cat} value={cat}>
                  {cat === 'ALL' ? 'All Document Categories' : formatDocTypeLabel(cat)}
                </option>
              ))}
            </select>
          </div>

          <div className="md:col-span-3">
            <label htmlFor="case-risk-filter" className="sr-only">
              Filter by review priority status
            </label>
            <select
              id="case-risk-filter"
              value={riskFilter}
              onChange={(e) => setRiskFilter(e.target.value)}
              className="w-full rounded-lg border border-[#CDD0DE] bg-white px-3 py-2 text-xs text-[#1C2030]"
            >
              {riskCategories.map((rc) => (
                <option key={rc} value={rc}>
                  {rc === 'ALL' ? 'All Priority Levels' : formatStatusLabel(rc)}
                </option>
              ))}
            </select>
          </div>
        </div>

        {actionError && (
          <div className="mb-3 rounded-lg border border-[#FECACA] bg-[#FEF2F2] px-3 py-2 text-xs text-[#991B1B]" role="alert">
            {actionError}
          </div>
        )}

        {sessions.length === 0 ? (
          <EmptyState
            icon={FolderKanban}
            title={loading ? 'Loading screening cases...' : 'No screening cases stored'}
            description="Upload an identity specimen or run a demo scenario in New Screening to create an auditable case."
            action={
              canCreateOrDelete ? (
                <button
                  type="button"
                  onClick={() => onNavigate('new-screening')}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-[#3730A3] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#312E81] cursor-pointer"
                >
                  Start New Screening
                </button>
              ) : undefined
            }
          />
        ) : filteredSessions.length === 0 ? (
          <EmptyState
            icon={Search}
            title="No matching cases"
            description="Clear or adjust your search criteria to view stored cases."
            action={
              <button
                type="button"
                onClick={() => {
                  setQuery('');
                  setCategoryFilter('ALL');
                  setRiskFilter('ALL');
                }}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[#CDD0DE] bg-white px-3 py-1.5 text-xs font-medium text-[#1C2030] hover:bg-[#F8F8FC] cursor-pointer"
              >
                Reset Filters
              </button>
            }
          />
        ) : (
          <ScrollTable label="Case registry" className="case-table border border-[#E6E5EF] rounded-xl">
            <table className="min-w-full divide-y divide-[#E6E5EF] text-left text-xs">
              <thead className="bg-[#F8F8FC]">
                <tr className="text-[11px] font-semibold uppercase tracking-wider text-[#60677C]">
                  <th className="py-2.5 px-2.5">Case ID</th>
                  <th className="py-2.5 px-2">Document</th>
                  <th className="py-2.5 px-2">Timestamp</th>
                  <th className="py-2.5 px-2">Priority</th>
                  <th className="py-2.5 px-2">Checks &amp; Registry</th>
                  <th className="py-2.5 px-2">SHA-256</th>
                  <th className="py-2.5 px-2.5 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E6E5EF] bg-white">
                {filteredSessions.map((item) => {
                  const isActiveDetail = activeSession?.id === item.id;
                  const idCopied = copiedKey === `id-${item.id}`;
                  const hashCopied = copiedKey === `sha-${item.id}`;
                  const score = item.review_priority_score ?? 0;

                  return (
                    <tr key={item.id} className={isActiveDetail ? 'bg-[#F3F2FF]' : 'hover:bg-[#F8F8FC] transition-colors'}>
                      <td className="py-2.5 px-2.5 whitespace-nowrap">
                        <div className="inline-flex items-center gap-1">
                          <span className="font-mono font-semibold text-[#4338CA]">{item.id}</span>
                          <button
                            type="button"
                            onClick={() => void handleCopy(`id-${item.id}`, item.id)}
                            aria-label={`Copy full case ID ${item.id}`}
                            title="Copy full Case ID"
                            className="p-0.5 rounded text-[#60677C] hover:text-[#4338CA] cursor-pointer"
                          >
                            {idCopied ? <Check className="w-3 h-3 text-[#047857]" /> : <Copy className="w-3 h-3" />}
                          </button>
                        </div>
                      </td>
                      <td className="py-2.5 px-2 whitespace-nowrap">
                        <StatusBadge
                          label={formatDocTypeLabel(item.detected_document_type ?? item.doc_category_hint)}
                          raw
                          tone={item.detected_document_type === 'unknown' ? 'warning' : 'teal'}
                        />
                      </td>
                      <td className="py-2.5 px-2 text-[12px] text-[#334155]">
                        {formatTimestampLocal(item.created_at)}
                      </td>
                      <td className="py-2.5 px-2">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="font-mono font-semibold text-[#1C2030]">
                            {item.review_priority_score ?? '—'}/100
                          </span>
                          <StatusBadge label={item.risk_category ?? item.status} />
                        </div>
                      </td>
                      <td className="py-2.5 px-2">
                        <div className="flex flex-wrap items-center gap-1">
                          <StatusBadge label={item.validation_status ?? 'NOT_CHECKED'} />
                          <StatusBadge label={item.forensics_status ?? 'NOT_APPLICABLE'} />
                          {item.registry_status && <StatusBadge label={item.registry_status} />}
                        </div>
                      </td>
                      <td className="py-2.5 px-2 whitespace-nowrap">
                        <div className="inline-flex items-center gap-1">
                          <span className="font-mono text-[12px] text-[#60677C]" title={item.sha256_hash}>
                            {item.sha256_hash.slice(0, 8)}…
                          </span>
                          <button
                            type="button"
                            onClick={() => void handleCopy(`sha-${item.id}`, item.sha256_hash)}
                            aria-label={`Copy full SHA-256 hash for ${item.id}`}
                            title="Copy full SHA-256 digest"
                            className="p-0.5 rounded text-[#60677C] hover:text-[#4338CA] cursor-pointer"
                          >
                            {hashCopied ? <Check className="w-3 h-3 text-[#047857]" /> : <Copy className="w-3 h-3" />}
                          </button>
                        </div>
                      </td>
                      <td className="py-2.5 px-2.5 text-right whitespace-nowrap">
                        <div className="inline-flex items-center justify-end gap-1">
                          <button
                            type="button"
                            onClick={() => void onOpenCase(item.id)}
                            className="inline-flex items-center gap-1 rounded-lg border border-[#CDD0DE] bg-white px-2 py-1 text-[12px] font-medium text-[#1C2030] hover:bg-[#F8F8FC] cursor-pointer transition-colors"
                          >
                            <Eye className="h-3.5 w-3.5 text-[#4338CA]" aria-hidden="true" />
                            Inspect
                          </button>
                          {canCreateOrDelete && (
                            <button
                              type="button"
                              onClick={() => setPendingDelete(item)}
                              aria-label={`Delete screening case ${item.id}`}
                              className="inline-flex items-center gap-1 rounded-lg border border-[#FECACA] bg-white px-2 py-1 text-[12px] font-medium text-[#B91C1C] hover:bg-[#FEF2F2] cursor-pointer transition-colors"
                            >
                              <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                              Delete
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </ScrollTable>
        )}
      </Panel>

      <ConfirmDialog
        open={pendingDelete !== null}
        title="Delete Screening Case and Evidence"
        message={
          pendingDelete
            ? `This permanently deletes case ${pendingDelete.id}, its preserved evidence bytes, derived heatmaps, and screening records from the local workspace.`
            : ''
        }
        confirmLabel="Delete Case"
        busy={deleting}
        onCancel={() => {
          if (!deleting) setPendingDelete(null);
        }}
        onConfirm={() => void handleConfirmDelete()}
      />
    </div>
  );
};
