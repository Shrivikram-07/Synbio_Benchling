import React, { useState } from 'react';
import { Download, Paperclip, Trash2, Upload } from 'lucide-react';
import { NotebookAttachment } from '../types/notebook';
import { notebookApi } from '../services/notebookApi';

interface AttachmentPanelProps {
  entryId: string;
  attachments: NotebookAttachment[];
  locked: boolean;
  canDelete: boolean;
  onChanged: () => Promise<void>;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export const AttachmentPanel: React.FC<AttachmentPanelProps> = ({
  entryId,
  attachments,
  locked,
  canDelete,
  onChanged,
}) => {
  const [description, setDescription] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      await notebookApi.uploadAttachment(entryId, file, description.trim() || undefined);
      setDescription('');
      e.target.value = '';
      await onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Upload failed');
    } finally {
      setBusy(false);
    }
  };

  const handleDelete = async (id: string) => {
    setError(null);
    try {
      await notebookApi.deleteAttachment(entryId, id);
      await onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Delete failed');
    }
  };

  return (
    <div className="space-y-3 text-xs">
      {error && (
        <div className="rounded border border-red-200 bg-red-50 px-3 py-2 text-red-700">{error}</div>
      )}

      {!locked && (
        <div className="flex flex-wrap items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 p-3">
          <input
            type="text"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Attachment description (optional, e.g. 1% agarose gel)"
            className="min-w-[200px] flex-1 rounded border border-slate-300 bg-white px-2.5 py-1.5"
          />
          <label className="inline-flex cursor-pointer items-center gap-1.5 rounded bg-blue-700 px-3 py-1.5 font-semibold text-white hover:bg-blue-800">
            <Upload className="h-3.5 w-3.5" />
            <span>{busy ? 'Uploading…' : 'Upload File'}</span>
            <input
              type="file"
              disabled={busy}
              onChange={handleFile}
              accept=".png,.jpg,.jpeg,.gif,.webp,.pdf,.csv,.tsv,.txt,.md,.json,.gb,.gbk,.fa,.fasta"
              className="hidden"
            />
          </label>
        </div>
      )}

      {attachments.length === 0 ? (
        <div className="rounded-lg border border-dashed border-slate-300 bg-slate-50 px-4 py-5 text-center text-slate-500">
          No attachments uploaded (gel images, PDFs, CSVs, GenBank/FASTA files).
        </div>
      ) : (
        <div className="divide-y divide-slate-100 rounded-lg border border-slate-200 bg-white">
          {attachments.map((att) => (
            <div key={att.id} className="flex items-center justify-between gap-3 px-3 py-2.5">
              <div className="flex min-w-0 items-center gap-2.5">
                <Paperclip className="h-3.5 w-3.5 shrink-0 text-slate-400" />
                <div className="min-w-0">
                  <div className="truncate font-semibold text-slate-800">{att.original_filename}</div>
                  <div className="text-[10px] text-slate-500">
                    {att.attachment_kind} · {formatBytes(att.size_bytes)}
                    {att.description ? ` · ${att.description}` : ''}
                  </div>
                </div>
              </div>
              <div className="flex shrink-0 items-center gap-1">
                <button
                  type="button"
                  onClick={() => notebookApi.downloadAttachment(entryId, att.id, att.original_filename)}
                  className="rounded p-1.5 text-slate-500 hover:bg-blue-50 hover:text-blue-700"
                  title="Download attachment"
                >
                  <Download className="h-3.5 w-3.5" />
                </button>
                {canDelete && (
                  <button
                    type="button"
                    onClick={() => handleDelete(att.id)}
                    className="rounded p-1.5 text-slate-400 hover:bg-red-50 hover:text-red-600"
                    title="Delete attachment"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
