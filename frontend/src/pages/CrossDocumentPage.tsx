import { ScrollTable } from '../components/ui/ScrollTable';
import React, { useEffect, useState } from 'react';
import { ArrowLeftRight, GitCompareArrows } from 'lucide-react';
import { compareCrossDocuments } from '../api';
import { EmptyState } from '../components/ui/EmptyState';
import { Panel } from '../components/ui/Panel';
import { StatusBadge } from '../components/ui/StatusBadge';
import { formatDocTypeLabel } from '../design/formatters';
import type { PageId } from '../design/tokens';
import type { CrossDocumentCompareResponse, ScreeningSummary } from '../types';

interface CrossDocumentPageProps {
  sessions: ScreeningSummary[];
  initialSessionId?: string | null;
  onNavigate: (page: PageId) => void;
}

export const CrossDocumentPage: React.FC<CrossDocumentPageProps> = ({
  sessions,
  initialSessionId,
  onNavigate,
}) => {
  const [docA, setDocA] = useState<string>(initialSessionId || sessions[0]?.id || '');
  const [docB, setDocB] = useState<string>(sessions[1]?.id || '');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<CrossDocumentCompareResponse | null>(null);

  useEffect(() => {
    if (!docA && sessions[0]) setDocA(sessions[0].id);
    if (!docB && sessions.length > 1) {
      const alt = sessions.find((s) => s.id !== (docA || sessions[0]?.id));
      if (alt) setDocB(alt.id);
    }
  }, [sessions, docA, docB]);

  if (sessions.length < 2) {
    return (
      <Panel>
        <EmptyState
          icon={GitCompareArrows}
          title="Two stored documents are required for 1:1 comparison"
          description="Cross-Document Check compares identity attributes (name, date of birth, nationality, gender) between any two operator-selected cases."
          action={
            <div className="flex flex-wrap items-center justify-center gap-2">
              <button
                type="button"
                onClick={() => onNavigate('new-screening')}
                className="inline-flex items-center gap-1.5 rounded-lg bg-[#4338CA] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#3730A3] cursor-pointer transition-colors"
              >
                Open Demo Specimens &amp; Intake
              </button>
              <button
                type="button"
                onClick={() => onNavigate('cases')}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[#CDD0DE] bg-white px-3.5 py-2 text-xs font-medium text-[#1C2030] hover:bg-[#F8F8FC] cursor-pointer transition-colors"
              >
                Browse Cases
              </button>
            </div>
          }
        />
      </Panel>
    );
  }

  const handleSwap = () => {
    setDocA(docB);
    setDocB(docA);
    setResult(null);
  };

  const handleCompare = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!docA || !docB) return;
    setLoading(true);
    setError(null);
    try {
      const res = await compareCrossDocuments(docA, docB);
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Cross-document comparison failed.');
      setResult(null);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-4 text-xs">
      <Panel
        title="1:1 Cross-Document Identity Verification"
        subtitle="Choose two cases to compare their details."
      >
        <form onSubmit={handleCompare} className="grid grid-cols-1 md:grid-cols-12 gap-3 items-end">
          <div className="md:col-span-5">
            <label htmlFor="cross-doc-a" className="block font-semibold text-[#334155] mb-1">
              Document A
            </label>
            <select
              id="cross-doc-a"
              value={docA}
              onChange={(e) => setDocA(e.target.value)}
              className="w-full rounded-lg border border-[#CDD0DE] bg-white px-3 py-2 text-xs text-[#1C2030] font-mono"
            >
              {sessions.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.id} · {formatDocTypeLabel(s.detected_document_type ?? s.doc_category_hint)}
                </option>
              ))}
            </select>
          </div>

          <div className="md:col-span-1 flex justify-center">
            <button
              type="button"
              onClick={handleSwap}
              aria-label="Swap Document A and Document B"
              title="Swap Document A and Document B"
              className="p-2 rounded-lg border border-[#CDD0DE] bg-[#F8F8FC] hover:bg-[#F1F5F9] text-[#334155] cursor-pointer transition-colors"
            >
              <ArrowLeftRight className="w-3.5 h-3.5" />
            </button>
          </div>

          <div className="md:col-span-4">
            <label htmlFor="cross-doc-b" className="block font-semibold text-[#334155] mb-1">
              Document B
            </label>
            <select
              id="cross-doc-b"
              value={docB}
              onChange={(e) => setDocB(e.target.value)}
              className="w-full rounded-lg border border-[#CDD0DE] bg-white px-3 py-2 text-xs text-[#1C2030] font-mono"
            >
              {sessions.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.id} · {formatDocTypeLabel(s.detected_document_type ?? s.doc_category_hint)}
                </option>
              ))}
            </select>
          </div>

          <div className="md:col-span-2">
            <button
              type="submit"
              disabled={loading || !docA || !docB || docA === docB}
              className="w-full inline-flex items-center justify-center gap-1.5 rounded-lg bg-[#4338CA] hover:bg-[#3730A3] disabled:bg-[#CDD0DE] text-white font-semibold py-2 px-3 cursor-pointer disabled:cursor-not-allowed transition-colors"
            >
              <GitCompareArrows className="w-3.5 h-3.5" aria-hidden="true" />
              {loading ? 'Comparing...' : 'Compare'}
            </button>
          </div>
        </form>

        {docA === docB && (
          <p className="mt-2 text-[#B45309]">Select two distinct screening cases to run a comparison.</p>
        )}
        {error && (
          <div role="alert" className="mt-3 rounded-lg border border-[#FECACA] bg-[#FEF2F2] px-3 py-2 text-[#B91C1C]">
            {error}
          </div>
        )}
      </Panel>

      {result && (
        <div className="animate-pl-fade-up">
          <Panel
            title="Comparison Matrix"
          subtitle={result.summary}
          action={<StatusBadge label={result.overall_status} />}
          noPadding
        >
          <div>
            <div className="grid grid-cols-3 divide-x divide-[#E6E5EF] border-b border-[#E6E5EF] bg-[#F8F8FC]">
              <div className="p-3.5">
                <div className="text-[12px] uppercase tracking-wider text-[#60677C]">Matching Fields</div>
                <div className="text-xl font-semibold font-mono text-[#047857] mt-1">{result.matched_count}</div>
              </div>
              <div className="p-3.5">
                <div className="text-[12px] uppercase tracking-wider text-[#60677C]">Inconsistent Fields</div>
                <div className="text-xl font-semibold font-mono text-[#B91C1C] mt-1">{result.inconsistent_count}</div>
              </div>
              <div className="p-3.5">
                <div className="text-[12px] uppercase tracking-wider text-[#60677C]">Unavailable Fields</div>
                <div className="text-xl font-semibold font-mono text-[#B45309] mt-1">{result.unavailable_count}</div>
              </div>
            </div>

            <ScrollTable label="Comparison matrix">
              <table className="min-w-full divide-y divide-[#E6E5EF] text-left">
                <thead className="bg-white text-[12px] uppercase tracking-wider text-[#60677C] border-b border-[#E6E5EF]">
                  <tr>
                    <th className="py-2.5 px-4">Identity Attribute</th>
                    <th className="py-2.5 px-3">
                      {result.session_a.id} ({formatDocTypeLabel(result.session_a.document_type)})
                    </th>
                    <th className="py-2.5 px-3">
                      {result.session_b.id} ({formatDocTypeLabel(result.session_b.document_type)})
                    </th>
                    <th className="py-2.5 px-3">Result</th>
                    <th className="py-2.5 px-4">Detail</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E6E5EF] bg-white">
                  {result.comparisons.map((c) => (
                    <tr key={c.field} className="hover:bg-[#F8F8FC]">
                      <td className="py-2.5 px-4 font-semibold text-[#1C2030]">{c.field}</td>
                      <td className="py-2.5 px-3 font-mono text-[#334155]">{c.doc_a_value}</td>
                      <td className="py-2.5 px-3 font-mono text-[#334155]">{c.doc_b_value}</td>
                      <td className="py-2.5 px-3">
                        <StatusBadge label={c.status} />
                      </td>
                      <td className="py-2.5 px-4 text-[#60677C]">{c.detail}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </ScrollTable>

            <div className="px-4 py-2.5 bg-[#F8F8FC] border-t border-[#E6E5EF] text-[12px] text-[#60677C]">
              {result.note}
            </div>
          </div>
          </Panel>
        </div>
      )}
    </div>
  );
};
