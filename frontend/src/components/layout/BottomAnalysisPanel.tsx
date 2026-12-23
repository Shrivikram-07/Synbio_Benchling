import React, { useState, useMemo, useEffect } from 'react';
import { useDnaStore } from '../../store/dnaStore';
import { getFeatureColor } from '../../utils/colorMap';
import { translateDna, formatBp, reverseComplement } from '../../utils/dnaUtils';
import { PrimersPcrPanel } from '../analysis/PrimersPcrPanel';
import { CloningAssemblyPanel } from '../analysis/CloningAssemblyPanel';
import {
  Table2,
  BarChart2,
  Binary,
  Scissors,
  Bookmark,
  Share2,
  ChevronDown,
  ChevronUp,
  Search,
  Play,
  RotateCcw,
  CheckSquare,
  Square,
  Sparkles,
  Layers,
  Info,
} from 'lucide-react';

export const BottomAnalysisPanel: React.FC = () => {
  const {
    plasmids,
    activePlasmidId,
    selectedFeatureId,
    setSelectedFeatureId,
    setSelection,
    setCaretPosition,
    availableEnzymes,
    enzymeCatalogScope,
    setEnzymeCatalogScope,
    restrictionResult,
    selectedEnzymesForDigest,
    digestionResult,
    isDigesting,
    toggleEnzymeSelection,
    setSelectedEnzymes,
    clearEnzymeSelection,
    runDigestion,
    gelLadderType,
    setGelLadderType,
    gelPercentage,
    setGelPercentage,
  } = useDnaStore();

  const activePlasmid = plasmids.find((p) => p.id === activePlasmidId);

  const [isOpen, setIsOpen] = useState(false);
  const [activeTab, setActiveTab] = useState<
    'features' | 'stats' | 'translation' | 'restriction' | 'primers' | 'cloning'
  >('features');

  // Restriction UI local state
  const [restrictionSubTab, setRestrictionSubTab] = useState<'gel' | 'fragments'>('gel');
  const [enzymeFilterCategory, setEnzymeFilterCategory] = useState<
    'unique' | 'two' | 'popular' | 'blunt' | '5overhang' | '3overhang' | 'all'
  >('unique');
  const [enzymeSearchQuery, setEnzymeSearchQuery] = useState('');
  const [hoveredBand, setHoveredBand] = useState<any | null>(null);

  // Auto-run digestion when entering restriction tab if we don't have results yet
  useEffect(() => {
    if (activeTab === 'restriction' && !digestionResult && selectedEnzymesForDigest.length > 0) {
      runDigestion();
    }
  }, [activeTab, activePlasmidId]);

  // Compute filtered enzyme list
  const filteredEnzymes = useMemo(() => {
    if (!availableEnzymes || availableEnzymes.length === 0) return [];
    const query = enzymeSearchQuery.toUpperCase().trim();
    const freq = restrictionResult?.frequency || {};

    return availableEnzymes.filter((enz) => {
      // Search match
      if (query && !enz.name.toUpperCase().includes(query) && !enz.site.toUpperCase().includes(query)) {
        return false;
      }

      const cutCount = freq[enz.name] ?? 0;

      switch (enzymeFilterCategory) {
        case 'unique':
          return cutCount === 1;
        case 'two':
          return cutCount === 2;
        case 'popular':
          return enz.is_popular;
        case 'blunt':
          return enz.is_blunt;
        case '5overhang':
          return enz.overhang_type === '5_prime';
        case '3overhang':
          return enz.overhang_type === '3_prime';
        case 'all':
        default:
          return true;
      }
    });
  }, [availableEnzymes, enzymeFilterCategory, enzymeSearchQuery, restrictionResult]);

  if (!activePlasmid) return null;

  return (
    <div className="flex flex-col border-t border-slate-200 bg-white text-xs select-none ">
      {/* Drawer Header Bar */}
      <div className="flex h-11 shrink-0 items-center justify-between gap-2 overflow-x-auto border-b border-slate-200 bg-[#f8fafc] px-3 sm:px-4">
        <div className="flex shrink-0 items-center gap-1 whitespace-nowrap">
          <button
            onClick={() => {
              setActiveTab('features');
              setIsOpen(true);
            }}
            className={`flex items-center gap-1.5 px-3 py-1 rounded font-medium transition-colors ${
              isOpen && activeTab === 'features'
                ? 'bg-blue-50 text-blue-700'
                : 'text-slate-600 hover:text-slate-800'
            }`}
          >
            <Table2 className="h-3.5 w-3.5" />
            <span>Features ({activePlasmid.features.length})</span>
          </button>

          <button
            onClick={() => {
              setActiveTab('stats');
              setIsOpen(true);
            }}
            className={`flex items-center gap-1.5 px-3 py-1 rounded font-medium transition-colors ${
              isOpen && activeTab === 'stats'
                ? 'bg-blue-50 text-blue-700'
                : 'text-slate-600 hover:text-slate-800'
            }`}
          >
            <BarChart2 className="h-3.5 w-3.5" />
            <span>Statistics</span>
          </button>

          <button
            onClick={() => {
              setActiveTab('translation');
              setIsOpen(true);
            }}
            className={`flex items-center gap-1.5 px-3 py-1 rounded font-medium transition-colors ${
              isOpen && activeTab === 'translation'
                ? 'bg-blue-50 text-blue-700'
                : 'text-slate-600 hover:text-slate-800'
            }`}
          >
            <Binary className="h-3.5 w-3.5" />
            <span>6-Frame Translation</span>
          </button>

          <button
            onClick={() => {
              setActiveTab('restriction');
              setIsOpen(true);
            }}
            className={`flex items-center gap-1.5 px-3 py-1 rounded font-medium transition-colors ${
              isOpen && activeTab === 'restriction'
                ? 'bg-blue-50 text-pink-800 font-bold'
                : 'text-slate-600 hover:text-slate-800'
            }`}
          >
            <Scissors className="h-3.5 w-3.5 text-pink-600" />
            <span>
              Enzymes & Digestion
              {restrictionResult?.unique_cutters && (
                <span className="ml-1 text-[10px] px-1.5 py-0.2 rounded-full bg-red-50 border border-red-200 text-red-700 font-mono">
                  {restrictionResult.unique_cutters.length} 1-cut
                </span>
              )}
            </span>
          </button>

          <button
            onClick={() => {
              setActiveTab('primers');
              setIsOpen(true);
            }}
            className={`flex items-center gap-1.5 px-3 py-1 rounded font-medium transition-colors ${
              isOpen && activeTab === 'primers'
                ? 'bg-blue-50 text-blue-700'
                : 'text-slate-600 hover:text-slate-800'
            }`}
          >
            <Bookmark className="h-3.5 w-3.5 text-amber-700" />
            <span>Primers & PCR</span>
          </button>

          <button
            onClick={() => {
              setActiveTab('cloning');
              setIsOpen(true);
            }}
            className={`flex items-center gap-1.5 px-3 py-1 rounded font-medium transition-colors ${
              isOpen && activeTab === 'cloning'
                ? 'bg-blue-50 text-blue-700'
                : 'text-slate-600 hover:text-slate-800'
            }`}
          >
            <Share2 className="h-3.5 w-3.5 text-emerald-700" />
            <span>Cloning & Assembly</span>
          </button>
        </div>

        {/* Expand / Collapse Button */}
        <button
          onClick={() => setIsOpen(!isOpen)}
          className="flex items-center gap-1 rounded p-1 text-slate-600 hover:bg-blue-50 hover:text-slate-800"
          title={isOpen ? 'Collapse Panel' : 'Expand Panel'}
        >
          {isOpen ? <ChevronDown className="h-4 w-4" /> : <ChevronUp className="h-4 w-4" />}
        </button>
      </div>

      {/* Drawer Body */}
      {isOpen && (
        <div className="h-80 overflow-y-auto p-4 text-slate-700">
          {activeTab === 'features' && (
            <table className="w-full text-left font-sans">
              <thead>
                <tr className="border-b border-slate-200 text-[11px] uppercase text-slate-500">
                  <th className="pb-1">Name</th>
                  <th className="pb-1">Type</th>
                  <th className="pb-1">Start</th>
                  <th className="pb-1">End</th>
                  <th className="pb-1">Span</th>
                  <th className="pb-1">Strand</th>
                  <th className="pb-1">Notes</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 font-mono text-xs">
                {activePlasmid.features.map((f) => {
                  const isSelected = selectedFeatureId === f.id;
                  const span =
                    f.start <= f.end
                      ? f.end - f.start + 1
                      : activePlasmid.length - f.start + f.end + 1;

                  return (
                    <tr
                      key={`tab-feat-${f.id}`}
                      onClick={() => {
                        setSelectedFeatureId(f.id);
                        setSelection({ start: f.start, end: f.end });
                        setCaretPosition(f.start);
                      }}
                      className={`cursor-pointer transition-colors ${
                        isSelected
                          ? 'bg-blue-50 text-blue-700 font-bold'
                          : 'hover:bg-blue-50/60 text-slate-700'
                      }`}
                    >
                      <td className="py-1 flex items-center gap-2">
                        <span
                          className="h-2 w-2 rounded-full shrink-0"
                          style={{
                            backgroundColor: getFeatureColor(f.feature_type, f.color),
                          }}
                        />
                        <span className="font-sans font-medium">{f.name}</span>
                      </td>
                      <td className="py-1 text-slate-600">{f.feature_type}</td>
                      <td className="py-1">{formatBp(f.start)}</td>
                      <td className="py-1">{formatBp(f.end)}</td>
                      <td className="py-1">{formatBp(span)} bp</td>
                      <td className="py-1">
                        {f.strand === 1 ? "5'->3' (+)" : "3'->5' (-)"}
                      </td>
                      <td className="py-1 font-sans text-slate-600 truncate max-w-xs">
                        {f.notes || '-'}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}

          {activeTab === 'stats' && activePlasmid.stats && (
            <div className="grid grid-cols-4 gap-4 p-2">
              <div className="rounded border border-slate-200 bg-white p-2.5">
                <div className="text-slate-500 text-[10px] uppercase font-bold">Sequence Length</div>
                <div className="text-base font-bold text-slate-900 font-mono">
                  {formatBp(activePlasmid.stats.length)} bp
                </div>
              </div>
              <div className="rounded border border-slate-200 bg-white p-2.5">
                <div className="text-slate-500 text-[10px] uppercase font-bold">GC Content</div>
                <div className="text-base font-bold text-emerald-700 font-mono">
                  {activePlasmid.stats.gc_percent}%
                </div>
              </div>
              <div className="rounded border border-slate-200 bg-white p-2.5">
                <div className="text-slate-500 text-[10px] uppercase font-bold">Estimated Tm</div>
                <div className="text-base font-bold text-amber-700 font-mono">
                  {activePlasmid.stats.melting_temp_c} °C
                </div>
              </div>
              <div className="rounded border border-slate-200 bg-white p-2.5">
                <div className="text-slate-500 text-[10px] uppercase font-bold">Molecular Weight</div>
                <div className="text-base font-bold text-blue-600 font-mono">
                  {formatBp(Math.round(activePlasmid.stats.molecular_weight_da))} Da
                </div>
              </div>
            </div>
          )}

          {activeTab === 'translation' && (
            <div className="space-y-2 font-mono text-xs">
              <div className="rounded bg-white p-2 border border-slate-200">
                <span className="font-bold text-blue-600 font-sans mr-2">Frame +1:</span>
                <span className="text-slate-700 break-all">
                  {translateDna(activePlasmid.sequence, 1).slice(0, 180)}…
                </span>
              </div>
              <div className="rounded bg-white p-2 border border-slate-200">
                <span className="font-bold text-emerald-700 font-sans mr-2">Frame +2:</span>
                <span className="text-slate-700 break-all">
                  {translateDna(activePlasmid.sequence, 2).slice(0, 180)}…
                </span>
              </div>
              <div className="rounded bg-white p-2 border border-slate-200">
                <span className="font-bold text-amber-700 font-sans mr-2">Frame +3:</span>
                <span className="text-slate-700 break-all">
                  {translateDna(activePlasmid.sequence, 3).slice(0, 180)}…
                </span>
              </div>
            </div>
          )}

          {/* Phase 2: Complete Restriction Enzyme Analysis & Virtual Gel */}
          {activeTab === 'restriction' && (
            <div className="flex h-full gap-4">
              {/* Left Column: Enzyme Catalog & Selection Palette */}
              <div className="w-84 flex flex-col border-r border-slate-200 pr-3">
                {/* REBASE Catalog Scope Selector */}
                <div className="flex items-center justify-between mb-2 pb-1.5 border-b border-slate-200 text-[11px]">
                  <span className="text-slate-600 font-bold">Scope:</span>
                  <div className="flex gap-1">
                    <button
                      onClick={() => setEnzymeCatalogScope('popular')}
                      className={`px-1.5 py-0.5 rounded text-[10px] transition-colors ${
                        enzymeCatalogScope === 'popular'
                          ? 'bg-pink-100 text-pink-900 font-bold border border-pink-300'
                          : 'text-slate-600 hover:text-slate-800 bg-white border border-slate-200'
                      }`}
                      title="32 Common Cloning Enzymes (NEB Standard)"
                    >
                      Popular (32)
                    </button>
                    <button
                      onClick={() => setEnzymeCatalogScope('commercial')}
                      className={`px-1.5 py-0.5 rounded text-[10px] transition-colors ${
                        enzymeCatalogScope === 'commercial'
                          ? 'bg-pink-100 text-pink-900 font-bold border border-pink-300'
                          : 'text-slate-600 hover:text-slate-800 bg-white border border-slate-200'
                      }`}
                      title="623 Commercial Enzymes from All Major Vendors"
                    >
                      Commercial (623)
                    </button>
                    <button
                      onClick={() => setEnzymeCatalogScope('all')}
                      className={`px-1.5 py-0.5 rounded text-[10px] transition-colors ${
                        enzymeCatalogScope === 'all'
                          ? 'bg-pink-100 text-pink-900 font-bold border border-pink-300'
                          : 'text-slate-600 hover:text-slate-800 bg-white border border-slate-200'
                      }`}
                      title="1,088 Total Known Restriction Enzymes in REBASE"
                    >
                      All REBASE (1,088)
                    </button>
                  </div>
                </div>

                {/* Search & Filter pills */}
                <div className="relative mb-2">
                  <Search className="absolute left-2 top-2 h-3.5 w-3.5 text-slate-500" />
                  <input
                    type="text"
                    value={enzymeSearchQuery}
                    onChange={(e) => setEnzymeSearchQuery(e.target.value)}
                    placeholder="Search enzyme or motif (e.g. GAATTC)..."
                    className="w-full rounded bg-white pl-7 pr-2 py-1 text-xs text-slate-800 border border-slate-200 focus:outline-none focus:border-pink-500"
                  />
                </div>

                <div className="flex flex-wrap gap-1 mb-2">
                  <button
                    onClick={() => setEnzymeFilterCategory('unique')}
                    className={`px-1.5 py-0.5 rounded text-[10px] font-medium transition-colors ${
                      enzymeFilterCategory === 'unique'
                        ? 'bg-pink-100 text-pink-800 border border-pink-300'
                        : 'bg-white text-slate-600 hover:text-slate-800 border border-slate-200'
                    }`}
                  >
                    1-Cut ({restrictionResult?.unique_cutters.length || 0})
                  </button>
                  <button
                    onClick={() => setEnzymeFilterCategory('two')}
                    className={`px-1.5 py-0.5 rounded text-[10px] font-medium transition-colors ${
                      enzymeFilterCategory === 'two'
                        ? 'bg-pink-100 text-pink-800 border border-pink-300'
                        : 'bg-white text-slate-600 hover:text-slate-800 border border-slate-200'
                    }`}
                  >
                    2-Cut ({restrictionResult?.two_cutters.length || 0})
                  </button>
                  <button
                    onClick={() => setEnzymeFilterCategory('popular')}
                    className={`px-1.5 py-0.5 rounded text-[10px] font-medium transition-colors ${
                      enzymeFilterCategory === 'popular'
                        ? 'bg-pink-100 text-pink-800 border border-pink-300'
                        : 'bg-white text-slate-600 hover:text-slate-800 border border-slate-200'
                    }`}
                  >
                    Popular NEB
                  </button>
                  <button
                    onClick={() => setEnzymeFilterCategory('blunt')}
                    className={`px-1.5 py-0.5 rounded text-[10px] font-medium transition-colors ${
                      enzymeFilterCategory === 'blunt'
                        ? 'bg-pink-100 text-pink-800 border border-pink-300'
                        : 'bg-white text-slate-600 hover:text-slate-800 border border-slate-200'
                    }`}
                  >
                    Blunt
                  </button>
                  <button
                    onClick={() => setEnzymeFilterCategory('all')}
                    className={`px-1.5 py-0.5 rounded text-[10px] font-medium transition-colors ${
                      enzymeFilterCategory === 'all'
                        ? 'bg-pink-100 text-pink-800 border border-pink-300'
                        : 'bg-white text-slate-600 hover:text-slate-800 border border-slate-200'
                    }`}
                  >
                    All
                  </button>
                </div>

                {/* Quick actions */}
                <div className="flex items-center justify-between pb-1 text-[11px] text-slate-600 border-b border-slate-200 mb-1">
                  <span>Selected: {selectedEnzymesForDigest.length}</span>
                  <div className="flex gap-2">
                    <button
                      onClick={() => {
                        if (restrictionResult?.unique_cutters) {
                          setSelectedEnzymes(restrictionResult.unique_cutters.slice(0, 4));
                        }
                      }}
                      className="text-pink-600 hover:text-pink-800 hover:underline"
                    >
                      Pick 1-cutters
                    </button>
                    <button
                      onClick={clearEnzymeSelection}
                      className="text-slate-500 hover:text-slate-700 hover:underline"
                    >
                      Clear
                    </button>
                  </div>
                </div>

                {/* Enzyme List */}
                <div className="flex-1 overflow-y-auto space-y-1 pr-1 font-mono text-xs">
                  {filteredEnzymes.length === 0 ? (
                    <div className="p-3 text-center text-slate-500 font-sans">
                      No matching enzymes found in catalog.
                    </div>
                  ) : (
                    filteredEnzymes.map((enz) => {
                      const isSelected = selectedEnzymesForDigest.includes(enz.name);
                      const cutCount = restrictionResult?.frequency[enz.name] ?? 0;

                      return (
                        <div
                          key={`enz-item-${enz.name}`}
                          onClick={() => toggleEnzymeSelection(enz.name)}
                          className={`flex items-center justify-between p-1.5 rounded cursor-pointer transition-colors border ${
                            isSelected
                              ? 'bg-pink-50 border-pink-200 text-pink-900'
                              : 'bg-slate-50 border-slate-200 hover:bg-blue-50/50 text-slate-700'
                          }`}
                        >
                          <div className="flex items-center gap-2">
                            {isSelected ? (
                              <CheckSquare className="h-3.5 w-3.5 text-pink-600 shrink-0" />
                            ) : (
                              <Square className="h-3.5 w-3.5 text-slate-600 shrink-0" />
                            )}
                            <div>
                              <div className="font-sans font-bold text-xs flex items-center gap-1.5">
                                <span>{enz.name}</span>
                                <span className="text-[10px] text-slate-500 font-mono">
                                  {enz.elucidate || enz.site}
                                </span>
                              </div>
                              <div className="text-[10px] text-slate-500 font-sans">
                                {enz.overhang_type === 'blunt'
                                  ? 'Blunt end'
                                  : `${enz.overhang_size}nt ${enz.overhang_type.replace('_', ' ')} (${enz.overhang_seq})`}
                              </div>
                            </div>
                          </div>

                          <div className="text-right">
                            <span
                              className={`px-1.5 py-0.2 rounded text-[10px] font-sans font-bold ${
                                cutCount === 1
                                  ? 'bg-blue-50 text-blue-700 border border-blue-200'
                                  : cutCount === 2
                                  ? 'bg-amber-50 text-amber-800 border border-amber-200'
                                  : cutCount > 2
                                  ? 'bg-violet-50 text-violet-700 border border-violet-200'
                                  : 'bg-slate-50 text-slate-500'
                              }`}
                            >
                              {cutCount === 1 ? '1 cut' : `${cutCount} cuts`}
                            </span>
                          </div>
                        </div>
                      );
                    })
                  )}
                </div>

                {/* Simulate Digest Button */}
                <button
                  disabled={selectedEnzymesForDigest.length === 0 || isDigesting}
                  onClick={runDigestion}
                  className="mt-2 flex items-center justify-center gap-2 w-full py-1.5 px-3 rounded-lg font-sans font-bold bg-red-600 hover:bg-red-700 text-white disabled:opacity-40 transition-colors shadow-sm"
                >
                  <Scissors className="h-3.5 w-3.5" />
                  <span>
                    {isDigesting
                      ? 'Simulating...'
                      : `Digest with ${selectedEnzymesForDigest.length} Enzyme${
                          selectedEnzymesForDigest.length !== 1 ? 's' : ''
                        }`}
                  </span>
                </button>
              </div>

              {/* Right Column: Virtual Agarose Gel & Fragment Details */}
              <div className="flex-1 flex flex-col">
                {/* Subtab Bar */}
                <div className="flex items-center justify-between pb-2 mb-2 border-b border-slate-200">
                  <div className="flex items-center gap-2">
                    <button
                      onClick={() => setRestrictionSubTab('gel')}
                      className={`px-2.5 py-1 rounded font-medium font-sans text-xs transition-colors ${
                        restrictionSubTab === 'gel'
                          ? 'bg-pink-50 border border-pink-200 text-pink-800 font-bold'
                          : 'text-slate-600 hover:text-slate-800'
                      }`}
                    >
                      Virtual Agarose Gel
                    </button>
                    <button
                      onClick={() => setRestrictionSubTab('fragments')}
                      className={`px-2.5 py-1 rounded font-medium font-sans text-xs transition-colors ${
                        restrictionSubTab === 'fragments'
                          ? 'bg-pink-50 border border-pink-200 text-pink-800 font-bold'
                          : 'text-slate-600 hover:text-slate-800'
                      }`}
                    >
                      Fragments ({digestionResult?.fragments.length || 0})
                    </button>
                  </div>

                  {restrictionSubTab === 'gel' && (
                    <div className="flex items-center gap-3 text-xs">
                      <div className="flex items-center gap-1.5">
                        <span className="text-slate-600">Ladder:</span>
                        <select
                          value={gelLadderType}
                          onChange={(e) => setGelLadderType(e.target.value)}
                          className="rounded bg-white border border-slate-200 px-2 py-0.5 text-slate-800 text-xs"
                        >
                          <option value="1kb_plus">1 kb Plus DNA Ladder</option>
                          <option value="100bp">100 bp DNA Ladder</option>
                        </select>
                      </div>

                      <div className="flex items-center gap-1.5">
                        <span className="text-slate-600">Gel:</span>
                        <select
                          value={gelPercentage}
                          onChange={(e) => setGelPercentage(parseFloat(e.target.value))}
                          className="rounded bg-white border border-slate-200 px-2 py-0.5 text-slate-800 text-xs"
                        >
                          <option value={0.7}>0.7% Agarose (Large &gt;5kb)</option>
                          <option value={1.0}>1.0% Agarose (Standard 0.5-8kb)</option>
                          <option value={1.2}>1.2% Agarose (Medium)</option>
                          <option value={1.5}>1.5% Agarose (Small &lt;2kb)</option>
                          <option value={2.0}>2.0% Agarose (PCR/Small)</option>
                        </select>
                      </div>
                    </div>
                  )}
                </div>

                {/* Subtab Content: Virtual Gel Electrophoresis */}
                {restrictionSubTab === 'gel' && (
                  <div className="flex-1 flex gap-4 min-h-0">
                    {/* Simulated Gel Transilluminator Tank */}
                    <div className="relative flex-1 rounded-lg border-2 border-slate-800/80 bg-gradient-to-b from-[#030712] via-[#050b1d] to-[#01040a] shadow-inner p-3 overflow-hidden flex flex-col">
                      {/* UV Transilluminator Glow */}
                      <div className="absolute inset-0 bg-cyan-950/10 pointer-events-none" />

                      {/* Gel Wells at the top */}
                      <div className="grid grid-cols-3 gap-6 px-6 pb-2 border-b border-cyan-900/30">
                        <div className="flex flex-col items-center">
                          <div className="w-16 h-2 bg-slate-950 rounded-t border-t border-x border-cyan-800/40 shadow-inner" />
                          <span className="text-[10px] text-cyan-400/80 font-sans font-bold mt-1">
                            Lane 1: Ladder
                          </span>
                        </div>

                        <div className="flex flex-col items-center">
                          <div className="w-16 h-2 bg-slate-950 rounded-t border-t border-x border-cyan-800/40 shadow-inner" />
                          <span className="text-[10px] text-slate-400 font-sans font-bold mt-1">
                            Lane 2: Uncut
                          </span>
                        </div>

                        <div className="flex flex-col items-center">
                          <div className="w-16 h-2 bg-slate-950 rounded-t border-t border-x border-pink-700/60 shadow-inner" />
                          <span className="text-[10px] text-pink-300 font-sans font-bold mt-1">
                            Lane 3: Digest ({selectedEnzymesForDigest.join('+') || 'None'})
                          </span>
                        </div>
                      </div>

                      {/* Gel Bands Area */}
                      <div className="relative flex-1 grid grid-cols-3 gap-6 px-6">
                        {/* Lane 1: Ladder */}
                        <div className="relative h-full">
                          {(() => {
                            let lastShownY = -999;
                            return (digestionResult?.gel_migration?.ladder_lane || []).map((band, idx) => {
                              const showLabel = Math.abs(band.y_percent - lastShownY) >= 5.2;
                              if (showLabel) lastShownY = band.y_percent;
                              return (
                                <div
                                  key={`ladder-band-${idx}`}
                                  style={{ top: `${band.y_percent}%` }}
                                  className="absolute left-1/2 -translate-x-1/2 w-14 h-[3px] rounded-full group cursor-pointer"
                                >
                                  <div
                                    className="w-full h-full rounded-full bg-cyan-400 shadow-[0_0_8px_rgba(34,211,238,0.8)]"
                                    style={{ opacity: band.intensity }}
                                  />
                                  <span
                                    className={`absolute left-16 -top-1.5 text-[9px] font-mono text-cyan-400 whitespace-nowrap ${
                                      showLabel ? 'opacity-80 group-hover:opacity-100' : 'opacity-0 group-hover:opacity-100'
                                    } group-hover:text-cyan-200`}
                                  >
                                    {band.label}
                                  </span>
                                </div>
                              );
                            });
                          })()}
                        </div>

                        {/* Lane 2: Uncut Control */}
                        <div className="relative h-full">
                          {digestionResult?.gel_migration?.uncut_lane.map((band, idx) => (
                            <div
                              key={`uncut-band-${idx}`}
                              style={{ top: `${band.y_percent}%` }}
                              className="absolute left-1/2 -translate-x-1/2 w-14 h-[3px] rounded-full cursor-pointer group"
                              onClick={() => {
                                setSelection({ start: 1, end: activePlasmid.length });
                                setCaretPosition(1);
                              }}
                            >
                              <div className="w-full h-full rounded-full bg-sky-300 shadow-[0_0_8px_rgba(125,211,252,0.8)] opacity-90" />
                              <span className="absolute left-16 -top-1.5 text-[9px] font-mono text-sky-400 whitespace-nowrap opacity-80 group-hover:opacity-100">
                                {formatBp(band.bp)} bp
                              </span>
                            </div>
                          ))}
                        </div>

                        {/* Lane 3: Digested Sample */}
                        <div className="relative h-full">
                          {digestionResult?.gel_migration?.sample_lane.map((band, idx) => (
                            <div
                              key={`sample-band-${idx}`}
                              style={{ top: `${band.y_percent}%` }}
                              className="absolute left-1/2 -translate-x-1/2 w-16 h-[3.5px] rounded-full cursor-pointer group transition-transform hover:scale-110 z-10"
                              onMouseEnter={() => setHoveredBand(band)}
                              onMouseLeave={() => setHoveredBand(null)}
                              onClick={() => {
                                if (band.start && band.end) {
                                  setSelection({ start: band.start, end: band.end });
                                  setCaretPosition(band.start);
                                }
                              }}
                            >
                              <div
                                className="w-full h-full rounded-full bg-gradient-to-r from-pink-400 via-amber-200 to-pink-400 shadow-[0_0_12px_rgba(244,114,182,0.9)]"
                                style={{ opacity: Math.max(0.4, band.intensity) }}
                              />
                              <span className="absolute left-18 -top-1.5 text-[10px] font-mono font-bold text-pink-300 whitespace-nowrap drop-shadow">
                                {formatBp(band.bp)} bp
                              </span>
                            </div>
                          ))}
                        </div>
                      </div>
                    </div>

                    {/* Band Inspector Side-card */}
                    <div className="w-64 rounded border border-slate-200 bg-white p-3 flex flex-col justify-between">
                      <div>
                        <div className="flex items-center gap-1.5 text-pink-800 font-bold mb-2">
                          <Sparkles className="h-4 w-4 text-pink-600" />
                          <span>Band Inspection</span>
                        </div>

                        {hoveredBand ? (
                          <div className="space-y-2 text-xs">
                            <div className="p-2 rounded bg-slate-50 border border-slate-200">
                              <div className="text-[10px] text-slate-500 uppercase font-bold">
                                Fragment #{hoveredBand.fragment_index}
                              </div>
                              <div className="text-lg font-bold text-pink-800 font-mono">
                                {formatBp(hoveredBand.bp)} bp
                              </div>
                            </div>

                            <div className="space-y-1 font-mono text-[11px]">
                              <div className="flex justify-between">
                                <span className="text-slate-500 font-sans">Coordinates:</span>
                                <span className="text-slate-700">
                                  {formatBp(hoveredBand.start)} .. {formatBp(hoveredBand.end)}
                                </span>
                              </div>
                              <div className="flex justify-between">
                                <span className="text-slate-500 font-sans">5' Enzyme Cut:</span>
                                <span className="text-blue-600">{hoveredBand.left_enzyme}</span>
                              </div>
                              <div className="flex justify-between">
                                <span className="text-slate-500 font-sans">3' Enzyme Cut:</span>
                                <span className="text-amber-700">{hoveredBand.right_enzyme}</span>
                              </div>
                            </div>
                          </div>
                        ) : (
                          <div className="text-slate-500 text-xs space-y-2 font-sans py-2">
                            <p>
                              Hover over any fluorescent DNA band in Lane 3 to inspect fragment coordinates and terminal overhangs.
                            </p>
                            <p className="text-blue-600">
                              Click any band to immediately highlight that fragment in the Circular Map and Sequence Editor.
                            </p>
                          </div>
                        )}
                      </div>

                      <div className="border-t border-slate-200 pt-2 text-[10px] text-slate-500">
                        Mobility modeled via log10(fragment size) electrophoretic migration on {gelPercentage}% agarose.
                      </div>
                    </div>
                  </div>
                )}

                {/* Subtab Content: Fragment Table */}
                {restrictionSubTab === 'fragments' && (
                  <div className="flex-1 overflow-y-auto">
                    {!digestionResult || digestionResult.fragments.length === 0 ? (
                      <div className="p-4 text-center text-slate-500 font-sans">
                        No digestion performed yet. Select enzymes on the left and click "Digest".
                      </div>
                    ) : (
                      <table className="w-full text-left font-sans text-xs">
                        <thead>
                          <tr className="border-b border-slate-200 text-[11px] uppercase text-slate-500">
                            <th className="pb-1">#</th>
                            <th className="pb-1">Size (bp)</th>
                            <th className="pb-1">Coordinates</th>
                            <th className="pb-1">5' Cleavage End</th>
                            <th className="pb-1">3' Cleavage End</th>
                            <th className="pb-1">GC%</th>
                            <th className="pb-1">Molecular Wt.</th>
                            <th className="pb-1 text-right">Action</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100 font-mono text-xs">
                          {digestionResult.fragments.map((frag) => (
                            <tr
                              key={`frag-row-${frag.index}`}
                              className="hover:bg-blue-50/50 transition-colors"
                            >
                              <td className="py-1.5 font-bold text-pink-800">#{frag.index}</td>
                              <td className="py-1.5 font-bold text-slate-900">
                                {formatBp(frag.length)} bp
                              </td>
                              <td className="py-1.5">
                                <span className="text-slate-700">
                                  {formatBp(frag.start)} .. {formatBp(frag.end)}
                                </span>
                                {frag.spans_origin && (
                                  <span className="ml-1.5 px-1 py-0.2 rounded bg-amber-50 border border-amber-200 text-amber-800 text-[9px] font-sans font-bold">
                                    Origin-Spanning
                                  </span>
                                )}
                              </td>
                              <td className="py-1.5">
                                <span className="font-sans font-medium text-blue-600">
                                  {frag.left_enzyme}
                                </span>{' '}
                                <span className="text-[10px] text-slate-500">
                                  ({frag.left_end_type}
                                  {frag.left_overhang ? `: ${frag.left_overhang}` : ''})
                                </span>
                              </td>
                              <td className="py-1.5">
                                <span className="font-sans font-medium text-amber-700">
                                  {frag.right_enzyme}
                                </span>{' '}
                                <span className="text-[10px] text-slate-500">
                                  ({frag.right_end_type}
                                  {frag.right_overhang ? `: ${frag.right_overhang}` : ''})
                                </span>
                              </td>
                              <td className="py-1.5 text-emerald-700">{frag.gc_percent}%</td>
                              <td className="py-1.5 text-slate-600">
                                {formatBp(Math.round(frag.molecular_weight_da))} Da
                              </td>
                              <td className="py-1.5 text-right font-sans">
                                <button
                                  onClick={() => {
                                    setSelection({ start: frag.start, end: frag.end });
                                    setCaretPosition(frag.start);
                                  }}
                                  className="px-2 py-0.5 rounded bg-blue-50 hover:bg-slate-200 text-pink-800 hover:text-pink-900 transition-colors text-[11px]"
                                >
                                  Select Range
                                </button>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    )}
                  </div>
                )}
              </div>
            </div>
          )}

          {activeTab === 'primers' && <PrimersPcrPanel />}

          {activeTab === 'cloning' && <CloningAssemblyPanel />}
        </div>
      )}
    </div>
  );
};
