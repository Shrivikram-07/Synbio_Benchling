import { authFetch } from '../../../services/authFetch';
import { apiUrl } from '../../../services/apiBase';

export interface AiStatus {
  enabled: boolean;
  provider: string;
  model?: string | null;
  mode: 'llm_grounded' | 'retrieval_only';
  message: string;
}

export interface AiCitation {
  citation_key: string;
  record_type: string;
  record_id: string;
  code?: string | null;
  title: string;
  status?: string | null;
  project_id?: string | null;
  excerpt: string;
  metadata: Record<string, unknown>;
}

export interface AiAskResponse {
  question: string;
  answer: string;
  mode: 'llm_grounded' | 'retrieval_only';
  provider: string;
  model?: string | null;
  insufficient_evidence: boolean;
  project_scope: string[];
  citations: AiCitation[];
  retrieved_count: number;
  warning?: string | null;
}

async function parseError(res: Response, fallback: string): Promise<Error> {
  const err = await res.json().catch(() => null);
  return new Error(typeof err?.detail === 'string' ? err.detail : fallback);
}

export const aiApi = {
  async getStatus(): Promise<AiStatus> {
    const res = await authFetch(apiUrl('/api/ai/status'));
    if (!res.ok) throw await parseError(res, 'Failed to check AI status');
    return res.json();
  },

  async ask(question: string, projectId?: string, maxRecords = 15): Promise<AiAskResponse> {
    const res = await authFetch(apiUrl('/api/ai/ask'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        question,
        project_id: projectId || undefined,
        max_records: maxRecords,
      }),
    });
    if (!res.ok) throw await parseError(res, 'AI assistant request failed');
    return res.json();
  },
};
