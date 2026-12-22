export type EntityType =
  | 'plasmid'
  | 'dna_sequence'
  | 'rna_sequence'
  | 'protein'
  | 'primer'
  | 'sample'
  | 'recombinant_construct'
  | 'custom';

export type EntityStatus = 'draft' | 'registered' | 'verified' | 'archived';

export type RelationshipType =
  | 'derived_from'
  | 'parent_of'
  | 'has_sample'
  | 'used_primer'
  | 'cloned_into'
  | 'encodes'
  | 'references'
  | 'experiment_input'
  | 'experiment_output'
  | 'associated_with';

export type MemberRole = 'owner' | 'admin' | 'editor' | 'viewer';

export interface OrganizationDTO {
  id: string;
  name: string;
  slug: string;
  description?: string | null;
  settings: Record<string, unknown>;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface ProjectDTO {
  id: string;
  organization_id?: string | null;
  name: string;
  description?: string | null;
  owner_id?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
  member_count: number;
  sequence_count: number;
  entity_count: number;
}

export interface EntitySchemaField {
  name: string;
  label: string;
  field_type: 'string' | 'number' | 'boolean' | 'select' | 'list';
  required: boolean;
  options?: string[] | null;
  description?: string | null;
}

export interface EntitySchemaDefinition {
  schema_name: string;
  entity_type: EntityType;
  label: string;
  prefix: string;
  description: string;
  fields: EntitySchemaField[];
}

export interface LinkedSequenceSummary {
  id: string;
  name: string;
  length: number;
  topology: string;
  molecule_type: string;
  source_format?: string | null;
  checksum?: string | null;
  feature_count: number;
  latest_version_number?: number | null;
}

export interface RegistryEntitySummary {
  id: string;
  registry_id: string;
  entity_type: EntityType;
  name: string;
  description?: string | null;
  schema_name?: string | null;
  status: EntityStatus;
  organization_id?: string | null;
  project_id?: string | null;
  sequence_id?: string | null;
  sequence_name?: string | null;
  sequence_length?: number | null;
  sequence_topology?: string | null;
  sequence_version_number?: number | null;
  tags: string[];
  owner_id?: string | null;
  relationship_count: number;
  registered_at?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface RegistryEntity {
  id: string;
  registry_id: string;
  organization_id?: string | null;
  project_id?: string | null;
  entity_type: EntityType;
  name: string;
  description?: string | null;
  schema_name?: string | null;
  status: EntityStatus;
  sequence_id?: string | null;
  sequence_version_id?: string | null;
  sequence_version_number?: number | null;
  sequence?: LinkedSequenceSummary | null;
  entity_metadata: Record<string, unknown>;
  tags: string[];
  owner_id?: string | null;
  created_by?: string | null;
  registered_at?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
  outgoing_count: number;
  incoming_count: number;
}

export interface RegistryEntityListResponse {
  total: number;
  offset: number;
  limit: number;
  items: RegistryEntitySummary[];
}

export interface EntityRelationship {
  id: string;
  source_entity_id: string;
  source_registry_id: string;
  source_name: string;
  source_type: EntityType;
  target_entity_id: string;
  target_registry_id: string;
  target_name: string;
  target_type: EntityType;
  relationship_type: RelationshipType;
  label?: string | null;
  relationship_metadata: Record<string, unknown>;
  created_by?: string | null;
  created_at?: string | null;
}

export interface LineageNode {
  id: string;
  registry_id: string;
  name: string;
  entity_type: EntityType;
  status: EntityStatus;
  depth: number;
  sequence_id?: string | null;
  sequence_version_number?: number | null;
  is_focus: boolean;
}

export interface LineageEdge {
  id: string;
  source: string;
  target: string;
  source_registry_id: string;
  target_registry_id: string;
  relationship_type: RelationshipType;
  label?: string | null;
}

export interface LineageResponse {
  focus_entity_id: string;
  focus_registry_id: string;
  max_depth: number;
  nodes: LineageNode[];
  edges: LineageEdge[];
}

export interface SequenceVersionSummary {
  id: string;
  version_number: number;
  length: number;
  operation_description: string;
  created_at: string | null;
  is_pinned: boolean;
}

export interface RelatedNotebookEntry {
  id: string;
  entry_code: string;
  title: string;
  entry_type: string;
  status: string;
  project_id: string;
  author_id: string;
  protocol_id?: string | null;
  protocol_version?: number | null;
  relationship_type: string;
  sequence_id?: string | null;
  sequence_revision_id?: string | null;
  sequence_revision_number?: number | null;
  updated_at?: string | null;
}

export interface RelatedSampleSummary {
  id: string;
  sample_code: string;
  name: string;
  sample_type: string;
  status: string;
  quantity: number;
  quantity_unit: string;
  location_code?: string | null;
  location_name?: string | null;
  sequence_revision_number?: number | null;
}

export interface RelatedRecordsResponse {
  entity_id: string;
  registry_id: string;
  sequence?: LinkedSequenceSummary | null;
  sequence_versions: SequenceVersionSummary[];
  outgoing_relationships: EntityRelationship[];
  incoming_relationships: EntityRelationship[];
  notebook_entries: RelatedNotebookEntry[];
  samples: RelatedSampleSummary[];
  workflow_runs: Record<string, unknown>[];
}

export const ENTITY_TYPE_LABELS: Record<EntityType, string> = {
  plasmid: 'Plasmid',
  dna_sequence: 'DNA Sequence',
  rna_sequence: 'RNA Sequence',
  protein: 'Protein',
  primer: 'Primer',
  sample: 'Sample',
  recombinant_construct: 'Recombinant',
  custom: 'Custom',
};

export const RELATIONSHIP_TYPE_LABELS: Record<RelationshipType, string> = {
  derived_from: 'Derived from',
  parent_of: 'Parent of',
  has_sample: 'Has sample',
  used_primer: 'Used primer',
  cloned_into: 'Cloned into',
  encodes: 'Encodes',
  references: 'References',
  experiment_input: 'Experiment input',
  experiment_output: 'Experiment output',
  associated_with: 'Associated with',
};
