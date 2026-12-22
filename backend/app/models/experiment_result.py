"""SQLAlchemy ORM model for structured scientific experiment results."""
import datetime
from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, JSON, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship

from app.database import Base

JSONB_COMPAT = JSON().with_variant(JSONB(), "postgresql")


def _utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)


class ExperimentResultRecord(Base):
    """Structured result record linked relationally to a notebook entry."""
    __tablename__ = "experiment_results"
    __table_args__ = (
        CheckConstraint(
            "result_type IN ('text', 'numeric', 'boolean', 'table', "
            "'analysis_output', 'gel_image', 'validation_observation', 'custom')",
            name="ck_experiment_result_type",
        ),
    )

    id = Column(String(64), primary_key=True, index=True)
    entry_id = Column(String(64), ForeignKey("notebook_entries.id", ondelete="CASCADE"), nullable=False, index=True)
    result_type = Column(String(64), nullable=False, default="text", index=True)
    name = Column(String(255), nullable=False)
    data = Column(JSONB_COMPAT, nullable=False, default=dict)
    unit = Column(String(64), nullable=True)
    notes = Column(Text, nullable=True)
    source_reference = Column(String(255), nullable=True)
    created_by = Column(String(64), nullable=False)
    created_at = Column(DateTime, default=_utcnow)

    entry = relationship("NotebookEntryRecord", back_populates="results")
