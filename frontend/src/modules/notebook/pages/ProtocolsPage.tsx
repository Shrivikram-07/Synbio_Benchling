import React, { useEffect, useState } from 'react';
import { Archive, Copy, FileText, History, Plus, Save } from 'lucide-react';
import { Protocol, ProtocolStatus, ProtocolVersion } from '../types/notebook';
import { notebookApi } from '../services/notebookApi';
import { useNotebookStore } from '../store/notebookStore';

export const ProtocolsPage: React.FC<{ onUseProtocol: (protocolId: string) => void }> = ({
  onUseProtocol,
}) => {
  const { protocols, fetchProtocols } = useNotebookStore();
  const [selected, setSelected] = useState<Protocol | null>(null);
  const [versions, setVersions] = useState<ProtocolVersion[]>([]);
  const [creating, setCreating] = useState(false);

  const [name, setName] = useState('');
  const [category, setCategory] = useState('');
  const [description, setDescription] = useState('');
  const [stepsText, setStepsText] = useState('');
  const [status, setStatus] = useState<ProtocolStatus>('active');
  const [changeDesc, setChangeDesc] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    fetchProtocols();
  }, [fetchProtocols]);

  const loadProtocolDetail = async (p: Protocol) => {
    setSelected(p);
    setCreating(false);
    setName(p.name);
    setCategory(p.category || '');
    setDescription(p.description || '');
    setStepsText(((p.content?.steps as string[]) || []).join('\n'));
    setStatus(p.status);
    setChangeDesc('');
    try {
      setVersions(await notebookApi.listProtocolVersions(p.protocol_code));
    } catch {
      setVersions([]);
    }
  };

  const startNew = () => {
    setSelected(null);
    setCreating(true);
    setName('');
    setCategory('PCR');
    setDescription('');
    setStepsText('');
    setStatus('active');
    setVersions([]);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const steps = stepsText
      .split('\n')
      .map((s) => s.trim())
      .filter(Boolean);
    try {
      if (creating) {
        const created = await notebookApi.createProtocol({
          name: name.trim(),
          category: category.trim() || undefined,
          description: description.trim() || undefined,
          status,
          content: { steps },
        });
        await fetchProtocols();
        await loadProtocolDetail(created);
      } else if (selected) {
        const updated = await notebookApi.updateProtocol(selected.protocol_code, {
          name: name.trim(),
          category: category.trim() || undefined,
          description: description.trim() || undefined,
          status,
          content: { steps },
          change_description: changeDesc.trim() || undefined,
        });
        await fetchProtocols();
        await loadProtocolDetail(updated);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save protocol');
    } finally {
      setBusy(false);
    }
  };

  const handleDuplicate = async (p: Protocol) => {
    setError(null);
    try {
      const dup = await notebookApi.duplicateProtocol(p.protocol_code);
      await fetchProtocols();
      await loadProtocolDetail(dup);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to duplicate');
    }
  };

  const handleArchive = async (p: Protocol) => {
    setError(null);
    try {
      const arch = await notebookApi.archiveProtocol(p.protocol_code);
      await fetchProtocols();
      await loadProtocolDetail(arch);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to archive');
    }
  };

  return (
    <div className="flex h-full w-full min-w-0 flex-col overflow-hidden md:flex-row">
      {/* List */}
      <div className="flex max-h-[42vh] w-full shrink-0 flex-col border-b border-slate-200 bg-white md:max-h-none md:w-80 md:border-b-0 md:border-r">
        <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
          <span className="text-xs font-bold uppercase tracking-wider text-slate-600">
            Protocols ({protocols.length})
          </span>
          <button
            type="button"
            onClick={startNew}
            className="inline-flex items-center gap-1 rounded bg-blue-700 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-blue-800"
          >
            <Plus className="h-3 w-3" />
            New
          </button>
        </div>
        <div className="flex-1 divide-y divide-slate-100 overflow-y-auto">
          {protocols.length === 0 ? (
            <div className="px-4 py-8 text-center text-xs text-slate-400">
              No protocols yet. Create your first reusable protocol template.
            </div>
          ) : (
            protocols.map((p) => (
              <button
                key={p.id}
                type="button"
                onClick={() => loadProtocolDetail(p)}
                className={`w-full px-4 py-3 text-left transition-colors ${
                  selected?.id === p.id ? 'bg-blue-50/70' : 'hover:bg-slate-50'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-[10px] font-bold text-blue-700">{p.protocol_code}</span>
                  <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[9px] text-slate-600">
                    v{p.version_number} · {p.status}
                  </span>
                </div>
                <div className="mt-0.5 truncate text-xs font-semibold text-slate-900">{p.name}</div>
                {p.category && <div className="text-[10px] text-slate-500">{p.category}</div>}
              </button>
            ))
          )}
        </div>
      </div>

      {/* Editor */}
      <div className="flex-1 overflow-y-auto bg-slate-50/40 p-6 text-xs">
        {!creating && !selected ? (
          <div className="flex h-full flex-col items-center justify-center text-slate-400">
            <FileText className="mb-2 h-8 w-8 text-slate-300" />
            <p>Select a protocol to inspect/edit, or create a new versioned template.</p>
          </div>
        ) : (
          <div className="mx-auto max-w-2xl space-y-5">
            {error && (
              <div className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-red-700">{error}</div>
            )}
            <form onSubmit={handleSave} className="space-y-4 rounded-xl border border-slate-200 bg-white p-5">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-bold text-slate-900">
                  {creating ? 'Create Protocol Template' : `${selected!.protocol_code} · v${selected!.version_number}`}
                </h2>
                {selected && (
                  <div className="flex items-center gap-1.5">
                    <button
                      type="button"
                      onClick={() => onUseProtocol(selected.id)}
                      className="rounded bg-blue-700 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-blue-800"
                    >
                      Use in Entry
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDuplicate(selected)}
                      className="rounded border border-slate-300 p-1.5 text-slate-600 hover:bg-slate-50"
                      title="Duplicate protocol"
                    >
                      <Copy className="h-3.5 w-3.5" />
                    </button>
                    {selected.status !== 'archived' && (
                      <button
                        type="button"
                        onClick={() => handleArchive(selected)}
                        className="rounded border border-amber-200 p-1.5 text-amber-700 hover:bg-amber-50"
                        title="Archive protocol"
                      >
                        <Archive className="h-3.5 w-3.5" />
                      </button>
                    )}
                  </div>
                )}
              </div>

              <div className="grid grid-cols-3 gap-3">
                <div className="col-span-2">
                  <label className="mb-1 block font-semibold text-slate-700">Name *</label>
                  <input
                    required
                    disabled={selected?.status === 'archived'}
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    className="w-full rounded border border-slate-300 px-2.5 py-1.5 disabled:bg-slate-50"
                  />
                </div>
                <div>
                  <label className="mb-1 block font-semibold text-slate-700">Category</label>
                  <input
                    disabled={selected?.status === 'archived'}
                    value={category}
                    onChange={(e) => setCategory(e.target.value)}
                    placeholder="PCR / Gibson / MiniPrep"
                    className="w-full rounded border border-slate-300 px-2.5 py-1.5 disabled:bg-slate-50"
                  />
                </div>
              </div>

              <div>
                <label className="mb-1 block font-semibold text-slate-700">Description</label>
                <textarea
                  rows={2}
                  disabled={selected?.status === 'archived'}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  className="w-full rounded border border-slate-300 px-2.5 py-1.5 disabled:bg-slate-50"
                />
              </div>

              <div>
                <label className="mb-1 block font-semibold text-slate-700">
                  Procedure Steps <span className="font-normal text-slate-400">(one per line)</span>
                </label>
                <textarea
                  rows={6}
                  disabled={selected?.status === 'archived'}
                  value={stepsText}
                  onChange={(e) => setStepsText(e.target.value)}
                  placeholder={'Prepare master mix on ice\nDenature at 98°C for 30 s\nRun 30 cycles'}
                  className="w-full rounded border border-slate-300 px-2.5 py-1.5 font-mono text-[11px] disabled:bg-slate-50"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="mb-1 block font-semibold text-slate-700">Status</label>
                  <select
                    disabled={selected?.status === 'archived'}
                    value={status}
                    onChange={(e) => setStatus(e.target.value as ProtocolStatus)}
                    className="w-full rounded border border-slate-300 bg-white px-2.5 py-1.5 disabled:bg-slate-50"
                  >
                    <option value="draft">Draft</option>
                    <option value="active">Active</option>
                    <option value="archived">Archived</option>
                  </select>
                </div>
                {!creating && selected?.status !== 'archived' && (
                  <div>
                    <label className="mb-1 block font-semibold text-slate-700">Change Note</label>
                    <input
                      value={changeDesc}
                      onChange={(e) => setChangeDesc(e.target.value)}
                      placeholder="Why this version changed"
                      className="w-full rounded border border-slate-300 px-2.5 py-1.5"
                    />
                  </div>
                )}
              </div>

              {selected?.status !== 'archived' && (
                <div className="flex justify-end">
                  <button
                    type="submit"
                    disabled={busy}
                    className="inline-flex items-center gap-1.5 rounded bg-blue-700 px-4 py-1.5 font-semibold text-white hover:bg-blue-800 disabled:opacity-60"
                  >
                    <Save className="h-3.5 w-3.5" />
                    {creating ? 'Create Protocol' : 'Save New Version'}
                  </button>
                </div>
              )}
            </form>

            {versions.length > 0 && (
              <div className="rounded-xl border border-slate-200 bg-white">
                <div className="flex items-center gap-1.5 border-b border-slate-200 px-4 py-2.5 text-[11px] font-bold uppercase tracking-wider text-slate-500">
                  <History className="h-3.5 w-3.5 text-blue-600" />
                  Protocol Version History
                </div>
                <div className="divide-y divide-slate-100">
                  {versions.map((v) => (
                    <div key={v.id} className="flex items-center justify-between px-4 py-2.5">
                      <div>
                        <span className="font-mono font-bold text-slate-800">v{v.version_number}</span>
                        <span className="ml-2 text-slate-600">{v.change_description || v.name_snapshot}</span>
                      </div>
                      <span className="text-[10px] text-slate-400">
                        {v.created_at ? new Date(v.created_at).toLocaleString() : ''}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
};
