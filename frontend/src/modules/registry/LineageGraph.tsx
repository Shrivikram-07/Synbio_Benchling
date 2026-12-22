import React, { useMemo } from 'react';
import { ENTITY_TYPE_LABELS, LineageNode, LineageResponse, RELATIONSHIP_TYPE_LABELS } from '../../types/registry';

interface LineageGraphProps {
  lineage: LineageResponse;
  onSelectNode: (registryId: string) => void;
}

const NODE_W = 180;
const NODE_H = 62;
const COL_GAP = 72;
const ROW_GAP = 22;
const PAD_X = 28;
const PAD_Y = 28;

const TYPE_ACCENT: Record<string, string> = {
  plasmid: '#1d4ed8',
  recombinant_construct: '#4338ca',
  dna_sequence: '#0369a1',
  rna_sequence: '#0f766e',
  protein: '#7e22ce',
  primer: '#dc2626',
  sample: '#b45309',
  custom: '#475569',
};

export const LineageGraph: React.FC<LineageGraphProps> = ({ lineage, onSelectNode }) => {
  const layout = useMemo(() => {
    const byDepth = new Map<number, LineageNode[]>();
    for (const node of lineage.nodes) {
      const list = byDepth.get(node.depth) ?? [];
      list.push(node);
      byDepth.set(node.depth, list);
    }

    const sortedDepths = Array.from(byDepth.keys()).sort((a, b) => a - b);
    const maxRows = Math.max(1, ...Array.from(byDepth.values()).map((l) => l.length));
    const width = Math.max(520, PAD_X * 2 + sortedDepths.length * NODE_W + Math.max(0, sortedDepths.length - 1) * COL_GAP);
    const height = Math.max(180, PAD_Y * 2 + maxRows * NODE_H + Math.max(0, maxRows - 1) * ROW_GAP);

    const pos = new Map<string, { x: number; y: number }>();
    sortedDepths.forEach((depth, colIdx) => {
      const colNodes = byDepth.get(depth) ?? [];
      const colHeight = colNodes.length * NODE_H + Math.max(0, colNodes.length - 1) * ROW_GAP;
      const startY = (height - colHeight) / 2;
      const x = PAD_X + colIdx * (NODE_W + COL_GAP);
      colNodes.forEach((n, rowIdx) => {
        pos.set(n.id, { x, y: startY + rowIdx * (NODE_H + ROW_GAP) });
      });
    });

    return { width, height, pos, sortedDepths };
  }, [lineage]);

  if (lineage.nodes.length === 0) {
    return (
      <div className="rounded-lg border border-dashed border-slate-300 bg-slate-50 px-4 py-8 text-center text-xs text-slate-500">
        No biological lineage nodes recorded.
      </div>
    );
  }

  return (
    <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
      <svg
        width={layout.width}
        height={layout.height}
        viewBox={`0 0 ${layout.width} ${layout.height}`}
        className="block min-w-full"
        role="img"
        aria-label={`Biological lineage graph for ${lineage.focus_registry_id}`}
      >
        <defs>
          <marker
            id="lineage-arrow"
            viewBox="0 0 10 10"
            refX="9"
            refY="5"
            markerWidth="6"
            markerHeight="6"
            orient="auto-start-reverse"
          >
            <path d="M 0 1 L 10 5 L 0 9 z" fill="#64748b" />
          </marker>
        </defs>

        {/* Column headers */}
        {layout.sortedDepths.map((depth, idx) => {
          const x = PAD_X + idx * (NODE_W + COL_GAP) + NODE_W / 2;
          const label = depth < 0 ? 'UPSTREAM' : depth === 0 ? 'SELECTED' : 'DOWNSTREAM';
          return (
            <text
              key={depth}
              x={x}
              y={16}
              textAnchor="middle"
              className="fill-slate-400 text-[9px] font-semibold tracking-widest"
            >
              {label}
            </text>
          );
        })}

        {/* Edges */}
        {lineage.edges.map((edge) => {
          const src = layout.pos.get(edge.source);
          const tgt = layout.pos.get(edge.target);
          if (!src || !tgt) return null;

          const forward = tgt.x >= src.x;
          const x1 = forward ? src.x + NODE_W : src.x;
          const y1 = src.y + NODE_H / 2;
          const x2 = forward ? tgt.x : tgt.x + NODE_W;
          const y2 = tgt.y + NODE_H / 2;
          const mx = (x1 + x2) / 2;
          const my = (y1 + y2) / 2;
          const path =
            Math.abs(src.x - tgt.x) < 10
              ? `M ${src.x + NODE_W} ${y1} C ${src.x + NODE_W + 40} ${y1}, ${tgt.x + NODE_W + 40} ${y2}, ${tgt.x + NODE_W} ${y2}`
              : `M ${x1} ${y1} C ${mx} ${y1}, ${mx} ${y2}, ${x2} ${y2}`;

          const labelText = edge.label || RELATIONSHIP_TYPE_LABELS[edge.relationship_type] || edge.relationship_type;

          return (
            <g key={edge.id}>
              <path
                d={path}
                fill="none"
                stroke="#94a3b8"
                strokeWidth={1.5}
                markerEnd="url(#lineage-arrow)"
              />
              <rect
                x={mx - 44}
                y={my - 9}
                width={88}
                height={16}
                rx={4}
                fill="#ffffff"
                stroke="#e2e8f0"
              />
              <text
                x={mx}
                y={my + 2}
                textAnchor="middle"
                className="fill-slate-600 text-[9px] font-medium"
              >
                {labelText.length > 16 ? `${labelText.slice(0, 15)}…` : labelText}
              </text>
            </g>
          );
        })}

        {/* Nodes */}
        {lineage.nodes.map((node) => {
          const p = layout.pos.get(node.id);
          if (!p) return null;
          const accent = TYPE_ACCENT[node.entity_type] ?? '#475569';
          return (
            <g
              key={node.id}
              transform={`translate(${p.x}, ${p.y})`}
              onClick={() => onSelectNode(node.registry_id)}
              className="cursor-pointer"
            >
              <rect
                width={NODE_W}
                height={NODE_H}
                rx={8}
                fill={node.is_focus ? '#eff6ff' : '#ffffff'}
                stroke={node.is_focus ? '#1d4ed8' : '#cbd5e1'}
                strokeWidth={node.is_focus ? 2 : 1}
              />
              <rect width={5} height={NODE_H} rx={2} fill={accent} />
              <text
                x={14}
                y={19}
                className="fill-slate-500 font-mono text-[10px] font-semibold"
              >
                {node.registry_id}
              </text>
              <text
                x={NODE_W - 10}
                y={19}
                textAnchor="end"
                className="text-[9px] font-semibold uppercase"
                fill={accent}
              >
                {ENTITY_TYPE_LABELS[node.entity_type] ?? node.entity_type}
              </text>
              <text
                x={14}
                y={38}
                className="fill-slate-900 text-[12px] font-semibold"
              >
                {node.name.length > 20 ? `${node.name.slice(0, 19)}…` : node.name}
              </text>
              <text
                x={14}
                y={53}
                className="fill-slate-500 text-[9.5px]"
              >
                {node.sequence_id ? `Seq linked${node.sequence_version_number ? ` · v${node.sequence_version_number}` : ''}` : `Status: ${node.status}`}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
};
