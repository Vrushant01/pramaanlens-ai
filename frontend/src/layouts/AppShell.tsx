import React, { useEffect, useRef, useState } from 'react';
import {
  Activity,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ClipboardCheck,
  FolderKanban,
  GitCompareArrows,
  KeyRound,
  LayoutDashboard,
  LogOut,
  Menu,
  Microscope,
  PlusCircle,
  ShieldCheck,
  User as UserIcon,
  Users,
  X,
} from 'lucide-react';
import { BrandLogo } from '../components/ui/BrandLogo';
import { formatStatusLabel } from '../design/formatters';
import {
  APP_BRAND_NAME,
  APP_BRAND_SUBTITLE,
  PAGE_META,
  type PageId,
} from '../design/tokens';
import type { HealthStatus, IntegrityCheckResult, UserPublicItem, UserRole } from '../types';

interface AppShellProps {
  currentPage: PageId;
  onNavigate: (page: PageId) => void;
  user: UserPublicItem;
  isPublicDemo?: boolean;
  onOpenPasswordModal: () => void;
  onLogout: () => Promise<void>;
  health: HealthStatus | null;
  healthError: string | null;
  integrity: IntegrityCheckResult | null;
  activeSessionId?: string | null;
  children: React.ReactNode;
}

interface NavItem {
  id: PageId;
  label: string;
  section: 'workstation' | 'custody';
  icon: React.ComponentType<{ className?: string }>;
  roles?: UserRole[];
}

const NAV_ITEMS: NavItem[] = [
  { id: 'overview', label: 'Overview', section: 'workstation', icon: LayoutDashboard },
  {
    id: 'new-screening',
    label: 'New Screening',
    section: 'workstation',
    icon: PlusCircle,
    roles: ['administrator', 'screening_officer'],
  },
  { id: 'screening-results', label: 'Screening Results', section: 'workstation', icon: ClipboardCheck },
  { id: 'forensic-lab', label: 'Forensic Lab', section: 'workstation', icon: Microscope },
  { id: 'cross-compare', label: 'Cross-Document Check', section: 'workstation', icon: GitCompareArrows },
  { id: 'cases', label: 'Case Management', section: 'custody', icon: FolderKanban },
  { id: 'audit-health', label: 'Audit & System Health', section: 'custody', icon: Activity },
  { id: 'admin-users', label: 'Users & Roles', section: 'custody', icon: Users, roles: ['administrator'] },
];

export const AppShell: React.FC<AppShellProps> = ({
  currentPage,
  onNavigate,
  user,
  isPublicDemo = false,
  onOpenPasswordModal,
  onLogout,
  health,
  healthError,
  integrity,
  activeSessionId,
  children,
}) => {
  useEffect(() => { window.scrollTo(0, 0); }, [currentPage]);
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const profileRef = useRef<HTMLDivElement>(null);

  const meta = PAGE_META[currentPage];
  const brandName = health?.brand_name || APP_BRAND_NAME;
  const brandSubtitle = health?.subtitle || APP_BRAND_SUBTITLE;
  const storageLabel =
    health?.storage_backend === 'supabase' ? 'Supabase Cloud' : 'SQLite Local';

  const mobileQuickItems: NavItem[] = [
    NAV_ITEMS[0],
    ...(user.role !== 'reviewer' ? [NAV_ITEMS[1]] : []),
    NAV_ITEMS[2],
    NAV_ITEMS[5],
  ];

  useEffect(() => {
    if (!profileOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setProfileOpen(false);
    };
    const onClickOutside = (e: MouseEvent) => {
      if (profileRef.current && !profileRef.current.contains(e.target as Node)) {
        setProfileOpen(false);
      }
    };
    window.addEventListener('keydown', onKey);
    window.addEventListener('mousedown', onClickOutside);
    return () => {
      window.removeEventListener('keydown', onKey);
      window.removeEventListener('mousedown', onClickOutside);
    };
  }, [profileOpen]);

  const handleSelect = (page: PageId) => {
    onNavigate(page);
    setMobileOpen(false);
  };

  const visibleNavItems = NAV_ITEMS.filter((it) => !it.roles || it.roles.includes(user.role));
  const workstationItems = visibleNavItems.filter((it) => it.section === 'workstation');
  const custodyItems = visibleNavItems.filter((it) => it.section === 'custody');

  const renderGroup = (items: NavItem[], groupTitle: string, isCollapsed: boolean) => (
    <div className="space-y-1">
      {!isCollapsed && (
        <div className="px-3 pb-1 text-[11px] font-semibold uppercase tracking-wider text-[#9CA4BB]">
          {groupTitle}
        </div>
      )}
      {items.map((item) => {
        const Icon = item.icon;
        const active = currentPage === item.id;
        return (
          <button
            key={item.id}
            type="button"
            onClick={() => handleSelect(item.id)}
            title={isCollapsed ? item.label : undefined}
            aria-current={active ? 'page' : undefined}
            className={`relative w-full flex items-center gap-3 px-3 py-3 rounded-lg text-sm font-medium transition-all duration-150 cursor-pointer ${
              active
                ? 'bg-[#4338CA] text-white shadow-sm'
                : 'text-[#CDD0DE] hover:bg-[#292C38]/60 hover:text-white'
            } ${isCollapsed ? 'justify-center px-2' : ''}`}
          >
            {active && (
              <span
                aria-hidden="true"
                className="absolute left-0 top-1.5 bottom-1.5 w-[3px] rounded-r bg-[#A5B4FC]"
              />
            )}
            <Icon
              className={`w-4 h-4 shrink-0 ${active ? 'text-white' : 'text-[#94A3B8]'}`}
              aria-hidden="true"
            />
            {!isCollapsed && <span className="truncate">{item.label}</span>}
          </button>
        );
      })}
    </div>
  );

  const renderNav = (isCollapsed: boolean) => (
    <nav aria-label="Primary navigation" className="flex-1 px-2.5 py-4 space-y-5 overflow-y-auto">
      {renderGroup(workstationItems, 'Workstation', isCollapsed)}
      {renderGroup(custodyItems, 'Custody & Governance', isCollapsed)}
    </nav>
  );

  return (
    <div className="min-h-screen flex bg-[#F6F5FB] text-[#1C2030]">
      {/* Desktop Collapsible Graphite Sidebar */}
      <aside
        className={`hidden md:flex flex-col shrink-0 sticky top-0 h-screen bg-[#15171E] text-white border-r border-[#292C38] transition-[width] duration-200 ease-[cubic-bezier(0.16,1,0.3,1)] ${
          collapsed ? 'w-16' : 'w-64'
        }`}
      >
        <div className="h-16 px-3.5 border-b border-[#292C38] flex items-center justify-between gap-2">
          {!collapsed && (
            <div className="flex items-center gap-2.5 min-w-0">
              <BrandLogo className="w-7 h-7 shrink-0" />
              <div className="min-w-0 leading-tight">
                <div className="text-base font-semibold tracking-tight text-white">{brandName}</div>
                <div className="text-[11px] text-[#94A3B8] leading-tight text-balance">{brandSubtitle}</div>
              </div>
            </div>
          )}
          <button
            type="button"
            onClick={() => setCollapsed((c) => !c)}
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            className="p-1.5 rounded-lg text-[#94A3B8] hover:text-white hover:bg-[#292C38] cursor-pointer shrink-0 mx-auto md:mx-0 transition-colors"
          >
            {collapsed ? <ChevronRight className="w-4 h-4" /> : <ChevronLeft className="w-4 h-4" />}
          </button>
        </div>

        {renderNav(collapsed)}

        {!collapsed && (
          <div className="p-3.5 border-t border-[#292C38] text-[12px] text-[#94A3B8] space-y-1.5">
            <div className="flex items-center justify-between">
              <span>Storage</span>
              <span className="font-mono text-indigo-200">{storageLabel}</span>
            </div>
            <div className="flex items-center justify-between">
              <span>Audit Chain</span>
              <span className={`font-mono ${integrity?.valid ? 'text-[#34D399]' : 'text-[#FCD34D]'}`}>
                {integrity ? (integrity.valid ? 'VERIFIED' : 'ALERT') : 'ROLE-SCOPED'}
              </span>
            </div>
          </div>
        )}
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="md:hidden fixed inset-0 z-50 flex">
          <div className="fixed inset-0 bg-[#15171E]/60 backdrop-blur-[1px]" onClick={() => setMobileOpen(false)} />
          <aside className="relative z-10 w-64 bg-[#15171E] text-white flex flex-col h-full shadow-2xl">
            <div className="h-16 px-4 border-b border-[#292C38] flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 min-w-0">
                <BrandLogo className="w-6 h-6 shrink-0" />
                <span className="text-sm font-semibold truncate">{brandName}</span>
              </div>
              <button
                type="button"
                onClick={() => setMobileOpen(false)}
                aria-label="Close navigation menu"
                className="p-1.5 rounded-lg text-[#94A3B8] hover:text-white hover:bg-[#292C38] cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            {renderNav(false)}
          </aside>
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex-1 min-w-0 flex flex-col">
        <header className="h-16 bg-[#15171E] border-b border-[#2D303B] px-4 lg:px-6 flex items-center justify-between gap-3 shrink-0 sticky top-0 z-30">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation menu"
              className="md:hidden p-1.5 rounded-lg border border-[#393C49] text-indigo-100 hover:bg-[#303443]"
            >
              <Menu className="w-4 h-4" />
            </button>
            <div className="min-w-0">
              <h1 className="text-[15px] md:text-lg font-semibold tracking-[-0.01em] text-white leading-tight md:truncate">
                {meta.title}
              </h1>
            </div>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            {health?.demo_mode && (
              <span
                title="Isolated demonstration database active (VERIDOC_DEMO_MODE=1)"
                className="hidden md:inline-flex items-center px-2.5 py-1 rounded-full border bg-[#EEF2FF] text-[#3730A3] border-[#C7D2FE] text-[12px] font-medium"
              >
                Isolated Demo
              </span>
            )}

            <div
              className={`hidden sm:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border text-[12px] font-medium ${
                health
                  ? 'bg-[#192F2B] text-[#86EFAC] border-[#254B42]'
                  : 'bg-[#FEF2F2] text-[#B91C1C] border-[#FECACA]'
              }`}
              title={healthError || 'Local FastAPI backend connected'}
            >
              <span className={`w-1.5 h-1.5 rounded-full ${health ? 'bg-[#34D399]' : 'bg-[#DC2626]'}`} />
              <span>{health ? 'Engine Ready' : 'Offline'}</span>
            </div>

            {integrity && (
              <button
                type="button"
                onClick={() => handleSelect('audit-health')}
                className={`hidden xl:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border text-[12px] font-mono cursor-pointer transition-colors ${
                  integrity.valid
                    ? 'bg-[#232631] text-indigo-100 border-[#393C49] hover:bg-[#303443]'
                    : 'bg-[#FEF2F2] text-[#B91C1C] border-[#FECACA]'
                }`}
              >
                <ShieldCheck className="w-3.5 h-3.5 text-indigo-300" aria-hidden="true" />
                <span>Chain {integrity.valid ? 'OK' : 'Alert'} · {integrity.total_audit_events}</span>
              </button>
            )}

            {currentPage !== 'overview' && currentPage !== 'new-screening' &&
              (user.role === 'administrator' || user.role === 'screening_officer') && (
                <button
                  type="button"
                  onClick={() => handleSelect('new-screening')}
                  className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-[#4338CA] hover:bg-[#3730A3] text-white text-xs font-semibold shadow-xs transition-colors cursor-pointer"
                >
                  <PlusCircle className="w-3.5 h-3.5" aria-hidden="true" />
                  <span className="hidden sm:inline">New Screening</span>
                </button>
              )}

            {/* Authenticated User Profile Menu */}
            <div ref={profileRef} className="relative">
              <button
                type="button"
                onClick={() => setProfileOpen((o) => !o)}
                aria-expanded={profileOpen}
                aria-haspopup="menu"
                aria-label="Open account menu"
                className="inline-flex items-center gap-2 rounded-lg border border-[#393C49] bg-[#232631] hover:bg-[#303443] px-2.5 py-1 text-xs cursor-pointer transition-colors"
              >
                <span className="w-7 h-7 rounded-full bg-[#4338CA] text-white flex items-center justify-center shrink-0">
                  <UserIcon className="w-3 h-3" aria-hidden="true" />
                </span>
                <div className="hidden sm:block text-left leading-tight">
                  <div className="font-semibold text-white max-w-[110px] truncate">{user.username}</div>
                  <div className="text-[11px] text-[#9CA4BB]">{formatStatusLabel(user.role)}</div>
                </div>
                <ChevronDown className="w-3.5 h-3.5 text-[#9CA4BB]" aria-hidden="true" />
              </button>

              {profileOpen && (
                <div
                  role="menu"
                  className="absolute right-0 mt-1.5 w-60 rounded-xl border border-[#E6E5EF] bg-white shadow-xl py-1 z-40 text-xs animate-pl-scale-in overflow-hidden"
                >
                  <div className="px-3.5 py-2.5 border-b border-[#E6E5EF] bg-[#F8F8FC]">
                    <div className="font-semibold text-[#1C2030] truncate">{user.full_name}</div>
                    <div className="font-mono text-[12px] text-[#60677C] mt-0.5">
                      @{user.username} · {isPublicDemo ? 'Public Demo (Read-Only)' : formatStatusLabel(user.role)}
                    </div>
                  </div>
                  {!isPublicDemo && (
                    <button
                      type="button"
                      role="menuitem"
                      onClick={() => {
                        setProfileOpen(false);
                        onOpenPasswordModal();
                      }}
                      className="w-full px-3.5 py-2 text-left flex items-center gap-2 text-[#334155] hover:bg-[#F8F8FC] cursor-pointer transition-colors"
                    >
                      <KeyRound className="w-3.5 h-3.5 text-[#4338CA]" aria-hidden="true" />
                      <span>Account Password</span>
                    </button>
                  )}
                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      setProfileOpen(false);
                      void onLogout();
                    }}
                    className="w-full px-3.5 py-2 text-left flex items-center gap-2 text-[#B91C1C] hover:bg-[#FEF2F2] cursor-pointer transition-colors"
                  >
                    <LogOut className="w-3.5 h-3.5" aria-hidden="true" />
                    <span>Sign Out</span>
                  </button>
                </div>
              )}
            </div>
          </div>
        </header>

        <main className="flex-1 p-4 pb-22 md:pb-7 lg:p-7 overflow-x-hidden">
          <div key={currentPage} className="max-w-[1600px] mx-auto animate-pl-fade-up">
            {children}
          </div>
        </main>

        {/* Mobile Bottom Quick Navigation */}
        <nav
          aria-label="Mobile quick navigation"
          className="md:hidden fixed bottom-0 left-0 right-0 z-30 bg-[#15171E]/95 backdrop-blur-md border-t border-[#292C38] px-2 py-1.5 flex items-center justify-around shadow-xl"
        >
          {mobileQuickItems.map((item) => {
            const Icon = item.icon;
            const active = currentPage === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => handleSelect(item.id)}
                className={`flex flex-col items-center justify-center min-h-[44px] min-w-[54px] px-2 py-1 rounded-lg text-[10px] font-medium transition-colors cursor-pointer ${
                  active
                    ? 'bg-[#4338CA]/30 text-white font-semibold'
                    : 'text-[#94A3B8] hover:text-white'
                }`}
              >
                <Icon className={`w-4 h-4 mb-0.5 ${active ? 'text-[#A5B4FC]' : ''}`} aria-hidden="true" />
                <span className="truncate max-w-[64px]">
                  {item.id === 'new-screening' ? 'Screen' : item.id === 'screening-results' ? 'Results' : item.id === 'cases' ? 'Cases' : 'Overview'}
                </span>
              </button>
            );
          })}
          <button
            type="button"
            onClick={() => setMobileOpen(true)}
            className="flex flex-col items-center justify-center min-h-[44px] min-w-[54px] px-2 py-1 rounded-lg text-[10px] font-medium text-[#94A3B8] hover:text-white cursor-pointer"
          >
            <Menu className="w-4 h-4 mb-0.5" aria-hidden="true" />
            <span>More</span>
          </button>
        </nav>
      </div>
    </div>
  );
};
