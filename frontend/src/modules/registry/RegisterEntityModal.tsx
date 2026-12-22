import React, { useEffect, useState } from 'react';
import { X, Loader2 } from 'lucide-react';
import { useRegistryStore } from '../../store/registryStore';
import { dnaApi } from '../../services/api';
import { PlasmidSummary } from '../../types/dna';
import { EntityStatus, EntityType } from '../../types/registry';

interface RegisterEntityModalProps {
  open: boolean;
  onClose: () => void;
}

export const RegisterEntityModal: React.FC<RegisterEntityModalProps> = ({ open, onClose }) => {
  const { schemas, projects, createEntity } = useRegistryStore();

  const [entityType, setEntityType] = useState<EntityType>('plasmid');
  const [name, setName] = useState('');
  const [registryId, setRegistryId] = useState('');
  const [description, setDescription] = useState('');
  const [status, setStatus] = useState<EntityStatus>('registered');
  const [projectId, setProjectId] = useState('');
  const [sequenceId, setSequenceId] = useState('');
  const [tagsInput, setTagsInput] = useState('');
  const [metaValues, setMetaValues] = useState<Record<string, string>>({});

  const [sequenceOptions, setSequenceOptions] = useState<PlasmidSummary[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const activeSchema = schemas.find((s) => s.entity_type === entityType);

  useEffect(() => {
    if (!open) return;
    setFormError(null);
    dnaApi
      .listPlasmidSummaries({ limit: 100, offset: 0 })
      .then((res) => setSequenceOptions(res.items))
      .catch(() => setSequenceOptions([]));
    if (!projectId && projects.length > 0) {
      setProjectId(projects[0].id);
    }
  }, [open, projects, projectId]);

  useEffect(() => {
    setMetaValues({});
  }, [entityType]);

  if (!open) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) {
      setFormError('Entity name is required.');
      return;
    }

    const metadata: Record<string, unknown> = {};
    if (activeSchema) {
      for (const f of activeSchema.fields) {
        const raw = metaValues[f.name]?.trim();
        if (!raw) continue;
        if (f.field_type === 'number') {
          const parsed = Number(raw);
          if (Number.isNaN(parsed)) {
            setFormError(`${f.label} must be a valid number.`);
            return;
          }
          metadata[f.name] = parsed;
        } else if (f.field_type === 'boolean') {
          metadata[f.name] = raw === 'true';
        } else {
          metadata[f.name] = raw;
        }
      }
    }

    setSubmitting(true);
    setFormError(null);
    try {
      await createEntity({
        registry_id: registryId.trim() || undefined,
        name: name.trim(),
        entity_type: entityType,
        schema_name: activeSchema?.schema_name,
        description: description.trim() || undefined,
        status,
        project_id: projectId || undefined,
        sequence_id: sequenceId || undefined,
        entity_metadata: metadata,
        tags: tagsInput
          .split(',')
          .map((t) => t.trim())
          .filter(Boolean),
      });
      setName('');
      setRegistryId('');
      setDescription('');
      setSequenceId('');
      setTagsInput('');
      setMetaValues({});
      onClose();
    } catch (err) {
      setFormError(err instanceof Error ? err.message : 'Failed to register entity');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/35 p-4 backdrop-blur-[1px]">
      <div className="flex max-h-[90vh] w-full max-w-xl flex-col rounded-xl border border-slate-200 bg-white shadow-xl">
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
          <div>
            <h2 className="text-sm font-bold text-slate-900">Register Biological Entity</h2>
            <p className="text-[11px] text-slate-500">
              Links to canonical DNA sequences without duplicating nucleotide data.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-md p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="flex-1 space-y-4 overflow-y-auto px-5 py-4 text-xs">
          {formError && (
            <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-red-700">
              {formError}
            </div>
          )}

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block font-semibold text-slate-700">Entity Type</label>
              <select
                value={entityType}
                onChange={(e) => setEntityType(e.target.value as EntityType)}
                className="w-full rounded-md border border-slate-300 bg-white px-2.5 py-2 text-slate-800"
              >
                {schemas.map((s) => (
                  <option key={s.schema_name} value={s.entity_type}>
                    {s.label} ({s.prefix})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block font-semibold text-slate-700">
                Registry ID <span className="font-normal text-slate-400">(auto if blank)</span>
              </label>
              <input
                type="text"
                value={registryId}
                onChange={(e) => setRegistryId(e.target.value)}
                placeholder={`e.g. ${activeSchema?.prefix ?? 'ENT'}-00042`}
                className="w-full rounded-md border border-slate-300 px-2.5 py-2 font-mono uppercase text-slate-800 placeholder:normal-case"
              />
            </div>
          </div>

          <div>
            <label className="mb-1 block font-semibold text-slate-700">Name *</label>
            <input
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. pUC19-GFP Expression Vector"
              required
              className="w-full rounded-md border border-slate-300 px-2.5 py-2 text-slate-800"
            />
          </div>

          <div>
            <label className="mb-1 block font-semibold text-slate-700">Description</label>
            <textarea
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              rows={2}
              placeholder="Concise scientific summary of this entity..."
              className="w-full rounded-md border border-slate-300 px-2.5 py-2 text-slate-800"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block font-semibold text-slate-700">Status</label>
              <select
                value={status}
                onChange={(e) => setStatus(e.target.value as EntityStatus)}
                className="w-full rounded-md border border-slate-300 bg-white px-2.5 py-2 text-slate-800"
              >
                <option value="draft">Draft</option>
                <option value="registered">Registered</option>
                <option value="verified">Verified</option>
                <option value="archived">Archived</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block font-semibold text-slate-700">Project</label>
              <select
                value={projectId}
                onChange={(e) => setProjectId(e.target.value)}
                className="w-full rounded-md border border-slate-300 bg-white px-2.5 py-2 text-slate-800"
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
            <label className="mb-1 block font-semibold text-slate-700">
              Canonical Sequence Reference <span className="font-normal text-slate-400">(optional)</span>
            </label>
            <select
              value={sequenceId}
              onChange={(e) => setSequenceId(e.target.value)}
              className="w-full rounded-md border border-slate-300 bg-white px-2.5 py-2 text-slate-800"
            >
              <option value="">None (metadata-only entity)</option>
              {sequenceOptions.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name} — {s.length.toLocaleString()} bp ({s.topology})
                </option>
              ))}
            </select>
          </div>

          {activeSchema && activeSchema.fields.length > 0 && (
            <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-3 space-y-2.5">
              <div className="text-[11px] font-bold uppercase tracking-wider text-slate-600">
                Schema Metadata · {activeSchema.schema_name}
              </div>
              <div className="grid grid-cols-2 gap-3">
                {activeSchema.fields.map((field) => (
                  <div key={field.name}>
                    <label className="mb-1 block text-[11px] font-medium text-slate-700">
                      {field.label}
                    </label>
                    {field.field_type === 'select' && field.options ? (
                      <select
                        value={metaValues[field.name] ?? ''}
                        onChange={(e) =>
                          setMetaValues((prev) => ({ ...prev, [field.name]: e.target.value }))
                        }
                        className="w-full rounded-md border border-slate-300 bg-white px-2 py-1.5 text-slate-800"
                      >
                        <option value="">Select…</option>
                        {field.options.map((opt) => (
                          <option key={opt} value={opt}>
                            {opt}
                          </option>
                        ))}
                      </select>
                    ) : (
                      <input
                        type={field.field_type === 'number' ? 'number' : 'text'}
                        step="any"
                        value={metaValues[field.name] ?? ''}
                        onChange={(e) =>
                          setMetaValues((prev) => ({ ...prev, [field.name]: e.target.value }))
                        }
                        className="w-full rounded-md border border-slate-300 bg-white px-2 py-1.5 text-slate-800"
                      />
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

          <div>
            <label className="mb-1 block font-semibold text-slate-700">
              Tags <span className="font-normal text-slate-400">(comma-separated)</span>
            </label>
            <input
              type="text"
              value={tagsInput}
              onChange={(e) => setTagsInput(e.target.value)}
              placeholder="e.g. expression, cloning, benchmark"
              className="w-full rounded-md border border-slate-300 px-2.5 py-2 text-slate-800"
            />
          </div>

          <div className="flex items-center justify-end gap-2 border-t border-slate-200 pt-3">
            <button
              type="button"
              onClick={onClose}
              className="rounded-md border border-slate-300 bg-white px-3.5 py-1.5 font-semibold text-slate-700 hover:bg-slate-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="inline-flex items-center gap-1.5 rounded-md bg-blue-700 px-4 py-1.5 font-semibold text-white hover:bg-blue-800 disabled:opacity-60"
            >
              {submitting && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              Register Entity
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
