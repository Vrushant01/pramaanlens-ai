import { useCallback, useEffect, useState } from 'react';
import {
  deleteScreeningCase,
  fetchAuditEvents,
  fetchDemoSamples,
  fetchHealth,
  fetchRecentScreenings,
  fetchScreeningDetail,
  loadDemoLibraryPack,
  overrideDocumentType,
  resetDemoWorkspace,
  runDemoSample,
  submitHumanReview,
  uploadDocumentForScreening,
  verifyIntegrity,
} from '../api';
import type {
  AuditEvent,
  DemoSampleItem,
  HealthStatus,
  IntegrityCheckResult,
  ScreeningSession,
  ScreeningSummary,
  UserRole,
} from '../types';

export function useWorkspaceData(authenticated: boolean, userRole: UserRole | null) {
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [sessions, setSessions] = useState<ScreeningSummary[]>([]);
  const [auditEvents, setAuditEvents] = useState<AuditEvent[]>([]);
  const [integrity, setIntegrity] = useState<IntegrityCheckResult | null>(null);
  const [demoSamples, setDemoSamples] = useState<DemoSampleItem[]>([]);
  const [activeSession, setActiveSession] = useState<ScreeningSession | null>(null);
  const [loadingWorkspace, setLoadingWorkspace] = useState(true);
  const [loadingCase, setLoadingCase] = useState(false);

  const canVerifyAudit = userRole === 'administrator' || userRole === 'reviewer';

  const refresh = useCallback(async () => {
    if (!authenticated) {
      setSessions([]);
      setAuditEvents([]);
      setIntegrity(null);
      setDemoSamples([]);
      setActiveSession(null);
      setLoadingWorkspace(false);
      return;
    }
    try {
      const [h, s, a, i, ds] = await Promise.all([
        fetchHealth(),
        fetchRecentScreenings(100),
        fetchAuditEvents(100),
        canVerifyAudit ? verifyIntegrity(false).catch(() => null) : Promise.resolve(null),
        fetchDemoSamples().catch(() => [] as DemoSampleItem[]),
      ]);
      setHealth(h);
      setHealthError(null);
      setSessions(s);
      setAuditEvents(a);
      setIntegrity(i);
      setDemoSamples(ds);
    } catch (err) {
      setHealth(null);
      setHealthError(err instanceof Error ? err.message : 'Backend service unreachable');
    } finally {
      setLoadingWorkspace(false);
    }
  }, [authenticated, canVerifyAudit]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const selectSession = useCallback(async (sessionId: string) => {
    setLoadingCase(true);
    try {
      const detail = await fetchScreeningDetail(sessionId);
      setActiveSession(detail);
      return detail;
    } finally {
      setLoadingCase(false);
    }
  }, []);

  const runNewScreening = useCallback(
    async (file: File, docHint: string, comparisonFace?: File | null) => {
      const created = await uploadDocumentForScreening(file, docHint, comparisonFace);
      setActiveSession(created);
      await refresh();
      return created;
    },
    [refresh],
  );

  const applyDocTypeOverride = useCallback(
    async (sessionId: string, docType: string) => {
      const updated = await overrideDocumentType(sessionId, docType);
      setActiveSession((prev) =>
        prev?.id === sessionId
          ? {
              ...updated,
              face_verification: {
                ...updated.face_verification,
                portrait_preview_data_url: prev.face_verification.portrait_preview_data_url,
              },
            }
          : updated,
      );
      await refresh();
      return updated;
    },
    [refresh],
  );

  const recordReview = useCallback(
    async (sessionId: string, payload: { reviewer: string; decision: string; notes: string }) => {
      const item = await submitHumanReview(sessionId, payload);
      const refreshed = await fetchScreeningDetail(sessionId);
      setActiveSession((prev) =>
        prev?.id === sessionId
          ? {
              ...refreshed,
              face_verification: {
                ...refreshed.face_verification,
                portrait_preview_data_url: prev.face_verification.portrait_preview_data_url,
              },
            }
          : refreshed,
      );
      await refresh();
      return item;
    },
    [refresh],
  );

  const removeCase = useCallback(
    async (sessionId: string) => {
      await deleteScreeningCase(sessionId);
      setActiveSession((prev) => (prev?.id === sessionId ? null : prev));
      await refresh();
    },
    [refresh],
  );

  const runIntegrityVerification = useCallback(async () => {
    const res = await verifyIntegrity();
    setIntegrity(res);
    return res;
  }, []);

  const runDemoScenario = useCallback(
    async (sampleId: string) => {
      const created = await runDemoSample(sampleId);
      setActiveSession(created);
      await refresh();
      return created;
    },
    [refresh],
  );

  const loadDemoPack = useCallback(
    async (confirm: boolean) => {
      const loaded = await loadDemoLibraryPack(confirm);
      if (loaded.length > 0) {
        setActiveSession(loaded[loaded.length - 1]);
      }
      await refresh();
      return loaded;
    },
    [refresh],
  );

  const resetWorkspace = useCallback(
    async (confirm: boolean) => {
      const res = await resetDemoWorkspace(confirm);
      setActiveSession(null);
      await refresh();
      return res;
    },
    [refresh],
  );

  return {
    health,
    healthError,
    sessions,
    auditEvents,
    integrity,
    demoSamples,
    activeSession,
    loadingWorkspace,
    loadingCase,
    refresh,
    selectSession,
    runNewScreening,
    applyDocTypeOverride,
    recordReview,
    removeCase,
    runIntegrityVerification,
    runDemoScenario,
    loadDemoPack,
    resetWorkspace,
  };
}
