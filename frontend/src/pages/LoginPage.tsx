import React, { useEffect, useRef, useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  ClipboardCheck,
  Eye,
  EyeOff,
  FileSearch,
  KeyRound,
  Loader2,
  Lock,
  Shield,
  Terminal,
  User,
  UserCheck,
} from 'lucide-react';
import { BrandLogo } from '../components/ui/BrandLogo';
import { APP_BRAND_NAME, APP_BRAND_SUBTITLE, APP_BRAND_TAGLINE } from '../design/tokens';
import type { BootstrapStatus, UserPublicItem } from '../types';

interface LoginPageProps {
  bootstrapStatus: BootstrapStatus | null;
  onLogin: (username: string, password: string) => Promise<UserPublicItem>;
  onBootstrap: (username: string, fullName: string, password: string) => Promise<UserPublicItem>;
}

interface DemoRoleSpec {
  username: 'demo_admin' | 'demo_officer' | 'demo_reviewer';
  title: string;
  shortTitle: string;
  description: string;
  icon: React.FC<{ className?: string }>;
}

const DEMO_ROLES: DemoRoleSpec[] = [
  {
    username: 'demo_admin',
    title: 'Administrator',
    shortTitle: 'Administrator',
    description: 'Manage users, cases and system integrity.',
    icon: Shield,
  },
  {
    username: 'demo_officer',
    title: 'Screening Officer',
    shortTitle: 'Officer',
    description: 'Screen documents and inspect evidence.',
    icon: FileSearch,
  },
  {
    username: 'demo_reviewer',
    title: 'Reviewer',
    shortTitle: 'Reviewer',
    description: 'Review findings and record decisions.',
    icon: ClipboardCheck,
  },
];

export const LoginPage: React.FC<LoginPageProps> = ({
  bootstrapStatus,
  onLogin,
  onBootstrap,
}) => {
  const isBootstrap = Boolean(bootstrapStatus?.bootstrap_required && !bootstrapStatus?.demo_mode);
  const isDemoMode = Boolean(bootstrapStatus?.demo_mode);
  const isCliBootstrap = Boolean(bootstrapStatus?.cli_bootstrap_required);

  const [username, setUsername] = useState(isBootstrap ? 'admin' : '');
  const [fullName, setFullName] = useState('System Administrator');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [demoFilledNotice, setDemoFilledNotice] = useState(false);
  const passwordInputRef = useRef<HTMLInputElement | null>(null);
  const submitButtonRef = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    if (isBootstrap && !username) {
      setUsername('admin');
    }
  }, [isBootstrap, username]);

  const trimmedPw = password;
  const hasMinLen = trimmedPw.length >= 10;
  const hasLetter = /[A-Za-z]/.test(trimmedPw);
  const hasDigitOrSymbol = /[\d\W_]/.test(trimmedPw);

  const selectedDemoRole = DEMO_ROLES.find((r) => r.username === username.trim().toLowerCase()) ?? null;

  const handleSelectDemoRole = (roleUsername: DemoRoleSpec['username']) => {
    setUsername(roleUsername);
    setError(null);
    window.requestAnimationFrame(() => {
      passwordInputRef.current?.focus();
    });
  };

  const publicDemo = !isBootstrap && !isDemoMode ? bootstrapStatus?.public_demo : undefined;
  const isPublicDemoAvailable = Boolean(
    publicDemo?.enabled && publicDemo.username && publicDemo.password
  );

  const handleFillPublicDemo = () => {
    if (!publicDemo?.username || !publicDemo.password) return;
    setUsername(publicDemo.username);
    setPassword(publicDemo.password);
    setError(null);
    setDemoFilledNotice(true);
    window.requestAnimationFrame(() => {
      submitButtonRef.current?.focus();
    });
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (isBootstrap && (!hasMinLen || !hasLetter || !hasDigitOrSymbol)) {
      setError('Password must be at least 10 characters and include letters plus a number or symbol.');
      return;
    }
    setSubmitting(true);
    try {
      if (isBootstrap) {
        await onBootstrap(username.trim(), fullName.trim(), password);
      } else {
        await onLogin(username.trim(), password);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Authentication failed.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="relative min-h-screen overflow-hidden bg-[#F6F5FB] text-[#1C2030] flex flex-col justify-between">
      <div aria-hidden="true" className="fixed inset-0 overflow-hidden pointer-events-none bg-[#F6F5FB]">
        <div
          className="absolute inset-0 opacity-[0.35]"
          style={{
            backgroundImage: 'radial-gradient(#C7D2FE 1px, transparent 1px)',
            backgroundSize: '26px 26px',
          }}
        />
        <div className="animate-pl-blob-a absolute -top-48 -left-24 w-[68vw] h-[72vh] rounded-full bg-indigo-200/55 blur-3xl" />
        <div className="animate-pl-blob-b absolute -bottom-48 -right-24 w-[60vw] h-[68vh] rounded-full bg-violet-200/55 blur-3xl" />
        <div className="absolute top-1/3 left-1/2 -translate-x-1/2 w-[42vw] h-[42vh] rounded-full bg-slate-200/40 blur-3xl" />
      </div>

      {/* Main Centered Composition */}
      <main className="relative z-10 flex-1 flex flex-col items-center justify-center px-4 sm:px-6 py-5 sm:py-8">
        <div className="w-full max-w-[464px] space-y-5">
          {/* Brand Header */}
          <header className="animate-pl-logo-in text-center flex flex-col items-center">
            <div className="inline-flex items-center gap-3.5">
              <div className="p-2.5 rounded-2xl bg-[#15171E] shadow-[0_12px_28px_-8px_rgba(21,23,30,0.42)] ring-1 ring-indigo-200/40 transition-transform duration-200 hover:scale-[1.03]">
                <BrandLogo className="w-8 h-8 sm:w-9 sm:h-9 shrink-0" />
              </div>
              <div className="text-left">
                <h1 className="text-2xl sm:text-[28px] font-bold tracking-tight text-[#1C2030] leading-tight">
                  {APP_BRAND_NAME}
                </h1>
                <p className="text-xs font-semibold text-[#4338CA] tracking-tight">{APP_BRAND_SUBTITLE}</p>
              </div>
            </div>
            <p className="mt-2.5 text-xs text-[#60677C] hidden sm:block">
              {APP_BRAND_TAGLINE}
            </p>
          </header>

          {/* White Authentication Card */}
          <section className="relative animate-pl-fade-up rounded-2xl border border-[#E6E5EF] bg-white/95 backdrop-blur-md shadow-[0_24px_60px_-15px_rgba(28,32,48,0.12),0_4px_16px_-4px_rgba(67,56,202,0.08)] overflow-hidden">
            <div
              aria-hidden="true"
              className="h-[3px] w-full bg-gradient-to-r from-[#4338CA] via-[#6366F1] to-[#A5B4FC]"
            />
            {/* Card Title Band */}
            <div className="px-6 sm:px-7 py-4 sm:py-5 border-b border-[#E6E5EF]/90 bg-[#F8F8FC]/65 flex items-center justify-between gap-3">
              <div>
                <h2 className="text-lg font-semibold tracking-tight text-[#1C2030]">
                  {isBootstrap ? 'Initial Administrator Setup' : 'Workstation Sign In'}
                </h2>
                <p className="text-xs text-[#60677C] mt-0.5">
                  {isBootstrap
                    ? 'Provision your first administrator account.'
                    : isDemoMode
                      ? 'Choose a demo role and enter its terminal password.'
                      : 'Sign in with your workstation credentials.'}
                </p>
              </div>
              <div
                className="w-9 h-9 rounded-xl bg-indigo-50 border border-indigo-200/70 flex items-center justify-center text-[#4338CA] shrink-0"
                aria-hidden="true"
              >
                {isBootstrap ? <UserCheck className="w-4 h-4" /> : <Lock className="w-4 h-4" />}
              </div>
            </div>

            <form onSubmit={handleSubmit} className="p-6 sm:p-7 space-y-4" aria-busy={submitting}>
              {/* Compact Integrated Demo Role Selector (Isolated Demo Mode Only) */}
              {isDemoMode && (
                <div
                  className="rounded-xl border border-[#E6E5EF] bg-[#F8F8FC]/90 p-3 space-y-2"
                  aria-label="Demonstration Access Roles"
                >
                  {import.meta.env.VITE_RENDER_DEMO === '1' && (
                    <p className="text-sm text-indigo-900">Fictional specimens only. Demo data resets on restart or spin-down.</p>
                  )}
                  <div className="flex items-center justify-between text-[12px] font-semibold uppercase tracking-[0.06em] text-[#4338CA]">
                    <span>Demonstration Access</span>
                    <span className="font-normal normal-case tracking-normal text-[#60677C]">
                      Sets username only
                    </span>
                  </div>
                  <div className="grid grid-cols-3 gap-2">
                    {DEMO_ROLES.map((role) => {
                      const Icon = role.icon;
                      const selected = username.trim().toLowerCase() === role.username;
                      return (
                        <button
                          key={role.username}
                          type="button"
                          onClick={() => handleSelectDemoRole(role.username)}
                          aria-label={role.title}
                          aria-pressed={selected}
                          className={`flex flex-col items-start rounded-lg border px-2 sm:px-2.5 py-2 text-left transition-all duration-150 cursor-pointer ${
                            selected
                              ? 'bg-[#1C2030] border-[#1C2030] text-white shadow-sm'
                              : 'bg-white border-[#CDD0DE] text-[#1C2030] hover:border-[#4338CA]/60 hover:bg-[#F8F8FC]'
                          }`}
                        >
                          <span className="inline-flex items-center gap-1 text-[12px] sm:text-xs font-semibold leading-tight whitespace-nowrap">
                            <Icon
                              className={`w-3.5 h-3.5 shrink-0 ${
                                selected ? 'text-[#A5B4FC]' : 'text-[#4338CA]'
                              }`}
                            />
                            <span className="sm:hidden">
                              {role.username === 'demo_admin' ? 'Admin' : role.shortTitle}
                            </span>
                            <span className="hidden sm:inline">{role.shortTitle}</span>
                          </span>
                          <span
                            className={`text-[9.5px] sm:text-[11px] font-mono tracking-tight mt-1 truncate w-full ${
                              selected ? 'text-[#94A3B8]' : 'text-[#60677C]'
                            }`}
                          >
                            {role.username}
                          </span>
                        </button>
                      );
                    })}
                  </div>
                  <p className="text-[12px] text-[#475569] leading-snug min-h-[16px]">
                    {selectedDemoRole
                      ? `${selectedDemoRole.title}: ${selectedDemoRole.description}`
                      : 'Select Administrator, Screening Officer, or Reviewer to populate username.'}
                  </p>
                </div>
              )}

              {isBootstrap && (
                <div className="rounded-xl border border-[#C7D2FE] bg-[#F3F2FF] px-3.5 py-2.5 text-[#3730A3] text-xs leading-relaxed">
                  One-time workspace initialization. Web setup locks automatically once the first administrator account
                  is created.
                </div>
              )}

              {isCliBootstrap && (
                <div className="rounded-xl border border-[#FDE68A] bg-[#FFFBEB] px-3.5 py-2.5 text-[#B45309] text-xs leading-relaxed flex items-start gap-2.5">
                  <Terminal className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
                  <div>
                    <div className="font-semibold">CLI Provisioning Required</div>
                    <p className="mt-0.5 text-[12px]">
                      Web setup is disabled (<code className="font-mono">VERIDOC_ALLOW_WEB_BOOTSTRAP=0</code>). Run{' '}
                      <code className="font-mono">python backend/scripts/bootstrap_accounts.py --admin</code> or set{' '}
                      <code className="font-mono">PRAMAAN_BOOTSTRAP_ADMIN_*</code> before signing in.
                    </p>
                  </div>
                </div>
              )}

              {/* Restricted Public Demo Autofill Card */}
              {isPublicDemoAvailable && (
                <div
                  className="rounded-xl border border-indigo-200/80 bg-[#F8F8FC] p-3.5 space-y-2.5"
                  aria-label="Public Demonstration Access"
                >
                  <div className="flex flex-wrap items-center justify-between gap-1.5">
                    <span className="text-[11px] font-semibold uppercase tracking-[0.06em] text-[#4338CA]">
                      Public Demo Access
                    </span>
                    <span className="inline-flex items-center rounded-full bg-indigo-50 border border-indigo-200/80 px-2 py-0.5 text-[11px] font-medium text-[#3730A3]">
                      Read-Only · Fictional Cases
                    </span>
                  </div>
                  <p className="text-xs text-[#60677C] leading-relaxed">
                    Inspect curated fictional specimens, forensic heatmaps, cross-document checks, and redacted PDF reports.
                  </p>
                  <button
                    type="button"
                    onClick={handleFillPublicDemo}
                    className="w-full inline-flex items-center justify-center gap-2 rounded-lg border border-[#4338CA]/35 bg-white hover:bg-indigo-50/80 hover:border-[#4338CA] py-2 px-3.5 text-xs sm:text-sm font-semibold text-[#3730A3] shadow-2xs transition-all duration-150 cursor-pointer"
                  >
                    <KeyRound className="w-4 h-4 shrink-0 text-[#4338CA]" aria-hidden="true" />
                    <span>Try Demo — Fill Credentials</span>
                  </button>
                  {demoFilledNotice && (
                    <p
                      role="status"
                      className="text-[11px] font-medium text-[#4338CA] flex items-center gap-1.5"
                    >
                      <CheckCircle2 className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
                      <span>
                        Credentials autofilled for @{publicDemo?.username}. Click Sign In to Workstation below.
                      </span>
                    </p>
                  )}
                </div>
              )}

              {error && (
                <div
                  role="alert"
                  className="animate-pl-scale-in rounded-xl border border-[#FECACA] bg-[#FEF2F2] px-3.5 py-2.5 text-[#B91C1C] flex items-start gap-2.5 text-xs leading-relaxed"
                >
                  <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
                  <span>{error}</span>
                </div>
              )}

              <div>
                <label htmlFor="login-username" className="block text-[13px] font-semibold text-[#334155] mb-1.5">
                  Username
                </label>
                <div className="relative">
                  <User
                    className="w-4 h-4 text-[#60677C] absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none"
                    aria-hidden="true"
                  />
                  <input
                    id="login-username"
                    type="text"
                    required
                    autoFocus={!isDemoMode}
                    autoComplete="username"
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    placeholder={isDemoMode ? 'Select a role above or type username' : 'e.g. admin'}
                    className="w-full rounded-lg border border-[#CDD0DE] bg-white pl-10 pr-3.5 py-2.5 text-sm text-[#1C2030] placeholder:text-[#94A3B8] shadow-2xs transition-all focus:border-[#4338CA] focus:ring-3 focus:ring-[#4338CA]/15 focus:outline-none"
                  />
                </div>
              </div>

              {isBootstrap && (
                <div>
                  <label
                    htmlFor="bootstrap-fullname"
                    className="block text-[13px] font-semibold text-[#334155] mb-1.5"
                  >
                    Administrator Full Name
                  </label>
                  <div className="relative">
                    <UserCheck
                      className="w-4 h-4 text-[#60677C] absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none"
                      aria-hidden="true"
                    />
                    <input
                      id="bootstrap-fullname"
                      type="text"
                      required
                      value={fullName}
                      onChange={(e) => setFullName(e.target.value)}
                      placeholder="System Administrator"
                      className="w-full rounded-lg border border-[#CDD0DE] bg-white pl-10 pr-3.5 py-2.5 text-sm text-[#1C2030] placeholder:text-[#94A3B8] shadow-2xs transition-all focus:border-[#4338CA] focus:ring-3 focus:ring-[#4338CA]/15 focus:outline-none"
                    />
                  </div>
                </div>
              )}

              <div>
                <label htmlFor="login-password" className="block text-[13px] font-semibold text-[#334155] mb-1.5">
                  Password
                </label>
                <div className="relative">
                  <KeyRound
                    className="w-4 h-4 text-[#60677C] absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none"
                    aria-hidden="true"
                  />
                  <input
                    ref={passwordInputRef}
                    id="login-password"
                    type={showPassword ? 'text' : 'password'}
                    required
                    minLength={isBootstrap ? 10 : 1}
                    autoComplete={isBootstrap ? 'new-password' : 'current-password'}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder={
                      isBootstrap
                        ? 'Minimum 10 characters'
                        : isDemoMode
                          ? 'Enter generated demo password'
                          : 'Enter your password'
                    }
                    className="w-full rounded-lg border border-[#CDD0DE] bg-white pl-10 pr-11 py-2.5 text-sm text-[#1C2030] placeholder:text-[#94A3B8] shadow-2xs transition-all focus:border-[#4338CA] focus:ring-3 focus:ring-[#4338CA]/15 focus:outline-none"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((v) => !v)}
                    aria-label={showPassword ? 'Hide password' : 'Show password'}
                    aria-pressed={showPassword}
                    className="absolute right-2.5 top-1/2 -translate-y-1/2 p-1.5 rounded-lg text-[#60677C] hover:text-[#1C2030] hover:bg-[#F1F5F9] transition-colors cursor-pointer"
                  >
                    {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>

                {isBootstrap && (
                  <ul className="mt-2.5 grid grid-cols-3 gap-2 text-[12px]">
                    <li
                      className={`inline-flex items-center gap-1 ${
                        hasMinLen ? 'text-[#4338CA] font-medium' : 'text-[#60677C]'
                      }`}
                    >
                      <CheckCircle2 className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
                      10+ chars
                    </li>
                    <li
                      className={`inline-flex items-center gap-1 ${
                        hasLetter ? 'text-[#4338CA] font-medium' : 'text-[#60677C]'
                      }`}
                    >
                      <CheckCircle2 className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
                      Letters
                    </li>
                    <li
                      className={`inline-flex items-center gap-1 ${
                        hasDigitOrSymbol ? 'text-[#4338CA] font-medium' : 'text-[#60677C]'
                      }`}
                    >
                      <CheckCircle2 className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
                      Number/symbol
                    </li>
                  </ul>
                )}
              </div>

              <button
                ref={submitButtonRef}
                type="submit"
                disabled={submitting}
                className="w-full inline-flex items-center justify-center gap-2 rounded-lg bg-[#4338CA] hover:bg-[#3730A3] active:translate-y-px py-3 px-5 text-sm font-semibold text-white shadow-[0_8px_20px_-6px_rgba(67,56,202,0.28)] transition-all duration-150 cursor-pointer disabled:opacity-55 disabled:cursor-not-allowed"
              >
                {submitting ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />
                    <span>{isBootstrap ? 'Creating Administrator...' : 'Signing In...'}</span>
                  </>
                ) : (
                  <>
                    <Lock className="w-4 h-4" aria-hidden="true" />
                    <span>{isBootstrap ? 'Create Administrator & Sign In' : 'Sign In to Workstation'}</span>
                  </>
                )}
              </button>
            </form>
          </section>
        </div>
      </main>

      {/* Clean Minimal Footer */}
      <footer className="relative z-10 px-6 py-3 text-center text-[12px] text-[#60677C]">
        {APP_BRAND_NAME} &middot; {APP_BRAND_SUBTITLE} &middot; Human Operator Decisions Required
      </footer>
    </div>
  );
};
