export type WorkflowCategory =
  | 'plasmid_construction'
  | 'cloning'
  | 'PCR'
  | 'primer_validation'
  | 'restriction_analysis'
  | 'sequence_validation'
  | 'sample_preparation'
  | 'experiment'
  | 'custom';

export type TemplateStatus = 'draft' | 'active' | 'archived';
export type RunStatus = 'draft' | 'ready' | 'in_progress' | 'paused' | 'completed' | 'failed' | 'cancelled';
export type TaskStatus = 'pending' | 'ready' | 'in_progress' | 'blocked' | 'completed' | 'skipped' | 'failed';
export type TaskType =
  | 'sequence_design'
  | 'primer_design'
  | 'restriction_analysis'
  | 'PCR'
  | 'assembly'
  | 'sequence_validation'
  | 'registry_registration'
  | 'notebook_entry'
  | 'sample_creation'
  | 'sample_transfer'
  | 'sample_consumption'
  | 'result_review'
  | 'manual'
  | 'custom';

export interface WorkflowTaskDef {
  key: string;
  name: string;
  type: TaskType;
  description?: string;
  required: boolean;
  dependencies: string[];
}

export interface WorkflowDefinition {
  name?: string;
  version: number;
  tasks: WorkflowTaskDef[];
}

export interface WorkflowTemplate {
  id: string;
  workflow_code: string;
  organization_id?: string | null;
  project_id?: string | null;
  name: string;
  description?: string | null;
  category: WorkflowCategory;
  version_number: number;
  status: TemplateStatus;
  definition: WorkflowDefinition;
  created_by: string;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface WorkflowProgress {
  run_id: string;
  run_code: string;
  status: RunStatus;
  total_tasks: number;
  required_tasks: number;
  completed_tasks: number;
  skipped_tasks: number;
  failed_tasks: number;
  blocked_tasks: number;
  ready_tasks: number;
  in_progress_tasks: number;
  progress_percent: number;
}

export interface WorkflowRun {
  id: string;
  run_code: string;
  workflow_template_id?: string | null;
  workflow_template_version?: number | null;
  organization_id: string;
  project_id: string;
  name: string;
  description?: string | null;
  status: RunStatus;
  started_by: string;
  started_at?: string | null;
  completed_at?: string | null;
  cancelled_at?: string | null;
  cancel_reason?: string | null;
  progress?: WorkflowProgress | null;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface WorkflowLink {
  id: string;
  workflow_run_id: string;
  workflow_task_id?: string | null;
  registry_code?: string | null;
  sequence_id?: string | null;
  sequence_revision_number?: number | null;
  sample_code?: string | null;
  entry_code?: string | null;
  protocol_code?: string | null;
  protocol_version?: number | null;
  relationship_type: string;
  notes?: string | null;
  created_at?: string | null;
}

export interface WorkflowTask {
  id: string;
  task_code: string;
  task_key: string;
  workflow_run_id: string;
  name: string;
  description?: string | null;
  task_type: TaskType;
  position: number;
  status: TaskStatus;
  assigned_to?: string | null;
  required: boolean;
  input_data: Record<string, unknown>;
  output_data: Record<string, unknown>;
  completion_notes?: string | null;
  failure_reason?: string | null;
  lock_version: number;
  predecessor_keys: string[];
  links: WorkflowLink[];
  started_at?: string | null;
  completed_at?: string | null;
}

export interface WorkflowTaskEvent {
  id: string;
  event_type: string;
  from_status?: string | null;
  to_status?: string | null;
  actor_id: string;
  notes?: string | null;
  created_at?: string | null;
}

export interface WorkflowGraph {
  run_id: string;
  run_code: string;
  nodes: Array<{
    id: string;
    task_code: string;
    task_key: string;
    name: string;
    task_type: TaskType;
    status: TaskStatus;
    required: boolean;
    position: number;
  }>;
  edges: Array<{ id: string; source: string; target: string }>;
}

export const TASK_TYPE_LABELS: Record<TaskType, string> = {
  sequence_design: 'Sequence Design',
  primer_design: 'Primer Design',
  restriction_analysis: 'Restriction Analysis',
  PCR: 'PCR Simulation',
  assembly: 'Construct Assembly',
  sequence_validation: 'Sequence Validation',
  registry_registration: 'Registry Registration',
  notebook_entry: 'Notebook Entry',
  sample_creation: 'Sample Creation',
  sample_transfer: 'Sample Transfer',
  sample_consumption: 'Sample Consumption',
  result_review: 'Result Review',
  manual: 'Manual Step',
  custom: 'Custom',
};
