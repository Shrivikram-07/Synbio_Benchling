"""SQLAlchemy ORM models for Electronic Lab Notebook entries, record links, and attachments."""
import datetime
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship

from app.database import Base

JSONB_COMPAT = JSON().with_variant(JSONB(), "postgresql")


def _utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)


class NotebookEntryRecord(Base):
    """Scientific electronic lab notebook entry and experimental record."""
    __tablename__ = "notebook_entries"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'in_progress', 'completed', 'reviewed', 'archived')",
            name="ck_notebook_entry_status",
        ),
        CheckConstraint(
            "entry_type IN ('experiment', 'observation', 'protocol_execution', "
            "'analysis', 'research_note', 'validation_record')",
            name="ck_notebook_entry_type",
        ),
        Index("ix_notebook_entries_project_status", "project_id", "status"),
        Index("ix_notebook_entries_type_status", "entry_type", "status"),
    )

    id = Column(String(64), primary_key=True, index=True)
    entry_code = Column(String(64), nullable=False, unique=True, index=True)
    project_id = Column(String(64), ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False, index=True)
    organization_id = Column(String(64), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False, index=True)
    title = Column(String(255), nullable=False, index=True)
    entry_type = Column(String(64), nullable=False, default="experiment", index=True)
    status = Column(String(32), nullable=False, default="draft", index=True)
    author_id = Column(String(64), nullable=False, index=True)
    protocol_id = Column(String(64), ForeignKey("protocols.id", ondelete="SET NULL"), nullable=True, index=True)
    protocol_version = Column(Integer, nullable=True)
    content = Column(JSONB_COMPAT, nullable=False, default=dict)
    summary = Column(Text, nullable=True)
    # Optimistic concurrency counter prevents silent overwrites during autosave
    lock_version = Column(Integer, nullable=False, default=1)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=_utcnow)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)

    protocol = relationship("ProtocolRecord", back_populates="entries")
    versions = relationship("EntryVersionRecord", back_populates="entry", cascade="all, delete-orphan")
    results = relationship("ExperimentResultRecord", back_populates="entry", cascade="all, delete-orphan")
    links = relationship(
        "NotebookEntityLinkRecord",
        foreign_keys="NotebookEntityLinkRecord.entry_id",
        back_populates="entry",
        cascade="all, delete-orphan",
    )
    attachments = relationship("NotebookAttachmentRecord", back_populates="entry", cascade="all, delete-orphan")


class NotebookEntityLinkRecord(Base):
    """Relational link connecting a notebook entry to Registry entities, sequences, pinned revisions, or entries."""
    __tablename__ = "notebook_entity_links"
    __table_args__ = (
        CheckConstraint(
            "registry_entity_id IS NOT NULL OR sequence_id IS NOT NULL OR target_entry_id IS NOT NULL OR sample_id IS NOT NULL",
            name="ck_notebook_link_target_required",
        ),
        CheckConstraint(
            "relationship_type IN ('subject', 'construct', 'primer', 'template', 'product', "
            "'sample', 'protocol_ref', 'entry_ref', 'reference')",
            name="ck_notebook_link_rel_type",
        ),
        Index("ix_notebook_links_entry_entity", "entry_id", "registry_entity_id"),
    )

    id = Column(String(64), primary_key=True, index=True)
    entry_id = Column(String(64), ForeignKey("notebook_entries.id", ondelete="CASCADE"), nullable=False, index=True)
    registry_entity_id = Column(String(64), ForeignKey("registry_entities.id", ondelete="SET NULL"), nullable=True, index=True)
    sample_id = Column(String(64), ForeignKey("samples.id", ondelete="SET NULL"), nullable=True, index=True)
    sequence_id = Column(String(64), ForeignKey("sequences.id", ondelete="SET NULL"), nullable=True, index=True)
    sequence_revision_id = Column(String(64), ForeignKey("sequence_versions.id", ondelete="SET NULL"), nullable=True, index=True)
    sequence_revision_number = Column(Integer, nullable=True)
    target_entry_id = Column(String(64), ForeignKey("notebook_entries.id", ondelete="SET NULL"), nullable=True, index=True)
    relationship_type = Column(String(64), nullable=False, default="reference", index=True)
    notes = Column(String(255), nullable=True)
    created_by = Column(String(64), nullable=False)
    created_at = Column(DateTime, default=_utcnow)

    entry = relationship("NotebookEntryRecord", foreign_keys=[entry_id], back_populates="links")


class NotebookAttachmentRecord(Base):
    """Validated file/image attachment metadata stored safely outside webroot."""
    __tablename__ = "notebook_attachments"
    __table_args__ = (
        CheckConstraint(
            "attachment_kind IN ('gel_image', 'photo', 'protocol_doc', 'csv_data', 'sequence_file', 'document')",
            name="ck_notebook_attachment_kind",
        ),
    )

    id = Column(String(64), primary_key=True, index=True)
    entry_id = Column(String(64), ForeignKey("notebook_entries.id", ondelete="CASCADE"), nullable=False, index=True)
    original_filename = Column(String(255), nullable=False)
    stored_filename = Column(String(255), nullable=False, unique=True)
    content_type = Column(String(128), nullable=False)
    size_bytes = Column(BigInteger, nullable=False)
    sha256_checksum = Column(String(64), nullable=False)
    attachment_kind = Column(String(32), nullable=False, default="document")
    description = Column(String(255), nullable=True)
    uploaded_by = Column(String(64), nullable=False)
    created_at = Column(DateTime, default=_utcnow)

    entry = relationship("NotebookEntryRecord", back_populates="attachments")
