from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field

WorkflowCategory = Literal[
    "plasmid_construction",
    "cloning",
    "PCR",
    "primer_validation",
    "restriction_analysis",
    "sequence_validation",
    "sample_preparation",
    "experiment",
    "custom",
]

TemplateStatus = Literal["draft", "active", "archived"]

RunStatus = Literal["draft", "ready", "in_progress", "paused", "completed", "failed", "cancelled"]

TaskStatus = Literal["pending", "ready", "in_progress", "blocked", "completed", "skipped", "failed"]

TaskType = Literal[
    "sequence_design",
    "primer_design",
    "restriction_analysis",
    "PCR",
    "assembly",
    "sequence_validation",
    "registry_registration",
    "notebook_entry",
    "sample_creation",
    "sample_transfer",
    "sample_consumption",
    "result_review",
    "manual",
    "custom",
]


# ---------------------------------------------------------------------------
# Versioned Workflow Definition
# ---------------------------------------------------------------------------

class WorkflowTaskDefinition(BaseModel):
    key: str = Field(..., min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    name: str = Field(..., min_length=1, max_length=255)
    type: TaskType = "manual"
    description: Optional[str] = None
    required: bool = True
    dependencies: List[str] = Field(default_factory=list)
    input_schema: Dict[str, Any] = Field(default_factory=dict)
    output_schema: Dict[str, Any] = Field(default_factory=dict)


class WorkflowDefinition(BaseModel):
    name: Optional[str] = None
    version: int = Field(1, ge=1)
    tasks: List[WorkflowTaskDefinition] = Field(..., min_length=1)


class DefinitionValidationResponse(BaseModel):
    valid: bool
    errors: List[str] = Field(default_factory=list)
    execution_order: List[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Templates
# ---------------------------------------------------------------------------

class WorkflowTemplateCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    category: WorkflowCategory = "experiment"
    project_id: Optional[str] = None
    organization_id: Optional[str] = None
    status: TemplateStatus = "active"
    definition: WorkflowDefinition


class WorkflowTemplateUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    category: Optional[WorkflowCategory] = None
    status: Optional[TemplateStatus] = None
    definition: Optional[WorkflowDefinition] = None
    change_description: Optional[str] = Field(None, max_length=255)


class WorkflowTemplateVersionDTO(BaseModel):
    id: str
    template_id: str
    version_number: int
    name_snapshot: str
    description_snapshot: Optional[str] = None
    definition_snapshot: Dict[str, Any]
    status_snapshot: TemplateStatus
    author_id: str
    change_description: Optional[str] = None
    created_at: Optional[datetime] = None


class WorkflowTemplateDTO(BaseModel):
    id: str
    workflow_code: str
    organization_id: Optional[str] = None
    project_id: Optional[str] = None
    name: str
    description: Optional[str] = None
    category: WorkflowCategory
    version_number: int
    status: TemplateStatus
    definition: Dict[str, Any]
    created_by: str
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


# ---------------------------------------------------------------------------
# Links & Events
# ---------------------------------------------------------------------------

class WorkflowLinkCreate(BaseModel):
    registry_entity_id: Optional[str] = None
    sequence_id: Optional[str] = None
    sequence_revision_number: Optional[int] = Field(None, ge=1)
    sample_id: Optional[str] = None
    notebook_entry_id: Optional[str] = None
    protocol_id: Optional[str] = None
    protocol_version: Optional[int] = Field(None, ge=1)
    relationship_type: str = Field("input", max_length=64)
    notes: Optional[str] = Field(None, max_length=255)


class WorkflowLinkDTO(BaseModel):
    id: str
    workflow_run_id: str
    workflow_task_id: Optional[str] = None
    registry_entity_id: Optional[str] = None
    registry_code: Optional[str] = None
    sequence_id: Optional[str] = None
    sequence_revision_id: Optional[str] = None
    sequence_revision_number: Optional[int] = None
    sample_id: Optional[str] = None
    sample_code: Optional[str] = None
    notebook_entry_id: Optional[str] = None
    entry_code: Optional[str] = None
    protocol_id: Optional[str] = None
    protocol_code: Optional[str] = None
    protocol_version: Optional[int] = None
    relationship_type: str
    notes: Optional[str] = None
    created_by: str
    created_at: Optional[datetime] = None


class WorkflowTaskEventDTO(BaseModel):
    id: str
    workflow_run_id: str
    workflow_task_id: str
    event_type: str
    from_status: Optional[str] = None
    to_status: Optional[str] = None
    actor_id: str
    notes: Optional[str] = None
    payload: Dict[str, Any] = Field(default_factory=dict)
    created_at: Optional[datetime] = None


# ---------------------------------------------------------------------------
# Tasks
# ---------------------------------------------------------------------------

class WorkflowTaskDTO(BaseModel):
    id: str
    task_code: str
    task_key: str
    workflow_run_id: str
    name: str
    description: Optional[str] = None
    task_type: TaskType
    position: int
    status: TaskStatus
    assigned_to: Optional[str] = None
    required: bool
    input_schema: Dict[str, Any] = Field(default_factory=dict)
    input_data: Dict[str, Any] = Field(default_factory=dict)
    output_schema: Dict[str, Any] = Field(default_factory=dict)
    output_data: Dict[str, Any] = Field(default_factory=dict)
    completion_notes: Optional[str] = None
    failure_reason: Optional[str] = None
    lock_version: int
    predecessor_keys: List[str] = Field(default_factory=list)
    links: List[WorkflowLinkDTO] = Field(default_factory=list)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    due_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class TaskAssignRequest(BaseModel):
    assigned_to: Optional[str] = Field(None, max_length=64)


class TaskStartRequest(BaseModel):
    expected_lock_version: Optional[int] = None
    input_data: Optional[Dict[str, Any]] = None
    notes: Optional[str] = None


class TaskCompleteRequest(BaseModel):
    expected_lock_version: Optional[int] = None
    output_data: Optional[Dict[str, Any]] = None
    completion_notes: Optional[str] = None


class TaskSkipRequest(BaseModel):
    notes: Optional[str] = None


class TaskFailRequest(BaseModel):
    reason: str = Field(..., min_length=1, max_length=1000)


class TaskRetryRequest(BaseModel):
    notes: Optional[str] = None


# ---------------------------------------------------------------------------
# Runs & Progress / Graph
# ---------------------------------------------------------------------------

class WorkflowRunCreate(BaseModel):
    project_id: str = Field(..., min_length=1, max_length=64)
    workflow_template_id: str = Field(..., min_length=1, max_length=64)
    template_version: Optional[int] = Field(None, ge=1)
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    run_metadata: Dict[str, Any] = Field(default_factory=dict)
    auto_start: bool = False


class WorkflowCancelRequest(BaseModel):
    reason: str = Field(..., min_length=1, max_length=1000)


class WorkflowProgressDTO(BaseModel):
    run_id: str
    run_code: str
    status: RunStatus
    total_tasks: int
    required_tasks: int
    completed_tasks: int
    skipped_tasks: int
    failed_tasks: int
    blocked_tasks: int
    ready_tasks: int
    in_progress_tasks: int
    progress_percent: float


class WorkflowRunDTO(BaseModel):
    id: str
    run_code: str
    workflow_template_id: Optional[str] = None
    workflow_template_version: Optional[int] = None
    definition_snapshot: Dict[str, Any] = Field(default_factory=dict)
    organization_id: str
    project_id: str
    name: str
    description: Optional[str] = None
    status: RunStatus
    started_by: str
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    cancelled_at: Optional[datetime] = None
    cancel_reason: Optional[str] = None
    run_metadata: Dict[str, Any] = Field(default_factory=dict)
    progress: Optional[WorkflowProgressDTO] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class WorkflowGraphDTO(BaseModel):
    run_id: str
    run_code: str
    nodes: List[Dict[str, Any]]
    edges: List[Dict[str, Any]]


# ---------------------------------------------------------------------------
# Scientific Task Execution Payloads (delegate to existing services)
# ---------------------------------------------------------------------------

class ExecutePrimerDesignRequest(BaseModel):
    sequence_id: str
    sequence_revision_number: Optional[int] = Field(None, ge=1)
    target_start: Optional[int] = Field(None, ge=1)
    target_end: Optional[int] = Field(None, ge=1)
    product_size_min: int = Field(100, ge=40, le=20000)
    product_size_max: Optional[int] = Field(None, ge=40, le=50000)
    num_return: int = Field(3, ge=1, le=20)
    auto_complete: bool = False


class ExecuteRestrictionAnalysisRequest(BaseModel):
    sequence_id: str
    sequence_revision_number: Optional[int] = Field(None, ge=1)
    selected_enzymes: Optional[List[str]] = None
    catalog_scope: str = Field("popular", pattern="^(popular|commercial|all)$")
    auto_complete: bool = False


class ExecutePcrRequest(BaseModel):
    sequence_id: str
    sequence_revision_number: Optional[int] = Field(None, ge=1)
    forward_primer: str = Field(..., min_length=10)
    reverse_primer: str = Field(..., min_length=10)
    forward_name: str = "Forward"
    reverse_name: str = "Reverse"
    auto_complete: bool = False


class ExecuteAssemblyFragment(BaseModel):
    name: str
    sequence_id: Optional[str] = None
    sequence_revision_number: Optional[int] = Field(None, ge=1)
    sequence: Optional[str] = None
    topology: Literal["circular", "linear"] = "linear"


class ExecuteAssemblyRequest(BaseModel):
    method: Literal["restriction", "gibson", "golden_gate", "ligation"]
    fragments: List[ExecuteAssemblyFragment] = Field(..., min_length=2)
    enzymes: Optional[List[str]] = None
    min_overlap: int = Field(20, ge=10, le=100)
    circular_only: bool = True
    auto_complete: bool = False
