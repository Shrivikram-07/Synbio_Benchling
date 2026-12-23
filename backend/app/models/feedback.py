"""User feedback and admin audit log ORM models."""
import datetime
from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    JSON,
    SmallInteger,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB
from app.database import Base

JSONB_COMPAT = JSON().with_variant(JSONB(), "postgresql")


def _utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)


FEEDBACK_CATEGORIES = (
    "bug_report",
    "feature_request",
    "ui_ux",
    "scientific",
    "general",
)

FEEDBACK_STATUSES = (
    "new",
    "in_review",
    "planned",
    "resolved",
    "rejected",
)


class FeedbackRecord(Base):
    """Stores user-submitted feedback and private administrator triage fields."""

    __tablename__ = "feedback"
    __table_args__ = (
        CheckConstraint(
            "category IN ('bug_report', 'feature_request', 'ui_ux', 'scientific', 'general')",
            name="ck_feedback_category",
        ),
        CheckConstraint(
            "status IN ('new', 'in_review', 'planned', 'resolved', 'rejected')",
            name="ck_feedback_status",
        ),
        CheckConstraint(
            "rating IS NULL OR (rating >= 1 AND rating <= 5)",
            name="ck_feedback_rating_range",
        ),
        Index("ix_feedback_status_created", "status", "created_at"),
    )

    id = Column(String(64), primary_key=True, index=True)
    user_id = Column(
        String(64),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    category = Column(String(40), nullable=False, index=True)
    subject = Column(String(200), nullable=False)
    message = Column(Text, nullable=False)
    name = Column(String(120), nullable=True)
    email = Column(String(255), nullable=True)
    rating = Column(SmallInteger, nullable=True)
    module = Column(String(64), nullable=True)
    device_category = Column(String(32), nullable=True)
    status = Column(String(24), nullable=False, default="new", index=True)
    admin_notes = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=_utcnow, index=True)
    updated_at = Column(DateTime, nullable=False, default=_utcnow, onupdate=_utcnow)
    resolved_at = Column(DateTime, nullable=True)


class AdminAuditLogRecord(Base):
    """Immutable audit record for administrator actions on platform records."""

    __tablename__ = "admin_audit_logs"

    id = Column(String(64), primary_key=True, index=True)
    admin_user_id = Column(
        String(64),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    action = Column(String(64), nullable=False, index=True)
    target_id = Column(String(64), nullable=True, index=True)
    details = Column(JSONB_COMPAT, nullable=True)
    created_at = Column(DateTime, nullable=False, default=_utcnow, index=True)
