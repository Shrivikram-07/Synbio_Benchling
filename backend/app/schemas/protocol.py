from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field

ProtocolStatus = Literal["draft", "active", "archived"]


class ProtocolCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    category: Optional[str] = Field(None, max_length=100)
    project_id: Optional[str] = Field(None, description="Null creates a global reusable protocol template.")
    organization_id: Optional[str] = None
    status: ProtocolStatus = "draft"
    content: Dict[str, Any] = Field(default_factory=dict)


class ProtocolUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    category: Optional[str] = Field(None, max_length=100)
    status: Optional[ProtocolStatus] = None
    content: Optional[Dict[str, Any]] = None
    change_description: Optional[str] = Field(None, max_length=255)
    bump_version: bool = True


class ProtocolVersionDTO(BaseModel):
    id: str
    protocol_id: str
    version_number: int
    name_snapshot: str
    description_snapshot: Optional[str] = None
    content_snapshot: Dict[str, Any] = Field(default_factory=dict)
    status_snapshot: ProtocolStatus
    author_id: str
    change_description: Optional[str] = None
    created_at: Optional[datetime] = None


class ProtocolDTO(BaseModel):
    id: str
    protocol_code: str
    name: str
    description: Optional[str] = None
    category: Optional[str] = None
    project_id: Optional[str] = None
    organization_id: Optional[str] = None
    author_id: str
    version_number: int
    status: ProtocolStatus
    content: Dict[str, Any] = Field(default_factory=dict)
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class ProtocolListResponse(BaseModel):
    total: int
    items: List[ProtocolDTO]
