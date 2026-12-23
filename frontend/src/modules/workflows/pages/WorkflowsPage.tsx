import React, { useCallback, useEffect, useState } from 'react';
import { GitMerge, Pause, Play, Plus, X, XCircle } from 'lucide-react';
import { useRegistryStore } from '../../../store/registryStore';
import { workflowApi } from '../services/workflowApi';
import { WorkflowGraph as GraphData, WorkflowRun, WorkflowTask, WorkflowTemplate } from '../types/workflow';
import { WorkflowGraph } from '../components/WorkflowGraph';
import { WorkflowTaskPanel } from '../components/WorkflowTaskPanel';
import { WorkflowBuilder } from '../components/WorkflowBuilder';

interface WorkflowsPageProps {
  initialRunCode?: string | null;
  onConsumeInitialRun?: () => void;
  onOpenRegistryEntity: (code: string) => void;
  onOpenSequenceRevision: (seqId: string, ver?: number | null) => void;
  onOpenNotebookEntry: (code: string) => void;
  onOpenSample: (code: string) => void;
}

const RUN_BADGE: Record<string, string> = {
  ready: 'bg-blue-50 text-blue-700 border-blue-200',
  in_progress: 'bg-indigo-50 text-indigo-700 border-indigo-200',
  paused: 'bg-amber-50 text-amber-700 border-amber-200',
  completed: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  failed: 'bg-red-50 text-red-700 border-red-200',
  cancelled: 'bg-slate-100 text-slate-600 border-slate-200',
  draft: 'bg-slate-100 text-slate-600 border-slate-200',
};

const WorkflowsWorkspace: React.FC<WorkflowsPageProps> = ({
  initialRunCode,
  onConsumeInitialRun,
  onOpenRegistryEntity,
  onOpenSequenceRevision,
  onOpenNotebookEntry,
  onOpenSample,
}) => {
  const { projects, loadBootstrap } = useRegistryStore();

  const [tab, setTab] = useState<'runs' | 'templates' | 'builder'>('runs');
  const [templates, setTemplates] = useState<WorkflowTemplate[]>([]);
  const [runs, setRuns] = useState<WorkflowRun[]>([]);
  const [activeRun, setActiveRun] = useState<WorkflowRun | null>(null);
  const [tasks, setTasks] = useState<WorkflowTask[]>([]);
  const [graph, setGraph] = useState<GraphData | null>(null);
  const [selectedTaskId, setSelectedTaskId] = useState<string | null>(null);

  const [runModal, setRunModal] = useState(false);
  const [runName, setRunName] = useState('');
  const [runTplId, setRunTplId] = useState('');
  const [runProjId, setRunProjId] = useState('default_project');
  const [error, setError] = useState<string | null>(null);

  const loadList = useCallback(async () => {
    try {
      const [tpls, rns] = await Promise.all([workflowApi.listTemplates(), workflowApi.listRuns()]);
      setTemplates(tpls);
      setRuns(rns);
      setRunTplId((prev) => prev || tpls.find((t) => t.status !== 'archived')?.workflow_code || '');
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load workflows');
    }
  }, []);

  const openRun = useCallback(async (runCode: string) => {
    try {
      const [r, t, g] = await Promise.all([
        workflowApi.getRun(runCode),
        workflowApi.getRunTasks(runCode),
        workflowApi.getRunGraph(runCode),
      ]);
      setActiveRun(r);
      setTasks(t);
      setGraph(g);
      setSelectedTaskId((prev) => (prev && t.some((x) => x.id === prev) ? prev : t[0]?.id ?? null));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load run details');
    }
  }, []);

  useEffect(() => {
    loadBootstrap();
    loadList();
  }, [loadBootstrap, loadList]);

  useEffect(() => {
    if (projects.length > 0 && !projects.some((p) => p.id === runProjId)) setRunProjId(projects[0].id);
  }, [projects, runProjId]);

  useEffect(() => {
    if (initialRunCode) {
      setTab('runs');
      openRun(initialRunCode);
      onConsumeInitialRun?.();
    }
  }, [initialRunCode, openRun, onConsumeInitialRun]);

  const handleCreateRun = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    const activeTemplateId =
      runTplId || templates.find((t) => t.status !== 'archived')?.workflow_code || '';
    if (!activeTemplateId) {
      setError('No active workflow template is available. Create or wait for templates to load.');
      return;
    }
    try {
      const created = await workflowApi.createRun({
        project_id: runProjId,
        workflow_template_id: activeTemplateId,
        name: runName.trim(),
        auto_start: true,
      });
      setRunModal(false);
      setRunName('');
      await loadList();
      await openRun(created.run_code);
      setTab('runs');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to launch run');
    }
  };

  const handleRunAction = async (action: 'start' | 'pause' | 'resume' | 'complete' | 'cancel') => {
    if (!activeRun) return;
    setError(null);
    try {
      const body = action === 'cancel' ? { reason: window.prompt('Cancellation reason:') || 'Cancelled' } : undefined;
      await workflowApi.runAction(activeRun.run_code, action, body);
      await loadList();
      await openRun(activeRun.run_code);
    } catch (err) {
      setError(err instanceof Error ? err.message : `Failed to ${action} run`);
    }
  };

  const selectedTask = tasks.find((t) => t.id === selectedTaskId) ?? null;

  return (
    <div className="flex h-full w-full min-w-0 flex-col overflow-hidden bg-[var(--sx-canvas)]">
      {/* Header */}
      <div className="sx-header">
        <div className="flex min-w-0 items-center gap-3">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-blue-200 bg-blue-50 text-blue-700">
            <GitMerge className="h-4.5 w-4.5" />
          </div>
          <div className="min-w-0">
            <h1 className="text-base font-bold tracking-tight text-slate-900">Research Workflows</h1>
            <p className="truncate text-xs text-slate-500">
              DAG-orchestrated runs connected to Primer3, Bio.Restriction, PCR, pydna, Registry, ELN &amp; Inventory
            </p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex rounded-lg border border-slate-200 bg-slate-100 p-0.5 text-xs">
            {(['runs', 'templates', 'builder'] as const).map((t) => (
              <button
                key={t}
                type="button"
                onClick={() => { setTab(t); if (t !== 'runs') setActiveRun(null); }}
                className={`rounded-md px-3 py-1 font-semibold capitalize transition-all ${
                  tab === t ? 'bg-white text-blue-700 shadow-xs' : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                {t}
              </button>
            ))}
          </div>
          <button type="button" onClick={() => setRunModal(true)} className="sx-btn-primary">
            <Plus className="h-3.5 w-3.5" /> Launch Run
          </button>
        </div>
      </div>

      {error && (
        <div role="alert" className="mx-4 mt-3 flex items-center justify-between gap-2 rounded-xl border border-red-200 bg-red-50 px-3.5 py-2 text-xs text-red-700 sm:mx-6">
          <span>{error}</span>
          <button type="button" onClick={() => setError(null)} className="font-semibold underline">Dismiss</button>
        </div>
      )}

      {/* Active Run Detail View */}
      {tab === 'runs' && activeRun && (
        <div className="flex min-h-0 flex-1 flex-col overflow-hidden lg:flex-row">
          <div className="flex min-w-0 flex-1 flex-col overflow-y-auto p-5 space-y-4 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 bg-white p-4">
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <span className="font-mono font-bold text-blue-700">{activeRun.run_code}</span>
                  <span className={`rounded border px-2 py-0.5 text-[10px] font-bold uppercase ${RUN_BADGE[activeRun.status] || ''}`}>
                    {activeRun.status.replace('_', ' ')}
                  </span>
                  <span className="font-mono text-[10px] text-slate-400">template v{activeRun.workflow_template_version}</span>
                </div>
                <h2 className="text-base font-bold text-slate-900">{activeRun.name}</h2>
              </div>
              <div className="flex items-center gap-1.5">
                {activeRun.status === 'in_progress' && (
                  <button type="button" onClick={() => handleRunAction('pause')} className="inline-flex items-center gap-1 rounded border border-amber-300 bg-amber-50 px-2.5 py-1 font-semibold text-amber-800">
                    <Pause className="h-3.5 w-3.5" /> Pause
                  </button>
                )}
                {activeRun.status === 'paused' && (
                  <button type="button" onClick={() => handleRunAction('resume')} className="inline-flex items-center gap-1 rounded bg-blue-700 px-2.5 py-1 font-semibold text-white">
                    <Play className="h-3.5 w-3.5" /> Resume
                  </button>
                )}
                {activeRun.status !== 'completed' && activeRun.status !== 'cancelled' && (
                  <>
                    <button type="button" onClick={() => handleRunAction('complete')} className="rounded bg-emerald-600 px-2.5 py-1 font-semibold text-white">Complete Run</button>
                    <button type="button" onClick={() => handleRunAction('cancel')} className="inline-flex items-center gap-1 rounded border border-red-200 px-2.5 py-1 font-semibold text-red-700">
                      <XCircle className="h-3.5 w-3.5" /> Cancel
                    </button>
                  </>
                )}
                <button type="button" onClick={() => setActiveRun(null)} aria-label="Close workflow run details" className="rounded p-1.5 text-slate-400 hover:bg-slate-100">
                  <X className="h-4 w-4" />
                </button>
              </div>
            </div>

            {activeRun.progress && (
              <div className="rounded-lg border border-slate-200 bg-white p-3 space-y-2">
                <div className="flex justify-between font-semibold">
                  <span>Progress ({activeRun.progress.completed_tasks}/{activeRun.progress.required_tasks} required tasks)</span>
                  <span className="font-mono text-blue-700">{activeRun.progress.progress_percent}%</span>
                </div>
                <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
                  <div className="h-full bg-blue-700 transition-all" style={{ width: `${activeRun.progress.progress_percent}%` }} />
                </div>
                <div className="flex flex-wrap gap-2 text-[10px] font-mono">
                  <span className="rounded bg-blue-50 px-1.5 py-0.5 text-blue-700">ready: {activeRun.progress.ready_tasks}</span>
                  <span className="rounded bg-indigo-50 px-1.5 py-0.5 text-indigo-700">in_progress: {activeRun.progress.in_progress_tasks}</span>
                  <span className="rounded bg-emerald-50 px-1.5 py-0.5 text-emerald-700">completed: {activeRun.progress.completed_tasks}</span>
                  <span className="rounded bg-amber-50 px-1.5 py-0.5 text-amber-800">skipped: {activeRun.progress.skipped_tasks}</span>
                  <span className="rounded bg-red-50 px-1.5 py-0.5 text-red-700">blocked: {activeRun.progress.blocked_tasks}</span>
                  <span className="rounded bg-red-100 px-1.5 py-0.5 font-bold text-red-800">failed: {activeRun.progress.failed_tasks}</span>
                </div>
              </div>
            )}

            {graph && <WorkflowGraph graph={graph} selectedTaskId={selectedTaskId} onSelectTask={(id) => setSelectedTaskId(id)} />}

            <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
              <div className="divide-y divide-slate-100">
                {tasks.map((t) => (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() => setSelectedTaskId(t.id)}
                    className={`flex w-full items-center justify-between px-4 py-2.5 text-left ${selectedTaskId === t.id ? 'bg-blue-50/70' : 'hover:bg-slate-50'}`}
                  >
                    <div>
                      <span className="font-mono text-[10.5px] font-bold text-slate-500">{t.task_code}</span>
                      <span className="ml-2 font-semibold text-slate-900">{t.name}</span>
                      {!t.required && <span className="ml-1.5 rounded bg-slate-100 px-1 py-0.5 text-[9px] text-slate-500">OPTIONAL</span>}
                    </div>
                    <span className="font-mono text-[10px] font-bold uppercase text-slate-600">{t.status.replace('_', ' ')}</span>
                  </button>
                ))}
              </div>
            </div>
          </div>

          {selectedTask && (
            <div className="h-[55vh] w-full shrink-0 overflow-hidden border-t border-slate-200 bg-white lg:h-full lg:w-[410px] lg:border-l lg:border-t-0">
              <WorkflowTaskPanel
                projectId={activeRun.project_id}
                task={selectedTask}
                onChanged={async () => { await loadList(); await openRun(activeRun.run_code); }}
                onOpenRegistryEntity={onOpenRegistryEntity}
                onOpenSequenceRevision={onOpenSequenceRevision}
                onOpenNotebookEntry={onOpenNotebookEntry}
                onOpenSample={onOpenSample}
              />
            </div>
          )}
        </div>
      )}

      {/* Runs List */}
      {tab === 'runs' && !activeRun && (
        <div className="flex-1 overflow-auto p-4 sm:p-6">
          <div className="sx-card overflow-hidden">
            <div className="sx-table-wrap">
            <table className="w-full min-w-[600px] border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50 text-[10px] font-bold uppercase tracking-wider text-slate-500">
                  <th className="whitespace-nowrap px-4 py-2.5">Run Code</th>
                  <th className="px-4 py-2.5">Name</th>
                  <th className="whitespace-nowrap px-4 py-2.5">Template Ver</th>
                  <th className="whitespace-nowrap px-4 py-2.5">Status</th>
                  <th className="whitespace-nowrap px-4 py-2.5 text-right">Progress</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {runs.length === 0 ? (
                  <tr><td colSpan={5} className="px-4 py-12 text-center text-slate-500">No workflow runs yet. Click <strong>Launch Run</strong> to execute a scientific workflow.</td></tr>
                ) : (
                  runs.map((r) => (
                    <tr key={r.id} onClick={() => openRun(r.run_code)} className="cursor-pointer hover:bg-slate-50">
                      <td className="whitespace-nowrap px-4 py-3 font-mono font-bold text-blue-700">{r.run_code}</td>
                      <td className="min-w-[200px] px-4 py-3 font-semibold text-slate-900">{r.name}</td>
                      <td className="whitespace-nowrap px-4 py-3 font-mono text-slate-500">v{r.workflow_template_version}</td>
                      <td className="whitespace-nowrap px-4 py-3"><span className={`inline-block whitespace-nowrap rounded border px-2 py-0.5 text-[10px] font-bold uppercase ${RUN_BADGE[r.status] || ''}`}>{r.status.replace('_', ' ')}</span></td>
                      <td className="whitespace-nowrap px-4 py-3 text-right font-mono font-semibold text-slate-700">{r.progress?.progress_percent ?? 0}%</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
            </div>
          </div>
        </div>
      )}

      {/* Templates List */}
      {tab === 'templates' && (
        <div className="flex-1 overflow-auto p-6">
          <div className="mx-auto grid max-w-5xl gap-3 sm:grid-cols-2">
            {templates.map((t) => (
              <div key={t.id} className="rounded-lg border border-slate-200 bg-white p-4 text-xs space-y-2">
                <div className="flex items-center justify-between">
                  <span className="font-mono font-bold text-blue-700">{t.workflow_code} · v{t.version_number}</span>
                  <span className="rounded bg-slate-100 px-2 py-0.5 text-[10px] font-semibold uppercase text-slate-600">{t.status}</span>
                </div>
                <h3 className="text-sm font-bold text-slate-900">{t.name}</h3>
                {t.description && <p className="text-slate-600">{t.description}</p>}
                <div className="flex items-center justify-between pt-2 border-t border-slate-100">
                  <span className="text-slate-500">{t.definition?.tasks?.length ?? 0} steps · {t.category}</span>
                  <button
                    type="button"
                    onClick={() => { setRunTplId(t.workflow_code); setRunName(`${t.name} Run`); setRunModal(true); }}
                    className="rounded bg-blue-700 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-blue-800"
                  >
                    Launch Run
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Builder Tab */}
      {tab === 'builder' && (
        <div className="flex-1 overflow-auto p-6">
          <WorkflowBuilder
            projectId={runProjId}
            onCreated={async () => { await loadList(); setTab('templates'); }}
          />
        </div>
      )}

      {/* Launch Run Modal */}
      {runModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/35 p-4">
          <form onSubmit={handleCreateRun} className="w-full max-w-md space-y-3 rounded-xl border border-slate-200 bg-white p-5 text-xs shadow-xl">
            <h3 className="text-sm font-bold text-slate-900">Launch Workflow Run</h3>
            <input required value={runName} onChange={(e) => setRunName(e.target.value)} placeholder="Run name (e.g. pUC19 Construct Check)" className="w-full rounded border border-slate-300 px-2.5 py-2" />
            <select value={runTplId} onChange={(e) => setRunTplId(e.target.value)} className="w-full rounded border border-slate-300 bg-white px-2.5 py-2">
              {templates.filter((t) => t.status !== 'archived').map((t) => (
                <option key={t.id} value={t.workflow_code}>{t.workflow_code} — {t.name} (v{t.version_number})</option>
              ))}
            </select>
            <select value={runProjId} onChange={(e) => setRunProjId(e.target.value)} className="w-full rounded border border-slate-300 bg-white px-2.5 py-2">
              {projects.map((p) => (
                <option key={p.id} value={p.id}>{p.name}</option>
              ))}
            </select>
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setRunModal(false)} className="rounded border border-slate-300 px-3 py-1.5 font-semibold">Cancel</button>
              <button
                type="submit"
                disabled={templates.filter((t) => t.status !== 'archived').length === 0}
                className="rounded bg-blue-700 px-4 py-1.5 font-semibold text-white hover:bg-blue-800 disabled:opacity-50"
              >
                Start Run
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};

export const WorkflowsPage: React.FC<WorkflowsPageProps> = (props) => (
  <WorkflowsWorkspace {...props} />
);
