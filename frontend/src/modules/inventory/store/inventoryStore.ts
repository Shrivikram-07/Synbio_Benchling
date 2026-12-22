import { create } from 'zustand';
import { inventoryApi } from '../services/inventoryApi';
import {
  InventoryLocation,
  InventorySummary,
  InventoryTransaction,
  LocationTreeNode,
  SampleDetail,
  SampleStatus,
  SampleSummary,
  SampleType,
} from '../types/inventory';

interface InventoryState {
  summary: InventorySummary | null;
  locations: InventoryLocation[];
  locationTree: LocationTreeNode[];
  samples: SampleSummary[];
  totalSamples: number;
  offset: number;
  limit: number;

  searchQuery: string;
  filterType: SampleType | '';
  filterStatus: SampleStatus | '';
  filterProjectId: string;
  selectedLocationId: string | null;
  selectedSample: SampleDetail | null;
  selectedSampleTxns: InventoryTransaction[];

  isLoading: boolean;
  error: string | null;

  loadAll: (projectId?: string) => Promise<void>;
  fetchSamples: (overrides?: {
    offset?: number;
    q?: string;
    sample_type?: SampleType | '';
    status?: SampleStatus | '';
    project_id?: string;
    location_id?: string;
  }) => Promise<void>;
  openSample: (idOrCode: string | null) => Promise<void>;
  setSelectedLocationId: (id: string | null) => void;
  setSearchQuery: (q: string) => void;
  clearError: () => void;
}

export const useInventoryStore = create<InventoryState>((set, get) => ({
  summary: null,
  locations: [],
  locationTree: [],
  samples: [],
  totalSamples: 0,
  offset: 0,
  limit: 25,

  searchQuery: '',
  filterType: '',
  filterStatus: '',
  filterProjectId: '',
  selectedLocationId: null,
  selectedSample: null,
  selectedSampleTxns: [],

  isLoading: false,
  error: null,

  loadAll: async (projectId) => {
    const pid = projectId !== undefined ? projectId : get().filterProjectId || undefined;
    set({ isLoading: true, error: null });
    try {
      const [summary, locations, locationTree] = await Promise.all([
        inventoryApi.getSummary(pid),
        inventoryApi.listLocations(pid),
        inventoryApi.getLocationTree(pid),
      ]);
      set({ summary, locations, locationTree, isLoading: false });
      await get().fetchSamples({ project_id: pid ?? '' });
    } catch (e) {
      set({ isLoading: false, error: e instanceof Error ? e.message : 'Failed to load inventory' });
    }
  },

  fetchSamples: async (overrides) => {
    const s = get();
    const q = overrides?.q !== undefined ? overrides.q : s.searchQuery;
    const sample_type = overrides?.sample_type !== undefined ? overrides.sample_type : s.filterType;
    const status = overrides?.status !== undefined ? overrides.status : s.filterStatus;
    const project_id = overrides?.project_id !== undefined ? overrides.project_id : s.filterProjectId;
    const offset = overrides?.offset !== undefined ? overrides.offset : s.offset;
    const location_id = overrides?.location_id !== undefined ? overrides.location_id : undefined;

    set({ searchQuery: q, filterType: sample_type, filterStatus: status, filterProjectId: project_id, offset });
    try {
      const resp = await inventoryApi.listSamples({
        q,
        sample_type,
        status,
        project_id: project_id || undefined,
        location_id,
        limit: s.limit,
        offset,
      });
      set({ samples: resp.items, totalSamples: resp.total });
    } catch (e) {
      set({ error: e instanceof Error ? e.message : 'Failed to load samples' });
    }
  },

  openSample: async (idOrCode) => {
    if (!idOrCode) {
      set({ selectedSample: null, selectedSampleTxns: [] });
      return;
    }
    try {
      const [detail, txns] = await Promise.all([
        inventoryApi.getSample(idOrCode),
        inventoryApi.getSampleTransactions(idOrCode),
      ]);
      set({ selectedSample: detail, selectedSampleTxns: txns });
    } catch (e) {
      set({ error: e instanceof Error ? e.message : 'Failed to load sample details' });
    }
  },

  setSelectedLocationId: (id) => set({ selectedLocationId: id }),
  setSearchQuery: (q) => set({ searchQuery: q }),
  clearError: () => set({ error: null }),
}));
