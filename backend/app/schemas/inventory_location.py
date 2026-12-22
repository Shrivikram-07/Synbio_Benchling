from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field

LocationType = Literal[
    "laboratory",
    "room",
    "refrigerator",
    "freezer",
    "cabinet",
    "rack",
    "box",
    "drawer",
    "shelf",
    "container",
    "position",
]

LocationStatus = Literal["active", "inactive", "decommissioned"]


class LocationCreate(BaseModel):
    project_id: str = Field(..., min_length=1, max_length=64)
    parent_location_id: Optional[str] = None
    name: str = Field(..., min_length=1, max_length=255)
    location_type: LocationType
    description: Optional[str] = None
    capacity: Optional[int] = Field(None, ge=0)
    capacity_unit: Optional[str] = Field(None, max_length=32)
    temperature_c: Optional[float] = None
    location_metadata: Dict[str, Any] = Field(default_factory=dict)


class LocationUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    location_type: Optional[LocationType] = None
    description: Optional[str] = None
    capacity: Optional[int] = Field(None, ge=0)
    capacity_unit: Optional[str] = Field(None, max_length=32)
    temperature_c: Optional[float] = None
    location_metadata: Optional[Dict[str, Any]] = None


class LocationStatusUpdate(BaseModel):
    status: LocationStatus


class LocationMoveRequest(BaseModel):
    new_parent_location_id: Optional[str] = Field(
        None, description="Null moves location to the project root."
    )


class LocationDTO(BaseModel):
    id: str
    location_code: str
    organization_id: str
    project_id: str
    parent_location_id: Optional[str] = None
    parent_location_code: Optional[str] = None
    parent_location_name: Optional[str] = None
    name: str
    location_type: LocationType
    description: Optional[str] = None
    capacity: Optional[int] = None
    capacity_unit: Optional[str] = None
    temperature_c: Optional[float] = None
    status: LocationStatus
    location_metadata: Dict[str, Any] = Field(default_factory=dict)
    created_by: str
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    child_count: int = 0
    sample_count: int = 0


class LocationTreeNodeDTO(LocationDTO):
    children: List["LocationTreeNodeDTO"] = Field(default_factory=list)


LocationTreeNodeDTO.model_rebuild()
