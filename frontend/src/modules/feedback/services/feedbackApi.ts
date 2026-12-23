import { apiUrl } from '../../../services/apiBase';
import { authFetch } from '../../../services/authFetch';

export type FeedbackCategory =
  | 'bug_report'
  | 'feature_request'
  | 'ui_ux'
  | 'scientific'
  | 'general';

export type FeedbackStatus =
  | 'new'
  | 'in_review'
  | 'planned'
  | 'resolved'
  | 'rejected';

export type DeviceCategory = 'desktop' | 'tablet' | 'mobile';

export const CATEGORY_LABELS: Record<FeedbackCategory, string> = {
  bug_report: 'Bug Report',
  feature_request: 'Feature Request',
  ui_ux: 'UI / UX Suggestion',
  scientific: 'Scientific Functionality',
  general: 'General Feedback',
};

export const STATUS_LABELS: Record<FeedbackStatus, string> = {
  new: 'New',
  in_review: 'In Review',
  planned: 'Planned',
  resolved: 'Resolved',
  rejected: 'Rejected',
};

export interface FeedbackCreatePayload {
  category: FeedbackCategory;
  subject: string;
  message: string;
  name?: string | null;
  email?: string | null;
  rating?: number | null;
  module?: string | null;
  device_category?: DeviceCategory | null;
}

export interface FeedbackUserItem {
  id: string;
  category: FeedbackCategory;
  subject: string;
  message: string;
  rating: number | null;
  module: string | null;
  status: FeedbackStatus;
  created_at: string;
  updated_at: string;
  resolved_at: string | null;
}

export interface FeedbackUserListResponse {
  total: number;
  limit: number;
  offset: number;
  items: FeedbackUserItem[];
}

export interface FeedbackAdminItem {
  id: string;
  user_id: string | null;
  category: FeedbackCategory;
  subject: string;
  message: string;
  name: string | null;
  submitter_display: string;
  email: string | null;
  rating: number | null;
  module: string | null;
  device_category: string | null;
  status: FeedbackStatus;
  admin_notes: string | null;
  created_at: string;
  updated_at: string;
  resolved_at: string | null;
}

export interface FeedbackAdminListResponse {
  total: number;
  limit: number;
  offset: number;
  items: FeedbackAdminItem[];
}

export interface FeedbackAnalytics {
  total: number;
  by_status: Record<FeedbackStatus, number>;
  by_category: Record<FeedbackCategory, number>;
  average_rating: number | null;
  rated_count: number;
}

export interface AdminFeedbackQuery {
  q?: string;
  status?: FeedbackStatus | '';
  category?: FeedbackCategory | '';
  rating?: number | '';
  module?: string;
  date_from?: string;
  date_to?: string;
  sort_by?: 'created_at' | 'updated_at' | 'rating' | 'status' | 'category';
  sort_dir?: 'asc' | 'desc';
  limit?: number;
  offset?: number;
}

const USER_BASE = apiUrl('/api/feedback');
const ADMIN_BASE = apiUrl('/api/admin/feedback');

async function parseError(res: Response, fallback: string): Promise<Error & { status?: number }> {
  const body = await res.json().catch(() => null);
  let msg = fallback;
  if (typeof body?.detail === 'string') {
    msg = body.detail;
  } else if (Array.isArray(body?.detail) && body.detail[0]?.msg) {
    msg = String(body.detail[0].msg);
  }
  const err = new Error(msg) as Error & { status?: number };
  err.status = res.status;
  return err;
}

function buildAdminParams(query: AdminFeedbackQuery): URLSearchParams {
  const sp = new URLSearchParams();
  if (query.q?.trim()) sp.set('q', query.q.trim());
  if (query.status) sp.set('status', query.status);
  if (query.category) sp.set('category', query.category);
  if (query.rating !== undefined && query.rating !== '') sp.set('rating', String(query.rating));
  if (query.module?.trim()) sp.set('module', query.module.trim());
  if (query.date_from) sp.set('date_from', query.date_from);
  if (query.date_to) sp.set('date_to', query.date_to);
  if (query.sort_by) sp.set('sort_by', query.sort_by);
  if (query.sort_dir) sp.set('sort_dir', query.sort_dir);
  if (query.limit !== undefined) sp.set('limit', String(query.limit));
  if (query.offset !== undefined) sp.set('offset', String(query.offset));
  return sp;
}

export function detectDeviceCategory(): DeviceCategory {
  if (typeof window === 'undefined') return 'desktop';
  const w = window.innerWidth;
  if (w < 640) return 'mobile';
  if (w < 1024) return 'tablet';
  return 'desktop';
}

export const feedbackApi = {
  async submit(payload: FeedbackCreatePayload): Promise<FeedbackUserItem> {
    const res = await authFetch(USER_BASE, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw await parseError(res, 'Failed to submit feedback. Please try again.');
    return res.json();
  },

  async listMine(limit = 25, offset = 0): Promise<FeedbackUserListResponse> {
    const res = await authFetch(`${USER_BASE}/mine?limit=${limit}&offset=${offset}`);
    if (!res.ok) throw await parseError(res, 'Failed to load your feedback submissions.');
    return res.json();
  },

  async adminAnalytics(): Promise<FeedbackAnalytics> {
    const res = await authFetch(`${ADMIN_BASE}/analytics`);
    if (!res.ok) throw await parseError(res, 'Failed to load feedback analytics.');
    return res.json();
  },

  async adminList(query: AdminFeedbackQuery = {}): Promise<FeedbackAdminListResponse> {
    const qs = buildAdminParams(query).toString();
    const res = await authFetch(`${ADMIN_BASE}${qs ? `?${qs}` : ''}`);
    if (!res.ok) throw await parseError(res, 'Failed to load feedback inbox.');
    return res.json();
  },

  async adminGet(id: string): Promise<FeedbackAdminItem> {
    const res = await authFetch(`${ADMIN_BASE}/${encodeURIComponent(id)}`);
    if (!res.ok) throw await parseError(res, 'Failed to load feedback details.');
    return res.json();
  },

  async adminUpdate(
    id: string,
    payload: { status?: FeedbackStatus; admin_notes?: string | null }
  ): Promise<FeedbackAdminItem> {
    const res = await authFetch(`${ADMIN_BASE}/${encodeURIComponent(id)}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw await parseError(res, 'Failed to update feedback record.');
    return res.json();
  },

  async adminDelete(id: string): Promise<void> {
    const res = await authFetch(`${ADMIN_BASE}/${encodeURIComponent(id)}`, {
      method: 'DELETE',
    });
    if (!res.ok) throw await parseError(res, 'Failed to delete feedback record.');
  },

  async adminExportCsv(query: AdminFeedbackQuery = {}): Promise<void> {
    const qs = buildAdminParams({ ...query, limit: undefined, offset: undefined }).toString();
    const res = await authFetch(`${ADMIN_BASE}/export${qs ? `?${qs}` : ''}`);
    if (!res.ok) throw await parseError(res, 'Failed to export feedback CSV.');
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'syndatax_feedback.csv';
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },
};
