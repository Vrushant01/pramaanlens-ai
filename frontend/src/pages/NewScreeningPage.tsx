import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertCircle,
  ArrowRight,
  Camera,
  CheckCircle2,
  Database,
  FileImage,
  Loader2,
  Play,
  RotateCcw,
  Upload,
  UserCheck,
  X,
} from 'lucide-react';
import { evaluateFaceChallenge, startFaceChallenge } from '../api';
import { ConfirmDialog } from '../components/ui/ConfirmDialog';
import { Panel } from '../components/ui/Panel';
import { StatusBadge } from '../components/ui/StatusBadge';
import { useToast } from '../components/ui/ToastProvider';
import { formatDocTypeLabel } from '../design/formatters';
import type { PageId } from '../design/tokens';
import type { ChallengeEvalResult, ChallengeStartResult, DemoSampleItem, ScreeningSession } from '../types';

interface NewScreeningPageProps {
  onRunScreening: (file: File, docHint: string, comparisonFace?: File | null) => Promise<ScreeningSession>;
  demoSamples: DemoSampleItem[];
  reconnect: () => Promise<void>;
  offline: boolean;
  demoMode?: boolean;
  uploadsEnabled?: boolean;
  isPublicDemo?: boolean;
  isAdmin: boolean;
  hasExistingSessions: boolean;
  onRunDemoSample: (sampleId: string) => Promise<ScreeningSession>;
  onLoadDemoPack: (confirm: boolean) => Promise<ScreeningSession[]>;
  onResetWorkspace: (confirm: boolean) => Promise<{ status: string; removed_files: number }>;
  onNavigate: (page: PageId) => void;
}

const DOC_HINTS = [
  { value: 'auto', label: 'Auto-Detect (OCR & Structural Markers)' },
  { value: 'passport', label: 'Passport (ICAO Doc 9303)' },
  { value: 'visa', label: 'Visa' },
  { value: 'aadhaar', label: 'National ID (Aadhaar)' },
  { value: 'pan', label: 'Tax ID (PAN)' },
  { value: 'driving_license', label: 'Driving Licence' },
  { value: 'permit', label: 'Border Permit' },
  { value: 'unknown', label: 'Unknown / Other Document' },
];

const MAX_MB = 10;

export const NewScreeningPage: React.FC<NewScreeningPageProps> = ({
  onRunScreening,
  demoSamples, reconnect, offline,
  demoMode = false,
  uploadsEnabled = true,
  isPublicDemo = false,
  isAdmin,
  hasExistingSessions,
  onRunDemoSample,
  onLoadDemoPack,
  onResetWorkspace,
  onNavigate,
}) => {
  const [docFile, setDocFile] = useState<File | null>(null);
  const hosted = import.meta.env.VITE_RENDER_DEMO === '1' || !uploadsEnabled || isPublicDemo;
  const [source, setSource] = useState<'samples' | 'upload' | null>(null);
  const samples = hosted || (source ? source === 'samples' : demoMode);
  const [failedImages, setFailedImages] = useState<Set<string>>(new Set());
  const [retrying, setRetrying] = useState(false);
  const retry = async () => {
    setRetrying(true);
    try {
      await reconnect();
      setFailedImages(new Set());
      setErrorMsg(null);
    } finally { setRetrying(false); }
  };
  const imageFailed = (id: string) => {
    setFailedImages(previous => new Set(previous).add(id));
  };
  const [demoRunningId, setDemoRunningId] = useState<string | null>(null);
  const [demoConfirmAction, setDemoConfirmAction] = useState<'load-all' | 'reset' | null>(null);
  const [demoBusy, setDemoBusy] = useState(false);
  const [demoCategoryFilter, setDemoCategoryFilter] = useState<string>('ALL');
  const [demoKindFilter, setDemoKindFilter] = useState<string>('ALL');
  const [docPreviewUrl, setDocPreviewUrl] = useState<string | null>(null);
  const [docHint, setDocHint] = useState<string>('auto');
  const [dragOver, setDragOver] = useState(false);

  const [faceFile, setFaceFile] = useState<File | null>(null);
  const [facePreviewUrl, setFacePreviewUrl] = useState<string | null>(null);

  const [processing, setProcessing] = useState(false);
  const [elapsedMs, setElapsedMs] = useState(0);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [completedSession, setCompletedSession] = useState<ScreeningSession | null>(null);
  const { pushToast } = useToast();

  const visibleSamples = demoSamples.filter(s =>
    (demoCategoryFilter === 'ALL' || s.category === demoCategoryFilter) &&
    (demoKindFilter === 'ALL' || (s.specimen_kind || 'original') === demoKindFilter));
  const isBusy = processing || demoRunningId !== null || demoBusy;

  useEffect(() => {
    if (!isBusy) {
      setElapsedMs(0);
      return;
    }
    const started = performance.now();
    const timer = window.setInterval(() => {
      setElapsedMs(Math.round(performance.now() - started));
    }, 100);
    return () => window.clearInterval(timer);
  }, [isBusy]);

  const videoRef = useRef<HTMLVideoElement>(null);
  const [camActive, setCamActive] = useState(false);
  const [challenge, setChallenge] = useState<ChallengeStartResult | null>(null);
  const [baselineBlob, setBaselineBlob] = useState<Blob | null>(null);
  const [challengeEval, setChallengeEval] = useState<ChallengeEvalResult | null>(null);
  const [secondsLeft, setSecondsLeft] = useState(0);

  const docInputRef = useRef<HTMLInputElement>(null);
  const faceInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => () => { if (docPreviewUrl) URL.revokeObjectURL(docPreviewUrl); }, [docPreviewUrl]);
  useEffect(() => () => { if (facePreviewUrl) URL.revokeObjectURL(facePreviewUrl); }, [facePreviewUrl]);

  const stopWebcam = useCallback(() => {
    const stream = videoRef.current?.srcObject as MediaStream | null;
    stream?.getTracks().forEach((t) => t.stop());
    if (videoRef.current) videoRef.current.srcObject = null;
    setCamActive(false);
  }, []);

  useEffect(() => () => stopWebcam(), [stopWebcam]);

  useEffect(() => {
    if (!challenge || secondsLeft <= 0) return;
    const t = setInterval(() => {
      setSecondsLeft((prev) => {
        if (prev <= 1) {
          clearInterval(t);
          evaluateFaceChallenge(challenge.challenge_id, { cancelled: false })
            .then(setChallengeEval)
            .catch(() => undefined);
          setChallenge(null);
          stopWebcam();
          return 0;
        }
        return prev - 1;
      });
    }, 1000);
    return () => clearInterval(t);
  }, [challenge, secondsLeft, stopWebcam]);

  const acceptDocumentFile = (file: File | null) => {
    setErrorMsg(null);
    setCompletedSession(null);
    if (!file) {
      if (docPreviewUrl) URL.revokeObjectURL(docPreviewUrl);
      setDocFile(null);
      setDocPreviewUrl(null);
      return;
    }
    const lower = file.name.toLowerCase();
    if (!lower.endsWith('.jpg') && !lower.endsWith('.jpeg') && !lower.endsWith('.png')) {
      setErrorMsg('Unsupported file extension. Upload a JPG or PNG image.');
      return;
    }
    if (file.size > MAX_MB * 1024 * 1024) {
      setErrorMsg(`File exceeds the ${MAX_MB} MB upload limit.`);
      return;
    }
    if (docPreviewUrl) URL.revokeObjectURL(docPreviewUrl);
    setDocFile(file);
    setDocPreviewUrl(URL.createObjectURL(file));
  };

  const acceptFaceFile = (file: File | null) => {
    setErrorMsg(null);
    if (facePreviewUrl) URL.revokeObjectURL(facePreviewUrl);
    setFaceFile(file);
    setFacePreviewUrl(file ? URL.createObjectURL(file) : null);
  };

  const grabFrame = async (): Promise<Blob | null> => {
    const v = videoRef.current;
    if (!v || !v.videoWidth) return null;
    const c = document.createElement('canvas');
    c.width = v.videoWidth;
    c.height = v.videoHeight;
    c.getContext('2d')?.drawImage(v, 0, 0);
    return new Promise((resolve) => c.toBlob((b) => resolve(b), 'image/jpeg', 0.92));
  };

  const handleStartWebcam = async () => {
    setErrorMsg(null);
    setChallengeEval(null);
    setBaselineBlob(null);
    try {
      if (!navigator.mediaDevices?.getUserMedia) {
        throw new Error('Webcam API is unavailable in this browser.');
      }
      const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'user' }, audio: false });
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play();
      }
      setCamActive(true);
      const ch = await startFaceChallenge();
      setChallenge(ch);
      setSecondsLeft(ch.timeout_seconds);
    } catch (err) {
      stopWebcam();
      setErrorMsg(err instanceof Error ? err.message : 'Unable to start webcam challenge.');
    }
  };

  const handleCaptureBaseline = async () => {
    const blob = await grabFrame();
    if (!blob) return;
    setBaselineBlob(blob);
    acceptFaceFile(new File([blob], 'webcam_baseline.jpg', { type: 'image/jpeg' }));
  };

  const handleCompleteChallenge = async () => {
    if (!challenge || !baselineBlob) return;
    const chalBlob = await grabFrame();
    const res = await evaluateFaceChallenge(challenge.challenge_id, {
      cancelled: false,
      baselineBlob,
      challengeBlob: chalBlob,
    });
    setChallengeEval(res);
    setChallenge(null);
    stopWebcam();
  };

  const handleCancelChallenge = async () => {
    if (challenge) {
      const res = await evaluateFaceChallenge(challenge.challenge_id, { cancelled: true });
      setChallengeEval(res);
      setChallenge(null);
    }
    stopWebcam();
  };

  const handleRun = async (e: React.FormEvent) => {
    e.preventDefault();
    if (isBusy) return;
    if (!docFile) {
      setErrorMsg('Document intake requires a JPG or PNG file.');
      return;
    }
    setProcessing(true);
    setErrorMsg(null);
    try {
      const session = await onRunScreening(docFile, docHint, faceFile);
      setCompletedSession(session);
      pushToast(`Completed screening ${session.id} (${session.risk_assessment.review_priority_score}/100).`, 'success');
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Screening failed.';
      setErrorMsg(msg);
      pushToast(msg, 'error');
    } finally {
      setProcessing(false);
    }
  };

  const handleRunDemoCard = async (sampleId: string) => {
    if (isBusy) return;
    setCompletedSession(null);
    setDemoRunningId(sampleId);
    window.scrollTo(0, 0);
    setErrorMsg(null);
    try {
      const session = await onRunDemoSample(sampleId);
      setCompletedSession(session);
      pushToast(`Specimen screened: ${session.id} (${session.risk_assessment.review_priority_score}/100).`, 'success');
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Demo sample run failed.';
      setErrorMsg(msg);
      if (msg.includes("Connection lost") || msg.includes("Service unavailable")) await reconnect();
    } finally {
      setDemoRunningId(null);
    }
  };

  const executeDemoBulkAction = async (action: 'load-all' | 'reset', confirmed: boolean) => {
    if (isBusy) return;
    setDemoBusy(true);
    setErrorMsg(null);
    try {
      if (action === 'load-all') {
        const loaded = await onLoadDemoPack(confirmed);
        if (loaded.length > 0) setCompletedSession(loaded[loaded.length - 1]);
        pushToast(`Loaded ${loaded.length} core demonstration cases into isolated DB.`, 'success');
      } else {
        await onResetWorkspace(confirmed);
        setCompletedSession(null);
        pushToast('Isolated demonstration workspace reset.', 'info');
      }
      setDemoConfirmAction(null);
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Demo operation failed.';
      setErrorMsg(msg);
      pushToast(msg, 'error');
    } finally {
      setDemoBusy(false);
    }
  };

  return (
    <div className="space-y-4">
      {hosted && (
        <div className="rounded-xl border border-indigo-200 bg-indigo-50/70 px-4 py-2.5 text-xs text-indigo-950">
          {isPublicDemo
            ? 'Public demonstration mode active · Sample catalog preview enabled; pre-screened fictional cases are preserved in Case Management.'
            : 'Hosted specimen mode active · Intake is restricted to authorized accounts and bundled fictional specimens.'}
        </div>
      )}
      {!hosted && (
        <div className="inline-flex bg-white border border-indigo-100 rounded-xl p-1 gap-1">
          {(['samples', 'upload'] as const).map(mode => (
            <button type="button" key={mode} disabled={isBusy}
              aria-pressed={samples === (mode === 'samples')}
              onClick={() => { if (mode === 'samples') stopWebcam(); setSource(mode); setErrorMsg(null); }}
              className="px-4 py-2 text-sm rounded-lg text-slate-600 cursor-pointer font-medium aria-pressed:bg-indigo-700 aria-pressed:text-white">
              {mode === 'samples' ? 'Demo samples' : 'Upload document'}
            </button>
          ))}
        </div>
      )}
      {(offline || (samples && (!demoSamples.length || failedImages.size > 0))) && (
        <div role="status" className="flex items-center justify-between gap-3 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-950">
          {offline ? 'Server unavailable. Check your connection.' : !demoSamples.length ? 'Samples unavailable.' : 'Some previews could not load.'}
          <button className="font-semibold underline cursor-pointer" disabled={retrying || isBusy} onClick={retry}>
            {retrying ? 'Connecting…' : 'Retry'}
          </button>
        </div>
      )}
      {/* Honest Indeterminate Processing / Completion / Error Status */}
      {isBusy && (
        <div
          role="status"
          className="bg-[#F3F2FF] border border-[#C7D2FE] text-[#3730A3] rounded-xl px-4 py-3 text-xs flex flex-wrap items-center justify-between gap-2.5 animate-pl-fade-up"
        >
          <div className="flex items-center gap-2.5">
            <Loader2 className="w-4 h-4 animate-spin shrink-0" aria-hidden="true" />
            <span>
              {hosted
                ? 'Hosted screening in progress — CPU-bound analysis on Free compute may take several minutes. Keep this page open.'
                : 'Screening in progress. Keep this page open.'}
            </span>
          </div>
          <span className="font-mono font-semibold text-[#4338CA] shrink-0">
            Elapsed: {(elapsedMs / 1000).toFixed(1)}s
          </span>
        </div>
      )}

      {completedSession && !isBusy && (
        <div className="bg-[#ECFDF5] border border-[#A7F3D0] rounded-xl px-4 py-3 text-xs flex flex-wrap items-center justify-between gap-3 animate-pl-fade-up">
          <div className="flex flex-wrap items-center gap-2.5">
            <CheckCircle2 className="w-4 h-4 text-[#047857] shrink-0" aria-hidden="true" />
            <span className="font-semibold text-[#047857] font-mono">{completedSession.id}</span>
            <span className="text-[#334155]">
              Priority Score:{' '}
              <strong className="font-mono text-[#1C2030]">
                {completedSession.risk_assessment.review_priority_score}/100
              </strong>
            </span>
            <StatusBadge label={completedSession.risk_assessment.category} />
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => onNavigate('screening-results')}
              className="px-3 py-1.5 rounded-lg bg-[#4338CA] hover:bg-[#3730A3] text-white font-semibold cursor-pointer transition-colors"
            >
              Inspect Results
            </button>
            <button
              type="button"
              onClick={() => onNavigate('forensic-lab')}
              className="px-3 py-1.5 rounded-lg bg-white border border-[#CDD0DE] hover:bg-[#F8F8FC] text-[#1C2030] font-medium cursor-pointer transition-colors"
            >
              Open Forensic Lab
            </button>
          </div>
        </div>
      )}

      {errorMsg && (
        <div
          role="alert"
          className="bg-[#FEF2F2] border border-[#FECACA] text-[#B91C1C] rounded-xl px-4 py-3 text-xs flex items-start gap-2.5"
        >
          <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
          <div>
            <strong>Intake Error: </strong>
            {errorMsg}
          </div>
        </div>
      )}

      {/* Primary Two-Column Intake Workbench */}
      {!samples && <form onSubmit={handleRun} className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
        <Panel
          title="Document"
          subtitle="JPG or PNG, up to 10 MB."
          className="lg:col-span-7"
        >
          <div className="space-y-3.5">
            <div
              onDragOver={(e) => {
                e.preventDefault();
                setDragOver(true);
              }}
              onDragLeave={() => setDragOver(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDragOver(false);
                acceptDocumentFile(e.dataTransfer.files?.[0] || null);
              }}
              className={`border-2 border-dashed rounded-xl p-6 text-center transition-all duration-150 ${
                dragOver
                  ? 'border-[#4338CA] bg-[#F3F2FF] scale-[1.004]'
                  : 'border-[#CDD0DE] bg-[#F8F8FC] hover:border-[#4338CA]/60'
              }`}
            >
              <Upload className="w-6 h-6 text-[#4338CA] mx-auto mb-2" aria-hidden="true" />
              <div className="text-xs font-semibold text-[#1C2030]">
                Drop an identity document image here or browse local files
              </div>
              <p className="text-[12px] text-[#60677C] mt-1">
                Zero browser canvas re-encoding · SHA-256 computed on exact uploaded bytes
              </p>
              <input
                ref={docInputRef}
                id="document-upload-input"
                type="file"
                accept=".jpg,.jpeg,.png,image/jpeg,image/png"
                onChange={(e) => acceptDocumentFile(e.target.files?.[0] || null)}
                className="sr-only"
              />
              <button
                type="button"
                onClick={() => docInputRef.current?.click()}
                className="mt-3 px-4 py-1.5 rounded-lg bg-white border border-[#CDD0DE] hover:bg-[#F1F5F9] text-xs font-medium text-[#1C2030] shadow-2xs cursor-pointer transition-colors"
              >
                Select JPG / PNG File
              </button>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 items-end">
              <div>
                <label htmlFor="doc-category-select" className="block text-xs font-semibold text-[#334155] mb-1">
                  Document Type Hint
                </label>
                <select
                  id="doc-category-select"
                  value={docHint}
                  onChange={(e) => setDocHint(e.target.value)}
                  className="w-full text-xs border border-[#CDD0DE] rounded-lg px-3 py-2 bg-white text-[#1C2030]"
                >
                  {DOC_HINTS.map((h) => (
                    <option key={h.value} value={h.value}>
                      {h.label}
                    </option>
                  ))}
                </select>
              </div>
              {docFile ? (
                <div className="flex items-center justify-between gap-2 bg-[#F8F8FC] border border-[#E6E5EF] rounded-lg px-3 py-2 text-xs">
                  <div className="flex items-center gap-1.5 min-w-0">
                    <FileImage className="w-3.5 h-3.5 text-[#4338CA] shrink-0" aria-hidden="true" />
                    <span className="font-mono text-[#1C2030] truncate">{docFile.name}</span>
                    <span className="text-[#60677C] shrink-0">({(docFile.size / 1024).toFixed(1)} KB)</span>
                  </div>
                  <button
                    type="button"
                    onClick={() => acceptDocumentFile(null)}
                    aria-label="Remove selected document"
                    className="text-[#60677C] hover:text-[#B91C1C] p-0.5 cursor-pointer"
                  >
                    <X className="w-3.5 h-3.5" />
                  </button>
                </div>
              ) : (
                <div className="text-[12px] text-[#60677C] py-2">No document selected yet.</div>
              )}
            </div>

            {docPreviewUrl && (
              <div className="relative border border-[#292C38] rounded-xl forensic-stage-grid p-3 flex items-center justify-center max-h-64 overflow-hidden animate-pl-fade-up">
                <img src={docPreviewUrl} alt="Selected document preview" className="max-h-56 object-contain block rounded" />
                {processing && (
                  <div
                    aria-hidden="true"
                    className="pointer-events-none absolute inset-x-0 top-0 h-8 bg-gradient-to-b from-transparent via-[#6366F1]/25 to-[#6366F1]/5 border-b border-[#6366F1] animate-pl-scan-line"
                  />
                )}
              </div>
            )}
          </div>
        </Panel>

        <div className="lg:col-span-5 space-y-4">
          <Panel
            title="Face comparison (optional)"
            subtitle="Comparison photos are not saved."
          >
            <div className="space-y-3.5 text-xs">
              <div className="flex flex-wrap items-center gap-2">
                <input
                  ref={faceInputRef}
                  id="face-upload-input"
                  type="file"
                  accept=".jpg,.jpeg,.png,image/jpeg,image/png"
                  onChange={(e) => acceptFaceFile(e.target.files?.[0] || null)}
                  className="sr-only"
                />
                <button
                  type="button"
                  onClick={() => faceInputRef.current?.click()}
                  className="px-3.5 py-1.5 rounded-lg bg-white border border-[#CDD0DE] hover:bg-[#F8F8FC] font-medium text-[#1C2030] cursor-pointer inline-flex items-center gap-1.5 transition-colors"
                >
                  <UserCheck className="w-3.5 h-3.5 text-[#4338CA]" aria-hidden="true" />
                  {faceFile ? 'Replace Comparison Photo' : 'Select Comparison Photo'}
                </button>
                {faceFile && (
                  <button
                    type="button"
                    onClick={() => acceptFaceFile(null)}
                    className="text-[#60677C] hover:text-[#B91C1C] cursor-pointer"
                  >
                    Clear Photo
                  </button>
                )}
              </div>

              {facePreviewUrl && (
                <div className="border border-[#E6E5EF] rounded-lg bg-[#F8F8FC] p-2.5 flex items-center justify-between gap-3 animate-pl-fade-up">
                  <img src={facePreviewUrl} alt="Comparison face preview" className="h-24 w-20 object-cover rounded-md" />
                  <div className="text-[12px] text-[#60677C] flex-1">
                    Comparison photograph ready in browser memory. Missing face check stays clearly marked optional.
                  </div>
                </div>
              )}

              <div className="border-t border-[#E6E5EF] pt-3 space-y-2.5">
                <div className="flex items-center justify-between gap-2">
                  <div>
                    <div className="font-semibold text-[#1C2030]">Experimental Live Capture Challenge</div>
                    <div className="text-[12px] text-[#60677C]">
                      Randomized movement check (not certified anti-spoofing).
                    </div>
                  </div>
                  {!camActive && (
                    <button
                      type="button"
                      onClick={handleStartWebcam}
                      disabled={isBusy}
                      className="px-3 py-1.5 rounded-lg bg-indigo-700 hover:bg-indigo-800 disabled:opacity-50 text-white font-medium cursor-pointer inline-flex items-center gap-1.5 shrink-0 transition-colors"
                    >
                      <Camera className="w-3.5 h-3.5" aria-hidden="true" />
                      Start Webcam
                    </button>
                  )}
                </div>

                {camActive && challenge && (
                  <div className="space-y-2 bg-[#F8F8FC] border border-[#E6E5EF] rounded-lg p-2.5 animate-pl-fade-up">
                    <video ref={videoRef} muted playsInline className="w-full max-h-40 bg-black rounded-md" />
                    <div className="bg-[#FFFBEB] border border-[#FDE68A] text-[#B45309] rounded-md px-2.5 py-1.5 font-mono text-[12px]">
                      {challenge.instruction} ({secondsLeft}s remaining)
                    </div>
                    <div className="flex flex-wrap gap-2">
                      <button
                        type="button"
                        onClick={handleCaptureBaseline}
                        className="px-2.5 py-1 rounded-md bg-[#4338CA] text-white font-medium cursor-pointer"
                      >
                        1. Capture Baseline
                      </button>
                      <button
                        type="button"
                        disabled={!baselineBlob}
                        onClick={handleCompleteChallenge}
                        className="px-2.5 py-1 rounded-md bg-[#047857] text-white disabled:bg-[#CDD0DE] font-medium cursor-pointer"
                      >
                        2. Complete Challenge
                      </button>
                      <button
                        type="button"
                        onClick={handleCancelChallenge}
                        className="px-2.5 py-1 rounded-md bg-white border border-[#CDD0DE] text-[#B91C1C] font-medium cursor-pointer"
                      >
                        Cancel
                      </button>
                    </div>
                  </div>
                )}

                {challengeEval && (
                  <div className="bg-[#F8F8FC] border border-[#E6E5EF] rounded-lg p-2.5 space-y-1">
                    <StatusBadge label={challengeEval.status} />
                    <p className="text-[#334155]">{challengeEval.explanation}</p>
                    <p className="text-[12px] text-[#60677C]">{challengeEval.disclaimer}</p>
                  </div>
                )}
              </div>
            </div>
          </Panel>

          <Panel title="Screen document">
            <button
              type="submit"
              disabled={!docFile || isBusy}
              aria-busy={isBusy}
              className="w-full py-2.5 px-4 rounded-lg bg-[#4338CA] hover:bg-[#3730A3] disabled:bg-[#CDD0DE] disabled:text-[#60677C] text-white text-xs font-semibold inline-flex items-center justify-center gap-2 transition-colors cursor-pointer disabled:cursor-not-allowed shadow-xs"
            >
              {processing ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />
                  <span>Running Local Pipeline ({(elapsedMs / 1000).toFixed(1)}s)...</span>
                </>
              ) : (
                <>
                  <span>Run Document Screening</span>
                  <ArrowRight className="w-4 h-4" aria-hidden="true" />
                </>
              )}
            </button>
          </Panel>
        </div>
      </form>}

      {/* Synthetic Demonstration Specimen Library */}
      {samples && demoSamples.length > 0 && (
        <Panel
          title={'Fictional samples (' + visibleSamples.length + ')'}
          action={demoMode && isAdmin &&
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                disabled={!demoMode || !isAdmin || demoBusy || Boolean(demoRunningId)}
                title={
                  !demoMode
                    ? 'Requires Isolated Demo Mode (start_demo.bat)'
                    : !isAdmin
                    ? 'Administrator role required for bulk demo load'
                    : 'Load all 6 core scenarios into isolated demo DB'
                }
                onClick={() => {
                  if (hasExistingSessions) {
                    setDemoConfirmAction('load-all');
                  } else {
                    void executeDemoBulkAction('load-all', true);
                  }
                }}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[#CDD0DE] bg-white px-3 py-1.5 text-xs font-medium text-[#1C2030] hover:bg-[#F8F8FC] disabled:opacity-50 cursor-pointer disabled:cursor-not-allowed transition-colors"
              >
                <Database className="w-3.5 h-3.5 text-[#4338CA]" aria-hidden="true" />
                Load Core 6
              </button>
              <button
                type="button"
                disabled={!demoMode || !isAdmin || demoBusy || Boolean(demoRunningId)}
                title={
                  !demoMode
                    ? 'Requires Isolated Demo Mode (start_demo.bat)'
                    : !isAdmin
                    ? 'Administrator role required to reset Demo DB'
                    : 'Reset isolated demonstration database'
                }
                onClick={() => setDemoConfirmAction('reset')}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[#FECACA] bg-white px-3 py-1.5 text-xs font-medium text-[#B91C1C] hover:bg-[#FEF2F2] disabled:opacity-50 cursor-pointer disabled:cursor-not-allowed transition-colors"
              >
                <RotateCcw className="w-3.5 h-3.5" aria-hidden="true" />
                Reset Demo DB
              </button>
            </div>
          }
        >
          <div className="space-y-3">
            <div className="flex flex-wrap items-center gap-2 text-sm">
              <select aria-label="Document category" value={demoCategoryFilter} onChange={e => setDemoCategoryFilter(e.target.value)}
                className="bg-white border border-slate-200 rounded-lg p-2 max-w-full">
                <option value="ALL">All documents</option>
                {['passport', 'visa', 'aadhaar', 'driving_license', 'permit'].map(key =>
                  <option key={key} value={key}>{formatDocTypeLabel(key)}</option>)}
              </select>
              <select aria-label="Sample condition" value={demoKindFilter} onChange={e => setDemoKindFilter(e.target.value)}
                className="bg-white border border-slate-200 rounded-lg p-2">
                <option value="ALL">All scenarios</option>
                <option value="original">Original</option><option value="altered">Altered</option><option value="degraded">Low quality</option>
              </select>
            </div>
            {!visibleSamples.length && <p className="text-sm text-slate-600 py-4">No matches. Try another filter.</p>}
            <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3.5 text-xs">
              {visibleSamples
                .map((sample) => {
                  const kind = sample.specimen_kind || 'original';
                  return (
                    <div
                      key={sample.id}
                      data-demo-card="true"
                      className="border border-[#E6E5EF] rounded-xl p-4 bg-white hover:bg-[#F8F8FC] hover:border-[#4338CA]/50 hover:shadow-sm transition-all flex flex-col justify-between gap-3"
                    >
                      <div className="flex items-start gap-3">
                        <div className="relative shrink-0">
                          {failedImages.has(sample.image_url) ? (
                            <span className="grid place-items-center w-20 h-14 rounded-lg bg-slate-100 text-slate-600 text-xs">No preview</span>
                          ) : <img
                            onError={() => imageFailed(sample.image_url)}
                            src={sample.image_url}
                            alt={sample.title}
                            className="w-20 h-14 object-cover rounded-lg border border-[#CDD0DE] bg-slate-100"
                          />}
                          {sample.comparison_image_url && !failedImages.has(sample.comparison_image_url) && (
                            <img
                              onError={() => imageFailed(sample.comparison_image_url!)}
                              src={sample.comparison_image_url}
                              alt="Comparison portrait"
                              title="Includes comparison portrait"
                              className="w-7 h-8 object-cover rounded-md border border-white shadow-sm absolute -bottom-1 -right-1"
                            />
                          )}
                        </div>
                        <div className="min-w-0 flex-1 space-y-1">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <StatusBadge label={formatDocTypeLabel(sample.category)} raw tone="teal" />
                            <StatusBadge
                              label={
                                kind === 'altered'
                                  ? 'Altered'
                                  : kind === 'degraded'
                                  ? 'Low quality'
                                  : 'Original'
                              }
                              raw
                              tone={kind === 'altered' ? 'danger' : kind === 'degraded' ? 'warning' : 'success'}
                            />
                          </div>
                          <div className="font-semibold text-[#1C2030] leading-snug">{sample.title}</div>
                        </div>
                      </div>

                      <div className="flex items-start justify-between gap-2">
                        <details className="min-w-0 text-xs leading-relaxed text-slate-600">
                          <summary className="cursor-pointer py-1.5 font-medium text-indigo-700">Details</summary>
                          <p>{sample.description}</p>
                          <p className="mt-2 break-words"><strong>Expected</strong> {sample.expected_outcome}</p>
                        </details>
                        <button
                          type="button"
                          disabled={isPublicDemo || isBusy || offline}
                          title={isPublicDemo ? 'Public demo preserves seeded screening records cleanly.' : undefined}
                          onClick={() => void handleRunDemoCard(sample.id)}
                          className="shrink-0 py-1.5 px-3 rounded-lg bg-indigo-700 hover:bg-indigo-800 disabled:bg-[#CDD0DE] text-white text-[12px] font-semibold inline-flex items-center gap-1 cursor-pointer disabled:cursor-not-allowed transition-colors"
                        >
                          <Play className="w-3 h-3" aria-hidden="true" />
                          {demoRunningId === sample.id ? 'Running…' : 'Screen'}
                        </button>
                      </div>
                    </div>
                  );
                })}
            </div>
          </div>
        </Panel>
      )}

      <ConfirmDialog
        open={demoConfirmAction !== null}
        title={demoConfirmAction === 'reset' ? 'Confirm Workspace Reset' : 'Confirm Loading Demo Pack'}
        message={
          demoConfirmAction === 'reset'
            ? 'This deletes all stored screening sessions, preserved sample images, and derived heatmaps from the active database. Continue?'
            : 'The active workspace contains existing records. Confirm to screen and append all 6 synthetic demonstration cases.'
        }
        confirmLabel={demoConfirmAction === 'reset' ? 'Reset Workspace' : 'Load Demo Cases'}
        busy={demoBusy}
        onCancel={() => {
          if (!demoBusy) setDemoConfirmAction(null);
        }}
        onConfirm={() => {
          if (demoConfirmAction) void executeDemoBulkAction(demoConfirmAction, true);
        }}
      />
    </div>
  );
};
