import React, { useState } from 'react';
import { ChevronDown, ChevronRight, MapPin } from 'lucide-react';
import { LOCATION_TYPE_LABELS, LocationTreeNode } from '../types/inventory';

interface LocationTreeProps {
  nodes: LocationTreeNode[];
  selectedId: string | null;
  onSelect: (node: LocationTreeNode) => void;
}

const TreeNodeItem: React.FC<{
  node: LocationTreeNode;
  depth: number;
  selectedId: string | null;
  onSelect: (node: LocationTreeNode) => void;
}> = ({ node, depth, selectedId, onSelect }) => {
  const [expanded, setExpanded] = useState(true);
  const hasChildren = node.children.length > 0;
  const active = selectedId === node.id;

  return (
    <div>
      <div
        onClick={() => onSelect(node)}
        style={{ paddingLeft: `${8 + depth * 14}px` }}
        className={`flex cursor-pointer items-center gap-1.5 rounded-md py-1.5 pr-2 text-xs transition-colors ${
          active ? 'bg-blue-50 text-blue-800 font-semibold' : 'text-slate-700 hover:bg-slate-100'
        }`}
      >
        <button
          type="button"
          onClick={(e) => {
            e.stopPropagation();
            if (hasChildren) setExpanded((v) => !v);
          }}
          className="flex h-4 w-4 shrink-0 items-center justify-center text-slate-400"
        >
          {hasChildren ? (
            expanded ? <ChevronDown className="h-3 w-3" /> : <ChevronRight className="h-3 w-3" />
          ) : null}
        </button>
        <MapPin className={`h-3.5 w-3.5 shrink-0 ${active ? 'text-blue-700' : 'text-slate-400'}`} />
        <span className="flex-1 truncate">{node.name}</span>
        <span className="font-mono text-[9px] text-slate-400">
          {node.sample_count > 0 ? node.sample_count : ''}
        </span>
      </div>
      {hasChildren && expanded && (
        <div>
          {node.children.map((ch) => (
            <TreeNodeItem
              key={ch.id}
              node={ch}
              depth={depth + 1}
              selectedId={selectedId}
              onSelect={onSelect}
            />
          ))}
        </div>
      )}
    </div>
  );
};

export const LocationTree: React.FC<LocationTreeProps> = ({ nodes, selectedId, onSelect }) => {
  if (nodes.length === 0) {
    return (
      <div className="px-3 py-6 text-center text-xs text-slate-400">
        No storage locations created yet.
      </div>
    );
  }
  return (
    <div className="space-y-0.5 p-2">
      {nodes.map((node) => (
        <TreeNodeItem
          key={node.id}
          node={node}
          depth={0}
          selectedId={selectedId}
          onSelect={onSelect}
        />
      ))}
    </div>
  );
};

export { LOCATION_TYPE_LABELS };
