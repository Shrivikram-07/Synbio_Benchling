import { useAuthStore } from '../../../store/authStore';
import { apiUrl } from '../../../services/apiBase';
import {
  EntryStatus,
  EntryType,
  EntryVersionDetail,
  EntryVersionSummary,
  ExperimentResult,
  LinkRelationshipType,
  NotebookAttachment,
  NotebookContent,
  NotebookEntryDetail,
  NotebookEntrySummary,
  NotebookLink,
  Protocol,
  ProtocolStatus,
  ProtocolVersion,
  ResultType,
} from '../types/notebook';

const API_BASE = apiUrl('/api/notebook');

function authHeaders(extra?: Record<string, string>): Record<string, string> {
  const token = useAuthStore.getState().token;
  const headers: Record<string, string> = { ...(extra || {}) };
  if (token) headers.Authorization = `Bearer ${token}`;
  return headers;
}

async function parseError(res: Response, fallback: string): Promise<Error> {
  const body = await res.json().catch(() => null);
  if (res.status === 401) {
    useAuthStore.getState().logout();
  }
  const msg = body?.detail || fallback;
  const err = new Error(typeof msg === 'string' ? msg : JSON.stringify(msg)) as Error & { status?: number };
  err.status = res.status;
  return err;
}

export const notebookApi = {
  // Entries
  async listEntries(params?: {
    project_id?: string;
    q?: string;
    entry_type?: EntryType | '';
    status?: EntryStatus | '';
    linked_entity?: string;
    sort?: string;
    limit?: number;
    offset?: number;
  }): Promise<{ total: number; offset: number; limit: number; items: NotebookEntrySummary[] }> {
    const sp = new URLSearchParams();
    if (params?.project_id) sp.set('project_id', params.project_id);
    if (params?.q) sp.set('q', params.q);
    if (params?.entry_type) sp.set('entry_type', params.entry_type);
    if (params?.status) sp.set('status', params.status);
    if (params?.linked_entity) sp.set('linked_entity', params.linked_entity);
    if (params?.sort) sp.set('sort', params.sort);
    sp.set('limit', String(params?.limit ?? 25));
    sp.set('offset', String(params?.offset ?? 0));
    const res = await fetch(`${API_BASE}/entries?${sp.toString()}`, { headers: authHeaders() });
    if (!res.ok) throw await parseError(res, 'Failed to load notebook entries');
    return res.json();
  },

  async createEntry(payload: {
    project_id: string;
    title: string;
    entry_type: EntryType;
    protocol_id?: string;
    summary?: string;
    content?: NotebookContent;
    initial_entity_id?: string;
    initial_sequence_revision_number?: number;
  }): Promise<NotebookEntryDetail> {
    const res = await fetch(`${API_BASE}/entries`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw await parseError(res, 'Failed to create entry');
    return res.json();
  },

  async getEntry(id: string): Promise<NotebookEntryDetail> {
    const res = await fetch(`${API_BASE}/entries/${encodeURIComponent(id)}`, { headers: authHeaders() });
    if (!res.ok) throw await parseError(res, 'Failed to load entry');
    return res.json();
  },

  async updateEntry(
    id: string,
    payload: {
      title?: string;
      entry_type?: EntryType;
      summary?: string;
      content?: NotebookContent;
      expected_lock_version?: number;
      create_version?: boolean;
      change_description?: string;
    }
  ): Promise<NotebookEntryDetail> {
    const res = await fetch(`${API_BASE}/entries/${encodeURIComponent(id)}`, {
      method: 'PUT',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw await parseError(res, 'Failed to save entry');
    return res.json();
  },

  async updateStatus(id: string, status: EntryStatus, changeDescription?: string): Promise<NotebookEntryDetail> {
    const res = await fetch(`${API_BASE}/entries/${encodeURIComponent(id)}/status`, {
      method: 'PATCH',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ status, change_description: changeDescription }),
    });
    if (!res.ok) throw await parseError(res, 'Failed to update status');
    return res.json();
  },

  async completeEntry(id: string): Promise<NotebookEntryDetail> {
    const res = await fetch(`${API_BASE}/entries/${encodeURIComponent(id)}/complete`, {
      method: 'POST',
      headers: authHeaders(),
    });
    if (!res.ok) throw await parseError(res, 'Failed to complete entry');
    return res.json();
  },

  async duplicateEntry(id: string): Promise<NotebookEntryDetail> {
    const res = await fetch(`${API_BASE}/entries/${encodeURIComponent(id)}/duplicate`, {
      method: 'POST',
      headers: authHeaders(),
    });
    if (!res.ok) throw await parseError(res, 'Failed to duplicate entry');
    return res.json();
  },

  async listVersions(id: string): Promise<EntryVersionSummary[]> {
    const res = await fetch(`${API_BASE}/entries/${encodeURIComponent(id)}/versions`, { headers: authHeaders() });
    if (!res.ok) throw await parseError(res, 'Failed to load revisions');
    return res.json();
  },

  async getVersion(id: string, versionNumber: number): Promise<EntryVersionDetail> {
    const res = await fetch(`${API_BASE}/entries/${encodeURIComponent(id)}/versions/${versionNumber}`, {
      headers: authHeaders(),
    });
    if (!res.ok) throw await parseError(res, 'Failed to load revision');
    return res.json();
  },

  async restoreVersion(id: string, versionNumber: number): Promise<NotebookEntryDetail> {
    const res = await fetch(`${API_BASE}/entries/${encodeURIComponent(id)}/restore/${versionNumber}`, {
      method: 'POST',
      headers: authHeaders(),
    });
    if (!res.ok) throw await parseError(res, 'Failed to restore revision');
    return res.json();
  },

  // Links
  async addLink(
    entryId: string,
    payload: {
      registry_entity_id?: string;
      sample_id?: string;
      sequence_id?: string;
      sequence_revision_number?: number;
      target_entry_id?: string;
      relationship_type: LinkRelationshipType;
      notes?: string;
    }
  ): Promise<NotebookLink> {
    const res = await fetch(`${API_BASE}/entries/${encodeURIComponent(entryId)}/links`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw await parseError(res, 'Failed to add scientific link');
    return res.json();
  },

  async deleteLink(entryId: string, linkId: string): Promise<void> {
    const res = await fetch(
      `${API_BASE}/entries/${encodeURIComponent(entryId)}/links/${encodeURIComponent(linkId)}`,
      { method: 'DELETE', headers: authHeaders() }
    );
    if (!res.ok) throw await parseError(res, 'Failed to remove link');
  },

  // Results
  async addResult(
    entryId: string,
    payload: {
      result_type: ResultType;
      name: string;
      data: Record<string, unknown>;
      unit?: string;
      notes?: string;
      source_reference?: string;
    }
  ): Promise<ExperimentResult> {
    const res = await fetch(`${API_BASE}/entries/${encodeURIComponent(entryId)}/results`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw await parseError(res, 'Failed to record result');
    return res.json();
  },

  async deleteResult(resultId: string): Promise<void> {
    const res = await fetch(`${API_BASE}/results/${encodeURIComponent(resultId)}`, {
      method: 'DELETE',
      headers: authHeaders(),
    });
    if (!res.ok) throw await parseError(res, 'Failed to delete result');
  },

  // Attachments
  async uploadAttachment(entryId: string, file: File, description?: string): Promise<NotebookAttachment> {
    const fd = new FormData();
    fd.append('file', file);
    if (description) fd.append('description', description);
    const res = await fetch(`${API_BASE}/entries/${encodeURIComponent(entryId)}/attachments`, {
      method: 'POST',
      headers: authHeaders(),
      body: fd,
    });
    if (!res.ok) throw await parseError(res, 'Attachment upload failed');
    return res.json();
  },

  async downloadAttachment(entryId: string, attachmentId: string, filename: string): Promise<void> {
    const res = await fetch(
      `${API_BASE}/entries/${encodeURIComponent(entryId)}/attachments/${encodeURIComponent(attachmentId)}/download`,
      { headers: authHeaders() }
    );
    if (!res.ok) throw await parseError(res, 'Download failed');
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },

  async deleteAttachment(entryId: string, attachmentId: string): Promise<void> {
    const res = await fetch(
      `${API_BASE}/entries/${encodeURIComponent(entryId)}/attachments/${encodeURIComponent(attachmentId)}`,
      { method: 'DELETE', headers: authHeaders() }
    );
    if (!res.ok) throw await parseError(res, 'Failed to delete attachment');
  },

  // Protocols
  async listProtocols(params?: { q?: string; status?: ProtocolStatus | '' }): Promise<{ total: number; items: Protocol[] }> {
    const sp = new URLSearchParams();
    if (params?.q) sp.set('q', params.q);
    if (params?.status) sp.set('status', params.status);
    const res = await fetch(`${API_BASE}/protocols?${sp.toString()}`, { headers: authHeaders() });
    if (!res.ok) throw await parseError(res, 'Failed to load protocols');
    return res.json();
  },

  async createProtocol(payload: {
    name: string;
    description?: string;
    category?: string;
    project_id?: string | null;
    status?: ProtocolStatus;
    content?: Record<string, unknown>;
  }): Promise<Protocol> {
    const res = await fetch(`${API_BASE}/protocols`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw await parseError(res, 'Failed to create protocol');
    return res.json();
  },

  async updateProtocol(
    id: string,
    payload: {
      name?: string;
      description?: string;
      category?: string;
      status?: ProtocolStatus;
      content?: Record<string, unknown>;
      change_description?: string;
    }
  ): Promise<Protocol> {
    const res = await fetch(`${API_BASE}/protocols/${encodeURIComponent(id)}`, {
      method: 'PUT',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw await parseError(res, 'Failed to update protocol');
    return res.json();
  },

  async duplicateProtocol(id: string): Promise<Protocol> {
    const res = await fetch(`${API_BASE}/protocols/${encodeURIComponent(id)}/duplicate`, {
      method: 'POST',
      headers: authHeaders(),
    });
    if (!res.ok) throw await parseError(res, 'Failed to duplicate protocol');
    return res.json();
  },

  async archiveProtocol(id: string): Promise<Protocol> {
    const res = await fetch(`${API_BASE}/protocols/${encodeURIComponent(id)}/archive`, {
      method: 'POST',
      headers: authHeaders(),
    });
    if (!res.ok) throw await parseError(res, 'Failed to archive protocol');
    return res.json();
  },

  async listProtocolVersions(id: string): Promise<ProtocolVersion[]> {
    const res = await fetch(`${API_BASE}/protocols/${encodeURIComponent(id)}/versions`, {
      headers: authHeaders(),
    });
    if (!res.ok) throw await parseError(res, 'Failed to load protocol versions');
    return res.json();
  },
};
