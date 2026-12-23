import React, { useState } from 'react';
import { useDnaStore } from '../../store/dnaStore';
import { dnaApi } from '../../services/api';
import { downloadAuthenticatedFile } from '../../services/authFetch';
import { Dna, Download, History, Upload, Undo2, Redo2 } from 'lucide-react';
import { formatBp } from '../../utils/dnaUtils';
import { SequenceRevisionsModal } from '../editor/SequenceRevisionsModal';

interface AppHeaderProps {
  onOpenRegistryEntity?: (code: string) => void;
  onOpenNotebookEntry?: (code: string) => void;
  onOpenSample?: (code: string) => void;
  onOpenWorkflowRun?: (runCode: string) => void;
}

export const AppHeader: React.FC<AppHeaderProps> = ({
  onOpenRegistryEntity,
  onOpenNotebookEntry,
  onOpenSample,
  onOpenWorkflowRun,
}) => {
  const [showRevisions, setShowRevisions] = useState(false);
  const {
    plasmids,
    activePlasmidId,
    undoStack,
    redoStack,
    undo,
    redo,
    importFile,
    openSequenceRevision,
  } = useDnaStore();

  const activePlasmid = plasmids.find((p) => p.id === activePlasmidId);

  const handleFileUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      importFile(file);
      e.target.value = '';
    }
  };

  const handleExportGenBank = async () => {
    if (!activePlasmid) return;
    try {
      await downloadAuthenticatedFile(
        dnaApi.getGenBankExportUrl(activePlasmid.id),
        `${activePlasmid.name}.gb`
      );
    } catch (e) {
      alert(e instanceof Error ? e.message : 'GenBank export failed');
    }
  };

  const handleExportFasta = async () => {
    if (!activePlasmid) return;
    try {
      await downloadAuthenticatedFile(
        dnaApi.getFastaExportUrl(activePlasmid.id),
        `${activePlasmid.name}.fasta`
      );
    } catch (e) {
      alert(e instanceof Error ? e.message : 'FASTA export failed');
    }
  };

  return (
    <header className="flex min-h-14 w-full shrink-0 flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-white px-3 py-2 text-slate-800 select-none sm:px-5">
      {/* Brand & Active Document Summary */}
      <div className="flex min-w-0 flex-wrap items-center gap-2.5 sm:gap-3.5">
        <div className="hidden items-center gap-2 sm:flex">
          <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-[#8B5CF6] text-white">
            <Dna className="h-4 w-4" />
          </div>
          <span className="rounded-md border border-[#D6CDEA] bg-[#F0ECFA] px-1.5 py-0.5 text-[10px] font-bold tracking-wider text-[#6D28D9]">
            DNA STUDIO
          </span>
        </div>

        <div className="hidden h-5 w-px bg-slate-200 sm:block" />

        {activePlasmid && (
          <div className="flex min-w-0 flex-wrap items-center gap-2">
            <span className="truncate text-sm font-bold tracking-tight text-slate-900">
              {activePlasmid.name}
            </span>
            <span className="font-mono-sci rounded-full border border-slate-200 bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-700">
              {formatBp(activePlasmid.length)} bp
            </span>
            <span
              className={`rounded-md border px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider ${
                activePlasmid.topology === 'circular'
                  ? 'border-blue-200 bg-blue-50 text-blue-700'
                  : 'border-teal-200 bg-teal-50 text-teal-700'
              }`}
            >
              {activePlasmid.topology}
            </span>
          </div>
        )}
      </div>

      {/* Center Undo / Redo */}
      <div className="flex items-center gap-0.5 rounded-lg border border-slate-200 bg-slate-50 p-0.5">
        <button
          onClick={undo}
          disabled={undoStack.length === 0}
          title="Undo (Ctrl+Z)"
          className="flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium text-slate-600 transition-all hover:bg-white hover:text-blue-700 hover:shadow-xs disabled:pointer-events-none disabled:opacity-35"
        >
          <Undo2 className="h-3.5 w-3.5" />
          <span className="hidden sm:inline">Undo</span>
        </button>
        <div className="h-4 w-px bg-slate-200" />
        <button
          onClick={redo}
          disabled={redoStack.length === 0}
          title="Redo (Ctrl+Y)"
          className="flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium text-slate-600 hover:bg-white hover:text-blue-700 hover:shadow-sm disabled:opacity-35 disabled:pointer-events-none transition-all"
        >
          <Redo2 className="h-3.5 w-3.5" />
          <span>Redo</span>
        </button>
      </div>

      {/* Right Actions: Revisions / Import / Export */}
      <div className="flex items-center gap-2.5">
        {activePlasmid && (
          <button
            type="button"
            onClick={() => setShowRevisions(true)}
            className="flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 transition-colors"
            title="View sequence revision history, diff, and cross-module usage"
          >
            <History className="h-3.5 w-3.5 text-blue-700" />
            <span>Revisions</span>
          </button>
        )}
        <label className="flex cursor-pointer items-center gap-2 rounded-lg border border-red-200 bg-red-50/70 px-3.5 py-1.5 text-xs font-semibold text-red-700 hover:bg-red-100 transition-colors">
          <Upload className="h-3.5 w-3.5" />
          <span>Import File</span>
          <input
            type="file"
            accept=".gb,.gbk,.fa,.fasta,.dna,.txt"
            onChange={handleFileUpload}
            className="hidden"
          />
        </label>

        <div className="relative group">
          <button className="flex items-center gap-2 rounded-lg border border-blue-600 bg-blue-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-blue-700 transition-colors shadow-sm">
            <Download className="h-3.5 w-3.5" />
            <span>Export</span>
          </button>
          <div className="absolute right-0 top-full mt-1.5 hidden w-44 rounded-lg border border-slate-200 bg-white p-1.5 shadow-lg group-hover:block z-50">
            <button
              onClick={handleExportGenBank}
              className="w-full rounded-md px-3 py-2 text-left text-xs font-medium text-slate-700 hover:bg-blue-50 hover:text-blue-700 transition-colors"
            >
              GenBank Format (.gb)
            </button>
            <button
              onClick={handleExportFasta}
              className="w-full rounded-md px-3 py-2 text-left text-xs font-medium text-slate-700 hover:bg-blue-50 hover:text-blue-700 transition-colors"
            >
              FASTA Sequence (.fasta)
            </button>
          </div>
        </div>
      </div>
      {showRevisions && activePlasmid && (
        <SequenceRevisionsModal
          plasmidId={activePlasmid.id}
          plasmidName={activePlasmid.name}
          onClose={() => setShowRevisions(false)}
          onOpenRevision={(ver) => openSequenceRevision(activePlasmid.id, ver)}
          onOpenRegistryEntity={onOpenRegistryEntity}
          onOpenNotebookEntry={onOpenNotebookEntry}
          onOpenSample={onOpenSample}
          onOpenWorkflowRun={onOpenWorkflowRun}
        />
      )}
    </header>
  );
};
