import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  Copy,
  Loader2,
  RefreshCw,
  Save,
  X,
} from 'lucide-react';
import {
  ENTRY_STATUS_LABELS,
  ENTRY_TYPE_LABELS,
  EntryStatus,
  NotebookContent,
  NotebookEntryDetail,
} from '../types/notebook';
import { notebookApi } from '../services/notebookApi';
import { ScientificRecordLinks } from './ScientificRecordLinks';
import { ExperimentResultsPanel } from './ExperimentResultsPanel';
import { AttachmentPanel } from './AttachmentPanel';
import { RevisionHistoryPanel } from './RevisionHistoryPanel';

interface NotebookEntryEditorProps {
  entry: NotebookEntryDetail;
  onEntryUpdated: (updated: NotebookEntryDetail) => void;
  onReloadEntry: () => Promise<void>;
  onClose: () => void;
  onOpenRegistryEntity: (registryId: string) => void;
  onOpenSequenceRevision: (sequenceId: string, versionNumber?: number | null) => void;
}

const STATUS_BADGE: Record<EntryStatus, string> = {
  draft: 'bg-slate-100 text-slate-700 border-slate-200',
  in_progress: 'bg-blue-50 text-blue-700 border-blue-200',
  completed: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  reviewed: 'bg-indigo-50 text-indigo-700 border-indigo-200',
  archived: 'bg-amber-50 text-amber-700 border-amber-200',
};

export const NotebookEntryEditor: React.FC<NotebookEntryEditorProps> = ({
  entry,
  onEntryUpdated,
  onReloadEntry,
  onClose,
  onOpenRegistryEntity,
  onOpenSequenceRevision,
}) => {
  const [title, setTitle] = useState(entry.title);
  const [summary, setSummary] = useState(entry.summary || '');
  const [content, setContent] = useState<NotebookContent>(entry.content || {});
  const [lockVersion, setLockVersion] = useState(entry.lock_version);
  const [saveState, setSaveState] = useState<'idle' | 'dirty' | 'saving' | 'saved' | 'error'>('idle');
  const [lastSavedAt, setLastSavedAt] = useState<Date | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [activeSection, setActiveSection] = useState<'body' | 'results' | 'attachments'>('body');

  const debounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const entryIdRef = useRef(entry.id);
  const locked = entry.status === 'reviewed' || entry.status === 'archived';
  const canDeleteChildren = entry.status !== 'completed' && !locked;

  // Sync editor state when switching to a different entry
  useEffect(() => {
    if (entryIdRef.current !== entry.id) {
      entryIdRef.current = entry.id;
      setTitle(entry.title);
      setSummary(entry.summary || '');
      setContent(entry.content || {});
      setLockVersion(entry.lock_version);
      setSaveState('idle');
      setSaveError(null);
    } else {
      setLockVersion(entry.lock_version);
    }
  }, [entry]);

  const persistSave = useCallback(
    async (createVersion = false, changeDesc?: string) => {
      if (locked) return;
      setSaveState('saving');
      setSaveError(null);
      try {
        const updated = await notebookApi.updateEntry(entry.entry_code, {
          title: title.trim() || entry.title,
          summary,
          content,
          expected_lock_version: lockVersion,
          create_version: createVersion,
          change_description: changeDesc,
        });
        setLockVersion(updated.lock_version);
        setSaveState('saved');
        setLastSavedAt(new Date());
        onEntryUpdated(updated);
      } catch (err) {
        setSaveState('error');
        setSaveError(err instanceof Error ? err.message : 'Autosave failed');
      }
    },
    [entry.entry_code, entry.title, title, summary, content, lockVersion, locked, onEntryUpdated]
  );

  // Debounced autosave (1.2s after last edit; does NOT spam entry_versions)
  useEffect(() => {
    if (saveState !== 'dirty' || locked) return;
    if (debounceRef.current) clearTimeout(debounceRef.current);
    debounceRef.current = setTimeout(() => {
      persistSave(false);
    }, 1200);
    return () => {
      if (debounceRef.current) clearTimeout(debounceRef.current);
    };
  }, [title, summary, content, saveState, locked, persistSave]);

  const markDirty = () => {
    if (!locked) setSaveState('dirty');
  };

  const updateField = (key: keyof NotebookContent, val: string) => {
    setContent((prev) => ({ ...prev, [key]: val }));
    markDirty();
  };

  const handleComplete = async () => {
    if (debounceRef.current) clearTimeout(debounceRef.current);
    if (saveState === 'dirty') await persistSave(false);
    try {
      const updated = await notebookApi.completeEntry(entry.entry_code);
      setLockVersion(updated.lock_version);
      onEntryUpdated(updated);
    } catch (err) {
      setSaveError(err instanceof Error ? err.message : 'Failed to complete entry');
    }
  };

  const handleDuplicate = async () => {
    try {
      const dup = await notebookApi.duplicateEntry(entry.entry_code);
      onEntryUpdated(dup);
    } catch (err) {
      setSaveError(err instanceof Error ? err.message : 'Failed to duplicate entry');
    }
  };

  return (
    <div className="flex h-full w-full overflow-hidden bg-white">
      {/* Main Editor Column */}
      <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
        {/* Top Entry Header */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-5 py-3">
          <div className="flex min-w-0 items-center gap-2">
            <span className="rounded border border-slate-200 bg-slate-100 px-2 py-0.5 font-mono text-[11px] font-bold text-slate-800">
              {entry.entry_code}
            </span>
            <span className="rounded border border-blue-200 bg-blue-50 px-2 py-0.5 text-[10px] font-bold uppercase text-blue-700">
              {ENTRY_TYPE_LABELS[entry.entry_type]}
            </span>
            <span className={`rounded border px-2 py-0.5 text-[10px] font-bold uppercase ${STATUS_BADGE[entry.status]}`}>
              {ENTRY_STATUS_LABELS[entry.status]}
            </span>

            {/* Autosave indicator */}
            <div className="ml-2 flex items-center gap-1 text-[11px] text-slate-500">
              {saveState === 'saving' && (
                <>
                  <Loader2 className="h-3 w-3 animate-spin text-blue-600" />
                  <span>Saving…</span>
                </>
              )}
              {saveState === 'saved' && lastSavedAt && (
                <>
                  <Check className="h-3 w-3 text-emerald-600" />
                  <span>Saved {lastSavedAt.toLocaleTimeString()}</span>
                </>
              )}
              {saveState === 'dirty' && <span className="text-amber-600">Unsaved changes</span>}
              {saveState === 'error' && (
                <button
                  type="button"
                  onClick={() => persistSave(false)}
                  className="inline-flex items-center gap-1 font-semibold text-red-600 hover:underline"
                >
                  <AlertTriangle className="h-3 w-3" />
                  Retry save
                </button>
              )}
            </div>
          </div>

          <div className="flex items-center gap-1.5">
            {!locked && (
              <>
                <button
                  type="button"
                  onClick={() => persistSave(true, 'Manual checkpoint snapshot')}
                  className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2.5 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                  title="Save an immutable revision checkpoint"
                >
                  <Save className="h-3.5 w-3.5" />
                  Checkpoint
                </button>
                {entry.status !== 'completed' && (
                  <button
                    type="button"
                    onClick={handleComplete}
                    className="inline-flex items-center gap-1 rounded bg-emerald-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-emerald-700"
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    Complete
                  </button>
                )}
              </>
            )}
            <button
              type="button"
              onClick={handleDuplicate}
              className="rounded border border-slate-300 bg-white p-1.5 text-slate-600 hover:bg-slate-50"
              title="Duplicate entry"
            >
              <Copy className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={onReloadEntry}
              className="rounded border border-slate-300 bg-white p-1.5 text-slate-600 hover:bg-slate-50"
              title="Reload from server"
            >
              <RefreshCw className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={onClose}
              className="rounded p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
              title="Back to list"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {saveError && (
          <div className="mx-5 mt-3 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
            {saveError}
          </div>
        )}

        {/* Sub-navigation Tabs */}
        <div className="flex gap-1 border-b border-slate-200 bg-slate-50/70 px-5 pt-2 text-xs">
          {[
            { id: 'body' as const, label: 'Lab Notes' },
            { id: 'results' as const, label: `Results (${entry.results.length})` },
            { id: 'attachments' as const, label: `Attachments (${entry.attachments.length})` },
          ].map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => setActiveSection(t.id)}
              className={`rounded-t-md border px-3 py-1.5 font-semibold transition-colors ${
                activeSection === t.id
                  ? 'border-slate-200 border-b-white bg-white text-blue-700 -mb-px'
                  : 'border-transparent text-slate-600 hover:text-slate-900'
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>

        {/* Body Content */}
        <div className="flex-1 overflow-y-auto px-6 py-5 space-y-4">
          {activeSection === 'body' && (
            <>
              <input
                type="text"
                disabled={locked}
                value={title}
                onChange={(e) => { setTitle(e.target.value); markDirty(); }}
                placeholder="Experiment title…"
                className="w-full border-b border-transparent bg-transparent text-xl font-bold text-slate-900 focus:border-blue-300 focus:outline-none disabled:opacity-80"
              />
              <textarea
                disabled={locked}
                value={summary}
                onChange={(e) => { setSummary(e.target.value); markDirty(); }}
                rows={2}
                placeholder="Concise summary of goal & key outcome…"
                className="w-full rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-700 focus:border-blue-400 focus:bg-white focus:outline-none disabled:opacity-75"
              />

              {entry.protocol && (
                <div className="rounded-lg border border-blue-200 bg-blue-50/40 p-3 text-xs space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-blue-800">
                      Protocol: {entry.protocol.protocol_code} — {entry.protocol.name}
                    </span>
                    <span className="font-mono text-[10px] font-semibold text-blue-700">
                      Pinned v{entry.protocol.version_used ?? 1}
                      {entry.protocol.current_version > (entry.protocol.version_used ?? 1)
                        ? ` (latest v${entry.protocol.current_version})`
                        : ''}
                    </span>
                  </div>
                  {Array.isArray(entry.protocol.content_snapshot?.steps) &&
                    entry.protocol.content_snapshot.steps.length > 0 && (
                      <ol className="list-decimal space-y-0.5 pl-5 text-[11px] text-slate-700">
                        {(entry.protocol.content_snapshot.steps as string[]).map((step, i) => (
                          <li key={i}>{step}</li>
                        ))}
                      </ol>
                    )}
                </div>
              )}

              {(
                [
                  { key: 'objectives', label: 'Objectives & Hypothesis', placeholder: 'State the scientific question and expected outcome…' },
                  { key: 'methods', label: 'Methods & Conditions', placeholder: 'Record reagents, concentrations, cycling conditions, buffers…' },
                  { key: 'observations', label: 'Experimental Observations', placeholder: 'Chronological notes, deviations, anomalies…' },
                  { key: 'conclusions', label: 'Conclusions & Next Steps', placeholder: 'Interpretation grounded in recorded results…' },
                ] as const
              ).map((sec) => (
                <div key={sec.key} className="space-y-1">
                  <label className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
                    {sec.label}
                  </label>
                  <textarea
                    disabled={locked}
                    rows={4}
                    value={(content[sec.key] as string) || ''}
                    onChange={(e) => updateField(sec.key, e.target.value)}
                    placeholder={sec.placeholder}
                    className="w-full rounded-md border border-slate-200 bg-white px-3 py-2 text-xs leading-relaxed text-slate-800 focus:border-blue-400 focus:outline-none disabled:bg-slate-50"
                  />
                </div>
              ))}
            </>
          )}

          {activeSection === 'results' && (
            <ExperimentResultsPanel
              entryId={entry.entry_code}
              results={entry.results}
              locked={locked}
              canDelete={canDeleteChildren}
              onChanged={onReloadEntry}
            />
          )}

          {activeSection === 'attachments' && (
            <AttachmentPanel
              entryId={entry.entry_code}
              attachments={entry.attachments}
              locked={locked}
              canDelete={canDeleteChildren}
              onChanged={onReloadEntry}
            />
          )}
        </div>
      </div>

      {/* Right Metadata, Links & Revision Sidebar */}
      <aside className="w-80 shrink-0 overflow-y-auto border-l border-slate-200 bg-slate-50/50 p-4 space-y-5 text-xs">
        <div className="space-y-1.5 rounded-lg border border-slate-200 bg-white p-3">
          <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Record Metadata</div>
          <div className="flex justify-between">
            <span className="text-slate-500">Project</span>
            <span className="font-semibold text-slate-800">{entry.project?.name || entry.project_id}</span>
          </div>
          <div className="flex justify-between">
            <span className="text-slate-500">Author</span>
            <span className="font-semibold text-slate-800">{entry.author?.display_name || entry.author_id}</span>
          </div>
          <div className="flex justify-between">
            <span className="text-slate-500">Lock Version</span>
            <span className="font-mono text-slate-700">#{entry.lock_version}</span>
          </div>
        </div>

        <div className="space-y-2">
          <div className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
            Scientific Record Links
          </div>
          <ScientificRecordLinks
            entryId={entry.entry_code}
            links={entry.links}
            locked={locked}
            onChanged={onReloadEntry}
            onOpenRegistryEntity={onOpenRegistryEntity}
            onOpenSequenceRevision={onOpenSequenceRevision}
          />
        </div>

        <RevisionHistoryPanel
          entryId={entry.entry_code}
          versions={entry.versions}
          locked={locked}
          onRestored={onReloadEntry}
        />
      </aside>
    </div>
  );
};
