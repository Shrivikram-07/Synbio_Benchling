import React, { useState, useEffect } from 'react';
import { useDnaStore } from '../../store/dnaStore';
import { FEATURE_TYPE_OPTIONS, getFeatureColor, getFeatureTypeDescription } from '../../utils/colorMap';
import { calculateLocalStats, formatBp } from '../../utils/dnaUtils';
import { Sliders, Tag, Trash2, Check, PlusCircle, Info, Sparkles } from 'lucide-react';

export const RightPropertiesPanel: React.FC = () => {
  const {
    plasmids,
    activePlasmidId,
    selectedFeatureId,
    setSelectedFeatureId,
    selection,
    updateFeature,
    deleteFeature,
    addFeature,
  } = useDnaStore();

  const activePlasmid = plasmids.find((p) => p.id === activePlasmidId);
  const selectedFeature = activePlasmid?.features.find((f) => f.id === selectedFeatureId);

  const [name, setName] = useState('');
  const [featureType, setFeatureType] = useState('CDS');
  const [start, setStart] = useState(1);
  const [end, setEnd] = useState(100);
  const [strand, setStrand] = useState(1);
  const [color, setColor] = useState('#3b82f6');
  const [notes, setNotes] = useState('');

  useEffect(() => {
    if (selectedFeature) {
      setName(selectedFeature.name);
      setFeatureType(selectedFeature.feature_type);
      setStart(selectedFeature.start);
      setEnd(selectedFeature.end);
      setStrand(selectedFeature.strand);
      setColor(selectedFeature.color || getFeatureColor(selectedFeature.feature_type));
      setNotes(selectedFeature.notes || '');
    }
  }, [selectedFeature]);

  const handleFeatureSave = (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedFeatureId) return;
    updateFeature(selectedFeatureId, {
      name,
      feature_type: featureType,
      start: Number(start),
      end: Number(end),
      strand: Number(strand),
      color,
      notes,
    });
  };

  const handleCreateFeatureFromSelection = () => {
    if (!selection) return;
    addFeature({
      name: `Feature_${formatBp(selection.start)}`,
      feature_type: 'misc_feature',
      start: selection.start,
      end: selection.end,
      strand: 1,
      color: '#0284c7',
      notes: '',
    });
  };

  const selectionSubseq =
    activePlasmid && selection
      ? selection.start <= selection.end
        ? activePlasmid.sequence.slice(selection.start - 1, selection.end)
        : activePlasmid.sequence.slice(selection.start - 1) + activePlasmid.sequence.slice(0, selection.end)
      : '';
  const selectionStats = selectionSubseq ? calculateLocalStats(selectionSubseq) : null;

  return (
    <aside className="flex h-full w-80 shrink-0 flex-col border-l border-slate-200 bg-[#f8fafc] text-slate-700 select-none">
      {/* Header */}
      <div className="flex h-11 shrink-0 items-center gap-2 border-b border-slate-200 bg-white px-5 text-[11px] font-bold uppercase tracking-wider text-slate-800">
        <Sliders className="h-3.5 w-3.5 text-blue-600" />
        <span>Properties Inspector</span>
      </div>

      <div className="flex-1 overflow-y-auto p-5 space-y-5 text-xs leading-relaxed">
        {/* State 1: Selected Feature Editor */}
        {selectedFeature ? (
          <form onSubmit={handleFeatureSave} className="space-y-4">
            <div className="flex items-start justify-between border-b border-slate-200 pb-3">
              <div className="space-y-1">
                <div className="flex items-center gap-2 text-sm font-bold text-slate-900">
                  <span
                    className="h-3 w-3 rounded-full shrink-0"
                    style={{ backgroundColor: color }}
                  />
                  <span>{selectedFeature.name}</span>
                </div>
                <div className="text-[11px] text-slate-500">
                  {getFeatureTypeDescription(selectedFeature.feature_type)}
                </div>
              </div>
              <button
                type="button"
                onClick={() => setSelectedFeatureId(null)}
                className="rounded-md px-2 py-1 text-[11px] font-medium text-blue-600 hover:bg-blue-50"
              >
                Done
              </button>
            </div>

            <div className="space-y-1.5">
              <label className="text-[11px] font-semibold text-slate-600">
                Feature Name
              </label>
              <input
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
                className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-slate-900 focus:border-blue-400"
              />
            </div>

            <div className="space-y-1.5">
              <label className="text-[11px] font-semibold text-slate-600">
                Component Type
              </label>
              <select
                value={featureType}
                onChange={(e) => {
                  setFeatureType(e.target.value);
                  setColor(getFeatureColor(e.target.value));
                }}
                className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-slate-900 focus:border-blue-400"
              >
                {FEATURE_TYPE_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1.5">
                <label className="text-[11px] font-semibold text-slate-600">
                  Start (bp)
                </label>
                <input
                  type="number"
                  min={1}
                  value={start}
                  onChange={(e) => setStart(Number(e.target.value))}
                  required
                  className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 font-mono text-slate-900 focus:border-blue-400"
                />
              </div>
              <div className="space-y-1.5">
                <label className="text-[11px] font-semibold text-slate-600">
                  End (bp)
                </label>
                <input
                  type="number"
                  min={1}
                  value={end}
                  onChange={(e) => setEnd(Number(e.target.value))}
                  required
                  className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 font-mono text-slate-900 focus:border-blue-400"
                />
              </div>
            </div>

            <div className="space-y-1.5">
              <label className="text-[11px] font-semibold text-slate-600">
                Strand Direction
              </label>
              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  onClick={() => setStrand(1)}
                  className={`rounded-lg border py-1.5 font-semibold transition-colors ${
                    strand === 1
                      ? 'border-blue-300 bg-blue-50 text-blue-700'
                      : 'border-slate-200 bg-white text-slate-500 hover:bg-slate-50'
                  }`}
                >
                  Forward (5'→3')
                </button>
                <button
                  type="button"
                  onClick={() => setStrand(-1)}
                  className={`rounded-lg border py-1.5 font-semibold transition-colors ${
                    strand === -1
                      ? 'border-blue-300 bg-blue-50 text-blue-700'
                      : 'border-slate-200 bg-white text-slate-500 hover:bg-slate-50'
                  }`}
                >
                  Reverse (3'←5')
                </button>
              </div>
            </div>

            <div className="space-y-1.5">
              <label className="text-[11px] font-semibold text-slate-600">
                Highlight Color
              </label>
              <div className="flex items-center gap-2.5">
                <input
                  type="color"
                  value={color}
                  onChange={(e) => setColor(e.target.value)}
                  className="h-9 w-11 cursor-pointer rounded-lg border border-slate-200 bg-white p-0.5"
                />
                <input
                  type="text"
                  value={color}
                  onChange={(e) => setColor(e.target.value)}
                  className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 font-mono uppercase text-slate-800"
                />
              </div>
            </div>

            <div className="space-y-1.5">
              <label className="text-[11px] font-semibold text-slate-600">
                Biological Notes & Description
              </label>
              <textarea
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                rows={3}
                placeholder="Describe this gene, promoter, or element..."
                className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 leading-relaxed text-slate-800 placeholder:text-slate-400 focus:border-blue-400"
              />
            </div>

            <div className="flex items-center gap-2 pt-2">
              <button
                type="submit"
                className="flex flex-1 items-center justify-center gap-1.5 rounded-lg bg-blue-600 py-2 font-semibold text-white hover:bg-blue-700 transition-colors shadow-sm"
              >
                <Check className="h-4 w-4" />
                <span>Save Changes</span>
              </button>
              <button
                type="button"
                onClick={() => deleteFeature(selectedFeature.id)}
                className="rounded-lg border border-rose-200 bg-rose-50 p-2 text-rose-600 hover:bg-rose-100 transition-colors"
                title="Delete feature"
              >
                <Trash2 className="h-4 w-4" />
              </button>
            </div>
          </form>
        ) : selection ? (
          /* State 2: Active Nucleotide Selection Inspector */
          <div className="space-y-4">
            <div className="border-b border-slate-200 pb-3 space-y-1">
              <div className="flex items-center gap-2 text-sm font-bold text-blue-700">
                <Sparkles className="h-4 w-4" />
                <span>Selected Region</span>
              </div>
              <div className="font-mono text-xs text-slate-700">
                {formatBp(selection.start)} – {formatBp(selection.end)}{' '}
                <span className="font-bold text-blue-700">
                  ({formatBp(selectionSubseq.length)} bp)
                </span>
              </div>
            </div>

            {selectionStats && (
              <div className="rounded-xl border border-blue-100 bg-white p-4 space-y-3 shadow-sm">
                <div className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
                  Selection Metrics
                </div>
                <div className="flex justify-between items-center">
                  <span className="text-slate-600">GC Content</span>
                  <span className="font-mono font-bold text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded">
                    {selectionStats.gc_percent}%
                  </span>
                </div>
                <div className="flex justify-between items-center">
                  <span className="text-slate-600">Melting Temp (Tm)</span>
                  <span className="font-mono font-bold text-amber-700 bg-amber-50 px-2 py-0.5 rounded">
                    {selectionStats.melting_temp_c} °C
                  </span>
                </div>
                <div className="flex justify-between items-center">
                  <span className="text-slate-600">Mol. Weight (dsDNA)</span>
                  <span className="font-mono font-semibold text-slate-800">
                    {formatBp(Math.round(selectionStats.molecular_weight_da))} Da
                  </span>
                </div>
              </div>
            )}

            <button
              onClick={handleCreateFeatureFromSelection}
              className="flex w-full items-center justify-center gap-2 rounded-lg border border-blue-200 bg-blue-50 py-2.5 font-semibold text-blue-700 hover:bg-blue-100 transition-colors"
            >
              <PlusCircle className="h-4 w-4" />
              <span>Annotate Selection</span>
            </button>
          </div>
        ) : activePlasmid ? (
          /* State 3: Global Plasmid Summary */
          <div className="space-y-4">
            <div className="border-b border-slate-200 pb-3 space-y-1">
              <div className="flex items-center gap-2 text-sm font-bold text-slate-900">
                <Info className="h-4 w-4 text-blue-600" />
                <span>Plasmid Overview</span>
              </div>
              <div className="font-semibold text-blue-700">
                {activePlasmid.name}
              </div>
              {activePlasmid.description && (
                <p className="text-[11px] leading-relaxed text-slate-600 pt-1">
                  {activePlasmid.description}
                </p>
              )}
            </div>

            <div className="rounded-xl border border-blue-100 bg-white p-4 space-y-3 shadow-sm">
              <div className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
                Physical Properties
              </div>
              <div className="flex justify-between">
                <span className="text-slate-600">Total Length</span>
                <span className="font-mono font-bold text-slate-900">
                  {formatBp(activePlasmid.length)} bp
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-600">Topology</span>
                <span className="font-semibold text-blue-700 uppercase">
                  {activePlasmid.topology}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-600">Annotations</span>
                <span className="font-mono font-semibold text-slate-800">
                  {activePlasmid.features.length} features
                </span>
              </div>
              {activePlasmid.stats && (
                <>
                  <div className="border-t border-slate-100 pt-2.5 flex justify-between">
                    <span className="text-slate-600">GC Percentage</span>
                    <span className="font-mono font-bold text-emerald-700">
                      {activePlasmid.stats.gc_percent}%
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-600">AT Percentage</span>
                    <span className="font-mono font-bold text-rose-600">
                      {activePlasmid.stats.at_percent}%
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-600">Melting Temp (Tm)</span>
                    <span className="font-mono font-bold text-amber-700">
                      {activePlasmid.stats.melting_temp_c} °C
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-600">Molecular Weight</span>
                    <span className="font-mono text-slate-800">
                      {formatBp(Math.round(activePlasmid.stats.molecular_weight_da))} Da
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-600">Extinction Coeff.</span>
                    <span className="font-mono text-slate-800">
                      {formatBp(Math.round(activePlasmid.stats.extinction_coefficient))} M⁻¹cm⁻¹
                    </span>
                  </div>
                </>
              )}
            </div>

            {activePlasmid.stats && (
              <div className="rounded-xl border border-blue-100 bg-white p-4 space-y-3 shadow-sm">
                <div className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
                  Base Composition
                </div>
                <div className="grid grid-cols-2 gap-2.5 font-mono text-xs">
                  <div className="flex justify-between rounded-lg bg-emerald-50 border border-emerald-100 px-3 py-1.5">
                    <span className="text-emerald-700 font-bold">A</span>
                    <span className="text-slate-800">{formatBp(activePlasmid.stats.counts.A || 0)}</span>
                  </div>
                  <div className="flex justify-between rounded-lg bg-blue-50 border border-blue-100 px-3 py-1.5">
                    <span className="text-blue-700 font-bold">C</span>
                    <span className="text-slate-800">{formatBp(activePlasmid.stats.counts.C || 0)}</span>
                  </div>
                  <div className="flex justify-between rounded-lg bg-amber-50 border border-amber-100 px-3 py-1.5">
                    <span className="text-amber-700 font-bold">G</span>
                    <span className="text-slate-800">{formatBp(activePlasmid.stats.counts.G || 0)}</span>
                  </div>
                  <div className="flex justify-between rounded-lg bg-rose-50 border border-rose-100 px-3 py-1.5">
                    <span className="text-rose-700 font-bold">T</span>
                    <span className="text-slate-800">{formatBp(activePlasmid.stats.counts.T || 0)}</span>
                  </div>
                </div>
              </div>
            )}

            {/* Quick Gene / Component List with Descriptions */}
            {activePlasmid.features.length > 0 && (
              <div className="rounded-xl border border-blue-100 bg-white p-4 space-y-2.5 shadow-sm">
                <div className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-slate-500">
                  <Tag className="h-3.5 w-3.5 text-blue-500" />
                  <span>Components in Construct</span>
                </div>
                <div className="space-y-2 max-h-56 overflow-y-auto pr-1">
                  {activePlasmid.features.map((f) => (
                    <button
                      key={`prop-comp-${f.id}`}
                      type="button"
                      onClick={() => setSelectedFeatureId(f.id)}
                      className="w-full rounded-lg border border-slate-100 bg-slate-50/70 p-2.5 text-left hover:border-blue-200 hover:bg-blue-50/50 transition-colors"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-2 min-w-0">
                          <span
                            className="h-2.5 w-2.5 shrink-0 rounded-full"
                            style={{ backgroundColor: getFeatureColor(f.feature_type, f.color) }}
                          />
                          <span className="font-semibold text-slate-900 truncate">{f.name}</span>
                        </div>
                        <span className="text-[10px] font-mono text-slate-500 shrink-0">
                          {formatBp(f.start)}–{formatBp(f.end)}
                        </span>
                      </div>
                      <div className="mt-1 text-[11px] leading-snug text-slate-500">
                        <span className="font-medium text-blue-700">{f.feature_type}</span>
                        {f.notes ? ` · ${f.notes}` : ` · ${getFeatureTypeDescription(f.feature_type)}`}
                      </div>
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        ) : null}
      </div>
    </aside>
  );
};
