"""Pydantic schemas for Phase 5 Scientific Insights, Unified Search & Provenance Explorer."""
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


class ActivityItemDTO(BaseModel):
    record_type: str
    record_id: str
    code: Optional[str] = None
    title: str
    status: Optional[str] = None
    project_id: Optional[str] = None
    actor_id: Optional[str] = None
    timestamp: Optional[str] = None
    detail: Optional[str] = None


class InsightsDashboardDTO(BaseModel):
    project_id: Optional[str] = None
    accessible_project_count: int
    total_registry_entities: int
    total_sequences: int
    total_sequence_revisions: int
    total_protocols: int
    total_notebook_entries: int
    total_samples: int
    total_inventory_locations: int
    total_workflow_templates: int
    total_workflow_runs: int
    workflow_runs_by_status: Dict[str, int] = Field(default_factory=dict)
    recent_activity: List[ActivityItemDTO] = Field(default_factory=list)


class DailyActivityPointDTO(BaseModel):
    date: str
    notebook_entries: int = 0
    workflow_runs: int = 0
    samples_created: int = 0
    sequence_revisions: int = 0


class RecentRevisionDTO(BaseModel):
    id: str
    sequence_id: str
    sequence_name: str
    project_id: Optional[str] = None
    version_number: int
    length: int
    operation_description: Optional[str] = None
    created_at: Optional[str] = None


class ActiveProjectSummaryDTO(BaseModel):
    project_id: str
    project_name: str
    active_workflows: int
    total_workflows: int
    registry_entities: int
    notebook_entries: int
    samples: int


class InsightsAnalyticsDTO(BaseModel):
    project_id: Optional[str] = None
    experiments_by_status: Dict[str, int] = Field(default_factory=dict)
    experiments_by_type: Dict[str, int] = Field(default_factory=dict)
    workflow_runs_by_status: Dict[str, int] = Field(default_factory=dict)
    workflow_completion_rate: float = 0.0
    workflow_failure_rate: float = 0.0
    task_status_distribution: Dict[str, int] = Field(default_factory=dict)
    registry_by_type: Dict[str, int] = Field(default_factory=dict)
    registry_by_status: Dict[str, int] = Field(default_factory=dict)
    samples_by_status: Dict[str, int] = Field(default_factory=dict)
    samples_by_type: Dict[str, int] = Field(default_factory=dict)
    inventory_locations_total: int = 0
    inventory_locations_with_samples: int = 0
    inventory_utilization_percent: float = 0.0
    activity_over_time: List[DailyActivityPointDTO] = Field(default_factory=list)
    recent_sequence_revisions: List[RecentRevisionDTO] = Field(default_factory=list)
    projects_with_active_workflows: List[ActiveProjectSummaryDTO] = Field(default_factory=list)


SearchRecordType = Literal[
    "registry_entity",
    "sequence",
    "sample",
    "notebook_entry",
    "protocol",
    "workflow_run",
]


class SearchResultItemDTO(BaseModel):
    record_type: SearchRecordType
    id: str
    code: Optional[str] = None
    title: str
    summary: Optional[str] = None
    status: Optional[str] = None
    subtype: Optional[str] = None
    project_id: Optional[str] = None
    updated_at: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class UnifiedSearchResponseDTO(BaseModel):
    query: str
    total: int
    limit: int
    offset: int
    results: List[SearchResultItemDTO] = Field(default_factory=list)


ProvenanceNodeType = Literal[
    "registry_entity",
    "sequence",
    "sequence_revision",
    "sample",
    "notebook_entry",
    "protocol",
    "protocol_version",
    "workflow_run",
    "workflow_task",
    "experiment_result",
]


class ProvenanceNodeDTO(BaseModel):
    node_id: str
    record_type: ProvenanceNodeType
    record_id: str
    code: Optional[str] = None
    label: str
    status: Optional[str] = None
    project_id: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class ProvenanceEdgeDTO(BaseModel):
    edge_id: str
    source_node_id: str
    target_node_id: str
    relationship_type: str
    label: Optional[str] = None


class ProvenanceGraphDTO(BaseModel):
    root_node_id: str
    root_record_type: str
    root_record_id: str
    nodes: List[ProvenanceNodeDTO] = Field(default_factory=list)
    edges: List[ProvenanceEdgeDTO] = Field(default_factory=list)
