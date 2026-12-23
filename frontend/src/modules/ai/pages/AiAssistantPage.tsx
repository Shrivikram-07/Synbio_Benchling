import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  ExternalLink,
  Info,
  Loader2,
  Send,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import { useRegistryStore } from '../../../store/registryStore';
import { aiApi, AiAskResponse, AiCitation, AiStatus } from '../services/aiApi';

interface AiAssistantPageProps {
  onOpenRegistryEntity: (registryId: string) => void;
  onOpenSequenceRevision: (sequenceId: string, versionNumber?: number | null) => void;
  onOpenNotebookEntry: (entryCode: string) => void;
  onOpenSample: (sampleCode: string) => void;
  onOpenWorkflows: (runCode?: string) => void;
}

const EXAMPLE_QUESTIONS = [
  'What constructs have I registered in this project?',
  'Which samples are currently available in this project?',
  'Show workflow runs that failed validation.',
  'Summarize my latest completed experiments.',
  'Show the provenance of PLS-00001.',
];

export const AiAssistantPage: React.FC<AiAssistantPageProps> = ({
  onOpenRegistryEntity,
  onOpenSequenceRevision,
  onOpenNotebookEntry,
  onOpenSample,
  onOpenWorkflows,
}) => {
  const { projects, loadBootstrap } = useRegistryStore();
  const [status, setStatus] = useState<AiStatus | null>(null);
  const [projectId, setProjectId] = useState('');
  const [question, setQuestion] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [history, setHistory] = useState<AiAskResponse[]>([]);

  useEffect(() => {
    loadBootstrap();
    aiApi.getStatus().then(setStatus).catch(() => setStatus(null));
  }, [loadBootstrap]);

  const submitQuestion = async (qText?: string) => {
    const q = (qText ?? question).trim();
    if (!q || loading) return;
    setLoading(true);
    setError(null);
    try {
      const resp = await aiApi.ask(q, projectId || undefined, 15);
      setHistory((prev) => [resp, ...prev]);
      if (!qText) setQuestion('');
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Assistant request failed');
    } finally {
      setLoading(false);
    }
  };

  const openCitation = (c: AiCitation) => {
    if (c.record_type === 'registry_entity') {
      onOpenRegistryEntity(c.code || c.record_id);
    } else if (c.record_type === 'sequence') {
      onOpenSequenceRevision(c.record_id, null);
    } else if (c.record_type === 'sequence_revision') {
      const seqId = typeof c.metadata.sequence_id === 'string' ? c.metadata.sequence_id : c.record_id;
      const ver = typeof c.metadata.version_number === 'number' ? c.metadata.version_number : null;
      onOpenSequenceRevision(seqId, ver);
    } else if (c.record_type === 'sample') {
      onOpenSample(c.code || c.record_id);
    } else if (c.record_type === 'notebook_entry' || c.record_type === 'experiment_result') {
      onOpenNotebookEntry(c.code || '');
    } else if (c.record_type === 'workflow_run') {
      onOpenWorkflows(c.code || c.record_id);
    } else if (c.record_type === 'workflow_task') {
      onOpenWorkflows(typeof c.metadata.workflow_run_id === 'string' ? c.metadata.workflow_run_id : undefined);
    } else if (c.record_type === 'protocol') {
      onOpenNotebookEntry('');
    }
  };

  return (
    <div className="flex h-full w-full min-w-0 flex-col overflow-hidden bg-[var(--sx-canvas)]">
      <div className="sx-header">
        <div className="flex min-w-0 items-center gap-3">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-blue-200 bg-blue-50 text-blue-700">
            <Sparkles className="h-4.5 w-4.5" />
          </div>
          <div className="min-w-0">
            <h1 className="text-base font-bold tracking-tight text-slate-900">
              Grounded Scientific AI Assistant
            </h1>
            <p className="truncate text-xs text-slate-500">
              Retrieval-grounded Q&amp;A strictly scoped to your authorized SynDatax records with explicit citations
            </p>
          </div>
        </div>

        <select
          value={projectId}
          onChange={(e) => setProjectId(e.target.value)}
          className="sx-input w-auto min-w-[180px] py-1.5"
        >
          <option value="">All Accessible Projects</option>
          {projects.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </select>
      </div>

      <div className="flex-1 overflow-auto p-4 sm:p-6">
        <div className="mx-auto max-w-4xl space-y-5">
          {status && (
            <div
              className={`flex items-start gap-2.5 rounded-xl border px-4 py-3 text-xs ${
                status.enabled
                  ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
                  : 'border-amber-200 bg-amber-50 text-amber-800'
              }`}
            >
              {status.enabled ? (
                <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0" />
              ) : (
                <Info className="mt-0.5 h-4 w-4 shrink-0" />
              )}
              <div>
                <span className="font-semibold">
                  {status.enabled ? 'LLM Provider Connected' : 'Retrieval-Only Mode'}
                </span>{' '}
                — {status.message}
              </div>
            </div>
          )}

          {/* Input Card */}
          <div className="rounded-lg border border-slate-200 bg-white p-4">
            <div className="flex gap-2">
              <input
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && submitQuestion()}
                placeholder="Ask about registered constructs, sequence revisions, samples, protocols, experiments, or workflows…"
                className="flex-1 rounded-md border border-slate-300 px-3 py-2 text-xs text-slate-800"
              />
              <button
                type="button"
                onClick={() => submitQuestion()}
                disabled={loading || question.trim().length < 2}
                className="flex items-center gap-1.5 rounded-md bg-blue-700 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-800 disabled:opacity-60"
              >
                {loading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Send className="h-3.5 w-3.5" />}
                Ask
              </button>
            </div>
            <div className="mt-3 flex flex-wrap gap-1.5">
              {EXAMPLE_QUESTIONS.map((q) => (
                <button
                  key={q}
                  type="button"
                  onClick={() => submitQuestion(q)}
                  className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-[11px] text-slate-600 hover:border-blue-300 hover:bg-blue-50 hover:text-blue-700"
                >
                  {q}
                </button>
              ))}
            </div>
            <p className="mt-2.5 text-[10px] text-slate-400">
              AI responses are retrieval-assisted summaries of stored records, not validated experimental recommendations. Retrieved document text is treated strictly as untrusted data.
            </p>
          </div>

          {error && (
            <div className="rounded-md border border-red-200 bg-red-50 px-4 py-2.5 text-xs text-red-700">
              {error}
            </div>
          )}

          {/* Responses */}
          {history.length === 0 && !loading && (
            <div className="rounded-lg border border-dashed border-slate-300 bg-white py-12 text-center text-xs text-slate-500">
              Ask a question above to retrieve and inspect grounded SynDatax records with citations.
            </div>
          )}

          {history.map((item, idx) => (
            <div key={idx} className="space-y-3 rounded-lg border border-slate-200 bg-white p-5">
              <div className="flex items-start justify-between gap-3">
                <h2 className="text-sm font-bold text-slate-900">{item.question}</h2>
                <span className="shrink-0 rounded border border-slate-200 bg-slate-50 px-2 py-0.5 font-mono text-[10px] uppercase text-slate-600">
                  {item.mode === 'llm_grounded' ? `LLM · ${item.model}` : 'Retrieval-Only'}
                </span>
              </div>

              {item.insufficient_evidence && (
                <div className="flex items-center gap-2 rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
                  <AlertTriangle className="h-4 w-4 shrink-0" />
                  Insufficient evidence in authorized records.
                </div>
              )}

              {item.warning && (
                <div className="rounded-md border border-slate-200 bg-slate-50 px-3 py-1.5 text-[11px] text-slate-600">
                  {item.warning}
                </div>
              )}

              <div className="whitespace-pre-wrap text-xs leading-relaxed text-slate-700">{item.answer}</div>

              {item.citations.length > 0 && (
                <div className="border-t border-slate-100 pt-3">
                  <div className="mb-2 text-[10px] font-bold uppercase tracking-wider text-slate-500">
                    Verified Source Citations ({item.citations.length})
                  </div>
                  <div className="grid gap-2 sm:grid-cols-2">
                    {item.citations.map((c) => (
                      <button
                        key={`${c.citation_key}:${c.record_id}`}
                        type="button"
                        onClick={() => openCitation(c)}
                        className="group flex items-start justify-between gap-2 rounded-md border border-slate-200 bg-slate-50/50 p-2.5 text-left transition-colors hover:border-blue-300 hover:bg-blue-50/40"
                      >
                        <div className="min-w-0">
                          <div className="flex items-center gap-1.5">
                            <span className="rounded bg-blue-700 px-1.5 py-0.5 font-mono text-[9px] font-bold text-white">
                              {c.citation_key}
                            </span>
                            <span className="truncate text-[11px] font-semibold text-slate-800">
                              {c.code ? `${c.code} · ` : ''}{c.title}
                            </span>
                          </div>
                          <div className="mt-0.5 text-[10px] uppercase text-slate-400">
                            {c.record_type.replace('_', ' ')}
                            {c.status ? ` · ${c.status}` : ''}
                          </div>
                          <div className="mt-1 line-clamp-2 text-[11px] text-slate-600">{c.excerpt}</div>
                        </div>
                        <ExternalLink className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-400 group-hover:text-blue-700" />
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
