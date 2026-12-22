import React, { useState, useMemo, useEffect } from 'react';
import { useDnaStore } from '../../store/dnaStore';
import { dnaApi } from '../../services/api';
import { formatBp } from '../../utils/dnaUtils';
import { AssemblyFragmentInput, AssemblyProduct } from '../../types/dna';
import {
  Share2,
  Plus,
  Trash2,
  Scissors,
  Layers,
  GitMerge,
  History,
  CheckCircle2,
  AlertTriangle,
  XCircle,
  Loader2,
  ExternalLink,
  ArrowRight,
  Copy,
} from 'lucide-react';

interface LocalFragment {
  key: string;
  source: 'doc' | 'custom';
  plasmidId: string;
  name: string;
  sequence: string;
  topology: 'circular' | 'linear';
}

export const CloningAssemblyPanel: React.FC = () => {
  const {
    plasmids,
    activePlasmidId,
    selection,
    assemblyResult,
    setAssemblyResult,
    assemblyError,
    setAssemblyError,
    cloningHistory,
    commitAssemblyProduct,
    loadCloningHistory,
  } = useDnaStore();

  const activePlasmid = plasmids.find((p) => p.id === activePlasmidId);

  const [subTab, setSubTab] = useState<'restriction' | 'insert' | 'gibson' | 'golden_gate' | 'history'>('restriction');
  const [isRunning, setIsRunning] = useState(false);
  const [customProductName, setCustomProductName] = useState('');
  const [copiedIdx, setCopiedIdx] = useState<number | null>(null);

  // Limit searchable dropdown options so 5,000+ plasmid workspace stays snappy
  const [docFilter, setDocFilter] = useState('');
  const docOptions = useMemo(() => {
    const q = docFilter.trim().toLowerCase();
    const list = q
      ? plasmids.filter((p) => p.name.toLowerCase().includes(q))
      : plasmids;
    return list.slice(0, 80);
  }, [plasmids, docFilter]);

  // Fragment builder list (shared for restriction, gibson, golden_gate)
  const [fragments, setFragments] = useState<LocalFragment[]>(() => [
    {
      key: 'frag_1',
      source: 'doc',
      plasmidId: activePlasmidId || '',
      name: activePlasmid?.name || 'Vector',
      sequence: '',
      topology: activePlasmid?.topology || 'circular',
    },
    {
      key: 'frag_2',
      source: 'custom',
      plasmidId: '',
      name: 'Insert',
      sequence: '',
      topology: 'linear',
    },
  ]);

  // Method-specific parameters
  const [enzymesInput, setEnzymesInput] = useState('EcoRI, BamHI');
  const [allowBlunt, setAllowBlunt] = useState(true);
  const [circularOnly, setCircularOnly] = useState(true);
  const [minOverlap, setMinOverlap] = useState(20);
  const [ggEnzyme, setGgEnzyme] = useState('BsaI');

  // Direct fragment insertion state
  const [insertPos, setInsertPos] = useState<number>(1);
  const [replaceEnd, setReplaceEnd] = useState<string>('');
  const [revCompInsert, setRevCompInsert] = useState(false);
  const [directInsertName, setDirectInsertName] = useState('Insert');
  const [directInsertSeq, setDirectInsertSeq] = useState('');

  useEffect(() => {
    if (subTab === 'history' && activePlasmidId) {
      loadCloningHistory(activePlasmidId);
    }
  }, [subTab, activePlasmidId, loadCloningHistory]);

  if (!activePlasmid) return null;

  const updateFragment = (key: string, patch: Partial<LocalFragment>) => {
    setFragments((prev) => prev.map((f) => (f.key === key ? { ...f, ...patch } : f)));
  };

  const addFragment = () => {
    setFragments((prev) => [
      ...prev,
      {
        key: `frag_${Date.now()}`,
        source: 'custom',
        plasmidId: '',
        name: `Part_${prev.length + 1}`,
        sequence: '',
        topology: 'linear',
      },
    ]);
  };

  const removeFragment = (key: string) => {
    setFragments((prev) => (prev.length > 2 ? prev.filter((f) => f.key !== key) : prev));
  };

  const toInputPayload = (list: LocalFragment[]): AssemblyFragmentInput[] =>
    list.map((f) => {
      if (f.source === 'doc' && f.plasmidId) {
        const doc = plasmids.find((p) => p.id === f.plasmidId);
        return {
          plasmid_id: f.plasmidId,
          name: doc?.name || f.name,
          topology: doc?.topology || f.topology,
        };
      }
      return {
        name: f.name || 'Fragment',
        sequence: f.sequence,
        topology: f.topology,
      };
    });

  const handleRunAssembly = async () => {
    setIsRunning(true);
    setAssemblyError(null);
    setAssemblyResult(null);

    try {
      if (subTab === 'insert') {
        if (!directInsertSeq.trim()) {
          throw new Error('Enter a DNA sequence to insert.');
        }
        const repEnd = replaceEnd.trim() ? parseInt(replaceEnd, 10) : undefined;
        const res = await dnaApi.simulateFragmentInsertion({
          vector: {
            plasmid_id: activePlasmid.id,
            name: activePlasmid.name,
            topology: activePlasmid.topology,
          },
          insert: {
            name: directInsertName || 'Insert',
            sequence: directInsertSeq,
            topology: 'linear',
          },
          position: insertPos,
          replace_end: Number.isFinite(repEnd) ? repEnd : undefined,
          reverse_complement_insert: revCompInsert,
        });
        setAssemblyResult(res);
        return;
      }

      const payloadFrags = toInputPayload(fragments);
      for (const pf of payloadFrags) {
        if (!pf.plasmid_id && !pf.sequence?.trim()) {
          throw new Error(`Fragment "${pf.name}" has an empty DNA sequence.`);
        }
      }

      if (subTab === 'restriction') {
        const enzList = enzymesInput
          .split(',')
          .map((s) => s.trim())
          .filter(Boolean);
        if (enzList.length === 0) {
          throw new Error('Specify at least one restriction enzyme (e.g. EcoRI, BamHI).');
        }
        const res = await dnaApi.simulateRestrictionCloning({
          fragments: payloadFrags,
          enzymes: enzList,
          allow_blunt: allowBlunt,
          circular_only: circularOnly,
        });
        setAssemblyResult(res);
      } else if (subTab === 'gibson') {
        const res = await dnaApi.simulateGibsonAssembly({
          fragments: payloadFrags,
          min_overlap: minOverlap,
          circular_only: circularOnly,
        });
        setAssemblyResult(res);
      } else if (subTab === 'golden_gate') {
        const res = await dnaApi.simulateGoldenGate({
          fragments: payloadFrags,
          enzymes: [ggEnzyme],
          circular_only: circularOnly,
        });
        setAssemblyResult(res);
      }
    } catch (e: any) {
      setAssemblyError(e.message || 'Assembly simulation failed.');
    } finally {
      setIsRunning(false);
    }
  };

  const handleCopySeq = (prod: AssemblyProduct) => {
    navigator.clipboard?.writeText(prod.sequence);
    setCopiedIdx(prod.index);
    setTimeout(() => setCopiedIdx(null), 1500);
  };

  return (
    <div className="flex h-full flex-col gap-2 text-xs">
      {/* Sub-tab bar */}
      <div className="flex items-center justify-between border-b border-slate-200 pb-1.5 font-sans">
        <div className="flex items-center gap-1">
          <button
            onClick={() => {
              setSubTab('restriction');
              setAssemblyResult(null);
              setAssemblyError(null);
            }}
            className={`flex items-center gap-1.5 rounded px-2.5 py-1 font-medium transition-colors ${
              subTab === 'restriction'
                ? 'bg-emerald-50 border border-emerald-200 text-emerald-800 font-bold'
                : 'text-slate-600 hover:text-slate-800'
            }`}
          >
            <Scissors className="h-3.5 w-3.5" />
            <span>Restriction Cloning</span>
          </button>

          <button
            onClick={() => {
              setSubTab('insert');
              setAssemblyResult(null);
              setAssemblyError(null);
            }}
            className={`flex items-center gap-1.5 rounded px-2.5 py-1 font-medium transition-colors ${
              subTab === 'insert'
                ? 'bg-emerald-50 border border-emerald-200 text-emerald-800 font-bold'
                : 'text-slate-600 hover:text-slate-800'
            }`}
          >
            <ArrowRight className="h-3.5 w-3.5" />
            <span>Insert Fragment</span>
          </button>

          <button
            onClick={() => {
              setSubTab('gibson');
              setAssemblyResult(null);
              setAssemblyError(null);
            }}
            className={`flex items-center gap-1.5 rounded px-2.5 py-1 font-medium transition-colors ${
              subTab === 'gibson'
                ? 'bg-emerald-50 border border-emerald-200 text-emerald-800 font-bold'
                : 'text-slate-600 hover:text-slate-800'
            }`}
          >
            <GitMerge className="h-3.5 w-3.5" />
            <span>Gibson Assembly</span>
          </button>

          <button
            onClick={() => {
              setSubTab('golden_gate');
              setAssemblyResult(null);
              setAssemblyError(null);
            }}
            className={`flex items-center gap-1.5 rounded px-2.5 py-1 font-medium transition-colors ${
              subTab === 'golden_gate'
                ? 'bg-emerald-50 border border-emerald-200 text-emerald-800 font-bold'
                : 'text-slate-600 hover:text-slate-800'
            }`}
          >
            <Layers className="h-3.5 w-3.5" />
            <span>Golden Gate</span>
          </button>

          <button
            onClick={() => setSubTab('history')}
            className={`flex items-center gap-1.5 rounded px-2.5 py-1 font-medium transition-colors ${
              subTab === 'history'
                ? 'bg-emerald-50 border border-emerald-200 text-emerald-800 font-bold'
                : 'text-slate-600 hover:text-slate-800'
            }`}
          >
            <History className="h-3.5 w-3.5" />
            <span>History</span>
          </button>
        </div>

        <div className="flex items-center gap-1.5 text-[11px] text-slate-600">
          <Share2 className="h-3 w-3 text-emerald-700" />
          <span>Engine: pydna.assembly2</span>
        </div>
      </div>

      {assemblyError && (
        <div className="flex items-center gap-2 rounded border border-rose-200 bg-rose-50 px-2.5 py-1 text-rose-700 font-sans">
          <XCircle className="h-3.5 w-3.5 shrink-0" />
          <span>{assemblyError}</span>
        </div>
      )}

      {/* === HISTORY SUBTAB === */}
      {subTab === 'history' ? (
        <div className="flex-1 overflow-y-auto">
          {cloningHistory.length === 0 ? (
            <div className="p-4 text-center text-slate-500 font-sans">
              No cloning or revision history found for <span className="text-slate-700 font-semibold">{activePlasmid.name}</span>.
            </div>
          ) : (
            <table className="w-full text-left text-[11px]">
              <thead>
                <tr className="border-b border-slate-200 text-[10px] uppercase text-slate-500 font-sans">
                  <th className="pb-1">Version</th>
                  <th className="pb-1">Length</th>
                  <th className="pb-1">Operation / Provenance</th>
                  <th className="pb-1 text-right">Timestamp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 font-mono">
                {cloningHistory.map((h) => (
                  <tr key={h.id} className="hover:bg-blue-50/50">
                    <td className="py-1.5 font-bold text-emerald-700">v{h.version_number}</td>
                    <td className="py-1.5 text-slate-800">{formatBp(h.length)} bp</td>
                    <td className="py-1.5 font-sans text-slate-700">{h.operation_description}</td>
                    <td className="py-1.5 text-right text-slate-500">
                      {h.created_at ? new Date(h.created_at).toLocaleString() : '-'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      ) : (
        <div className="flex flex-1 gap-3 min-h-0">
          {/* Left Column: Inputs */}
          <div className="w-96 shrink-0 flex flex-col gap-2 border-r border-slate-200 pr-3 font-sans overflow-y-auto">
            {subTab === 'insert' ? (
              <>
                <div className="text-[11px] text-slate-600">
                  Target Vector: <span className="font-bold text-slate-800">{activePlasmid.name}</span> ({formatBp(activePlasmid.length)} bp)
                </div>

                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="text-[10px] uppercase text-slate-500 font-bold">Insert At (1-based)</label>
                    <input
                      type="number"
                      min={0}
                      max={activePlasmid.length}
                      value={insertPos}
                      onChange={(e) => setInsertPos(Number(e.target.value))}
                      className="w-full rounded border border-slate-200 bg-white px-2 py-1 font-mono text-slate-800"
                    />
                  </div>
                  <div>
                    <label className="text-[10px] uppercase text-slate-500 font-bold">Replace End (opt.)</label>
                    <input
                      type="number"
                      value={replaceEnd}
                      onChange={(e) => setReplaceEnd(e.target.value)}
                      placeholder="None"
                      className="w-full rounded border border-slate-200 bg-white px-2 py-1 font-mono text-slate-800"
                    />
                  </div>
                </div>

                {selection && (
                  <button
                    onClick={() => {
                      setInsertPos(selection.start);
                      setReplaceEnd(String(selection.end));
                    }}
                    className="rounded border border-slate-300 bg-white py-0.5 text-[10px] text-blue-700 hover:bg-blue-50"
                  >
                    Use Selection to Replace ({formatBp(selection.start)}..{formatBp(selection.end)})
                  </button>
                )}

                <div>
                  <label className="text-[10px] uppercase text-slate-500 font-bold">Insert Name</label>
                  <input
                    type="text"
                    value={directInsertName}
                    onChange={(e) => setDirectInsertName(e.target.value)}
                    className="w-full rounded border border-slate-200 bg-white px-2 py-1 text-slate-800"
                  />
                </div>

                <div>
                  <label className="text-[10px] uppercase text-slate-500 font-bold">Insert DNA Sequence</label>
                  <textarea
                    rows={3}
                    value={directInsertSeq}
                    onChange={(e) => setDirectInsertSeq(e.target.value.toUpperCase())}
                    placeholder="ATGGTGAGCAAGGGCGAGGAG..."
                    className="w-full rounded border border-slate-200 bg-white px-2 py-1 font-mono text-[11px] text-emerald-800"
                  />
                </div>

                <label className="flex items-center gap-1.5 text-[11px] text-slate-700 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={revCompInsert}
                    onChange={(e) => setRevCompInsert(e.target.checked)}
                  />
                  Insert as reverse complement (flip orientation)
                </label>
              </>
            ) : (
              <>
                <div className="flex items-center justify-between gap-2">
                  <input
                    type="text"
                    value={docFilter}
                    onChange={(e) => setDocFilter(e.target.value)}
                    placeholder="Filter workspace docs..."
                    className="flex-1 rounded border border-slate-200 bg-white px-2 py-0.5 text-[11px] text-slate-700"
                  />
                  <button
                    onClick={addFragment}
                    className="inline-flex items-center gap-1 rounded bg-blue-50 px-2 py-0.5 text-[11px] text-emerald-800 hover:bg-slate-200"
                  >
                    <Plus className="h-3 w-3" /> Fragment
                  </button>
                </div>

                <div className="space-y-1.5">
                  {fragments.map((f, idx) => (
                    <div
                      key={f.key}
                      className="rounded border border-slate-200 bg-white p-1.5 space-y-1"
                    >
                      <div className="flex items-center justify-between gap-1">
                        <span className="text-[10px] font-bold uppercase text-emerald-700">
                          #{idx + 1}
                        </span>
                        <select
                          value={f.source}
                          onChange={(e) =>
                            updateFragment(f.key, { source: e.target.value as 'doc' | 'custom' })
                          }
                          className="rounded border border-slate-200 bg-slate-50 px-1.5 py-0.5 text-[10px] text-slate-700"
                        >
                          <option value="doc">Workspace Doc</option>
                          <option value="custom">Paste DNA</option>
                        </select>
                        <select
                          value={f.topology}
                          onChange={(e) =>
                            updateFragment(f.key, { topology: e.target.value as 'circular' | 'linear' })
                          }
                          className="rounded border border-slate-200 bg-slate-50 px-1.5 py-0.5 text-[10px] text-slate-700"
                        >
                          <option value="circular">Circular</option>
                          <option value="linear">Linear</option>
                        </select>
                        {fragments.length > 2 && (
                          <button
                            onClick={() => removeFragment(f.key)}
                            className="text-slate-500 hover:text-rose-400"
                          >
                            <Trash2 className="h-3 w-3" />
                          </button>
                        )}
                      </div>

                      {f.source === 'doc' ? (
                        <select
                          value={f.plasmidId}
                          onChange={(e) => {
                            const doc = plasmids.find((p) => p.id === e.target.value);
                            updateFragment(f.key, {
                              plasmidId: e.target.value,
                              name: doc?.name || f.name,
                              topology: doc?.topology || f.topology,
                            });
                          }}
                          className="w-full rounded border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] text-slate-800"
                        >
                          <option value="">Select plasmid...</option>
                          {docOptions.map((p) => (
                            <option key={p.id} value={p.id}>
                              {p.name} ({formatBp(p.length)} bp)
                            </option>
                          ))}
                        </select>
                      ) : (
                        <div className="space-y-1">
                          <input
                            type="text"
                            value={f.name}
                            onChange={(e) => updateFragment(f.key, { name: e.target.value })}
                            placeholder="Fragment name"
                            className="w-full rounded border border-slate-200 bg-slate-50 px-2 py-0.5 text-[10px] text-slate-800"
                          />
                          <textarea
                            rows={2}
                            value={f.sequence}
                            onChange={(e) =>
                              updateFragment(f.key, { sequence: e.target.value.toUpperCase() })
                            }
                            placeholder="Paste DNA sequence..."
                            className="w-full rounded border border-slate-200 bg-slate-50 px-2 py-0.5 font-mono text-[10px] text-emerald-800"
                          />
                        </div>
                      )}
                    </div>
                  ))}
                </div>

                {/* Method Options */}
                {subTab === 'restriction' && (
                  <div className="space-y-1.5 pt-1 border-t border-slate-200">
                    <div>
                      <label className="text-[10px] uppercase text-slate-500 font-bold">
                        Enzymes (comma-separated)
                      </label>
                      <input
                        type="text"
                        value={enzymesInput}
                        onChange={(e) => setEnzymesInput(e.target.value)}
                        placeholder="EcoRI, BamHI"
                        className="w-full rounded border border-slate-200 bg-white px-2 py-1 font-mono text-pink-800"
                      />
                    </div>
                    <div className="flex items-center gap-3 text-[11px] text-slate-700">
                      <label className="flex items-center gap-1 cursor-pointer">
                        <input type="checkbox" checked={allowBlunt} onChange={(e) => setAllowBlunt(e.target.checked)} />
                        Allow Blunt
                      </label>
                      <label className="flex items-center gap-1 cursor-pointer">
                        <input type="checkbox" checked={circularOnly} onChange={(e) => setCircularOnly(e.target.checked)} />
                        Circular Only
                      </label>
                    </div>
                  </div>
                )}

                {subTab === 'gibson' && (
                  <div className="flex items-center justify-between gap-2 pt-1 border-t border-slate-200">
                    <div className="flex items-center gap-1.5">
                      <span className="text-[10px] uppercase text-slate-500 font-bold">Min Overlap:</span>
                      <input
                        type="number"
                        min={12}
                        max={80}
                        value={minOverlap}
                        onChange={(e) => setMinOverlap(Number(e.target.value))}
                        className="w-16 rounded border border-slate-200 bg-white px-1.5 py-0.5 font-mono text-slate-800"
                      />
                      <span className="text-slate-500">bp</span>
                    </div>
                    <label className="flex items-center gap-1 text-[11px] text-slate-700 cursor-pointer">
                      <input type="checkbox" checked={circularOnly} onChange={(e) => setCircularOnly(e.target.checked)} />
                      Circular
                    </label>
                  </div>
                )}

                {subTab === 'golden_gate' && (
                  <div className="flex items-center justify-between gap-2 pt-1 border-t border-slate-200">
                    <div className="flex items-center gap-1.5">
                      <span className="text-[10px] uppercase text-slate-500 font-bold">Type IIS:</span>
                      <select
                        value={ggEnzyme}
                        onChange={(e) => setGgEnzyme(e.target.value)}
                        className="rounded border border-slate-200 bg-white px-2 py-0.5 font-mono text-pink-800"
                      >
                        <option value="BsaI">BsaI (GGTCTC)</option>
                        <option value="BsmBI">BsmBI (CGTCTC)</option>
                        <option value="BbsI">BbsI (GAAGAC)</option>
                        <option value="SapI">SapI (GCTCTTC)</option>
                      </select>
                    </div>
                    <label className="flex items-center gap-1 text-[11px] text-slate-700 cursor-pointer">
                      <input type="checkbox" checked={circularOnly} onChange={(e) => setCircularOnly(e.target.checked)} />
                      Circular
                    </label>
                  </div>
                )}
              </>
            )}

            <button
              onClick={handleRunAssembly}
              disabled={isRunning}
              className="mt-auto flex items-center justify-center gap-2 rounded bg-emerald-600 py-1.5 font-bold text-white hover:bg-emerald-500 disabled:opacity-50"
            >
              {isRunning ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Share2 className="h-3.5 w-3.5" />}
              <span>{isRunning ? 'Assembling...' : 'Simulate Assembly'}</span>
            </button>
          </div>

          {/* Right Column: Validation & Recombinant Products */}
          <div className="flex-1 overflow-y-auto space-y-2">
            {!assemblyResult ? (
              <div className="p-4 text-center text-slate-500 font-sans">
                Configure your fragments and click <span className="text-emerald-800 font-semibold">Simulate Assembly</span> to validate compatibility, inspect junctions, and generate recombinant plasmids with preserved annotations.
              </div>
            ) : (
              <>
                <div
                  className={`flex items-center justify-between rounded border px-2.5 py-1.5 font-sans ${
                    assemblyResult.valid
                      ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
                      : 'border-rose-200 bg-rose-50 text-rose-700'
                  }`}
                >
                  <div className="flex items-center gap-2 font-bold">
                    {assemblyResult.valid ? (
                      <CheckCircle2 className="h-4 w-4" />
                    ) : (
                      <XCircle className="h-4 w-4" />
                    )}
                    <span>
                      {assemblyResult.valid
                        ? `${assemblyResult.method}: ${assemblyResult.product_count} recombinant product${assemblyResult.product_count !== 1 ? 's' : ''} predicted`
                        : `${assemblyResult.method}: incompatible fragments`}
                    </span>
                  </div>
                  {assemblyResult.valid && (
                    <input
                      type="text"
                      value={customProductName}
                      onChange={(e) => setCustomProductName(e.target.value)}
                      placeholder="Custom construct name..."
                      className="rounded border border-slate-300 bg-white px-2 py-0.5 text-[11px] font-normal text-slate-800"
                    />
                  )}
                </div>

                {assemblyResult.errors.length > 0 && (
                  <ul className="rounded border border-rose-200 bg-white p-2 text-[11px] text-rose-700 font-sans space-y-0.5">
                    {assemblyResult.errors.map((err, i) => (
                      <li key={i}>• {err}</li>
                    ))}
                  </ul>
                )}

                {assemblyResult.warnings.length > 0 && (
                  <ul className="rounded border border-amber-200 bg-amber-50 p-2 text-[11px] text-amber-800 font-sans space-y-0.5">
                    {assemblyResult.warnings.map((w, i) => (
                      <li key={i} className="flex items-center gap-1.5">
                        <AlertTriangle className="h-3 w-3 shrink-0" />
                        <span>{w}</span>
                      </li>
                    ))}
                  </ul>
                )}

                {/* Detected Junctions */}
                {assemblyResult.validation?.junctions?.length > 0 && (
                  <div className="flex flex-wrap gap-1.5 font-mono text-[10px]">
                    {assemblyResult.validation.junctions.map((j, i) => (
                      <span
                        key={i}
                        className="rounded border border-blue-200 bg-blue-50 px-2 py-0.5 text-blue-700"
                      >
                        {j.left_fragment} → {j.right_fragment}
                        {j.overlap_length > 0 ? ` (${j.overlap_length} bp)` : ''}
                        {j.overlap_seq ? `: ${j.overlap_seq.slice(0, 18)}${j.overlap_seq.length > 18 ? '…' : ''}` : ''}
                      </span>
                    ))}
                  </div>
                )}

                {/* Recombinant Product Table */}
                {assemblyResult.products.length > 0 && (
                  <table className="w-full text-left text-[11px]">
                    <thead>
                      <tr className="border-b border-slate-200 text-[10px] uppercase text-slate-500 font-sans">
                        <th className="pb-1">#</th>
                        <th className="pb-1">Construct</th>
                        <th className="pb-1">Length</th>
                        <th className="pb-1">Topology</th>
                        <th className="pb-1">Features</th>
                        <th className="pb-1">GC% / MW</th>
                        <th className="pb-1 text-right">Actions</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 font-mono">
                      {assemblyResult.products.map((prod) => (
                        <tr key={`asm-prod-${prod.index}`} className="hover:bg-blue-50/50">
                          <td className="py-1.5 font-bold text-emerald-700">#{prod.index}</td>
                          <td className="py-1.5 font-sans text-slate-800 max-w-[180px] truncate">
                            {prod.name}
                            {prod.remaining_type_iis_sites === 0 && prod.method === 'Golden Gate' && (
                              <span className="ml-1 rounded bg-emerald-50 px-1 text-[9px] font-bold text-emerald-800">
                                Scarless
                              </span>
                            )}
                          </td>
                          <td className="py-1.5 font-bold text-slate-900">{formatBp(prod.length)} bp</td>
                          <td className="py-1.5 uppercase text-[10px] text-blue-600">{prod.topology}</td>
                          <td className="py-1.5 text-slate-700 font-sans">{prod.feature_count} preserved</td>
                          <td className="py-1.5 text-slate-600">
                            {prod.gc_percent}% · {formatBp(Math.round(prod.molecular_weight_da))} Da
                          </td>
                          <td className="py-1.5 text-right font-sans">
                            <div className="flex items-center justify-end gap-1">
                              <button
                                onClick={() => handleCopySeq(prod)}
                                className="rounded bg-blue-50 p-1 text-slate-700 hover:bg-slate-200"
                                title="Copy recombinant sequence"
                              >
                                {copiedIdx === prod.index ? (
                                  <CheckCircle2 className="h-3 w-3 text-emerald-700" />
                                ) : (
                                  <Copy className="h-3 w-3" />
                                )}
                              </button>
                              <button
                                onClick={() => commitAssemblyProduct(prod, customProductName)}
                                className="inline-flex items-center gap-1 rounded bg-emerald-600 px-2 py-0.5 text-[10px] font-bold text-white hover:bg-emerald-500"
                                title="Save recombinant plasmid to database and open map"
                              >
                                <ExternalLink className="h-2.5 w-2.5" /> Save & Open
                              </button>
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
