from datetime import datetime
from typing import Any, Dict, Literal, Optional
from pydantic import BaseModel, Field

ResultType = Literal[
    "text",
    "numeric",
    "boolean",
    "table",
    "analysis_output",
    "gel_image",
    "validation_observation",
    "custom",
]


class ExperimentResultCreate(BaseModel):
    result_type: ResultType = "text"
    name: str = Field(..., min_length=1, max_length=255)
    data: Dict[str, Any] = Field(default_factory=dict)
    unit: Optional[str] = Field(None, max_length=64)
    notes: Optional[str] = None
    source_reference: Optional[str] = Field(None, max_length=255)


class ExperimentResultUpdate(BaseModel):
    result_type: Optional[ResultType] = None
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    data: Optional[Dict[str, Any]] = None
    unit: Optional[str] = Field(None, max_length=64)
    notes: Optional[str] = None
    source_reference: Optional[str] = Field(None, max_length=255)


class ExperimentResultDTO(BaseModel):
    id: str
    entry_id: str
    result_type: ResultType
    name: str
    data: Dict[str, Any] = Field(default_factory=dict)
    unit: Optional[str] = None
    notes: Optional[str] = None
    source_reference: Optional[str] = None
    created_by: str
    created_at: Optional[datetime] = None
