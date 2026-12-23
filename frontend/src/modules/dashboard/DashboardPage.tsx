import React, { useEffect, useState } from 'react';
import {
  Activity,
  ArrowRight,
  BarChart3,
  BookOpen,
  Boxes,
  Building2,
  Database,
  Dna,
  FolderKanban,
  GitMerge,
  Loader2,
  Sparkles,
} from 'lucide-react';
import { useRegistryStore } from '../../store/registryStore';
import { useDnaStore } from '../../store/dnaStore';
import { useAuthStore } from '../../store/authStore';
import { insightsApi, InsightsDashboard } from '../insights/services/insightsApi';
import { WorkspaceModule } from '../../app/WorkspaceShell';

interface DashboardPageProps {
  onNavigate: (module: WorkspaceModule) => void;
}

const TYPE_STYLES: Record<string, string> = {
  registry_entity: 'bg-blue-50 text-blue-700 border-blue-200',
  sequence: 'bg-teal-50 text-teal-700 border-teal-200',
  sample: 'bg-violet-50 text-violet-700 border-violet-200',
  notebook_entry: 'bg-amber-50 text-amber-700 border-amber-200',
  protocol: 'bg-slate-100 text-slate-700 border-slate-200',
  workflow_run: 'bg-rose-50 text-rose-700 border-rose-200',
};

function formatTime(ts?: string | null): string {
  if (!ts) return '—';
  const d = new Date(ts);
  if (Number.isNaN(d.getTime())) return '—';
  return d.toLocaleString(undefined, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
}

function friendlyFirstName(name?: string): string {
  if (!name) return '';
  const cleaned = name
    .replace(/\([^)]*\)/g, ' ')
    .replace(/\b(dr|prof|mr|mrs|ms)\.?/gi, ' ')
    .trim();
  const first = cleaned.split(/\s+/).filter(Boolean)[0];
  return first ? `, ${first}` : '';
}

function plural(n: number, singular: string, pluralForm?: string): string {
  return `${n.toLocaleString()} ${n === 1 ? singular : pluralForm || `${singular}s`}`;
}

export const DashboardPage: React.FC<DashboardPageProps> = ({ onNavigate }) => {
  const user = useAuthStore((s) => s.user);
  const { organizations, projects, totalEntities, loadBootstrap, fetchEntities } = useRegistryStore();
  const totalPlasmidsInDb = useDnaStore((s) => s.totalPlasmidsInDb);

  const [dash, setDash] = useState<InsightsDashboard | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    loadBootstrap();
    fetchEntities({ offset: 0 });
    setLoading(true);
    insightsApi
      .getDashboard()
      .then(setDash)
      .catch(() => setDash(null))
      .finally(() => setLoading(false));
  }, [loadBootstrap, fetchEntities]);

  const metrics = [
    {
      label: 'DNA Sequences',
      value: dash?.total_sequences ?? totalPlasmidsInDb,
      sub: dash ? plural(dash.total_sequence_revisions, 'revision') : 'Canonical records',
      icon: Dna,
      tint: 'bg-teal-50 text-teal-700 border-teal-200/80',
      action: () => onNavigate('studio'),
    },
    {
      label: 'Registry Entities',
      value: dash?.total_registry_entities ?? totalEntities,
      sub: 'Constructs, primers & parts',
      icon: Database,
      tint: 'bg-blue-50 text-blue-700 border-blue-200/80',
      action: () => onNavigate('registry'),
    },
    {
      label: 'ELN Entries',
      value: dash?.total_notebook_entries ?? 0,
      sub: dash ? plural(dash.total_protocols, 'protocol') : 'Experiments & notes',
      icon: BookOpen,
      tint: 'bg-amber-50 text-amber-700 border-amber-200/80',
      action: () => onNavigate('notebook'),
    },
    {
      label: 'Physical Samples',
      value: dash?.total_samples ?? 0,
      sub: dash ? plural(dash.total_inventory_locations, 'storage location') : 'Inventory ledger',
      icon: Boxes,
      tint: 'bg-violet-50 text-violet-700 border-violet-200/80',
      action: () => onNavigate('inventory'),
    },
    {
      label: 'Workflow Runs',
      value: dash?.total_workflow_runs ?? 0,
      sub: dash ? plural(dash.total_workflow_templates, 'template') : 'DAG executions',
      icon: GitMerge,
      tint: 'bg-rose-50 text-rose-700 border-rose-200/80',
      action: () => onNavigate('workflows'),
    },
    {
      label: 'Projects',
      value: dash?.accessible_project_count ?? projects.length,
      sub: `${organizations.length} organization${organizations.length === 1 ? '' : 's'}`,
      icon: FolderKanban,
      tint: 'bg-slate-100 text-slate-700 border-slate-200',
      action: () => onNavigate('projects'),
    },
  ];

  const quickActions: Array<{
    title: string;
    desc: string;
    icon: React.FC<{ className?: string }>;
    target: WorkspaceModule;
  }> = [
    {
      title: 'Open DNA Studio',
      desc: 'Design plasmids, edit sequences, run PCR & assembly.',
      icon: Dna,
      target: 'studio',
    },
    {
      title: 'Biological Registry',
      desc: 'Inspect stable IDs, schemas & lineage graphs.',
      icon: Database,
      target: 'registry',
    },
    {
      title: 'Lab Notebook & SOPs',
      desc: 'Document experiments with pinned sequence revisions.',
      icon: BookOpen,
      target: 'notebook',
    },
    {
      title: 'Sample Inventory',
      desc: 'Track storage hierarchies, aliquots & stock ledger.',
      icon: Boxes,
      target: 'inventory',
    },
    {
      title: 'Research Workflows',
      desc: 'Run DAG pipelines wired to live scientific engines.',
      icon: GitMerge,
      target: 'workflows',
    },
    {
      title: 'Insights & Grounded AI',
      desc: 'Explore provenance graphs & ask cited questions.',
      icon: Sparkles,
      target: 'ai',
    },
  ];

  const recentActivity = dash?.recent_activity ?? [];

  return (
    <div className="sx-page">
      <div className="sx-header">
        <div className="min-w-0">
          <h1 className="text-base font-bold tracking-tight text-slate-900 sm:text-lg">
            Welcome back{friendlyFirstName(user?.display_name)}
          </h1>
          <p className="mt-0.5 text-xs text-slate-500">
            Live research overview across your authorized SynDatax projects and scientific records
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => onNavigate('insights')}
            className="sx-btn-secondary"
          >
            <BarChart3 className="h-3.5 w-3.5" />
            Insights
          </button>
          <button
            type="button"
            onClick={() => onNavigate('studio')}
            className="sx-btn-primary"
          >
            <Dna className="h-3.5 w-3.5" />
            Open DNA Studio
          </button>
        </div>
      </div>

      <div className="mx-auto w-full max-w-7xl space-y-6 px-4 py-5 sm:px-6 sm:py-6">
        {/* Live KPI Grid */}
        <section aria-label="Workspace metrics" className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
          {metrics.map((m) => (
            <button
              key={m.label}
              type="button"
              onClick={m.action}
              className="sx-card group flex flex-col p-4 text-left transition-all hover:border-blue-300 hover:shadow-sm"
            >
              <div className="flex w-full items-center justify-between">
                <div className={`flex h-8 w-8 items-center justify-center rounded-lg border ${m.tint}`}>
                  <m.icon className="h-4 w-4" />
                </div>
                <ArrowRight className="h-3.5 w-3.5 text-slate-400 opacity-0 transition-all group-hover:translate-x-0.5 group-hover:text-blue-600 group-hover:opacity-100" />
              </div>
              <div className="font-mono-sci mt-3 text-2xl font-bold tracking-tight text-slate-900">
                {loading && !dash ? '—' : m.value.toLocaleString()}
              </div>
              <div className="mt-0.5 text-xs font-semibold text-slate-700">{m.label}</div>
              <div className="mt-0.5 truncate text-[11px] text-slate-500">{m.sub}</div>
            </button>
          ))}
        </section>

        {/* Two-column Workspace Overview */}
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
          {/* Quick Module Launchers */}
          <section className="space-y-3 lg:col-span-2">
            <h2 className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
              Platform Modules
            </h2>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              {quickActions.map((qa) => (
                <button
                  key={qa.title}
                  type="button"
                  onClick={() => onNavigate(qa.target)}
                  className="sx-card group flex items-start gap-3.5 p-4 text-left transition-all hover:border-blue-300 hover:bg-blue-50/20"
                >
                  <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-slate-200 bg-slate-50 text-slate-700 transition-colors group-hover:border-blue-200 group-hover:bg-blue-50 group-hover:text-blue-700">
                    <qa.icon className="h-4.5 w-4.5" />
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-bold text-slate-900 group-hover:text-blue-800">
                        {qa.title}
                      </span>
                      <ArrowRight className="h-3.5 w-3.5 shrink-0 text-slate-400 transition-transform group-hover:translate-x-0.5 group-hover:text-blue-600" />
                    </div>
                    <p className="mt-1 text-[11px] leading-relaxed text-slate-500">{qa.desc}</p>
                  </div>
                </button>
              ))}
            </div>
          </section>

          {/* Active Projects Snapshot */}
          <section className="space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
                Active Projects ({projects.length})
              </h2>
              <button
                type="button"
                onClick={() => onNavigate('projects')}
                className="text-[11px] font-semibold text-blue-700 hover:underline"
              >
                Manage
              </button>
            </div>
            <div className="sx-card divide-y divide-slate-100 overflow-hidden">
              {projects.length === 0 ? (
                <div className="px-4 py-8 text-center text-xs text-slate-400">
                  No accessible projects yet. Create one in Projects to begin.
                </div>
              ) : (
                projects.slice(0, 5).map((p) => (
                  <button
                    key={p.id}
                    type="button"
                    onClick={() => onNavigate('projects')}
                    className="flex w-full items-start justify-between gap-3 px-4 py-3 text-left transition-colors hover:bg-slate-50"
                  >
                    <div className="min-w-0">
                      <div className="truncate text-xs font-semibold text-slate-900">{p.name}</div>
                      <div className="mt-0.5 flex flex-wrap items-center gap-2 text-[11px] text-slate-500">
                        <span className="font-mono-sci">{p.sequence_count} seq</span>
                        <span>·</span>
                        <span className="font-mono-sci">{plural(p.entity_count, 'entity', 'entities')}</span>
                        <span>·</span>
                        <span className="font-mono-sci">{plural(p.member_count, 'member')}</span>
                      </div>
                    </div>
                    <Building2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-300" />
                  </button>
                ))
              )}
            </div>
          </section>
        </div>

        {/* Recent Recorded Scientific Activity */}
        <section className="sx-card overflow-hidden">
          <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3 sm:px-5">
            <div className="flex items-center gap-2">
              <Activity className="h-4 w-4 text-blue-600" />
              <h2 className="text-xs font-bold uppercase tracking-wider text-slate-700">
                Recent Scientific Activity
              </h2>
            </div>
            <button
              type="button"
              onClick={() => onNavigate('insights')}
              className="text-[11px] font-semibold text-blue-700 hover:underline"
            >
              View full analytics
            </button>
          </div>
          {loading ? (
            <div className="flex items-center justify-center gap-2 py-10 text-xs text-slate-500">
              <Loader2 className="h-4 w-4 animate-spin text-blue-600" />
              Loading live workspace activity…
            </div>
          ) : recentActivity.length === 0 ? (
            <div className="px-4 py-10 text-center text-xs text-slate-400">
              No recorded activity yet. Import a DNA sequence, register an entity, or launch a workflow to populate your timeline.
            </div>
          ) : (
            <div className="divide-y divide-slate-100">
              {recentActivity.slice(0, 8).map((item) => (
                <div
                  key={`${item.record_type}:${item.record_id}:${item.timestamp || ''}`}
                  className="flex flex-col gap-1.5 px-4 py-3 sm:flex-row sm:items-center sm:justify-between sm:px-5"
                >
                  <div className="flex min-w-0 items-center gap-2.5">
                    <span
                      className={`shrink-0 rounded-md border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${
                        TYPE_STYLES[item.record_type] || 'bg-slate-100 text-slate-600 border-slate-200'
                      }`}
                    >
                      {item.record_type.replace('_', ' ')}
                    </span>
                    <div className="min-w-0">
                      <div className="truncate text-xs font-semibold text-slate-900">
                        {item.code ? (
                          <span className="font-mono-sci mr-1.5 text-blue-700">{item.code}</span>
                        ) : null}
                        {item.title}
                      </div>
                      {item.detail && (
                        <div className="truncate text-[11px] text-slate-500">{item.detail}</div>
                      )}
                    </div>
                  </div>
                  <div className="flex shrink-0 items-center gap-2 text-[11px] text-slate-400">
                    {item.status && (
                      <span className="rounded-full border border-slate-200 bg-slate-50 px-2 py-0.5 text-[10px] font-medium capitalize text-slate-600">
                        {item.status.replace('_', ' ')}
                      </span>
                    )}
                    <span className="font-mono-sci whitespace-nowrap">{formatTime(item.timestamp)}</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
};
