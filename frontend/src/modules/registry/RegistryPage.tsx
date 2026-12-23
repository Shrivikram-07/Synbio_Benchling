import React, { useEffect, useState } from 'react';
import {
  ChevronLeft,
  ChevronRight,
  Database,
  Dna,
  Plus,
  Search,
} from 'lucide-react';
import { useRegistryStore } from '../../store/registryStore';
import { ENTITY_TYPE_LABELS, EntityStatus, EntityType } from '../../types/registry';
import { EntityDetailPanel } from './EntityDetailPanel';
import { RegisterEntityModal } from './RegisterEntityModal';

interface RegistryPageProps {
  onOpenSequenceInStudio: (sequenceId: string, versionNumber?: number | null) => void;
  onCreateExperiment?: (registryId: string) => void;
  onOpenNotebookEntry?: (entryCode: string) => void;
  onCreateSample?: (registryId: string) => void;
  onOpenSample?: (sampleCode: string) => void;
  initialSelectedEntityId?: string | null;
  onConsumeInitialEntity?: () => void;
}

const STATUS_BADGE: Record<EntityStatus, string> = {
  draft: 'bg-slate-100 text-slate-600 border-slate-200',
  registered: 'bg-blue-50 text-blue-700 border-blue-200',
  verified: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  archived: 'bg-amber-50 text-amber-700 border-amber-200',
};

export const RegistryPage: React.FC<RegistryPageProps> = ({
  onOpenSequenceInStudio,
  onCreateExperiment,
  onOpenNotebookEntry,
  onCreateSample,
  onOpenSample,
  initialSelectedEntityId,
  onConsumeInitialEntity,
}) => {
  const {
    entities,
    totalEntities,
    offset,
    limit,
    searchQuery,
    filterType,
    filterStatus,
    selectedEntityId,
    isLoadingList,
    error,
    loadBootstrap,
    fetchEntities,
    selectEntity,
    setSearchQuery,
    clearError,
  } = useRegistryStore();

  const [modalOpen, setModalOpen] = useState(false);

  useEffect(() => {
    loadBootstrap();
    fetchEntities({ offset: 0 });
  }, [loadBootstrap, fetchEntities]);

  useEffect(() => {
    if (initialSelectedEntityId) {
      selectEntity(initialSelectedEntityId);
      onConsumeInitialEntity?.();
    }
  }, [initialSelectedEntityId, selectEntity, onConsumeInitialEntity]);

  useEffect(() => {
    const t = setTimeout(() => {
      fetchEntities({ q: searchQuery, offset: 0 });
    }, 200);
    return () => clearTimeout(t);
  }, [searchQuery, fetchEntities]);

  const pageStart = totalEntities === 0 ? 0 : offset + 1;
  const pageEnd = Math.min(totalEntities, offset + limit);

  return (
    <div className="flex h-full w-full min-w-0 flex-col overflow-hidden bg-[var(--sx-canvas)] lg:flex-row">
      {/* Main list column */}
      <div className="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden">
        {/* Page Header */}
        <div className="sx-header">
          <div className="flex min-w-0 items-center gap-3">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-blue-200 bg-blue-50 text-blue-700">
              <Database className="h-4.5 w-4.5" />
            </div>
            <div className="min-w-0">
              <h1 className="text-base font-bold tracking-tight text-slate-900">Biological Registry</h1>
              <p className="truncate text-xs text-slate-500">
                Canonical plasmids, constructs, primers, proteins &amp; biological lineage
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setModalOpen(true)}
            className="sx-btn-primary shrink-0"
          >
            <Plus className="h-3.5 w-3.5" />
            Register Entity
          </button>
        </div>

        {/* Search & Filter Toolbar */}
        <div className="flex flex-wrap items-center gap-2 border-b border-slate-200 bg-white px-4 py-2.5 sm:px-6">
          <div className="relative min-w-[200px] flex-1">
            <Search className="absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search by ID (PLS-00001), name, or description…"
              className="sx-input bg-slate-50 pl-9 focus:bg-white"
            />
          </div>
          <select
            value={filterType}
            onChange={(e) => fetchEntities({ entity_type: e.target.value as EntityType | '', offset: 0 })}
            className="sx-input w-auto min-w-[120px] py-1.5"
          >
            <option value="">All types</option>
            {Object.entries(ENTITY_TYPE_LABELS).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
          <select
            value={filterStatus}
            onChange={(e) => fetchEntities({ status: e.target.value as EntityStatus | '', offset: 0 })}
            className="sx-input w-auto min-w-[120px] py-1.5"
          >
            <option value="">All statuses</option>
            <option value="draft">Draft</option>
            <option value="registered">Registered</option>
            <option value="verified">Verified</option>
            <option value="archived">Archived</option>
          </select>
        </div>

        {error && (
          <div role="alert" className="mx-4 mt-3 flex items-center justify-between gap-2 rounded-xl border border-red-200 bg-red-50 px-3.5 py-2 text-xs text-red-700 sm:mx-6">
            <span>{error}</span>
            <button type="button" onClick={clearError} className="font-semibold underline">
              Dismiss
            </button>
          </div>
        )}

        {/* Table */}
        <div className="flex-1 overflow-auto px-4 py-4 sm:px-6">
          <div className="sx-card overflow-hidden">
            <div className="sx-table-wrap">
            <table className="w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                  <th className="px-4 py-2.5">Registry ID</th>
                  <th className="px-4 py-2.5">Name</th>
                  <th className="px-4 py-2.5">Type</th>
                  <th className="px-4 py-2.5">Status</th>
                  <th className="px-4 py-2.5">Canonical Sequence</th>
                  <th className="px-4 py-2.5 text-right">Links</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {isLoadingList ? (
                  <tr>
                    <td colSpan={6} className="px-4 py-10 text-center text-slate-400">
                      Loading registry entities…
                    </td>
                  </tr>
                ) : entities.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="px-4 py-12 text-center text-slate-500">
                      No matching registry entities found. Click <strong>Register Entity</strong> to create one.
                    </td>
                  </tr>
                ) : (
                  entities.map((ent) => {
                    const active = selectedEntityId === ent.registry_id;
                    return (
                      <tr
                        key={ent.id}
                        onClick={() => selectEntity(ent.registry_id)}
                        className={`cursor-pointer transition-colors ${
                          active ? 'bg-blue-50/70' : 'hover:bg-slate-50'
                        }`}
                      >
                        <td className="px-4 py-3 font-mono font-bold text-blue-700 whitespace-nowrap">
                          {ent.registry_id}
                        </td>
                        <td className="px-4 py-3">
                          <div className="font-semibold text-slate-900">{ent.name}</div>
                          {ent.description && (
                            <div className="max-w-xs truncate text-[11px] text-slate-500">
                              {ent.description}
                            </div>
                          )}
                        </td>
                        <td className="px-4 py-3 whitespace-nowrap text-slate-700">
                          {ENTITY_TYPE_LABELS[ent.entity_type]}
                        </td>
                        <td className="px-4 py-3 whitespace-nowrap">
                          <span className={`inline-block rounded border px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide ${STATUS_BADGE[ent.status]}`}>
                            {ent.status}
                          </span>
                        </td>
                        <td className="px-4 py-3 whitespace-nowrap">
                          {ent.sequence_id ? (
                            <span className="inline-flex items-center gap-1.5 font-mono text-[11px] text-slate-700">
                              <Dna className="h-3 w-3 text-blue-600" />
                              {ent.sequence_name || ent.sequence_id}
                              {ent.sequence_length ? (
                                <span className="text-slate-400">
                                  ({ent.sequence_length.toLocaleString()} bp{ent.sequence_version_number ? ` · v${ent.sequence_version_number}` : ''})
                                </span>
                              ) : null}
                            </span>
                          ) : (
                            <span className="text-slate-400">—</span>
                          )}
                        </td>
                        <td className="px-4 py-3 text-right font-mono text-slate-600">
                          {ent.relationship_count}
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
            </div>
          </div>
        </div>

        {/* Pagination Footer */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 bg-white px-4 py-2.5 text-xs text-slate-600 sm:px-6">
          <span>
            Showing <strong>{pageStart}–{pageEnd}</strong> of <strong>{totalEntities}</strong>
          </span>
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              disabled={offset === 0}
              onClick={() => fetchEntities({ offset: Math.max(0, offset - limit) })}
              className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2.5 py-1 hover:bg-slate-50 disabled:opacity-40"
            >
              <ChevronLeft className="h-3.5 w-3.5" />
              Prev
            </button>
            <button
              type="button"
              disabled={offset + limit >= totalEntities}
              onClick={() => fetchEntities({ offset: offset + limit })}
              className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2.5 py-1 hover:bg-slate-50 disabled:opacity-40"
            >
              Next
              <ChevronRight className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      </div>

      {/* Detail Drawer */}
      {selectedEntityId && (
        <div className="fixed inset-x-0 bottom-0 top-12 z-40 w-full overflow-hidden bg-white shadow-2xl md:inset-x-auto md:right-0 md:top-0 md:w-[420px] md:border-l md:border-slate-200 lg:static lg:z-auto lg:h-full lg:w-[460px] lg:max-w-[46vw] lg:shrink-0 lg:shadow-none">
          <EntityDetailPanel
            onOpenSequenceInStudio={onOpenSequenceInStudio}
            onCreateExperiment={onCreateExperiment}
            onOpenNotebookEntry={onOpenNotebookEntry}
            onCreateSample={onCreateSample}
            onOpenSample={onOpenSample}
            onClose={() => selectEntity(null)}
          />
        </div>
      )}

      <RegisterEntityModal open={modalOpen} onClose={() => setModalOpen(false)} />
    </div>
  );
};
