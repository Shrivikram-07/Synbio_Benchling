import React, { useState } from 'react';
import { X } from 'lucide-react';
import { InventoryLocation, SampleDetail } from '../types/inventory';
import { inventoryApi } from '../services/inventoryApi';

interface DialogBaseProps {
  sample: SampleDetail;
  locations: InventoryLocation[];
  onClose: () => void;
  onDone: () => Promise<void>;
}

export const SampleMoveDialog: React.FC<DialogBaseProps> = ({ sample, locations, onClose, onDone }) => {
  const [destId, setDestId] = useState(sample.current_location_id || '');
  const [notes, setNotes] = useState('');
  const [nbCode, setNbCode] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await inventoryApi.moveSample(sample.sample_code, {
        destination_location_id: destId || null,
        notes: notes.trim() || undefined,
        related_notebook_entry_id: nbCode.trim() || undefined,
      });
      await onDone();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Move failed');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/35 p-4">
      <form onSubmit={submit} className="w-full max-w-md space-y-3 rounded-xl border border-slate-200 bg-white p-5 text-xs shadow-xl">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-bold text-slate-900">Move {sample.sample_code}</h3>
          <button type="button" onClick={onClose}><X className="h-4 w-4 text-slate-400" /></button>
        </div>
        {error && <div className="rounded border border-red-200 bg-red-50 px-3 py-2 text-red-700">{error}</div>}
        <div>
          <label className="mb-1 block font-semibold text-slate-700">Destination Location</label>
          <select value={destId} onChange={(e) => setDestId(e.target.value)} className="w-full rounded border border-slate-300 bg-white px-2.5 py-2">
            <option value="">Remove from storage</option>
            {locations.filter((l) => l.status === 'active' && l.project_id === sample.project_id).map((l) => (
              <option key={l.id} value={l.id}>{l.location_code} — {l.name}</option>
            ))}
          </select>
        </div>
        <input value={nbCode} onChange={(e) => setNbCode(e.target.value)} placeholder="Related Notebook entry code (optional, e.g. NB-00001)" className="w-full rounded border border-slate-300 px-2.5 py-2 font-mono" />
        <textarea rows={2} value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Movement notes (optional)" className="w-full rounded border border-slate-300 px-2.5 py-2" />
        <div className="flex justify-end gap-2">
          <button type="button" onClick={onClose} className="rounded border border-slate-300 px-3 py-1.5 font-semibold">Cancel</button>
          <button type="submit" disabled={busy} className="rounded bg-blue-700 px-4 py-1.5 font-semibold text-white hover:bg-blue-800 disabled:opacity-60">Confirm Move</button>
        </div>
      </form>
    </div>
  );
};

export const AliquotDialog: React.FC<DialogBaseProps> = ({ sample, locations, onClose, onDone }) => {
  const [name, setName] = useState(`${sample.name} Aliquot`);
  const [qty, setQty] = useState('10');
  const [destId, setDestId] = useState(sample.current_location_id || '');
  const [nbCode, setNbCode] = useState('');
  const [notes, setNotes] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await inventoryApi.aliquotSample(sample.sample_code, {
        aliquot_name: name.trim(),
        aliquot_quantity: Number(qty),
        aliquot_unit: sample.quantity_unit,
        destination_location_id: destId || null,
        notes: notes.trim() || undefined,
        related_notebook_entry_id: nbCode.trim() || undefined,
      });
      await onDone();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Aliquot failed');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/35 p-4">
      <form onSubmit={submit} className="w-full max-w-md space-y-3 rounded-xl border border-slate-200 bg-white p-5 text-xs shadow-xl">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-bold text-slate-900">Aliquot from {sample.sample_code}</h3>
          <button type="button" onClick={onClose}><X className="h-4 w-4 text-slate-400" /></button>
        </div>
        <div className="text-[11px] text-slate-500">Available balance: <strong className="font-mono text-slate-800">{sample.quantity} {sample.quantity_unit}</strong></div>
        {error && <div className="rounded border border-red-200 bg-red-50 px-3 py-2 text-red-700">{error}</div>}
        <input required value={name} onChange={(e) => setName(e.target.value)} placeholder="Aliquot name" className="w-full rounded border border-slate-300 px-2.5 py-2" />
        <input type="number" step="any" min="0.0001" required value={qty} onChange={(e) => setQty(e.target.value)} placeholder={`Quantity (${sample.quantity_unit})`} className="w-full rounded border border-slate-300 px-2.5 py-2" />
        <select value={destId} onChange={(e) => setDestId(e.target.value)} className="w-full rounded border border-slate-300 bg-white px-2.5 py-2">
          <option value="">Same / unassigned location</option>
          {locations.filter((l) => l.status === 'active' && l.project_id === sample.project_id).map((l) => (
            <option key={l.id} value={l.id}>{l.location_code} — {l.name}</option>
          ))}
        </select>
        <input value={nbCode} onChange={(e) => setNbCode(e.target.value)} placeholder="Related Notebook entry (optional)" className="w-full rounded border border-slate-300 px-2.5 py-2 font-mono" />
        <textarea rows={2} value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Notes (optional)" className="w-full rounded border border-slate-300 px-2.5 py-2" />
        <div className="flex justify-end gap-2">
          <button type="button" onClick={onClose} className="rounded border border-slate-300 px-3 py-1.5 font-semibold">Cancel</button>
          <button type="submit" disabled={busy} className="rounded bg-blue-700 px-4 py-1.5 font-semibold text-white hover:bg-blue-800 disabled:opacity-60">Create Aliquot</button>
        </div>
      </form>
    </div>
  );
};

export const ConsumeSampleDialog: React.FC<Omit<DialogBaseProps, 'locations'>> = ({ sample, onClose, onDone }) => {
  const [qty, setQty] = useState('5');
  const [nbCode, setNbCode] = useState('');
  const [notes, setNotes] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await inventoryApi.consumeSample(sample.sample_code, {
        quantity: Number(qty),
        unit: sample.quantity_unit,
        notes: notes.trim() || undefined,
        related_notebook_entry_id: nbCode.trim() || undefined,
      });
      await onDone();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Consume failed');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/35 p-4">
      <form onSubmit={submit} className="w-full max-w-md space-y-3 rounded-xl border border-slate-200 bg-white p-5 text-xs shadow-xl">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-bold text-slate-900">Consume {sample.sample_code}</h3>
          <button type="button" onClick={onClose}><X className="h-4 w-4 text-slate-400" /></button>
        </div>
        <div className="text-[11px] text-slate-500">Available balance: <strong className="font-mono text-slate-800">{sample.quantity} {sample.quantity_unit}</strong></div>
        {error && <div className="rounded border border-red-200 bg-red-50 px-3 py-2 text-red-700">{error}</div>}
        <input type="number" step="any" min="0.0001" required value={qty} onChange={(e) => setQty(e.target.value)} placeholder={`Quantity (${sample.quantity_unit})`} className="w-full rounded border border-slate-300 px-2.5 py-2" />
        <input value={nbCode} onChange={(e) => setNbCode(e.target.value)} placeholder="Related Notebook entry (optional, e.g. NB-00001)" className="w-full rounded border border-slate-300 px-2.5 py-2 font-mono" />
        <textarea rows={2} value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Purpose / notes" className="w-full rounded border border-slate-300 px-2.5 py-2" />
        <div className="flex justify-end gap-2">
          <button type="button" onClick={onClose} className="rounded border border-slate-300 px-3 py-1.5 font-semibold">Cancel</button>
          <button type="submit" disabled={busy} className="rounded bg-amber-600 px-4 py-1.5 font-semibold text-white hover:bg-amber-700 disabled:opacity-60">Record Consumption</button>
        </div>
      </form>
    </div>
  );
};
