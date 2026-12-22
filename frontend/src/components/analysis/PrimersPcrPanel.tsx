import React, { useState, useEffect } from 'react';
import { useDnaStore } from '../../store/dnaStore';
import { formatBp } from '../../utils/dnaUtils';
import {
  Sparkles,
  Play,
  ArrowLeftRight,
  BookmarkPlus,
  Copy,
  Download,
  ExternalLink,
  AlertTriangle,
  CheckCircle2,
  XCircle,
  Loader2,
  FlaskConical,
  Crosshair,
} from 'lucide-react';
import { PcrProduct } from '../../types/dna';

export const PrimersPcrPanel: React.FC = () => {
  const {
    plasmids,
    activePlasmidId,
    selection,
    setSelection,
    setCaretPosition,
    primerForwardName,
    primerForwardSeq,
    primerReverseName,
    primerReverseSeq,
    setForwardPrimer,
    setReversePrimer,
    swapPrimers,
    primerSaltPreset,
    setPrimerSaltPreset,
    primerDesignResult,
    pcrResult,
    isDesigningPrimers,
    isSimulatingPcr,
    primerError,
    runPrimerDesign,
    runPcrSimulation,
    loadDesignedPairIntoPcr,
    savePrimerAsFeature,
    createDocumentFromAmplicon,
  } = useDnaStore();

  const activePlasmid = plasmids.find((p) => p.id === activePlasmidId);

  const [subTab, setSubTab] = useState<'design' | 'pcr' | 'gel'>('design');

  useEffect(() => {
    const demo = new URLSearchParams(window.location.search).get('primers');
    if (!demo || !activePlasmidId) return;
    const t = setTimeout(() => {
      if (demo === 'design') {
        runPrimerDesign({
          product_size_min: 150,
          product_size_max: 800,
          primer_min_size: 18,
          primer_opt_size: 20,
          primer_max_size: 25,
          tm_min: 57,
          tm_opt: 60,
          tm_max: 65,
          num_return: 5,
        });
      } else if (demo === 'pcr' || demo === 'gel') {
        runPrimerDesign({
          product_size_min: 150,
          product_size_max: 800,
          primer_min_size: 18,
          primer_opt_size: 20,
          primer_max_size: 25,
          tm_min: 57,
          tm_opt: 60,
          tm_max: 65,
          num_return: 3,
        });
      }
    }, 800);
    return () => clearTimeout(t);
  }, [activePlasmidId]);

  useEffect(() => {
    const demo = new URLSearchParams(window.location.search).get('primers');
    if ((demo === 'pcr' || demo === 'gel') && primerDesignResult?.pairs?.length && !pcrResult) {
      loadDesignedPairIntoPcr(0);
    }
  }, [primerDesignResult]);

  // Design parameters
  const [targetStart, setTargetStart] = useState<string>('');
  const [targetEnd, setTargetEnd] = useState<string>('');
  const [prodMin, setProdMin] = useState<number>(150);
  const [prodMax, setProdMax] = useState<number>(800);
  const [tmOpt, setTmOpt] = useState<number>(60);
  const [primerMinLen, setPrimerMinLen] = useState<number>(18);
  const [primerMaxLen, setPrimerMaxLen] = useState<number>(25);

  // PCR simulation parameters
  const [minAnnealLen, setMinAnnealLen] = useState<number>(15);
  const [maxMismatches, setMaxMismatches] = useState<number>(0);
  const [gelLadder, setGelLadder] = useState<'1kb_plus' | '100bp'>('1kb_plus');
  const [gelPct, setGelPct] = useState<number>(1.0);
  const [copiedId, setCopiedId] = useState<string | null>(null);

  if (!activePlasmid) return null;

  const handleUseSelection = () => {
    if (!selection) return;
    setTargetStart(String(selection.start));
    setTargetEnd(String(selection.end));
  };

  const handleDesign = () => {
    const tStart = targetStart.trim() ? parseInt(targetStart, 10) : undefined;
    const tEnd = targetEnd.trim() ? parseInt(targetEnd, 10) : undefined;
    runPrimerDesign({
      target_start: Number.isFinite(tStart) ? tStart : undefined,
      target_end: Number.isFinite(tEnd) ? tEnd : undefined,
      product_size_min: prodMin,
      product_size_max: prodMax,
      primer_min_size: primerMinLen,
      primer_opt_size: Math.round((primerMinLen + primerMaxLen) / 2),
      primer_max_size: primerMaxLen,
      tm_min: tmOpt - 3,
      tm_opt: tmOpt,
      tm_max: tmOpt + 5,
      num_return: 5,
    });
  };

  const handleRunPcr = () => {
    runPcrSimulation({
      min_anneal_len: minAnnealLen,
      max_mismatches: maxMismatches,
      ladder_type: gelLadder,
      gel_percentage: gelPct,
    });
  };

  const handleCopySequence = (seq: string, key: string) => {
    navigator.clipboard?.writeText(seq);
    setCopiedId(key);
    setTimeout(() => setCopiedId(null), 1500);
  };

  const handleDownloadFasta = (product: PcrProduct) => {
    const header = `>${activePlasmid.name}_PCR_${product.length}bp ${product.template_start}..${product.template_end}`;
    const wrapped = product.sequence.match(/.{1,80}/g)?.join('\n') || product.sequence;
    const blob = new Blob([`${header}\n${wrapped}\n`], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${activePlasmid.name}_PCR_${product.length}bp.fasta`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const compatBadge = (status: 'good' | 'warning' | 'incompatible') => {
    if (status === 'good') {
      return (
        <span className="inline-flex items-center gap-1 rounded bg-emerald-50 border border-emerald-200 px-1.5 py-0.5 text-[10px] font-sans font-bold text-emerald-800">
          <CheckCircle2 className="h-3 w-3" /> Good
        </span>
      );
    }
    if (status === 'warning') {
      return (
        <span className="inline-flex items-center gap-1 rounded bg-amber-50 border border-amber-200 px-1.5 py-0.5 text-[10px] font-sans font-bold text-amber-800">
          <AlertTriangle className="h-3 w-3" /> Warning
        </span>
      );
    }
    return (
      <span className="inline-flex items-center gap-1 rounded bg-rose-50 border border-rose-200 px-1.5 py-0.5 text-[10px] font-sans font-bold text-rose-700">
        <XCircle className="h-3 w-3" /> Incompatible
      </span>
    );
  };

  return (
    <div className="flex h-full flex-col gap-2 text-xs">
      {/* Top Sub-Tab Bar & Salt Preset */}
      <div className="flex items-center justify-between border-b border-slate-200 pb-1.5">
        <div className="flex items-center gap-1.5">
          <button
            onClick={() => setSubTab('design')}
            className={`flex items-center gap-1.5 rounded px-2.5 py-1 font-sans font-medium transition-colors ${subTab === 'design'
              ? 'bg-amber-50 border border-amber-200 text-amber-800 font-bold'
              : 'text-slate-600 hover:text-slate-800'
              }`}
          >
            <Sparkles className="h-3.5 w-3.5" />
            <span>Design (Primer3)</span>
          </button>

          <button
            onClick={() => setSubTab('pcr')}
            className={`flex items-center gap-1.5 rounded px-2.5 py-1 font-sans font-medium transition-colors ${subTab === 'pcr'
              ? 'bg-amber-50 border border-amber-200 text-amber-800 font-bold'
              : 'text-slate-600 hover:text-slate-800'
              }`}
          >
            <FlaskConical className="h-3.5 w-3.5" />
            <span>
              PCR Simulator
              {pcrResult && pcrResult.product_count > 0 && (
                <span className="ml-1 rounded-full bg-amber-100 px-1.5 text-[10px] font-mono">
                  {pcrResult.product_count}
                </span>
              )}
            </span>
          </button>

          <button
            onClick={() => setSubTab('gel')}
            className={`flex items-center gap-1.5 rounded px-2.5 py-1 font-sans font-medium transition-colors ${subTab === 'gel'
              ? 'bg-amber-50 border border-amber-200 text-amber-800 font-bold'
              : 'text-slate-600 hover:text-slate-800'
              }`}
          >
            <span>Amplicon Gel</span>
          </button>
        </div>

        <div className="flex items-center gap-2 text-[11px] font-sans">
          <span className="text-slate-600">Buffer:</span>
          <select
            value={primerSaltPreset}
            onChange={(e) => setPrimerSaltPreset(e.target.value as any)}
            className="rounded border border-slate-200 bg-white px-2 py-0.5 text-slate-800"
          >
            <option value="standard">Standard (50mM Na+, 1.5mM Mg2+)</option>
            <option value="taq">Taq PCR</option>
            <option value="phusion">Phusion High-Fidelity</option>
            <option value="q5">NEB Q5 High-Fidelity</option>
          </select>
        </div>
      </div>

      {primerError && (
        <div className="flex items-center gap-2 rounded border border-rose-200 bg-rose-50 px-2.5 py-1 text-rose-700 font-sans">
          <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
          <span>{primerError}</span>
        </div>
      )}

      {/* === SUBTAB 1: PRIMER3 DESIGN === */}
      {subTab === 'design' && (
        <div className="flex flex-1 gap-3 min-h-0">
          {/* Controls Column */}
          <div className="w-72 shrink-0 flex flex-col gap-2 border-r border-slate-200 pr-3 font-sans">
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="text-[10px] uppercase text-slate-500 font-bold">Target Start</label>
                <input
                  type="number"
                  value={targetStart}
                  onChange={(e) => setTargetStart(e.target.value)}
                  placeholder="Optional"
                  className="w-full rounded border border-slate-200 bg-white px-2 py-1 font-mono text-slate-800"
                />
              </div>
              <div>
                <label className="text-[10px] uppercase text-slate-500 font-bold">Target End</label>
                <input
                  type="number"
                  value={targetEnd}
                  onChange={(e) => setTargetEnd(e.target.value)}
                  placeholder="Optional"
                  className="w-full rounded border border-slate-200 bg-white px-2 py-1 font-mono text-slate-800"
                />
              </div>
            </div>

            <button
              onClick={handleUseSelection}
              disabled={!selection}
              className="flex items-center justify-center gap-1.5 rounded border border-slate-300 bg-white py-1 text-[11px] text-blue-700 hover:bg-blue-50 disabled:opacity-40"
            >
              <Crosshair className="h-3 w-3" />
              <span>
                {selection
                  ? `Use Selection (${formatBp(selection.start)}..${formatBp(selection.end)})`
                  : 'Use Selection (select on map/seq)'}
              </span>
            </button>

            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="text-[10px] uppercase text-slate-500 font-bold">Amplicon Min</label>
                <input
                  type="number"
                  value={prodMin}
                  onChange={(e) => setProdMin(Number(e.target.value))}
                  className="w-full rounded border border-slate-200 bg-white px-2 py-1 font-mono text-slate-800"
                />
              </div>
              <div>
                <label className="text-[10px] uppercase text-slate-500 font-bold">Amplicon Max</label>
                <input
                  type="number"
                  value={prodMax}
                  onChange={(e) => setProdMax(Number(e.target.value))}
                  className="w-full rounded border border-slate-200 bg-white px-2 py-1 font-mono text-slate-800"
                />
              </div>
            </div>

            <div className="grid grid-cols-3 gap-1.5">
              <div>
                <label className="text-[10px] uppercase text-slate-500 font-bold">Len Min</label>
                <input
                  type="number"
                  value={primerMinLen}
                  onChange={(e) => setPrimerMinLen(Number(e.target.value))}
                  className="w-full rounded border border-slate-200 bg-white px-1.5 py-1 font-mono text-slate-800"
                />
              </div>
              <div>
                <label className="text-[10px] uppercase text-slate-500 font-bold">Len Max</label>
                <input
                  type="number"
                  value={primerMaxLen}
                  onChange={(e) => setPrimerMaxLen(Number(e.target.value))}
                  className="w-full rounded border border-slate-200 bg-white px-1.5 py-1 font-mono text-slate-800"
                />
              </div>
              <div>
                <label className="text-[10px] uppercase text-slate-500 font-bold">Opt Tm</label>
                <input
                  type="number"
                  value={tmOpt}
                  onChange={(e) => setTmOpt(Number(e.target.value))}
                  className="w-full rounded border border-slate-200 bg-white px-1.5 py-1 font-mono text-slate-800"
                />
              </div>
            </div>

            <button
              onClick={handleDesign}
              disabled={isDesigningPrimers}
              className="mt-auto flex items-center justify-center gap-2 rounded bg-amber-500 py-1.5 font-bold text-white hover:bg-amber-600 disabled:opacity-50 transition-colors"
            >
              {isDesigningPrimers ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Sparkles className="h-3.5 w-3.5" />
              )}
              <span>{isDesigningPrimers ? 'Designing...' : 'Design Primer Pairs'}</span>
            </button>
          </div>

          {/* Ranked Pairs Results Table */}
          <div className="flex-1 overflow-y-auto">
            {!primerDesignResult ? (
              <div className="p-4 text-center text-slate-500 font-sans">
                Click <span className="text-amber-800 font-semibold">Design Primer Pairs</span> to compute ranked
                forward/reverse primers using Primer3 thermodynamics. Optionally highlight a target region first.
              </div>
            ) : primerDesignResult.pairs.length === 0 ? (
              <div className="p-4 text-center text-amber-800 font-sans space-y-1">
                <div className="font-bold">No primer pairs satisfied those constraints.</div>
                <div className="text-[11px] text-slate-600">
                  {primerDesignResult.pair_explain || 'Try widening amplicon size or Tm range.'}
                </div>
              </div>
            ) : (
              <table className="w-full text-left text-[11px]">
                <thead>
                  <tr className="border-b border-slate-200 text-[10px] uppercase text-slate-500 font-sans">
                    <th className="pb-1">Pair</th>
                    <th className="pb-1">Forward (5'→3') / Coord</th>
                    <th className="pb-1">Reverse (5'→3') / Coord</th>
                    <th className="pb-1">Amplicon</th>
                    <th className="pb-1">Tm / Ta</th>
                    <th className="pb-1">Status</th>
                    <th className="pb-1 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 font-mono">
                  {primerDesignResult.pairs.map((pair) => (
                    <tr key={`pair-${pair.index}`} className="hover:bg-blue-50/50 align-top">
                      <td className="py-1.5 font-bold text-amber-800">#{pair.index}</td>
                      <td className="py-1.5 pr-2">
                        <button
                          onClick={() => {
                            if (pair.forward.start && pair.forward.end) {
                              setSelection({ start: pair.forward.start, end: pair.forward.end });
                              setCaretPosition(pair.forward.start);
                            }
                          }}
                          className="text-left text-emerald-800 hover:underline break-all"
                        >
                          {pair.forward.sequence}
                        </button>
                        <div className="text-[10px] text-slate-600">
                          {pair.forward.start}..{pair.forward.end} ({pair.forward.length} nt, GC {pair.forward.gc_percent}%, HP {pair.forward.hairpin.dg_kcal})
                        </div>
                      </td>
                      <td className="py-1.5 pr-2">
                        <button
                          onClick={() => {
                            if (pair.reverse.start && pair.reverse.end) {
                              setSelection({ start: pair.reverse.start, end: pair.reverse.end });
                              setCaretPosition(pair.reverse.start);
                            }
                          }}
                          className="text-left text-blue-700 hover:underline break-all"
                        >
                          {pair.reverse.sequence}
                        </button>
                        <div className="text-[10px] text-slate-600">
                          {pair.reverse.start}..{pair.reverse.end} ({pair.reverse.length} nt, GC {pair.reverse.gc_percent}%, HP {pair.reverse.hairpin.dg_kcal})
                        </div>
                      </td>
                      <td className="py-1.5">
                        <div className="font-bold text-slate-900">{formatBp(pair.product_size)} bp</div>
                        {pair.spans_origin && (
                          <span className="rounded bg-amber-50 border border-amber-200 px-1 text-[9px] font-sans text-amber-800">
                            Origin-Spanning
                          </span>
                        )}
                      </td>
                      <td className="py-1.5 text-slate-700">
                        <div>
                          {pair.forward.tm_c}° / {pair.reverse.tm_c}°
                        </div>
                        <div className="text-[10px] text-amber-700">
                          Δ{pair.delta_tm_c}° · Ta {pair.recommended_ta_c}°
                        </div>
                      </td>
                      <td className="py-1.5">{compatBadge(pair.compatibility_status)}</td>
                      <td className="py-1.5 text-right font-sans">
                        <div className="flex flex-col items-end gap-1">
                          <button
                            onClick={async () => {
                              await loadDesignedPairIntoPcr(pair.index);
                              setSubTab('pcr');
                            }}
                            className="inline-flex items-center gap-1 rounded bg-amber-500 px-2 py-0.5 text-[10px] font-bold text-white hover:bg-amber-600"
                          >
                            <Play className="h-2.5 w-2.5" /> PCR
                          </button>
                          <button
                            onClick={() => {
                              if (pair.forward.start && pair.forward.end) {
                                savePrimerAsFeature(
                                  pair.forward.name,
                                  pair.forward.sequence,
                                  pair.forward.start,
                                  pair.forward.end,
                                  1,
                                  pair.forward.tm_c,
                                  pair.forward.gc_percent
                                );
                              }
                              if (pair.reverse.start && pair.reverse.end) {
                                savePrimerAsFeature(
                                  pair.reverse.name,
                                  pair.reverse.sequence,
                                  pair.reverse.start,
                                  pair.reverse.end,
                                  -1,
                                  pair.reverse.tm_c,
                                  pair.reverse.gc_percent
                                );
                              }
                            }}
                            className="inline-flex items-center gap-1 rounded bg-blue-50 px-2 py-0.5 text-[10px] text-slate-800 hover:bg-slate-200"
                            title="Save both primers as primer_bind features on plasmid map"
                          >
                            <BookmarkPlus className="h-2.5 w-2.5" /> Save to Map
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </div>
      )}

      {/* === SUBTAB 2: PCR SIMULATOR === */}
      {subTab === 'pcr' && (
        <div className="flex flex-1 gap-3 min-h-0">
          {/* Primer Inputs */}
          <div className="w-80 shrink-0 flex flex-col gap-2 border-r border-slate-200 pr-3 font-sans">
            <div className="space-y-1">
              <div className="flex items-center justify-between">
                <label className="text-[10px] font-bold uppercase text-emerald-700">Forward Primer (5'→3')</label>
                <input
                  type="text"
                  value={primerForwardName}
                  onChange={(e) => setForwardPrimer(e.target.value, primerForwardSeq)}
                  className="w-24 rounded border border-slate-200 bg-white px-1.5 py-0.5 text-[10px] text-slate-700"
                />
              </div>
              <input
                type="text"
                value={primerForwardSeq}
                onChange={(e) => setForwardPrimer(primerForwardName, e.target.value.toUpperCase())}
                placeholder="e.g. GTAAAACGACGGCCAGT"
                className="w-full rounded border border-slate-200 bg-white px-2 py-1 font-mono text-emerald-800 focus:border-amber-500 focus:outline-none"
              />
            </div>

            <div className="flex items-center justify-between">
              <span className="text-[10px] text-slate-500">Supports 5' cloning overhangs</span>
              <button
                onClick={swapPrimers}
                className="inline-flex items-center gap-1 rounded border border-slate-200 bg-white px-1.5 py-0.5 text-[10px] text-slate-700 hover:bg-blue-50"
              >
                <ArrowLeftRight className="h-3 w-3" /> Swap
              </button>
            </div>

            <div className="space-y-1">
              <div className="flex items-center justify-between">
                <label className="text-[10px] font-bold uppercase text-blue-600">Reverse Primer (5'→3')</label>
                <input
                  type="text"
                  value={primerReverseName}
                  onChange={(e) => setReversePrimer(e.target.value, primerReverseSeq)}
                  className="w-24 rounded border border-slate-200 bg-white px-1.5 py-0.5 text-[10px] text-slate-700"
                />
              </div>
              <input
                type="text"
                value={primerReverseSeq}
                onChange={(e) => setReversePrimer(primerReverseName, e.target.value.toUpperCase())}
                placeholder="e.g. CAGGAAACAGCTATGAC"
                className="w-full rounded border border-slate-200 bg-white px-2 py-1 font-mono text-blue-700 focus:border-amber-500 focus:outline-none"
              />
            </div>

            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="text-[10px] uppercase text-slate-500 font-bold">Min 3' Match</label>
                <input
                  type="number"
                  min={10}
                  max={35}
                  value={minAnnealLen}
                  onChange={(e) => setMinAnnealLen(Number(e.target.value))}
                  className="w-full rounded border border-slate-200 bg-white px-2 py-0.5 font-mono text-slate-800"
                />
              </div>
              <div>
                <label className="text-[10px] uppercase text-slate-500 font-bold">Max Mismatch</label>
                <input
                  type="number"
                  min={0}
                  max={4}
                  value={maxMismatches}
                  onChange={(e) => setMaxMismatches(Number(e.target.value))}
                  className="w-full rounded border border-slate-200 bg-white px-2 py-0.5 font-mono text-slate-800"
                />
              </div>
            </div>

            <button
              onClick={handleRunPcr}
              disabled={isSimulatingPcr}
              className="mt-auto flex items-center justify-center gap-2 rounded bg-amber-500 py-1.5 font-bold text-white hover:bg-amber-600 disabled:opacity-50"
            >
              {isSimulatingPcr ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Play className="h-3.5 w-3.5" />
              )}
              <span>{isSimulatingPcr ? 'Simulating...' : 'Run PCR Simulation'}</span>
            </button>
          </div>

          {/* Validation & Amplicon Output */}
          <div className="flex-1 overflow-y-auto space-y-2">
            {!pcrResult ? (
              <div className="p-4 text-center text-slate-500 font-sans">
                Paste primers or load a designed pair from the <span className="text-amber-800 font-semibold">Design</span> tab, then click <span className="text-amber-800 font-semibold">Run PCR Simulation</span>.
              </div>
            ) : (
              <>
                {/* Verdict Banner */}
                <div
                  className={`flex items-center justify-between rounded border px-2.5 py-1.5 font-sans ${pcrResult.valid && pcrResult.is_specific
                    ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
                    : pcrResult.valid
                      ? 'border-amber-200 bg-amber-50 text-amber-800'
                      : 'border-rose-200 bg-rose-50 text-rose-700'
                    }`}
                >
                  <div className="flex items-center gap-2">
                    {pcrResult.valid && pcrResult.is_specific ? (
                      <CheckCircle2 className="h-4 w-4 shrink-0" />
                    ) : pcrResult.valid ? (
                      <AlertTriangle className="h-4 w-4 shrink-0" />
                    ) : (
                      <XCircle className="h-4 w-4 shrink-0" />
                    )}
                    <span className="font-bold">{pcrResult.specificity_note}</span>
                  </div>
                  <div className="flex items-center gap-2 font-mono text-[10px]">
                    <span>ΔTm: {pcrResult.pair_analysis.delta_tm_c}°C</span>
                    <span>Ta: {pcrResult.pair_analysis.recommended_ta_c}°C</span>
                    <span>Het ΔG: {pcrResult.pair_analysis.heterodimer.dg_kcal}</span>
                    {compatBadge(pcrResult.pair_analysis.compatibility_status)}
                  </div>
                </div>

                {pcrResult.validation_errors.length > 0 && (
                  <ul className="space-y-0.5 rounded border border-rose-200 bg-white p-2 text-[11px] text-rose-700 font-sans">
                    {pcrResult.validation_errors.map((err, i) => (
                      <li key={i}>• {err}</li>
                    ))}
                  </ul>
                )}

                {/* Pair Compatibility Details */}
                <div className="grid grid-cols-2 gap-2 font-mono text-[10px]">
                  <div className="rounded border border-slate-200 bg-white p-1.5">
                    <div className="font-sans font-bold text-emerald-700">
                      {pcrResult.pair_analysis.forward.name} ({pcrResult.pair_analysis.forward.length} nt)
                    </div>
                    <div className="text-slate-700">
                      Tm {pcrResult.pair_analysis.forward.tm_c}°C · GC {pcrResult.pair_analysis.forward.gc_percent}% · Clamp {pcrResult.pair_analysis.forward.gc_clamp}/5
                    </div>
                    <div className="text-slate-600">
                      Hairpin {pcrResult.pair_analysis.forward.hairpin.dg_kcal} kcal/mol · Self-dimer {pcrResult.pair_analysis.forward.homodimer.dg_kcal}
                    </div>
                  </div>
                  <div className="rounded border border-slate-200 bg-white p-1.5">
                    <div className="font-sans font-bold text-blue-600">
                      {pcrResult.pair_analysis.reverse.name} ({pcrResult.pair_analysis.reverse.length} nt)
                    </div>
                    <div className="text-slate-700">
                      Tm {pcrResult.pair_analysis.reverse.tm_c}°C · GC {pcrResult.pair_analysis.reverse.gc_percent}% · Clamp {pcrResult.pair_analysis.reverse.gc_clamp}/5
                    </div>
                    <div className="text-slate-600">
                      Hairpin {pcrResult.pair_analysis.reverse.hairpin.dg_kcal} kcal/mol · Self-dimer {pcrResult.pair_analysis.reverse.homodimer.dg_kcal}
                    </div>
                  </div>
                </div>

                {/* Amplicon Products Table */}
                {pcrResult.products.length > 0 && (
                  <table className="w-full text-left text-[11px]">
                    <thead>
                      <tr className="border-b border-slate-200 text-[10px] uppercase text-slate-500 font-sans">
                        <th className="pb-1">#</th>
                        <th className="pb-1">Amplicon</th>
                        <th className="pb-1">Template Region</th>
                        <th className="pb-1">GC% / MW</th>
                        <th className="pb-1">Features</th>
                        <th className="pb-1 text-right">Export</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 font-mono">
                      {pcrResult.products.map((prod) => (
                        <tr key={`prod-${prod.index}`} className="hover:bg-blue-50/50">
                          <td className="py-1.5 font-bold text-amber-800">#{prod.index}</td>
                          <td className="py-1.5">
                            <div className="font-bold text-slate-900">{formatBp(prod.length)} bp</div>
                            {(prod.forward_tail_5prime || prod.reverse_tail_5prime) && (
                              <div className="text-[10px] text-amber-700 font-sans">
                                +5' tails ({prod.forward_tail_5prime.length}/{prod.reverse_tail_5prime.length} nt)
                              </div>
                            )}
                          </td>
                          <td className="py-1.5">
                            <button
                              onClick={() => {
                                setSelection({ start: prod.template_start, end: prod.template_end });
                                setCaretPosition(prod.template_start);
                              }}
                              className="text-blue-700 hover:underline"
                            >
                              {formatBp(prod.template_start)}..{formatBp(prod.template_end)}
                            </button>
                            {prod.spans_origin && (
                              <span className="ml-1.5 rounded bg-amber-50 border border-amber-200 px-1 text-[9px] font-sans text-amber-800">
                                Origin-Spanning
                              </span>
                            )}
                          </td>
                          <td className="py-1.5 text-slate-700">
                            {prod.gc_percent}% · {formatBp(Math.round(prod.molecular_weight_da))} Da
                          </td>
                          <td className="py-1.5 text-slate-600 font-sans">
                            {prod.preserved_features.length} mapped
                          </td>
                          <td className="py-1.5 text-right font-sans">
                            <div className="flex items-center justify-end gap-1">
                              <button
                                onClick={() => handleCopySequence(prod.sequence, `p-${prod.index}`)}
                                className="rounded bg-blue-50 p-1 text-slate-700 hover:bg-slate-200"
                                title="Copy amplicon sequence"
                              >
                                {copiedId === `p-${prod.index}` ? (
                                  <CheckCircle2 className="h-3 w-3 text-emerald-700" />
                                ) : (
                                  <Copy className="h-3 w-3" />
                                )}
                              </button>
                              <button
                                onClick={() => handleDownloadFasta(prod)}
                                className="rounded bg-blue-50 p-1 text-slate-700 hover:bg-slate-200"
                                title="Export amplicon FASTA"
                              >
                                <Download className="h-3 w-3" />
                              </button>
                              <button
                                onClick={() => createDocumentFromAmplicon(prod)}
                                className="inline-flex items-center gap-1 rounded bg-emerald-600/90 px-2 py-0.5 text-[10px] font-bold text-white hover:bg-emerald-500"
                                title="Save amplicon as new linear document in workspace"
                              >
                                <ExternalLink className="h-2.5 w-2.5" /> Open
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

      {/* === SUBTAB 3: AMPLICON VIRTUAL GEL === */}
      {subTab === 'gel' && (
        <div className="flex flex-1 gap-4 min-h-0">
          <div className="flex-1 relative rounded-lg border-2 border-slate-800 bg-gradient-to-b from-[#030712] via-[#050b1d] to-[#01040a] p-3 flex flex-col">
            <div className="grid grid-cols-3 gap-6 px-6 pb-2 border-b border-cyan-900/30 font-sans text-[10px] font-bold">
              <div className="text-center text-cyan-400">Lane 1: Ladder ({gelLadder === '1kb_plus' ? '1 kb+' : '100 bp'})</div>
              <div className="text-center text-slate-400">Lane 2: Template ({formatBp(activePlasmid.length)} bp)</div>
              <div className="text-center text-amber-300">Lane 3: PCR Product</div>
            </div>

            {!pcrResult ? (
              <div className="flex-1 flex items-center justify-center text-slate-500 font-sans">
                Run a PCR simulation to visualize predicted amplicon bands.
              </div>
            ) : (
              <div className="relative flex-1 grid grid-cols-3 gap-6 px-6">
                {/* Ladder */}
                <div className="relative h-full">
                  {pcrResult.gel_migration.ladder_lane.map((band, idx) => (
                    <div
                      key={`pcr-lad-${idx}`}
                      style={{ top: `${band.y_percent}%` }}
                      className="absolute left-1/2 -translate-x-1/2 w-14 h-[2.5px] rounded-full"
                    >
                      <div
                        className="w-full h-full rounded-full bg-cyan-400 shadow-[0_0_8px_rgba(34,211,238,0.8)]"
                        style={{ opacity: band.intensity }}
                      />
                      <span className="absolute left-16 -top-1.5 text-[9px] font-mono text-cyan-500 whitespace-nowrap">
                        {band.label}
                      </span>
                    </div>
                  ))}
                </div>

                {/* Template */}
                <div className="relative h-full">
                  {pcrResult.gel_migration.uncut_lane.map((band, idx) => (
                    <div
                      key={`pcr-tmpl-${idx}`}
                      style={{ top: `${band.y_percent}%` }}
                      className="absolute left-1/2 -translate-x-1/2 w-14 h-[3px] rounded-full"
                    >
                      <div className="w-full h-full rounded-full bg-sky-300 shadow-[0_0_8px_rgba(125,211,252,0.8)] opacity-85" />
                      <span className="absolute left-16 -top-1.5 text-[9px] font-mono text-sky-400 whitespace-nowrap">
                        {formatBp(band.bp)} bp
                      </span>
                    </div>
                  ))}
                </div>

                {/* Amplicon(s) */}
                <div className="relative h-full">
                  {pcrResult.gel_migration.sample_lane.map((band, idx) => (
                    <div
                      key={`pcr-amp-${idx}`}
                      style={{ top: `${band.y_percent}%` }}
                      onClick={() => {
                        if (band.start && band.end) {
                          setSelection({ start: band.start, end: band.end });
                          setCaretPosition(band.start);
                        }
                      }}
                      className="absolute left-1/2 -translate-x-1/2 w-16 h-[3.5px] rounded-full cursor-pointer hover:scale-110 transition-transform"
                    >
                      <div className="w-full h-full rounded-full bg-gradient-to-r from-amber-400 via-yellow-200 to-amber-400 shadow-[0_0_12px_rgba(250,204,21,0.95)]" />
                      <span className="absolute left-18 -top-1.5 text-[10px] font-mono font-bold text-amber-300 whitespace-nowrap">
                        {formatBp(band.bp)} bp
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>

          <div className="w-56 shrink-0 rounded border border-slate-200 bg-white p-2.5 space-y-2 font-sans text-xs">
            <div className="font-bold text-amber-800">Gel Settings</div>
            <div>
              <label className="text-[10px] text-slate-500 uppercase font-bold">Ladder</label>
              <select
                value={gelLadder}
                onChange={(e) => {
                  const val = e.target.value as '1kb_plus' | '100bp';
                  setGelLadder(val);
                  if (primerForwardSeq && primerReverseSeq) {
                    runPcrSimulation({ ladder_type: val, gel_percentage: gelPct, min_anneal_len: minAnnealLen, max_mismatches: maxMismatches });
                  }
                }}
                className="w-full rounded border border-slate-200 bg-slate-50 px-2 py-1 text-slate-800"
              >
                <option value="1kb_plus">1 kb Plus DNA Ladder</option>
                <option value="100bp">100 bp DNA Ladder</option>
              </select>
            </div>
            <div>
              <label className="text-[10px] text-slate-500 uppercase font-bold">Agarose %</label>
              <select
                value={gelPct}
                onChange={(e) => {
                  const val = parseFloat(e.target.value);
                  setGelPct(val);
                  if (primerForwardSeq && primerReverseSeq) {
                    runPcrSimulation({ ladder_type: gelLadder, gel_percentage: val, min_anneal_len: minAnnealLen, max_mismatches: maxMismatches });
                  }
                }}
                className="w-full rounded border border-slate-200 bg-slate-50 px-2 py-1 text-slate-800"
              >
                <option value={0.8}>0.8% (Large &gt;3 kb)</option>
                <option value={1.0}>1.0% (Standard)</option>
                <option value={1.5}>1.5% (Medium 0.3–2 kb)</option>
                <option value={2.0}>2.0% (Small PCR &lt;1 kb)</option>
              </select>
            </div>
            <p className="text-[10px] text-slate-500">
              Click any amber amplicon band to highlight its region on the plasmid map and sequence editor.
            </p>
          </div>
        </div>
      )}
    </div>
  );
};
