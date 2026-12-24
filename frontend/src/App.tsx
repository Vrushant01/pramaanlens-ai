import React, { useEffect, useState } from 'react';
import { BrandLogo } from './components/ui/BrandLogo';
import { PasswordModal } from './components/ui/PasswordModal';
import { ToastProvider, useToast } from './components/ui/ToastProvider';
import { APP_BRAND_NAME, APP_BRAND_SUBTITLE, PAGE_META, type PageId } from './design/tokens';
import { useAuth } from './hooks/useAuth';
import { useWorkspaceData } from './hooks/useWorkspaceData';
import { AppShell } from './layouts/AppShell';
import { AdminUsersPage } from './pages/AdminUsersPage';
import { AuditHealthPage } from './pages/AuditHealthPage';
import { CasesPage } from './pages/CasesPage';
import { CrossDocumentPage } from './pages/CrossDocumentPage';
import { ForensicLabPage } from './pages/ForensicLabPage';
import { LoginPage } from './pages/LoginPage';
import { NewScreeningPage } from './pages/NewScreeningPage';
import { OverviewPage } from './pages/OverviewPage';
import { ScreeningResultsPage } from './pages/ScreeningResultsPage';

const AppWorkspace: React.FC = () => {
  const [currentPage, setCurrentPage] = useState<PageId>('overview');
  const [passwordModalOpen, setPasswordModalOpen] = useState(false);

  const auth = useAuth();
  const { pushToast } = useToast();
  const workspace = useWorkspaceData(Boolean(auth.user), auth.user?.role ?? null);

  useEffect(() => {
    if (auth.authLoading) {
      document.title = `${APP_BRAND_NAME} — ${APP_BRAND_SUBTITLE}`;
      return;
    }
    if (!auth.user) {
      const modeTitle =
        auth.bootstrapStatus?.bootstrap_required && !auth.bootstrapStatus?.demo_mode
          ? 'Initial Administrator Setup'
          : 'Sign In';
      document.title = `${modeTitle} · ${APP_BRAND_NAME}`;
      return;
    }
    document.title = `${PAGE_META[currentPage].title} · ${APP_BRAND_NAME}`;
  }, [auth.authLoading, auth.user, auth.bootstrapStatus, currentPage]);

  useEffect(() => {
    if (!auth.user) return;
    if (currentPage === 'admin-users' && auth.user.role !== 'administrator') {
      setCurrentPage('overview');
    }
    if (currentPage === 'new-screening' && auth.user.role === 'reviewer') {
      setCurrentPage('overview');
    }
  }, [auth.user, currentPage]);

  if (auth.authLoading) {
    return (
      <div className="relative min-h-screen overflow-hidden bg-[#F6F5FB] flex flex-col items-center justify-center gap-4 px-4 animate-pl-fade-in">
        <div aria-hidden="true" className="fixed inset-0 overflow-hidden pointer-events-none">
          <div className="animate-pl-blob-a absolute -top-44 -left-20 w-[60vw] h-[65vh] rounded-full bg-indigo-200/45 blur-3xl" />
          <div className="animate-pl-blob-b absolute -bottom-44 -right-20 w-[55vw] h-[60vh] rounded-full bg-violet-200/45 blur-3xl" />
        </div>
        <div className="relative z-10 p-2.5 rounded-2xl bg-[#15171E] shadow-lg ring-1 ring-white/50">
          <BrandLogo className="w-9 h-9" />
        </div>
        <div className="relative z-10 flex items-center gap-2.5 px-3.5 py-1.5 rounded-full bg-white/90 border border-[#E6E5EF] shadow-xs text-xs text-[#334155]">
          <span className="w-3.5 h-3.5 border-2 border-[#CDD0DE] border-t-[#4338CA] rounded-full animate-spin" />
          <span>Verifying workstation session...</span>
        </div>
      </div>
    );
  }

  if (!auth.user) {
    return (
      <LoginPage
        bootstrapStatus={auth.bootstrapStatus}
        onLogin={auth.login}
        onBootstrap={auth.bootstrapAdmin}
      />
    );
  }

  const handleOpenCase = async (sessionId: string) => {
    await workspace.selectSession(sessionId);
    setCurrentPage('screening-results');
  };

  const handleLogout = async () => {
    await auth.logout();
    setCurrentPage('overview');
    pushToast('Signed out cleanly and revoked local session.', 'info');
  };

  const handlePasswordChange = async (cur: string, nextPw: string) => {
    await auth.updatePassword(cur, nextPw);
    pushToast('Account password updated; sibling sessions revoked.', 'success');
  };

  const isPublicDemo = Boolean(auth.user?.is_demo && !workspace.health?.demo_mode);

  return (
    <div className="animate-pl-fade-in">
      <AppShell
        currentPage={currentPage}
        onNavigate={setCurrentPage}
        user={auth.user}
        isPublicDemo={isPublicDemo}
        onOpenPasswordModal={() => setPasswordModalOpen(true)}
        onLogout={handleLogout}
        health={workspace.health}
        healthError={workspace.healthError}
        integrity={workspace.integrity}
        activeSessionId={workspace.activeSession?.id ?? null}
      >
        {currentPage === 'overview' && (
          <OverviewPage
            sessions={workspace.sessions}
            health={workspace.health}
            healthError={workspace.healthError}
            integrity={workspace.integrity}
            userRole={auth.user.role}
            loading={workspace.loadingWorkspace}
            onNavigate={setCurrentPage}
            onOpenCase={(id) => void handleOpenCase(id)}
          />
        )}

        {currentPage === 'new-screening' && auth.user.role !== 'reviewer' && (
          <NewScreeningPage
            onRunScreening={workspace.runNewScreening}
            demoSamples={workspace.demoSamples}
            reconnect={workspace.refresh}
            offline={Boolean(workspace.healthError)}
            demoMode={Boolean(workspace.health?.demo_mode)}
            uploadsEnabled={workspace.health?.uploads_enabled ?? true}
            isPublicDemo={isPublicDemo}
            isAdmin={auth.user.role === 'administrator'}
            hasExistingSessions={workspace.sessions.length > 0}
            onRunDemoSample={workspace.runDemoScenario}
            onLoadDemoPack={workspace.loadDemoPack}
            onResetWorkspace={workspace.resetWorkspace}
            onNavigate={setCurrentPage}
          />
        )}

        {currentPage === 'screening-results' && (
          <ScreeningResultsPage
            session={workspace.activeSession}
            userRole={auth.user.role}
            isPublicDemo={isPublicDemo}
            onOverrideType={workspace.applyDocTypeOverride}
            onSubmitReview={workspace.recordReview}
            onNavigate={setCurrentPage}
          />
        )}

        {currentPage === 'forensic-lab' && (
          <ForensicLabPage
            session={workspace.activeSession}
            sessions={workspace.sessions}
            onSelectSession={workspace.selectSession}
            onNavigate={setCurrentPage}
          />
        )}

        {currentPage === 'cross-compare' && (
          <CrossDocumentPage
            sessions={workspace.sessions}
            initialSessionId={workspace.activeSession?.id ?? null}
            onNavigate={setCurrentPage}
          />
        )}

        {currentPage === 'cases' && (
          <CasesPage
            sessions={workspace.sessions}
            activeSession={workspace.activeSession}
            userRole={auth.user.role}
            isPublicDemo={isPublicDemo}
            loading={workspace.loadingWorkspace}
            onOpenCase={handleOpenCase}
            onDeleteCase={workspace.removeCase}
            onNavigate={setCurrentPage}
          />
        )}

        {currentPage === 'audit-health' && (
          <AuditHealthPage
            auditEvents={workspace.auditEvents}
            integrity={workspace.integrity}
            health={workspace.health}
            healthError={workspace.healthError}
            sessions={workspace.sessions}
            userRole={auth.user.role}
            onVerifyIntegrity={workspace.runIntegrityVerification}
            onRefreshWorkspace={workspace.refresh}
          />
        )}

        {currentPage === 'admin-users' && auth.user.role === 'administrator' && (
          <AdminUsersPage currentUserId={auth.user.id} isPublicDemo={isPublicDemo} />
        )}
      </AppShell>

      <PasswordModal
        open={(passwordModalOpen || auth.user.must_change_password) && !isPublicDemo}
        forced={auth.user.must_change_password && !isPublicDemo}
        onClose={() => setPasswordModalOpen(false)}
        onSubmit={handlePasswordChange}
      />
    </div>
  );
};

export function App() {
  return (
    <ToastProvider>
      <AppWorkspace />
    </ToastProvider>
  );
}

export default App;
