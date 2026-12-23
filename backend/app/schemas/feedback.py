import re
from datetime import datetime
from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field, field_validator

FeedbackCategory = Literal[
    "bug_report",
    "feature_request",
    "ui_ux",
    "scientific",
    "general",
]

FeedbackStatus = Literal[
    "new",
    "in_review",
    "planned",
    "resolved",
    "rejected",
]

DeviceCategory = Literal["desktop", "tablet", "mobile"]

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class FeedbackCreateRequest(BaseModel):
    category: FeedbackCategory
    subject: str = Field(..., min_length=3, max_length=160)
    message: str = Field(..., min_length=10, max_length=4000)
    name: Optional[str] = Field(default=None, max_length=120)
    email: Optional[str] = Field(default=None, max_length=255)
    rating: Optional[int] = Field(default=None, ge=1, le=5)
    module: Optional[str] = Field(default=None, max_length=64)
    device_category: Optional[DeviceCategory] = None

    @field_validator("subject")
    @classmethod
    def clean_subject(cls, v: str) -> str:
        s = v.strip()
        if len(s) < 3:
            raise ValueError("Subject must be at least 3 characters.")
        return s

    @field_validator("message")
    @classmethod
    def clean_message(cls, v: str) -> str:
        s = v.strip()
        if len(s) < 10:
            raise ValueError("Description must be at least 10 characters.")
        return s

    @field_validator("name")
    @classmethod
    def clean_name(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        s = v.strip()
        return s or None

    @field_validator("email")
    @classmethod
    def clean_email(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        s = v.strip()
        if not s:
            return None
        if not _EMAIL_RE.match(s):
            raise ValueError("Please provide a valid email address.")
        return s

    @field_validator("module")
    @classmethod
    def clean_module(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        s = re.sub(r"[^a-zA-Z0-9_/-]", "", v.strip().lower())
        return s[:64] or None


class FeedbackAdminUpdateRequest(BaseModel):
    status: Optional[FeedbackStatus] = None
    admin_notes: Optional[str] = Field(default=None, max_length=4000)

    @field_validator("admin_notes")
    @classmethod
    def clean_notes(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        return v.strip() or None


class FeedbackUserOut(BaseModel):
    """Public/submitter-safe view — never exposes private admin_notes or other users' PII."""

    id: str
    category: FeedbackCategory
    subject: str
    message: str
    rating: Optional[int] = None
    module: Optional[str] = None
    status: FeedbackStatus
    created_at: datetime
    updated_at: datetime
    resolved_at: Optional[datetime] = None


class FeedbackUserListResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: List[FeedbackUserOut]


class FeedbackAdminOut(BaseModel):
    """Administrator view including submitter contact details, user_id, and private admin_notes."""

    id: str
    user_id: Optional[str] = None
    category: FeedbackCategory
    subject: str
    message: str
    name: Optional[str] = None
    submitter_display: str
    email: Optional[str] = None
    rating: Optional[int] = None
    module: Optional[str] = None
    device_category: Optional[str] = None
    status: FeedbackStatus
    admin_notes: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    resolved_at: Optional[datetime] = None


class FeedbackAdminListResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: List[FeedbackAdminOut]


class FeedbackAnalyticsResponse(BaseModel):
    total: int
    by_status: Dict[str, int]
    by_category: Dict[str, int]
    average_rating: Optional[float] = None
    rated_count: int
