import React, { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  BarChart3,
  BookOpen,
  Boxes,
  Database,
  Dna,
  GitMerge,
  Loader2,
  MapPin,
  Network,
  RefreshCw,
  Search,
  Sparkles,
} from 'lucide-react';
import { useRegistryStore } from '../../../store/registryStore';
import {
  insightsApi,
  InsightsAnalytics,
  InsightsDashboard,
  ProvenanceGraph,
  ProvenanceNode,
  SearchResultItem,
} from '../services/insightsApi';

type InsightsTab = 'overview' | 'analytics' | 'search' | 'provenance';

interface InsightsPageProps {
  onOpenRegistryEntity: (registryId: string) => void;
  onOpenSequenceRevision: (sequenceId: string, versionNumber?: number | null) => void;
  onOpenNotebookEntry: (entryCode: string) => void;
  onOpenSample: (sampleCode: string) => void;
  onOpenWorkflows: (runCode?: string) => void;
  onOpenAi: () => void;
}

const NODE_COLORS: Record<string, string> = {
  registry_entity: '#1d4ed8',
  sequence: '#0f766e',
  sequence_revision: '#0d9488',
  sample: '#7c3aed',
  notebook_entry: '#b45309',
  protocol: '#475569',
  protocol_version: '#64748b',
  workflow_run: '#be123c',
  workflow_task: '#e11d48',
  experiment_result: '#15803d',
};

const BarBreakdown: React.FC<{ title: string; data: Record<string, number>; color?: string }> = ({
  title,
  data,
  color = 'bg-blue-600',
}) => {
  const entries = Object.entries(data).sort((a, b) => b[1] - a[1]);
  const maxVal = Math.max(1, ...entries.map(([, v]) => v));
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4">
      <div className="mb-3 text-xs font-bold uppercase tracking-wider text-slate-600">{title}</div>
      {entries.length === 0 ? (
        <div className="py-6 text-center text-xs text-slate-400">No recorded data yet.</div>
      ) : (
        <div className="space-y-2.5">
          {entries.map(([key, val]) => (
            <div key={key}>
              <div className="mb-1 flex items-center justify-between text-xs">
                <span className="font-medium capitalize text-slate-700">{key.replace(/_/g, ' ')}</span>
                <span className="font-mono font-semibold text-slate-900">{val}</span>
              </div>
              <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
                <div
                  className={`h-full rounded-full ${color}`}
                  style={{ width: `${Math.max(4, Math.round((val / maxVal) * 100))}%` }}
                />
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};

export const InsightsPage: React.FC<InsightsPageProps> = ({
  onOpenRegistryEntity,
  onOpenSequenceRevision,
  onOpenNotebookEntry,
  onOpenSample,
  onOpenWorkflows,
  onOpenAi,
}) => {
  const { projects, loadBootstrap } = useRegistryStore();
  const [tab, setTab] = useState<InsightsTab>('overview');
  const [projectId, setProjectId] = useState<string>('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [dashboard, setDashboard] = useState<InsightsDashboard | null>(null);
  const [analytics, setAnalytics] = useState<InsightsAnalytics | null>(null);

  // Unified Search state
  const [query, setQuery] = useState('');
  const [searchTypes, setSearchTypes] = useState<string[]>([]);
  const [searchStatus, setSearchStatus] = useState('');
  const [searchResults, setSearchResults] = useState<SearchResultItem[]>([]);
  const [searchTotal, setSearchTotal] = useState(0);
  const [searchOffset, setSearchOffset] = useState(0);
  const [searching, setSearching] = useState(false);

  // Provenance Explorer state
  const [provType, setProvType] = useState('registry_entity');
  const [provId, setProvId] = useState('');
  const [provGraph, setProvGraph] = useState<ProvenanceGraph | null>(null);
  const [provLoading, setProvLoading] = useState(false);

  useEffect(() => {
    loadBootstrap();
  }, [loadBootstrap]);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const pid = projectId || undefined;
      const [d, a] = await Promise.all([
        insightsApi.getDashboard(pid),
        insightsApi.getAnalytics(pid, 14),
      ]);
      setDashboard(d);
      setAnalytics(a);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load insights');
    } finally {
      setLoading(false);
    }
  }, [projectId]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const runSearch = useCallback(
    async (nextOffset = 0) => {
      setSearching(true);
      setError(null);
      try {
        const res = await insightsApi.search({
          q: query,
          project_id: projectId || undefined,
          types: searchTypes.length > 0 ? searchTypes : undefined,
          status: searchStatus || undefined,
          limit: 20,
          offset: nextOffset,
        });
        setSearchResults(res.results);
        setSearchTotal(res.total);
        setSearchOffset(res.offset);
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Search failed');
      } finally {
        setSearching(false);
      }
    },
    [query, projectId, searchTypes, searchStatus]
  );

  useEffect(() => {
    if (tab === 'search') {
      runSearch(0);
    }
  }, [tab, projectId, runSearch]);

  const loadProvenance = async (rType: string, id: string) => {
    if (!id.trim()) return;
    setProvLoading(true);
    setError(null);
    try {
      const g = await insightsApi.getProvenance(rType, id.trim());
      setProvGraph(g);
      setProvType(rType);
      setProvId(id.trim());
      setTab('provenance');
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load provenance');
      setProvGraph(null);
    } finally {
      setProvLoading(false);
    }
  };

  const navigateToRecord = (type: string, id: string, code?: string | null, metadata?: Record<string, unknown>) => {
    if (type === 'registry_entity') {
      onOpenRegistryEntity(code || id);
    } else if (type === 'sequence') {
      onOpenSequenceRevision(id, null);
    } else if (type === 'sequence_revision') {
      const seqId = typeof metadata?.sequence_id === 'string' ? metadata.sequence_id : id;
      const ver = typeof metadata?.version_number === 'number' ? metadata.version_number : null;
      onOpenSequenceRevision(seqId, ver);
    } else if (type === 'sample') {
      onOpenSample(code || id);
    } else if (type === 'notebook_entry') {
      onOpenNotebookEntry(code || id);
    } else if (type === 'workflow_run') {
      onOpenWorkflows(code || id);
    } else if (type === 'workflow_task') {
      onOpenWorkflows(typeof metadata?.workflow_run_id === 'string' ? metadata.workflow_run_id : undefined);
    } else if (type === 'protocol') {
      onOpenNotebookEntry('');
    }
  };

  const toggleSearchType = (t: string) => {
    setSearchTypes((prev) => (prev.includes(t) ? prev.filter((x) => x !== t) : [...prev, t]));
  };

  // Compute radial SVG positions for provenance graph
  const renderProvenanceSvg = (graph: ProvenanceGraph) => {
    const W = 760;
    const H = 360;
    const cx = W / 2;
    const cy = H / 2;
    const others = graph.nodes.filter((n) => n.node_id !== graph.root_node_id);
    const coords = new Map<string, { x: number; y: number }>();
    coords.set(graph.root_node_id, { x: cx, y: cy });
    const radius = Math.min(280, Math.max(125, others.length * 24));
    others.forEach((n, idx) => {
      const angle = (2 * Math.PI * idx) / Math.max(1, others.length) - Math.PI / 2;
      coords.set(n.node_id, {
        x: cx + Math.cos(angle) * radius,
        y: cy + Math.sin(angle) * Math.min(135, radius * 0.52),
      });
    });

    return (
      <svg viewBox={`0 0 ${W} ${H}`} className="h-[360px] w-full rounded-lg border border-slate-200 bg-slate-50/40">
        <defs>
          <marker id="prov-arrow" viewBox="0 0 10 10" refX="20" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 0 L 10 5 L 0 10 z" fill="#94a3b8" />
          </marker>
        </defs>
        {graph.edges.map((e) => {
          const s = coords.get(e.source_node_id);
          const t = coords.get(e.target_node_id);
          if (!s || !t) return null;
          const mx = (s.x + t.x) / 2;
          const my = (s.y + t.y) / 2;
          return (
            <g key={e.edge_id}>
              <line
                x1={s.x}
                y1={s.y}
                x2={t.x}
                y2={t.y}
                stroke="#94a3b8"
                strokeWidth="1.5"
                markerEnd="url(#prov-arrow)"
              />
              <rect x={mx - 42} y={my - 8} width="84" height="15" rx="3" fill="white" stroke="#e2e8f0" />
              <text x={mx} y={my + 3} textAnchor="middle" className="fill-slate-600 text-[9px] font-medium">
                {(e.label || e.relationship_type).slice(0, 16)}
              </text>
            </g>
          );
        })}
        {graph.nodes.map((n: ProvenanceNode) => {
          const pos = coords.get(n.node_id);
          if (!pos) return null;
          const isRoot = n.node_id === graph.root_node_id;
          const fill = NODE_COLORS[n.record_type] || '#334155';
          return (
            <g
              key={n.node_id}
              transform={`translate(${pos.x}, ${pos.y})`}
              className="cursor-pointer"
              onClick={() => navigateToRecord(n.record_type, n.record_id, n.code, n.metadata)}
            >
              <rect
                x={-68}
                y={-20}
                width={136}
                height={40}
                rx={7}
                fill="white"
                stroke={fill}
                strokeWidth={isRoot ? 2.5 : 1.5}
              />
              <rect x={-68} y={-20} width={6} height={40} rx={3} fill={fill} />
              <text x={-55} y={-4} className="fill-slate-500 text-[8px] font-bold uppercase">
                {n.record_type.replace('_', ' ')}
              </text>
              <text x={-55} y={10} className="fill-slate-900 text-[10px] font-semibold">
                {n.label.length > 20 ? `${n.label.slice(0, 19)}…` : n.label}
              </text>
            </g>
          );
        })}
      </svg>
    );
  };

  const maxDaily = Math.max(
    1,
    ...(analytics?.activity_over_time || []).map(
      (p) => p.notebook_entries + p.workflow_runs + p.samples_created + p.sequence_revisions
    )
  );

  return (
    <div className="flex h-full w-full flex-col overflow-hidden bg-slate-50/40">
      {/* Header */}
      <div className="flex shrink-0 flex-wrap items-center justify-between gap-3 border-b border-slate-200 bg-white px-6 py-3.5">
        <div>
          <h1 className="flex items-center gap-2 text-base font-bold text-slate-900">
            <BarChart3 className="h-4.5 w-4.5 text-blue-700" />
            Scientific Insights &amp; Provenance
          </h1>
          <p className="text-xs text-slate-500">
            Real-time analytics, unified search, and verified lineage across your authorized SynDatax projects
          </p>
        </div>

        <div className="flex items-center gap-2">
          <select
            value={projectId}
            onChange={(e) => setProjectId(e.target.value)}
            className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-700"
          >
            <option value="">All Accessible Projects</option>
            {projects.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
          <button
            type="button"
            onClick={loadData}
            className="flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            Refresh
          </button>
          <button
            type="button"
            onClick={onOpenAi}
            className="flex items-center gap-1.5 rounded-md bg-blue-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-800"
          >
            <Sparkles className="h-3.5 w-3.5" />
            AI Assistant
          </button>
        </div>
      </div>

      {/* Tabs */}
      <div className="flex shrink-0 items-center gap-1 border-b border-slate-200 bg-white px-6">
        {(
          [
            { id: 'overview', label: 'Overview', icon: Activity },
            { id: 'analytics', label: 'Analytics', icon: BarChart3 },
            { id: 'search', label: 'Unified Search', icon: Search },
            { id: 'provenance', label: 'Provenance Explorer', icon: Network },
          ] as const
        ).map((t) => {
          const Icon = t.icon;
          const active = tab === t.id;
          return (
            <button
              key={t.id}
              type="button"
              onClick={() => setTab(t.id)}
              className={`flex items-center gap-1.5 border-b-2 px-3 py-2.5 text-xs font-semibold transition-colors ${
                active
                  ? 'border-blue-700 text-blue-700'
                  : 'border-transparent text-slate-500 hover:text-slate-800'
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {t.label}
            </button>
          );
        })}
      </div>

      {/* Body */}
      <div className="flex-1 overflow-auto p-6">
        {error && (
          <div className="mb-4 rounded-md border border-red-200 bg-red-50 px-4 py-2.5 text-xs text-red-700">
            {error}
          </div>
        )}

        {loading && !dashboard ? (
          <div className="flex h-48 items-center justify-center text-xs text-slate-500">
            <Loader2 className="mr-2 h-4 w-4 animate-spin" /> Loading scientific insights…
          </div>
        ) : null}

        {tab === 'overview' && dashboard && (
          <div className="mx-auto max-w-6xl space-y-6">
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {[
                { label: 'Registry Entities', value: dashboard.total_registry_entities, icon: Database },
                { label: 'DNA Sequences', value: dashboard.total_sequences, icon: Dna },
                { label: 'Sequence Revisions', value: dashboard.total_sequence_revisions, icon: Dna },
                { label: 'Protocols', value: dashboard.total_protocols, icon: BookOpen },
                { label: 'Notebook Entries', value: dashboard.total_notebook_entries, icon: BookOpen },
                { label: 'Physical Samples', value: dashboard.total_samples, icon: Boxes },
                { label: 'Inventory Locations', value: dashboard.total_inventory_locations, icon: MapPin },
                { label: 'Workflow Runs', value: dashboard.total_workflow_runs, icon: GitMerge },
              ].map((card) => (
                <div key={card.label} className="rounded-lg border border-slate-200 bg-white p-4">
                  <div className="flex items-center justify-between text-slate-500">
                    <span className="text-xs font-medium">{card.label}</span>
                    <card.icon className="h-4 w-4 text-blue-600" />
                  </div>
                  <div className="mt-2 font-mono text-2xl font-bold text-slate-900">
                    {card.value.toLocaleString()}
                  </div>
                </div>
              ))}
            </div>

            <div className="grid gap-4 lg:grid-cols-3">
              <BarBreakdown title="Workflow Runs by Status" data={dashboard.workflow_runs_by_status} color="bg-rose-600" />
              <div className="rounded-lg border border-slate-200 bg-white p-4 lg:col-span-2">
                <div className="mb-3 text-xs font-bold uppercase tracking-wider text-slate-600">
                  Recent Scientific Activity
                </div>
                {dashboard.recent_activity.length === 0 ? (
                  <div className="py-8 text-center text-xs text-slate-400">
                    No activity recorded across your accessible projects yet.
                  </div>
                ) : (
                  <div className="divide-y divide-slate-100">
                    {dashboard.recent_activity.slice(0, 10).map((item) => (
                      <div key={`${item.record_type}:${item.record_id}`} className="flex items-center justify-between py-2 text-xs">
                        <div className="min-w-0 pr-3">
                          <div className="flex items-center gap-2">
                            <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] font-semibold uppercase text-slate-600">
                              {item.record_type.replace('_', ' ')}
                            </span>
                            <button
                              type="button"
                              onClick={() => navigateToRecord(item.record_type, item.record_id, item.code)}
                              className="truncate font-semibold text-blue-700 hover:underline"
                            >
                              {item.code ? `${item.code} · ` : ''}{item.title}
                            </button>
                          </div>
                          {item.detail && <div className="mt-0.5 text-[11px] text-slate-500">{item.detail}</div>}
                        </div>
                        <div className="flex shrink-0 items-center gap-2">
                          {item.status && (
                            <span className="rounded border border-slate-200 bg-slate-50 px-1.5 py-0.5 text-[10px] font-medium capitalize text-slate-600">
                              {item.status}
                            </span>
                          )}
                          <button
                            type="button"
                            onClick={() => loadProvenance(item.record_type, item.code || item.record_id)}
                            title="Inspect provenance graph"
                            className="rounded border border-slate-200 p-1 text-slate-500 hover:bg-slate-100 hover:text-blue-700"
                          >
                            <Network className="h-3 w-3" />
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </div>
        )}

        {tab === 'analytics' && analytics && (
          <div className="mx-auto max-w-6xl space-y-6">
            <div className="grid gap-3 sm:grid-cols-3">
              <div className="rounded-lg border border-slate-200 bg-white p-4">
                <div className="text-xs font-medium text-slate-500">Workflow Completion Rate</div>
                <div className="mt-2 font-mono text-2xl font-bold text-emerald-700">
                  {analytics.workflow_completion_rate}%
                </div>
              </div>
              <div className="rounded-lg border border-slate-200 bg-white p-4">
                <div className="text-xs font-medium text-slate-500">Workflow Failure Rate</div>
                <div className="mt-2 font-mono text-2xl font-bold text-rose-700">
                  {analytics.workflow_failure_rate}%
                </div>
              </div>
              <div className="rounded-lg border border-slate-200 bg-white p-4">
                <div className="text-xs font-medium text-slate-500">
                  Inventory Location Utilization ({analytics.inventory_locations_with_samples}/{analytics.inventory_locations_total})
                </div>
                <div className="mt-2 font-mono text-2xl font-bold text-violet-700">
                  {analytics.inventory_utilization_percent}%
                </div>
              </div>
            </div>

            {/* Activity SVG bar chart */}
            <div className="rounded-lg border border-slate-200 bg-white p-4">
              <div className="mb-3 flex items-center justify-between">
                <span className="text-xs font-bold uppercase tracking-wider text-slate-600">
                  Daily Research Activity (Last {analytics.activity_over_time.length} Days)
                </span>
                <div className="flex items-center gap-3 text-[10px] text-slate-500">
                  <span className="flex items-center gap-1"><span className="inline-block h-2 w-2 rounded-sm bg-blue-600" /> ELN</span>
                  <span className="flex items-center gap-1"><span className="inline-block h-2 w-2 rounded-sm bg-rose-600" /> Workflows</span>
                  <span className="flex items-center gap-1"><span className="inline-block h-2 w-2 rounded-sm bg-violet-600" /> Samples</span>
                  <span className="flex items-center gap-1"><span className="inline-block h-2 w-2 rounded-sm bg-teal-600" /> Seq Revs</span>
                </div>
              </div>
              <svg viewBox="0 0 700 150" className="h-[150px] w-full">
                {analytics.activity_over_time.map((pt, idx) => {
                  const barW = 700 / Math.max(1, analytics.activity_over_time.length);
                  const x = idx * barW + barW * 0.2;
                  const w = Math.max(8, barW * 0.6);
                  const segs = [
                    { v: pt.notebook_entries, c: '#2563eb' },
                    { v: pt.workflow_runs, c: '#e11d48' },
                    { v: pt.samples_created, c: '#7c3aed' },
                    { v: pt.sequence_revisions, c: '#0d9488' },
                  ];
                  let yCursor = 122;
                  return (
                    <g key={pt.date}>
                      {segs.map((s, si) => {
                        if (s.v === 0) return null;
                        const h = Math.max(3, (s.v / maxDaily) * 105);
                        yCursor -= h;
                        return <rect key={si} x={x} y={yCursor} width={w} height={h} rx={2} fill={s.c} />;
                      })}
                      <text x={x + w / 2} y={138} textAnchor="middle" className="fill-slate-400 text-[8px]">
                        {pt.date.slice(5)}
                      </text>
                    </g>
                  );
                })}
              </svg>
            </div>

            <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
              <BarBreakdown title="Experiments by Status" data={analytics.experiments_by_status} color="bg-amber-600" />
              <BarBreakdown title="Workflow Tasks by Status" data={analytics.task_status_distribution} color="bg-rose-600" />
              <BarBreakdown title="Registry by Category" data={analytics.registry_by_type} color="bg-blue-600" />
              <BarBreakdown title="Samples by Status" data={analytics.samples_by_status} color="bg-violet-600" />
              <BarBreakdown title="Samples by Type" data={analytics.samples_by_type} color="bg-indigo-600" />
              <BarBreakdown title="Experiments by Type" data={analytics.experiments_by_type} color="bg-teal-600" />
            </div>

            <div className="grid gap-4 lg:grid-cols-2">
              <div className="rounded-lg border border-slate-200 bg-white p-4">
                <div className="mb-3 text-xs font-bold uppercase tracking-wider text-slate-600">
                  Projects Overview
                </div>
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-slate-200 text-[10px] uppercase text-slate-400">
                      <th className="py-1.5">Project</th>
                      <th className="py-1.5 text-right">Registry</th>
                      <th className="py-1.5 text-right">ELN</th>
                      <th className="py-1.5 text-right">Samples</th>
                      <th className="py-1.5 text-right">Active WFs</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {analytics.projects_with_active_workflows.map((p) => (
                      <tr key={p.project_id}>
                        <td className="py-2 font-medium text-slate-800">{p.project_name}</td>
                        <td className="py-2 text-right font-mono">{p.registry_entities}</td>
                        <td className="py-2 text-right font-mono">{p.notebook_entries}</td>
                        <td className="py-2 text-right font-mono">{p.samples}</td>
                        <td className="py-2 text-right font-mono text-rose-700">{p.active_workflows}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="rounded-lg border border-slate-200 bg-white p-4">
                <div className="mb-3 text-xs font-bold uppercase tracking-wider text-slate-600">
                  Recent Sequence Revisions
                </div>
                {analytics.recent_sequence_revisions.length === 0 ? (
                  <div className="py-6 text-center text-xs text-slate-400">No sequence revisions yet.</div>
                ) : (
                  <div className="divide-y divide-slate-100 text-xs">
                    {analytics.recent_sequence_revisions.slice(0, 8).map((rev) => (
                      <div key={rev.id} className="flex items-center justify-between py-2">
                        <div className="min-w-0 pr-2">
                          <button
                            type="button"
                            onClick={() => onOpenSequenceRevision(rev.sequence_id, rev.version_number)}
                            className="font-semibold text-teal-700 hover:underline"
                          >
                            {rev.sequence_name} · v{rev.version_number}
                          </button>
                          <div className="truncate text-[11px] text-slate-500">
                            {rev.operation_description || 'Sequence revision'}
                          </div>
                        </div>
                        <span className="shrink-0 font-mono text-[11px] text-slate-500">{rev.length} bp</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </div>
        )}

        {tab === 'search' && (
          <div className="mx-auto max-w-5xl space-y-4">
            <div className="rounded-lg border border-slate-200 bg-white p-4">
              <div className="flex flex-wrap gap-2">
                <div className="relative flex-1">
                  <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
                  <input
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                    onKeyDown={(e) => e.key === 'Enter' && runSearch(0)}
                    placeholder="Search Registry IDs (PLS-00001), samples, sequences, notebook entries, protocols, workflows…"
                    className="w-full rounded-md border border-slate-300 py-2 pl-9 pr-3 text-xs text-slate-800"
                  />
                </div>
                <input
                  value={searchStatus}
                  onChange={(e) => setSearchStatus(e.target.value)}
                  placeholder="Status filter"
                  className="w-32 rounded-md border border-slate-300 px-2.5 py-2 text-xs text-slate-800"
                />
                <button
                  type="button"
                  onClick={() => runSearch(0)}
                  disabled={searching}
                  className="rounded-md bg-blue-700 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-800 disabled:opacity-60"
                >
                  {searching ? 'Searching…' : 'Search'}
                </button>
              </div>
              <div className="mt-3 flex flex-wrap gap-1.5">
                {['registry_entity', 'sequence', 'sample', 'notebook_entry', 'protocol', 'workflow_run'].map((t) => (
                  <button
                    key={t}
                    type="button"
                    onClick={() => toggleSearchType(t)}
                    className={`rounded-full border px-2.5 py-1 text-[10px] font-semibold uppercase ${
                      searchTypes.includes(t)
                        ? 'border-blue-600 bg-blue-50 text-blue-700'
                        : 'border-slate-200 bg-slate-50 text-slate-600 hover:bg-slate-100'
                    }`}
                  >
                    {t.replace('_', ' ')}
                  </button>
                ))}
              </div>
            </div>

            <div className="rounded-lg border border-slate-200 bg-white">
              <div className="flex items-center justify-between border-b border-slate-200 px-4 py-2.5 text-xs text-slate-500">
                <span>{searchTotal} authorized match(es)</span>
                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={searchOffset === 0}
                    onClick={() => runSearch(Math.max(0, searchOffset - 20))}
                    className="rounded border border-slate-200 px-2 py-0.5 disabled:opacity-40"
                  >
                    Prev
                  </button>
                  <button
                    type="button"
                    disabled={searchOffset + 20 >= searchTotal}
                    onClick={() => runSearch(searchOffset + 20)}
                    className="rounded border border-slate-200 px-2 py-0.5 disabled:opacity-40"
                  >
                    Next
                  </button>
                </div>
              </div>
              {searchResults.length === 0 ? (
                <div className="py-10 text-center text-xs text-slate-400">
                  No matching authorized records found.
                </div>
              ) : (
                <div className="divide-y divide-slate-100">
                  {searchResults.map((r) => (
                    <div key={`${r.record_type}:${r.id}`} className="flex items-center justify-between px-4 py-3 text-xs">
                      <div className="min-w-0 pr-4">
                        <div className="flex items-center gap-2">
                          <span
                            className="rounded px-1.5 py-0.5 font-mono text-[10px] font-bold uppercase text-white"
                            style={{ backgroundColor: NODE_COLORS[r.record_type] || '#334155' }}
                          >
                            {r.record_type.replace('_', ' ')}
                          </span>
                          <button
                            type="button"
                            onClick={() => navigateToRecord(r.record_type, r.id, r.code, r.metadata)}
                            className="truncate font-semibold text-blue-700 hover:underline"
                          >
                            {r.code ? `${r.code} · ` : ''}{r.title}
                          </button>
                          {r.status && (
                            <span className="rounded border border-slate-200 bg-slate-50 px-1.5 py-0.5 text-[10px] capitalize text-slate-600">
                              {r.status}
                            </span>
                          )}
                        </div>
                        {r.summary && <div className="mt-1 line-clamp-2 text-[11px] text-slate-500">{r.summary}</div>}
                      </div>
                      <button
                        type="button"
                        onClick={() => loadProvenance(r.record_type, r.code || r.id)}
                        className="flex shrink-0 items-center gap-1 rounded-md border border-slate-200 px-2.5 py-1 text-[11px] font-medium text-slate-600 hover:bg-slate-50 hover:text-blue-700"
                      >
                        <Network className="h-3.5 w-3.5" /> Provenance
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}

        {tab === 'provenance' && (
          <div className="mx-auto max-w-5xl space-y-4">
            <div className="flex flex-wrap items-center gap-2 rounded-lg border border-slate-200 bg-white p-4">
              <select
                value={provType}
                onChange={(e) => setProvType(e.target.value)}
                className="rounded-md border border-slate-300 bg-white px-2.5 py-2 text-xs"
              >
                <option value="registry_entity">Registry Entity</option>
                <option value="sequence">Sequence</option>
                <option value="sample">Sample</option>
                <option value="notebook_entry">Notebook Entry</option>
                <option value="protocol">Protocol</option>
                <option value="workflow_run">Workflow Run</option>
              </select>
              <input
                value={provId}
                onChange={(e) => setProvId(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && loadProvenance(provType, provId)}
                placeholder="Enter ID or code (e.g. PLS-00001, SMP-00001, NB-00001, WFR-00001)"
                className="min-w-[260px] flex-1 rounded-md border border-slate-300 px-3 py-2 text-xs"
              />
              <button
                type="button"
                onClick={() => loadProvenance(provType, provId)}
                disabled={provLoading || !provId.trim()}
                className="flex items-center gap-1.5 rounded-md bg-blue-700 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-800 disabled:opacity-60"
              >
                {provLoading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Network className="h-3.5 w-3.5" />}
                Explore Lineage
              </button>
            </div>

            {provGraph ? (
              <div className="space-y-4">
                {renderProvenanceSvg(provGraph)}
                <div className="rounded-lg border border-slate-200 bg-white p-4">
                  <div className="mb-2 text-xs font-bold uppercase tracking-wider text-slate-600">
                    Recorded Edges ({provGraph.edges.length}) · Nodes ({provGraph.nodes.length})
                  </div>
                  {provGraph.edges.length === 0 ? (
                    <div className="text-xs text-slate-400">
                      This record currently has no recorded outgoing or incoming provenance edges.
                    </div>
                  ) : (
                    <div className="divide-y divide-slate-100 text-xs">
                      {provGraph.edges.map((e) => {
                        const s = provGraph.nodes.find((n) => n.node_id === e.source_node_id);
                        const t = provGraph.nodes.find((n) => n.node_id === e.target_node_id);
                        return (
                          <div key={e.edge_id} className="flex items-center gap-2 py-1.5">
                            <span className="font-medium text-slate-800">{s?.label || e.source_node_id}</span>
                            <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] text-slate-600">
                              {e.label || e.relationship_type}
                            </span>
                            <span className="text-slate-400">→</span>
                            <span className="font-medium text-slate-800">{t?.label || e.target_node_id}</span>
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>
              </div>
            ) : (
              <div className="rounded-lg border border-dashed border-slate-300 bg-white py-12 text-center text-xs text-slate-500">
                Enter any authorized record ID or code above (or click the Provenance button on any search/activity item) to inspect its real recorded database lineage.
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
};
