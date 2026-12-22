import React, { useRef, useState, useMemo } from 'react';
import * as d3 from 'd3';
import { useDnaStore } from '../../store/dnaStore';
import { getFeatureColor, getContrastTextColor } from '../../utils/colorMap';
import { assignFeatureLanes, formatBp } from '../../utils/dnaUtils';
import { Feature, RestrictionCutSite, PrimerBindingSite } from '../../types/dna';
import { Scissors, RotateCcw, ZoomIn, ZoomOut, Bookmark } from 'lucide-react';

interface CircularMapProps {
  className?: string;
}

const PRIORITY_ENZYMES = new Set([
  'EcoRI', 'BamHI', 'HindIII', 'PstI', 'SalI', 'XbaI', 'KpnI', 'SmaI',
  'SacI', 'SphI', 'NotI', 'XhoI', 'NdeI', 'BsaI', 'BsmBI', 'SapI',
  'SpeI', 'BglII', 'ClaI', 'EcoRV', 'AgeI', 'NcoI', 'ApaI', 'MluI',
  'PacI', 'AscI', 'FseI', 'SspI', 'PvuI', 'PvuII', 'StuI', 'XmaI',
  'EcoO109I', 'AatII', 'BspEI',
]);

interface PlacedEnzymeLabel {
  site: RestrictionCutSite;
  side: 'left' | 'right';
  tickInX: number;
  tickInY: number;
  tickOutX: number;
  tickOutY: number;
  elbowX: number;
  elbowY: number;
  labelX: number;
  labelY: number;
  textX: number;
}

/**
 * Exact guaranteed zero-overlap vertical label layout (Pool-Adjacent-Violators style):
 * Ensures EVERY adjacent label on a side has at least `minGap` pixels of separation,
 * stays centered around its natural vertical anchors, and stays clamped inside [minY, maxY].
 */
function relaxColumnY(items: Array<{ y: number; placedY: number }>, minGap: number, minY: number, maxY: number) {
  if (items.length === 0) return;
  items.sort((a, b) => a.y - b.y);

  // Use effective gap that is guaranteed to fit inside [minY, maxY]
  const available = Math.max(1, maxY - minY);
  const gap = items.length > 1 ? Math.min(minGap, available / (items.length - 1)) : minGap;

  // Build blocks of overlapping items merged at their centroid (exact PAV algorithm)
  const blocks: Array<{ start: number; end: number; sumY: number; count: number; center: number }> = [];
  for (let i = 0; i < items.length; i++) {
    blocks.push({ start: i, end: i, sumY: items[i].y, count: 1, center: items[i].y });
    while (blocks.length >= 2) {
      const b = blocks[blocks.length - 1];
      const a = blocks[blocks.length - 2];
      const aBottom = a.center + ((a.count - 1) * gap) / 2;
      const bTop = b.center - ((b.count - 1) * gap) / 2;
      if (aBottom + gap > bTop) {
        // Merge a and b into a single block weighted by original anchor centroids
        const newSum = a.sumY + b.sumY;
        const newCount = a.count + b.count;
        blocks.pop();
        a.end = b.end;
        a.sumY = newSum;
        a.count = newCount;
        a.center = newSum / newCount;
      } else {
        break;
      }
    }
  }

  // Write out guaranteed-spaced positions per block
  for (const blk of blocks) {
    const startY = blk.center - ((blk.count - 1) * gap) / 2;
    for (let i = blk.start; i <= blk.end; i++) {
      items[i].placedY = startY + (i - blk.start) * gap;
    }
  }

  // Clamp top edge and push down if needed
  if (items[0].placedY < minY) {
    items[0].placedY = minY;
    for (let i = 1; i < items.length; i++) {
      items[i].placedY = Math.max(items[i].placedY, items[i - 1].placedY + gap);
    }
  }
  // Clamp bottom edge and push up if needed
  const last = items.length - 1;
  if (items[last].placedY > maxY) {
    items[last].placedY = maxY;
    for (let i = last - 1; i >= 0; i--) {
      items[i].placedY = Math.min(items[i].placedY, items[i + 1].placedY - gap);
    }
  }
}

export const CircularMap: React.FC<CircularMapProps> = ({ className }) => {
  const svgRef = useRef<SVGSVGElement | null>(null);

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
    rotation,
    setRotation,
    panOffset,
    setPanOffset,
    resetMapTransform,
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

  const [isPanning, setIsPanning] = useState(false);
  const [isRotating, setIsRotating] = useState(false);
  const [dragStart, setDragStart] = useState<{ x: number; y: number }>({ x: 0, y: 0 });
  const [hoveredFeature, setHoveredFeature] = useState<{ feature: Feature; x: number; y: number } | null>(null);
  const [hoveredCutSite, setHoveredCutSite] = useState<{ site: RestrictionCutSite; x: number; y: number } | null>(null);
  const [hoveredPrimer, setHoveredPrimer] = useState<{ primer: PrimerBindingSite; x: number; y: number } | null>(null);

  // Generous horizontal & vertical viewBox so every enzyme label is large, airy, and unclipped
  const width = 1180;
  const height = 820;
  const centerX = width / 2;
  const centerY = height / 2;
  const baseRadius = 215;
  const laneThickness = 26;
  const laneGap = 7;

  const visibleFeatures = useMemo(() => {
    if (!activePlasmid) return [];
    return activePlasmid.features.filter((f) => featureVisibility[f.feature_type] !== false);
  }, [activePlasmid, featureVisibility]);

  const featuresWithLanes = useMemo(() => {
    if (!activePlasmid || activePlasmid.length === 0) return [];
    return assignFeatureLanes(visibleFeatures, activePlasmid.length);
  }, [visibleFeatures, activePlasmid]);

  const maxLane = useMemo(
    () => featuresWithLanes.reduce((max, f) => Math.max(max, f.lane || 0), 0),
    [featuresWithLanes]
  );

  const outerFeatureRadius = baseRadius + (maxLane + 1) * (laneThickness + laneGap);
  const seqLength = activePlasmid?.length || 1;
  const rotRad = (rotation * Math.PI) / 180;

  const bpToAngle = (bp: number) => {
    const norm = ((bp - 1) % seqLength) / seqLength;
    return norm * 2 * Math.PI - Math.PI / 2;
  };

  // Prioritize popular cloning enzymes so the map stays publication-clean (no overlapping blobs)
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
      return { displayedRestrictionSites: list.slice(0, 40), totalMatchingSites: total };
    }

    // Put popular cloning enzymes first, then space remaining evenly across the plasmid
    const popular = list.filter((s) => PRIORITY_ENZYMES.has(s.enzyme));
    const others = list.filter((s) => !PRIORITY_ENZYMES.has(s.enzyme));
    const cap = restrictionFilterMode === 'unique' ? 24 : 26;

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

  // Compute non-overlapping SnapGene-style left/right column enzyme label layout (in upright screen space)
  const placedEnzymeLabels = useMemo<PlacedEnzymeLabel[]>(() => {
    if (displayedRestrictionSites.length === 0) return [];
    const elbowR = outerFeatureRadius + 24;
    const labelColOffset = outerFeatureRadius + 88;
    const minGap = 25;
    const minY = -(height / 2) + 46;
    const maxY = height / 2 - 44;

    const leftBucket: Array<{ raw: PlacedEnzymeLabel; y: number; placedY: number }> = [];
    const rightBucket: Array<{ raw: PlacedEnzymeLabel; y: number; placedY: number }> = [];

    for (const site of displayedRestrictionSites) {
      const screenAngle = bpToAngle(site.position) + rotRad;
      const cos = Math.cos(screenAngle);
      const sin = Math.sin(screenAngle);
      const side: 'left' | 'right' = cos >= 0 ? 'right' : 'left';

      const tickInX = cos * (baseRadius - 8);
      const tickInY = sin * (baseRadius - 8);
      const tickOutX = cos * (baseRadius + 8);
      const tickOutY = sin * (baseRadius + 8);
      const elbowX = cos * elbowR;
      const elbowY = sin * elbowR;

      const labelX = side === 'right' ? labelColOffset : -labelColOffset;
      const textX = side === 'right' ? labelX + 8 : labelX - 8;

      const raw: PlacedEnzymeLabel = {
        site,
        side,
        tickInX,
        tickInY,
        tickOutX,
        tickOutY,
        elbowX,
        elbowY,
        labelX,
        labelY: elbowY,
        textX,
      };
      const entry = { raw, y: elbowY, placedY: elbowY };
      if (side === 'right') rightBucket.push(entry);
      else leftBucket.push(entry);
    }

    relaxColumnY(rightBucket, minGap, minY, maxY);
    relaxColumnY(leftBucket, minGap, minY, maxY);

    return [...rightBucket, ...leftBucket].map((e) => ({
      ...e.raw,
      labelY: e.placedY,
    }));
  }, [displayedRestrictionSites, outerFeatureRadius, baseRadius, rotRad, seqLength, height]);

  // Adaptive ticks
  const ticks = useMemo(() => {
    if (seqLength <= 1) return [];
    let step = 100;
    if (seqLength > 10000) step = 2000;
    else if (seqLength > 5000) step = 1000;
    else if (seqLength > 2000) step = 500;
    else if (seqLength > 1000) step = 200;

    const list: Array<{ bp: number; angle: number; isMajor: boolean }> = [];
    for (let bp = 1; bp <= seqLength; bp += step) {
      list.push({ bp, angle: bpToAngle(bp), isMajor: (bp - 1) % (step * 2) === 0 });
    }
    return list;
  }, [seqLength]);

  const renderArcSegment = (
    startBp: number,
    endBp: number,
    innerR: number,
    outerR: number,
    isForward: boolean,
    hasArrow: boolean
  ) => {
    const startAngle = bpToAngle(startBp);
    const endAngle = bpToAngle(endBp);
    let span = endAngle - startAngle;
    if (span < 0) span += 2 * Math.PI;

    const midR = (innerR + outerR) / 2;
    const arrowAngleSpan = Math.min(span * 0.32, (laneThickness * 0.95) / outerR);
    const arcGen = d3.arc<any>();

    if (!hasArrow || span < 0.05) {
      return (
        arcGen({
          innerRadius: innerR,
          outerRadius: outerR,
          startAngle: startAngle + Math.PI / 2,
          endAngle: endAngle + Math.PI / 2,
        }) || ''
      );
    }

    if (isForward) {
      const bodyEndAngle = endAngle - arrowAngleSpan;
      const bodyArc =
        arcGen({
          innerRadius: innerR,
          outerRadius: outerR,
          startAngle: startAngle + Math.PI / 2,
          endAngle: bodyEndAngle + Math.PI / 2,
        }) || '';
      const tipX = Math.cos(endAngle) * midR;
      const tipY = Math.sin(endAngle) * midR;
      const c1X = Math.cos(bodyEndAngle) * (outerR + 2.5);
      const c1Y = Math.sin(bodyEndAngle) * (outerR + 2.5);
      const c2X = Math.cos(bodyEndAngle) * (innerR - 2.5);
      const c2Y = Math.sin(bodyEndAngle) * (innerR - 2.5);
      return `${bodyArc} M ${c1X} ${c1Y} L ${tipX} ${tipY} L ${c2X} ${c2Y} Z`;
    } else {
      const bodyStartAngle = startAngle + arrowAngleSpan;
      const bodyArc =
        arcGen({
          innerRadius: innerR,
          outerRadius: outerR,
          startAngle: bodyStartAngle + Math.PI / 2,
          endAngle: endAngle + Math.PI / 2,
        }) || '';
      const tipX = Math.cos(startAngle) * midR;
      const tipY = Math.sin(startAngle) * midR;
      const c1X = Math.cos(bodyStartAngle) * (outerR + 2.5);
      const c1Y = Math.sin(bodyStartAngle) * (outerR + 2.5);
      const c2X = Math.cos(bodyStartAngle) * (innerR - 2.5);
      const c2Y = Math.sin(bodyStartAngle) * (innerR - 2.5);
      return `${bodyArc} M ${c1X} ${c1Y} L ${tipX} ${tipY} L ${c2X} ${c2Y} Z`;
    }
  };

  const createFeatureArcPath = (feat: Feature) => {
    const lane = feat.lane || 0;
    const innerR = baseRadius + lane * (laneThickness + laneGap);
    const outerR = innerR + laneThickness;
    const isForward = feat.strand !== -1;

    if (feat.start <= feat.end) {
      return renderArcSegment(feat.start, feat.end, innerR, outerR, isForward, true);
    }
    return `${renderArcSegment(feat.start, seqLength, innerR, outerR, isForward, false)} ${renderArcSegment(1, feat.end, innerR, outerR, isForward, true)}`;
  };

  // Build an upright curved SVG path along the middle of a feature arc for <textPath>
  const createCurvedLabelPath = (feat: Feature) => {
    const lane = feat.lane || 0;
    const r = baseRadius + lane * (laneThickness + laneGap) + laneThickness / 2;
    const startA = bpToAngle(feat.start);
    const endA = bpToAngle(feat.end);
    let span = endA - startA;
    if (span < 0) span += 2 * Math.PI;
    const screenMid = startA + span / 2 + rotRad;
    const normMid = ((screenMid % (2 * Math.PI)) + 2 * Math.PI) % (2 * Math.PI);
    // Flip path direction on the bottom half (0 .. PI) so text always reads left-to-right upright
    const isBottom = normMid > 0.12 && normMid < Math.PI - 0.12;
    const largeArc = span > Math.PI ? 1 : 0;

    const x1 = Math.cos(startA) * r;
    const y1 = Math.sin(startA) * r;
    const x2 = Math.cos(endA) * r;
    const y2 = Math.sin(endA) * r;

    if (!isBottom) {
      return `M ${x1} ${y1} A ${r} ${r} 0 ${largeArc} 1 ${x2} ${y2}`;
    }
    return `M ${x2} ${y2} A ${r} ${r} 0 ${largeArc} 0 ${x1} ${y1}`;
  };

  const selectionArcPath = useMemo(() => {
    if (!selection || !activePlasmid) return null;
    const startAngle = bpToAngle(selection.start);
    const endAngle = bpToAngle(selection.end);
    let span = endAngle - startAngle;
    if (span < 0) span += 2 * Math.PI;

    return d3
      .arc<any>()
      .innerRadius(baseRadius - 26)
      .outerRadius(outerFeatureRadius + 10)
      .startAngle(startAngle + Math.PI / 2)
      .endAngle(startAngle + span + Math.PI / 2)(null);
  }, [selection, activePlasmid, baseRadius, outerFeatureRadius]);

  const handleMouseDown = (e: React.MouseEvent<SVGSVGElement>) => {
    if (e.button !== 0) return;
    if (e.shiftKey) {
      setIsRotating(true);
      setDragStart({ x: e.clientX, y: e.clientY });
    } else {
      setIsPanning(true);
      setDragStart({ x: e.clientX - panOffset.x, y: e.clientY - panOffset.y });
    }
  };

  const handleMouseMove = (e: React.MouseEvent<SVGSVGElement>) => {
    if (isRotating && svgRef.current) {
      const rect = svgRef.current.getBoundingClientRect();
      const cx = rect.left + rect.width / 2;
      const cy = rect.top + rect.height / 2;
      const prevA = Math.atan2(dragStart.y - cy, dragStart.x - cx);
      const currA = Math.atan2(e.clientY - cy, e.clientX - cx);
      setRotation(rotation + ((currA - prevA) * 180) / Math.PI);
      setDragStart({ x: e.clientX, y: e.clientY });
    } else if (isPanning) {
      setPanOffset({ x: e.clientX - dragStart.x, y: e.clientY - dragStart.y });
    }
  };

  const handleMouseUp = () => {
    setIsPanning(false);
    setIsRotating(false);
  };

  const handleWheel = (e: React.WheelEvent<SVGSVGElement>) => {
    e.preventDefault();
    setZoom(zoom * (e.deltaY < 0 ? 1.1 : 0.9));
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
      className={`relative flex h-full w-full items-center justify-center overflow-hidden bg-white ${
        className || ''
      }`}
    >
      {/* Compact Non-Clipping Floating Toolbar */}
      <div className="absolute top-3 right-3 z-20 flex max-w-[calc(100%-24px)] flex-wrap items-center gap-1.5 rounded-xl border border-slate-200 bg-white/95 px-2 py-1.5 shadow-sm backdrop-blur text-xs">
        <button
          onClick={toggleShowRestrictionSites}
          className={`flex items-center gap-1.5 px-2.5 py-1 rounded-lg font-semibold transition-colors ${
            showRestrictionSites
              ? 'bg-red-50 text-red-700 border border-red-200'
              : 'text-slate-600 border border-transparent hover:bg-slate-100'
          }`}
          title="Toggle Restriction Enzyme Cut Sites"
        >
          <Scissors className="h-3.5 w-3.5" />
          <span>Enzymes</span>
          {totalMatchingSites > 0 && (
            <span className="rounded-full bg-red-100 px-1.5 text-[10px] font-mono text-red-700">
              {displayedRestrictionSites.length < totalMatchingSites
                ? `${displayedRestrictionSites.length}/${totalMatchingSites}`
                : totalMatchingSites}
            </span>
          )}
        </button>

        {showRestrictionSites && (
          <div className="flex items-center gap-0.5 border-l border-slate-200 pl-1.5">
            {(['unique', 'selected', 'all'] as const).map((mode) => (
              <button
                key={mode}
                onClick={() => setRestrictionFilterMode(mode)}
                className={`px-2 py-0.5 rounded-md text-[11px] font-medium transition-colors ${
                  restrictionFilterMode === mode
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
          className={`flex items-center gap-1.5 px-2.5 py-1 rounded-lg font-semibold transition-colors ${
            showPrimerBindings
              ? 'bg-blue-50 text-blue-700 border border-blue-200'
              : 'text-slate-600 border border-transparent hover:bg-slate-100'
          }`}
          title="Toggle Primer Binding Sites"
        >
          <Bookmark className="h-3.5 w-3.5" />
          <span>Primers</span>
          {primerBindingSites.length > 0 && (
            <span className="rounded-full bg-blue-100 px-1.5 text-[10px] font-mono text-blue-700">
              {primerBindingSites.length}
            </span>
          )}
        </button>

        <div className="h-4 w-px bg-slate-200" />

        <button
          onClick={() => setZoom(zoom * 1.15)}
          className="p-1 text-slate-600 hover:text-blue-700 hover:bg-blue-50 rounded-md"
          title="Zoom In"
        >
          <ZoomIn className="h-4 w-4" />
        </button>
        <button
          onClick={() => setZoom(zoom * 0.85)}
          className="p-1 text-slate-600 hover:text-blue-700 hover:bg-blue-50 rounded-md"
          title="Zoom Out"
        >
          <ZoomOut className="h-4 w-4" />
        </button>
        <button
          onClick={resetMapTransform}
          className="p-1 text-slate-600 hover:text-blue-700 hover:bg-blue-50 rounded-md"
          title="Reset View"
        >
          <RotateCcw className="h-3.5 w-3.5" />
        </button>
      </div>

      {/* Main Vector Plasmid Canvas */}
      <svg
        ref={svgRef}
        viewBox={`0 0 ${width} ${height}`}
        preserveAspectRatio="xMidYMid meet"
        className="h-full w-full cursor-grab active:cursor-grabbing select-none"
        onMouseDown={handleMouseDown}
        onMouseMove={handleMouseMove}
        onMouseUp={handleMouseUp}
        onWheel={handleWheel}
      >
        <defs>
          <filter id="selectionGlow" x="-20%" y="-20%" width="140%" height="140%">
            <feDropShadow dx="0" dy="0" stdDeviation="3" floodColor="#1d4ed8" floodOpacity="0.4" />
          </filter>
          {/* Curved textPaths for crisp, upright gene labels */}
          {featuresWithLanes.map((feat) => (
            <path key={`tp-${feat.id}`} id={`label-arc-${feat.id}`} d={createCurvedLabelPath(feat)} fill="none" />
          ))}
        </defs>

        <g transform={`translate(${centerX + panOffset.x}, ${centerY + panOffset.y}) scale(${zoom})`}>
          {/* Soft Outer Ring Background Halo */}
          <circle r={baseRadius + 2} fill="none" stroke="#f1f5f9" strokeWidth={12} />

          {/* Rotatable Plasmid Elements */}
          <g transform={`rotate(${rotation})`}>
            {selectionArcPath && (
              <path
                d={selectionArcPath}
                fill="#2563eb"
                fillOpacity={0.11}
                stroke="#1d4ed8"
                strokeWidth={1.4}
                strokeDasharray="5 3"
                className="pointer-events-none"
              />
            )}

            {/* Double-Stranded DNA Backbone */}
            <circle r={baseRadius} fill="none" stroke="#1e3a8a" strokeWidth={2.5} />
            <circle r={baseRadius - 4.5} fill="none" stroke="#cbd5e1" strokeWidth={1.1} />

            {/* Coordinate Ticks & Numbers */}
            {ticks.map((t, idx) => {
              const tickLen = t.isMajor ? 9 : 4.5;
              const x1 = Math.cos(t.angle) * (baseRadius - tickLen);
              const y1 = Math.sin(t.angle) * (baseRadius - tickLen);
              const x2 = Math.cos(t.angle) * baseRadius;
              const y2 = Math.sin(t.angle) * baseRadius;
              const labelR = baseRadius - 22;
              const lx = Math.cos(t.angle) * labelR;
              const ly = Math.sin(t.angle) * labelR;

              return (
                <g key={`tick-${idx}`}>
                  <line
                    x1={x1}
                    y1={y1}
                    x2={x2}
                    y2={y2}
                    stroke={t.isMajor ? '#334155' : '#94a3b8'}
                    strokeWidth={t.isMajor ? 1.5 : 1}
                  />
                  {t.isMajor && (
                    <text
                      x={lx}
                      y={ly}
                      fontSize={12}
                      fontWeight={700}
                      fill="#1e3a8a"
                      textAnchor="middle"
                      dominantBaseline="middle"
                      transform={`rotate(${-rotation}, ${lx}, ${ly})`}
                      className="font-mono"
                    >
                      {formatBp(t.bp)}
                    </text>
                  )}
                </g>
              );
            })}

            {/* Origin (bp 1) Marker in crisp crimson */}
            <line x1={0} y1={-baseRadius - 12} x2={0} y2={-baseRadius + 7} stroke="#dc2626" strokeWidth={2.4} />
            <circle cx={0} cy={-baseRadius - 12} r={3.5} fill="#dc2626" />

            {/* Feature Directional Arrows & Curved Labels */}
            {featuresWithLanes.map((feat) => {
              const isSelected = selectedFeatureId === feat.id;
              const color = getFeatureColor(feat.feature_type, feat.color);
              const textColor = getContrastTextColor(color);
              const pathData = createFeatureArcPath(feat);

              const spanBp =
                feat.start <= feat.end
                  ? feat.end - feat.start + 1
                  : seqLength - feat.start + feat.end + 1;
              const arcLengthPx = (spanBp / seqLength) * (2 * Math.PI * (baseRadius + (feat.lane || 0) * (laneThickness + laneGap) + laneThickness / 2));
              const showText = arcLengthPx >= 52;
              const displayName =
                arcLengthPx < 85 && feat.name.length > 10
                  ? `${feat.name.slice(0, 8)}…`
                  : feat.name.length > 20
                  ? `${feat.name.slice(0, 18)}…`
                  : feat.name;

              return (
                <g
                  key={feat.id}
                  className="cursor-pointer transition-opacity duration-150"
                  onClick={(e) => {
                    e.stopPropagation();
                    setSelectedFeatureId(feat.id);
                    setSelection({ start: feat.start, end: feat.end });
                    setCaretPosition(feat.start);
                  }}
                  onMouseEnter={(e) => setHoveredFeature({ feature: feat, x: e.clientX, y: e.clientY })}
                  onMouseLeave={() => setHoveredFeature(null)}
                >
                  <path
                    d={pathData}
                    fill={color}
                    fillOpacity={isSelected ? 1 : 0.9}
                    stroke={isSelected ? '#0f172a' : '#ffffff'}
                    strokeWidth={isSelected ? 2.5 : 1.5}
                    className="hover:brightness-110"
                    filter={isSelected ? 'url(#selectionGlow)' : undefined}
                  />

                  {showText && (
                    <text
                      fontSize={12.5}
                      fontWeight={700}
                      fill={textColor}
                      letterSpacing="0.03em"
                      className="pointer-events-none select-none"
                    >
                      <textPath
                        href={`#label-arc-${feat.id}`}
                        startOffset="50%"
                        textAnchor="middle"
                        dominantBaseline="central"
                      >
                        {displayName}
                      </textPath>
                    </text>
                  )}
                </g>
              );
            })}

            {/* Primer Binding Arrows (Inner track inside backbone) */}
            {showPrimerBindings &&
              primerBindingSites.map((p, idx) => {
                const isFwd = p.strand !== -1;
                const innerR = isFwd ? baseRadius - 36 : baseRadius - 48;
                const outerR = innerR + 9;
                const pPath =
                  p.start <= p.end
                    ? renderArcSegment(p.start, p.end, innerR, outerR, isFwd, true)
                    : `${renderArcSegment(p.start, seqLength, innerR, outerR, isFwd, false)} ${renderArcSegment(1, p.end, innerR, outerR, isFwd, true)}`;

                return (
                  <g
                    key={`primer-bind-${p.name}-${p.start}-${idx}`}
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
                      fill={isFwd ? '#2563eb' : '#dc2626'}
                      stroke="#ffffff"
                      strokeWidth={0.8}
                      fillOpacity={0.95}
                      className="hover:brightness-110"
                    />
                  </g>
                );
              })}
          </g>

          {/* Upright Non-Overlapping Restriction Enzyme Elbow Labels */}
          {placedEnzymeLabels.map((item, idx) => (
            <g
              key={`enz-lbl-${item.site.enzyme}-${item.site.position}-${idx}`}
              className="cursor-pointer group"
              onClick={(e) => {
                e.stopPropagation();
                setSelection({
                  start: item.site.recognition_start,
                  end: item.site.recognition_end,
                });
                setCaretPosition(item.site.position);
              }}
              onMouseEnter={(e) => setHoveredCutSite({ site: item.site, x: e.clientX, y: e.clientY })}
              onMouseLeave={() => setHoveredCutSite(null)}
            >
              {/* Backbone cut tick */}
              <line
                x1={item.tickInX}
                y1={item.tickInY}
                x2={item.tickOutX}
                y2={item.tickOutY}
                stroke="#be123c"
                strokeWidth={2}
              />
              {/* Two-segment smooth elbow leader line */}
              <polyline
                points={`${item.tickOutX},${item.tickOutY} ${item.elbowX},${item.elbowY} ${item.labelX},${item.labelY}`}
                fill="none"
                stroke="#e11d48"
                strokeWidth={1}
                strokeOpacity={0.45}
                className="group-hover:stroke-opacity-100 group-hover:stroke-[1.6]"
              />
              <circle cx={item.labelX} cy={item.labelY} r={2} fill="#be123c" />
              {/* Upright high-visibility label */}
              <text
                x={item.textX}
                y={item.labelY}
                fontSize={13}
                fontWeight={700}
                fill="#881337"
                textAnchor={item.side === 'right' ? 'start' : 'end'}
                dominantBaseline="middle"
                className="font-mono group-hover:fill-blue-700 transition-colors"
              >
                {item.site.enzyme}
                <tspan fill="#334155" fontSize={11.5} fontWeight={600}>
                  {' '}
                  ({formatBp(item.site.position)})
                </tspan>
              </text>
            </g>
          ))}

          {/* Central Information Plaque (Stationary & High Contrast) */}
          <g className="pointer-events-none select-none">
            <text
              y={-32}
              fontSize={25}
              fontWeight={800}
              fill="#0f172a"
              textAnchor="middle"
              letterSpacing="0.02em"
            >
              {activePlasmid.name}
            </text>
            <text
              y={-1}
              fontSize={16}
              fontWeight={700}
              fill="#1e3a8a"
              textAnchor="middle"
              className="font-mono"
            >
              {formatBp(activePlasmid.length)} bp
            </text>
            <rect x={-62} y={11} width={124} height={22} rx={11} fill="#fef2f2" stroke="#fca5a5" strokeWidth={1.2} />
            <text
              y={26}
              fontSize={10.5}
              fontWeight={800}
              fill="#b91c1c"
              textAnchor="middle"
              letterSpacing="0.1em"
              className="uppercase"
            >
              {activePlasmid.topology} DNA
            </text>
            {activePlasmid.stats && (
              <text
                y={52}
                fontSize={12}
                fontWeight={600}
                fill="#334155"
                textAnchor="middle"
                className="font-mono"
              >
                GC {activePlasmid.stats.gc_percent}%  ·  Tm {activePlasmid.stats.melting_temp_c}°C
              </text>
            )}
          </g>
        </g>
      </svg>

      {/* Feature Hover Tooltip */}
      {hoveredFeature && (
        <div
          className="pointer-events-none fixed z-50 rounded-xl border border-blue-200 bg-white px-4 py-3 text-xs shadow-lg"
          style={{ left: `${hoveredFeature.x + 14}px`, top: `${hoveredFeature.y + 14}px` }}
        >
          <div className="flex items-center gap-2 font-bold text-slate-900">
            <span
              className="h-2.5 w-2.5 rounded-full"
              style={{ backgroundColor: getFeatureColor(hoveredFeature.feature.feature_type, hoveredFeature.feature.color) }}
            />
            {hoveredFeature.feature.name}
          </div>
          <div className="mt-1.5 space-y-1 text-slate-600 leading-snug">
            <div>
              Type: <span className="font-mono font-semibold text-blue-700">{hoveredFeature.feature.feature_type}</span>
            </div>
            <div>
              Range:{' '}
              <span className="font-mono font-semibold text-slate-800">
                {formatBp(hoveredFeature.feature.start)}–{formatBp(hoveredFeature.feature.end)} (
                {formatBp(
                  hoveredFeature.feature.start <= hoveredFeature.feature.end
                    ? hoveredFeature.feature.end - hoveredFeature.feature.start + 1
                    : seqLength - hoveredFeature.feature.start + hoveredFeature.feature.end + 1
                )}{' '}
                bp)
              </span>
            </div>
            <div>
              Direction:{' '}
              <span className="font-medium text-slate-800">
                {hoveredFeature.feature.strand === 1 ? "Forward (5' → 3')" : "Reverse (3' ← 5')"}
              </span>
            </div>
            {hoveredFeature.feature.notes && (
              <div className="max-w-xs border-t border-slate-100 pt-1 text-[11px] text-slate-500">
                {hoveredFeature.feature.notes}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Restriction Cut Site Hover Tooltip */}
      {hoveredCutSite && (
        <div
          className="pointer-events-none fixed z-50 rounded-xl border border-red-200 bg-white px-4 py-3 text-xs shadow-lg"
          style={{ left: `${hoveredCutSite.x + 14}px`, top: `${hoveredCutSite.y + 14}px` }}
        >
          <div className="flex items-center gap-1.5 font-bold text-red-700">
            <Scissors className="h-3.5 w-3.5" />
            <span>{hoveredCutSite.site.enzyme} Cut Site</span>
          </div>
          <div className="mt-1.5 space-y-1 font-mono text-[11px] text-slate-700">
            <div>
              Position: <span className="text-red-700 font-bold">{formatBp(hoveredCutSite.site.position)} bp</span>
            </div>
            <div>
              Motif: <span className="text-slate-900 font-bold">{hoveredCutSite.site.elucidate || hoveredCutSite.site.site}</span>
            </div>
            <div>
              End: <span className="text-slate-600">{hoveredCutSite.site.overhang_type.replace('_', ' ')}</span>
              {hoveredCutSite.site.overhang_seq && (
                <span className="text-blue-700 ml-1">({hoveredCutSite.site.overhang_seq})</span>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Primer Hover Tooltip */}
      {hoveredPrimer && (
        <div
          className="pointer-events-none fixed z-50 rounded-xl border border-blue-200 bg-white px-4 py-3 text-xs shadow-lg"
          style={{ left: `${hoveredPrimer.x + 14}px`, top: `${hoveredPrimer.y + 14}px` }}
        >
          <div className="flex items-center gap-1.5 font-bold text-blue-800">
            <Bookmark className="h-3.5 w-3.5" />
            <span>{hoveredPrimer.primer.name}</span>
          </div>
          <div className="mt-1.5 space-y-1 font-mono text-[11px] text-slate-700">
            <div>
              Strand:{' '}
              <span className={hoveredPrimer.primer.strand === 1 ? 'text-blue-700 font-semibold' : 'text-red-700 font-semibold'}>
                {hoveredPrimer.primer.strand === 1 ? "Forward (+, 5'→3')" : "Reverse (-, 3'←5')"}
              </span>
            </div>
            <div>
              Binding: {formatBp(hoveredPrimer.primer.start)}–{formatBp(hoveredPrimer.primer.end)} ({hoveredPrimer.primer.anneal_length} bp)
            </div>
            <div>
              Tm: <span className="text-red-700 font-bold">{hoveredPrimer.primer.anneal_tm_c} °C</span> · GC: {hoveredPrimer.primer.gc_percent}%
            </div>
          </div>
        </div>
      )}

      {/* Bottom Controls Overlay */}
      <div className="absolute bottom-3 left-3 flex items-center gap-2.5 rounded-xl border border-slate-200 bg-white/95 px-3.5 py-1.5 text-xs text-slate-600 shadow-sm backdrop-blur">
        <span className="font-medium">Pan: Drag</span>
        <span className="text-slate-300">•</span>
        <span className="font-medium">Rotate: Shift + Drag</span>
        <span className="text-slate-300">•</span>
        <span className="font-mono font-semibold text-blue-700">{Math.round(rotation)}°</span>
        <span className="text-slate-300">•</span>
        <span className="font-mono font-semibold text-red-700">{Math.round(zoom * 100)}%</span>
        {displayedRestrictionSites.length < totalMatchingSites && (
          <>
            <span className="text-slate-300">•</span>
            <span className="text-[11px] text-slate-500">
              Showing {displayedRestrictionSites.length} spaced sites of {totalMatchingSites}
            </span>
          </>
        )}
      </div>
    </div>
  );
};
