import React, { useRef, useState, useMemo } from 'react';
import * as d3 from 'd3';
import { useDnaStore } from '../../store/dnaStore';
import { getFeatureColor, getContrastTextColor } from '../../utils/colorMap';
import { assignFeatureLanes, formatBp } from '../../utils/dnaUtils';
import { Feature, RestrictionCutSite, PrimerBindingSite } from '../../types/dna';
import { Scissors, ZoomIn, ZoomOut, RotateCcw, Bookmark } from 'lucide-react';

interface LinearMapProps {
  className?: string;
}

const PRIORITY_ENZYMES = new Set([
  'EcoRI', 'BamHI', 'HindIII', 'PstI', 'SalI', 'XbaI', 'KpnI', 'SmaI',
  'SacI', 'SphI', 'NotI', 'XhoI', 'NdeI', 'BsaI', 'BsmBI', 'SapI',
  'SpeI', 'BglII', 'ClaI', 'EcoRV', 'AgeI', 'NcoI', 'ApaI', 'MluI',
  'PacI', 'AscI', 'FseI', 'SspI', 'PvuI', 'PvuII', 'StuI', 'XmaI',
  'EcoO109I', 'AatII', 'BspEI',
]);

export const LinearMap: React.FC<LinearMapProps> = ({ className }) => {
  const containerRef = useRef<HTMLDivElement | null>(null);

  const {
    plasmids,
    activePlasmidId,
    selectedFeatureId,
    setSelectedFeatureId,
    selection,
    setSelection,
    setCaretPosition,
    featureVisibility,
    zoom,
    setZoom,
    showRestrictionSites,
    toggleShowRestrictionSites,
    restrictionFilterMode,
    setRestrictionFilterMode,
    restrictionResult,
    selectedEnzymesForDigest,
    primerBindingSites,
    showPrimerBindings,
    toggleShowPrimerBindings,
  } = useDnaStore();

  const activePlasmid = plasmids.find((p) => p.id === activePlasmidId);

  const [panX, setPanX] = useState(0);
  const [isPanning, setIsPanning] = useState(false);
  const [dragStartX, setDragStartX] = useState(0);
  const [hoveredFeature, setHoveredFeature] = useState<{
    feature: Feature;
    x: number;
    y: number;
  } | null>(null);

  const [hoveredCutSite, setHoveredCutSite] = useState<{
    site: RestrictionCutSite;
    x: number;
    y: number;
  } | null>(null);

  const [hoveredPrimer, setHoveredPrimer] = useState<{
    primer: PrimerBindingSite;
    x: number;
    y: number;
  } | null>(null);

  const seqLength = activePlasmid?.length || 1;
  const baseWidth = 720;
  const mapWidth = baseWidth * zoom;
  const paddingX = 64;
  const backboneY = 230;
  const laneHeight = 28;
  const laneGap = 10;

  // Filter features
  const visibleFeatures = useMemo(() => {
    if (!activePlasmid) return [];
    return activePlasmid.features.filter(
      (f) => featureVisibility[f.feature_type] !== false
    );
  }, [activePlasmid, featureVisibility]);

  const featuresWithLanes = useMemo(() => {
    if (!activePlasmid || activePlasmid.length === 0) return [];
    return assignFeatureLanes(visibleFeatures, activePlasmid.length);
  }, [visibleFeatures, activePlasmid]);

  const maxLane = useMemo(() => {
    return featuresWithLanes.reduce((max, f) => Math.max(max, f.lane || 0), 0);
  }, [featuresWithLanes]);

  const totalSvgHeight = backboneY + (maxLane + 1) * (laneHeight + laneGap) + 80;

  // Filter & prioritize restriction sites so linear ruler labels never collide
  const { displayedRestrictionSites, totalMatchingSites } = useMemo(() => {
    if (!showRestrictionSites || !restrictionResult?.sites) {
      return { displayedRestrictionSites: [], totalMatchingSites: 0 };
    }
    let list = restrictionResult.sites;
    if (restrictionFilterMode === 'unique') {
      const uniques = new Set(restrictionResult.unique_cutters);
      list = list.filter((s) => uniques.has(s.enzyme));
    } else if (restrictionFilterMode === 'selected') {
      const sel = new Set(selectedEnzymesForDigest);
      list = list.filter((s) => sel.has(s.enzyme));
    }
    const total = list.length;
    if (restrictionFilterMode === 'selected') {
      return { displayedRestrictionSites: list.slice(0, 32), totalMatchingSites: total };
    }
    const popular = list.filter((s) => PRIORITY_ENZYMES.has(s.enzyme));
    const others = list.filter((s) => !PRIORITY_ENZYMES.has(s.enzyme));
    const cap = 16;
    const picked: RestrictionCutSite[] = [];
    for (const s of popular) {
      if (picked.length < cap) picked.push(s);
    }
    if (picked.length < cap && others.length > 0) {
      const need = cap - picked.length;
      const step = Math.max(1, others.length / need);
      for (let i = 0; i < need && Math.floor(i * step) < others.length; i++) {
        picked.push(others[Math.floor(i * step)]);
      }
    }
    picked.sort((a, b) => a.position - b.position);
    return { displayedRestrictionSites: picked, totalMatchingSites: total };
  }, [showRestrictionSites, restrictionResult, restrictionFilterMode, selectedEnzymesForDigest]);

  // Coordinate conversion: 1-based bp to X position
  const bpToX = (bp: number) => {
    return paddingX + ((bp - 1) / seqLength) * mapWidth;
  };

  // Multi-tier strictly non-overlapping enzyme label placement above the linear backbone
  const placedLinearSites = useMemo(() => {
    const tierYs = [
      backboneY - 34,
      backboneY - 54,
      backboneY - 74,
      backboneY - 94,
      backboneY - 114,
      backboneY - 134,
      backboneY - 154,
      backboneY - 174,
      backboneY - 194,
    ];
    const intervals: Array<Array<[number, number]>> = tierYs.map(() => []);
    const minLeft = paddingX;
    const maxRight = paddingX + mapWidth;
    const padGap = 8;

    const placed: Array<{ site: RestrictionCutSite; x: number; labelX: number; labelY: number }> = [];
    for (const site of displayedRestrictionSites) {
      const x = paddingX + ((site.position - 1) / seqLength) * mapWidth;
      const labelW = (site.enzyme.length + String(site.position).length + 3) * 6.8 + 8;
      const idealX = Math.max(minLeft + labelW / 2, Math.min(maxRight - labelW / 2, x));

      let chosen: { tier: number; cx: number } | null = null;
      const offsets = [0, -labelW * 0.65, labelW * 0.65, -labelW * 1.25, labelW * 1.25, -labelW * 1.9, -labelW * 2.6];

      for (let t = 0; t < tierYs.length && !chosen; t++) {
        for (const dx of offsets) {
          const cx = idealX + dx;
          const l = cx - labelW / 2;
          const r = cx + labelW / 2;
          if (l < minLeft || r > maxRight) continue;
          const collides = intervals[t].some(([a, b]) => l < b + padGap && r + padGap > a);
          if (!collides) {
            intervals[t].push([l, r]);
            chosen = { tier: t, cx };
            break;
          }
        }
      }
      if (chosen) {
        placed.push({ site, x, labelX: chosen.cx, labelY: tierYs[chosen.tier] });
      }
    }
    return placed;
  }, [displayedRestrictionSites, seqLength, mapWidth, paddingX, backboneY]);

  // Generate ticks
  const ticks = useMemo(() => {
    let step = 100;
    if (seqLength > 10000) step = 1000;
    else if (seqLength > 5000) step = 500;
    else if (seqLength > 2000) step = 200;

    const list: Array<{ bp: number; isMajor: boolean }> = [];
    for (let bp = 1; bp <= seqLength; bp += step) {
      list.push({ bp, isMajor: (bp - 1) % (step * 2) === 0 });
    }
    return list;
  }, [seqLength]);

  // Mouse pan handlers
  const handleMouseDown = (e: React.MouseEvent) => {
    if (e.button === 0) {
      setIsPanning(true);
      setDragStartX(e.clientX - panX);
    }
  };

  const handleMouseMove = (e: React.MouseEvent) => {
    if (isPanning) {
      setPanX(e.clientX - dragStartX);
    }
  };

  const handleMouseUp = () => {
    setIsPanning(false);
  };

  const handleWheel = (e: React.WheelEvent) => {
    e.preventDefault();
    const zoomDelta = e.deltaY < 0 ? 1.1 : 0.9;
    setZoom(zoom * zoomDelta);
  };

  if (!activePlasmid) {
    return (
      <div className="flex h-full items-center justify-center bg-white text-slate-500 font-sans">
        No plasmid sequence selected.
      </div>
    );
  }

  return (
    <div
      ref={containerRef}
      className={`relative h-full w-full overflow-hidden bg-white select-none ${className || ''
        }`}
      onMouseDown={handleMouseDown}
      onMouseMove={handleMouseMove}
      onMouseUp={handleMouseUp}
      onWheel={handleWheel}
    >
      {/* Floating Controls Bar */}
      <div className="absolute top-3 right-3 z-20 flex max-w-[calc(100%-24px)] flex-wrap items-center gap-1.5 rounded-xl border border-slate-200 bg-white/95 px-2 py-1.5 shadow-sm backdrop-blur text-xs">
        <button
          onClick={toggleShowRestrictionSites}
          className={`flex items-center gap-1.5 px-2.5 py-1 rounded-lg font-semibold transition-colors ${showRestrictionSites
              ? 'bg-red-50 text-red-700 border border-red-200'
              : 'text-slate-600 border border-transparent hover:bg-slate-100'
            }`}
          title="Toggle Restriction Enzymes"
        >
          <Scissors className="h-3.5 w-3.5" />
          <span>Enzymes</span>
          {displayedRestrictionSites.length > 0 && (
            <span className="rounded-full bg-red-100 px-1.5 text-[10px] font-mono text-red-700">
              {totalMatchingSites > displayedRestrictionSites.length
                ? `${displayedRestrictionSites.length}/${totalMatchingSites}`
                : displayedRestrictionSites.length}
            </span>
          )}
        </button>

        {showRestrictionSites && (
          <div className="flex items-center gap-0.5 border-l border-slate-200 pl-1.5">
            {(['unique', 'selected', 'all'] as const).map((mode) => (
              <button
                key={mode}
                onClick={() => setRestrictionFilterMode(mode)}
                className={`px-2 py-0.5 rounded-md text-[11px] font-medium ${restrictionFilterMode === mode
                    ? 'bg-red-600 text-white font-semibold'
                    : 'text-slate-600 hover:bg-red-50 hover:text-red-700'
                  }`}
              >
                {mode === 'unique' ? '1-Cut' : mode === 'selected' ? 'Selected' : 'All'}
              </button>
            ))}
          </div>
        )}

        <div className="h-4 w-px bg-slate-200" />

        <button
          onClick={toggleShowPrimerBindings}
          className={`flex items-center gap-1.5 px-2.5 py-1 rounded-lg font-semibold transition-colors ${showPrimerBindings
              ? 'bg-blue-50 text-blue-700 border border-blue-200'
              : 'text-slate-600 border border-transparent hover:bg-slate-100'
            }`}
          title="Toggle Primer Binding Sites"
        >
          <Bookmark className="h-3.5 w-3.5" />
          <span>Primers</span>
          {primerBindingSites.length > 0 && (
            <span className="ml-0.5 px-1.5 rounded-full bg-amber-100 text-amber-800 text-[10px] font-mono">
              {primerBindingSites.length}
            </span>
          )}
        </button>

        <div className="h-4 w-px bg-slate-200" />

        <button
          onClick={() => setZoom(zoom * 1.15)}
          className="p-1.5 text-slate-600 hover:text-blue-700 hover:bg-blue-50 rounded-md"
          title="Zoom In"
        >
          <ZoomIn className="h-4 w-4" />
        </button>
        <button
          onClick={() => setZoom(zoom * 0.85)}
          className="p-1.5 text-slate-600 hover:text-blue-700 hover:bg-blue-50 rounded-md"
          title="Zoom Out"
        >
          <ZoomOut className="h-4 w-4" />
        </button>
        <button
          onClick={() => {
            setZoom(1.0);
            setPanX(0);
          }}
          className="p-1.5 text-slate-600 hover:text-blue-700 hover:bg-blue-50 rounded-md"
          title="Reset Zoom"
        >
          <RotateCcw className="h-3.5 w-3.5" />
        </button>
      </div>

      <svg
        width="100%"
        height="100%"
        viewBox={`0 0 ${baseWidth + paddingX * 2} ${totalSvgHeight + 40}`}
        preserveAspectRatio="xMidYMin meet"
        className="mx-auto block cursor-grab active:cursor-grabbing"
      >
        <defs>
          <filter id="linearSelectionGlow" x="-20%" y="-20%" width="140%" height="140%">
            <feDropShadow dx="0" dy="0" stdDeviation="3" floodColor="#2563eb" floodOpacity="0.45" />
          </filter>
        </defs>

        <g transform={`translate(${panX}, 0)`}>
          {/* Linear Selection Overlay */}
          {selection && (
            <rect
              x={bpToX(selection.start)}
              y={backboneY - 14}
              width={Math.max(2, bpToX(selection.end) - bpToX(selection.start))}
              height={(maxLane + 1) * (laneHeight + laneGap) + 40}
              fill="#3b82f6"
              fillOpacity={0.12}
              stroke="#2563eb"
              strokeWidth={1.2}
              strokeDasharray="4 3"
              className="pointer-events-none"
            />
          )}

          {/* DNA Backbone Line */}
          <line
            x1={paddingX}
            y1={backboneY}
            x2={paddingX + mapWidth}
            y2={backboneY}
            stroke="#64748b"
            strokeWidth={4}
            strokeLinecap="round"
          />

          {/* Coordinate Ticks & Numbers */}
          {ticks.map((t, idx) => {
            const x = bpToX(t.bp);
            const tickH = t.isMajor ? 10 : 5;

            return (
              <g key={`linear-tick-${idx}`}>
                <line
                  x1={x}
                  y1={backboneY}
                  x2={x}
                  y2={backboneY + tickH}
                  stroke={t.isMajor ? '#94a3b8' : '#64748b'}
                  strokeWidth={t.isMajor ? 1.5 : 1}
                />
                {t.isMajor && (
                  <text
                    x={x}
                    y={backboneY + 22}
                    fontSize={10}
                    fill="#475569"
                    textAnchor="middle"
                    className="font-mono select-none"
                  >
                    {formatBp(t.bp)}
                  </text>
                )}
              </g>
            );
          })}

          {/* Linear Features Rendered as Directional Arrows */}
          {featuresWithLanes.map((feat) => {
            const isSelected = selectedFeatureId === feat.id;
            const color = getFeatureColor(feat.feature_type, feat.color);
            const lane = feat.lane || 0;
            const y = backboneY + 34 + lane * (laneHeight + laneGap);
            const h = laneHeight;

            const x1 = bpToX(feat.start);
            const x2 = bpToX(feat.end);
            const width = Math.max(4, x2 - x1);
            const isForward = feat.strand !== -1;
            const arrowHeadW = Math.min(width * 0.35, 12);

            let path = '';
            if (isForward) {
              path = `
                M ${x1} ${y}
                L ${x1 + width - arrowHeadW} ${y}
                L ${x1 + width} ${y + h / 2}
                L ${x1 + width - arrowHeadW} ${y + h}
                L ${x1} ${y + h}
                Z
              `;
            } else {
              path = `
                M ${x1 + arrowHeadW} ${y}
                L ${x1 + width} ${y}
                L ${x1 + width} ${y + h}
                L ${x1 + arrowHeadW} ${y + h}
                L ${x1} ${y + h / 2}
                Z
              `;
            }

            return (
              <g
                key={feat.id}
                className="cursor-pointer"
                onClick={(e) => {
                  e.stopPropagation();
                  setSelectedFeatureId(feat.id);
                  setSelection({ start: feat.start, end: feat.end });
                  setCaretPosition(feat.start);
                }}
                onMouseEnter={(e) => {
                  setHoveredFeature({
                    feature: feat,
                    x: e.clientX,
                    y: e.clientY,
                  });
                }}
                onMouseLeave={() => setHoveredFeature(null)}
              >
                <path
                  d={path}
                  fill={color}
                  fillOpacity={isSelected ? 0.98 : 0.86}
                  stroke={isSelected ? '#1e3a8a' : '#ffffff'}
                  strokeWidth={isSelected ? 2 : 1}
                  className="hover:opacity-100 hover:brightness-105"
                  filter={isSelected ? 'url(#linearSelectionGlow)' : undefined}
                />
                {width > 36 && (
                  <text
                    x={x1 + width / 2}
                    y={y + h / 2}
                    fontSize={11}
                    fontWeight={700}
                    fill={getContrastTextColor(color)}
                    textAnchor="middle"
                    dominantBaseline="middle"
                    className="pointer-events-none select-none"
                  >
                    {feat.name}
                  </text>
                )}
              </g>
            );
          })}

          {/* Primer Binding Arrows on Linear Map */}
          {showPrimerBindings &&
            primerBindingSites.map((p, idx) => {
              if (p.start > p.end) return null; // skip wrapped fragment on linear view
              const x1 = bpToX(p.start);
              const x2 = bpToX(p.end);
              const w = Math.max(10, x2 - x1);
              const isFwd = p.strand !== -1;
              const py = isFwd ? backboneY - 18 : backboneY + 12;
              const ph = 8;
              const headW = Math.min(w * 0.45, 7);
              const pPath = isFwd
                ? `M ${x1} ${py} L ${x1 + w - headW} ${py} L ${x1 + w} ${py + ph / 2} L ${x1 + w - headW} ${py + ph} L ${x1} ${py + ph} Z`
                : `M ${x1 + headW} ${py} L ${x1 + w} ${py} L ${x1 + w} ${py + ph} L ${x1 + headW} ${py + ph} L ${x1} ${py + ph / 2} Z`;

              return (
                <g
                  key={`lin-primer-${p.name}-${p.start}-${idx}`}
                  className="cursor-pointer"
                  onClick={(e) => {
                    e.stopPropagation();
                    setSelection({ start: p.start, end: p.end });
                    setCaretPosition(p.start);
                  }}
                  onMouseEnter={(e) => setHoveredPrimer({ primer: p, x: e.clientX, y: e.clientY })}
                  onMouseLeave={() => setHoveredPrimer(null)}
                >
                  <path
                    d={pPath}
                    fill={isFwd ? '#10b981' : '#38bdf8'}
                    stroke="#eab308"
                    strokeWidth={1.1}
                  />
                  <text
                    x={x1 + w / 2}
                    y={isFwd ? py - 3 : py + ph + 10}
                    fontSize={9}
                    fontWeight={700}
                    fill="#92400e"
                    textAnchor="middle"
                    className="font-mono"
                  >
                    {p.name}
                  </text>
                </g>
              );
            })}

          {/* Restriction Sites on Linear Map (multi-tier non-overlapping layout) */}
          {placedLinearSites.map(({ site, x, labelX, labelY }, idx) => (
            <g
              key={`linear-enz-${site.enzyme}-${site.position}-${idx}`}
              className="cursor-pointer group"
              onClick={(e) => {
                e.stopPropagation();
                setSelection({
                  start: site.recognition_start,
                  end: site.recognition_end,
                });
                setCaretPosition(site.position);
              }}
              onMouseEnter={(e) => {
                setHoveredCutSite({
                  site,
                  x: e.clientX,
                  y: e.clientY,
                });
              }}
              onMouseLeave={() => setHoveredCutSite(null)}
            >
              {/* Leader line from cleavage tick up to staggered enzyme label */}
              <path
                d={`M ${x} ${backboneY - 12} L ${x} ${labelY + 12} L ${labelX} ${labelY + 6}`}
                fill="none"
                stroke="#dc2626"
                strokeOpacity={0.5}
                strokeWidth={1}
              />
              {/* Vertical Cut line through backbone */}
              <line
                x1={x}
                y1={backboneY - 12}
                x2={x}
                y2={backboneY + 8}
                stroke="#dc2626"
                strokeWidth={1.6}
              />
              {/* Red cleavage arrow pin */}
              <polygon
                points={`${x - 3.5},${backboneY - 15} ${x + 3.5},${backboneY - 15} ${x},${backboneY - 8}`}
                fill="#dc2626"
              />
              {/* Enzyme Name Badge */}
              <text
                x={labelX}
                y={labelY}
                fontSize={10.5}
                fontWeight={700}
                fill="#991b1b"
                textAnchor="middle"
                className="font-mono group-hover:fill-red-600"
              >
                {site.enzyme} ({formatBp(site.position)})
              </text>
            </g>
          ))}
        </g>
      </svg>

      {/* Hover Feature Tooltip */}
      {hoveredFeature && (
        <div
          className="pointer-events-none fixed z-50 rounded-xl border border-blue-200 bg-white px-3.5 py-2.5 text-xs text-slate-700 shadow-lg"
          style={{
            left: `${hoveredFeature.x + 12}px`,
            top: `${hoveredFeature.y + 12}px`,
          }}
        >
          <div className="flex items-center gap-2 font-bold text-slate-900">
            <span
              className="h-2.5 w-2.5 rounded-full"
              style={{
                backgroundColor: getFeatureColor(
                  hoveredFeature.feature.feature_type,
                  hoveredFeature.feature.color
                ),
              }}
            />
            {hoveredFeature.feature.name}
          </div>
          <div className="mt-1 space-y-0.5 text-slate-600">
            <div>Type: <span className="font-medium text-blue-700">{hoveredFeature.feature.feature_type}</span></div>
            <div>
              Position: {formatBp(hoveredFeature.feature.start)}–
              {formatBp(hoveredFeature.feature.end)} (
              {formatBp(hoveredFeature.feature.end - hoveredFeature.feature.start + 1)} bp)
            </div>
          </div>
        </div>
      )}

      {/* Hover Restriction Cut Site Tooltip */}
      {hoveredCutSite && (
        <div
          className="pointer-events-none fixed z-50 rounded-xl border border-pink-200 bg-white px-3.5 py-2.5 text-xs shadow-lg"
          style={{
            left: `${hoveredCutSite.x + 12}px`,
            top: `${hoveredCutSite.y + 12}px`,
          }}
        >
          <div className="flex items-center gap-1.5 font-bold text-pink-700">
            <Scissors className="h-3.5 w-3.5" />
            <span>{hoveredCutSite.site.enzyme} Cleavage Site</span>
          </div>
          <div className="mt-1 space-y-0.5 font-mono text-[11px] text-slate-700">
            <div>
              Cut Position: <span className="text-pink-700 font-bold">{formatBp(hoveredCutSite.site.position)} bp</span>
            </div>
            <div>Motif: {hoveredCutSite.site.elucidate || hoveredCutSite.site.site}</div>
            <div>End Type: {hoveredCutSite.site.overhang_type.replace('_', ' ')}</div>
          </div>
        </div>
      )}

      {/* Hover Primer Binding Tooltip */}
      {hoveredPrimer && (
        <div
          className="pointer-events-none fixed z-50 rounded-xl border border-amber-200 bg-white px-3.5 py-2.5 text-xs shadow-lg"
          style={{
            left: `${hoveredPrimer.x + 12}px`,
            top: `${hoveredPrimer.y + 12}px`,
          }}
        >
          <div className="flex items-center gap-1.5 font-bold text-amber-800">
            <Bookmark className="h-3.5 w-3.5" />
            <span>{hoveredPrimer.primer.name}</span>
          </div>
          <div className="mt-1 space-y-0.5 font-mono text-[11px] text-slate-700">
            <div>
              Binding: {formatBp(hoveredPrimer.primer.start)}–{formatBp(hoveredPrimer.primer.end)} ({hoveredPrimer.primer.anneal_length} bp)
            </div>
            <div>
              Tm: <span className="text-amber-700 font-bold">{hoveredPrimer.primer.anneal_tm_c} °C</span> · GC: {hoveredPrimer.primer.gc_percent}%
            </div>
            {hoveredPrimer.primer.tail_5prime && (
              <div className="text-amber-700">5' Tail: {hoveredPrimer.primer.tail_5prime}</div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
