import React from 'react';
import { useDnaStore } from '../../store/dnaStore';
import {
  RotateCcw,
  ZoomIn,
  ZoomOut,
  Maximize2,
  Search,
  FlipHorizontal,
  Binary,
  Compass,
  FileCode2,
  Columns,
} from 'lucide-react';
import { ActiveView } from '../../types/dna';

export const TopToolbar: React.FC = () => {
  const {
    activeView,
    setActiveView,
    zoom,
    setZoom,
    resetMapTransform,
    reverseComplementSequence,
    complementSequence,
    openSearch,
    showTranslation,
    setShowTranslation,
    showComplementStrand,
    setShowComplementStrand,
  } = useDnaStore();

  const views: Array<{ id: ActiveView; label: string; icon: React.ReactNode }> = [
    { id: 'circular', label: 'Circular Map', icon: <Compass className="h-3.5 w-3.5" /> },
    { id: 'linear', label: 'Linear Map', icon: <FlipHorizontal className="h-3.5 w-3.5" /> },
    { id: 'sequence', label: 'Sequence Editor', icon: <FileCode2 className="h-3.5 w-3.5" /> },
    { id: 'split', label: 'Split View', icon: <Columns className="h-3.5 w-3.5" /> },
  ];

  return (
    <div className="flex h-12 w-full shrink-0 items-center justify-between border-b border-slate-200 bg-[#f8fbff] px-5 text-xs select-none">
      {/* Left: View Mode Tabs */}
      <div className="flex items-center gap-1 rounded-lg bg-slate-100/90 p-1 border border-slate-200">
        {views.map((v) => {
          const isActive = activeView === v.id;
          return (
            <button
              key={v.id}
              onClick={() => setActiveView(v.id)}
              className={`flex items-center gap-2 rounded-md px-3 py-1.5 font-semibold tracking-wide transition-all ${
                isActive
                  ? 'bg-white text-blue-700 border border-blue-200 shadow-sm'
                  : 'text-slate-600 border border-transparent hover:text-blue-700 hover:bg-white/60'
              }`}
            >
              {v.icon}
              <span>{v.label}</span>
            </button>
          );
        })}
      </div>

      {/* Middle: Sequence Tools & Toggles */}
      <div className="flex items-center gap-2.5">
        <button
          onClick={() => reverseComplementSequence()}
          title="Reverse Complement (whole sequence or active selection)"
          className="flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 font-medium text-slate-700 hover:border-blue-300 hover:bg-blue-50 hover:text-blue-700 transition-colors"
        >
          <RotateCcw className="h-3.5 w-3.5 text-blue-600" />
          <span>Rev Comp</span>
        </button>

        <button
          onClick={() => complementSequence()}
          title="Complement (Watson-Crick base pairing)"
          className="flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 font-medium text-slate-700 hover:border-blue-300 hover:bg-blue-50 hover:text-blue-700 transition-colors"
        >
          <Binary className="h-3.5 w-3.5 text-sky-600" />
          <span>Complement</span>
        </button>

        <button
          onClick={openSearch}
          title="Find & Replace DNA Motif (Ctrl+F)"
          className="flex items-center gap-1.5 rounded-lg border border-red-200 bg-red-50/50 px-3 py-1.5 font-medium text-red-700 hover:border-red-300 hover:bg-red-100 transition-colors"
        >
          <Search className="h-3.5 w-3.5 text-red-600" />
          <span>Find / Replace</span>
        </button>

        <div className="h-5 w-px bg-slate-200 mx-0.5" />

        <button
          onClick={() => setShowTranslation(!showTranslation)}
          className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 font-semibold border transition-colors ${
            showTranslation
              ? 'border-red-200 bg-red-50 text-red-700'
              : 'border-slate-200 bg-white text-slate-500 hover:text-slate-700'
          }`}
          title="Show or hide amino acid translation row"
        >
          <span>AA Translation</span>
        </button>

        <button
          onClick={() => setShowComplementStrand(!showComplementStrand)}
          className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 font-semibold border transition-colors ${
            showComplementStrand
              ? 'border-blue-200 bg-blue-50 text-blue-700'
              : 'border-slate-200 bg-white text-slate-500 hover:text-slate-700'
          }`}
          title="Show or hide complementary 3' to 5' strand"
        >
          <span>3'–5' Strand</span>
        </button>
      </div>

      {/* Right: Zoom Controls */}
      <div className="flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-1.5 py-1">
        <button
          onClick={() => setZoom(zoom * 0.85)}
          title="Zoom Out"
          className="rounded-md p-1 text-slate-600 hover:bg-blue-50 hover:text-blue-700 transition-colors"
        >
          <ZoomOut className="h-4 w-4" />
        </button>
        <span className="font-mono text-xs font-semibold text-slate-700 min-w-11 text-center">
          {Math.round(zoom * 100)}%
        </span>
        <button
          onClick={() => setZoom(zoom * 1.15)}
          title="Zoom In"
          className="rounded-md p-1 text-slate-600 hover:bg-blue-50 hover:text-blue-700 transition-colors"
        >
          <ZoomIn className="h-4 w-4" />
        </button>
        <div className="h-4 w-px bg-slate-200" />
        <button
          onClick={resetMapTransform}
          title="Reset View"
          className="rounded-md p-1 text-slate-600 hover:bg-blue-50 hover:text-blue-700 transition-colors"
        >
          <Maximize2 className="h-3.5 w-3.5" />
        </button>
      </div>
    </div>
  );
};
