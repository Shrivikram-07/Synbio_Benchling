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
  PanelLeftClose,
  PanelLeftOpen,
  Sparkles,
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
  | 'ai';

interface WorkspaceShellProps {
  activeModule: WorkspaceModule;
  onSelectModule: (m: WorkspaceModule) => void;
  children: React.ReactNode;
}

interface NavItem {
  id: WorkspaceModule;
  label: string;
  icon: React.FC<{ className?: string }>;
  phase?: string;
}

const WORKSPACE_ITEMS: NavItem[] = [
  { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { id: 'projects', label: 'Projects', icon: FolderKanban },
  { id: 'registry', label: 'Registry', icon: Database },
  { id: 'notebook', label: 'Notebook', icon: BookOpen },
  { id: 'inventory', label: 'Inventory', icon: Boxes },
  { id: 'workflows', label: 'Workflows', icon: GitMerge },
  { id: 'insights', label: 'Insights', icon: BarChart3 },
  { id: 'ai', label: 'AI Assistant', icon: Sparkles },
];

const DESIGN_ITEMS: NavItem[] = [
  { id: 'studio', label: 'DNA Studio', icon: Dna },
];

export const WorkspaceShell: React.FC<WorkspaceShellProps> = ({
  activeModule,
  onSelectModule,
  children,
}) => {
  const [collapsed, setCollapsed] = useState(false);
  const { user, logout } = useAuthStore();

  const renderGroup = (title: string, items: NavItem[]) => (
    <div className="space-y-0.5">
      {!collapsed && (
        <div className="px-2.5 pb-1 pt-3 text-[10px] font-bold uppercase tracking-widest text-slate-400">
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
            onClick={() => onSelectModule(item.id)}
            title={collapsed ? item.label : undefined}
            className={`flex w-full items-center gap-2.5 rounded-md px-2.5 py-1.5 text-left text-xs font-medium transition-colors ${
              active
                ? 'bg-blue-50 text-blue-700 font-semibold border border-blue-200/80'
                : item.phase
                  ? 'text-slate-400 hover:bg-slate-100 hover:text-slate-600 border border-transparent'
                  : 'text-slate-700 hover:bg-slate-100 hover:text-slate-900 border border-transparent'
            }`}
          >
            <Icon className={`h-4 w-4 shrink-0 ${active ? 'text-blue-700' : ''}`} />
            {!collapsed && (
              <>
                <span className="flex-1 truncate">{item.label}</span>
                {item.phase && (
                  <span className="rounded bg-slate-100 px-1 py-0.5 font-mono text-[9px] text-slate-400">
                    {item.phase}
                  </span>
                )}
              </>
            )}
          </button>
        );
      })}
    </div>
  );

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-white text-slate-900">
      <nav
        aria-label="SynDatax workspace navigation"
        className={`flex h-full shrink-0 flex-col border-r border-slate-200 bg-slate-50/70 transition-[width] duration-150 select-none ${
          collapsed ? 'w-14 px-2' : 'w-48 px-2.5'
        }`}
      >
        <div className="flex h-14 items-center justify-between border-b border-slate-200 px-1">
          {!collapsed && (
            <div className="flex items-center gap-2">
              <div className="flex h-7 w-7 items-center justify-center rounded-md bg-blue-700 text-white">
                <Dna className="h-4 w-4" />
              </div>
              <span className="text-sm font-extrabold tracking-tight text-slate-900">
                Syn<span className="text-red-600">Datax</span>
              </span>
            </div>
          )}
          <button
            type="button"
            onClick={() => setCollapsed((v) => !v)}
            className="rounded p-1.5 text-slate-400 hover:bg-slate-200/70 hover:text-slate-700"
            title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          >
            {collapsed ? <PanelLeftOpen className="h-4 w-4" /> : <PanelLeftClose className="h-4 w-4" />}
          </button>
        </div>

        <div className="flex-1 overflow-y-auto py-1">
          {renderGroup('Workspace', WORKSPACE_ITEMS)}
          {renderGroup('Molecular Design', DESIGN_ITEMS)}
        </div>

        {user && (
          <div className="border-t border-slate-200 py-2">
            {!collapsed && (
              <div className="mb-1.5 truncate px-2 text-[11px] font-medium text-slate-600" title={user.email}>
                {user.display_name}
              </div>
            )}
            <button
              type="button"
              onClick={logout}
              title="Sign out"
              className="flex w-full items-center gap-2 rounded-md px-2.5 py-1.5 text-left text-xs font-medium text-slate-500 hover:bg-red-50 hover:text-red-700"
            >
              <LogOut className="h-3.5 w-3.5 shrink-0" />
              {!collapsed && <span>Sign out</span>}
            </button>
          </div>
        )}
      </nav>

      <div className="flex min-w-0 flex-1 flex-col overflow-hidden">{children}</div>
    </div>
  );
};
