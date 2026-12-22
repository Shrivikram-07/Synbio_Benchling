import React, { useState } from 'react';
import { Plus, Trash2 } from 'lucide-react';
import { ExperimentResult, RESULT_TYPE_LABELS, ResultType } from '../types/notebook';
import { notebookApi } from '../services/notebookApi';

interface ExperimentResultsPanelProps {
  entryId: string;
  results: ExperimentResult[];
  locked: boolean;
  canDelete: boolean;
  onChanged: () => Promise<void>;
}

export const ExperimentResultsPanel: React.FC<ExperimentResultsPanelProps> = ({
  entryId,
  results,
  locked,
  canDelete,
  onChanged,
}) => {
  const [name, setName] = useState('');
  const [resultType, setResultType] = useState<ResultType>('numeric');
  const [valText, setValText] = useState('');
  const [unit, setUnit] = useState('');
  const [sourceRef, setSourceRef] = useState('');
  const [notes, setNotes] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    setBusy(true);
    setError(null);
    try {
      let data: Record<string, unknown> = { value: valText };
      if (resultType === 'numeric') {
        const num = Number(valText);
        if (Number.isNaN(num)) {
          setError('Numeric result value must be a valid number.');
          setBusy(false);
          return;
        }
        data = { value: num };
      } else if (resultType === 'boolean') {
        data = { value: valText.toLowerCase() === 'true' || valText.toLowerCase() === 'pass' };
      }
      await notebookApi.addResult(entryId, {
        result_type: resultType,
        name: name.trim(),
        data,
        unit: unit.trim() || undefined,
        source_reference: sourceRef.trim() || undefined,
        notes: notes.trim() || undefined,
      });
      setName('');
      setValText('');
      setUnit('');
      setSourceRef('');
      setNotes('');
      await onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save result');
    } finally {
      setBusy(false);
    }
  };

  const handleDelete = async (id: string) => {
    setError(null);
    try {
      await notebookApi.deleteResult(id);
      await onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to delete result');
    }
  };

  return (
    <div className="space-y-3 text-xs">
      {error && (
        <div className="rounded border border-red-200 bg-red-50 px-3 py-2 text-red-700">{error}</div>
      )}

      {!locked && (
        <form onSubmit={handleAdd} className="grid grid-cols-12 gap-2 rounded-lg border border-slate-200 bg-slate-50 p-3">
          <input
            type="text"
            required
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Result name (e.g. Amplicon Size)"
            className="col-span-4 rounded border border-slate-300 bg-white px-2.5 py-1.5"
          />
          <select
            value={resultType}
            onChange={(e) => setResultType(e.target.value as ResultType)}
            className="col-span-3 rounded border border-slate-300 bg-white px-2 py-1.5"
          >
            {Object.entries(RESULT_TYPE_LABELS).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
          <input
            type="text"
            required
            value={valText}
            onChange={(e) => setValText(e.target.value)}
            placeholder={resultType === 'boolean' ? 'pass / fail' : 'Value'}
            className="col-span-3 rounded border border-slate-300 bg-white px-2.5 py-1.5"
          />
          <input
            type="text"
            value={unit}
            onChange={(e) => setUnit(e.target.value)}
            placeholder="Unit"
            className="col-span-2 rounded border border-slate-300 bg-white px-2 py-1.5"
          />
          <input
            type="text"
            value={sourceRef}
            onChange={(e) => setSourceRef(e.target.value)}
            placeholder="Source ref (e.g. Lane 2, Well A1)"
            className="col-span-5 rounded border border-slate-300 bg-white px-2.5 py-1.5"
          />
          <input
            type="text"
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="Notes (optional)"
            className="col-span-5 rounded border border-slate-300 bg-white px-2.5 py-1.5"
          />
          <button
            type="submit"
            disabled={busy}
            className="col-span-2 inline-flex items-center justify-center gap-1 rounded bg-blue-700 font-semibold text-white hover:bg-blue-800 disabled:opacity-50"
          >
            <Plus className="h-3.5 w-3.5" />
            Add
          </button>
        </form>
      )}

      {results.length === 0 ? (
        <div className="rounded-lg border border-dashed border-slate-300 bg-slate-50 px-4 py-5 text-center text-slate-500">
          No structured experiment results recorded yet.
        </div>
      ) : (
        <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
          <table className="w-full border-collapse text-left">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50 text-[10px] font-bold uppercase tracking-wider text-slate-500">
                <th className="px-3 py-2">Name</th>
                <th className="px-3 py-2">Type</th>
                <th className="px-3 py-2">Value</th>
                <th className="px-3 py-2">Source</th>
                <th className="px-3 py-2 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {results.map((r) => (
                <tr key={r.id}>
                  <td className="px-3 py-2 font-semibold text-slate-800">
                    {r.name}
                    {r.notes && <div className="text-[10px] font-normal text-slate-500">{r.notes}</div>}
                  </td>
                  <td className="px-3 py-2 text-slate-600">{RESULT_TYPE_LABELS[r.result_type]}</td>
                  <td className="px-3 py-2 font-mono text-slate-800">
                    {String((r.data as Record<string, unknown>)?.value ?? JSON.stringify(r.data))}
                    {r.unit ? ` ${r.unit}` : ''}
                  </td>
                  <td className="px-3 py-2 text-slate-500">{r.source_reference || '—'}</td>
                  <td className="px-3 py-2 text-right">
                    {canDelete ? (
                      <button
                        type="button"
                        onClick={() => handleDelete(r.id)}
                        className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600"
                        title="Delete result"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    ) : (
                      <span className="text-[10px] text-slate-400">Locked</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};
