import React, { useState, useMemo, useEffect } from 'react';
import { useDnaStore } from '../../store/dnaStore';
import { FEATURE_TYPE_OPTIONS } from '../../utils/colorMap';
import { formatBp } from '../../utils/dnaUtils';
import {
  FolderKanban,
  Layers,
  Plus,
  Trash2,
  Eye,
  EyeOff,
  CircleDot,
  Minus,
  Globe,
  Loader2,
  Search,
} from 'lucide-react';

export const LeftSidebar: React.FC = () => {
  const {
    plasmids,
    plasmidSummaries,
    totalPlasmidsInDb,
    isLoadingSummaries,
    searchPlasmidSummaries,
    activePlasmidId,
    setActivePlasmidId,
    featureVisibility,
    toggleFeatureVisibility,
    setAllFeatureVisibility,
    createPlasmid,
    deleteActivePlasmid,
    fetchFromNcbi,
  } = useDnaStore();

  const [isCreating, setIsCreating] = useState(false);
  const [isFetchingNcbi, setIsFetchingNcbi] = useState(false);
  const [ncbiAccession, setNcbiAccession] = useState('');
  const [loadingNcbi, setLoadingNcbi] = useState(false);
  const [plasmidFilter, setPlasmidFilter] = useState('');

  const [newPlasmidName, setNewPlasmidName] = useState('');
  const [newPlasmidSeq, setNewPlasmidSeq] = useState('');
  const [newPlasmidTopology, setNewPlasmidTopology] = useState<'circular' | 'linear'>('circular');

  // Debounced server-side search across all 5,000+ plasmids in DB
  useEffect(() => {
    const t = setTimeout(() => {
      searchPlasmidSummaries(plasmidFilter, false);
    }, 200);
    return () => clearTimeout(t);
  }, [plasmidFilter, searchPlasmidSummaries]);

  const visibleList = useMemo(() => {
    if (plasmidSummaries.length > 0) return plasmidSummaries;
    return plasmids.map((p) => ({
      id: p.id,
      name: p.name,
      description: p.description,
      topology: p.topology,
      length: p.length,
      feature_count: p.features.length,
    }));
  }, [plasmidSummaries, plasmids]);

  const handleCreateSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!newPlasmidName.trim() || !newPlasmidSeq.trim()) return;
    createPlasmid(newPlasmidName, newPlasmidSeq, newPlasmidTopology);
    setIsCreating(false);
    setNewPlasmidName('');
    setNewPlasmidSeq('');
  };

  const handleNcbiSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ncbiAccession.trim()) return;
    setLoadingNcbi(true);
    try {
      await fetchFromNcbi(ncbiAccession.trim());
      setIsFetchingNcbi(false);
      setNcbiAccession('');
    } finally {
      setLoadingNcbi(false);
    }
  };

  return (
    <aside className="flex h-full w-72 shrink-0 flex-col border-r border-slate-200 bg-[#f8fafc] text-slate-700 select-none">
      {/* Plasmid Library Section */}
      <div className="flex flex-col border-b border-slate-200">
        <div className="flex items-center justify-between px-4 py-3">
          <div className="flex items-center gap-2 text-[11px] font-bold uppercase tracking-wider text-slate-800">
            <FolderKanban className="h-3.5 w-3.5 text-blue-600" />
            <span>Documents</span>
            <span className="font-mono-sci rounded-full border border-blue-200 bg-blue-50 px-2 py-0.5 text-[10px] font-bold text-blue-700">
              {totalPlasmidsInDb.toLocaleString()}
            </span>
          </div>
          <div className="flex items-center gap-1">
            <button
              onClick={() => {
                setIsFetchingNcbi(!isFetchingNcbi);
                setIsCreating(false);
              }}
              className="rounded-md p-1.5 text-slate-500 hover:bg-blue-50 hover:text-blue-700 transition-colors"
              title="Fetch record from NCBI GenBank"
            >
              <Globe className="h-4 w-4" />
            </button>
            <button
              onClick={() => {
                setIsCreating(!isCreating);
                setIsFetchingNcbi(false);
              }}
              className="rounded-md p-1.5 text-slate-500 hover:bg-blue-50 hover:text-blue-700 transition-colors"
              title="Create new plasmid"
            >
              <Plus className="h-4 w-4" />
            </button>
          </div>
        </div>

        {/* Search Filter */}
        <div className="px-3 pb-3">
          <div className="relative">
            <Search className="absolute left-3 top-2.5 h-3.5 w-3.5 text-slate-400" />
            <input
              type="text"
              value={plasmidFilter}
              onChange={(e) => setPlasmidFilter(e.target.value)}
              placeholder="Search plasmids (Cas9, GFP, pET)..."
              className="w-full rounded-lg border border-blue-200 bg-white pl-9 pr-3 py-1.5 text-xs text-slate-800 placeholder:text-slate-400 focus:border-red-400 transition-colors"
            />
          </div>
        </div>

        {/* On-Demand NCBI Fetch Form */}
        {isFetchingNcbi && (
          <form
            onSubmit={handleNcbiSubmit}
            className="mx-3 mb-3 rounded-lg border border-blue-200 bg-white p-3 text-xs space-y-2.5 shadow-sm"
          >
            <div className="flex items-center gap-1.5 font-semibold text-blue-700">
              <Globe className="h-3.5 w-3.5" />
              <span>NCBI GenBank Lookup</span>
            </div>
            <div>
              <label className="text-[11px] font-medium text-slate-600">
                Accession ID
              </label>
              <input
                type="text"
                value={ncbiAccession}
                onChange={(e) => setNcbiAccession(e.target.value)}
                placeholder="e.g. L09137.1 or J01749"
                required
                className="mt-1 w-full rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1.5 font-mono uppercase text-slate-800 focus:border-blue-400 focus:bg-white"
              />
            </div>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setIsFetchingNcbi(false)}
                className="rounded-md px-2.5 py-1 text-slate-600 hover:bg-slate-100"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={loadingNcbi}
                className="flex items-center gap-1.5 rounded-md bg-blue-600 px-3 py-1 font-semibold text-white hover:bg-blue-700 disabled:opacity-50"
              >
                {loadingNcbi && <Loader2 className="h-3 w-3 animate-spin" />}
                <span>Fetch</span>
              </button>
            </div>
          </form>
        )}

        {/* New Plasmid Form */}
        {isCreating && (
          <form
            onSubmit={handleCreateSubmit}
            className="mx-3 mb-3 rounded-lg border border-blue-200 bg-white p-3 text-xs space-y-2.5 shadow-sm"
          >
            <div>
              <label className="text-[11px] font-medium text-slate-600">Document Name</label>
              <input
                type="text"
                value={newPlasmidName}
                onChange={(e) => setNewPlasmidName(e.target.value)}
                placeholder="e.g. pTarget-MCS"
                required
                className="mt-1 w-full rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-slate-800 focus:border-blue-400 focus:bg-white"
              />
            </div>
            <div>
              <label className="text-[11px] font-medium text-slate-600">Topology</label>
              <select
                value={newPlasmidTopology}
                onChange={(e) => setNewPlasmidTopology(e.target.value as any)}
                className="mt-1 w-full rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-slate-800 focus:border-blue-400 focus:bg-white"
              >
                <option value="circular">Circular DNA</option>
                <option value="linear">Linear DNA</option>
              </select>
            </div>
            <div>
              <label className="text-[11px] font-medium text-slate-600">DNA Sequence</label>
              <textarea
                value={newPlasmidSeq}
                onChange={(e) => setNewPlasmidSeq(e.target.value)}
                placeholder="ATGC..."
                required
                rows={2}
                className="mt-1 w-full rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1.5 font-mono uppercase text-slate-800 focus:border-blue-400 focus:bg-white"
              />
            </div>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setIsCreating(false)}
                className="rounded-md px-2.5 py-1 text-slate-600 hover:bg-slate-100"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="rounded-md bg-blue-600 px-3 py-1 font-semibold text-white hover:bg-blue-700"
              >
                Create
              </button>
            </div>
          </form>
        )}

        {/* Scrollable Document List */}
        <div className="max-h-64 overflow-y-auto px-2.5 pb-3 space-y-1">
          {visibleList.map((p) => {
            const isActive = p.id === activePlasmidId;
            return (
              <div
                key={p.id}
                onClick={() => setActivePlasmidId(p.id)}
                className={`group flex items-center justify-between rounded-lg px-3 py-2 text-xs cursor-pointer transition-all border ${
                  isActive
                    ? 'bg-blue-50 text-blue-800 font-semibold border-blue-200 shadow-sm'
                    : 'border-transparent text-slate-700 hover:bg-white hover:border-slate-200'
                }`}
              >
                <div className="flex items-center gap-2 truncate pr-2">
                  {p.topology === 'circular' ? (
                    <CircleDot className={`h-3.5 w-3.5 shrink-0 ${isActive ? 'text-blue-600' : 'text-blue-400'}`} />
                  ) : (
                    <Minus className="h-3.5 w-3.5 shrink-0 text-sky-500" />
                  )}
                  <span className="truncate leading-snug">{p.name}</span>
                </div>
                <div className="flex items-center gap-1.5 shrink-0">
                  <span className="text-[11px] font-mono text-slate-500">
                    {formatBp(p.length)} bp
                  </span>
                  {isActive && totalPlasmidsInDb > 1 && (
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        deleteActivePlasmid();
                      }}
                      className="hidden group-hover:block rounded p-0.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                      title="Delete document"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  )}
                </div>
              </div>
            );
          })}
          {plasmidSummaries.length < totalPlasmidsInDb && (
            <button
              disabled={isLoadingSummaries}
              onClick={() => searchPlasmidSummaries(plasmidFilter, true)}
              className="mt-1 w-full rounded-lg border border-blue-200 bg-white py-1.5 text-[11px] font-semibold text-blue-700 hover:bg-blue-50 disabled:opacity-50 transition-colors"
            >
              {isLoadingSummaries
                ? 'Loading...'
                : `Load more (${plasmidSummaries.length.toLocaleString()} of ${totalPlasmidsInDb.toLocaleString()})`}
            </button>
          )}
        </div>
      </div>

      {/* Feature Tracks Section with Clear Descriptions */}
      <div className="flex flex-1 flex-col overflow-hidden">
        <div className="flex items-center justify-between px-4 py-3 border-b border-slate-200">
          <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-slate-800">
            <Layers className="h-4 w-4 text-red-600" />
            <span>Feature Tracks</span>
          </div>
          <div className="flex items-center gap-1.5 text-[11px] font-medium">
            <button
              onClick={() => setAllFeatureVisibility(true)}
              className="text-blue-600 hover:text-blue-800 hover:underline"
            >
              All
            </button>
            <span className="text-slate-300">|</span>
            <button
              onClick={() => setAllFeatureVisibility(false)}
              className="text-slate-500 hover:text-slate-700 hover:underline"
            >
              None
            </button>
          </div>
        </div>

        <div className="flex-1 overflow-y-auto px-2.5 py-2 space-y-1.5">
          {FEATURE_TYPE_OPTIONS.map((opt) => {
            const isVisible = featureVisibility[opt.value] !== false;
            return (
              <div
                key={opt.value}
                onClick={() => toggleFeatureVisibility(opt.value)}
                className={`flex items-center justify-between rounded-lg px-3 py-2 cursor-pointer transition-all border ${
                  isVisible
                    ? 'bg-white border-slate-200/80 text-slate-800 hover:border-blue-200 hover:bg-blue-50/40'
                    : 'bg-transparent border-transparent text-slate-400 hover:bg-slate-100/70'
                }`}
              >
                <div className="flex items-center gap-2.5 min-w-0">
                  <span
                    className="h-3 w-3 shrink-0 rounded-full ring-2 ring-white shadow-sm"
                    style={{
                      backgroundColor: opt.color,
                      opacity: isVisible ? 1 : 0.3,
                    }}
                  />
                  <div className="min-w-0">
                    <div className="text-xs font-semibold leading-snug truncate">
                      {opt.label}
                    </div>
                    <div className="text-[11px] text-slate-500 leading-tight truncate">
                      {opt.desc}
                    </div>
                  </div>
                </div>
                {isVisible ? (
                  <Eye className="h-4 w-4 shrink-0 text-blue-500" />
                ) : (
                  <EyeOff className="h-4 w-4 shrink-0 text-slate-300" />
                )}
              </div>
            );
          })}
        </div>
      </div>
    </aside>
  );
};
