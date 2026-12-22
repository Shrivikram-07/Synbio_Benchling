import React, { useState } from 'react';
import { useDnaStore } from '../../store/dnaStore';
import { Search, ChevronDown, ChevronUp, X, Replace } from 'lucide-react';

export const FindReplaceModal: React.FC = () => {
  const {
    searchOpen,
    closeSearch,
    searchQuery,
    setSearchQuery,
    searchMatches,
    searchIndex,
    searchMatchRevComp,
    nextMatch,
    prevMatch,
    replaceSequence,
  } = useDnaStore();

  const [replacement, setReplacement] = useState('');

  if (!searchOpen) return null;

  const currentMatch = searchMatches[searchIndex];

  const handleReplaceSingle = () => {
    if (currentMatch) {
      replaceSequence(currentMatch.start, currentMatch.end, replacement);
    }
  };

  const handleReplaceAll = async () => {
    if (searchMatches.length === 0) return;
    const sorted = [...searchMatches].sort((a, b) => b.start - a.start);
    for (const m of sorted) {
      await replaceSequence(m.start, m.end, replacement);
    }
    setSearchQuery(searchQuery, searchMatchRevComp);
  };

  return (
    <div className="absolute top-6 right-6 z-50 w-96 rounded-xl border border-blue-200 bg-white p-4 text-xs text-slate-800 shadow-xl select-none">
      <div className="flex items-center justify-between border-b border-slate-100 pb-2.5 mb-3">
        <div className="flex items-center gap-2 font-bold text-slate-900">
          <Search className="h-4 w-4 text-blue-600" />
          <span>Find & Replace DNA Motif</span>
        </div>
        <button
          onClick={closeSearch}
          className="rounded-md p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <div className="space-y-3">
        <div className="space-y-1">
          <label className="text-[11px] font-semibold text-slate-600">
            Find Sequence (supports IUPAC codes)
          </label>
          <div className="flex items-center gap-1.5">
            <input
              type="text"
              autoFocus
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value, searchMatchRevComp)}
              placeholder="e.g. GAATTC or RTY..."
              className="w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 font-mono uppercase text-slate-900 focus:border-blue-400 focus:bg-white"
            />
            <button
              onClick={prevMatch}
              disabled={searchMatches.length === 0}
              className="rounded-lg border border-slate-200 bg-white p-1.5 text-slate-600 hover:bg-blue-50 hover:text-blue-700 disabled:opacity-40"
              title="Previous match"
            >
              <ChevronUp className="h-3.5 w-3.5" />
            </button>
            <button
              onClick={nextMatch}
              disabled={searchMatches.length === 0}
              className="rounded-lg border border-slate-200 bg-white p-1.5 text-slate-600 hover:bg-blue-50 hover:text-blue-700 disabled:opacity-40"
              title="Next match"
            >
              <ChevronDown className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>

        <div className="flex items-center justify-between text-[11px] text-slate-600">
          <label className="flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              checked={searchMatchRevComp}
              onChange={(e) => setSearchQuery(searchQuery, e.target.checked)}
              className="rounded border-slate-300 text-blue-600 focus:ring-blue-400"
            />
            <span>Include Reverse Complement</span>
          </label>
          <span className="font-mono font-semibold text-blue-700">
            {searchMatches.length > 0
              ? `${searchIndex + 1} of ${searchMatches.length}`
              : searchQuery
              ? 'No matches'
              : ''}
          </span>
        </div>

        <div className="space-y-1">
          <label className="text-[11px] font-semibold text-slate-600">
            Replace With
          </label>
          <input
            type="text"
            value={replacement}
            onChange={(e) => setReplacement(e.target.value)}
            placeholder="Replacement sequence..."
            className="w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 font-mono uppercase text-slate-900 focus:border-blue-400 focus:bg-white"
          />
        </div>

        <div className="flex justify-end gap-2 pt-1">
          <button
            onClick={handleReplaceSingle}
            disabled={!currentMatch}
            className="flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 font-semibold text-slate-700 hover:bg-blue-50 hover:text-blue-700 disabled:opacity-40"
          >
            <Replace className="h-3.5 w-3.5" />
            <span>Replace</span>
          </button>
          <button
            onClick={handleReplaceAll}
            disabled={searchMatches.length === 0}
            className="rounded-lg bg-blue-600 px-3.5 py-1.5 font-semibold text-white hover:bg-blue-700 disabled:opacity-40"
          >
            Replace All
          </button>
        </div>
      </div>
    </div>
  );
};
