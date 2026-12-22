"""SQLAlchemy ORM models for reusable scientific protocols and immutable protocol versions."""
import datetime
from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship

from app.database import Base

JSONB_COMPAT = JSON().with_variant(JSONB(), "postgresql")


def _utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)


class ProtocolRecord(Base):
    """Reusable scientific protocol definition (project-scoped or global template)."""
    __tablename__ = "protocols"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'active', 'archived')",
            name="ck_protocol_status",
        ),
        Index("ix_protocols_project_status", "project_id", "status"),
    )

    id = Column(String(64), primary_key=True, index=True)
    protocol_code = Column(String(64), nullable=False, unique=True, index=True)
    name = Column(String(255), nullable=False, index=True)
    description = Column(Text, nullable=True)
    category = Column(String(100), nullable=True, index=True)
    project_id = Column(String(64), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True, index=True)
    organization_id = Column(String(64), ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True, index=True)
    author_id = Column(String(64), nullable=False, index=True)
    version_number = Column(Integer, nullable=False, default=1)
    status = Column(String(32), nullable=False, default="draft", index=True)
    content = Column(JSONB_COMPAT, nullable=False, default=dict)
    created_at = Column(DateTime, default=_utcnow)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)

    versions = relationship("ProtocolVersionRecord", back_populates="protocol", cascade="all, delete-orphan")
    entries = relationship("NotebookEntryRecord", back_populates="protocol")


class ProtocolVersionRecord(Base):
    """Immutable snapshot of a protocol revision so historical experiments never drift."""
    __tablename__ = "protocol_versions"
    __table_args__ = (
        UniqueConstraint("protocol_id", "version_number", name="uq_protocol_version_number"),
    )

    id = Column(String(64), primary_key=True, index=True)
    protocol_id = Column(String(64), ForeignKey("protocols.id", ondelete="CASCADE"), nullable=False, index=True)
    version_number = Column(Integer, nullable=False, default=1)
    name_snapshot = Column(String(255), nullable=False)
    description_snapshot = Column(Text, nullable=True)
    content_snapshot = Column(JSONB_COMPAT, nullable=False, default=dict)
    status_snapshot = Column(String(32), nullable=False)
    author_id = Column(String(64), nullable=False)
    change_description = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=_utcnow)

    protocol = relationship("ProtocolRecord", back_populates="versions")
