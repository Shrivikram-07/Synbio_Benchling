import React, { useEffect, useState } from 'react';
import { X, Loader2 } from 'lucide-react';
import { inventoryApi } from '../services/inventoryApi';
import { InventoryLocation, SAMPLE_TYPE_LABELS, SampleType } from '../types/inventory';
import { ProjectDTO } from '../../../types/registry';

interface SampleFormProps {
  open: boolean;
  projects: ProjectDTO[];
  locations: InventoryLocation[];
  initialRegistryEntityId?: string | null;
  onClose: () => void;
  onCreated: (sampleCode: string) => void;
}

export const SampleForm: React.FC<SampleFormProps> = ({
  open,
  projects,
  locations,
  initialRegistryEntityId,
  onClose,
  onCreated,
}) => {
  const [name, setName] = useState('');
  const [sampleType, setSampleType] = useState<SampleType>('plasmid');
  const [projectId, setProjectId] = useState('default_project');
  const [registryCode, setRegistryCode] = useState('');
  const [locationId, setLocationId] = useState('');
  const [quantity, setQuantity] = useState('100');
  const [quantityUnit, setQuantityUnit] = useState('uL');
  const [concentration, setConcentration] = useState('');
  const [concentrationUnit, setConcentrationUnit] = useState('ng/uL');
  const [tempC, setTempC] = useState('-20');
  const [description, setDescription] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!open) return;
    setError(null);
    if (projects.length > 0 && !projects.some((p) => p.id === projectId)) {
      setProjectId(projects[0].id);
    }
    if (initialRegistryEntityId) {
      setRegistryCode(initialRegistryEntityId);
      if (!name) setName(`${initialRegistryEntityId} Stock`);
    }
  }, [open, projects, projectId, initialRegistryEntityId, name]);

  if (!open) return null;

  const activeLocations = locations.filter((l) => l.status === 'active');

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const qtyNum = Number(quantity);
    if (Number.isNaN(qtyNum) || qtyNum < 0) {
      setError('Quantity must be a non-negative number.');
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const created = await inventoryApi.createSample({
        project_id: projectId,
        registry_entity_id: registryCode.trim() || undefined,
        sample_type: sampleType,
        name: name.trim(),
        description: description.trim() || undefined,
        current_location_id: locationId || null,
        quantity: qtyNum,
        quantity_unit: quantityUnit.trim() || 'uL',
        concentration: concentration ? Number(concentration) : undefined,
        concentration_unit: concentration ? concentrationUnit : undefined,
        storage_temperature_c: tempC ? Number(tempC) : undefined,
      });
      setName('');
      setDescription('');
      setRegistryCode('');
      setConcentration('');
      onCreated(created.sample_code);
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create sample');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/35 p-4">
      <div className="flex max-h-[90vh] w-full max-w-lg flex-col rounded-xl border border-slate-200 bg-white shadow-xl">
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
          <div>
            <h2 className="text-sm font-bold text-slate-900">Register Physical Sample</h2>
            <p className="text-[11px] text-slate-500">
              Pins the exact sequence revision from the linked Registry entity.
            </p>
          </div>
          <button type="button" onClick={onClose} className="rounded p-1.5 text-slate-400 hover:bg-slate-100">
            <X className="h-4 w-4" />
          </button>
        </div>
        <form onSubmit={handleSubmit} className="space-y-3 overflow-y-auto px-5 py-4 text-xs">
          {error && <div className="rounded border border-red-200 bg-red-50 px-3 py-2 text-red-700">{error}</div>}
          <div>
            <label className="mb-1 block font-semibold text-slate-700">Sample Name *</label>
            <input
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. pUC19 MiniPrep Lot #1"
              className="w-full rounded border border-slate-300 px-2.5 py-2"
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block font-semibold text-slate-700">Sample Type</label>
              <select
                value={sampleType}
                onChange={(e) => setSampleType(e.target.value as SampleType)}
                className="w-full rounded border border-slate-300 bg-white px-2 py-2"
              >
                {Object.entries(SAMPLE_TYPE_LABELS).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block font-semibold text-slate-700">Project</label>
              <select
                value={projectId}
                onChange={(e) => setProjectId(e.target.value)}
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
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block font-semibold text-slate-700">Registry Entity ID (opt.)</label>
              <input
                value={registryCode}
                onChange={(e) => setRegistryCode(e.target.value)}
                placeholder="e.g. PLS-00001"
                className="w-full rounded border border-slate-300 px-2.5 py-2 font-mono uppercase placeholder:normal-case"
              />
            </div>
            <div>
              <label className="mb-1 block font-semibold text-slate-700">Storage Location</label>
              <select
                value={locationId}
                onChange={(e) => setLocationId(e.target.value)}
                className="w-full rounded border border-slate-300 bg-white px-2 py-2"
              >
                <option value="">Unassigned</option>
                {activeLocations.map((l) => (
                  <option key={l.id} value={l.id}>
                    {l.location_code} — {l.name}
                  </option>
                ))}
              </select>
            </div>
          </div>
          <div className="grid grid-cols-3 gap-2">
            <div>
              <label className="mb-1 block font-semibold text-slate-700">Quantity *</label>
              <input
                type="number"
                step="any"
                min="0"
                required
                value={quantity}
                onChange={(e) => setQuantity(e.target.value)}
                className="w-full rounded border border-slate-300 px-2.5 py-2"
              />
            </div>
            <div>
              <label className="mb-1 block font-semibold text-slate-700">Unit</label>
              <input
                value={quantityUnit}
                onChange={(e) => setQuantityUnit(e.target.value)}
                className="w-full rounded border border-slate-300 px-2.5 py-2"
              />
            </div>
            <div>
              <label className="mb-1 block font-semibold text-slate-700">Temp (°C)</label>
              <input
                type="number"
                step="any"
                value={tempC}
                onChange={(e) => setTempC(e.target.value)}
                className="w-full rounded border border-slate-300 px-2.5 py-2"
              />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block font-semibold text-slate-700">Concentration (opt.)</label>
              <input
                type="number"
                step="any"
                min="0"
                value={concentration}
                onChange={(e) => setConcentration(e.target.value)}
                placeholder="e.g. 250"
                className="w-full rounded border border-slate-300 px-2.5 py-2"
              />
            </div>
            <div>
              <label className="mb-1 block font-semibold text-slate-700">Conc. Unit</label>
              <input
                value={concentrationUnit}
                onChange={(e) => setConcentrationUnit(e.target.value)}
                className="w-full rounded border border-slate-300 px-2.5 py-2"
              />
            </div>
          </div>
          <div>
            <label className="mb-1 block font-semibold text-slate-700">Notes</label>
            <textarea
              rows={2}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              className="w-full rounded border border-slate-300 px-2.5 py-2"
            />
          </div>
          <div className="flex justify-end gap-2 border-t border-slate-100 pt-3">
            <button type="button" onClick={onClose} className="rounded border border-slate-300 px-3 py-1.5 font-semibold text-slate-700">
              Cancel
            </button>
            <button
              type="submit"
              disabled={busy}
              className="inline-flex items-center gap-1.5 rounded bg-blue-700 px-4 py-1.5 font-semibold text-white hover:bg-blue-800 disabled:opacity-60"
            >
              {busy && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              Register Sample
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
