import React, { useMemo } from 'react';
import { TASK_TYPE_LABELS, TaskStatus, WorkflowGraph as GraphData } from '../types/workflow';

const STATUS_COLORS: Record<TaskStatus, { fill: string; stroke: string; badge: string }> = {
  pending: { fill: '#f8fafc', stroke: '#cbd5e1', badge: '#64748b' },
  ready: { fill: '#eff6ff', stroke: '#2563eb', badge: '#1d4ed8' },
  in_progress: { fill: '#eef2ff', stroke: '#4f46e5', badge: '#4338ca' },
  blocked: { fill: '#fef2f2', stroke: '#dc2626', badge: '#b91c1c' },
  completed: { fill: '#ecfdf5', stroke: '#059669', badge: '#047857' },
  skipped: { fill: '#fffbeb', stroke: '#d97706', badge: '#b45309' },
  failed: { fill: '#fef2f2', stroke: '#dc2626', badge: '#dc2626' },
};

const NODE_W = 176;
const NODE_H = 62;
const COL_GAP = 54;
const ROW_GAP = 20;
const PAD = 24;

export const WorkflowGraph: React.FC<{
  graph: GraphData;
  selectedTaskId: string | null;
  onSelectTask: (taskId: string) => void;
}> = ({ graph, selectedTaskId, onSelectTask }) => {
  const statusById = useMemo(() => {
    const m = new Map<string, TaskStatus>();
    for (const n of graph.nodes) m.set(n.id, n.status);
    return m;
  }, [graph]);

  const relatedEdges = useMemo(() => {
    const inc = new Set<string>();
    const out = new Set<string>();
    if (selectedTaskId) {
      for (const e of graph.edges) {
        if (e.target === selectedTaskId) inc.add(e.id);
        if (e.source === selectedTaskId) out.add(e.id);
      }
    }
    return { inc, out };
  }, [graph, selectedTaskId]);

  const layout = useMemo(() => {
    const preds = new Map<string, string[]>();
    for (const n of graph.nodes) preds.set(n.id, []);
    for (const e of graph.edges) {
      const list = preds.get(e.target) ?? [];
      list.push(e.source);
      preds.set(e.target, list);
    }

    const level = new Map<string, number>();
    const ordered = [...graph.nodes].sort((a, b) => a.position - b.position);
    for (const n of ordered) {
      const pList = preds.get(n.id) ?? [];
      const lv = pList.length === 0 ? 0 : Math.max(...pList.map((p) => (level.get(p) ?? 0) + 1));
      level.set(n.id, lv);
    }

    const cols = new Map<number, typeof graph.nodes>();
    for (const n of ordered) {
      const lv = level.get(n.id) ?? 0;
      const arr = cols.get(lv) ?? [];
      arr.push(n);
      cols.set(lv, arr);
    }

    const sortedCols = Array.from(cols.keys()).sort((a, b) => a - b);
    const maxRows = Math.max(1, ...Array.from(cols.values()).map((c) => c.length));
    const width = Math.max(520, PAD * 2 + sortedCols.length * NODE_W + Math.max(0, sortedCols.length - 1) * COL_GAP);
    const height = Math.max(150, PAD * 2 + maxRows * NODE_H + Math.max(0, maxRows - 1) * ROW_GAP);

    const pos = new Map<string, { x: number; y: number }>();
    sortedCols.forEach((lv, cIdx) => {
      const arr = cols.get(lv) ?? [];
      const colH = arr.length * NODE_H + Math.max(0, arr.length - 1) * ROW_GAP;
      const startY = (height - colH) / 2;
      arr.forEach((n, rIdx) => {
        pos.set(n.id, { x: PAD + cIdx * (NODE_W + COL_GAP), y: startY + rIdx * (NODE_H + ROW_GAP) });
      });
    });
    return { width, height, pos };
  }, [graph]);

  return (
    <div className="rounded-lg border border-slate-200 bg-white overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 bg-slate-50/70 px-3 py-1.5 text-[10px] text-slate-500">
        <span className="font-bold uppercase tracking-wider text-slate-600">DAG Execution Graph</span>
        <div className="flex flex-wrap items-center gap-3">
          <span className="flex items-center gap-1"><span className="inline-block h-2 w-2 rounded-full bg-emerald-600" /> Completed</span>
          <span className="flex items-center gap-1"><span className="inline-block h-2 w-2 rounded-full bg-blue-600" /> Ready</span>
          <span className="flex items-center gap-1"><span className="inline-block h-2 w-2 rounded-full bg-indigo-600" /> In Progress</span>
          <span className="flex items-center gap-1"><span className="inline-block h-2 w-2 rounded-full bg-red-600" /> Failed / Blocked</span>
          <span className="flex items-center gap-1"><span className="inline-block h-2 w-2 rounded-full bg-amber-500" /> Skipped</span>
        </div>
      </div>

      <div className="overflow-x-auto">
        <svg width={layout.width} height={layout.height} viewBox={`0 0 ${layout.width} ${layout.height}`} className="block min-w-full">
          <defs>
            <marker id="wf-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto">
              <path d="M 0 1 L 10 5 L 0 9 z" fill="#94a3b8" />
            </marker>
            <marker id="wf-arrow-ok" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto">
              <path d="M 0 1 L 10 5 L 0 9 z" fill="#059669" />
            </marker>
            <marker id="wf-arrow-err" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto">
              <path d="M 0 1 L 10 5 L 0 9 z" fill="#dc2626" />
            </marker>
            <marker id="wf-arrow-sel" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto">
              <path d="M 0 1 L 10 5 L 0 9 z" fill="#1d4ed8" />
            </marker>
          </defs>

          {graph.edges.map((e) => {
            const s = layout.pos.get(e.source);
            const t = layout.pos.get(e.target);
            if (!s || !t) return null;
            const srcStatus = statusById.get(e.source);
            const tgtStatus = statusById.get(e.target);
            const isHighlighted = relatedEdges.inc.has(e.id) || relatedEdges.out.has(e.id);

            let stroke = '#94a3b8';
            let marker = 'url(#wf-arrow)';
            if (srcStatus === 'failed' || tgtStatus === 'blocked') {
              stroke = '#dc2626';
              marker = 'url(#wf-arrow-err)';
            } else if (srcStatus === 'completed' || srcStatus === 'skipped') {
              stroke = '#059669';
              marker = 'url(#wf-arrow-ok)';
            } else if (isHighlighted) {
              stroke = '#1d4ed8';
              marker = 'url(#wf-arrow-sel)';
            }

            const x1 = s.x + NODE_W;
            const y1 = s.y + NODE_H / 2;
            const x2 = t.x;
            const y2 = t.y + NODE_H / 2;
            const mx = (x1 + x2) / 2;
            return (
              <path
                key={e.id}
                d={`M ${x1} ${y1} C ${mx} ${y1}, ${mx} ${y2}, ${x2} ${y2}`}
                fill="none"
                stroke={stroke}
                strokeWidth={isHighlighted ? 2.4 : 1.5}
                strokeDasharray={srcStatus === 'failed' ? '5 3' : undefined}
                markerEnd={marker}
              />
            );
          })}

          {graph.nodes.map((n) => {
            const p = layout.pos.get(n.id);
            if (!p) return null;
            const col = STATUS_COLORS[n.status] || STATUS_COLORS.pending;
            const selected = selectedTaskId === n.id;
            return (
              <g key={n.id} transform={`translate(${p.x}, ${p.y})`} onClick={() => onSelectTask(n.id)} className="cursor-pointer">
                <rect
                  width={NODE_W}
                  height={NODE_H}
                  rx={8}
                  fill={col.fill}
                  stroke={selected ? '#0f172a' : col.stroke}
                  strokeWidth={selected ? 2.4 : 1.4}
                />
                <rect width={5} height={NODE_H} rx={2.5} fill={col.badge} />
                <text x={12} y={17} className="font-mono text-[9.5px] font-bold uppercase" fill={col.badge}>
                  {n.status.replace('_', ' ')}
                </text>
                {n.status === 'blocked' && (
                  <text x={NODE_W - 8} y={17} textAnchor="end" className="fill-red-700 text-[8.5px] font-bold">
                    BLOCKED
                  </text>
                )}
                {!n.required && n.status !== 'blocked' && (
                  <text x={NODE_W - 8} y={17} textAnchor="end" className="fill-slate-400 text-[8.5px] font-semibold">
                    OPT
                  </text>
                )}
                <text x={12} y={35} className="fill-slate-900 text-[11px] font-bold">
                  {n.name.length > 22 ? `${n.name.slice(0, 21)}…` : n.name}
                </text>
                <text x={12} y={49} className="fill-slate-500 text-[9px]">
                  {TASK_TYPE_LABELS[n.task_type] || n.task_type}
                </text>
              </g>
            );
          })}
        </svg>
      </div>
    </div>
  );
};
