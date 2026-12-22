import React, { useEffect, useState } from 'react';
import {
  AlertCircle,
  BookOpen,
  Boxes,
  CheckCircle2,
  Database,
  Dna,
  FastForward,
  GitCompare,
  History,
  Loader2,
  Play,
  Plus,
  RotateCcw,
  Trash2,
  XCircle,
} from 'lucide-react';
import { TASK_TYPE_LABELS, WorkflowTask, WorkflowTaskEvent } from '../types/workflow';
import { workflowApi } from '../services/workflowApi';
import { dnaApi } from '../../../services/api';
import { registryApi } from '../../../services/registryApi';
import { notebookApi } from '../../notebook/services/notebookApi';
import { inventoryApi } from '../../inventory/services/inventoryApi';
import { PlasmidSummary } from '../../../types/dna';
import { EntityType } from '../../../types/registry';
import { SampleType } from '../../inventory/types/inventory';

interface WorkflowTaskPanelProps {
  projectId: string;
  task: WorkflowTask;
  onChanged: () => Promise<void>;
  onOpenRegistryEntity: (code: string) => void;
  onOpenSequenceRevision: (seqId: string, ver?: number | null) => void;
  onOpenNotebookEntry: (code: string) => void;
  onOpenSample: (code: string) => void;
}

interface FragmentDraft {
  name: string;
  mode: 'sequence_id' | 'raw';
  sequence_id: string;
  sequence_revision_number: string;
  sequence: string;
  topology: 'linear' | 'circular';
}

const DNA_REGEX = /^[ATGCRYSWKMBDHVN\s]+$/i;

export const WorkflowTaskPanel: React.FC<WorkflowTaskPanelProps> = ({
  projectId,
  task,
  onChanged,
  onOpenRegistryEntity,
  onOpenSequenceRevision,
  onOpenNotebookEntry,
  onOpenSample,
}) => {
  const [notes, setNotes] = useState('');
  const [linkCode, setLinkCode] = useState('');
  const [events, setEvents] = useState<WorkflowTaskEvent[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // Accessible sequences & versions for dynamic selectors
  const [sequences, setSequences] = useState<PlasmidSummary[]>([]);
  const [seqId, setSeqId] = useState('');
  const [versions, setVersions] = useState<Array<{ version_number: number; length: number }>>([]);
  const [revNum, setRevNum] = useState<string>('');
  const [autoComplete, setAutoComplete] = useState(true);

  // Primer design parameters
  const [targetStart, setTargetStart] = useState('');
  const [targetEnd, setTargetEnd] = useState('');
  const [prodMin, setProdMin] = useState('150');
  const [prodMax, setProdMax] = useState('500');
  const [numReturn, setNumReturn] = useState('3');

  // Restriction parameters
  const [catalogScope, setCatalogScope] = useState<'popular' | 'commercial' | 'all'>('popular');
  const [customEnzymes, setCustomEnzymes] = useState('');

  // PCR parameters
  const [fwdPrimer, setFwdPrimer] = useState('');
  const [revPrimer, setRevPrimer] = useState('');
  const [fwdName, setFwdName] = useState('Forward');
  const [revName, setRevName] = useState('Reverse');

  // Assembly parameters
  const [asmMethod, setAsmMethod] = useState<'gibson' | 'golden_gate' | 'restriction' | 'ligation'>('gibson');
  const [asmEnzymes, setAsmEnzymes] = useState('BsaI');
  const [minOverlap, setMinOverlap] = useState('20');
  const [circularOnly, setCircularOnly] = useState(true);
  const [fragments, setFragments] = useState<FragmentDraft[]>([
    { name: 'Fragment_1', mode: 'raw', sequence_id: '', sequence_revision_number: '', sequence: '', topology: 'linear' },
    { name: 'Fragment_2', mode: 'raw', sequence_id: '', sequence_revision_number: '', sequence: '', topology: 'linear' },
  ]);

  // Sequence validation compare parameters
  const [valFromVer, setValFromVer] = useState('1');
  const [valToVer, setValToVer] = useState('1');

  // Quick Registry registration
  const [regName, setRegName] = useState('');
  const [regType, setRegType] = useState<EntityType>('recombinant_construct');

  // Quick ELN entry creation
  const [elnTitle, setElnTitle] = useState('');
  const [elnSummary, setElnSummary] = useState('');
  const [elnEntityCode, setElnEntityCode] = useState('');

  // Quick Inventory Sample creation
  const [smpName, setSmpName] = useState('');
  const [smpType, setSmpType] = useState<SampleType>('plasmid');
  const [smpQty, setSmpQty] = useState('100');
  const [smpUnit, setSmpUnit] = useState('uL');
  const [smpEntityCode, setSmpEntityCode] = useState('');

  useEffect(() => {
    setError(null);
    setSuccess(null);
    workflowApi.getTaskHistory(task.id).then(setEvents).catch(() => setEvents([]));
  }, [task.id, task.lock_version]);

  useEffect(() => {
    dnaApi
      .listPlasmidSummaries({ limit: 100 })
      .then((res) => {
        setSequences(res.items);
        if (!seqId && res.items.length > 0) setSeqId(res.items[0].id);
      })
      .catch(() => setSequences([]));
  }, [seqId]);

  useEffect(() => {
    if (!seqId) {
      setVersions([]);
      setRevNum('');
      return;
    }
    dnaApi
      .listSequenceVersions(seqId)
      .then((rows) => {
        setVersions(rows);
        if (rows.length > 0) {
          setRevNum(String(rows[0].version_number));
          setValToVer(String(rows[0].version_number));
          setValFromVer(String(rows.length > 1 ? rows[1].version_number : rows[0].version_number));
        } else {
          setRevNum('');
        }
      })
      .catch(() => {
        setVersions([]);
        setRevNum('');
      });
  }, [seqId]);

  const act = async (fn: () => Promise<unknown>, okMsg?: string) => {
    setBusy(true);
    setError(null);
    setSuccess(null);
    try {
      await fn();
      await onChanged();
      if (okMsg) setSuccess(okMsg);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Action failed');
    } finally {
      setBusy(false);
    }
  };

  const handleQuickLink = async (e: React.FormEvent) => {
    e.preventDefault();
    const code = linkCode.trim().toUpperCase();
    if (!code) return;
    const payload: Record<string, unknown> = { relationship_type: 'evidence' };
    if (code.startsWith('SMP-')) payload.sample_id = code;
    else if (code.startsWith('NB-')) payload.notebook_entry_id = code;
    else if (code.startsWith('PRTC-')) payload.protocol_id = code;
    else payload.registry_entity_id = code;
    await act(async () => {
      await workflowApi.addTaskLink(task.id, payload);
      setLinkCode('');
    }, `Linked ${code}`);
  };

  const isExecutable = task.status === 'ready' || task.status === 'in_progress';
  const parsedRev = revNum ? Number(revNum) : undefined;

  const handleRunPrimerDesign = () => {
    if (!seqId) return setError('Select a sequence before running Primer3 design.');
    const minP = Number(prodMin);
    const maxP = Number(prodMax);
    if (Number.isNaN(minP) || minP < 40) return setError('Product min size must be ≥ 40 bp.');
    if (maxP && maxP < minP) return setError('Product max size must be ≥ product min size.');
    const payload: Record<string, unknown> = {
      sequence_id: seqId,
      sequence_revision_number: parsedRev,
      product_size_min: minP,
      product_size_max: maxP || undefined,
      num_return: Math.max(1, Math.min(20, Number(numReturn) || 3)),
      auto_complete: autoComplete,
    };
    if (targetStart) payload.target_start = Number(targetStart);
    if (targetEnd) payload.target_end = Number(targetEnd);
    act(
      () => workflowApi.executeTaskEngine(task.id, 'primer-design', payload),
      `Primer3 design executed on ${seqId}${parsedRev ? ` v${parsedRev}` : ''}`
    );
  };

  const handleRunRestriction = () => {
    if (!seqId) return setError('Select a sequence before running Bio.Restriction.');
    const enzymes = customEnzymes
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean);
    const payload: Record<string, unknown> = {
      sequence_id: seqId,
      sequence_revision_number: parsedRev,
      catalog_scope: catalogScope,
      selected_enzymes: enzymes.length > 0 ? enzymes : undefined,
      auto_complete: autoComplete,
    };
    act(
      () => workflowApi.executeTaskEngine(task.id, 'restriction-analysis', payload),
      `Restriction analysis executed on ${seqId}${parsedRev ? ` v${parsedRev}` : ''}`
    );
  };

  const handleRunPcr = () => {
    if (!seqId) return setError('Select a template sequence.');
    const f = fwdPrimer.replace(/\s+/g, '').toUpperCase();
    const r = revPrimer.replace(/\s+/g, '').toUpperCase();
    if (f.length < 10 || !DNA_REGEX.test(f)) return setError('Forward primer must be ≥10 valid DNA bases.');
    if (r.length < 10 || !DNA_REGEX.test(r)) return setError('Reverse primer must be ≥10 valid DNA bases.');
    act(
      () =>
        workflowApi.executeTaskEngine(task.id, 'pcr', {
          sequence_id: seqId,
          sequence_revision_number: parsedRev,
          forward_primer: f,
          reverse_primer: r,
          forward_name: fwdName.trim() || 'Forward',
          reverse_name: revName.trim() || 'Reverse',
          auto_complete: autoComplete,
        }),
      `In-silico PCR executed on ${seqId}${parsedRev ? ` v${parsedRev}` : ''}`
    );
  };

  const handleRunAssembly = () => {
    if (fragments.length < 2) return setError('Assembly requires at least 2 fragments.');
    const built: Array<Record<string, unknown>> = [];
    for (const f of fragments) {
      if (!f.name.trim()) return setError('Every fragment must have a name.');
      if (f.mode === 'sequence_id') {
        if (!f.sequence_id) return setError(`Select a sequence for fragment "${f.name}".`);
        built.push({
          name: f.name.trim(),
          sequence_id: f.sequence_id,
          sequence_revision_number: f.sequence_revision_number ? Number(f.sequence_revision_number) : undefined,
          topology: f.topology,
        });
      } else {
        const clean = f.sequence.replace(/\s+/g, '').toUpperCase();
        if (clean.length < 10 || !DNA_REGEX.test(clean)) {
          return setError(`Fragment "${f.name}" requires ≥10 valid DNA bases.`);
        }
        built.push({ name: f.name.trim(), sequence: clean, topology: f.topology });
      }
    }
    const enzList = asmEnzymes
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean);
    if (asmMethod === 'restriction' && enzList.length === 0) {
      return setError('Restriction cloning requires at least one enzyme (e.g. EcoRI, BamHI).');
    }
    act(
      () =>
        workflowApi.executeTaskEngine(task.id, 'assembly', {
          method: asmMethod,
          fragments: built,
          enzymes: asmMethod === 'restriction' || asmMethod === 'golden_gate' ? enzList : undefined,
          min_overlap: Math.max(10, Math.min(100, Number(minOverlap) || 20)),
          circular_only: circularOnly,
          auto_complete: autoComplete,
        }),
      `Executed ${asmMethod} assembly via pydna.assembly2`
    );
  };

  const handleRunValidation = () => {
    if (!seqId) return setError('Select a sequence to validate.');
    const fv = Number(valFromVer);
    const tv = Number(valToVer);
    if (!fv || !tv) return setError('Select both source and target revisions.');
    act(async () => {
      const cmp = await dnaApi.compareSequenceVersions(seqId, fv, tv);
      await workflowApi.addTaskLink(task.id, {
        sequence_id: seqId,
        sequence_revision_number: tv,
        relationship_type: 'validated',
        notes: `Compared v${fv} vs v${tv} (${cmp.similarity_percent}% similar, ${cmp.hunk_count} diffs)`,
      });
      if (autoComplete) {
        await workflowApi.taskAction(task.id, 'complete', {
          expected_lock_version: task.lock_version,
          output_data: cmp,
          completion_notes: `Validated ${seqId} v${fv}→v${tv}: ${cmp.identical ? 'identical' : `${cmp.hunk_count} difference(s)`}`,
        });
      }
    }, 'Sequence revision validation recorded');
  };

  const handleRegisterOutput = () => {
    if (!regName.trim()) return setError('Enter a name for the new Registry entity.');
    act(async () => {
      const ent = await registryApi.createEntity({
        name: regName.trim(),
        entity_type: regType,
        project_id: projectId,
        sequence_id: seqId || null,
        status: 'registered',
      });
      await workflowApi.addTaskLink(task.id, {
        registry_entity_id: ent.registry_id,
        sequence_id: ent.sequence_id || undefined,
        sequence_revision_number: ent.sequence_version_number || undefined,
        relationship_type: 'output',
        notes: 'Registered via workflow task',
      });
      setRegName('');
      if (autoComplete) {
        await workflowApi.taskAction(task.id, 'complete', {
          expected_lock_version: task.lock_version,
          output_data: { registry_id: ent.registry_id, name: ent.name, entity_type: ent.entity_type },
          completion_notes: `Registered ${ent.registry_id} (${ent.name})`,
        });
      }
    }, 'Registered biological entity and linked to task');
  };

  const handleCreateElnEvidence = () => {
    if (!elnTitle.trim()) return setError('Enter a Notebook entry title.');
    act(async () => {
      const entry = await notebookApi.createEntry({
        project_id: projectId,
        title: elnTitle.trim(),
        entry_type: 'validation_record',
        summary: elnSummary.trim() || undefined,
        initial_entity_id: elnEntityCode.trim().toUpperCase() || undefined,
        initial_sequence_revision_number: parsedRev,
      });
      await workflowApi.addTaskLink(task.id, {
        notebook_entry_id: entry.entry_code,
        relationship_type: 'documentation',
        notes: 'Created from workflow task',
      });
      setElnTitle('');
      setElnSummary('');
      if (autoComplete) {
        await workflowApi.taskAction(task.id, 'complete', {
          expected_lock_version: task.lock_version,
          output_data: { entry_code: entry.entry_code, title: entry.title },
          completion_notes: `Documented evidence in ${entry.entry_code}`,
        });
      }
    }, 'Created ELN entry and linked as workflow evidence');
  };

  const handleCreateSampleAndLink = () => {
    if (!smpName.trim()) return setError('Enter a physical sample name.');
    const qty = Number(smpQty);
    if (Number.isNaN(qty) || qty < 0) return setError('Quantity must be a nonnegative number.');
    act(async () => {
      const smp = await inventoryApi.createSample({
        project_id: projectId,
        registry_entity_id: smpEntityCode.trim().toUpperCase() || undefined,
        sample_type: smpType,
        name: smpName.trim(),
        quantity: qty,
        quantity_unit: smpUnit.trim() || 'uL',
      });
      await workflowApi.addTaskLink(task.id, {
        sample_id: smp.sample_code,
        registry_entity_id: smp.registry_code || undefined,
        relationship_type: 'output',
        notes: 'Sample created from workflow task',
      });
      setSmpName('');
      if (autoComplete) {
        await workflowApi.taskAction(task.id, 'complete', {
          expected_lock_version: task.lock_version,
          output_data: { sample_code: smp.sample_code, quantity: smp.quantity, quantity_unit: smp.quantity_unit },
          completion_notes: `Created physical sample ${smp.sample_code}`,
        });
      }
    }, 'Created physical sample and linked to workflow');
  };

  const renderSeqRevisionSelector = () => (
    <div className="grid grid-cols-3 gap-1.5">
      <div className="col-span-2">
        <label className="mb-0.5 block text-[10px] font-semibold text-slate-600">Sequence</label>
        <select
          value={seqId}
          onChange={(e) => setSeqId(e.target.value)}
          className="w-full rounded border border-blue-200 bg-white px-2 py-1 font-mono text-[10.5px]"
        >
          <option value="">Select sequence…</option>
          {sequences.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name} ({s.length} bp)
            </option>
          ))}
        </select>
      </div>
      <div>
        <label className="mb-0.5 block text-[10px] font-semibold text-slate-600">Revision</label>
        <select
          value={revNum}
          onChange={(e) => setRevNum(e.target.value)}
          disabled={versions.length === 0}
          className="w-full rounded border border-blue-200 bg-white px-1.5 py-1 font-mono text-[10.5px] disabled:opacity-50"
        >
          {versions.length === 0 ? (
            <option value="">Latest</option>
          ) : (
            versions.map((v) => (
              <option key={v.version_number} value={String(v.version_number)}>
                v{v.version_number}
              </option>
            ))
          )}
        </select>
      </div>
    </div>
  );

  return (
    <div className="h-full overflow-y-auto border-l border-slate-200 bg-white p-4 space-y-4 text-xs">
      <div>
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] font-bold text-slate-700 border border-slate-200">
            {task.task_code}
          </span>
          <span className="rounded bg-blue-50 px-1.5 py-0.5 text-[10px] font-bold uppercase text-blue-700 border border-blue-200">
            {TASK_TYPE_LABELS[task.task_type]}
          </span>
          <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-bold uppercase text-slate-700">
            {task.status.replace('_', ' ')}
          </span>
        </div>
        <h3 className="mt-1.5 text-sm font-bold text-slate-900">{task.name}</h3>
        {task.description && <p className="mt-0.5 text-slate-500">{task.description}</p>}
        {task.predecessor_keys.length > 0 && (
          <div className="mt-1 text-[10px] text-slate-400">
            Depends on: <span className="font-mono">{task.predecessor_keys.join(', ')}</span>
          </div>
        )}
      </div>

      {error && (
        <div className="flex items-start gap-1.5 rounded border border-red-200 bg-red-50 px-3 py-2 text-red-700">
          <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
          <span>{error}</span>
        </div>
      )}
      {success && (
        <div className="rounded border border-emerald-200 bg-emerald-50 px-3 py-2 text-emerald-800">{success}</div>
      )}
      {task.failure_reason && (
        <div className="rounded border border-red-200 bg-red-50 px-3 py-2 text-red-800">
          <strong>Failure reason:</strong> {task.failure_reason}
        </div>
      )}

      {/* Lifecycle Controls */}
      <div className="space-y-2 rounded-lg border border-slate-200 bg-slate-50 p-3">
        <textarea
          rows={2}
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
          placeholder="Completion / failure notes (optional)…"
          className="w-full rounded border border-slate-300 bg-white px-2 py-1.5 text-[11px]"
        />
        <div className="flex flex-wrap gap-1.5">
          {task.status === 'ready' && (
            <button disabled={busy} type="button" onClick={() => act(() => workflowApi.taskAction(task.id, 'start', { expected_lock_version: task.lock_version, notes: notes || undefined }))} className="inline-flex items-center gap-1 rounded bg-blue-700 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-blue-800 disabled:opacity-60">
              <Play className="h-3 w-3" /> Start
            </button>
          )}
          {(task.status === 'ready' || task.status === 'in_progress') && (
            <button disabled={busy} type="button" onClick={() => act(() => workflowApi.taskAction(task.id, 'complete', { expected_lock_version: task.lock_version, completion_notes: notes || undefined }))} className="inline-flex items-center gap-1 rounded bg-emerald-600 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-emerald-700 disabled:opacity-60">
              <CheckCircle2 className="h-3 w-3" /> Complete
            </button>
          )}
          {!task.required && task.status !== 'completed' && task.status !== 'skipped' && (
            <button disabled={busy} type="button" onClick={() => act(() => workflowApi.taskAction(task.id, 'skip', { notes: notes || undefined }))} className="inline-flex items-center gap-1 rounded border border-amber-300 bg-amber-50 px-2.5 py-1 text-[11px] font-semibold text-amber-800">
              <FastForward className="h-3 w-3" /> Skip
            </button>
          )}
          {task.status !== 'completed' && task.status !== 'skipped' && task.status !== 'failed' && (
            <button disabled={busy} type="button" onClick={() => act(() => workflowApi.taskAction(task.id, 'fail', { reason: notes.trim() || 'Marked failed by researcher' }))} className="inline-flex items-center gap-1 rounded border border-red-200 bg-white px-2.5 py-1 text-[11px] font-semibold text-red-700 hover:bg-red-50">
              <XCircle className="h-3 w-3" /> Fail
            </button>
          )}
          {task.status === 'failed' && (
            <button disabled={busy} type="button" onClick={() => act(() => workflowApi.taskAction(task.id, 'retry', { notes: notes || undefined }))} className="inline-flex items-center gap-1 rounded border border-blue-200 bg-blue-50 px-2.5 py-1 text-[11px] font-semibold text-blue-700">
              <RotateCcw className="h-3 w-3" /> Retry Task
            </button>
          )}
        </div>
      </div>

      {/* Dynamic Scientific & Operational Execution Forms */}
      {isExecutable && (
        <div className="space-y-2.5 rounded-lg border border-blue-200 bg-blue-50/40 p-3">
          <div className="flex items-center justify-between">
            <span className="flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-wider text-blue-700">
              <Dna className="h-3.5 w-3.5" /> Task Execution Panel
            </span>
            <label className="flex items-center gap-1 text-[10px] text-slate-600">
              <input type="checkbox" checked={autoComplete} onChange={(e) => setAutoComplete(e.target.checked)} />
              Auto-complete
            </label>
          </div>

          {task.task_type === 'primer_design' && (
            <div className="space-y-2">
              {renderSeqRevisionSelector()}
              <div className="grid grid-cols-2 gap-1.5">
                <input value={targetStart} onChange={(e) => setTargetStart(e.target.value)} placeholder="Target start (opt)" className="rounded border border-blue-200 bg-white px-2 py-1 text-[11px]" />
                <input value={targetEnd} onChange={(e) => setTargetEnd(e.target.value)} placeholder="Target end (opt)" className="rounded border border-blue-200 bg-white px-2 py-1 text-[11px]" />
                <input value={prodMin} onChange={(e) => setProdMin(e.target.value)} placeholder="Min product bp" className="rounded border border-blue-200 bg-white px-2 py-1 text-[11px]" />
                <input value={prodMax} onChange={(e) => setProdMax(e.target.value)} placeholder="Max product bp" className="rounded border border-blue-200 bg-white px-2 py-1 text-[11px]" />
              </div>
              <input value={numReturn} onChange={(e) => setNumReturn(e.target.value)} placeholder="Number of pairs (1-20)" className="w-full rounded border border-blue-200 bg-white px-2 py-1 text-[11px]" />
              <button type="button" disabled={busy} onClick={handleRunPrimerDesign} className="flex w-full items-center justify-center gap-1.5 rounded bg-blue-700 py-1.5 text-[11px] font-semibold text-white hover:bg-blue-800 disabled:opacity-60">
                {busy && <Loader2 className="h-3 w-3 animate-spin" />} Run Primer3 Design
              </button>
            </div>
          )}

          {task.task_type === 'restriction_analysis' && (
            <div className="space-y-2">
              {renderSeqRevisionSelector()}
              <select value={catalogScope} onChange={(e) => setCatalogScope(e.target.value as 'popular' | 'commercial' | 'all')} className="w-full rounded border border-blue-200 bg-white px-2 py-1 text-[11px]">
                <option value="popular">Popular enzymes</option>
                <option value="commercial">Commercial enzymes</option>
                <option value="all">Full Biopython catalog</option>
              </select>
              <input value={customEnzymes} onChange={(e) => setCustomEnzymes(e.target.value)} placeholder="Optional enzymes (e.g. EcoRI, BamHI)" className="w-full rounded border border-blue-200 bg-white px-2 py-1 text-[11px]" />
              <button type="button" disabled={busy} onClick={handleRunRestriction} className="flex w-full items-center justify-center gap-1.5 rounded bg-blue-700 py-1.5 text-[11px] font-semibold text-white hover:bg-blue-800 disabled:opacity-60">
                {busy && <Loader2 className="h-3 w-3 animate-spin" />} Run Bio.Restriction
              </button>
            </div>
          )}

          {task.task_type === 'PCR' && (
            <div className="space-y-2">
              {renderSeqRevisionSelector()}
              <div className="grid grid-cols-3 gap-1">
                <input value={fwdName} onChange={(e) => setFwdName(e.target.value)} placeholder="Fwd name" className="rounded border border-blue-200 bg-white px-2 py-1 text-[10.5px]" />
                <input value={fwdPrimer} onChange={(e) => setFwdPrimer(e.target.value)} placeholder="Forward 5'→3' sequence" className="col-span-2 rounded border border-blue-200 bg-white px-2 py-1 font-mono text-[10.5px]" />
              </div>
              <div className="grid grid-cols-3 gap-1">
                <input value={revName} onChange={(e) => setRevName(e.target.value)} placeholder="Rev name" className="rounded border border-blue-200 bg-white px-2 py-1 text-[10.5px]" />
                <input value={revPrimer} onChange={(e) => setRevPrimer(e.target.value)} placeholder="Reverse 5'→3' sequence" className="col-span-2 rounded border border-blue-200 bg-white px-2 py-1 font-mono text-[10.5px]" />
              </div>
              <button type="button" disabled={busy} onClick={handleRunPcr} className="flex w-full items-center justify-center gap-1.5 rounded bg-blue-700 py-1.5 text-[11px] font-semibold text-white hover:bg-blue-800 disabled:opacity-60">
                {busy && <Loader2 className="h-3 w-3 animate-spin" />} Execute In-Silico PCR
              </button>
            </div>
          )}

          {task.task_type === 'assembly' && (
            <div className="space-y-2">
              <div className="grid grid-cols-2 gap-1.5">
                <select value={asmMethod} onChange={(e) => setAsmMethod(e.target.value as 'gibson' | 'golden_gate' | 'restriction' | 'ligation')} className="rounded border border-blue-200 bg-white px-2 py-1 text-[11px]">
                  <option value="gibson">Gibson Assembly</option>
                  <option value="golden_gate">Golden Gate</option>
                  <option value="restriction">Restriction Cloning</option>
                  <option value="ligation">Sticky/Blunt Ligation</option>
                </select>
                {asmMethod === 'gibson' ? (
                  <input value={minOverlap} onChange={(e) => setMinOverlap(e.target.value)} placeholder="Min overlap bp" className="rounded border border-blue-200 bg-white px-2 py-1 text-[11px]" />
                ) : (
                  <input value={asmEnzymes} onChange={(e) => setAsmEnzymes(e.target.value)} placeholder="Enzymes (BsaI)" className="rounded border border-blue-200 bg-white px-2 py-1 text-[11px]" />
                )}
              </div>
              <label className="flex items-center gap-1.5 text-[10.5px] text-slate-600">
                <input type="checkbox" checked={circularOnly} onChange={(e) => setCircularOnly(e.target.checked)} /> Circular products only
              </label>
              <div className="space-y-1.5">
                {fragments.map((frag, idx) => (
                  <div key={idx} className="rounded border border-blue-200/80 bg-white p-2 space-y-1">
                    <div className="flex items-center gap-1">
                      <input
                        value={frag.name}
                        onChange={(e) => setFragments((prev) => prev.map((f, i) => (i === idx ? { ...f, name: e.target.value } : f)))}
                        className="flex-1 rounded border border-slate-200 px-1.5 py-0.5 text-[10.5px] font-semibold"
                      />
                      <select
                        value={frag.mode}
                        onChange={(e) => setFragments((prev) => prev.map((f, i) => (i === idx ? { ...f, mode: e.target.value as 'sequence_id' | 'raw' } : f)))}
                        className="rounded border border-slate-200 px-1 py-0.5 text-[10px]"
                      >
                        <option value="raw">Raw DNA</option>
                        <option value="sequence_id">Saved Seq</option>
                      </select>
                      {fragments.length > 2 && (
                        <button type="button" onClick={() => setFragments((prev) => prev.filter((_, i) => i !== idx))} className="text-slate-400 hover:text-red-600">
                          <Trash2 className="h-3 w-3" />
                        </button>
                      )}
                    </div>
                    {frag.mode === 'sequence_id' ? (
                      <select
                        value={frag.sequence_id}
                        onChange={(e) => setFragments((prev) => prev.map((f, i) => (i === idx ? { ...f, sequence_id: e.target.value } : f)))}
                        className="w-full rounded border border-slate-200 px-1.5 py-0.5 font-mono text-[10px]"
                      >
                        <option value="">Select sequence…</option>
                        {sequences.map((s) => (
                          <option key={s.id} value={s.id}>{s.name} ({s.length} bp)</option>
                        ))}
                      </select>
                    ) : (
                      <textarea
                        rows={2}
                        value={frag.sequence}
                        onChange={(e) => setFragments((prev) => prev.map((f, i) => (i === idx ? { ...f, sequence: e.target.value } : f)))}
                        placeholder="Paste DNA fragment sequence (≥10 bp)"
                        className="w-full rounded border border-slate-200 px-1.5 py-0.5 font-mono text-[10px]"
                      />
                    )}
                  </div>
                ))}
                <button
                  type="button"
                  onClick={() => setFragments((prev) => [...prev, { name: `Fragment_${prev.length + 1}`, mode: 'raw', sequence_id: '', sequence_revision_number: '', sequence: '', topology: 'linear' }])}
                  className="w-full rounded border border-dashed border-blue-300 py-1 text-[10px] font-semibold text-blue-700 hover:bg-blue-50"
                >
                  + Add Fragment
                </button>
              </div>
              <button type="button" disabled={busy} onClick={handleRunAssembly} className="flex w-full items-center justify-center gap-1.5 rounded bg-blue-700 py-1.5 text-[11px] font-semibold text-white hover:bg-blue-800 disabled:opacity-60">
                {busy && <Loader2 className="h-3 w-3 animate-spin" />} Execute Assembly (pydna)
              </button>
            </div>
          )}

          {task.task_type === 'sequence_validation' && (
            <div className="space-y-2">
              {renderSeqRevisionSelector()}
              <div className="flex items-center gap-1.5">
                <GitCompare className="h-3.5 w-3.5 text-blue-700" />
                <select value={valFromVer} onChange={(e) => setValFromVer(e.target.value)} className="flex-1 rounded border border-blue-200 bg-white px-2 py-1 font-mono text-[10.5px]">
                  {versions.map((v) => <option key={v.version_number} value={String(v.version_number)}>From v{v.version_number}</option>)}
                </select>
                <span className="text-slate-400">→</span>
                <select value={valToVer} onChange={(e) => setValToVer(e.target.value)} className="flex-1 rounded border border-blue-200 bg-white px-2 py-1 font-mono text-[10.5px]">
                  {versions.map((v) => <option key={v.version_number} value={String(v.version_number)}>To v{v.version_number}</option>)}
                </select>
              </div>
              <button type="button" disabled={busy || versions.length === 0} onClick={handleRunValidation} className="flex w-full items-center justify-center gap-1.5 rounded bg-blue-700 py-1.5 text-[11px] font-semibold text-white hover:bg-blue-800 disabled:opacity-60">
                Compare &amp; Record Validation
              </button>
            </div>
          )}

          {task.task_type === 'registry_registration' && (
            <div className="space-y-2">
              <div className="flex items-center gap-1 text-[10px] font-semibold text-slate-600"><Database className="h-3 w-3" /> Register Construct &amp; Link</div>
              <input value={regName} onChange={(e) => setRegName(e.target.value)} placeholder="Entity name (e.g. pUC19-GFP Final)" className="w-full rounded border border-blue-200 bg-white px-2 py-1 text-[11px]" />
              <select value={regType} onChange={(e) => setRegType(e.target.value as EntityType)} className="w-full rounded border border-blue-200 bg-white px-2 py-1 text-[11px]">
                <option value="recombinant_construct">Recombinant Construct</option>
                <option value="plasmid">Plasmid</option>
                <option value="dna_sequence">DNA Sequence</option>
                <option value="primer">Primer</option>
              </select>
              {renderSeqRevisionSelector()}
              <button type="button" disabled={busy} onClick={handleRegisterOutput} className="w-full rounded bg-blue-700 py-1.5 text-[11px] font-semibold text-white hover:bg-blue-800 disabled:opacity-60">
                Register Entity &amp; Link
              </button>
            </div>
          )}

          {task.task_type === 'notebook_entry' && (
            <div className="space-y-2">
              <div className="flex items-center gap-1 text-[10px] font-semibold text-slate-600"><BookOpen className="h-3 w-3" /> Create ELN Evidence Entry</div>
              <input value={elnTitle} onChange={(e) => setElnTitle(e.target.value)} placeholder="Entry title" className="w-full rounded border border-blue-200 bg-white px-2 py-1 text-[11px]" />
              <input value={elnEntityCode} onChange={(e) => setElnEntityCode(e.target.value)} placeholder="Optional entity code (PLS-00001)" className="w-full rounded border border-blue-200 bg-white px-2 py-1 font-mono text-[10.5px]" />
              <textarea rows={2} value={elnSummary} onChange={(e) => setElnSummary(e.target.value)} placeholder="Experimental summary / observations" className="w-full rounded border border-blue-200 bg-white px-2 py-1 text-[11px]" />
              <button type="button" disabled={busy} onClick={handleCreateElnEvidence} className="w-full rounded bg-blue-700 py-1.5 text-[11px] font-semibold text-white hover:bg-blue-800 disabled:opacity-60">
                Create ELN Entry &amp; Link
              </button>
            </div>
          )}

          {(task.task_type === 'sample_creation' || task.task_type === 'sample_transfer' || task.task_type === 'sample_consumption') && (
            <div className="space-y-2">
              <div className="flex items-center gap-1 text-[10px] font-semibold text-slate-600"><Boxes className="h-3 w-3" /> Create Physical Sample &amp; Link</div>
              <input value={smpName} onChange={(e) => setSmpName(e.target.value)} placeholder="Sample name (e.g. MiniPrep Lot 1)" className="w-full rounded border border-blue-200 bg-white px-2 py-1 text-[11px]" />
              <div className="grid grid-cols-3 gap-1">
                <select value={smpType} onChange={(e) => setSmpType(e.target.value as SampleType)} className="rounded border border-blue-200 bg-white px-1 py-1 text-[10.5px]">
                  <option value="plasmid">plasmid</option>
                  <option value="DNA">DNA</option>
                  <option value="PCR_product">PCR_product</option>
                  <option value="bacterial_stock">bacterial_stock</option>
                </select>
                <input value={smpQty} onChange={(e) => setSmpQty(e.target.value)} placeholder="Qty" className="rounded border border-blue-200 bg-white px-2 py-1 text-[10.5px]" />
                <input value={smpUnit} onChange={(e) => setSmpUnit(e.target.value)} placeholder="Unit" className="rounded border border-blue-200 bg-white px-2 py-1 text-[10.5px]" />
              </div>
              <input value={smpEntityCode} onChange={(e) => setSmpEntityCode(e.target.value)} placeholder="Optional Registry code (PLS-00001)" className="w-full rounded border border-blue-200 bg-white px-2 py-1 font-mono text-[10.5px]" />
              <button type="button" disabled={busy} onClick={handleCreateSampleAndLink} className="w-full rounded bg-blue-700 py-1.5 text-[11px] font-semibold text-white hover:bg-blue-800 disabled:opacity-60">
                Create Sample &amp; Link
              </button>
            </div>
          )}
        </div>
      )}

      {/* Recorded Output Data */}
      {Object.keys(task.output_data || {}).length > 0 && (
        <section className="space-y-1">
          <div className="text-[10px] font-bold uppercase tracking-wider text-slate-500">Structured Output</div>
          <pre className="max-h-48 overflow-auto rounded border border-slate-200 bg-slate-50 p-2 font-mono text-[10px] text-slate-700">
            {JSON.stringify(task.output_data, null, 2)}
          </pre>
        </section>
      )}

      {/* Scientific Links */}
      <section className="space-y-2">
        <div className="text-[10px] font-bold uppercase tracking-wider text-slate-500">Linked Evidence ({task.links.length})</div>
        <form onSubmit={handleQuickLink} className="flex gap-1.5">
          <input
            value={linkCode}
            onChange={(e) => setLinkCode(e.target.value)}
            placeholder="PLS-00001 / SMP-00001 / NB-00001"
            className="flex-1 rounded border border-slate-300 px-2 py-1 font-mono text-[10.5px]"
          />
          <button type="submit" disabled={busy || !linkCode.trim()} className="rounded bg-blue-700 px-2 text-white hover:bg-blue-800 disabled:opacity-50">
            <Plus className="h-3.5 w-3.5" />
          </button>
        </form>
        {task.links.length === 0 ? (
          <div className="text-[10.5px] text-slate-400">No linked scientific records yet.</div>
        ) : (
          task.links.map((l) => (
            <div key={l.id} className="flex flex-wrap items-center gap-1.5 rounded border border-slate-200 bg-slate-50 px-2 py-1.5 text-[10.5px]">
              <span className="text-[9px] font-bold uppercase text-slate-400">{l.relationship_type}</span>
              {l.registry_code && (
                <button type="button" onClick={() => onOpenRegistryEntity(l.registry_code!)} className="font-mono font-bold text-blue-700 hover:underline">
                  {l.registry_code}
                </button>
              )}
              {l.sample_code && (
                <button type="button" onClick={() => onOpenSample(l.sample_code!)} className="font-mono font-bold text-emerald-700 hover:underline">
                  {l.sample_code}
                </button>
              )}
              {l.entry_code && (
                <button type="button" onClick={() => onOpenNotebookEntry(l.entry_code!)} className="font-mono font-bold text-indigo-700 hover:underline">
                  {l.entry_code}
                </button>
              )}
              {l.sequence_id && (
                <button type="button" onClick={() => onOpenSequenceRevision(l.sequence_id!, l.sequence_revision_number)} className="rounded border border-blue-200 bg-white px-1.5 py-0.5 font-mono text-[9.5px] text-blue-700 hover:bg-blue-50">
                  {l.sequence_id}{l.sequence_revision_number ? ` · v${l.sequence_revision_number}` : ''}
                </button>
              )}
            </div>
          ))
        )}
      </section>

      {/* Immutable Audit History */}
      <section className="space-y-1.5">
        <div className="flex items-center gap-1 text-[10px] font-bold uppercase tracking-wider text-slate-500">
          <History className="h-3 w-3 text-blue-600" /> Event History ({events.length})
        </div>
        <div className="divide-y divide-slate-100 rounded border border-slate-200">
          {events.map((ev) => (
            <div key={ev.id} className="px-2.5 py-1.5">
              <div className="font-semibold text-slate-800">{ev.event_type}{ev.to_status ? ` → ${ev.to_status}` : ''}</div>
              {ev.notes && <div className="text-[10px] text-slate-500">{ev.notes}</div>}
            </div>
          ))}
        </div>
      </section>
    </div>
  );
};
