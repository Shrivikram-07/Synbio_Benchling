from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field

SampleType = Literal[
    "plasmid",
    "DNA",
    "RNA",
    "protein",
    "bacterial_stock",
    "cell_line",
    "tissue",
    "reagent",
    "buffer",
    "primer",
    "oligo",
    "PCR_product",
    "purified_product",
    "other",
]

SampleStatus = Literal[
    "available",
    "reserved",
    "depleted",
    "contaminated",
    "discarded",
    "archived",
]

VALID_SAMPLE_STATUS_TRANSITIONS: Dict[str, set[str]] = {
    "available": {"available", "reserved", "depleted", "contaminated", "discarded", "archived"},
    "reserved": {"available", "reserved", "depleted", "contaminated", "discarded", "archived"},
    "depleted": {"depleted", "available", "discarded", "archived"},
    "contaminated": {"contaminated", "discarded", "archived"},
    "discarded": {"discarded", "archived"},
    "archived": {"archived"},
}


class SampleCreate(BaseModel):
    project_id: str = Field(..., min_length=1, max_length=64)
    registry_entity_id: Optional[str] = Field(
        None, description="Optional Registry entity id or human-readable code (e.g. PLS-00001)."
    )
    sequence_id: Optional[str] = None
    sequence_revision_number: Optional[int] = Field(None, ge=1)
    sample_type: SampleType
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    current_location_id: Optional[str] = None
    quantity: float = Field(..., ge=0)
    quantity_unit: str = Field("uL", min_length=1, max_length=32)
    concentration: Optional[float] = Field(None, ge=0)
    concentration_unit: Optional[str] = Field(None, max_length=32)
    volume: Optional[float] = Field(None, ge=0)
    volume_unit: Optional[str] = Field(None, max_length=32)
    purity: Optional[float] = None
    storage_temperature_c: Optional[float] = None
    parent_sample_id: Optional[str] = None
    sample_metadata: Dict[str, Any] = Field(default_factory=dict)
    related_notebook_entry_id: Optional[str] = None


class SampleUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    sample_type: Optional[SampleType] = None
    concentration: Optional[float] = Field(None, ge=0)
    concentration_unit: Optional[str] = Field(None, max_length=32)
    volume: Optional[float] = Field(None, ge=0)
    volume_unit: Optional[str] = Field(None, max_length=32)
    purity: Optional[float] = None
    storage_temperature_c: Optional[float] = None
    sample_metadata: Optional[Dict[str, Any]] = None
    notes: Optional[str] = None


class SampleStatusUpdate(BaseModel):
    status: SampleStatus
    notes: Optional[str] = None


class SampleMoveRequest(BaseModel):
    destination_location_id: Optional[str] = Field(
        None, description="Destination location id or location_code (null removes from storage)."
    )
    notes: Optional[str] = None
    related_notebook_entry_id: Optional[str] = None


class SampleAliquotRequest(BaseModel):
    aliquot_quantity: float = Field(..., gt=0)
    aliquot_unit: Optional[str] = None
    aliquot_name: str = Field(..., min_length=1, max_length=255)
    destination_location_id: Optional[str] = None
    notes: Optional[str] = None
    related_notebook_entry_id: Optional[str] = None


class SampleConsumeRequest(BaseModel):
    quantity: float = Field(..., gt=0)
    unit: Optional[str] = None
    notes: Optional[str] = None
    related_notebook_entry_id: Optional[str] = None


class SampleReserveRequest(BaseModel):
    notes: Optional[str] = None
    related_notebook_entry_id: Optional[str] = None


class SampleSummaryDTO(BaseModel):
    id: str
    sample_code: str
    organization_id: str
    project_id: str
    registry_entity_id: Optional[str] = None
    registry_code: Optional[str] = None
    registry_name: Optional[str] = None
    sequence_id: Optional[str] = None
    sequence_revision_id: Optional[str] = None
    sequence_revision_number: Optional[int] = None
    sample_type: SampleType
    name: str
    description: Optional[str] = None
    current_location_id: Optional[str] = None
    location_code: Optional[str] = None
    location_name: Optional[str] = None
    quantity: float
    quantity_unit: str
    concentration: Optional[float] = None
    concentration_unit: Optional[str] = None
    volume: Optional[float] = None
    volume_unit: Optional[str] = None
    purity: Optional[float] = None
    storage_temperature_c: Optional[float] = None
    status: SampleStatus
    parent_sample_id: Optional[str] = None
    parent_sample_code: Optional[str] = None
    sample_metadata: Dict[str, Any] = Field(default_factory=dict)
    created_by: str
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class SampleDetailDTO(SampleSummaryDTO):
    child_aliquots: List[SampleSummaryDTO] = Field(default_factory=list)
    linked_notebook_entries: List[Dict[str, Any]] = Field(default_factory=list)
    transaction_count: int = 0


class SampleListResponse(BaseModel):
    total: int
    offset: int
    limit: int
    items: List[SampleSummaryDTO]
