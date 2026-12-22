"""SQLAlchemy ORM model for physical biological samples."""
import datetime
from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB

from app.database import Base

JSONB_COMPAT = JSON().with_variant(JSONB(), "postgresql")


def _utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)


class SampleRecord(Base):
    """
    Physical biological material tracked in inventory.
    Never duplicates nucleotide sequence data; references canonical Registry/sequence records
    and pins exact sequence_versions snapshot at registration time.
    """
    __tablename__ = "samples"
    __table_args__ = (
        CheckConstraint(
            "sample_type IN ('plasmid', 'DNA', 'RNA', 'protein', 'bacterial_stock', "
            "'cell_line', 'tissue', 'reagent', 'buffer', 'primer', 'oligo', "
            "'PCR_product', 'purified_product', 'other')",
            name="ck_sample_type",
        ),
        CheckConstraint(
            "status IN ('available', 'reserved', 'depleted', 'contaminated', 'discarded', 'archived')",
            name="ck_sample_status",
        ),
        CheckConstraint("quantity >= 0", name="ck_sample_quantity_nonneg"),
        CheckConstraint("concentration IS NULL OR concentration >= 0", name="ck_sample_concentration_nonneg"),
        CheckConstraint("volume IS NULL OR volume >= 0", name="ck_sample_volume_nonneg"),
        CheckConstraint("parent_sample_id IS NULL OR parent_sample_id != id", name="ck_sample_no_self_parent"),
        Index("ix_samples_proj_status", "project_id", "status"),
        Index("ix_samples_proj_type", "project_id", "sample_type"),
    )

    id = Column(String(64), primary_key=True, index=True)
    sample_code = Column(String(64), nullable=False, unique=True, index=True)
    organization_id = Column(String(64), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False, index=True)
    project_id = Column(String(64), ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False, index=True)

    # Canonical digital identity & pinned sequence revision (no sequence duplication)
    registry_entity_id = Column(String(64), ForeignKey("registry_entities.id", ondelete="SET NULL"), nullable=True, index=True)
    sequence_id = Column(String(64), ForeignKey("sequences.id", ondelete="SET NULL"), nullable=True, index=True)
    sequence_revision_id = Column(String(64), ForeignKey("sequence_versions.id", ondelete="SET NULL"), nullable=True, index=True)
    sequence_revision_number = Column(Integer, nullable=True)

    sample_type = Column(String(32), nullable=False, index=True)
    name = Column(String(255), nullable=False, index=True)
    description = Column(Text, nullable=True)

    current_location_id = Column(String(64), ForeignKey("inventory_locations.id", ondelete="RESTRICT"), nullable=True, index=True)
    quantity = Column(Float, nullable=False, default=0.0)
    quantity_unit = Column(String(32), nullable=False, default="uL")
    concentration = Column(Float, nullable=True)
    concentration_unit = Column(String(32), nullable=True)
    volume = Column(Float, nullable=True)
    volume_unit = Column(String(32), nullable=True)
    purity = Column(Float, nullable=True)
    storage_temperature_c = Column(Float, nullable=True)

    status = Column(String(32), nullable=False, default="available", index=True)
    parent_sample_id = Column(String(64), ForeignKey("samples.id", ondelete="RESTRICT"), nullable=True, index=True)
    sample_metadata = Column(JSONB_COMPAT, nullable=False, default=dict)
    created_by = Column(String(64), nullable=False, index=True)
    created_at = Column(DateTime, default=_utcnow)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)
