from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field

from app.schemas.experiment_result import ExperimentResultDTO

EntryType = Literal[
    "experiment",
    "observation",
    "protocol_execution",
    "analysis",
    "research_note",
    "validation_record",
]

EntryStatus = Literal["draft", "in_progress", "completed", "reviewed", "archived"]

LinkRelationshipType = Literal[
    "subject",
    "construct",
    "primer",
    "template",
    "product",
    "sample",
    "protocol_ref",
    "entry_ref",
    "reference",
]

# Allowed lifecycle transitions for notebook entries
VALID_STATUS_TRANSITIONS: Dict[str, set[str]] = {
    "draft": {"draft", "in_progress", "completed", "archived"},
    "in_progress": {"draft", "in_progress", "completed", "archived"},
    "completed": {"completed", "reviewed", "archived"},
    "reviewed": {"reviewed", "archived"},
    "archived": {"archived"},
}


class NotebookEntryCreate(BaseModel):
    project_id: str = Field(..., min_length=1, max_length=64)
    title: str = Field(..., min_length=1, max_length=255)
    entry_type: EntryType = "experiment"
    protocol_id: Optional[str] = None
    summary: Optional[str] = None
    content: Dict[str, Any] = Field(default_factory=dict)
    started_at: Optional[datetime] = None
    initial_entity_id: Optional[str] = Field(
        None, description="Optional registry entity ID/registry_id to link on creation."
    )
    initial_sequence_revision_number: Optional[int] = None


class NotebookEntryUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=255)
    entry_type: Optional[EntryType] = None
    summary: Optional[str] = None
    content: Optional[Dict[str, Any]] = None
    protocol_id: Optional[str] = None
    expected_lock_version: Optional[int] = Field(
        None,
        description="Optimistic concurrency check; returns 409 if server lock_version is newer.",
    )
    create_version: bool = Field(
        False,
        description="If true, records an immutable entry_versions snapshot (checkpoint).",
    )
    change_description: Optional[str] = Field(None, max_length=255)


class NotebookStatusUpdate(BaseModel):
    status: EntryStatus
    change_description: Optional[str] = Field(None, max_length=255)


class EntryVersionSummaryDTO(BaseModel):
    id: str
    version_number: int
    title_snapshot: str
    status_snapshot: EntryStatus
    author_id: str
    change_description: Optional[str] = None
    created_at: Optional[datetime] = None


class EntryVersionDetailDTO(EntryVersionSummaryDTO):
    entry_id: str
    content_snapshot: Dict[str, Any] = Field(default_factory=dict)
    summary_snapshot: Optional[str] = None


class NotebookLinkCreate(BaseModel):
    registry_entity_id: Optional[str] = Field(
        None, description="Internal id or human-readable registry_id (e.g. PLS-00001)."
    )
    sample_id: Optional[str] = Field(
        None, description="Physical sample id or sample_code (e.g. SMP-00001)."
    )
    sequence_id: Optional[str] = Field(None, description="Canonical sequences.id.")
    sequence_revision_id: Optional[str] = Field(None, description="Exact sequence_versions.id to pin.")
    sequence_revision_number: Optional[int] = Field(None, ge=1, description="Exact version_number to pin.")
    target_entry_id: Optional[str] = Field(None, description="Another notebook entry id or entry_code.")
    relationship_type: LinkRelationshipType = "reference"
    notes: Optional[str] = Field(None, max_length=255)


class NotebookLinkDTO(BaseModel):
    id: str
    entry_id: str
    registry_entity_id: Optional[str] = None
    registry_code: Optional[str] = None
    registry_name: Optional[str] = None
    registry_type: Optional[str] = None
    sample_id: Optional[str] = None
    sample_code: Optional[str] = None
    sample_name: Optional[str] = None
    sequence_id: Optional[str] = None
    sequence_name: Optional[str] = None
    sequence_revision_id: Optional[str] = None
    sequence_revision_number: Optional[int] = None
    latest_sequence_version: Optional[int] = None
    target_entry_id: Optional[str] = None
    target_entry_code: Optional[str] = None
    target_entry_title: Optional[str] = None
    relationship_type: LinkRelationshipType
    notes: Optional[str] = None
    created_by: str
    created_at: Optional[datetime] = None


class NotebookAttachmentDTO(BaseModel):
    id: str
    entry_id: str
    original_filename: str
    content_type: str
    size_bytes: int
    sha256_checksum: str
    attachment_kind: str
    description: Optional[str] = None
    uploaded_by: str
    created_at: Optional[datetime] = None


class ProtocolRefDTO(BaseModel):
    id: str
    protocol_code: str
    name: str
    version_used: Optional[int] = None
    current_version: int
    content_snapshot: Optional[Dict[str, Any]] = None


class AuthorRefDTO(BaseModel):
    id: str
    display_name: str
    email: Optional[str] = None


class ProjectRefDTO(BaseModel):
    id: str
    name: str
    organization_id: Optional[str] = None


class NotebookEntrySummaryDTO(BaseModel):
    id: str
    entry_code: str
    project_id: str
    project_name: Optional[str] = None
    organization_id: str
    title: str
    entry_type: EntryType
    status: EntryStatus
    author_id: str
    author_name: Optional[str] = None
    protocol_id: Optional[str] = None
    protocol_version: Optional[int] = None
    summary: Optional[str] = None
    lock_version: int
    link_count: int = 0
    result_count: int = 0
    attachment_count: int = 0
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class NotebookEntryDetailDTO(BaseModel):
    id: str
    entry_code: str
    project_id: str
    organization_id: str
    title: str
    entry_type: EntryType
    status: EntryStatus
    author_id: str
    summary: Optional[str] = None
    content: Dict[str, Any] = Field(default_factory=dict)
    lock_version: int
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    project: Optional[ProjectRefDTO] = None
    author: Optional[AuthorRefDTO] = None
    protocol: Optional[ProtocolRefDTO] = None
    links: List[NotebookLinkDTO] = Field(default_factory=list)
    results: List[ExperimentResultDTO] = Field(default_factory=list)
    attachments: List[NotebookAttachmentDTO] = Field(default_factory=list)
    versions: List[EntryVersionSummaryDTO] = Field(default_factory=list)


class NotebookEntryListResponse(BaseModel):
    total: int
    offset: int
    limit: int
    items: List[NotebookEntrySummaryDTO]
