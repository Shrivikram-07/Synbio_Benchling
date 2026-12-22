import React, { useEffect, useState } from 'react';
import { Dna, ExternalLink, Link2, Plus, Trash2 } from 'lucide-react';
import { LINK_ROLE_LABELS, LinkRelationshipType, NotebookLink } from '../types/notebook';
import { notebookApi } from '../services/notebookApi';
import { registryApi } from '../../../services/registryApi';
import { RegistryEntitySummary } from '../../../types/registry';

interface ScientificRecordLinksProps {
  entryId: string;
  links: NotebookLink[];
  locked: boolean;
  onChanged: () => Promise<void>;
  onOpenRegistryEntity: (registryId: string) => void;
  onOpenSequenceRevision: (sequenceId: string, versionNumber?: number | null) => void;
}

export const ScientificRecordLinks: React.FC<ScientificRecordLinksProps> = ({
  entryId,
  links,
  locked,
  onChanged,
  onOpenRegistryEntity,
  onOpenSequenceRevision,
}) => {
  const [entities, setEntities] = useState<RegistryEntitySummary[]>([]);
  const [selectedEntity, setSelectedEntity] = useState('');
  const [role, setRole] = useState<LinkRelationshipType>('construct');
  const [pinnedRev, setPinnedRev] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    registryApi
      .listEntities({ limit: 100, offset: 0 })
      .then((res) => setEntities(res.items))
      .catch(() => setEntities([]));
  }, []);

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedEntity.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const code = selectedEntity.trim().toUpperCase();
      if (code.startsWith('SMP-')) {
        await notebookApi.addLink(entryId, {
          sample_id: code,
          relationship_type: 'sample',
        });
      } else {
        await notebookApi.addLink(entryId, {
          registry_entity_id: selectedEntity.trim(),
          relationship_type: role,
          sequence_revision_number: pinnedRev ? Number(pinnedRev) : undefined,
        });
      }
      setSelectedEntity('');
      setPinnedRev('');
      await onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to link entity');
    } finally {
      setBusy(false);
    }
  };

  const handleDelete = async (linkId: string) => {
    setError(null);
    try {
      await notebookApi.deleteLink(entryId, linkId);
      await onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to remove link');
    }
  };

  return (
    <div className="space-y-2.5 text-xs">
      {error && (
        <div className="rounded border border-red-200 bg-red-50 px-2.5 py-1.5 text-red-700">{error}</div>
      )}

      {!locked && (
        <form onSubmit={handleAdd} className="space-y-2 rounded-lg border border-slate-200 bg-slate-50 p-2.5">
          <div className="grid grid-cols-2 gap-1.5">
            <input
              list="nb-registry-entities"
              value={selectedEntity}
              onChange={(e) => setSelectedEntity(e.target.value)}
              placeholder="PLS-00001 or SMP-00001"
              className="rounded border border-slate-300 bg-white px-2 py-1 font-mono text-[11px]"
            />
            <datalist id="nb-registry-entities">
              {entities.map((ent) => (
                <option key={ent.id} value={ent.registry_id}>
                  {ent.name}
                </option>
              ))}
            </datalist>
            <select
              value={role}
              onChange={(e) => setRole(e.target.value as LinkRelationshipType)}
              className="rounded border border-slate-300 bg-white px-1.5 py-1 text-[11px]"
            >
              {Object.entries(LINK_ROLE_LABELS).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
          </div>
          <div className="flex items-center gap-1.5">
            <input
              type="number"
              min={1}
              value={pinnedRev}
              onChange={(e) => setPinnedRev(e.target.value)}
              placeholder="Pin rev # (auto=latest)"
              className="flex-1 rounded border border-slate-300 bg-white px-2 py-1 text-[11px]"
            />
            <button
              type="submit"
              disabled={busy || !selectedEntity.trim()}
              className="inline-flex items-center gap-1 rounded bg-blue-700 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-blue-800 disabled:opacity-50"
            >
              <Plus className="h-3 w-3" />
              Link
            </button>
          </div>
        </form>
      )}

      {links.length === 0 ? (
        <div className="text-[11px] text-slate-400">No linked constructs, primers, or sequences.</div>
      ) : (
        <div className="space-y-1.5">
          {links.map((l) => {
            const isOutdated =
              l.sequence_revision_number &&
              l.latest_sequence_version &&
              l.sequence_revision_number < l.latest_sequence_version;
            return (
              <div key={l.id} className="rounded-md border border-slate-200 bg-white p-2.5 space-y-1.5">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[9px] font-bold uppercase text-slate-600">
                        {LINK_ROLE_LABELS[l.relationship_type]}
                      </span>
                      {l.sample_code && (
                        <span className="rounded border border-emerald-200 bg-emerald-50 px-1.5 py-0.5 font-mono text-[10px] font-bold text-emerald-700">
                          {l.sample_code}
                        </span>
                      )}
                      {l.registry_code && (
                        <button
                          type="button"
                          onClick={() => onOpenRegistryEntity(l.registry_code!)}
                          className="inline-flex items-center gap-0.5 font-mono text-[11px] font-bold text-blue-700 hover:underline"
                        >
                          {l.registry_code}
                          <ExternalLink className="h-2.5 w-2.5" />
                        </button>
                      )}
                    </div>
                    <div className="mt-0.5 truncate font-medium text-slate-800">
                      {l.registry_name || l.sequence_name || l.target_entry_title || l.target_entry_code}
                    </div>
                  </div>
                  {!locked && (
                    <button
                      type="button"
                      onClick={() => handleDelete(l.id)}
                      className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600"
                      title="Remove link"
                    >
                      <Trash2 className="h-3 w-3" />
                    </button>
                  )}
                </div>

                {l.sequence_id && (
                  <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
                    <button
                      type="button"
                      onClick={() => onOpenSequenceRevision(l.sequence_id!, l.sequence_revision_number)}
                      className="inline-flex items-center gap-1 rounded border border-blue-200 bg-blue-50 px-2 py-0.5 text-[10px] font-semibold text-blue-700 hover:bg-blue-100"
                    >
                      <Dna className="h-3 w-3" />
                      Open rev {l.sequence_revision_number ? `v${l.sequence_revision_number}` : 'current'}
                    </button>
                    {isOutdated && (
                      <button
                        type="button"
                        onClick={() => onOpenSequenceRevision(l.sequence_id!, null)}
                        className="inline-flex items-center gap-1 rounded border border-amber-200 bg-amber-50 px-2 py-0.5 text-[10px] font-medium text-amber-800 hover:bg-amber-100"
                      >
                        <Link2 className="h-2.5 w-2.5" />
                        Latest v{l.latest_sequence_version}
                      </button>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
