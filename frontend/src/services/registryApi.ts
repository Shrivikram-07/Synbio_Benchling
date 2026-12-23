import { authFetch } from './authFetch';
import { apiUrl } from './apiBase';
import {
  EntitySchemaDefinition,
  EntityStatus,
  EntityType,
  EntityRelationship,
  LineageResponse,
  MemberRole,
  OrganizationDTO,
  ProjectDTO,
  RegistryEntity,
  RegistryEntityListResponse,
  RelatedRecordsResponse,
  RelationshipType,
} from '../types/registry';

const API_BASE = apiUrl('/api');

async function parseError(res: Response, fallback: string): Promise<Error> {
  const err = await res.json().catch(() => null);
  const msg = err?.detail || fallback;
  return new Error(typeof msg === 'string' ? msg : JSON.stringify(msg));
}

export const registryApi = {
  // Workspace
  async listOrganizations(): Promise<OrganizationDTO[]> {
    const res = await authFetch(`${API_BASE}/organizations`);
    if (!res.ok) throw await parseError(res, 'Failed to fetch organizations');
    return res.json();
  },

  async listProjects(): Promise<ProjectDTO[]> {
    const res = await authFetch(`${API_BASE}/projects`);
    if (!res.ok) throw await parseError(res, 'Failed to fetch projects');
    return res.json();
  },

  async createProject(payload: { name: string; description?: string; organization_id?: string }): Promise<ProjectDTO> {
    const res = await authFetch(`${API_BASE}/projects`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw await parseError(res, 'Failed to create project');
    return res.json();
  },

  async addProjectMember(
    projectId: string,
    payload: { user_id: string; email?: string; display_name?: string; role: MemberRole }
  ): Promise<void> {
    const res = await authFetch(`${API_BASE}/projects/${encodeURIComponent(projectId)}/members`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw await parseError(res, 'Failed to add project member');
  },

  // Schemas
  async listSchemas(): Promise<EntitySchemaDefinition[]> {
    const res = await authFetch(`${API_BASE}/registry/schemas`);
    if (!res.ok) throw await parseError(res, 'Failed to load entity schemas');
    return res.json();
  },

  // Entities
  async listEntities(params?: {
    q?: string;
    entity_type?: EntityType | '';
    status?: EntityStatus | '';
    project_id?: string;
    limit?: number;
    offset?: number;
  }): Promise<RegistryEntityListResponse> {
    const sp = new URLSearchParams();
    if (params?.q) sp.set('q', params.q);
    if (params?.entity_type) sp.set('entity_type', params.entity_type);
    if (params?.status) sp.set('status', params.status);
    if (params?.project_id) sp.set('project_id', params.project_id);
    sp.set('limit', String(params?.limit ?? 25));
    sp.set('offset', String(params?.offset ?? 0));
    const res = await authFetch(`${API_BASE}/registry/entities?${sp.toString()}`);
    if (!res.ok) throw await parseError(res, 'Failed to load registry entities');
    return res.json();
  },

  async createEntity(payload: {
    registry_id?: string;
    name: string;
    entity_type: EntityType;
    description?: string;
    schema_name?: string;
    status?: EntityStatus;
    project_id?: string;
    sequence_id?: string | null;
    entity_metadata?: Record<string, unknown>;
    tags?: string[];
  }): Promise<RegistryEntity> {
    const res = await authFetch(`${API_BASE}/registry/entities`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw await parseError(res, 'Failed to register entity');
    return res.json();
  },

  async getEntity(identifier: string): Promise<RegistryEntity> {
    const res = await authFetch(`${API_BASE}/registry/entities/${encodeURIComponent(identifier)}`);
    if (!res.ok) throw await parseError(res, 'Failed to load entity');
    return res.json();
  },

  async updateEntity(
    identifier: string,
    payload: {
      name?: string;
      description?: string;
      status?: EntityStatus;
      tags?: string[];
      entity_metadata?: Record<string, unknown>;
      sequence_id?: string | null;
    }
  ): Promise<RegistryEntity> {
    const res = await authFetch(`${API_BASE}/registry/entities/${encodeURIComponent(identifier)}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw await parseError(res, 'Failed to update entity');
    return res.json();
  },

  async deleteEntity(identifier: string): Promise<void> {
    const res = await authFetch(`${API_BASE}/registry/entities/${encodeURIComponent(identifier)}`, {
      method: 'DELETE',
    });
    if (!res.ok) throw await parseError(res, 'Failed to delete entity');
  },

  async getLineage(identifier: string, maxDepth = 4): Promise<LineageResponse> {
    const res = await authFetch(
      `${API_BASE}/registry/entities/${encodeURIComponent(identifier)}/lineage?max_depth=${maxDepth}`
    );
    if (!res.ok) throw await parseError(res, 'Failed to load biological lineage');
    return res.json();
  },

  async getRelated(identifier: string): Promise<RelatedRecordsResponse> {
    const res = await authFetch(`${API_BASE}/registry/entities/${encodeURIComponent(identifier)}/related`);
    if (!res.ok) throw await parseError(res, 'Failed to load related records');
    return res.json();
  },

  async createRelationship(payload: {
    source_entity_id: string;
    target_entity_id: string;
    relationship_type: RelationshipType;
    label?: string;
  }): Promise<EntityRelationship> {
    const res = await authFetch(`${API_BASE}/registry/relationships`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw await parseError(res, 'Failed to create relationship');
    return res.json();
  },

  async deleteRelationship(relationshipId: string): Promise<void> {
    const res = await authFetch(`${API_BASE}/registry/relationships/${encodeURIComponent(relationshipId)}`, {
      method: 'DELETE',
    });
    if (!res.ok) throw await parseError(res, 'Failed to delete relationship');
  },
};
