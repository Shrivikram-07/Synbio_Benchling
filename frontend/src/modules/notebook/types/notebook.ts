export type EntryType =
  | 'experiment'
  | 'observation'
  | 'protocol_execution'
  | 'analysis'
  | 'research_note'
  | 'validation_record';

export type EntryStatus = 'draft' | 'in_progress' | 'completed' | 'reviewed' | 'archived';

export type ProtocolStatus = 'draft' | 'active' | 'archived';

export type ResultType =
  | 'text'
  | 'numeric'
  | 'boolean'
  | 'table'
  | 'analysis_output'
  | 'gel_image'
  | 'validation_observation'
  | 'custom';

export type LinkRelationshipType =
  | 'subject'
  | 'construct'
  | 'primer'
  | 'template'
  | 'product'
  | 'sample'
  | 'protocol_ref'
  | 'entry_ref'
  | 'reference';

export interface Protocol {
  id: string;
  protocol_code: string;
  name: string;
  description?: string | null;
  category?: string | null;
  project_id?: string | null;
  organization_id?: string | null;
  author_id: string;
  version_number: number;
  status: ProtocolStatus;
  content: {
    steps?: string[];
    reagents?: string[];
    notes?: string;
    [key: string]: unknown;
  };
  created_at?: string | null;
  updated_at?: string | null;
}

export interface ProtocolVersion {
  id: string;
  protocol_id: string;
  version_number: number;
  name_snapshot: string;
  description_snapshot?: string | null;
  content_snapshot: Record<string, unknown>;
  status_snapshot: ProtocolStatus;
  author_id: string;
  change_description?: string | null;
  created_at?: string | null;
}

export interface EntryVersionSummary {
  id: string;
  version_number: number;
  title_snapshot: string;
  status_snapshot: EntryStatus;
  author_id: string;
  change_description?: string | null;
  created_at?: string | null;
}

export interface EntryVersionDetail extends EntryVersionSummary {
  entry_id: string;
  content_snapshot: Record<string, unknown>;
  summary_snapshot?: string | null;
}

export interface ExperimentResult {
  id: string;
  entry_id: string;
  result_type: ResultType;
  name: string;
  data: Record<string, unknown>;
  unit?: string | null;
  notes?: string | null;
  source_reference?: string | null;
  created_by: string;
  created_at?: string | null;
}

export interface NotebookLink {
  id: string;
  entry_id: string;
  registry_entity_id?: string | null;
  registry_code?: string | null;
  registry_name?: string | null;
  registry_type?: string | null;
  sample_id?: string | null;
  sample_code?: string | null;
  sample_name?: string | null;
  sequence_id?: string | null;
  sequence_name?: string | null;
  sequence_revision_id?: string | null;
  sequence_revision_number?: number | null;
  latest_sequence_version?: number | null;
  target_entry_id?: string | null;
  target_entry_code?: string | null;
  target_entry_title?: string | null;
  relationship_type: LinkRelationshipType;
  notes?: string | null;
  created_by: string;
  created_at?: string | null;
}

export interface NotebookAttachment {
  id: string;
  entry_id: string;
  original_filename: string;
  content_type: string;
  size_bytes: number;
  sha256_checksum: string;
  attachment_kind: string;
  description?: string | null;
  uploaded_by: string;
  created_at?: string | null;
}

export interface NotebookContent {
  objectives?: string;
  methods?: string;
  protocol_steps?: string[];
  observations?: string;
  conclusions?: string;
  tables?: Array<{ title: string; columns: string[]; rows: string[][] }>;
  [key: string]: unknown;
}

export interface NotebookEntrySummary {
  id: string;
  entry_code: string;
  project_id: string;
  project_name?: string | null;
  organization_id: string;
  title: string;
  entry_type: EntryType;
  status: EntryStatus;
  author_id: string;
  author_name?: string | null;
  protocol_id?: string | null;
  protocol_version?: number | null;
  summary?: string | null;
  lock_version: number;
  link_count: number;
  result_count: number;
  attachment_count: number;
  started_at?: string | null;
  completed_at?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface NotebookEntryDetail {
  id: string;
  entry_code: string;
  project_id: string;
  organization_id: string;
  title: string;
  entry_type: EntryType;
  status: EntryStatus;
  author_id: string;
  summary?: string | null;
  content: NotebookContent;
  lock_version: number;
  started_at?: string | null;
  completed_at?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
  project?: { id: string; name: string; organization_id?: string | null } | null;
  author?: { id: string; display_name: string; email?: string | null } | null;
  protocol?: {
    id: string;
    protocol_code: string;
    name: string;
    version_used?: number | null;
    current_version: number;
    content_snapshot?: Record<string, unknown> | null;
  } | null;
  links: NotebookLink[];
  results: ExperimentResult[];
  attachments: NotebookAttachment[];
  versions: EntryVersionSummary[];
}

export const ENTRY_TYPE_LABELS: Record<EntryType, string> = {
  experiment: 'Experiment',
  observation: 'Observation',
  protocol_execution: 'Protocol Execution',
  analysis: 'Analysis',
  research_note: 'Research Note',
  validation_record: 'Validation Record',
};

export const ENTRY_STATUS_LABELS: Record<EntryStatus, string> = {
  draft: 'Draft',
  in_progress: 'In Progress',
  completed: 'Completed',
  reviewed: 'Reviewed',
  archived: 'Archived',
};

export const RESULT_TYPE_LABELS: Record<ResultType, string> = {
  text: 'Text',
  numeric: 'Numeric',
  boolean: 'Pass/Fail (Boolean)',
  table: 'Table',
  analysis_output: 'Analysis Output',
  gel_image: 'Gel Reference',
  validation_observation: 'Validation Obs.',
  custom: 'Custom',
};

export const LINK_ROLE_LABELS: Record<LinkRelationshipType, string> = {
  subject: 'Subject',
  construct: 'Construct',
  primer: 'Primer',
  template: 'Template',
  product: 'Product',
  sample: 'Physical Sample',
  protocol_ref: 'Protocol Ref',
  entry_ref: 'Entry Ref',
  reference: 'Reference',
};
