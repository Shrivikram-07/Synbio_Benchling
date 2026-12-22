"""SQLAlchemy ORM model for immutable notebook entry revisions."""
import datetime
from sqlalchemy import Column, DateTime, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship

from app.database import Base

JSONB_COMPAT = JSON().with_variant(JSONB(), "postgresql")


def _utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)


class EntryVersionRecord(Base):
    """Immutable revision snapshot preserving historical notebook state."""
    __tablename__ = "entry_versions"
    __table_args__ = (
        UniqueConstraint("entry_id", "version_number", name="uq_entry_version_number"),
    )

    id = Column(String(64), primary_key=True, index=True)
    entry_id = Column(String(64), ForeignKey("notebook_entries.id", ondelete="CASCADE"), nullable=False, index=True)
    version_number = Column(Integer, nullable=False, default=1)
    title_snapshot = Column(String(255), nullable=False)
    content_snapshot = Column(JSONB_COMPAT, nullable=False, default=dict)
    status_snapshot = Column(String(32), nullable=False)
    summary_snapshot = Column(Text, nullable=True)
    author_id = Column(String(64), nullable=False)
    change_description = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=_utcnow)

    entry = relationship("NotebookEntryRecord", back_populates="versions")
