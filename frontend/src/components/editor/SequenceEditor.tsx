import React, { useRef, useState, useEffect, useMemo } from 'react';
import { useDnaStore } from '../../store/dnaStore';
import { getFeatureColor } from '../../utils/colorMap';
import { complement, translateCodon, formatBp } from '../../utils/dnaUtils';
import { Feature, RestrictionCutSite } from '../../types/dna';
import { Scissors, Bookmark } from 'lucide-react';

interface SequenceEditorProps {
  className?: string;
}

export const SequenceEditor: React.FC<SequenceEditorProps> = ({ className }) => {
  const containerRef = useRef<HTMLDivElement | null>(null);

  const {
    plasmids,
    activePlasmidId,
    selection,
    setSelection,
    caretPosition,
    setCaretPosition,
    selectedFeatureId,
    setSelectedFeatureId,
    showComplementStrand,
    showTranslation,
    translationFrame,
    nucleotidesPerRow,
    insertSequence,
    deleteSequence,
    searchMatches,
    searchIndex,
    showRestrictionSites,
    restrictionFilterMode,
    restrictionResult,
    selectedEnzymesForDigest,
    primerBindingSites,
    showPrimerBindings,
  } = useDnaStore();

  const activePlasmid = plasmids.find((p) => p.id === activePlasmidId);
  const seq = activePlasmid?.sequence || '';
  const seqLength = seq.length;

  // Drag selection state
  const [isSelecting, setIsSelecting] = useState(false);
  const [selectAnchor, setSelectAnchor] = useState<number | null>(null);

  // Virtual scrolling state (keeps DOM small on >50 kb sequences)
  const ESTIMATED_ROW_HEIGHT = 132;
  const OVERSCAN_ROWS = 6;
  const [scrollTop, setScrollTop] = useState(0);
  const [viewportHeight, setViewportHeight] = useState(720);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    setViewportHeight(el.clientHeight || 720);
    const ro = new ResizeObserver((entries) => {
      for (const entry of entries) {
        setViewportHeight(entry.contentRect.height || 720);
      }
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  // Group sequence into rows
  const rows = useMemo(() => {
    const list: Array<{
      rowIndex: number;
      startBp: number;
      endBp: number;
      dna: string;
      comp: string;
    }> = [];

    for (let i = 0; i < seqLength; i += nucleotidesPerRow) {
      const slice = seq.slice(i, i + nucleotidesPerRow);
      list.push({
        rowIndex: Math.floor(i / nucleotidesPerRow),
        startBp: i + 1,
        endBp: Math.min(seqLength, i + nucleotidesPerRow),
        dna: slice,
        comp: complement(slice),
      });
    }
    return list;
  }, [seq, seqLength, nucleotidesPerRow]);

  // Filtered restriction sites
  const displayedRestrictionSites = useMemo(() => {
    if (!showRestrictionSites || !restrictionResult?.sites) return [];
    if (restrictionFilterMode === 'unique') {
      const uniques = new Set(restrictionResult.unique_cutters);
      return restrictionResult.sites.filter((s) => uniques.has(s.enzyme));
    }
    if (restrictionFilterMode === 'selected') {
      const sel = new Set(selectedEnzymesForDigest);
      return restrictionResult.sites.filter((s) => sel.has(s.enzyme));
    }
    return restrictionResult.sites;
  }, [showRestrictionSites, restrictionResult, restrictionFilterMode, selectedEnzymesForDigest]);

  // Keyboard navigation & editing listener
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      // Don't capture if target is an input or textarea
      if (
        e.target instanceof HTMLInputElement ||
        e.target instanceof HTMLTextAreaElement
      ) {
        return;
      }

      if (!activePlasmid) return;

      // Handle Copy
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'c') {
        if (selection) {
          const selectedText = seq.slice(selection.start - 1, selection.end);
          navigator.clipboard.writeText(selectedText);
        }
        return;
      }

      // Handle Paste
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'v') {
        navigator.clipboard.readText().then((clipText) => {
          if (clipText) {
            const pos = selection ? selection.start - 1 : caretPosition - 1;
            if (selection) {
              deleteSequence(selection.start, selection.end).then(() => {
                insertSequence(pos, clipText);
              });
            } else {
              insertSequence(pos, clipText);
            }
          }
        });
        return;
      }

      // Backspace
      if (e.key === 'Backspace') {
        e.preventDefault();
        if (selection) {
          deleteSequence(selection.start, selection.end);
        } else if (caretPosition > 1) {
          deleteSequence(caretPosition - 1, caretPosition - 1);
        }
        return;
      }

      // Delete
      if (e.key === 'Delete') {
        e.preventDefault();
        if (selection) {
          deleteSequence(selection.start, selection.end);
        } else if (caretPosition <= seqLength) {
          deleteSequence(caretPosition, caretPosition);
        }
        return;
      }

      // Arrow keys
      if (e.key === 'ArrowLeft') {
        e.preventDefault();
        const newPos = Math.max(1, caretPosition - 1);
        setCaretPosition(newPos);
        if (!e.shiftKey) setSelection(null);
        else {
          const anchor = selectAnchor ?? caretPosition;
          setSelection({
            start: Math.min(anchor, newPos),
            end: Math.max(anchor, newPos),
          });
        }
        return;
      }

      if (e.key === 'ArrowRight') {
        e.preventDefault();
        const newPos = Math.min(seqLength + 1, caretPosition + 1);
        setCaretPosition(newPos);
        if (!e.shiftKey) setSelection(null);
        else {
          const anchor = selectAnchor ?? caretPosition;
          setSelection({
            start: Math.min(anchor, newPos),
            end: Math.max(anchor, newPos),
          });
        }
        return;
      }

      // Base Typing (A, C, G, T, N, etc.)
      const key = e.key.toUpperCase();
      if (/^[ACGTRYKMSWBDHVN]$/.test(key) && !e.ctrlKey && !e.metaKey && !e.altKey) {
        e.preventDefault();
        if (selection) {
          deleteSequence(selection.start, selection.end).then(() => {
            insertSequence(selection.start - 1, key);
          });
        } else {
          insertSequence(caretPosition - 1, key);
        }
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [
    activePlasmid,
    seq,
    seqLength,
    selection,
    caretPosition,
    selectAnchor,
    deleteSequence,
    insertSequence,
    setCaretPosition,
    setSelection,
  ]);

  // Nucleotide Mouse Selection Handlers
  const handleNucleotideMouseDown = (bp: number, e: React.MouseEvent) => {
    e.stopPropagation();
    setIsSelecting(true);
    setSelectAnchor(bp);
    setCaretPosition(bp);
    setSelection({ start: bp, end: bp });
    setSelectedFeatureId(null);
  };

  const handleNucleotideMouseEnter = (bp: number) => {
    if (isSelecting && selectAnchor !== null) {
      const start = Math.min(selectAnchor, bp);
      const end = Math.max(selectAnchor, bp);
      setSelection({ start, end });
      setCaretPosition(bp);
    }
  };

  const handleMouseUp = () => {
    setIsSelecting(false);
  };

  // Find features that overlap with this row
  const getFeaturesInRow = (rowStart: number, rowEnd: number): Feature[] => {
    if (!activePlasmid) return [];
    return activePlasmid.features.filter((f) => {
      if (f.start <= f.end) {
        return f.start <= rowEnd && f.end >= rowStart;
      } else {
        // Origin-spanning feature
        return f.start <= rowEnd || f.end >= rowStart;
      }
    });
  };

  // Helper to render amino acid translation
  const renderRowTranslation = (rowStart: number, rowDna: string) => {
    const frameOffset = translationFrame - 1; // 0, 1, or 2
    const aminoAcids: Array<{ aa: string; colIndex: number }> = [];

    for (let c = 0; c < rowDna.length; c++) {
      const globalBp = rowStart + c;
      const readingIndex = globalBp - 1 - frameOffset;

      if (readingIndex >= 0 && readingIndex % 3 === 0) {
        const codon = seq.slice(globalBp - 1, globalBp + 2);
        if (codon.length === 3) {
          aminoAcids.push({
            aa: translateCodon(codon),
            colIndex: c,
          });
        }
      }
    }

    return (
      <div className="relative h-5 text-xs font-mono font-bold text-blue-700">
        {aminoAcids.map((item, idx) => (
          <span
            key={`aa-${idx}`}
            className="absolute text-center"
            style={{
              left: `${item.colIndex * 13.5}px`,
              width: `${3 * 13.5}px`,
            }}
          >
            {item.aa}
          </span>
        ))}
      </div>
    );
  };

  const activeRows = useMemo(() => {
    // Only window when sequence has > 60 rows (~3.6 kb at 60 bp/row) so small plasmids render identically
    const shouldVirtualize = rows.length > 60;
    if (!shouldVirtualize) {
      return { slice: rows, topPad: 0, bottomPad: 0, virtualized: false };
    }
    const startIdx = Math.max(0, Math.floor(scrollTop / ESTIMATED_ROW_HEIGHT) - OVERSCAN_ROWS);
    const visibleCount = Math.ceil(viewportHeight / ESTIMATED_ROW_HEIGHT) + OVERSCAN_ROWS * 2;
    const endIdx = Math.min(rows.length, startIdx + visibleCount);
    return {
      slice: rows.slice(startIdx, endIdx),
      topPad: startIdx * ESTIMATED_ROW_HEIGHT,
      bottomPad: Math.max(0, (rows.length - endIdx) * ESTIMATED_ROW_HEIGHT),
      virtualized: true,
    };
  }, [rows, scrollTop, viewportHeight]);

  // Smoothly scroll to caret/selection row when user jumps from map or tables
  useEffect(() => {
    if (!activeRows.virtualized || !containerRef.current || !selection) return;
    const targetRow = Math.floor((selection.start - 1) / nucleotidesPerRow);
    const targetTop = targetRow * ESTIMATED_ROW_HEIGHT;
    const currTop = containerRef.current.scrollTop;
    if (targetTop < currTop || targetTop > currTop + viewportHeight - ESTIMATED_ROW_HEIGHT) {
      containerRef.current.scrollTop = Math.max(0, targetTop - viewportHeight / 3);
    }
  }, [selection?.start, activeRows.virtualized, nucleotidesPerRow, viewportHeight]);

  if (!activePlasmid) {
    return (
      <div className="flex h-full items-center justify-center bg-white text-slate-500 font-sans">
        No plasmid sequence loaded.
      </div>
    );
  }

  return (
    <div
      ref={containerRef}
      className={`h-full w-full overflow-y-auto bg-white p-6 select-none font-mono ${
        className || ''
      }`}
      onScroll={(e) => setScrollTop(e.currentTarget.scrollTop)}
      onMouseUp={handleMouseUp}
      onMouseLeave={handleMouseUp}
    >
      <div className="mx-auto max-w-5xl space-y-5">
        {activeRows.virtualized && (
          <div className="flex items-center justify-between text-xs font-sans text-slate-500 border-b border-blue-100 pb-2">
            <span>
              Showing <strong className="text-blue-700">{activeRows.slice.length}</strong> of {rows.length} rows ({formatBp(seqLength)} bp) — smooth virtualized view
            </span>
          </div>
        )}
        {activeRows.topPad > 0 && <div style={{ height: `${activeRows.topPad}px` }} />}
        {activeRows.slice.map((row) => {
          const rowFeatures = getFeaturesInRow(row.startBp, row.endBp);
          const rowRestrictionSites = displayedRestrictionSites.filter(
            (s) => s.position >= row.startBp && s.position <= row.endBp
          );
          const rowCutMap = new Map<number, RestrictionCutSite>();
          rowRestrictionSites.forEach((s) => rowCutMap.set(s.position, s));

          const rowPrimers = showPrimerBindings
            ? primerBindingSites.filter((p) =>
                p.start <= p.end
                  ? p.start <= row.endBp && p.end >= row.startBp
                  : p.start <= row.endBp || p.end >= row.startBp
              )
            : [];
          const isInPrimer = (bp: number, strand: 1 | -1) =>
            rowPrimers.some(
              (p) =>
                p.strand === strand &&
                (p.start <= p.end
                  ? bp >= p.start && bp <= p.end
                  : bp >= p.start || bp <= p.end)
            );

          return (
            <div
              key={`row-${row.rowIndex}`}
              className="group rounded-xl border border-slate-200/90 bg-[#fcfdff] p-4 hover:border-blue-200 hover:shadow-sm transition-all"
            >
              {/* Feature Track Badges directly above sequence row */}
              {rowFeatures.length > 0 && (
                <div className="mb-2 flex flex-wrap gap-1.5 pl-20">
                  {rowFeatures.map((feat) => {
                    const isSelected = selectedFeatureId === feat.id;
                    const color = getFeatureColor(feat.feature_type, feat.color);

                    return (
                      <button
                        key={`row-feat-${feat.id}`}
                        onClick={() => {
                          setSelectedFeatureId(feat.id);
                          setSelection({ start: feat.start, end: feat.end });
                          setCaretPosition(feat.start);
                        }}
                        className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-sans font-semibold transition-all shadow-sm ${
                          isSelected
                            ? 'ring-2 ring-blue-700 ring-offset-1'
                            : 'opacity-95 hover:opacity-100'
                        }`}
                        style={{ backgroundColor: color, color: '#ffffff' }}
                        title={feat.notes || `${feat.feature_type}: ${feat.name}`}
                      >
                        <span>
                          {feat.strand === 1 ? '▸' : '◂'} {feat.name}
                        </span>
                        <span className="text-[10px] opacity-90 font-mono">
                          ({formatBp(feat.start)}–{formatBp(feat.end)})
                        </span>
                      </button>
                    );
                  })}
                </div>
              )}

              {/* Primer Binding Badges for this row */}
              {rowPrimers.length > 0 && (
                <div className="mb-2 flex flex-wrap gap-1.5 pl-20">
                  {rowPrimers.map((p, pIdx) => (
                    <button
                      key={`row-primer-${p.name}-${p.start}-${pIdx}`}
                      onClick={() => {
                        setSelection({ start: p.start, end: p.end });
                        setCaretPosition(p.start);
                      }}
                      className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-0.5 text-[11px] font-sans font-semibold transition-colors ${
                        p.strand === 1
                          ? 'bg-emerald-50 border-emerald-200 text-emerald-800 hover:bg-emerald-100'
                          : 'bg-blue-50 border-blue-200 text-blue-800 hover:bg-blue-100'
                      }`}
                      title={`5'-${p.full_sequence}-3' | Tm: ${p.anneal_tm_c} °C | GC: ${p.gc_percent}%`}
                    >
                      <Bookmark className="h-3 w-3 text-amber-600" />
                      <span>
                        {p.strand === 1 ? '▸' : '◂'} {p.name}
                      </span>
                      <span className="font-mono text-[10px] text-amber-700">
                        ({p.anneal_tm_c}°C)
                      </span>
                    </button>
                  ))}
                </div>
              )}

              {/* Restriction Cut Site Badges for this row */}
              {rowRestrictionSites.length > 0 && (
                <div className="mb-2 flex flex-wrap gap-1.5 pl-20">
                  {rowRestrictionSites.map((site, sIdx) => (
                    <button
                      key={`row-enz-${site.enzyme}-${site.position}-${sIdx}`}
                      onClick={() => {
                        setSelection({
                          start: site.recognition_start,
                          end: site.recognition_end,
                        });
                        setCaretPosition(site.position);
                      }}
                      className="inline-flex items-center gap-1.5 rounded-md bg-pink-50 border border-pink-200 px-2.5 py-0.5 text-[11px] font-sans font-semibold text-pink-800 hover:bg-pink-100 transition-colors"
                      title={`Recognition motif: ${site.elucidate || site.site} (${site.overhang_type.replace('_', ' ')})`}
                    >
                      <Scissors className="h-3 w-3 text-pink-600" />
                      <span>{site.enzyme}</span>
                      <span className="font-mono text-[10px] text-pink-700">
                        ({formatBp(site.position)})
                      </span>
                    </button>
                  ))}
                </div>
              )}

              {/* Sequence Row Grid */}
              <div className="flex items-start gap-4">
                {/* 1-based Line Coordinate Number */}
                <div className="w-16 shrink-0 text-right text-xs font-mono font-medium text-slate-400 select-none pt-5">
                  {formatBp(row.startBp)}
                </div>

                {/* Nucleotide Track */}
                <div className="flex-1 overflow-x-auto">
                  {/* Amino Acid Translation Track */}
                  {showTranslation && (
                    <div className="pl-1 mb-0.5">
                      {renderRowTranslation(row.startBp, row.dna)}
                    </div>
                  )}

                  {/* 5' -> 3' Sense Strand */}
                  <div className="flex items-center text-[15px] font-bold tracking-[0.14em] leading-7 text-slate-900">
                    <span className="mr-3 text-xs font-sans text-blue-600 font-bold select-none">
                      5'
                    </span>
                    <div className="flex flex-wrap">
                      {Array.from(row.dna).map((base, idx) => {
                        const currentBp = row.startBp + idx;
                        const isSelected =
                          selection &&
                          currentBp >= selection.start &&
                          currentBp <= selection.end;
                        const isCaret = caretPosition === currentBp;
                        const cutSite = rowCutMap.get(currentBp);
                        const isFwdPrimerBase = isInPrimer(currentBp, 1);

                        // Check if part of a search match
                        const isSearchMatch = searchMatches.some(
                          (m) => currentBp >= m.start && currentBp <= m.end
                        );
                        const isCurrentSearchMatch =
                          searchMatches[searchIndex] &&
                          currentBp >= searchMatches[searchIndex].start &&
                          currentBp <= searchMatches[searchIndex].end;

                        // Soft, crisp base coloring for white backgrounds
                        let baseColor = 'text-slate-800';
                        if (base === 'A') baseColor = 'text-emerald-700';
                        else if (base === 'T') baseColor = 'text-rose-600';
                        else if (base === 'G') baseColor = 'text-amber-700';
                        else if (base === 'C') baseColor = 'text-blue-700';

                        return (
                          <span
                            key={`base-${currentBp}`}
                            onMouseDown={(e) =>
                              handleNucleotideMouseDown(currentBp, e)
                            }
                            onMouseEnter={() =>
                              handleNucleotideMouseEnter(currentBp)
                            }
                            className={`relative inline-block cursor-text px-[1.5px] py-0.5 rounded-sm transition-colors ${
                              isCurrentSearchMatch
                                ? 'bg-amber-300 text-slate-900 font-extrabold ring-1 ring-amber-500'
                                : isSearchMatch
                                ? 'bg-amber-100 text-slate-900'
                                : isSelected
                                ? 'bg-blue-600 text-white font-extrabold'
                                : isFwdPrimerBase
                                ? 'bg-emerald-100 border-b-2 border-amber-500'
                                : 'hover:bg-blue-50'
                            }`}
                          >
                            {/* Restriction Cleavage Indicator Triangle */}
                            {cutSite && (
                              <span
                                className="absolute -top-3 left-0 text-[8px] text-pink-600 font-extrabold pointer-events-none"
                                title={`${cutSite.enzyme} cut site (${formatBp(cutSite.position)})`}
                              >
                                ▼
                              </span>
                            )}
                            {isCaret && (
                              <span className="absolute -top-1 left-0 h-5 w-0.5 bg-blue-600 animate-pulse pointer-events-none" />
                            )}
                            <span className={isSelected ? 'text-white' : baseColor}>
                              {base}
                            </span>
                          </span>
                        );
                      })}
                    </div>
                    <span className="ml-3 text-xs font-sans text-blue-600 font-bold select-none">
                      3'
                    </span>
                  </div>

                  {/* 3' -> 5' Antisense Complement Strand */}
                  {showComplementStrand && (
                    <div className="flex items-center text-[15px] font-mono tracking-[0.14em] leading-7 text-slate-400 mt-1">
                      <span className="mr-3 text-xs font-sans text-slate-400 font-bold select-none">
                        3'
                      </span>
                      <div className="flex flex-wrap">
                        {Array.from(row.comp).map((compBase, idx) => {
                          const currentBp = row.startBp + idx;
                          const isSelected =
                            selection &&
                            currentBp >= selection.start &&
                            currentBp <= selection.end;
                          const cutSite = rowCutMap.get(currentBp);
                          const isRevPrimerBase = isInPrimer(currentBp, -1);

                          return (
                            <span
                              key={`comp-${currentBp}`}
                              onMouseDown={(e) =>
                                handleNucleotideMouseDown(currentBp, e)
                              }
                              onMouseEnter={() =>
                                handleNucleotideMouseEnter(currentBp)
                              }
                              className={`relative inline-block cursor-text px-[1.5px] py-0.5 rounded-sm ${
                                isSelected
                                  ? 'bg-blue-100 text-blue-900 font-semibold'
                                  : isRevPrimerBase
                                  ? 'bg-blue-100 border-b-2 border-amber-500 text-blue-800 font-semibold'
                                  : 'text-slate-500 hover:bg-slate-100'
                              }`}
                            >
                              {cutSite && (
                                <span
                                  className="absolute -bottom-3 left-0 text-[8px] text-pink-600 font-extrabold pointer-events-none"
                                  title={`${cutSite.enzyme} cut site (${formatBp(cutSite.position)})`}
                                >
                                  ▲
                                </span>
                              )}
                              <span>{compBase}</span>
                            </span>
                          );
                        })}
                      </div>
                      <span className="ml-3 text-xs font-sans text-slate-400 font-bold select-none">
                        5'
                      </span>
                    </div>
                  )}
                </div>
              </div>
            </div>
          );
        })}
        {activeRows.bottomPad > 0 && <div style={{ height: `${activeRows.bottomPad}px` }} />}
      </div>
    </div>
  );
};
