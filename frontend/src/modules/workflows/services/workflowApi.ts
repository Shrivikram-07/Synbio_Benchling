import { useAuthStore } from '../../../store/authStore';
import { apiUrl } from '../../../services/apiBase';
import {
  WorkflowCategory,
  WorkflowDefinition,
  WorkflowGraph,
  WorkflowLink,
  WorkflowRun,
  WorkflowTask,
  WorkflowTaskEvent,
  WorkflowTemplate,
} from '../types/workflow';

const API_BASE = apiUrl('/api/workflows');

function authHeaders(extra?: Record<string, string>): Record<string, string> {
  const token = useAuthStore.getState().token;
  const h: Record<string, string> = { ...(extra || {}) };
  if (token) h.Authorization = `Bearer ${token}`;
  return h;
}

async function parseError(res: Response, fallback: string): Promise<Error> {
  const body = await res.json().catch(() => null);
  if (res.status === 401) useAuthStore.getState().logout();
  const msg = body?.detail || fallback;
  return new Error(typeof msg === 'string' ? msg : JSON.stringify(msg));
}

export const workflowApi = {
  async listTemplates(): Promise<WorkflowTemplate[]> {
    const res = await fetch(`${API_BASE}/templates`, { headers: authHeaders() });
    if (!res.ok) throw await parseError(res, 'Failed to load templates');
    return res.json();
  },

  async validateDefinition(definition: WorkflowDefinition): Promise<{ valid: boolean; errors: string[]; execution_order: string[] }> {
    const res = await fetch(`${API_BASE}/templates/validate`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(definition),
    });
    if (!res.ok) throw await parseError(res, 'Validation failed');
    return res.json();
  },

  async createTemplate(payload: {
    name: string;
    description?: string;
    category: WorkflowCategory;
    project_id?: string | null;
    definition: WorkflowDefinition;
  }): Promise<WorkflowTemplate> {
    const res = await fetch(`${API_BASE}/templates`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw await parseError(res, 'Failed to create template');
    return res.json();
  },

  async duplicateTemplate(id: string): Promise<WorkflowTemplate> {
    const res = await fetch(`${API_BASE}/templates/${encodeURIComponent(id)}/duplicate`, {
      method: 'POST',
      headers: authHeaders(),
    });
    if (!res.ok) throw await parseError(res, 'Failed to duplicate template');
    return res.json();
  },

  async archiveTemplate(id: string): Promise<WorkflowTemplate> {
    const res = await fetch(`${API_BASE}/templates/${encodeURIComponent(id)}/archive`, {
      method: 'POST',
      headers: authHeaders(),
    });
    if (!res.ok) throw await parseError(res, 'Failed to archive template');
    return res.json();
  },

  async listRuns(): Promise<WorkflowRun[]> {
    const res = await fetch(`${API_BASE}/runs`, { headers: authHeaders() });
    if (!res.ok) throw await parseError(res, 'Failed to load workflow runs');
    return res.json();
  },

  async createRun(payload: {
    project_id: string;
    workflow_template_id: string;
    name: string;
    description?: string;
    auto_start?: boolean;
  }): Promise<WorkflowRun> {
    const res = await fetch(`${API_BASE}/runs`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw await parseError(res, 'Failed to create workflow run');
    return res.json();
  },

  async getRun(runId: string): Promise<WorkflowRun> {
    const res = await fetch(`${API_BASE}/runs/${encodeURIComponent(runId)}`, { headers: authHeaders() });
    if (!res.ok) throw await parseError(res, 'Failed to load run');
    return res.json();
  },

  async getRunTasks(runId: string): Promise<WorkflowTask[]> {
    const res = await fetch(`${API_BASE}/runs/${encodeURIComponent(runId)}/tasks`, { headers: authHeaders() });
    if (!res.ok) throw await parseError(res, 'Failed to load tasks');
    return res.json();
  },

  async getRunGraph(runId: string): Promise<WorkflowGraph> {
    const res = await fetch(`${API_BASE}/runs/${encodeURIComponent(runId)}/graph`, { headers: authHeaders() });
    if (!res.ok) throw await parseError(res, 'Failed to load workflow graph');
    return res.json();
  },

  async runAction(runId: string, action: 'start' | 'pause' | 'resume' | 'complete' | 'cancel', body?: Record<string, unknown>): Promise<WorkflowRun> {
    const res = await fetch(`${API_BASE}/runs/${encodeURIComponent(runId)}/${action}`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: body ? JSON.stringify(body) : undefined,
    });
    if (!res.ok) throw await parseError(res, `Failed to ${action} run`);
    return res.json();
  },

  async taskAction(taskId: string, action: 'start' | 'complete' | 'skip' | 'fail' | 'retry', body?: Record<string, unknown>): Promise<WorkflowTask> {
    const res = await fetch(`${API_BASE}/tasks/${encodeURIComponent(taskId)}/${action}`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(body || {}),
    });
    if (!res.ok) throw await parseError(res, `Failed to ${action} task`);
    return res.json();
  },

  async addTaskLink(taskId: string, payload: Record<string, unknown>): Promise<WorkflowLink> {
    const res = await fetch(`${API_BASE}/tasks/${encodeURIComponent(taskId)}/links`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw await parseError(res, 'Failed to link scientific record');
    return res.json();
  },

  async getTaskHistory(taskId: string): Promise<WorkflowTaskEvent[]> {
    const res = await fetch(`${API_BASE}/tasks/${encodeURIComponent(taskId)}/history`, { headers: authHeaders() });
    if (!res.ok) throw await parseError(res, 'Failed to load task history');
    return res.json();
  },

  async executeTaskEngine(
    taskId: string,
    engine: 'primer-design' | 'restriction-analysis' | 'pcr' | 'assembly',
    payload: Record<string, unknown>
  ): Promise<Record<string, unknown>> {
    const res = await fetch(`${API_BASE}/tasks/${encodeURIComponent(taskId)}/execute/${engine}`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw await parseError(res, `Failed to execute ${engine}`);
    return res.json();
  },
};
