import React, { useCallback, useEffect, useState } from 'react';
import { Eye, Maximize2, Microscope, Minimize2, Move, RotateCcw, ZoomIn, ZoomOut } from 'lucide-react';
import { EmptyState } from '../components/ui/EmptyState';
import { Panel } from '../components/ui/Panel';
import { StatusBadge } from '../components/ui/StatusBadge';
import { formatDocTypeLabel, formatStatusLabel } from '../design/formatters';
import type { PageId } from '../design/tokens';
import type { ScreeningSession, ScreeningSummary } from '../types';

interface ForensicLabPageProps {
  session: ScreeningSession | null;
  sessions: ScreeningSummary[];
  onSelectSession: (id: string) => Promise<unknown>;
  onNavigate: (page: PageId) => void;
}

type ViewMode = 'side-by-side' | 'overlay' | 'original' | 'heatmap';

export const ForensicLabPage: React.FC<ForensicLabPageProps> = ({
  session,
  sessions,
  onSelectSession,
  onNavigate,
}) => {
  const [mode, setMode] = useState<ViewMode>('side-by-side');
  const [opacity, setOpacity] = useState(0.55);
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [dragging, setDragging] = useState(false);
  const [dragOrigin, setDragOrigin] = useState({ x: 0, y: 0 });
  const [showBoxes, setShowBoxes] = useState(true);
  const [selectedIdx, setSelectedIdx] = useState<number | null>(null);
  const [fullscreen, setFullscreen] = useState(false);

  const resetViewport = useCallback(() => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
  }, []);

  useEffect(() => {
    resetViewport();
    setSelectedIdx(null);
  }, [session?.id, resetViewport]);

  // Keyboard shortcuts for fast forensic navigation (+ / - / 0 / f / Escape)
  useEffect(() => {
    if (!session) return;
    const onKeyDown = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === 'INPUT' || tag === 'SELECT' || tag === 'TEXTAREA') return;
      if (e.key === '+' || e.key === '=') {
        e.preventDefault();
        setZoom((z) => Math.min(3, Number((z + 0.25).toFixed(2))));
      } else if (e.key === '-' || e.key === '_') {
        e.preventDefault();
        setZoom((z) => Math.max(0.5, Number((z - 0.25).toFixed(2))));
      } else if (e.key === '0') {
        e.preventDefault();
        resetViewport();
      } else if (e.key.toLowerCase() === 'f') {
        e.preventDefault();
        setFullscreen((fs) => !fs);
      } else if (e.key === 'Escape' && fullscreen) {
        setFullscreen(false);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [session, fullscreen, resetViewport]);

  if (!session) {
    return (
      <Panel>
        <EmptyState
          icon={Microscope}
          title="Select a case to open in Forensic Lab"
          description="Inspect preserved original evidence alongside backend-generated ELA / noise-residual heatmaps, localized regions, and EXIF telemetry."
          action={
            <div className="flex flex-wrap justify-center gap-2">
              {sessions.length > 0 && (
                <select
                  aria-label="Choose saved case for Forensic Lab"
                  defaultValue=""
                  onChange={(e) => e.target.value && onSelectSession(e.target.value)}
                  className="border border-[#CDD0DE] rounded-lg px-3 py-1.5 text-xs bg-white"
                >
                  <option value="" disabled>
                    Select a saved case...
                  </option>
                  {sessions.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.id} — {formatDocTypeLabel(s.detected_document_type)}
                    </option>
                  ))}
                </select>
              )}
              <button
                type="button"
                onClick={() => onNavigate('cases')}
                className="px-3 py-1.5 rounded-lg bg-[#3730A3] text-white text-xs font-medium cursor-pointer"
              >
                Browse Cases
              </button>
            </div>
          }
        />
      </Panel>
    );
  }

  const imgW = session.quality?.width || 1;
  const imgH = session.quality?.height || 1;
  const exifEntries = Object.entries(session.metadata?.exif_summary || {});

  const focusRegion = (idx: number) => {
    const nextIdx = selectedIdx === idx ? null : idx;
    setSelectedIdx(nextIdx);
    if (nextIdx !== null) {
      const [x, y, w, h] = session.forensics.suspicious_regions[nextIdx].bbox;
      const cxRatio = (x + w / 2) / imgW - 0.5;
      const cyRatio = (y + h / 2) / imgH - 0.5;
      setZoom(1.75);
      setPan({ x: Math.round(-cxRatio * 260), y: Math.round(-cyRatio * 200) });
    } else {
      resetViewport();
    }
  };

  const stageHeightClass = fullscreen ? 'h-[calc(100vh-14.5rem)]' : 'h-[410px]';

  const renderViewportImage = (src: string, alt: string, isOverlayHost: boolean) => (
    <div
      onMouseDown={(e) => {
        setDragging(true);
        setDragOrigin({ x: e.clientX - pan.x, y: e.clientY - pan.y });
      }}
      onMouseMove={(e) => {
        if (!dragging) return;
        setPan({ x: e.clientX - dragOrigin.x, y: e.clientY - dragOrigin.y });
      }}
      onMouseUp={() => setDragging(false)}
      onMouseLeave={() => setDragging(false)}
      className={`relative border border-[#292C38] rounded-lg forensic-stage-grid ${stageHeightClass} overflow-hidden flex items-center justify-center cursor-grab active:cursor-grabbing select-none`}
    >
      <div
        className={`relative inline-block ${dragging ? '' : 'transition-transform duration-150 ease-out'}`}
        style={{ transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})` }}
      >
        <img
          src={src}
          alt={alt}
          draggable={false}
          className={`${fullscreen ? 'max-h-[calc(100vh-16rem)]' : 'max-h-[370px]'} max-w-full block`}
        />
        {isOverlayHost && mode === 'overlay' && session.forensics.heatmap_url && (
          <img
            src={session.forensics.heatmap_url}
            alt="Forensic overlay"
            draggable={false}
            style={{ opacity }}
            className="absolute inset-0 w-full h-full object-contain pointer-events-none transition-opacity duration-150"
          />
        )}
        {showBoxes &&
          session.forensics.suspicious_regions.map((r, i) => {
            const [x, y, w, h] = r.bbox;
            const active = selectedIdx === i;
            return (
              <button
                key={i}
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  focusRegion(i);
                }}
                title={`${r.source}: ${r.reason}`}
                aria-label={`Inspect anomaly region ${i + 1}: ${r.source}`}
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
  );

  const signals =
    session.forensics.signal_breakdown && session.forensics.signal_breakdown.length > 0
      ? session.forensics.signal_breakdown
      : session.forensics.findings.map((f, idx) => ({
          signal_id: String(idx),
          check: f.check,
          status: f.status,
          applicable: !['NOT_APPLICABLE', 'INCONCLUSIVE'].includes(f.status),
          localized_region_count: 0,
          confidence_caveat: '',
          metrics: {},
          explanation: f.explanation,
        }));

  const viewerStage = (
    <div key={mode} className="animate-pl-fade-in">
      {mode === 'side-by-side' ? (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <Panel
            title="Original document"
            subtitle={`SHA-256: ${session.sha256_hash.slice(0, 24)}… · ${imgW}×${imgH} px`}
          >
            {renderViewportImage(session.preview_url, 'Original preserved evidence', false)}
          </Panel>
          <Panel
            title={`Derived Forensic Map (${
              session.forensics.heatmap_kind === 'ela_jpeg'
                ? 'JPEG Error Level Analysis'
                : session.forensics.heatmap_kind === 'noise_residual_png'
                ? 'PNG High-Pass Noise Residual'
                : 'Forensic Map'
            })`}
            subtitle={`Compression Check: ${formatStatusLabel(session.forensics.ela_status)}`}
          >
            {session.forensics.heatmap_url ? (
              renderViewportImage(session.forensics.heatmap_url, 'Derived forensic heatmap', false)
            ) : (
              <div className={`${stageHeightClass} flex items-center justify-center text-[#94A3B8] border border-[#292C38] rounded-lg bg-[#0B1220]`}>
                No heatmap available for this asset
              </div>
            )}
          </Panel>
        </div>
      ) : mode === 'heatmap' ? (
        <Panel
          title={`Derived Forensic Map (${
            session.forensics.heatmap_kind === 'ela_jpeg'
              ? 'JPEG Error Level Analysis'
              : session.forensics.heatmap_kind === 'noise_residual_png'
              ? 'PNG High-Pass Noise Residual'
              : 'Forensic Map'
          })`}
        >
          {session.forensics.heatmap_url ? (
            renderViewportImage(session.forensics.heatmap_url, 'Derived forensic heatmap', false)
          ) : (
            <div className={`${stageHeightClass} flex items-center justify-center text-[#94A3B8] bg-[#0B1220] rounded-lg`}>
              No heatmap available
            </div>
          )}
        </Panel>
      ) : (
        <Panel title={mode === 'overlay' ? 'Heatmap overlay' : 'Original document'}>
          {renderViewportImage(session.preview_url, 'Original evidence viewport', true)}
        </Panel>
      )}
    </div>
  );

  const toolbar = (
    <section className="bg-[#1C2030] text-white border border-[#292C38] rounded-xl shadow-sm p-3.5 space-y-2.5 shrink-0">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <label htmlFor="lab-case-select" className="text-[12px] uppercase tracking-wider text-[#94A3B8]">
            Case
          </label>
          <select
            id="lab-case-select"
            value={session.id}
            onChange={(e) => onSelectSession(e.target.value)}
            className="border border-[#334155] rounded-lg px-3 py-1.5 font-mono text-xs bg-[#292C38] text-white focus-visible:outline-indigo-200 focus:border-[#C7D2FE]"
          >
            {sessions.map((s) => (
              <option key={s.id} value={s.id}>
                {s.id} · {formatDocTypeLabel(s.detected_document_type)}
              </option>
            ))}
          </select>
          <StatusBadge label={session.forensics.overall_status} />
        </div>

        <div
          className="grid grid-cols-2 w-full sm:w-auto sm:flex sm:flex-wrap items-center gap-1 bg-[#0B1220] border border-[#292C38] p-1 rounded-lg"
          role="tablist"
          aria-label="Forensic view mode"
        >
          {(
            [
              ['side-by-side', 'Side-by-Side'],
              ['overlay', 'Overlay'],
              ['original', 'Original'],
              ['heatmap', 'Heatmap'],
            ] as [ViewMode, string][]
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              role="tab"
              aria-selected={mode === id}
              onClick={() => setMode(id)}
              className={`px-3 py-2 sm:py-1.5 rounded-md text-xs font-medium transition-colors cursor-pointer ${
                mode === id ? 'bg-[#4338CA] text-white shadow-2xs' : 'text-[#94A3B8] hover:text-white'
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-1.5">
          <span className="hidden lg:inline-flex items-center gap-1 text-[12px] text-[#94A3B8] mr-1">
            <Move className="w-3.5 h-3.5" aria-hidden="true" />
            Keys: +/-/0/F
          </span>
          <button
            type="button"
            onClick={() => setZoom((z) => Math.max(0.5, Number((z - 0.25).toFixed(2))))}
            aria-label="Zoom out forensic view"
            className="p-1.5 rounded-md border border-[#334155] bg-[#162238] hover:bg-[#292C38] text-white cursor-pointer"
          >
            <ZoomOut className="w-3.5 h-3.5" />
          </button>
          <span className="font-mono w-11 text-center text-[#E6E5EF]">{Math.round(zoom * 100)}%</span>
          <button
            type="button"
            onClick={() => setZoom((z) => Math.min(3, Number((z + 0.25).toFixed(2))))}
            aria-label="Zoom in forensic view"
            className="p-1.5 rounded-md border border-[#334155] bg-[#162238] hover:bg-[#292C38] text-white cursor-pointer"
          >
            <ZoomIn className="w-3.5 h-3.5" />
          </button>
          <button
            type="button"
            onClick={resetViewport}
            aria-label="Reset zoom and pan"
            title="Reset zoom and pan (0)"
            className="p-1.5 rounded-md border border-[#334155] bg-[#162238] hover:bg-[#292C38] text-white cursor-pointer"
          >
            <RotateCcw className="w-3.5 h-3.5" />
          </button>
          <button
            type="button"
            onClick={() => setFullscreen((fs) => !fs)}
            aria-label={fullscreen ? 'Exit fullscreen forensic inspection' : 'Fullscreen forensic inspection'}
            title={fullscreen ? 'Exit fullscreen (F / Esc)' : 'Fullscreen inspection (F)'}
            className="p-1.5 rounded-md border border-[#334155] bg-[#162238] hover:bg-[#3730A3] text-white cursor-pointer"
          >
            {fullscreen ? <Minimize2 className="w-3.5 h-3.5" /> : <Maximize2 className="w-3.5 h-3.5" />}
          </button>
        </div>
      </div>

      <div className="pt-2.5 border-t border-[#292C38] flex flex-wrap items-center justify-between gap-4 text-[12px]">
        <div className="flex flex-wrap items-center gap-4">
          <label className="inline-flex items-center gap-2 text-[#CDD0DE] cursor-pointer">
            <input type="checkbox" checked={showBoxes} onChange={(e) => setShowBoxes(e.target.checked)} />
            <span>Localized Regions ({session.forensics.suspicious_regions.length})</span>
          </label>
          <button
            type="button"
            onClick={() => {
              setFullscreen(false);
              onNavigate('screening-results');
            }}
            className="inline-flex items-center gap-1 text-[#C7D2FE] hover:text-white hover:underline focus-visible:outline-indigo-200 cursor-pointer"
          >
            <Eye className="w-3.5 h-3.5" aria-hidden="true" />
            Back to Screening Results
          </button>
        </div>

        {mode === 'overlay' && (
          <div className="flex items-center gap-3 min-w-[220px] animate-pl-fade-in">
            <span className="text-[#94A3B8]">Heatmap Opacity</span>
            <input
              type="range"
              min={0.1}
              max={1}
              step={0.05}
              value={opacity}
              onChange={(e) => setOpacity(Number(e.target.value))}
              aria-label="Forensic heatmap opacity"
              className="flex-1 accent-[#6366F1]"
            />
            <span className="font-mono w-9 text-right text-[#E6E5EF]">{Math.round(opacity * 100)}%</span>
          </div>
        )}
      </div>
    </section>
  );

  if (fullscreen) {
    return (
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Fullscreen forensic evidence inspection"
        className="fixed inset-0 z-50 bg-[#0B1220] p-4 flex flex-col gap-3 animate-pl-fade-in"
      >
        {toolbar}
        <div className="flex-1 min-h-0">{viewerStage}</div>
      </div>
    );
  }

  return (
    <div className="space-y-4 text-xs">
      {toolbar}
      {viewerStage}

      {/* Selected Region Callout + Heatmap Scale Legend */}
      <div className="bg-white border border-[#E6E5EF] rounded-lg px-4 py-3 space-y-2 text-[12px]">
        {selectedIdx !== null && session.forensics.suspicious_regions[selectedIdx] && (
          <div className="rounded-md border border-[#FECACA] bg-[#FEF2F2] px-3 py-2 text-[#991B1B] flex flex-wrap items-center justify-between gap-2 animate-pl-fade-up">
            <div>
              <strong>
                Focused Region #{selectedIdx + 1} (
                {formatStatusLabel(session.forensics.suspicious_regions[selectedIdx].source)})
              </strong>{' '}
              — {session.forensics.suspicious_regions[selectedIdx].reason}
            </div>
            <button
              type="button"
              onClick={() => focusRegion(selectedIdx)}
              className="font-mono underline cursor-pointer"
            >
              Clear Focus ({JSON.stringify(session.forensics.suspicious_regions[selectedIdx].bbox)})
            </button>
          </div>
        )}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-4">
            <span className="font-semibold text-[#1C2030]">Heatmap Scale:</span>
            <span className="inline-flex items-center gap-1.5 text-[#334155]">
              <span className="w-3 h-3 rounded-[2px] bg-[#3730A3] inline-block" /> Cool Blue: Uniform Compression Residual
            </span>
            <span className="inline-flex items-center gap-1.5 text-[#334155]">
              <span className="w-3 h-3 rounded-[2px] bg-[#EAB308] inline-block" /> Yellow-Green: Moderate Edge Variance
            </span>
            <span className="inline-flex items-center gap-1.5 text-[#334155]">
              <span className="w-3 h-3 rounded-[2px] bg-[#DC2626] inline-block" /> Red-Orange: Elevated Residual Divergence
            </span>
          </div>
          <span className="text-[#60677C]">
            Compression divergence and sharp text edges are heuristic cues and never confirm tampering alone.
          </span>
        </div>
      </div>

      {/* Separated Forensic Signal Breakdown & Image Metadata Telemetry */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
        <Panel title="Individual Forensic Signals" subtitle={session.forensics.disclaimer} className="lg:col-span-7">
          <div className="space-y-3">
            {session.forensics.compression_quality_context && (
              <div className="rounded-lg border border-[#E6E5EF] bg-[#F8F8FC] p-3 space-y-1 text-[12px] text-[#334155]">
                <div>
                  <strong>Format &amp; Quality Context:</strong>{' '}
                  {session.forensics.compression_quality_context.image_format} · Quality:{' '}
                  <span className="uppercase font-mono">
                    {session.forensics.compression_quality_context.quality_rating}
                  </span>{' '}
                  · ELA Applicable:{' '}
                  <span className="font-mono">
                    {String(session.forensics.compression_quality_context.ela_applicable)}
                  </span>
                </div>
                <div className="text-[#60677C]">{session.forensics.compression_quality_context.interpretation_guidance}</div>
                <div className="text-[#60677C]">{session.forensics.compression_quality_context.learned_model_note}</div>
              </div>
            )}

            {session.forensics.unavailable_or_inconclusive &&
              session.forensics.unavailable_or_inconclusive.length > 0 && (
                <div className="rounded-lg border border-[#FDE68A] bg-[#FFFBEB] p-2.5 text-[12px] text-[#92400E]">
                  <strong>Unavailable / Inconclusive Checks ({session.forensics.unavailable_or_inconclusive.length}):</strong>{' '}
                  {session.forensics.unavailable_or_inconclusive
                    .map((u) => `${u.check} (${formatStatusLabel(u.status)})`)
                    .join(' · ')}
                </div>
              )}

            <div className="border border-[#E6E5EF] rounded-lg divide-y divide-[#E6E5EF]">
              {signals.map((s) => (
                <div key={s.signal_id} className="p-2.5 flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="font-semibold text-[#1C2030] flex flex-wrap items-center gap-2">
                      <span>{s.check}</span>
                      {s.localized_region_count > 0 && (
                        <span className="font-mono text-[11px] text-[#991B1B]">
                          ({s.localized_region_count} region{s.localized_region_count > 1 ? 's' : ''})
                        </span>
                      )}
                    </div>
                    <div className="text-[#334155] mt-0.5">{s.explanation}</div>
                    {s.confidence_caveat && (
                      <div className="text-[12px] text-[#60677C] mt-0.5">Caveat: {s.confidence_caveat}</div>
                    )}
                  </div>
                  <StatusBadge label={s.status} />
                </div>
              ))}
            </div>

            {session.forensics.suspicious_regions.length > 0 && (
              <div className="border border-[#FECACA] bg-[#FEF2F2] rounded-lg p-3 space-y-1.5">
                <div className="font-semibold text-[#991B1B]">
                  Localized Evidence Regions ({session.forensics.suspicious_regions.length}) — click to zoom &amp; focus
                </div>
                {session.forensics.suspicious_regions.map((r, i) => (
                  <button
                    key={i}
                    type="button"
                    onClick={() => focusRegion(i)}
                    className={`w-full text-left rounded-md px-2.5 py-1.5 text-[12px] flex flex-wrap items-center gap-2 border transition-colors cursor-pointer ${
                      selectedIdx === i
                        ? 'bg-white border-[#3730A3] text-[#1C2030]'
                        : 'bg-white/80 border-[#FECACA] text-[#991B1B] hover:bg-white'
                    }`}
                  >
                    <span className="font-semibold">{formatStatusLabel(r.source)}</span>
                    <span className="font-mono text-[11px]">box={JSON.stringify(r.bbox)}</span>
                    <span>— {r.reason}</span>
                  </button>
                ))}
              </div>
            )}
          </div>
        </Panel>

        <Panel title="Image Metadata & ROI Telemetry" className="lg:col-span-5">
          <div className="space-y-3">
            <div className="grid grid-cols-2 gap-2">
              <div className="border border-[#E6E5EF] bg-[#F8F8FC] rounded-lg p-2.5">
                <div className="text-[11px] uppercase tracking-wider text-[#60677C]">Format / Mode</div>
                <div className="font-mono font-semibold text-[#1C2030] mt-0.5">
                  {session.metadata?.image_format} · {session.metadata?.color_mode || 'N/A'}
                </div>
              </div>
              <div className="border border-[#E6E5EF] bg-[#F8F8FC] rounded-lg p-2.5">
                <div className="text-[11px] uppercase tracking-wider text-[#60677C]">Copy-Move Pairs</div>
                <div className="font-semibold text-[#1C2030] mt-0.5">
                  {session.forensics.copy_move?.match_count ?? 0} ·{' '}
                  {formatStatusLabel(session.forensics.copy_move?.status || 'NOT_APPLICABLE')}
                </div>
              </div>
              <div className="border border-[#E6E5EF] bg-[#F8F8FC] rounded-lg p-2.5">
                <div className="text-[11px] uppercase tracking-wider text-[#60677C]">Portrait ROI</div>
                <div className="font-semibold text-[#1C2030] mt-0.5">
                  {formatStatusLabel(session.forensics.portrait_consistency?.status || 'NOT_APPLICABLE')}
                </div>
              </div>
              <div className="border border-[#E6E5EF] bg-[#F8F8FC] rounded-lg p-2.5">
                <div className="text-[11px] uppercase tracking-wider text-[#60677C]">Text ROI</div>
                <div className="font-semibold text-[#1C2030] mt-0.5">
                  {formatStatusLabel(session.forensics.text_consistency?.status || 'NOT_APPLICABLE')}
                </div>
              </div>
            </div>

            <div>
              <div className="font-semibold text-[#334155] mb-1.5">
                EXIF Header Ledger ({session.metadata?.exif_present ? `${exifEntries.length} keys` : 'Absent'})
              </div>
              {exifEntries.length === 0 ? (
                <div className="border border-[#E6E5EF] bg-[#F8F8FC] rounded-lg p-3 text-[#60677C]">
                  No EXIF metadata embedded in uploaded file.
                </div>
              ) : (
                <div className="border border-[#E6E5EF] rounded-lg divide-y divide-[#E6E5EF] max-h-56 overflow-y-auto">
                  {exifEntries.map(([k, v]) => (
                    <div key={k} className="px-2.5 py-1.5 flex items-start justify-between gap-2 text-[12px]">
                      <span className="font-mono text-[#60677C] shrink-0">{k}</span>
                      <span className="font-mono text-[#1C2030] text-right break-all">
                        {typeof v === 'object' ? JSON.stringify(v) : String(v)}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </Panel>
      </div>
    </div>
  );
};
