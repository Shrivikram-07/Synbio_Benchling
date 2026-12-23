import React, { useEffect, useState } from 'react';
import { Building2, Database, Dna, FolderKanban, Loader2, Plus, Users, X } from 'lucide-react';
import { useRegistryStore } from '../../store/registryStore';

export const ProjectsPage: React.FC = () => {
  const { organizations, projects, loadBootstrap, createProject, error, clearError } =
    useRegistryStore();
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
    <div className="sx-page">
      <div className="sx-header">
        <div className="flex items-center gap-3 min-w-0">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-blue-200 bg-blue-50 text-blue-700">
            <FolderKanban className="h-4.5 w-4.5" />
          </div>
          <div className="min-w-0">
            <h1 className="text-base font-bold tracking-tight text-slate-900">
              Organizations &amp; Projects
            </h1>
            <p className="text-xs text-slate-500">
              Research workspace ownership, project memberships, and linked scientific assets
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => setCreating((v) => !v)}
          className="sx-btn-primary"
        >
          {creating ? <X className="h-3.5 w-3.5" /> : <Plus className="h-3.5 w-3.5" />}
          {creating ? 'Close' : 'New Project'}
        </button>
      </div>

      <div className="mx-auto w-full max-w-6xl space-y-6 px-4 py-5 text-xs sm:px-6 sm:py-6">
        {error && (
          <div
            role="alert"
            className="flex items-center justify-between gap-3 rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-red-700"
          >
            <span>{error}</span>
            <button type="button" onClick={clearError} className="font-semibold underline">
              Dismiss
            </button>
          </div>
        )}

        {creating && (
          <form
            onSubmit={handleSubmit}
            className="sx-card sx-animate-in space-y-4 border-blue-200 p-5"
          >
            <div>
              <h2 className="text-sm font-bold text-slate-900">Create Research Project</h2>
              <p className="text-[11px] text-slate-500">
                Isolates sequences, Registry entities, ELN entries, inventory samples, and workflow runs.
              </p>
            </div>
            <div className="space-y-3">
              <div>
                <label className="mb-1 block text-[11px] font-semibold text-slate-700">
                  Project Name <span className="text-red-500">*</span>
                </label>
                <input
                  type="text"
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Project name (e.g. CRISPR Reporter Panel)"
                  className="sx-input"
                />
              </div>
              <div>
                <label className="mb-1 block text-[11px] font-semibold text-slate-700">
                  Description
                </label>
                <textarea
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  rows={2}
                  placeholder="Scope / scientific objective (optional)"
                  className="sx-input resize-none"
                />
              </div>
            </div>
            <div className="flex flex-wrap justify-end gap-2 border-t border-slate-100 pt-3">
              <button
                type="button"
                onClick={() => setCreating(false)}
                className="sx-btn-secondary"
              >
                Cancel
              </button>
              <button type="submit" disabled={busy} className="sx-btn-primary">
                {busy && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                Create Project
              </button>
            </div>
          </form>
        )}

        <section className="space-y-2.5">
          <h2 className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-slate-500">
            <Building2 className="h-3.5 w-3.5 text-slate-400" />
            Organizations ({organizations.length})
          </h2>
          {organizations.length === 0 ? (
            <div className="sx-card px-4 py-8 text-center text-slate-400">
              No organizations available yet.
            </div>
          ) : (
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {organizations.map((org) => (
                <div key={org.id} className="sx-card p-4">
                  <div className="flex items-center gap-2.5">
                    <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-slate-100 text-slate-600">
                      <Building2 className="h-4 w-4" />
                    </div>
                    <div className="min-w-0">
                      <div className="truncate font-bold text-slate-900">{org.name}</div>
                      <div className="font-mono-sci truncate text-[11px] text-slate-400">
                        @{org.slug}
                      </div>
                    </div>
                  </div>
                  {org.description && (
                    <p className="mt-2.5 text-[11px] leading-relaxed text-slate-600">
                      {org.description}
                    </p>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>

        <section className="space-y-2.5">
          <h2 className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
            Projects ({projects.length})
          </h2>
          <div className="sx-card overflow-hidden">
            <div className="sx-table-wrap">
              <table className="w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                    <th className="px-4 py-3">Project</th>
                    <th className="px-4 py-3">Owner</th>
                    <th className="px-4 py-3 text-right">Members</th>
                    <th className="px-4 py-3 text-right">Sequences</th>
                    <th className="px-4 py-3 text-right">Entities</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {projects.length === 0 ? (
                    <tr>
                      <td colSpan={5} className="px-4 py-10 text-center text-slate-400">
                        No projects yet. Click <strong>New Project</strong> to create one.
                      </td>
                    </tr>
                  ) : (
                    projects.map((p) => (
                      <tr key={p.id} className="transition-colors hover:bg-slate-50/80">
                        <td className="min-w-[220px] px-4 py-3.5">
                          <div className="font-semibold text-slate-900">{p.name}</div>
                          {p.description && (
                            <div className="mt-0.5 max-w-md text-[11px] text-slate-500">
                              {p.description}
                            </div>
                          )}
                        </td>
                        <td className="font-mono-sci whitespace-nowrap px-4 py-3.5 text-[11px] text-slate-600">
                          {p.owner_id || '—'}
                        </td>
                        <td className="whitespace-nowrap px-4 py-3.5 text-right">
                          <span className="font-mono-sci inline-flex items-center gap-1 text-slate-700">
                            <Users className="h-3.5 w-3.5 text-slate-400" />
                            {p.member_count}
                          </span>
                        </td>
                        <td className="whitespace-nowrap px-4 py-3.5 text-right">
                          <span className="font-mono-sci inline-flex items-center gap-1 text-slate-700">
                            <Dna className="h-3.5 w-3.5 text-blue-600" />
                            {p.sequence_count}
                          </span>
                        </td>
                        <td className="whitespace-nowrap px-4 py-3.5 text-right">
                          <span className="font-mono-sci inline-flex items-center gap-1 text-slate-700">
                            <Database className="h-3.5 w-3.5 text-blue-600" />
                            {p.entity_count}
                          </span>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </section>
      </div>
    </div>
  );
};
