import React, { useState } from 'react';
import {
  ArrowRightLeft,
  BookOpen,
  Dna,
  Droplets,
  ExternalLink,
  History,
  Lock,
  MapPin,
  Split,
  Trash2,
  Unlock,
  X,
} from 'lucide-react';
import {
  InventoryLocation,
  InventoryTransaction,
  SAMPLE_TYPE_LABELS,
  SampleDetail,
  SampleStatus,
} from '../types/inventory';
import { inventoryApi } from '../services/inventoryApi';
import { AliquotDialog, ConsumeSampleDialog, SampleMoveDialog } from './SampleActionDialogs';

interface SampleDetailPanelProps {
  sample: SampleDetail;
  transactions: InventoryTransaction[];
  locations: InventoryLocation[];
  onRefresh: () => Promise<void>;
  onSelectSample: (sampleCode: string) => void;
  onOpenRegistryEntity: (registryCode: string) => void;
  onOpenSequenceRevision: (sequenceId: string, versionNumber?: number | null) => void;
  onOpenNotebookEntry: (entryCode: string) => void;
  onClose: () => void;
}

const STATUS_STYLE: Record<SampleStatus, string> = {
  available: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  reserved: 'bg-blue-50 text-blue-700 border-blue-200',
  depleted: 'bg-slate-100 text-slate-600 border-slate-200',
  contaminated: 'bg-red-50 text-red-700 border-red-200',
  discarded: 'bg-amber-50 text-amber-700 border-amber-200',
  archived: 'bg-slate-100 text-slate-500 border-slate-200',
};

export const SampleDetailPanel: React.FC<SampleDetailPanelProps> = ({
  sample,
  transactions,
  locations,
  onRefresh,
  onSelectSample,
  onOpenRegistryEntity,
  onOpenSequenceRevision,
  onOpenNotebookEntry,
  onClose,
}) => {
  const [dialog, setDialog] = useState<'move' | 'aliquot' | 'consume' | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const terminal = sample.status === 'discarded' || sample.status === 'archived';

  const runAction = async (fn: () => Promise<unknown>) => {
    setBusy(true);
    setError(null);
    try {
      await fn();
      await onRefresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Operation failed');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex h-full flex-col overflow-hidden border-l border-slate-200 bg-white">
      <div className="flex items-start justify-between border-b border-slate-200 px-5 py-4">
        <div className="min-w-0 space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded border border-slate-200 bg-slate-100 px-2 py-0.5 font-mono text-[11px] font-bold text-slate-800">
              {sample.sample_code}
            </span>
            <span className="rounded border border-blue-200 bg-blue-50 px-2 py-0.5 text-[10px] font-bold uppercase text-blue-700">
              {SAMPLE_TYPE_LABELS[sample.sample_type]}
            </span>
            <span className={`rounded border px-2 py-0.5 text-[10px] font-bold uppercase ${STATUS_STYLE[sample.status]}`}>
              {sample.status}
            </span>
          </div>
          <h2 className="truncate text-base font-bold text-slate-900">{sample.name}</h2>
          {sample.description && <p className="text-xs text-slate-600">{sample.description}</p>}
        </div>
        <button type="button" onClick={onClose} className="rounded p-1.5 text-slate-400 hover:bg-slate-100">
          <X className="h-4 w-4" />
        </button>
      </div>

      <div className="flex-1 space-y-4 overflow-y-auto px-5 py-4 text-xs">
        {error && <div className="rounded border border-red-200 bg-red-50 px-3 py-2 text-red-700">{error}</div>}

        {/* Key physical metrics */}
        <div className="grid grid-cols-3 gap-2">
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-2.5">
            <div className="text-[10px] font-semibold uppercase text-slate-400">Quantity</div>
            <div className="mt-0.5 font-mono text-sm font-bold text-slate-900">
              {sample.quantity} {sample.quantity_unit}
            </div>
          </div>
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-2.5">
            <div className="text-[10px] font-semibold uppercase text-slate-400">Concentration</div>
            <div className="mt-0.5 font-mono text-sm font-bold text-slate-900">
              {sample.concentration != null ? `${sample.concentration} ${sample.concentration_unit || ''}` : '—'}
            </div>
          </div>
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-2.5">
            <div className="text-[10px] font-semibold uppercase text-slate-400">Storage</div>
            <div className="mt-0.5 truncate text-xs font-bold text-slate-800">
              {sample.location_name || 'Unassigned'}
            </div>
          </div>
        </div>

        {/* Actions */}
        {!terminal && (
          <div className="flex flex-wrap gap-1.5">
            <button type="button" onClick={() => setDialog('move')} className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2.5 py-1.5 font-semibold text-slate-700 hover:bg-slate-50">
              <ArrowRightLeft className="h-3.5 w-3.5" /> Move
            </button>
            <button type="button" onClick={() => setDialog('aliquot')} className="inline-flex items-center gap-1 rounded bg-blue-700 px-2.5 py-1.5 font-semibold text-white hover:bg-blue-800">
              <Split className="h-3.5 w-3.5" /> Aliquot
            </button>
            <button type="button" onClick={() => setDialog('consume')} className="inline-flex items-center gap-1 rounded border border-amber-300 bg-amber-50 px-2.5 py-1.5 font-semibold text-amber-800 hover:bg-amber-100">
              <Droplets className="h-3.5 w-3.5" /> Consume
            </button>
            {sample.status === 'available' && (
              <button type="button" disabled={busy} onClick={() => runAction(() => inventoryApi.reserveSample(sample.sample_code))} className="inline-flex items-center gap-1 rounded border border-blue-200 bg-blue-50 px-2.5 py-1.5 font-semibold text-blue-700 hover:bg-blue-100">
                <Lock className="h-3.5 w-3.5" /> Reserve
              </button>
            )}
            {sample.status === 'reserved' && (
              <button type="button" disabled={busy} onClick={() => runAction(() => inventoryApi.releaseReservation(sample.sample_code))} className="inline-flex items-center gap-1 rounded border border-blue-200 bg-white px-2.5 py-1.5 font-semibold text-blue-700 hover:bg-blue-50">
                <Unlock className="h-3.5 w-3.5" /> Release
              </button>
            )}
            <button
              type="button"
              disabled={busy}
              onClick={() => {
                if (window.confirm(`Discard ${sample.sample_code}? Transaction history will be preserved.`)) {
                  runAction(() => inventoryApi.discardSample(sample.sample_code));
                }
              }}
              className="inline-flex items-center gap-1 rounded border border-red-200 bg-white px-2.5 py-1.5 font-semibold text-red-700 hover:bg-red-50"
            >
              <Trash2 className="h-3.5 w-3.5" /> Discard
            </button>
          </div>
        )}

        {/* Digital Identity & Pinned Sequence Revision */}
        <section className="rounded-lg border border-blue-200 bg-blue-50/40 p-3 space-y-1.5">
          <div className="text-[10px] font-bold uppercase tracking-wider text-blue-700">
            Digital Identity &amp; Sequence Provenance
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {sample.registry_code ? (
              <button type="button" onClick={() => onOpenRegistryEntity(sample.registry_code!)} className="inline-flex items-center gap-1 font-mono font-bold text-blue-700 hover:underline">
                {sample.registry_code} — {sample.registry_name}
                <ExternalLink className="h-3 w-3" />
              </button>
            ) : (
              <span className="text-slate-500">No Registry entity linked</span>
            )}
          </div>
          {sample.sequence_id && (
            <button
              type="button"
              onClick={() => onOpenSequenceRevision(sample.sequence_id!, sample.sequence_revision_number)}
              className="inline-flex items-center gap-1 rounded border border-blue-200 bg-white px-2 py-0.5 text-[11px] font-semibold text-blue-700 hover:bg-blue-100"
            >
              <Dna className="h-3 w-3" />
              Open pinned rev {sample.sequence_revision_number ? `v${sample.sequence_revision_number}` : 'current'} in DNA Studio
            </button>
          )}
          {sample.location_code && (
            <div className="flex items-center gap-1 text-[11px] text-slate-600">
              <MapPin className="h-3 w-3 text-slate-400" />
              {sample.location_code} — {sample.location_name}
            </div>
          )}
        </section>

        {/* Lineage: Parent & Aliquots */}
        {(sample.parent_sample_code || sample.child_aliquots.length > 0) && (
          <section className="space-y-1.5">
            <h3 className="text-[11px] font-bold uppercase tracking-wider text-slate-500">Sample Lineage</h3>
            {sample.parent_sample_code && (
              <div className="text-[11px]">
                Parent:{' '}
                <button type="button" onClick={() => onSelectSample(sample.parent_sample_code!)} className="font-mono font-bold text-blue-700 hover:underline">
                  {sample.parent_sample_code}
                </button>
              </div>
            )}
            {sample.child_aliquots.length > 0 && (
              <div className="divide-y divide-slate-100 rounded border border-slate-200">
                {sample.child_aliquots.map((ch) => (
                  <div key={ch.id} className="flex items-center justify-between px-3 py-1.5">
                    <button type="button" onClick={() => onSelectSample(ch.sample_code)} className="font-mono font-semibold text-blue-700 hover:underline">
                      {ch.sample_code} · {ch.name}
                    </button>
                    <span className="font-mono text-[10px] text-slate-600">
                      {ch.quantity} {ch.quantity_unit}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </section>
        )}

        {/* Linked Notebook Entries */}
        {sample.linked_notebook_entries.length > 0 && (
          <section className="space-y-1.5">
            <h3 className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-slate-500">
              <BookOpen className="h-3.5 w-3.5 text-blue-600" />
              Linked Experiments ({sample.linked_notebook_entries.length})
            </h3>
            <div className="divide-y divide-slate-100 rounded border border-slate-200">
              {sample.linked_notebook_entries.map((nb) => (
                <div key={nb.id} className="flex items-center justify-between px-3 py-1.5">
                  <button type="button" onClick={() => onOpenNotebookEntry(nb.entry_code)} className="font-mono font-bold text-blue-700 hover:underline">
                    {nb.entry_code}
                  </button>
                  <span className="truncate px-2 text-slate-700">{nb.title}</span>
                  <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[9px] uppercase text-slate-500">{nb.source}</span>
                </div>
              ))}
            </div>
          </section>
        )}

        {/* Immutable Transactions */}
        <section className="space-y-1.5">
          <h3 className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-slate-500">
            <History className="h-3.5 w-3.5 text-blue-600" />
            Immutable Transaction Log ({transactions.length})
          </h3>
          <div className="divide-y divide-slate-100 rounded-lg border border-slate-200">
            {transactions.map((t) => (
              <div key={t.id} className="px-3 py-2 space-y-0.5">
                <div className="flex items-center justify-between">
                  <span className="font-mono font-bold text-slate-800">{t.transaction_code} · {t.transaction_type}</span>
                  <span className="font-mono text-[10px] text-slate-600">
                    {t.quantity_change !== 0 ? `${t.quantity_change > 0 ? '+' : ''}${t.quantity_change} ${t.quantity_unit} ` : ''}
                    (→ {t.quantity_after} {t.quantity_unit})
                  </span>
                </div>
                {t.notes && <div className="text-[11px] text-slate-600">{t.notes}</div>}
                <div className="text-[10px] text-slate-400">
                  {t.created_at ? new Date(t.created_at).toLocaleString() : ''}
                </div>
              </div>
            ))}
          </div>
        </section>
      </div>

      {dialog === 'move' && <SampleMoveDialog sample={sample} locations={locations} onClose={() => setDialog(null)} onDone={onRefresh} />}
      {dialog === 'aliquot' && <AliquotDialog sample={sample} locations={locations} onClose={() => setDialog(null)} onDone={onRefresh} />}
      {dialog === 'consume' && <ConsumeSampleDialog sample={sample} onClose={() => setDialog(null)} onDone={onRefresh} />}
    </div>
  );
};
