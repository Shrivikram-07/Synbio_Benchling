import React, { useState } from 'react';
import { CheckCircle2, Plus, Trash2 } from 'lucide-react';
import { TASK_TYPE_LABELS, TaskType, WorkflowCategory, WorkflowTaskDef } from '../types/workflow';
import { workflowApi } from '../services/workflowApi';

interface WorkflowBuilderProps {
  projectId: string;
  onCreated: () => Promise<void>;
}

export const WorkflowBuilder: React.FC<WorkflowBuilderProps> = ({ projectId, onCreated }) => {
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [category, setCategory] = useState<WorkflowCategory>('cloning');
  const [tasks, setTasks] = useState<WorkflowTaskDef[]>([
    { key: 'design', name: 'Sequence Design', type: 'sequence_design', required: true, dependencies: [] },
    { key: 'primers', name: 'Primer Design', type: 'primer_design', required: true, dependencies: ['design'] },
  ]);
  const [validationMsg, setValidationMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  const addTask = () => {
    const idx = tasks.length + 1;
    setTasks((prev) => [
      ...prev,
      { key: `step_${idx}`, name: `Step ${idx}`, type: 'manual', required: true, dependencies: [] },
    ]);
  };

  const updateTask = (i: number, patch: Partial<WorkflowTaskDef>) => {
    setTasks((prev) => prev.map((t, idx) => (idx === i ? { ...t, ...patch } : t)));
  };

  const removeTask = (i: number) => {
    const removedKey = tasks[i].key;
    setTasks((prev) =>
      prev
        .filter((_, idx) => idx !== i)
        .map((t) => ({ ...t, dependencies: t.dependencies.filter((d) => d !== removedKey) }))
    );
  };

  const handleValidate = async () => {
    setValidationMsg(null);
    try {
      const res = await workflowApi.validateDefinition({ name: name || 'Draft', version: 1, tasks });
      setValidationMsg(
        res.valid
          ? { ok: true, text: `Valid DAG · Order: ${res.execution_order.join(' → ')}` }
          : { ok: false, text: res.errors.join(' | ') }
      );
    } catch (e) {
      setValidationMsg({ ok: false, text: e instanceof Error ? e.message : 'Validation failed' });
    }
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim() || tasks.length === 0) return;
    setBusy(true);
    setValidationMsg(null);
    try {
      await workflowApi.createTemplate({
        name: name.trim(),
        description: description.trim() || undefined,
        category,
        project_id: projectId || null,
        definition: { name: name.trim(), version: 1, tasks },
      });
      setName('');
      setDescription('');
      setValidationMsg({ ok: true, text: 'Template saved.' });
      await onCreated();
    } catch (err) {
      setValidationMsg({ ok: false, text: err instanceof Error ? err.message : 'Save failed' });
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={handleSave} className="mx-auto max-w-3xl space-y-4 rounded-xl border border-slate-200 bg-white p-5 text-xs">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-bold text-slate-900">Workflow Template Builder</h2>
        <button type="button" onClick={handleValidate} className="inline-flex items-center gap-1 rounded border border-blue-200 bg-blue-50 px-2.5 py-1 font-semibold text-blue-700 hover:bg-blue-100">
          <CheckCircle2 className="h-3.5 w-3.5" /> Validate DAG
        </button>
      </div>

      {validationMsg && (
        <div className={`rounded border px-3 py-2 ${validationMsg.ok ? 'border-emerald-200 bg-emerald-50 text-emerald-700' : 'border-red-200 bg-red-50 text-red-700'}`}>
          {validationMsg.text}
        </div>
      )}

      <div className="grid grid-cols-3 gap-3">
        <input required value={name} onChange={(e) => setName(e.target.value)} placeholder="Template name *" className="col-span-2 rounded border border-slate-300 px-2.5 py-1.5" />
        <select value={category} onChange={(e) => setCategory(e.target.value as WorkflowCategory)} className="rounded border border-slate-300 bg-white px-2 py-1.5">
          {(['plasmid_construction', 'cloning', 'PCR', 'primer_validation', 'restriction_analysis', 'sequence_validation', 'sample_preparation', 'experiment', 'custom'] as const).map((c) => (
            <option key={c} value={c}>{c}</option>
          ))}
        </select>
      </div>
      <textarea rows={2} value={description} onChange={(e) => setDescription(e.target.value)} placeholder="Description (optional)" className="w-full rounded border border-slate-300 px-2.5 py-1.5" />

      <div className="space-y-2">
        <div className="flex items-center justify-between">
          <span className="text-[11px] font-bold uppercase tracking-wider text-slate-500">Tasks ({tasks.length})</span>
          <button type="button" onClick={addTask} className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2 py-1 text-[11px] font-semibold text-slate-700 hover:bg-slate-50">
            <Plus className="h-3 w-3" /> Add Task
          </button>
        </div>

        {tasks.map((t, i) => (
          <div key={i} className="grid grid-cols-12 items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 p-2.5">
            <input value={t.key} onChange={(e) => updateTask(i, { key: e.target.value })} placeholder="key" className="col-span-2 rounded border border-slate-300 bg-white px-2 py-1 font-mono text-[11px]" />
            <input value={t.name} onChange={(e) => updateTask(i, { name: e.target.value })} placeholder="Task name" className="col-span-3 rounded border border-slate-300 bg-white px-2 py-1 text-[11px]" />
            <select value={t.type} onChange={(e) => updateTask(i, { type: e.target.value as TaskType })} className="col-span-2 rounded border border-slate-300 bg-white px-1.5 py-1 text-[11px]">
              {Object.entries(TASK_TYPE_LABELS).map(([k, v]) => (
                <option key={k} value={k}>{v}</option>
              ))}
            </select>
            <input
              value={t.dependencies.join(',')}
              onChange={(e) =>
                updateTask(i, {
                  dependencies: e.target.value.split(',').map((d) => d.trim()).filter(Boolean),
                })
              }
              placeholder="deps: k1,k2"
              className="col-span-3 rounded border border-slate-300 bg-white px-2 py-1 font-mono text-[11px]"
            />
            <label className="col-span-1 flex items-center justify-center gap-1 text-[10px] text-slate-600">
              <input type="checkbox" checked={t.required} onChange={(e) => updateTask(i, { required: e.target.checked })} />
              Req
            </label>
            <button type="button" onClick={() => removeTask(i)} className="col-span-1 flex justify-center rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600">
              <Trash2 className="h-3.5 w-3.5" />
            </button>
          </div>
        ))}
      </div>

      <div className="flex justify-end">
        <button type="submit" disabled={busy} className="rounded bg-blue-700 px-4 py-1.5 font-semibold text-white hover:bg-blue-800 disabled:opacity-60">
          Save Template
        </button>
      </div>
    </form>
  );
};
