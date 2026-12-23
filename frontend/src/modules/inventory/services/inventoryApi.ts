import { useAuthStore } from '../../../store/authStore';
import { apiUrl } from '../../../services/apiBase';
import {
  InventoryLocation,
  InventorySummary,
  InventoryTransaction,
  LocationStatus,
  LocationTreeNode,
  LocationType,
  SampleDetail,
  SampleStatus,
  SampleSummary,
  SampleType,
} from '../types/inventory';

const API_BASE = apiUrl('/api/inventory');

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

export const inventoryApi = {
  async getSummary(projectId?: string, lowQuantityThreshold?: number): Promise<InventorySummary> {
    const sp = new URLSearchParams();
    if (projectId) sp.set('project_id', projectId);
    if (lowQuantityThreshold !== undefined) sp.set('low_quantity_threshold', String(lowQuantityThreshold));
    const qs = sp.toString();
    const res = await fetch(`${API_BASE}/summary${qs ? `?${qs}` : ''}`, { headers: authHeaders() });
    if (!res.ok) throw await parseError(res, 'Failed to load inventory summary');
    return res.json();
  },

  async listLocations(projectId?: string): Promise<InventoryLocation[]> {
    const q = projectId ? `?project_id=${encodeURIComponent(projectId)}` : '';
    const res = await fetch(`${API_BASE}/locations${q}`, { headers: authHeaders() });
    if (!res.ok) throw await parseError(res, 'Failed to load locations');
    return res.json();
  },

  async getLocationTree(projectId?: string): Promise<LocationTreeNode[]> {
    const q = projectId ? `?project_id=${encodeURIComponent(projectId)}` : '';
    const res = await fetch(`${API_BASE}/locations/tree${q}`, { headers: authHeaders() });
    if (!res.ok) throw await parseError(res, 'Failed to load location tree');
    return res.json();
  },

  async createLocation(payload: {
    project_id: string;
    parent_location_id?: string | null;
    name: string;
    location_type: LocationType;
    description?: string;
    capacity?: number | null;
    capacity_unit?: string;
    temperature_c?: number | null;
  }): Promise<InventoryLocation> {
    const res = await fetch(`${API_BASE}/locations`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw await parseError(res, 'Failed to create location');
    return res.json();
  },

  async updateLocationStatus(locationId: string, status: LocationStatus): Promise<InventoryLocation> {
    const res = await fetch(`${API_BASE}/locations/${encodeURIComponent(locationId)}/status`, {
      method: 'PATCH',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ status }),
    });
    if (!res.ok) throw await parseError(res, 'Failed to update location status');
    return res.json();
  },

  async getLocationContents(locationId: string): Promise<{ total: number; items: SampleSummary[] }> {
    const res = await fetch(`${API_BASE}/locations/${encodeURIComponent(locationId)}/contents`, {
      headers: authHeaders(),
    });
    if (!res.ok) throw await parseError(res, 'Failed to load location contents');
    return res.json();
  },

  async listSamples(params?: {
    project_id?: string;
    sample_type?: SampleType | '';
    status?: SampleStatus | '';
    registry_entity?: string;
    location_id?: string;
    q?: string;
    sort?: string;
    limit?: number;
    offset?: number;
  }): Promise<{ total: number; offset: number; limit: number; items: SampleSummary[] }> {
    const sp = new URLSearchParams();
    if (params?.project_id) sp.set('project_id', params.project_id);
    if (params?.sample_type) sp.set('sample_type', params.sample_type);
    if (params?.status) sp.set('status', params.status);
    if (params?.registry_entity) sp.set('registry_entity', params.registry_entity);
    if (params?.location_id) sp.set('location_id', params.location_id);
    if (params?.q) sp.set('q', params.q);
    if (params?.sort) sp.set('sort', params.sort);
    sp.set('limit', String(params?.limit ?? 25));
    sp.set('offset', String(params?.offset ?? 0));
    const res = await fetch(`${API_BASE}/samples?${sp.toString()}`, { headers: authHeaders() });
    if (!res.ok) throw await parseError(res, 'Failed to load samples');
    return res.json();
  },

  async createSample(payload: {
    project_id: string;
    registry_entity_id?: string;
    sample_type: SampleType;
    name: string;
    description?: string;
    current_location_id?: string | null;
    quantity: number;
    quantity_unit: string;
    concentration?: number | null;
    concentration_unit?: string;
    storage_temperature_c?: number | null;
    related_notebook_entry_id?: string;
  }): Promise<SampleDetail> {
    const res = await fetch(`${API_BASE}/samples`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw await parseError(res, 'Failed to create sample');
    return res.json();
  },

  async getSample(id: string): Promise<SampleDetail> {
    const res = await fetch(`${API_BASE}/samples/${encodeURIComponent(id)}`, { headers: authHeaders() });
    if (!res.ok) throw await parseError(res, 'Failed to load sample');
    return res.json();
  },

  async getSampleTransactions(id: string): Promise<InventoryTransaction[]> {
    const res = await fetch(`${API_BASE}/samples/${encodeURIComponent(id)}/transactions`, {
      headers: authHeaders(),
    });
    if (!res.ok) throw await parseError(res, 'Failed to load sample transactions');
    return res.json();
  },

  async moveSample(
    id: string,
    payload: { destination_location_id: string | null; notes?: string; related_notebook_entry_id?: string }
  ): Promise<{ sample: SampleDetail; transaction: InventoryTransaction }> {
    const res = await fetch(`${API_BASE}/samples/${encodeURIComponent(id)}/move`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw await parseError(res, 'Failed to move sample');
    return res.json();
  },

  async aliquotSample(
    id: string,
    payload: {
      aliquot_quantity: number;
      aliquot_unit?: string;
      aliquot_name: string;
      destination_location_id?: string | null;
      notes?: string;
      related_notebook_entry_id?: string;
    }
  ): Promise<{ parent: SampleDetail; aliquot: SampleDetail }> {
    const res = await fetch(`${API_BASE}/samples/${encodeURIComponent(id)}/aliquot`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw await parseError(res, 'Failed to create aliquot');
    return res.json();
  },

  async consumeSample(
    id: string,
    payload: { quantity: number; unit?: string; notes?: string; related_notebook_entry_id?: string }
  ): Promise<{ sample: SampleDetail; transaction: InventoryTransaction }> {
    const res = await fetch(`${API_BASE}/samples/${encodeURIComponent(id)}/consume`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw await parseError(res, 'Failed to consume sample');
    return res.json();
  },

  async reserveSample(id: string): Promise<SampleDetail> {
    const res = await fetch(`${API_BASE}/samples/${encodeURIComponent(id)}/reserve`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({}),
    });
    if (!res.ok) throw await parseError(res, 'Failed to reserve sample');
    return res.json();
  },

  async releaseReservation(id: string): Promise<SampleDetail> {
    const res = await fetch(`${API_BASE}/samples/${encodeURIComponent(id)}/release-reservation`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({}),
    });
    if (!res.ok) throw await parseError(res, 'Failed to release reservation');
    return res.json();
  },

  async discardSample(id: string, notes?: string): Promise<SampleDetail> {
    const res = await fetch(`${API_BASE}/samples/${encodeURIComponent(id)}/discard`, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ notes }),
    });
    if (!res.ok) throw await parseError(res, 'Failed to discard sample');
    return res.json();
  },

  async updateSampleStatus(id: string, status: SampleStatus, notes?: string): Promise<SampleDetail> {
    const res = await fetch(`${API_BASE}/samples/${encodeURIComponent(id)}/status`, {
      method: 'PATCH',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ status, notes }),
    });
    if (!res.ok) throw await parseError(res, 'Failed to update sample status');
    return res.json();
  },
};
