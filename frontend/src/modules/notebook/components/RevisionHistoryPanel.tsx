import React, { useState } from 'react';
import { History, RotateCcw } from 'lucide-react';
import { EntryVersionSummary } from '../types/notebook';
import { notebookApi } from '../services/notebookApi';

interface RevisionHistoryPanelProps {
  entryId: string;
  versions: EntryVersionSummary[];
  locked: boolean;
  onRestored: () => Promise<void>;
}

export const RevisionHistoryPanel: React.FC<RevisionHistoryPanelProps> = ({
  entryId,
  versions,
  locked,
  onRestored,
}) => {
  const [busyVer, setBusyVer] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleRestore = async (versionNumber: number) => {
    setBusyVer(versionNumber);
    setError(null);
    try {
      await notebookApi.restoreVersion(entryId, versionNumber);
      await onRestored();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Restore failed');
    } finally {
      setBusyVer(null);
    }
  };

  return (
    <div className="space-y-2 text-xs">
      <div className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-slate-500">
        <History className="h-3.5 w-3.5 text-blue-600" />
        Revision History ({versions.length})
      </div>
      {error && (
        <div className="rounded border border-red-200 bg-red-50 px-2.5 py-1.5 text-red-700">{error}</div>
      )}
      <div className="divide-y divide-slate-100 rounded-lg border border-slate-200 bg-white">
        {versions.map((v, idx) => (
          <div key={v.id} className="flex items-start justify-between gap-2 px-3 py-2">
            <div className="min-w-0">
              <div className="flex items-center gap-1.5">
                <span className="font-mono font-bold text-slate-800">v{v.version_number}</span>
                <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[9px] font-semibold uppercase text-slate-600">
                  {v.status_snapshot}
                </span>
              </div>
              <div className="truncate text-[11px] text-slate-600">
                {v.change_description || v.title_snapshot}
              </div>
              {v.created_at && (
                <div className="text-[10px] text-slate-400">
                  {new Date(v.created_at).toLocaleString()}
                </div>
              )}
            </div>
            {!locked && idx > 0 && (
              <button
                type="button"
                disabled={busyVer === v.version_number}
                onClick={() => handleRestore(v.version_number)}
                className="inline-flex shrink-0 items-center gap-1 rounded border border-slate-300 bg-white px-2 py-1 text-[10px] font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                title="Restore this revision as a new version"
              >
                <RotateCcw className="h-2.5 w-2.5" />
                Restore
              </button>
            )}
          </div>
        ))}
      </div>
    </div>
  );
};
