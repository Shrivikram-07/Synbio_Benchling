import React, { useState } from 'react';
import {
  BarChart3,
  BookOpen,
  Boxes,
  Database,
  Dna,
  FolderKanban,
  GitMerge,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageSquareText,
  PanelLeftClose,
  PanelLeftOpen,
  ShieldCheck,
  Sparkles,
  X,
} from 'lucide-react';
import { useAuthStore } from '../store/authStore';

export type WorkspaceModule =
  | 'dashboard'
  | 'projects'
  | 'registry'
  | 'studio'
  | 'notebook'
  | 'inventory'
  | 'workflows'
  | 'insights'
  | 'ai'
  | 'admin_feedback';

interface WorkspaceShellProps {
  activeModule: WorkspaceModule;
  onSelectModule: (m: WorkspaceModule) => void;
  onOpenFeedback: () => void;
  children: React.ReactNode;
}

interface NavItem {
  id: WorkspaceModule;
  label: string;
  icon: React.FC<{ className?: string }>;
}

const WORKSPACE_ITEMS: NavItem[] = [
  { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { id: 'projects', label: 'Projects', icon: FolderKanban },
  { id: 'registry', label: 'Registry', icon: Database },
  { id: 'notebook', label: 'Notebook', icon: BookOpen },
  { id: 'inventory', label: 'Inventory', icon: Boxes },
  { id: 'workflows', label: 'Workflows', icon: GitMerge },
];

const DESIGN_ITEMS: NavItem[] = [
  { id: 'studio', label: 'DNA Studio', icon: Dna },
];

const INTELLIGENCE_ITEMS: NavItem[] = [
  { id: 'insights', label: 'Insights', icon: BarChart3 },
  { id: 'ai', label: 'AI Assistant', icon: Sparkles },
];

const ADMIN_ITEMS: NavItem[] = [
  { id: 'admin_feedback', label: 'Feedback Inbox', icon: ShieldCheck },
];

const MODULE_LABELS: Record<WorkspaceModule, string> = {
  dashboard: 'Dashboard',
  projects: 'Projects',
  registry: 'Biological Registry',
  studio: 'DNA Studio',
  notebook: 'Electronic Lab Notebook',
  inventory: 'Sample & Inventory',
  workflows: 'Research Workflows',
  insights: 'Scientific Insights',
  ai: 'AI Assistant',
  admin_feedback: 'Feedback Inbox',
};

function getInitials(name?: string, email?: string): string {
  const cleaned = (name || '')
    .replace(/\([^)]*\)/g, ' ')
    .replace(/\b(dr|prof|mr|mrs|ms)\.?/gi, ' ')
    .replace(/[^a-zA-Z0-9\s]/g, ' ')
    .trim();
  const src = cleaned || (email || 'U').split('@')[0];
  const parts = src.split(/\s+/).filter(Boolean);
  if (parts.length >= 2) {
    return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
  }
  return src.slice(0, 2).toUpperCase();
}

export const WorkspaceShell: React.FC<WorkspaceShellProps> = ({
  activeModule,
  onSelectModule,
  onOpenFeedback,
  children,
}) => {
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const { user, logout } = useAuthStore();

  const handleSelect = (id: WorkspaceModule) => {
    onSelectModule(id);
    setMobileOpen(false);
  };

  const renderGroup = (title: string, items: NavItem[], isMobile = false) => (
    <div className="space-y-0.5">
      {(!collapsed || isMobile) && (
        <div className="px-2.5 pb-1 pt-3.5 text-[10px] font-semibold uppercase tracking-[0.12em] text-[#77738A]">
          {title}
        </div>
      )}
      {items.map((item) => {
        const Icon = item.icon;
        const active = activeModule === item.id;
        return (
          <button
            key={item.id}
            type="button"
            onClick={() => handleSelect(item.id)}
            title={collapsed && !isMobile ? item.label : undefined}
            aria-current={active ? 'page' : undefined}
            className={`group relative flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-[12.5px] transition-all ${
              active
                ? 'bg-[#F0ECFA] font-semibold text-[#6D28D9] shadow-[inset_0_0_0_1px_#D6CDEA]'
                : 'font-medium text-[#423E57] hover:bg-[#F3EEFC] hover:text-[#312E46]'
            }`}
          >
            {active && (
              <span className="absolute bottom-1.5 left-0 top-1.5 w-[3px] rounded-r bg-[#8B5CF6]" />
            )}
            <Icon
              className={`h-4 w-4 shrink-0 transition-colors ${
                active ? 'text-[#6D28D9]' : 'text-[#77738A] group-hover:text-[#6D28D9]'
              }`}
            />
            {(!collapsed || isMobile) && <span className="flex-1 truncate">{item.label}</span>}
          </button>
        );
      })}
    </div>
  );

  const renderSidebarBody = (isMobile = false) => (
    <>
      <div className="flex h-14 shrink-0 items-center justify-between border-b border-[#E8E3F0] px-3">
        {(!collapsed || isMobile) && (
          <button
            type="button"
            onClick={() => handleSelect('dashboard')}
            className="flex items-center gap-2.5 text-left"
          >
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#8B5CF6] text-white shadow-xs">
              <Dna className="h-4.5 w-4.5" />
            </div>
            <div className="leading-tight">
              <div className="text-[14px] font-bold tracking-tight text-[#312E46]">
                Syn<span className="text-[#6D28D9]">Datax</span>
              </div>
              <div className="text-[10px] font-medium tracking-wide text-[#77738A]">
                Research Platform
              </div>
            </div>
          </button>
        )}
        {isMobile ? (
          <button
            type="button"
            onClick={() => setMobileOpen(false)}
            aria-label="Close navigation menu"
            className="rounded-md border border-[#E8E3F0] bg-white p-1.5 text-[#59556D] hover:border-[#A78BFA] hover:bg-[#F3EEFC] hover:text-[#6D28D9]"
          >
            <X className="h-4.5 w-4.5" />
          </button>
        ) : (
          <button
            type="button"
            onClick={() => setCollapsed((v) => !v)}
            className="rounded-md p-1.5 text-[#77738A] hover:bg-[#F3EEFC] hover:text-[#6D28D9]"
            title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          >
            {collapsed ? (
              <PanelLeftOpen className="h-4 w-4" />
            ) : (
              <PanelLeftClose className="h-4 w-4" />
            )}
          </button>
        )}
      </div>

      <div className="flex-1 overflow-y-auto px-2.5 py-1.5">
        {renderGroup('Workspace', WORKSPACE_ITEMS, isMobile)}
        {renderGroup('Molecular Design', DESIGN_ITEMS, isMobile)}
        {renderGroup('Intelligence', INTELLIGENCE_ITEMS, isMobile)}
        {user?.is_admin && renderGroup('Administration', ADMIN_ITEMS, isMobile)}
      </div>

      {user && (
        <div className="shrink-0 border-t border-[#E8E3F0] bg-[#F8F7FC]/70 p-2.5">
          <button
            type="button"
            onClick={() => {
              setMobileOpen(false);
              onOpenFeedback();
            }}
            title="Feedback"
            className={`mb-2 flex w-full items-center gap-2 rounded-lg border border-[#D6CDEA] bg-white px-2.5 py-1.5 text-left text-xs font-semibold text-[#6D28D9] transition-colors hover:border-[#A78BFA] hover:bg-[#F3EEFC] ${
              collapsed && !isMobile ? 'justify-center px-0' : ''
            }`}
          >
            <MessageSquareText className="h-3.5 w-3.5 shrink-0" />
            {(!collapsed || isMobile) && <span>Feedback</span>}
          </button>
          <div
            className={`mb-1.5 flex items-center gap-2.5 rounded-lg px-2 py-1.5 ${
              collapsed && !isMobile ? 'justify-center px-0' : ''
            }`}
            title={`${user.display_name} (${user.email})`}
          >
            <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full border border-[#D6CDEA] bg-[#F0ECFA] text-[10px] font-bold text-[#6D28D9]">
              {getInitials(user.display_name, user.email)}
            </div>
            {(!collapsed || isMobile) && (
              <div className="min-w-0 flex-1">
                <div className="truncate text-xs font-semibold text-[#312E46]">
                  {user.display_name}
                </div>
                <div className="truncate text-[10px] text-[#77738A]">{user.email}</div>
              </div>
            )}
          </div>
          <button
            type="button"
            onClick={logout}
            title="Sign out"
            className={`flex w-full items-center gap-2 rounded-lg border border-[#E8E3F0] bg-white px-2.5 py-1.5 text-left text-xs font-medium text-[#59556D] transition-colors hover:border-red-200 hover:bg-red-50 hover:text-red-700 ${
              collapsed && !isMobile ? 'justify-center px-0' : ''
            }`}
          >
            <LogOut className="h-3.5 w-3.5 shrink-0" />
            {(!collapsed || isMobile) && <span>Sign out</span>}
          </button>
        </div>
      )}
    </>
  );

  return (
    <div className="flex h-screen w-screen flex-col overflow-hidden bg-white text-[#312E46] md:flex-row">
      {/* Mobile / Small-Tablet Top Bar */}
      <header className="flex h-12 shrink-0 items-center justify-between border-b border-[#E8E3F0] bg-white px-3 text-[#312E46] md:hidden">
        <div className="flex min-w-0 items-center gap-2.5">
          <button
            type="button"
            onClick={() => setMobileOpen(true)}
            aria-label="Open navigation menu"
            className="rounded-md border border-[#E8E3F0] bg-white p-1.5 text-[#423E57] hover:border-[#A78BFA] hover:bg-[#F3EEFC] hover:text-[#6D28D9]"
          >
            <Menu className="h-4.5 w-4.5" />
          </button>
          <div className="flex min-w-0 items-center gap-2">
            <div className="flex h-6 w-6 shrink-0 items-center justify-center rounded-md bg-[#8B5CF6] text-white">
              <Dna className="h-3.5 w-3.5" />
            </div>
            <span className="truncate text-sm font-bold tracking-tight text-[#312E46]">
              Syn<span className="text-[#6D28D9]">Datax</span>
            </span>
            <span className="text-[#D6CDEA]">/</span>
            <span className="truncate text-xs font-medium text-[#77738A]">
              {MODULE_LABELS[activeModule]}
            </span>
          </div>
        </div>
        {user && (
          <div
            className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full border border-[#D6CDEA] bg-[#F0ECFA] text-[10px] font-bold text-[#6D28D9]"
            title={user.display_name}
          >
            {getInitials(user.display_name, user.email)}
          </div>
        )}
      </header>

      {/* Mobile Slide-Over Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex md:hidden">
          <div
            className="fixed inset-0 bg-[#312E46]/35 backdrop-blur-[1px]"
            onClick={() => setMobileOpen(false)}
          />
          <nav
            aria-label="SynDatax mobile navigation"
            className="relative z-10 flex h-full w-64 max-w-[82vw] flex-col border-r border-[#E8E3F0] bg-white text-[#312E46] shadow-2xl select-none"
          >
            {renderSidebarBody(true)}
          </nav>
        </div>
      )}

      {/* Desktop Sidebar — Pure White with crisp Lavender hairline border */}
      <nav
        aria-label="SynDatax workspace navigation"
        className={`hidden h-full shrink-0 flex-col border-r border-[#E8E3F0] bg-white text-[#312E46] transition-[width] duration-150 select-none md:flex ${
          collapsed ? 'w-[60px]' : 'w-56'
        }`}
      >
        {renderSidebarBody(false)}
      </nav>

      {/* Main Content Region */}
      <div className="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden bg-[#F8F7FC]">
        {children}
      </div>
    </div>
  );
};
