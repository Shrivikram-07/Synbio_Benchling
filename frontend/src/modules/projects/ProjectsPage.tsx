import React, { useEffect, useState } from 'react';
import { FolderKanban, Building2, Users, Dna, Database, Plus } from 'lucide-react';
import { useRegistryStore } from '../../store/registryStore';

export const ProjectsPage: React.FC = () => {
  const { organizations, projects, loadBootstrap, createProject, error, clearError } = useRegistryStore();
  const [creating, setCreating] = useState(false);
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    loadBootstrap();
  }, [loadBootstrap]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    setBusy(true);
    try {
      await createProject({ name: name.trim(), description: description.trim() || undefined });
      setName('');
      setDescription('');
      setCreating(false);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex h-full w-full flex-col overflow-auto bg-slate-50/40">
      <div className="flex items-center justify-between border-b border-slate-200 bg-white px-6 py-4">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-blue-200 bg-blue-50 text-blue-700">
            <FolderKanban className="h-4.5 w-4.5" />
          </div>
          <div>
            <h1 className="text-base font-bold text-slate-900">Organizations &amp; Projects</h1>
            <p className="text-xs text-slate-500">
              Research workspace ownership, project memberships, and linked scientific assets
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => setCreating((v) => !v)}
          className="inline-flex items-center gap-1.5 rounded-md bg-blue-700 px-3.5 py-2 text-xs font-semibold text-white hover:bg-blue-800"
        >
          <Plus className="h-3.5 w-3.5" />
          New Project
        </button>
      </div>

      <div className="mx-auto w-full max-w-5xl space-y-6 px-6 py-6 text-xs">
        {error && (
          <div className="flex items-center justify-between rounded-md border border-red-200 bg-red-50 px-3 py-2 text-red-700">
            <span>{error}</span>
            <button type="button" onClick={clearError} className="underline">Dismiss</button>
          </div>
        )}

        {creating && (
          <form onSubmit={handleSubmit} className="space-y-3 rounded-lg border border-blue-200 bg-white p-4">
            <div className="font-bold text-slate-900">Create Research Project</div>
            <input
              type="text"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Project name (e.g. CRISPR Reporter Panel)"
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-slate-800"
            />
            <textarea
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              rows={2}
              placeholder="Scope / scientific objective (optional)"
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-slate-800"
            />
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setCreating(false)}
                className="rounded-md border border-slate-300 px-3 py-1.5 font-semibold text-slate-700 hover:bg-slate-50"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={busy}
                className="rounded-md bg-blue-700 px-4 py-1.5 font-semibold text-white hover:bg-blue-800 disabled:opacity-60"
              >
                Create Project
              </button>
            </div>
          </form>
        )}

        <section className="space-y-2">
          <h2 className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-slate-500">
            <Building2 className="h-3.5 w-3.5 text-slate-400" />
            Organizations ({organizations.length})
          </h2>
          <div className="grid gap-3 sm:grid-cols-2">
            {organizations.map((org) => (
              <div key={org.id} className="rounded-lg border border-slate-200 bg-white p-4">
                <div className="font-bold text-slate-900">{org.name}</div>
                <div className="font-mono text-[11px] text-slate-400">@{org.slug}</div>
                {org.description && <p className="mt-1.5 text-slate-600">{org.description}</p>}
              </div>
            ))}
          </div>
        </section>

        <section className="space-y-2">
          <h2 className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
            Projects ({projects.length})
          </h2>
          <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
            <table className="w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                  <th className="px-4 py-2.5">Project</th>
                  <th className="px-4 py-2.5">Owner</th>
                  <th className="px-4 py-2.5 text-right">Members</th>
                  <th className="px-4 py-2.5 text-right">Sequences</th>
                  <th className="px-4 py-2.5 text-right">Entities</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {projects.map((p) => (
                  <tr key={p.id}>
                    <td className="px-4 py-3">
                      <div className="font-semibold text-slate-900">{p.name}</div>
                      {p.description && <div className="text-[11px] text-slate-500">{p.description}</div>}
                    </td>
                    <td className="px-4 py-3 font-mono text-[11px] text-slate-600">{p.owner_id || '—'}</td>
                    <td className="px-4 py-3 text-right">
                      <span className="inline-flex items-center gap-1 font-mono text-slate-700">
                        <Users className="h-3 w-3 text-slate-400" />
                        {p.member_count}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <span className="inline-flex items-center gap-1 font-mono text-slate-700">
                        <Dna className="h-3 w-3 text-blue-600" />
                        {p.sequence_count}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <span className="inline-flex items-center gap-1 font-mono text-slate-700">
                        <Database className="h-3 w-3 text-blue-600" />
                        {p.entity_count}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </div>
    </div>
  );
};
