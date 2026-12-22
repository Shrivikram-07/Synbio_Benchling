import React, { useState } from 'react';
import {
  ArrowUpRight,
  BookOpen,
  Boxes,
  GitBranch,
  History,
  Link2,
  Plus,
  Trash2,
  Dna,
  X,
} from 'lucide-react';
import { useRegistryStore } from '../../store/registryStore';
import {
  ENTITY_TYPE_LABELS,
  EntityStatus,
  RELATIONSHIP_TYPE_LABELS,
  RelationshipType,
} from '../../types/registry';
import { LineageGraph } from './LineageGraph';

interface EntityDetailPanelProps {
  onOpenSequenceInStudio: (sequenceId: string, versionNumber?: number | null) => void;
  onCreateExperiment?: (registryId: string) => void;
  onOpenNotebookEntry?: (entryCode: string) => void;
  onCreateSample?: (registryId: string) => void;
  onOpenSample?: (sampleCode: string) => void;
  onClose: () => void;
}

const STATUS_STYLE: Record<EntityStatus, string> = {
  draft: 'bg-slate-100 text-slate-700 border-slate-200',
  registered: 'bg-blue-50 text-blue-700 border-blue-200',
  verified: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  archived: 'bg-amber-50 text-amber-700 border-amber-200',
};

export const EntityDetailPanel: React.FC<EntityDetailPanelProps> = ({
  onOpenSequenceInStudio,
  onCreateExperiment,
  onOpenNotebookEntry,
  onCreateSample,
  onOpenSample,
  onClose,
}) => {
  const {
    selectedEntity,
    lineage,
    related,
    entities,
    isLoadingDetail,
    selectEntity,
    updateSelectedEntity,
    deleteSelectedEntity,
    createRelationship,
    deleteRelationship,
  } = useRegistryStore();

  const [targetId, setTargetId] = useState('');
  const [relType, setRelType] = useState<RelationshipType>('derived_from');
  const [relLabel, setRelLabel] = useState('');
  const [localError, setLocalError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (isLoadingDetail && !selectedEntity) {
    return (
      <div className="flex h-full items-center justify-center border-l border-slate-200 bg-white text-xs text-slate-500">
        Loading entity details…
      </div>
    );
  }

  if (!selectedEntity) return null;

  const handleStatusChange = async (newStatus: EntityStatus) => {
    setBusy(true);
    setLocalError(null);
    try {
      await updateSelectedEntity({ status: newStatus });
    } catch (e) {
      setLocalError(e instanceof Error ? e.message : 'Status update failed');
    } finally {
      setBusy(false);
    }
  };

  const handleDeleteEntity = async () => {
    setBusy(true);
    setLocalError(null);
    try {
      await deleteSelectedEntity();
    } catch (e) {
      setLocalError(e instanceof Error ? e.message : 'Delete failed');
    } finally {
      setBusy(false);
    }
  };

  const handleAddRelationship = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!targetId.trim()) return;
    setBusy(true);
    setLocalError(null);
    try {
      await createRelationship({
        source_entity_id: selectedEntity.registry_id,
        target_entity_id: targetId.trim(),
        relationship_type: relType,
        label: relLabel.trim() || undefined,
      });
      setTargetId('');
      setRelLabel('');
    } catch (err) {
      setLocalError(err instanceof Error ? err.message : 'Failed to link entity');
    } finally {
      setBusy(false);
    }
  };

  const metadataEntries = Object.entries(selectedEntity.entity_metadata || {});
  const peerOptions = entities.filter((e) => e.registry_id !== selectedEntity.registry_id);

  return (
    <div className="flex h-full flex-col overflow-hidden border-l border-slate-200 bg-white">
      {/* Header */}
      <div className="flex items-start justify-between border-b border-slate-200 px-5 py-4">
        <div className="min-w-0 space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded bg-slate-100 px-2 py-0.5 font-mono text-[11px] font-bold text-slate-800 border border-slate-200">
              {selectedEntity.registry_id}
            </span>
            <span className="rounded bg-blue-50 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide text-blue-700 border border-blue-200">
              {ENTITY_TYPE_LABELS[selectedEntity.entity_type]}
            </span>
            <span className={`rounded border px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide ${STATUS_STYLE[selectedEntity.status]}`}>
              {selectedEntity.status}
            </span>
          </div>
          <h2 className="truncate text-base font-bold text-slate-900">{selectedEntity.name}</h2>
          {selectedEntity.description && (
            <p className="text-xs text-slate-600">{selectedEntity.description}</p>
          )}
        </div>
        <button
          type="button"
          onClick={onClose}
          className="rounded-md p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
          title="Close detail panel"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {/* Scrollable Body */}
      <div className="flex-1 space-y-5 overflow-y-auto px-5 py-4 text-xs">
        {localError && (
          <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-red-700">
            {localError}
          </div>
        )}

        {/* Quick Actions */}
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2.5">
          <div className="flex items-center gap-2">
            <label className="text-[11px] font-semibold text-slate-600">Status:</label>
            <select
              value={selectedEntity.status}
              disabled={busy}
              onChange={(e) => handleStatusChange(e.target.value as EntityStatus)}
              className="rounded border border-slate-300 bg-white px-2 py-1 text-xs font-medium text-slate-800"
            >
              <option value="draft">Draft</option>
              <option value="registered">Registered</option>
              <option value="verified">Verified</option>
              <option value="archived">Archived</option>
            </select>
          </div>
          <div className="flex items-center gap-2">
            {selectedEntity.sequence_id && (
              <button
                type="button"
                onClick={() => onOpenSequenceInStudio(selectedEntity.sequence_id!)}
                className="inline-flex items-center gap-1.5 rounded-md bg-blue-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-800"
              >
                <Dna className="h-3.5 w-3.5" />
                Open in DNA Studio
                <ArrowUpRight className="h-3.5 w-3.5" />
              </button>
            )}
            <button
              type="button"
              disabled={busy}
              onClick={handleDeleteEntity}
              className="inline-flex items-center gap-1 rounded-md border border-red-200 bg-white px-2.5 py-1.5 text-xs font-medium text-red-700 hover:bg-red-50 disabled:opacity-50"
              title="Delete entity"
            >
              <Trash2 className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>

        {/* Canonical Sequence Link */}
        <section className="space-y-2">
          <h3 className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-slate-500">
            <Dna className="h-3.5 w-3.5 text-blue-600" />
            Canonical Sequence Record
          </h3>
          {selectedEntity.sequence ? (
            <div className="rounded-lg border border-blue-200 bg-blue-50/40 p-3 space-y-2">
              <div className="flex items-center justify-between gap-2">
                <div>
                  <div className="font-semibold text-slate-900">{selectedEntity.sequence.name}</div>
                  <div className="font-mono text-[11px] text-slate-500">
                    ID: {selectedEntity.sequence.id}
                  </div>
                </div>
                <span className="rounded border border-blue-200 bg-white px-2 py-0.5 font-mono text-[11px] font-semibold text-blue-700">
                  {selectedEntity.sequence.length.toLocaleString()} bp · {selectedEntity.sequence.topology}
                </span>
              </div>
              <div className="grid grid-cols-3 gap-2 text-[11px] text-slate-600">
                <div>
                  <span className="text-slate-400">Features:</span>{' '}
                  <span className="font-semibold text-slate-800">{selectedEntity.sequence.feature_count}</span>
                </div>
                <div>
                  <span className="text-slate-400">Pinned Rev:</span>{' '}
                  <span className="font-semibold text-slate-800">
                    {selectedEntity.sequence_version_number ? `v${selectedEntity.sequence_version_number}` : '—'}
                  </span>
                </div>
                <div>
                  <span className="text-slate-400">Latest Rev:</span>{' '}
                  <span className="font-semibold text-slate-800">
                    {selectedEntity.sequence.latest_version_number ? `v${selectedEntity.sequence.latest_version_number}` : '—'}
                  </span>
                </div>
              </div>
              {selectedEntity.sequence.checksum && (
                <div className="truncate font-mono text-[10px] text-slate-500">
                  SHA-256: {selectedEntity.sequence.checksum}
                </div>
              )}
            </div>
          ) : (
            <div className="rounded-lg border border-dashed border-slate-300 bg-slate-50 px-3 py-3 text-slate-500">
              No canonical sequence linked to this entity.
            </div>
          )}
        </section>

        {/* Metadata & Tags */}
        <section className="space-y-2">
          <div className="flex items-center justify-between">
            <h3 className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
              Entity Metadata
            </h3>
            {selectedEntity.schema_name && (
              <span className="font-mono text-[10px] text-slate-400">{selectedEntity.schema_name}</span>
            )}
          </div>
          {metadataEntries.length > 0 ? (
            <div className="divide-y divide-slate-100 rounded-lg border border-slate-200">
              {metadataEntries.map(([k, v]) => (
                <div key={k} className="grid grid-cols-3 gap-2 px-3 py-2">
                  <div className="font-mono text-[11px] text-slate-500">{k}</div>
                  <div className="col-span-2 font-medium text-slate-800">
                    {Array.isArray(v) ? v.join(', ') : String(v)}
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-slate-500">
              No custom schema metadata recorded.
            </div>
          )}

          {selectedEntity.tags.length > 0 && (
            <div className="flex flex-wrap gap-1.5 pt-1">
              {selectedEntity.tags.map((tag) => (
                <span
                  key={tag}
                  className="rounded-full border border-slate-200 bg-slate-100 px-2 py-0.5 text-[10px] font-medium text-slate-700"
                >
                  #{tag}
                </span>
              ))}
            </div>
          )}
        </section>

        {/* Biological Lineage Graph */}
        <section className="space-y-2">
          <h3 className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-slate-500">
            <GitBranch className="h-3.5 w-3.5 text-blue-600" />
            Biological Lineage
          </h3>
          {lineage ? (
            <LineageGraph lineage={lineage} onSelectNode={(rid) => selectEntity(rid)} />
          ) : (
            <div className="text-slate-500">Loading lineage graph…</div>
          )}
        </section>

        {/* Relationship Management */}
        <section className="space-y-2.5">
          <h3 className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-slate-500">
            <Link2 className="h-3.5 w-3.5 text-blue-600" />
            Relationships
          </h3>

          <form onSubmit={handleAddRelationship} className="grid grid-cols-12 gap-2 rounded-lg border border-slate-200 bg-slate-50 p-2.5">
            <select
              value={relType}
              onChange={(e) => setRelType(e.target.value as RelationshipType)}
              className="col-span-4 rounded border border-slate-300 bg-white px-2 py-1.5 text-[11px]"
            >
              {Object.entries(RELATIONSHIP_TYPE_LABELS).map(([key, label]) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ))}
            </select>
            <input
              list="registry-peer-options"
              value={targetId}
              onChange={(e) => setTargetId(e.target.value)}
              placeholder="Target ID (e.g. PLS-00001)"
              className="col-span-4 rounded border border-slate-300 bg-white px-2 py-1.5 font-mono text-[11px]"
            />
            <datalist id="registry-peer-options">
              {peerOptions.map((p) => (
                <option key={p.id} value={p.registry_id}>
                  {p.name}
                </option>
              ))}
            </datalist>
            <input
              type="text"
              value={relLabel}
              onChange={(e) => setRelLabel(e.target.value)}
              placeholder="Label (opt.)"
              className="col-span-3 rounded border border-slate-300 bg-white px-2 py-1.5 text-[11px]"
            />
            <button
              type="submit"
              disabled={busy || !targetId.trim()}
              className="col-span-1 flex items-center justify-center rounded bg-blue-700 text-white hover:bg-blue-800 disabled:opacity-50"
              title="Add relationship"
            >
              <Plus className="h-3.5 w-3.5" />
            </button>
          </form>

          {related && (related.outgoing_relationships.length > 0 || related.incoming_relationships.length > 0) ? (
            <div className="space-y-1.5">
              {related.outgoing_relationships.map((r) => (
                <div key={r.id} className="flex items-center justify-between rounded-md border border-slate-200 px-3 py-2">
                  <div className="min-w-0">
                    <span className="font-semibold text-slate-600">{RELATIONSHIP_TYPE_LABELS[r.relationship_type]}</span>
                    <button
                      type="button"
                      onClick={() => selectEntity(r.target_registry_id)}
                      className="ml-2 font-mono font-semibold text-blue-700 hover:underline"
                    >
                      {r.target_registry_id}
                    </button>
                    <span className="ml-1.5 text-slate-600">{r.target_name}</span>
                    {r.label && <span className="ml-1.5 text-[10px] text-slate-400">({r.label})</span>}
                  </div>
                  <button
                    type="button"
                    onClick={() => deleteRelationship(r.id)}
                    className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600"
                    title="Remove relationship"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))}
              {related.incoming_relationships.map((r) => (
                <div key={r.id} className="flex items-center justify-between rounded-md border border-slate-200 bg-slate-50/60 px-3 py-2">
                  <div className="min-w-0">
                    <button
                      type="button"
                      onClick={() => selectEntity(r.source_registry_id)}
                      className="font-mono font-semibold text-blue-700 hover:underline"
                    >
                      {r.source_registry_id}
                    </button>
                    <span className="ml-1.5 text-slate-600">{r.source_name}</span>
                    <span className="ml-2 text-slate-500">→ {RELATIONSHIP_TYPE_LABELS[r.relationship_type]}</span>
                    {r.label && <span className="ml-1.5 text-[10px] text-slate-400">({r.label})</span>}
                  </div>
                  <button
                    type="button"
                    onClick={() => deleteRelationship(r.id)}
                    className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600"
                    title="Remove relationship"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))}
            </div>
          ) : (
            <div className="text-slate-500">No direct relationships yet.</div>
          )}
        </section>

        {/* Physical Samples / Inventory */}
        <section className="space-y-2">
          <div className="flex items-center justify-between">
            <h3 className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-slate-500">
              <Boxes className="h-3.5 w-3.5 text-blue-600" />
              Physical Samples ({related?.samples?.length ?? 0})
            </h3>
            {onCreateSample && (
              <button
                type="button"
                onClick={() => onCreateSample(selectedEntity.registry_id)}
                className="inline-flex items-center gap-1 rounded border border-blue-200 bg-blue-50 px-2 py-0.5 text-[10px] font-semibold text-blue-700 hover:bg-blue-100"
              >
                <Plus className="h-3 w-3" />
                New Sample
              </button>
            )}
          </div>
          {related && related.samples.length > 0 ? (
            <div className="divide-y divide-slate-100 rounded-lg border border-slate-200 bg-white">
              {related.samples.map((smp) => (
                <div key={smp.id} className="flex items-center justify-between gap-2 px-3 py-2">
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => onOpenSample?.(smp.sample_code)}
                        className="font-mono font-bold text-blue-700 hover:underline"
                      >
                        {smp.sample_code}
                      </button>
                      <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[9px] font-semibold uppercase text-slate-600">
                        {smp.status}
                      </span>
                      {smp.sequence_revision_number && (
                        <span className="font-mono text-[9px] text-slate-500">rev v{smp.sequence_revision_number}</span>
                      )}
                    </div>
                    <div className="truncate text-[11px] text-slate-700">
                      {smp.name}{smp.location_name ? ` · ${smp.location_name}` : ''}
                    </div>
                  </div>
                  <span className="shrink-0 font-mono text-[11px] font-semibold text-slate-700">
                    {smp.quantity} {smp.quantity_unit}
                  </span>
                </div>
              ))}
            </div>
          ) : (
            <div className="rounded-lg border border-dashed border-slate-300 bg-slate-50 px-3 py-2.5 text-slate-500">
              No physical samples registered for {selectedEntity.registry_id} yet.
            </div>
          )}
        </section>

        {/* Linked Notebook Entries & Experiments */}
        <section className="space-y-2">
          <div className="flex items-center justify-between">
            <h3 className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-slate-500">
              <BookOpen className="h-3.5 w-3.5 text-blue-600" />
              Notebook &amp; Experiments ({related?.notebook_entries?.length ?? 0})
            </h3>
            {onCreateExperiment && (
              <button
                type="button"
                onClick={() => onCreateExperiment(selectedEntity.registry_id)}
                className="inline-flex items-center gap-1 rounded border border-blue-200 bg-blue-50 px-2 py-0.5 text-[10px] font-semibold text-blue-700 hover:bg-blue-100"
              >
                <Plus className="h-3 w-3" />
                New Experiment
              </button>
            )}
          </div>
          {related && related.notebook_entries.length > 0 ? (
            <div className="divide-y divide-slate-100 rounded-lg border border-slate-200 bg-white">
              {related.notebook_entries.map((nb) => (
                <div key={nb.id} className="flex items-center justify-between gap-2 px-3 py-2">
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => onOpenNotebookEntry?.(nb.entry_code)}
                        className="font-mono font-bold text-blue-700 hover:underline"
                      >
                        {nb.entry_code}
                      </button>
                      <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[9px] font-semibold uppercase text-slate-600">
                        {nb.status}
                      </span>
                      {nb.sequence_revision_number && (
                        <button
                          type="button"
                          onClick={() => nb.sequence_id && onOpenSequenceInStudio(nb.sequence_id, nb.sequence_revision_number)}
                          className="rounded border border-blue-200 bg-blue-50 px-1.5 py-0.5 font-mono text-[9px] font-semibold text-blue-700 hover:bg-blue-100"
                          title="Open exact pinned sequence revision in DNA Studio"
                        >
                          rev v{nb.sequence_revision_number}
                        </button>
                      )}
                    </div>
                    <div className="truncate text-[11px] font-medium text-slate-800">{nb.title}</div>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="rounded-lg border border-dashed border-slate-300 bg-slate-50 px-3 py-2.5 text-slate-500">
              No notebook entries linked to {selectedEntity.registry_id} yet.
            </div>
          )}
        </section>

        {/* Sequence Revision History */}
        {related && related.sequence_versions.length > 0 && (
          <section className="space-y-2">
            <h3 className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-slate-500">
              <History className="h-3.5 w-3.5 text-blue-600" />
              Linked Sequence Revision History
            </h3>
            <div className="divide-y divide-slate-100 rounded-lg border border-slate-200">
              {related.sequence_versions.map((v) => (
                <div key={v.id} className="flex items-center justify-between px-3 py-2">
                  <div className="min-w-0">
                    <span className="font-mono font-bold text-slate-800">v{v.version_number}</span>
                    {v.is_pinned && (
                      <span className="ml-1.5 rounded bg-blue-100 px-1.5 py-0.5 text-[9px] font-bold uppercase text-blue-700">
                        Pinned
                      </span>
                    )}
                    <div className="truncate text-[11px] text-slate-600">{v.operation_description}</div>
                  </div>
                  <div className="shrink-0 font-mono text-[10px] text-slate-400">
                    {v.length.toLocaleString()} bp
                  </div>
                </div>
              ))}
            </div>
          </section>
        )}
      </div>
    </div>
  );
};
