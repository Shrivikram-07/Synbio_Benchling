import React, { useEffect, useState } from 'react';
import { GitCompare, History, Loader2, X } from 'lucide-react';
import { dnaApi } from '../../services/api';

interface SequenceRevisionsModalProps {
  plasmidId: string;
  plasmidName: string;
  onClose: () => void;
  onOpenRevision: (versionNumber: number) => void;
  onOpenRegistryEntity?: (code: string) => void;
  onOpenNotebookEntry?: (code: string) => void;
  onOpenSample?: (code: string) => void;
  onOpenWorkflowRun?: (runCode: string) => void;
}

export const SequenceRevisionsModal: React.FC<SequenceRevisionsModalProps> = ({
  plasmidId,
  plasmidName,
  onClose,
  onOpenRevision,
  onOpenRegistryEntity,
  onOpenNotebookEntry,
  onOpenSample,
  onOpenWorkflowRun,
}) => {
  const [versions, setVersions] = useState<Array<{
    id: string;
    sequence_id: string;
    version_number: number;
    length: number;
    operation_description: string;
    created_at: string | null;
  }>>([]);
  const [fromVer, setFromVer] = useState<number>(1);
  const [toVer, setToVer] = useState<number>(1);
  const [selectedVer, setSelectedVer] = useState<number | null>(null);
  const [diff, setDiff] = useState<Awaited<ReturnType<typeof dnaApi.compareSequenceVersions>> | null>(null);
  const [usage, setUsage] = useState<Awaited<ReturnType<typeof dnaApi.getSequenceVersionUsage>> | null>(null);
  const [loading, setLoading] = useState(true);
  const [comparing, setComparing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);
    dnaApi
      .listSequenceVersions(plasmidId)
      .then((rows) => {
        setVersions(rows);
        if (rows.length >= 2) {
          setToVer(rows[0].version_number);
          setFromVer(rows[1].version_number);
          setSelectedVer(rows[0].version_number);
        } else if (rows.length === 1) {
          setToVer(rows[0].version_number);
          setFromVer(rows[0].version_number);
          setSelectedVer(rows[0].version_number);
        }
      })
      .catch((e) => setError(e instanceof Error ? e.message : 'Failed to load revisions'))
      .finally(() => setLoading(false));
  }, [plasmidId]);

  useEffect(() => {
    if (selectedVer === null) return;
    dnaApi
      .getSequenceVersionUsage(plasmidId, selectedVer)
      .then(setUsage)
      .catch(() => setUsage(null));
  }, [plasmidId, selectedVer]);

  const handleCompare = async () => {
    setComparing(true);
    setError(null);
    try {
      const res = await dnaApi.compareSequenceVersions(plasmidId, fromVer, toVer);
      setDiff(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Comparison failed');
    } finally {
      setComparing(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
      <div className="flex max-h-[85vh] w-full max-w-3xl flex-col overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xl">
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
          <div className="flex items-center gap-2">
            <History className="h-4.5 w-4.5 text-blue-700" />
            <div>
              <h2 className="text-sm font-bold text-slate-900">Sequence Revisions — {plasmidName}</h2>
              <p className="font-mono text-[10px] text-slate-500">{plasmidId}</p>
            </div>
          </div>
          <button type="button" onClick={onClose} aria-label="Close revisions modal" className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700">
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-5 space-y-5 text-xs">
          {error && <div className="rounded border border-red-200 bg-red-50 px-3 py-2 text-red-700">{error}</div>}

          {loading ? (
            <div className="flex items-center justify-center py-10 text-slate-500">
              <Loader2 className="mr-2 h-4 w-4 animate-spin" /> Loading revision history…
            </div>
          ) : (
            <>
              {/* Version List */}
              <div className="rounded-lg border border-slate-200 overflow-hidden">
                <div className="border-b border-slate-200 bg-slate-50 px-3 py-2 text-[10px] font-bold uppercase tracking-wider text-slate-500">
                  Immutable Snapshots ({versions.length})
                </div>
                <div className="divide-y divide-slate-100 max-h-44 overflow-y-auto">
                  {versions.map((v) => (
                    <div
                      key={v.id}
                      onClick={() => setSelectedVer(v.version_number)}
                      className={`flex cursor-pointer items-center justify-between px-3 py-2 ${
                        selectedVer === v.version_number ? 'bg-blue-50/70' : 'hover:bg-slate-50'
                      }`}
                    >
                      <div className="min-w-0 pr-3">
                        <span className="font-mono font-bold text-blue-700">v{v.version_number}</span>
                        <span className="ml-2 font-mono text-slate-500">{v.length.toLocaleString()} bp</span>
                        <span className="ml-2 text-slate-700">{v.operation_description}</span>
                      </div>
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          onOpenRevision(v.version_number);
                          onClose();
                        }}
                        className="shrink-0 rounded border border-blue-200 bg-white px-2 py-0.5 text-[10px] font-semibold text-blue-700 hover:bg-blue-50"
                      >
                        Open Snapshot
                      </button>
                    </div>
                  ))}
                </div>
              </div>

              {/* Cross-module Usage of Selected Revision */}
              {usage && (
                <div className="rounded-lg border border-slate-200 p-3 space-y-2">
                  <div className="text-[10px] font-bold uppercase tracking-wider text-slate-500">
                    Records Pinning Revision v{usage.version_number}
                  </div>
                  {usage.registry_entities.length === 0 &&
                  usage.samples.length === 0 &&
                  usage.notebook_entries.length === 0 &&
                  usage.workflows.length === 0 ? (
                    <div className="text-[11px] text-slate-400">
                      No authorized Registry entities, Samples, Notebook entries, or Workflow runs explicitly pin v{usage.version_number}.
                    </div>
                  ) : (
                    <div className="flex flex-wrap gap-1.5">
                      {usage.registry_entities.map((r) => (
                        <button
                          key={r.id}
                          type="button"
                          onClick={() => { onOpenRegistryEntity?.(r.registry_id); onClose(); }}
                          className="rounded border border-blue-200 bg-blue-50 px-2 py-0.5 font-mono text-[10.5px] font-semibold text-blue-700 hover:underline"
                        >
                          {r.registry_id} · {r.name}
                        </button>
                      ))}
                      {usage.samples.map((s) => (
                        <button
                          key={s.id}
                          type="button"
                          onClick={() => { onOpenSample?.(s.sample_code); onClose(); }}
                          className="rounded border border-violet-200 bg-violet-50 px-2 py-0.5 font-mono text-[10.5px] font-semibold text-violet-700 hover:underline"
                        >
                          {s.sample_code} · {s.name}
                        </button>
                      ))}
                      {usage.notebook_entries.map((n) => (
                        <button
                          key={n.id}
                          type="button"
                          onClick={() => { onOpenNotebookEntry?.(n.entry_code); onClose(); }}
                          className="rounded border border-amber-200 bg-amber-50 px-2 py-0.5 font-mono text-[10.5px] font-semibold text-amber-800 hover:underline"
                        >
                          {n.entry_code} · {n.title}
                        </button>
                      ))}
                      {usage.workflows.map((w, idx) => (
                        <button
                          key={`${w.run_code}-${w.task_code}-${idx}`}
                          type="button"
                          onClick={() => { onOpenWorkflowRun?.(w.run_code); onClose(); }}
                          className="rounded border border-rose-200 bg-rose-50 px-2 py-0.5 font-mono text-[10.5px] font-semibold text-rose-700 hover:underline"
                        >
                          {w.run_code}{w.task_code ? ` / ${w.task_code}` : ''} · {w.run_name}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {/* Compare Two Revisions */}
              {versions.length >= 2 && (
                <div className="rounded-lg border border-slate-200 p-3 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-wider text-slate-600">
                      <GitCompare className="h-3.5 w-3.5 text-blue-700" /> Compare Two Revisions
                    </span>
                    <div className="flex items-center gap-2">
                      <select
                        value={fromVer}
                        onChange={(e) => setFromVer(Number(e.target.value))}
                        className="rounded border border-slate-300 bg-white px-2 py-1 font-mono text-[11px]"
                      >
                        {versions.map((v) => (
                          <option key={v.id} value={v.version_number}>v{v.version_number}</option>
                        ))}
                      </select>
                      <span className="text-slate-400">→</span>
                      <select
                        value={toVer}
                        onChange={(e) => setToVer(Number(e.target.value))}
                        className="rounded border border-slate-300 bg-white px-2 py-1 font-mono text-[11px]"
                      >
                        {versions.map((v) => (
                          <option key={v.id} value={v.version_number}>v{v.version_number}</option>
                        ))}
                      </select>
                      <button
                        type="button"
                        onClick={handleCompare}
                        disabled={comparing}
                        className="rounded bg-blue-700 px-3 py-1 text-[11px] font-semibold text-white hover:bg-blue-800 disabled:opacity-60"
                      >
                        {comparing ? 'Comparing…' : 'Compare'}
                      </button>
                    </div>
                  </div>

                  {diff && (
                    <div className="space-y-2">
                      <div className="flex flex-wrap gap-3 rounded bg-slate-50 px-3 py-2 font-mono text-[11px]">
                        <span>{diff.from_length} bp → {diff.to_length} bp ({diff.length_delta >= 0 ? '+' : ''}{diff.length_delta} bp)</span>
                        <span className="font-semibold text-blue-700">Similarity: {diff.similarity_percent}%</span>
                        <span>Changes: {diff.hunk_count}</span>
                      </div>
                      {diff.identical ? (
                        <div className="text-[11px] text-emerald-700">The two snapshots are byte-for-byte identical.</div>
                      ) : (
                        <div className="space-y-1.5 max-h-48 overflow-y-auto">
                          {diff.hunks.map((h, i) => (
                            <div key={i} className="rounded border border-slate-200 p-2 font-mono text-[10.5px]">
                              <div className="mb-1 flex items-center gap-2 text-[10px] font-bold uppercase">
                                <span className={h.op === 'insert' ? 'text-emerald-700' : h.op === 'delete' ? 'text-red-700' : 'text-amber-700'}>
                                  {h.op}
                                </span>
                                <span className="text-slate-500">
                                  from {h.from_start}..{h.from_end} → to {h.to_start}..{h.to_end}
                                </span>
                              </div>
                              {h.removed_length > 0 && (
                                <div className="break-all rounded bg-red-50 px-1.5 py-0.5 text-red-800">
                                  - {h.removed}{h.removed_length > 240 ? ` …(${h.removed_length} bp)` : ''}
                                </div>
                              )}
                              {h.added_length > 0 && (
                                <div className="mt-0.5 break-all rounded bg-emerald-50 px-1.5 py-0.5 text-emerald-800">
                                  + {h.added}{h.added_length > 240 ? ` …(${h.added_length} bp)` : ''}
                                </div>
                              )}
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
};
