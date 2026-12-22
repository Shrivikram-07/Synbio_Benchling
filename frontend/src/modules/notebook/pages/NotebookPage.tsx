import React, { useEffect, useState } from 'react';
import {
  BookOpen,
  ChevronLeft,
  ChevronRight,
  FileText,
  LogOut,
  Plus,
  Search,
} from 'lucide-react';
import { useAuthStore } from '../../../store/authStore';
import { useRegistryStore } from '../../../store/registryStore';
import { useNotebookStore } from '../store/notebookStore';
import {
  ENTRY_STATUS_LABELS,
  ENTRY_TYPE_LABELS,
  EntryStatus,
  EntryType,
} from '../types/notebook';
import { AuthGate } from '../components/AuthGate';
import { NotebookEntryEditor } from '../components/NotebookEntryEditor';
import { ProtocolsPage } from './ProtocolsPage';

interface NotebookPageProps {
  initialEntityId?: string | null;
  initialEntryCode?: string | null;
  onConsumeInitialContext: () => void;
  onOpenRegistryEntity: (registryId: string) => void;
  onOpenSequenceRevision: (sequenceId: string, versionNumber?: number | null) => void;
}

const STATUS_BADGE: Record<EntryStatus, string> = {
  draft: 'bg-slate-100 text-slate-600 border-slate-200',
  in_progress: 'bg-blue-50 text-blue-700 border-blue-200',
  completed: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  reviewed: 'bg-indigo-50 text-indigo-700 border-indigo-200',
  archived: 'bg-amber-50 text-amber-700 border-amber-200',
};

const NotebookWorkspace: React.FC<NotebookPageProps> = ({
  initialEntityId,
  initialEntryCode,
  onConsumeInitialContext,
  onOpenRegistryEntity,
  onOpenSequenceRevision,
}) => {
  const { user, logout } = useAuthStore();
  const { projects, loadBootstrap } = useRegistryStore();
  const {
    entries,
    totalEntries,
    offset,
    limit,
    searchQuery,
    filterType,
    filterStatus,
    filterProjectId,
    activeEntry,
    protocols,
    isLoadingList,
    error,
    fetchEntries,
    fetchProtocols,
    openEntry,
    createEntry,
    setActiveEntry,
    setSearchQuery,
    clearError,
  } = useNotebookStore();

  const [tab, setTab] = useState<'entries' | 'protocols'>('entries');
  const [modalOpen, setModalOpen] = useState(false);
  const [newTitle, setNewTitle] = useState('');
  const [newType, setNewType] = useState<EntryType>('experiment');
  const [newProjectId, setNewProjectId] = useState('default_project');
  const [newProtocolId, setNewProtocolId] = useState('');
  const [newLinkedEntity, setNewLinkedEntity] = useState('');
  const [newError, setNewError] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);

  useEffect(() => {
    loadBootstrap();
    fetchProtocols();
    fetchEntries({ offset: 0 });
  }, [loadBootstrap, fetchProtocols, fetchEntries]);

  useEffect(() => {
    if (projects.length > 0 && !projects.some((p) => p.id === newProjectId)) {
      setNewProjectId(projects[0].id);
    }
  }, [projects, newProjectId]);

  useEffect(() => {
    if (initialEntryCode) {
      setTab('entries');
      openEntry(initialEntryCode);
      onConsumeInitialContext();
    } else if (initialEntityId) {
      setTab('entries');
      setNewLinkedEntity(initialEntityId);
      setNewTitle(`Experiment: ${initialEntityId}`);
      setNewType('experiment');
      setModalOpen(true);
      onConsumeInitialContext();
    }
  }, [initialEntityId, initialEntryCode, openEntry, onConsumeInitialContext]);

  useEffect(() => {
    const t = setTimeout(() => {
      fetchEntries({ q: searchQuery, offset: 0 });
    }, 200);
    return () => clearTimeout(t);
  }, [searchQuery, fetchEntries]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newTitle.trim()) return;
    setCreating(true);
    setNewError(null);
    try {
      await createEntry({
        project_id: newProjectId,
        title: newTitle.trim(),
        entry_type: newType,
        protocol_id: newProtocolId || undefined,
        initial_entity_id: newLinkedEntity.trim() || undefined,
      });
      setModalOpen(false);
      setNewTitle('');
      setNewProtocolId('');
      setNewLinkedEntity('');
      setTab('entries');
    } catch (err) {
      setNewError(err instanceof Error ? err.message : 'Failed to create entry');
    } finally {
      setCreating(false);
    }
  };

  const handleUseProtocol = (protocolId: string) => {
    setNewProtocolId(protocolId);
    setNewType('protocol_execution');
    setModalOpen(true);
  };

  const pageStart = totalEntries === 0 ? 0 : offset + 1;
  const pageEnd = Math.min(totalEntries, offset + limit);

  if (tab === 'entries' && activeEntry) {
    return (
      <NotebookEntryEditor
        entry={activeEntry}
        onEntryUpdated={(updated) => {
          setActiveEntry(updated);
          fetchEntries();
        }}
        onReloadEntry={() => openEntry(activeEntry.entry_code)}
        onClose={() => {
          setActiveEntry(null);
          fetchEntries();
        }}
        onOpenRegistryEntity={onOpenRegistryEntity}
        onOpenSequenceRevision={onOpenSequenceRevision}
      />
    );
  }

  return (
    <div className="flex h-full w-full flex-col overflow-hidden bg-slate-50/40">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 bg-white px-6 py-3.5">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-blue-200 bg-blue-50 text-blue-700">
            <BookOpen className="h-4.5 w-4.5" />
          </div>
          <div>
            <h1 className="text-base font-bold text-slate-900">Electronic Lab Notebook</h1>
            <p className="text-xs text-slate-500">
              Structured experiments, versioned protocols &amp; pinned sequence provenance
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <div className="flex rounded-md border border-slate-200 bg-slate-100 p-0.5 text-xs">
            <button
              type="button"
              onClick={() => setTab('entries')}
              className={`rounded px-3 py-1 font-semibold ${
                tab === 'entries' ? 'bg-white text-blue-700 shadow-xs' : 'text-slate-600'
              }`}
            >
              Entries
            </button>
            <button
              type="button"
              onClick={() => setTab('protocols')}
              className={`inline-flex items-center gap-1 rounded px-3 py-1 font-semibold ${
                tab === 'protocols' ? 'bg-white text-blue-700 shadow-xs' : 'text-slate-600'
              }`}
            >
              <FileText className="h-3.5 w-3.5" />
              Protocols
            </button>
          </div>
          <button
            type="button"
            onClick={() => setModalOpen(true)}
            className="inline-flex items-center gap-1.5 rounded-md bg-blue-700 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-blue-800"
          >
            <Plus className="h-3.5 w-3.5" />
            New Entry
          </button>
          {user && (
            <button
              type="button"
              onClick={logout}
              className="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-600 hover:bg-slate-50"
              title={`Signed in as ${user.display_name}`}
            >
              <LogOut className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">{user.display_name.split(' ')[0]}</span>
            </button>
          )}
        </div>
      </div>

      {tab === 'protocols' ? (
        <div className="flex-1 overflow-hidden">
          <ProtocolsPage onUseProtocol={handleUseProtocol} />
        </div>
      ) : (
        <>
          {/* Filters */}
          <div className="flex flex-wrap items-center gap-2 border-b border-slate-200 bg-white px-6 py-2.5 text-xs">
            <div className="relative min-w-[220px] flex-1">
              <Search className="absolute left-3 top-2 h-3.5 w-3.5 text-slate-400" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search by code (NB-00001), title, or summary…"
                className="w-full rounded-md border border-slate-300 bg-slate-50 py-1.5 pl-9 pr-3 focus:border-blue-500 focus:bg-white"
              />
            </div>
            <select
              value={filterProjectId}
              onChange={(e) => fetchEntries({ project_id: e.target.value, offset: 0 })}
              className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5"
            >
              <option value="">All accessible projects</option>
              {projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
            <select
              value={filterType}
              onChange={(e) => fetchEntries({ entry_type: e.target.value as EntryType | '', offset: 0 })}
              className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5"
            >
              <option value="">All entry types</option>
              {Object.entries(ENTRY_TYPE_LABELS).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
            <select
              value={filterStatus}
              onChange={(e) => fetchEntries({ status: e.target.value as EntryStatus | '', offset: 0 })}
              className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5"
            >
              <option value="">All statuses</option>
              {Object.entries(ENTRY_STATUS_LABELS).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
          </div>

          {error && (
            <div className="mx-6 mt-3 flex items-center justify-between rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
              <span>{error}</span>
              <button type="button" onClick={clearError} className="underline">Dismiss</button>
            </div>
          )}

          {/* Entries Table */}
          <div className="flex-1 overflow-auto px-6 py-4">
            <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
              <table className="w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                    <th className="px-4 py-2.5">Code</th>
                    <th className="px-4 py-2.5">Title</th>
                    <th className="px-4 py-2.5">Type</th>
                    <th className="px-4 py-2.5">Status</th>
                    <th className="px-4 py-2.5">Author</th>
                    <th className="px-4 py-2.5 text-right">Links / Results / Files</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {isLoadingList ? (
                    <tr>
                      <td colSpan={6} className="px-4 py-10 text-center text-slate-400">
                        Loading notebook entries…
                      </td>
                    </tr>
                  ) : entries.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="px-4 py-12 text-center text-slate-500">
                        No notebook entries yet. Click <strong>New Entry</strong> to record your first experiment.
                      </td>
                    </tr>
                  ) : (
                    entries.map((entry) => (
                      <tr
                        key={entry.id}
                        onClick={() => openEntry(entry.entry_code)}
                        className="cursor-pointer hover:bg-slate-50"
                      >
                        <td className="px-4 py-3 font-mono font-bold text-blue-700 whitespace-nowrap">
                          {entry.entry_code}
                        </td>
                        <td className="px-4 py-3">
                          <div className="font-semibold text-slate-900">{entry.title}</div>
                          {entry.summary && (
                            <div className="max-w-md truncate text-[11px] text-slate-500">{entry.summary}</div>
                          )}
                        </td>
                        <td className="px-4 py-3 whitespace-nowrap text-slate-600">
                          {ENTRY_TYPE_LABELS[entry.entry_type]}
                        </td>
                        <td className="px-4 py-3 whitespace-nowrap">
                          <span className={`inline-block rounded border px-2 py-0.5 text-[10px] font-bold uppercase ${STATUS_BADGE[entry.status]}`}>
                            {ENTRY_STATUS_LABELS[entry.status]}
                          </span>
                        </td>
                        <td className="px-4 py-3 whitespace-nowrap text-slate-600">
                          {entry.author_name || entry.author_id}
                        </td>
                        <td className="px-4 py-3 text-right font-mono text-[11px] text-slate-600 whitespace-nowrap">
                          {entry.link_count} / {entry.result_count} / {entry.attachment_count}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>

          {/* Pagination */}
          <div className="flex items-center justify-between border-t border-slate-200 bg-white px-6 py-2.5 text-xs text-slate-600">
            <span>
              Showing <strong>{pageStart}–{pageEnd}</strong> of <strong>{totalEntries}</strong>
            </span>
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                disabled={offset === 0}
                onClick={() => fetchEntries({ offset: Math.max(0, offset - limit) })}
                className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2.5 py-1 hover:bg-slate-50 disabled:opacity-40"
              >
                <ChevronLeft className="h-3.5 w-3.5" /> Prev
              </button>
              <button
                type="button"
                disabled={offset + limit >= totalEntries}
                onClick={() => fetchEntries({ offset: offset + limit })}
                className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2.5 py-1 hover:bg-slate-50 disabled:opacity-40"
              >
                Next <ChevronRight className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        </>
      )}

      {/* Create Entry Modal */}
      {modalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/35 p-4">
          <form
            onSubmit={handleCreate}
            className="w-full max-w-md space-y-3.5 rounded-xl border border-slate-200 bg-white p-5 text-xs shadow-xl"
          >
            <h2 className="text-sm font-bold text-slate-900">Create Notebook Entry</h2>
            {newError && (
              <div className="rounded border border-red-200 bg-red-50 px-3 py-2 text-red-700">{newError}</div>
            )}
            <div>
              <label className="mb-1 block font-semibold text-slate-700">Title *</label>
              <input
                type="text"
                required
                value={newTitle}
                onChange={(e) => setNewTitle(e.target.value)}
                placeholder="e.g. PCR Validation of Construct PLS-00001"
                className="w-full rounded border border-slate-300 px-2.5 py-2"
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1 block font-semibold text-slate-700">Entry Type</label>
                <select
                  value={newType}
                  onChange={(e) => setNewType(e.target.value as EntryType)}
                  className="w-full rounded border border-slate-300 bg-white px-2 py-2"
                >
                  {Object.entries(ENTRY_TYPE_LABELS).map(([k, v]) => (
                    <option key={k} value={k}>
                      {v}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="mb-1 block font-semibold text-slate-700">Project</label>
                <select
                  value={newProjectId}
                  onChange={(e) => setNewProjectId(e.target.value)}
                  className="w-full rounded border border-slate-300 bg-white px-2 py-2"
                >
                  {projects.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
                </select>
              </div>
            </div>
            <div>
              <label className="mb-1 block font-semibold text-slate-700">Protocol (optional)</label>
              <select
                value={newProtocolId}
                onChange={(e) => setNewProtocolId(e.target.value)}
                className="w-full rounded border border-slate-300 bg-white px-2 py-2"
              >
                <option value="">None</option>
                {protocols
                  .filter((p) => p.status !== 'archived')
                  .map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.protocol_code} — {p.name} (v{p.version_number})
                    </option>
                  ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block font-semibold text-slate-700">Link Registry Entity (optional)</label>
              <input
                type="text"
                value={newLinkedEntity}
                onChange={(e) => setNewLinkedEntity(e.target.value)}
                placeholder="e.g. PLS-00001 (auto-pins current sequence rev)"
                className="w-full rounded border border-slate-300 px-2.5 py-2 font-mono"
              />
            </div>
            <div className="flex justify-end gap-2 border-t border-slate-100 pt-3">
              <button
                type="button"
                onClick={() => setModalOpen(false)}
                className="rounded border border-slate-300 px-3 py-1.5 font-semibold text-slate-700 hover:bg-slate-50"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={creating}
                className="rounded bg-blue-700 px-4 py-1.5 font-semibold text-white hover:bg-blue-800 disabled:opacity-60"
              >
                Create Entry
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};

export const NotebookPage: React.FC<NotebookPageProps> = (props) => (
  <AuthGate>
    <NotebookWorkspace {...props} />
  </AuthGate>
);
