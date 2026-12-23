import { authFetch } from '../../../services/authFetch';

export interface ActivityItem {
  record_type: string;
  record_id: string;
  code?: string | null;
  title: string;
  status?: string | null;
  project_id?: string | null;
  actor_id?: string | null;
  timestamp?: string | null;
  detail?: string | null;
}

export interface InsightsDashboard {
  project_id?: string | null;
  accessible_project_count: number;
  total_registry_entities: number;
  total_sequences: number;
  total_sequence_revisions: number;
  total_protocols: number;
  total_notebook_entries: number;
  total_samples: number;
  total_inventory_locations: number;
  total_workflow_templates: number;
  total_workflow_runs: number;
  workflow_runs_by_status: Record<string, number>;
  recent_activity: ActivityItem[];
}

export interface DailyActivityPoint {
  date: string;
  notebook_entries: number;
  workflow_runs: number;
  samples_created: number;
  sequence_revisions: number;
}

export interface RecentRevision {
  id: string;
  sequence_id: string;
  sequence_name: string;
  project_id?: string | null;
  version_number: number;
  length: number;
  operation_description?: string | null;
  created_at?: string | null;
}

export interface ActiveProjectSummary {
  project_id: string;
  project_name: string;
  active_workflows: number;
  total_workflows: number;
  registry_entities: number;
  notebook_entries: number;
  samples: number;
}

export interface InsightsAnalytics {
  project_id?: string | null;
  experiments_by_status: Record<string, number>;
  experiments_by_type: Record<string, number>;
  workflow_runs_by_status: Record<string, number>;
  workflow_completion_rate: number;
  workflow_failure_rate: number;
  task_status_distribution: Record<string, number>;
  registry_by_type: Record<string, number>;
  registry_by_status: Record<string, number>;
  samples_by_status: Record<string, number>;
  samples_by_type: Record<string, number>;
  inventory_locations_total: number;
  inventory_locations_with_samples: number;
  inventory_utilization_percent: number;
  activity_over_time: DailyActivityPoint[];
  recent_sequence_revisions: RecentRevision[];
  projects_with_active_workflows: ActiveProjectSummary[];
}

export interface SearchResultItem {
  record_type: 'registry_entity' | 'sequence' | 'sample' | 'notebook_entry' | 'protocol' | 'workflow_run';
  id: string;
  code?: string | null;
  title: string;
  summary?: string | null;
  status?: string | null;
  subtype?: string | null;
  project_id?: string | null;
  updated_at?: string | null;
  metadata: Record<string, unknown>;
}

export interface UnifiedSearchResponse {
  query: string;
  total: number;
  limit: number;
  offset: number;
  results: SearchResultItem[];
}

export interface ProvenanceNode {
  node_id: string;
  record_type: string;
  record_id: string;
  code?: string | null;
  label: string;
  status?: string | null;
  project_id?: string | null;
  metadata: Record<string, unknown>;
}

export interface ProvenanceEdge {
  edge_id: string;
  source_node_id: string;
  target_node_id: string;
  relationship_type: string;
  label?: string | null;
}

export interface ProvenanceGraph {
  root_node_id: string;
  root_record_type: string;
  root_record_id: string;
  nodes: ProvenanceNode[];
  edges: ProvenanceEdge[];
}

async function parseError(res: Response, fallback: string): Promise<Error> {
  const err = await res.json().catch(() => null);
  return new Error(typeof err?.detail === 'string' ? err.detail : fallback);
}

import { apiUrl } from '../../../services/apiBase';

const INSIGHTS_API_BASE = apiUrl('/api/insights');

export const insightsApi = {
  async getDashboard(projectId?: string): Promise<InsightsDashboard> {
    const sp = new URLSearchParams();
    if (projectId) sp.set('project_id', projectId);
    const res = await authFetch(`${INSIGHTS_API_BASE}/dashboard?${sp.toString()}`);
    if (!res.ok) throw await parseError(res, 'Failed to load insights dashboard');
    return res.json();
  },

  async getAnalytics(projectId?: string, days = 14): Promise<InsightsAnalytics> {
    const sp = new URLSearchParams({ days: String(days) });
    if (projectId) sp.set('project_id', projectId);
    const res = await authFetch(`${INSIGHTS_API_BASE}/analytics?${sp.toString()}`);
    if (!res.ok) throw await parseError(res, 'Failed to load analytics');
    return res.json();
  },

  async search(params: {
    q: string;
    project_id?: string;
    types?: string[];
    status?: string;
    limit?: number;
    offset?: number;
  }): Promise<UnifiedSearchResponse> {
    const sp = new URLSearchParams();
    sp.set('q', params.q);
    if (params.project_id) sp.set('project_id', params.project_id);
    if (params.status) sp.set('status', params.status);
    if (params.types && params.types.length > 0) {
      params.types.forEach((t) => sp.append('types', t));
    }
    sp.set('limit', String(params.limit ?? 30));
    sp.set('offset', String(params.offset ?? 0));
    const res = await authFetch(`${INSIGHTS_API_BASE}/search?${sp.toString()}`);
    if (!res.ok) throw await parseError(res, 'Search failed');
    return res.json();
  },

  async getProvenance(recordType: string, identifier: string): Promise<ProvenanceGraph> {
    const res = await authFetch(
      `${INSIGHTS_API_BASE}/provenance/${encodeURIComponent(recordType)}/${encodeURIComponent(identifier)}`
    );
    if (!res.ok) throw await parseError(res, 'Failed to load provenance graph');
    return res.json();
  },
};
