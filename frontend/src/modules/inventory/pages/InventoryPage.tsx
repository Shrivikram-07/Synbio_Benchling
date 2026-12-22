import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Boxes,
  ChevronLeft,
  ChevronRight,
  LogOut,
  MapPin,
  Plus,
  Search,
} from 'lucide-react';
import { AuthGate } from '../../notebook/components/AuthGate';
import { useAuthStore } from '../../../store/authStore';
import { useRegistryStore } from '../../../store/registryStore';
import { useInventoryStore } from '../store/inventoryStore';
import { inventoryApi } from '../services/inventoryApi';
import {
  LOCATION_TYPE_LABELS,
  LocationTreeNode,
  LocationType,
  SAMPLE_TYPE_LABELS,
  SampleStatus,
  SampleType,
} from '../types/inventory';
import { LocationTree } from '../components/LocationTree';
import { SampleForm } from '../components/SampleForm';
import { SampleDetailPanel } from '../components/SampleDetailPanel';

interface InventoryPageProps {
  initialRegistryEntityId?: string | null;
  initialSampleCode?: string | null;
  onConsumeInitialContext: () => void;
  onOpenRegistryEntity: (registryCode: string) => void;
  onOpenSequenceRevision: (sequenceId: string, versionNumber?: number | null) => void;
  onOpenNotebookEntry: (entryCode: string) => void;
}

const STATUS_BADGE: Record<SampleStatus, string> = {
  available: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  reserved: 'bg-blue-50 text-blue-700 border-blue-200',
  depleted: 'bg-slate-100 text-slate-600 border-slate-200',
  contaminated: 'bg-red-50 text-red-700 border-red-200',
  discarded: 'bg-amber-50 text-amber-700 border-amber-200',
  archived: 'bg-slate-100 text-slate-500 border-slate-200',
};

const InventoryWorkspace: React.FC<InventoryPageProps> = ({
  initialRegistryEntityId,
  initialSampleCode,
  onConsumeInitialContext,
  onOpenRegistryEntity,
  onOpenSequenceRevision,
  onOpenNotebookEntry,
}) => {
  const { user, logout } = useAuthStore();
  const { projects, loadBootstrap } = useRegistryStore();
  const {
    summary,
    locations,
    locationTree,
    samples,
    totalSamples,
    offset,
    limit,
    searchQuery,
    filterType,
    filterStatus,
    filterProjectId,
    selectedLocationId,
    selectedSample,
    selectedSampleTxns,
    error,
    loadAll,
    fetchSamples,
    openSample,
    setSelectedLocationId,
    setSearchQuery,
    clearError,
  } = useInventoryStore();

  const [tab, setTab] = useState<'overview' | 'samples' | 'locations' | 'transactions'>('samples');
  const [sampleModalOpen, setSampleModalOpen] = useState(false);
  const [prefillRegistryId, setPrefillRegistryId] = useState<string | null>(null);
  const [selectedLocNode, setSelectedLocNode] = useState<LocationTreeNode | null>(null);

  // Create location modal state
  const [locModalOpen, setLocModalOpen] = useState(false);
  const [locName, setLocName] = useState('');
  const [locType, setLocType] = useState<LocationType>('freezer');
  const [locParentId, setLocParentId] = useState('');
  const [locTemp, setLocTemp] = useState('-20');
  const [locProjectId, setLocProjectId] = useState('default_project');
  const [locErr, setLocErr] = useState<string | null>(null);

  useEffect(() => {
    loadBootstrap();
    loadAll();
  }, [loadBootstrap, loadAll]);

  useEffect(() => {
    if (projects.length > 0 && !projects.some((p) => p.id === locProjectId)) {
      setLocProjectId(projects[0].id);
    }
  }, [projects, locProjectId]);

  useEffect(() => {
    if (initialSampleCode) {
      setTab('samples');
      openSample(initialSampleCode);
      onConsumeInitialContext();
    } else if (initialRegistryEntityId) {
      setTab('samples');
      setPrefillRegistryId(initialRegistryEntityId);
      setSampleModalOpen(true);
      onConsumeInitialContext();
    }
  }, [initialSampleCode, initialRegistryEntityId, openSample, onConsumeInitialContext]);

  useEffect(() => {
    const t = setTimeout(() => {
      fetchSamples({ q: searchQuery, offset: 0 });
    }, 200);
    return () => clearTimeout(t);
  }, [searchQuery, fetchSamples]);

  const handleCreateLocation = async (e: React.FormEvent) => {
    e.preventDefault();
    setLocErr(null);
    try {
      await inventoryApi.createLocation({
        project_id: locProjectId,
        parent_location_id: locParentId || null,
        name: locName.trim(),
        location_type: locType,
        temperature_c: locTemp ? Number(locTemp) : null,
      });
      setLocModalOpen(false);
      setLocName('');
      setLocParentId('');
      await loadAll();
    } catch (err) {
      setLocErr(err instanceof Error ? err.message : 'Failed to create location');
    }
  };

  const pageStart = totalSamples === 0 ? 0 : offset + 1;
  const pageEnd = Math.min(totalSamples, offset + limit);

  return (
    <div className="flex h-full w-full overflow-hidden bg-slate-50/40">
      <div className={`flex flex-1 flex-col overflow-hidden ${selectedSample ? 'min-w-[460px]' : 'w-full'}`}>
        {/* Header */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 bg-white px-6 py-3.5">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-blue-200 bg-blue-50 text-blue-700">
              <Boxes className="h-4.5 w-4.5" />
            </div>
            <div>
              <h1 className="text-base font-bold text-slate-900">Sample &amp; Inventory</h1>
              <p className="text-xs text-slate-500">
                Physical samples, storage hierarchies, aliquots &amp; immutable transaction ledger
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <div className="flex rounded-md border border-slate-200 bg-slate-100 p-0.5 text-xs">
              {(['overview', 'samples', 'locations', 'transactions'] as const).map((t) => (
                <button
                  key={t}
                  type="button"
                  onClick={() => setTab(t)}
                  className={`rounded px-2.5 py-1 font-semibold capitalize ${
                    tab === t ? 'bg-white text-blue-700 shadow-xs' : 'text-slate-600'
                  }`}
                >
                  {t}
                </button>
              ))}
            </div>
            {tab === 'locations' ? (
              <button
                type="button"
                onClick={() => setLocModalOpen(true)}
                className="inline-flex items-center gap-1 rounded-md bg-blue-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-800"
              >
                <Plus className="h-3.5 w-3.5" /> New Location
              </button>
            ) : (
              <button
                type="button"
                onClick={() => { setPrefillRegistryId(null); setSampleModalOpen(true); }}
                className="inline-flex items-center gap-1 rounded-md bg-blue-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-800"
              >
                <Plus className="h-3.5 w-3.5" /> New Sample
              </button>
            )}
            {user && (
              <button
                type="button"
                onClick={logout}
                className="rounded-md border border-slate-300 bg-white p-1.5 text-slate-500 hover:bg-slate-50"
                title={`Signed in as ${user.display_name}`}
              >
                <LogOut className="h-3.5 w-3.5" />
              </button>
            )}
          </div>
        </div>

        {error && (
          <div className="mx-6 mt-3 flex items-center justify-between rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
            <span>{error}</span>
            <button type="button" onClick={clearError} className="underline">Dismiss</button>
          </div>
        )}

        {/* Overview Tab */}
        {tab === 'overview' && summary && (
          <div className="flex-1 overflow-y-auto p-6 space-y-5 text-xs">
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
              {[
                { label: 'Total Samples', value: summary.total_samples },
                { label: 'Available', value: summary.available_samples },
                { label: 'Reserved', value: summary.reserved_samples },
                { label: 'Depleted', value: summary.depleted_samples },
                { label: 'Active Locations', value: summary.total_locations },
              ].map((m) => (
                <div key={m.label} className="rounded-lg border border-slate-200 bg-white p-4">
                  <div className="font-mono text-2xl font-bold text-slate-900">{m.value}</div>
                  <div className="text-slate-500">{m.label}</div>
                </div>
              ))}
            </div>

            {summary.low_quantity_warnings.length > 0 && (
              <div className="rounded-lg border border-amber-200 bg-amber-50 p-4 space-y-2">
                <div className="flex items-center gap-1.5 font-bold text-amber-800">
                  <AlertTriangle className="h-4 w-4" />
                  Low Quantity Alerts (≤ {summary.low_quantity_warnings[0].threshold})
                </div>
                <div className="divide-y divide-amber-200/70">
                  {summary.low_quantity_warnings.map((w) => (
                    <div key={w.id} className="flex items-center justify-between py-1.5">
                      <button
                        type="button"
                        onClick={() => { setTab('samples'); openSample(w.sample_code); }}
                        className="font-mono font-bold text-amber-900 hover:underline"
                      >
                        {w.sample_code} — {w.name}
                      </button>
                      <span className="font-mono font-semibold text-amber-800">
                        {w.quantity} {w.quantity_unit}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {/* Locations Tab */}
        {tab === 'locations' && (
          <div className="flex flex-1 overflow-hidden">
            <div className="w-72 shrink-0 overflow-y-auto border-r border-slate-200 bg-white">
              <div className="border-b border-slate-200 px-3 py-2 text-[10px] font-bold uppercase tracking-wider text-slate-500">
                Storage Hierarchy
              </div>
              <LocationTree
                nodes={locationTree}
                selectedId={selectedLocationId}
                onSelect={(node) => {
                  setSelectedLocationId(node.id);
                  setSelectedLocNode(node);
                  fetchSamples({ location_id: node.id, offset: 0 });
                }}
              />
            </div>
            <div className="flex-1 overflow-y-auto p-6 text-xs space-y-4">
              {selectedLocNode ? (
                <>
                  <div className="rounded-lg border border-slate-200 bg-white p-4 space-y-1.5">
                    <div className="flex items-center gap-2">
                      <MapPin className="h-4 w-4 text-blue-600" />
                      <span className="font-mono font-bold text-blue-700">{selectedLocNode.location_code}</span>
                      <span className="rounded bg-slate-100 px-2 py-0.5 text-[10px] font-semibold uppercase text-slate-600">
                        {LOCATION_TYPE_LABELS[selectedLocNode.location_type]}
                      </span>
                      <span className="rounded bg-emerald-50 border border-emerald-200 px-2 py-0.5 text-[10px] font-semibold uppercase text-emerald-700">
                        {selectedLocNode.status}
                      </span>
                    </div>
                    <h2 className="text-base font-bold text-slate-900">{selectedLocNode.name}</h2>
                    <div className="text-slate-500">
                      {selectedLocNode.temperature_c != null ? `${selectedLocNode.temperature_c} °C · ` : ''}
                      {selectedLocNode.capacity != null ? `Capacity: ${selectedLocNode.capacity} ${selectedLocNode.capacity_unit || ''} · ` : ''}
                      Samples: {selectedLocNode.sample_count} · Children: {selectedLocNode.child_count}
                    </div>
                  </div>
                  <div className="rounded-lg border border-slate-200 bg-white overflow-hidden">
                    <div className="border-b border-slate-200 bg-slate-50 px-4 py-2 font-bold text-slate-600 uppercase text-[10px]">
                      Samples in this Location
                    </div>
                    {samples.length === 0 ? (
                      <div className="px-4 py-6 text-center text-slate-400">No samples stored directly here.</div>
                    ) : (
                      <div className="divide-y divide-slate-100">
                        {samples.map((s) => (
                          <button
                            key={s.id}
                            type="button"
                            onClick={() => openSample(s.sample_code)}
                            className="flex w-full items-center justify-between px-4 py-2.5 text-left hover:bg-slate-50"
                          >
                            <span className="font-mono font-bold text-blue-700">{s.sample_code} · {s.name}</span>
                            <span className="font-mono text-slate-600">{s.quantity} {s.quantity_unit}</span>
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                </>
              ) : (
                <div className="flex h-full items-center justify-center text-slate-400">
                  Select a location in the hierarchy to inspect contents.
                </div>
              )}
            </div>
          </div>
        )}

        {/* Transactions Tab */}
        {tab === 'transactions' && summary && (
          <div className="flex-1 overflow-auto p-6">
            <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
              <table className="w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 bg-slate-50 text-[10px] font-bold uppercase tracking-wider text-slate-500">
                    <th className="px-4 py-2.5">Code</th>
                    <th className="px-4 py-2.5">Sample</th>
                    <th className="px-4 py-2.5">Event</th>
                    <th className="px-4 py-2.5">Change</th>
                    <th className="px-4 py-2.5">Balance After</th>
                    <th className="px-4 py-2.5">Notes</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {summary.recent_transactions.length === 0 ? (
                    <tr><td colSpan={6} className="px-4 py-10 text-center text-slate-400">No inventory transactions yet.</td></tr>
                  ) : (
                    summary.recent_transactions.map((t) => (
                      <tr key={t.id}>
                        <td className="px-4 py-2.5 font-mono font-semibold text-slate-700">{t.transaction_code}</td>
                        <td className="px-4 py-2.5 font-mono text-blue-700">{t.sample_code || t.sample_id}</td>
                        <td className="px-4 py-2.5">{t.transaction_type}</td>
                        <td className="px-4 py-2.5 font-mono">{t.quantity_change !== 0 ? `${t.quantity_change > 0 ? '+' : ''}${t.quantity_change} ${t.quantity_unit}` : '—'}</td>
                        <td className="px-4 py-2.5 font-mono">{t.quantity_after} {t.quantity_unit}</td>
                        <td className="px-4 py-2.5 text-slate-500">{t.notes || '—'}</td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* Samples Tab */}
        {tab === 'samples' && (
          <>
            <div className="flex flex-wrap items-center gap-2 border-b border-slate-200 bg-white px-6 py-2.5 text-xs">
              <div className="relative min-w-[200px] flex-1">
                <Search className="absolute left-3 top-2 h-3.5 w-3.5 text-slate-400" />
                <input
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Search by sample code (SMP-00001) or name…"
                  className="w-full rounded-md border border-slate-300 bg-slate-50 py-1.5 pl-9 pr-3 focus:border-blue-500 focus:bg-white"
                />
              </div>
              <select
                value={filterType}
                onChange={(e) => fetchSamples({ sample_type: e.target.value as SampleType | '', offset: 0 })}
                className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5"
              >
                <option value="">All types</option>
                {Object.entries(SAMPLE_TYPE_LABELS).map(([k, v]) => (
                  <option key={k} value={k}>{v}</option>
                ))}
              </select>
              <select
                value={filterStatus}
                onChange={(e) => fetchSamples({ status: e.target.value as SampleStatus | '', offset: 0 })}
                className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5"
              >
                <option value="">All statuses</option>
                {(['available', 'reserved', 'depleted', 'contaminated', 'discarded', 'archived'] as const).map((st) => (
                  <option key={st} value={st}>{st}</option>
                ))}
              </select>
            </div>

            <div className="flex-1 overflow-auto px-6 py-4">
              <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
                <table className="w-full border-collapse text-left text-xs">
                  <thead>
                    <tr className="border-b border-slate-200 bg-slate-50 text-[10px] font-bold uppercase tracking-wider text-slate-500">
                      <th className="px-4 py-2.5">Sample ID</th>
                      <th className="px-4 py-2.5">Name</th>
                      <th className="px-4 py-2.5">Type</th>
                      <th className="px-4 py-2.5">Registry / Rev</th>
                      <th className="px-4 py-2.5">Location</th>
                      <th className="px-4 py-2.5 text-right">Quantity</th>
                      <th className="px-4 py-2.5">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {samples.length === 0 ? (
                      <tr><td colSpan={7} className="px-4 py-12 text-center text-slate-500">No physical samples registered yet. Click <strong>New Sample</strong> to add one.</td></tr>
                    ) : (
                      samples.map((s) => (
                        <tr
                          key={s.id}
                          onClick={() => openSample(s.sample_code)}
                          className={`cursor-pointer ${selectedSample?.id === s.id ? 'bg-blue-50/70' : 'hover:bg-slate-50'}`}
                        >
                          <td className="px-4 py-3 font-mono font-bold text-blue-700 whitespace-nowrap">{s.sample_code}</td>
                          <td className="px-4 py-3 font-semibold text-slate-900">{s.name}</td>
                          <td className="px-4 py-3 whitespace-nowrap text-slate-600">{SAMPLE_TYPE_LABELS[s.sample_type]}</td>
                          <td className="px-4 py-3 whitespace-nowrap font-mono text-[11px] text-slate-600">
                            {s.registry_code ? `${s.registry_code}${s.sequence_revision_number ? ` · v${s.sequence_revision_number}` : ''}` : '—'}
                          </td>
                          <td className="px-4 py-3 whitespace-nowrap text-slate-600">{s.location_name || '—'}</td>
                          <td className="px-4 py-3 text-right font-mono whitespace-nowrap">{s.quantity} {s.quantity_unit}</td>
                          <td className="px-4 py-3 whitespace-nowrap">
                            <span className={`rounded border px-2 py-0.5 text-[10px] font-bold uppercase ${STATUS_BADGE[s.status]}`}>
                              {s.status}
                            </span>
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="flex items-center justify-between border-t border-slate-200 bg-white px-6 py-2.5 text-xs text-slate-600">
              <span>Showing <strong>{pageStart}–{pageEnd}</strong> of <strong>{totalSamples}</strong></span>
              <div className="flex items-center gap-1.5">
                <button type="button" disabled={offset === 0} onClick={() => fetchSamples({ offset: Math.max(0, offset - limit) })} className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2.5 py-1 disabled:opacity-40">
                  <ChevronLeft className="h-3.5 w-3.5" /> Prev
                </button>
                <button type="button" disabled={offset + limit >= totalSamples} onClick={() => fetchSamples({ offset: offset + limit })} className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2.5 py-1 disabled:opacity-40">
                  Next <ChevronRight className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          </>
        )}
      </div>

      {/* Right Sample Detail Panel */}
      {selectedSample && (
        <div className="w-[460px] max-w-[46vw] shrink-0 overflow-hidden">
          <SampleDetailPanel
            sample={selectedSample}
            transactions={selectedSampleTxns}
            locations={locations}
            onRefresh={async () => {
              await loadAll(filterProjectId || undefined);
              await openSample(selectedSample.sample_code);
            }}
            onSelectSample={(code) => openSample(code)}
            onOpenRegistryEntity={onOpenRegistryEntity}
            onOpenSequenceRevision={onOpenSequenceRevision}
            onOpenNotebookEntry={onOpenNotebookEntry}
            onClose={() => openSample(null)}
          />
        </div>
      )}

      <SampleForm
        open={sampleModalOpen}
        projects={projects}
        locations={locations}
        initialRegistryEntityId={prefillRegistryId}
        onClose={() => setSampleModalOpen(false)}
        onCreated={async (code) => {
          await loadAll(filterProjectId || undefined);
          await openSample(code);
        }}
      />

      {locModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/35 p-4">
          <form onSubmit={handleCreateLocation} className="w-full max-w-md space-y-3 rounded-xl border border-slate-200 bg-white p-5 text-xs shadow-xl">
            <h3 className="text-sm font-bold text-slate-900">Create Storage Location</h3>
            {locErr && <div className="rounded border border-red-200 bg-red-50 px-3 py-2 text-red-700">{locErr}</div>}
            <input required value={locName} onChange={(e) => setLocName(e.target.value)} placeholder="Location name (e.g. -80C Freezer F1)" className="w-full rounded border border-slate-300 px-2.5 py-2" />
            <div className="grid grid-cols-2 gap-2">
              <select value={locType} onChange={(e) => setLocType(e.target.value as LocationType)} className="rounded border border-slate-300 bg-white px-2 py-2">
                {Object.entries(LOCATION_TYPE_LABELS).map(([k, v]) => (
                  <option key={k} value={k}>{v}</option>
                ))}
              </select>
              <input type="number" step="any" value={locTemp} onChange={(e) => setLocTemp(e.target.value)} placeholder="Temp (°C)" className="rounded border border-slate-300 px-2.5 py-2" />
            </div>
            <select value={locParentId} onChange={(e) => setLocParentId(e.target.value)} className="w-full rounded border border-slate-300 bg-white px-2 py-2">
              <option value="">Top-level (root) location</option>
              {locations.filter((l) => l.status === 'active').map((l) => (
                <option key={l.id} value={l.id}>{l.location_code} — {l.name}</option>
              ))}
            </select>
            <select value={locProjectId} onChange={(e) => setLocProjectId(e.target.value)} className="w-full rounded border border-slate-300 bg-white px-2 py-2">
              {projects.map((p) => (
                <option key={p.id} value={p.id}>{p.name}</option>
              ))}
            </select>
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setLocModalOpen(false)} className="rounded border border-slate-300 px-3 py-1.5 font-semibold">Cancel</button>
              <button type="submit" className="rounded bg-blue-700 px-4 py-1.5 font-semibold text-white hover:bg-blue-800">Create Location</button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};

export const InventoryPage: React.FC<InventoryPageProps> = (props) => (
  <AuthGate>
    <InventoryWorkspace {...props} />
  </AuthGate>
);
