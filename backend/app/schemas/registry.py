from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field, field_validator


EntityType = Literal[
    "plasmid",
    "dna_sequence",
    "rna_sequence",
    "protein",
    "primer",
    "sample",
    "recombinant_construct",
    "custom",
]

EntityStatus = Literal["draft", "registered", "verified", "archived"]

RelationshipType = Literal[
    "derived_from",
    "parent_of",
    "has_sample",
    "used_primer",
    "cloned_into",
    "encodes",
    "references",
    "experiment_input",
    "experiment_output",
    "associated_with",
]

MemberRole = Literal["owner", "admin", "editor", "viewer"]


# ---------------------------------------------------------------------------
# Workspace: Organization / Project / Membership
# ---------------------------------------------------------------------------

class OrganizationCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=255)
    slug: str = Field(..., min_length=2, max_length=120, pattern=r"^[a-z0-9][a-z0-9-]*$")
    description: Optional[str] = None
    settings: Dict[str, Any] = Field(default_factory=dict)


class OrganizationDTO(BaseModel):
    id: str
    name: str
    slug: str
    description: Optional[str] = None
    settings: Dict[str, Any] = Field(default_factory=dict)
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class ProjectCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=255)
    description: Optional[str] = None
    organization_id: Optional[str] = None
    owner_id: Optional[str] = None


class ProjectMemberCreate(BaseModel):
    user_id: str = Field(..., min_length=1, max_length=64)
    email: Optional[str] = Field(None, max_length=255)
    display_name: Optional[str] = Field(None, max_length=255)
    role: MemberRole = "viewer"


class ProjectMemberDTO(BaseModel):
    id: str
    project_id: str
    user_id: str
    email: Optional[str] = None
    display_name: Optional[str] = None
    role: MemberRole
    created_at: Optional[datetime] = None


class ProjectDTO(BaseModel):
    id: str
    organization_id: Optional[str] = None
    name: str
    description: Optional[str] = None
    owner_id: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    member_count: int = 0
    sequence_count: int = 0
    entity_count: int = 0


# ---------------------------------------------------------------------------
# Configurable Entity Schemas (metadata validation descriptors)
# ---------------------------------------------------------------------------

class EntitySchemaField(BaseModel):
    name: str
    label: str
    field_type: Literal["string", "number", "boolean", "select", "list"]
    required: bool = False
    options: Optional[List[str]] = None
    description: Optional[str] = None


class EntitySchemaDefinition(BaseModel):
    schema_name: str
    entity_type: EntityType
    label: str
    prefix: str
    description: str
    fields: List[EntitySchemaField] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Registry Entities
# ---------------------------------------------------------------------------

class LinkedSequenceSummary(BaseModel):
    id: str
    name: str
    length: int
    topology: str
    molecule_type: str
    source_format: Optional[str] = None
    checksum: Optional[str] = None
    feature_count: int = 0
    latest_version_number: Optional[int] = None


class RegistryEntityCreate(BaseModel):
    registry_id: Optional[str] = Field(
        None,
        max_length=64,
        description="Optional custom human-readable ID (e.g. PLS-00042). Auto-generated if omitted.",
    )
    name: str = Field(..., min_length=1, max_length=255)
    entity_type: EntityType
    description: Optional[str] = None
    schema_name: Optional[str] = Field(None, max_length=100)
    status: EntityStatus = "registered"
    organization_id: Optional[str] = None
    project_id: Optional[str] = None
    sequence_id: Optional[str] = Field(
        None, description="Canonical sequences.id reference (nucleotide sequence is never duplicated)."
    )
    sequence_version_id: Optional[str] = Field(
        None, description="Optional pinned sequence_versions.id snapshot reference."
    )
    entity_metadata: Dict[str, Any] = Field(default_factory=dict)
    tags: List[str] = Field(default_factory=list)
    owner_id: Optional[str] = None

    @field_validator("registry_id")
    @classmethod
    def normalize_registry_id(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        clean = v.strip().upper()
        if not clean:
            return None
        return clean

    @field_validator("tags")
    @classmethod
    def clean_tags(cls, tags: List[str]) -> List[str]:
        return [t.strip() for t in tags if t and t.strip()]


class RegistryEntityUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    schema_name: Optional[str] = Field(None, max_length=100)
    status: Optional[EntityStatus] = None
    project_id: Optional[str] = None
    sequence_id: Optional[str] = None
    sequence_version_id: Optional[str] = None
    entity_metadata: Optional[Dict[str, Any]] = None
    tags: Optional[List[str]] = None
    owner_id: Optional[str] = None

    @field_validator("tags")
    @classmethod
    def clean_tags(cls, tags: Optional[List[str]]) -> Optional[List[str]]:
        if tags is None:
            return None
        return [t.strip() for t in tags if t and t.strip()]


class RegistryEntitySummaryDTO(BaseModel):
    id: str
    registry_id: str
    entity_type: EntityType
    name: str
    description: Optional[str] = None
    schema_name: Optional[str] = None
    status: EntityStatus
    organization_id: Optional[str] = None
    project_id: Optional[str] = None
    sequence_id: Optional[str] = None
    sequence_name: Optional[str] = None
    sequence_length: Optional[int] = None
    sequence_topology: Optional[str] = None
    sequence_version_number: Optional[int] = None
    tags: List[str] = Field(default_factory=list)
    owner_id: Optional[str] = None
    relationship_count: int = 0
    registered_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class RegistryEntityDTO(BaseModel):
    id: str
    registry_id: str
    organization_id: Optional[str] = None
    project_id: Optional[str] = None
    entity_type: EntityType
    name: str
    description: Optional[str] = None
    schema_name: Optional[str] = None
    status: EntityStatus
    sequence_id: Optional[str] = None
    sequence_version_id: Optional[str] = None
    sequence_version_number: Optional[int] = None
    sequence: Optional[LinkedSequenceSummary] = None
    entity_metadata: Dict[str, Any] = Field(default_factory=dict)
    tags: List[str] = Field(default_factory=list)
    owner_id: Optional[str] = None
    created_by: Optional[str] = None
    registered_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    outgoing_count: int = 0
    incoming_count: int = 0


class RegistryEntityListResponse(BaseModel):
    total: int
    offset: int
    limit: int
    items: List[RegistryEntitySummaryDTO]


# ---------------------------------------------------------------------------
# Relationships & Biological Lineage Graph
# ---------------------------------------------------------------------------

class EntityRelationshipCreate(BaseModel):
    source_entity_id: str = Field(..., description="Internal id or human-readable registry_id of source entity")
    target_entity_id: str = Field(..., description="Internal id or human-readable registry_id of target entity")
    relationship_type: RelationshipType
    label: Optional[str] = Field(None, max_length=255)
    relationship_metadata: Dict[str, Any] = Field(default_factory=dict)


class EntityRelationshipDTO(BaseModel):
    id: str
    source_entity_id: str
    source_registry_id: str
    source_name: str
    source_type: EntityType
    target_entity_id: str
    target_registry_id: str
    target_name: str
    target_type: EntityType
    relationship_type: RelationshipType
    label: Optional[str] = None
    relationship_metadata: Dict[str, Any] = Field(default_factory=dict)
    created_by: Optional[str] = None
    created_at: Optional[datetime] = None


class LineageNodeDTO(BaseModel):
    id: str
    registry_id: str
    name: str
    entity_type: EntityType
    status: EntityStatus
    depth: int  # 0 = focus entity, negative = ancestor/upstream, positive = descendant/downstream
    sequence_id: Optional[str] = None
    sequence_version_number: Optional[int] = None
    is_focus: bool = False


class LineageEdgeDTO(BaseModel):
    id: str
    source: str  # internal entity id
    target: str  # internal entity id
    source_registry_id: str
    target_registry_id: str
    relationship_type: RelationshipType
    label: Optional[str] = None


class LineageResponseDTO(BaseModel):
    focus_entity_id: str
    focus_registry_id: str
    max_depth: int
    nodes: List[LineageNodeDTO]
    edges: List[LineageEdgeDTO]


class RelatedRecordsResponseDTO(BaseModel):
    entity_id: str
    registry_id: str
    sequence: Optional[LinkedSequenceSummary] = None
    sequence_versions: List[Dict[str, Any]] = Field(default_factory=list)
    outgoing_relationships: List[EntityRelationshipDTO] = Field(default_factory=list)
    incoming_relationships: List[EntityRelationshipDTO] = Field(default_factory=list)
    # Placeholders populated by Phases 2-4 once ELN / Inventory / Workflow tables exist
    notebook_entries: List[Dict[str, Any]] = Field(default_factory=list)
    samples: List[Dict[str, Any]] = Field(default_factory=list)
    workflow_runs: List[Dict[str, Any]] = Field(default_factory=list)
