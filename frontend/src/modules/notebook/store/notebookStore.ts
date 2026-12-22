import { create } from 'zustand';
import { notebookApi } from '../services/notebookApi';
import {
  EntryStatus,
  EntryType,
  NotebookEntryDetail,
  NotebookEntrySummary,
  Protocol,
} from '../types/notebook';

interface NotebookState {
  entries: NotebookEntrySummary[];
  totalEntries: number;
  offset: number;
  limit: number;
  searchQuery: string;
  filterType: EntryType | '';
  filterStatus: EntryStatus | '';
  filterProjectId: string;

  activeEntry: NotebookEntryDetail | null;
  protocols: Protocol[];

  isLoadingList: boolean;
  isLoadingEntry: boolean;
  isLoadingProtocols: boolean;
  error: string | null;

  fetchEntries: (overrides?: {
    offset?: number;
    q?: string;
    entry_type?: EntryType | '';
    status?: EntryStatus | '';
    project_id?: string;
  }) => Promise<void>;
  fetchProtocols: () => Promise<void>;
  openEntry: (idOrCode: string | null) => Promise<void>;
  createEntry: (payload: Parameters<typeof notebookApi.createEntry>[0]) => Promise<NotebookEntryDetail>;
  setActiveEntry: (entry: NotebookEntryDetail | null) => void;
  setSearchQuery: (q: string) => void;
  clearError: () => void;
}

export const useNotebookStore = create<NotebookState>((set, get) => ({
  entries: [],
  totalEntries: 0,
  offset: 0,
  limit: 25,
  searchQuery: '',
  filterType: '',
  filterStatus: '',
  filterProjectId: '',

  activeEntry: null,
  protocols: [],

  isLoadingList: false,
  isLoadingEntry: false,
  isLoadingProtocols: false,
  error: null,

  fetchEntries: async (overrides) => {
    const s = get();
    const q = overrides?.q !== undefined ? overrides.q : s.searchQuery;
    const entry_type = overrides?.entry_type !== undefined ? overrides.entry_type : s.filterType;
    const status = overrides?.status !== undefined ? overrides.status : s.filterStatus;
    const project_id = overrides?.project_id !== undefined ? overrides.project_id : s.filterProjectId;
    const offset = overrides?.offset !== undefined ? overrides.offset : s.offset;

    set({
      isLoadingList: true,
      error: null,
      searchQuery: q,
      filterType: entry_type,
      filterStatus: status,
      filterProjectId: project_id,
      offset,
    });
    try {
      const resp = await notebookApi.listEntries({
        q,
        entry_type,
        status,
        project_id: project_id || undefined,
        limit: s.limit,
        offset,
      });
      set({ entries: resp.items, totalEntries: resp.total, isLoadingList: false });
    } catch (e) {
      set({ isLoadingList: false, error: e instanceof Error ? e.message : 'Failed to load entries' });
    }
  },

  fetchProtocols: async () => {
    set({ isLoadingProtocols: true });
    try {
      const resp = await notebookApi.listProtocols();
      set({ protocols: resp.items, isLoadingProtocols: false });
    } catch (e) {
      set({ isLoadingProtocols: false, error: e instanceof Error ? e.message : 'Failed to load protocols' });
    }
  },

  openEntry: async (idOrCode) => {
    if (!idOrCode) {
      set({ activeEntry: null });
      return;
    }
    set({ isLoadingEntry: true, error: null });
    try {
      const detail = await notebookApi.getEntry(idOrCode);
      set({ activeEntry: detail, isLoadingEntry: false });
    } catch (e) {
      set({ isLoadingEntry: false, error: e instanceof Error ? e.message : 'Failed to open entry' });
    }
  },

  createEntry: async (payload) => {
    const created = await notebookApi.createEntry(payload);
    set({ activeEntry: created });
    await get().fetchEntries({ offset: 0 });
    return created;
  },

  setActiveEntry: (entry) => set({ activeEntry: entry }),
  setSearchQuery: (q) => set({ searchQuery: q }),
  clearError: () => set({ error: null }),
}));
