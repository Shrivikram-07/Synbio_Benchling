"""Pydantic schemas for Phase 5 Grounded Scientific AI Assistant."""
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


class AiStatusDTO(BaseModel):
    enabled: bool
    provider: str
    model: Optional[str] = None
    mode: Literal["llm_grounded", "retrieval_only"]
    message: str


class AiAskRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=2000, description="Natural-language scientific data question")
    project_id: Optional[str] = Field(None, description="Optional project ID to restrict retrieval scope")
    max_records: int = Field(15, ge=1, le=30, description="Maximum number of grounded records to retrieve")


class AiCitationDTO(BaseModel):
    citation_key: str  # e.g. CIT-1
    record_type: str   # registry_entity | sequence | sequence_revision | sample | notebook_entry | protocol | workflow_run | workflow_task | experiment_result
    record_id: str
    code: Optional[str] = None
    title: str
    status: Optional[str] = None
    project_id: Optional[str] = None
    excerpt: str
    metadata: Dict[str, Any] = Field(default_factory=dict)


class AiAskResponse(BaseModel):
    question: str
    answer: str
    mode: Literal["llm_grounded", "retrieval_only"]
    provider: str
    model: Optional[str] = None
    insufficient_evidence: bool
    project_scope: List[str] = Field(default_factory=list)
    citations: List[AiCitationDTO] = Field(default_factory=list)
    retrieved_count: int = 0
    warning: Optional[str] = None
