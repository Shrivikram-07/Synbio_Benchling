import { create } from 'zustand';
import { registryApi } from '../services/registryApi';
import {
  EntitySchemaDefinition,
  EntityStatus,
  EntityType,
  LineageResponse,
  OrganizationDTO,
  ProjectDTO,
  RegistryEntity,
  RegistryEntitySummary,
  RelatedRecordsResponse,
  RelationshipType,
} from '../types/registry';

interface RegistryState {
  schemas: EntitySchemaDefinition[];
  organizations: OrganizationDTO[];
  projects: ProjectDTO[];

  entities: RegistryEntitySummary[];
  totalEntities: number;
  offset: number;
  limit: number;

  searchQuery: string;
  filterType: EntityType | '';
  filterStatus: EntityStatus | '';

  selectedEntityId: string | null;
  selectedEntity: RegistryEntity | null;
  lineage: LineageResponse | null;
  related: RelatedRecordsResponse | null;

  isLoadingList: boolean;
  isLoadingDetail: boolean;
  error: string | null;

  loadBootstrap: () => Promise<void>;
  fetchEntities: (overrides?: { offset?: number; q?: string; entity_type?: EntityType | ''; status?: EntityStatus | '' }) => Promise<void>;
  selectEntity: (identifier: string | null) => Promise<void>;
  setSearchQuery: (q: string) => void;
  setFilterType: (t: EntityType | '') => void;
  setFilterStatus: (s: EntityStatus | '') => void;
  clearError: () => void;

  createEntity: (payload: Parameters<typeof registryApi.createEntity>[0]) => Promise<RegistryEntity>;
  updateSelectedEntity: (payload: Parameters<typeof registryApi.updateEntity>[1]) => Promise<RegistryEntity>;
  deleteSelectedEntity: () => Promise<void>;
  createRelationship: (payload: {
    source_entity_id: string;
    target_entity_id: string;
    relationship_type: RelationshipType;
    label?: string;
  }) => Promise<void>;
  deleteRelationship: (relationshipId: string) => Promise<void>;
  createProject: (payload: { name: string; description?: string; organization_id?: string }) => Promise<ProjectDTO>;
}

export const useRegistryStore = create<RegistryState>((set, get) => ({
  schemas: [],
  organizations: [],
  projects: [],

  entities: [],
  totalEntities: 0,
  offset: 0,
  limit: 25,

  searchQuery: '',
  filterType: '',
  filterStatus: '',

  selectedEntityId: null,
  selectedEntity: null,
  lineage: null,
  related: null,

  isLoadingList: false,
  isLoadingDetail: false,
  error: null,

  loadBootstrap: async () => {
    try {
      const [schemas, organizations, projects] = await Promise.all([
        registryApi.listSchemas(),
        registryApi.listOrganizations(),
        registryApi.listProjects(),
      ]);
      set({ schemas, organizations, projects });
    } catch (e) {
      set({ error: e instanceof Error ? e.message : 'Failed to load workspace metadata' });
    }
  },

  fetchEntities: async (overrides) => {
    const state = get();
    const q = overrides?.q !== undefined ? overrides.q : state.searchQuery;
    const entity_type = overrides?.entity_type !== undefined ? overrides.entity_type : state.filterType;
    const status = overrides?.status !== undefined ? overrides.status : state.filterStatus;
    const offset = overrides?.offset !== undefined ? overrides.offset : state.offset;

    set({ isLoadingList: true, error: null, searchQuery: q, filterType: entity_type, filterStatus: status, offset });
    try {
      const resp = await registryApi.listEntities({
        q,
        entity_type,
        status,
        limit: state.limit,
        offset,
      });
      set({ entities: resp.items, totalEntities: resp.total, isLoadingList: false });
    } catch (e) {
      set({
        isLoadingList: false,
        error: e instanceof Error ? e.message : 'Failed to load registry entities',
      });
    }
  },

  selectEntity: async (identifier) => {
    if (!identifier) {
      set({ selectedEntityId: null, selectedEntity: null, lineage: null, related: null });
      return;
    }
    set({ selectedEntityId: identifier, isLoadingDetail: true, error: null });
    try {
      const [entity, lineage, related] = await Promise.all([
        registryApi.getEntity(identifier),
        registryApi.getLineage(identifier, 4),
        registryApi.getRelated(identifier),
      ]);
      set({
        selectedEntityId: entity.registry_id,
        selectedEntity: entity,
        lineage,
        related,
        isLoadingDetail: false,
      });
    } catch (e) {
      set({
        isLoadingDetail: false,
        error: e instanceof Error ? e.message : 'Failed to load entity details',
      });
    }
  },

  setSearchQuery: (q) => set({ searchQuery: q }),
  setFilterType: (t) => set({ filterType: t }),
  setFilterStatus: (s) => set({ filterStatus: s }),
  clearError: () => set({ error: null }),

  createEntity: async (payload) => {
    set({ error: null });
    const created = await registryApi.createEntity(payload);
    await get().fetchEntities({ offset: 0 });
    await get().selectEntity(created.registry_id);
    return created;
  },

  updateSelectedEntity: async (payload) => {
    const current = get().selectedEntity;
    if (!current) throw new Error('No entity selected');
    set({ error: null });
    const updated = await registryApi.updateEntity(current.registry_id, payload);
    set({ selectedEntity: updated });
    await Promise.all([
      get().fetchEntities(),
      get().selectEntity(updated.registry_id),
    ]);
    return updated;
  },

  deleteSelectedEntity: async () => {
    const current = get().selectedEntity;
    if (!current) return;
    set({ error: null });
    await registryApi.deleteEntity(current.registry_id);
    set({ selectedEntityId: null, selectedEntity: null, lineage: null, related: null });
    await get().fetchEntities({ offset: 0 });
  },

  createRelationship: async (payload) => {
    set({ error: null });
    await registryApi.createRelationship(payload);
    const current = get().selectedEntity;
    await get().fetchEntities();
    if (current) {
      await get().selectEntity(current.registry_id);
    }
  },

  deleteRelationship: async (relationshipId) => {
    set({ error: null });
    await registryApi.deleteRelationship(relationshipId);
    const current = get().selectedEntity;
    await get().fetchEntities();
    if (current) {
      await get().selectEntity(current.registry_id);
    }
  },

  createProject: async (payload) => {
    const proj = await registryApi.createProject(payload);
    await get().loadBootstrap();
    return proj;
  },
}));
