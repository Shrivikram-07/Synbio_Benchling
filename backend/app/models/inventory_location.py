"""SQLAlchemy ORM model for hierarchical physical laboratory storage locations."""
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
from sqlalchemy.orm import relationship

from app.database import Base

JSONB_COMPAT = JSON().with_variant(JSONB(), "postgresql")


def _utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)


class InventoryLocationRecord(Base):
    """Nested physical storage location (e.g. Lab -> Freezer -> Rack -> Box -> Position)."""
    __tablename__ = "inventory_locations"
    __table_args__ = (
        CheckConstraint(
            "location_type IN ('laboratory', 'room', 'refrigerator', 'freezer', 'cabinet', "
            "'rack', 'box', 'drawer', 'shelf', 'container', 'position')",
            name="ck_inventory_location_type",
        ),
        CheckConstraint(
            "status IN ('active', 'inactive', 'decommissioned')",
            name="ck_inventory_location_status",
        ),
        CheckConstraint(
            "parent_location_id IS NULL OR parent_location_id != id",
            name="ck_inventory_location_no_self_parent",
        ),
        CheckConstraint(
            "capacity IS NULL OR capacity >= 0",
            name="ck_inventory_location_capacity_nonneg",
        ),
        Index("ix_inventory_locations_proj_status", "project_id", "status"),
    )

    id = Column(String(64), primary_key=True, index=True)
    location_code = Column(String(64), nullable=False, unique=True, index=True)
    organization_id = Column(String(64), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False, index=True)
    project_id = Column(String(64), ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False, index=True)
    parent_location_id = Column(String(64), ForeignKey("inventory_locations.id", ondelete="RESTRICT"), nullable=True, index=True)
    name = Column(String(255), nullable=False, index=True)
    location_type = Column(String(32), nullable=False, index=True)
    description = Column(Text, nullable=True)
    capacity = Column(Integer, nullable=True)
    capacity_unit = Column(String(32), nullable=True)
    temperature_c = Column(Float, nullable=True)
    status = Column(String(32), nullable=False, default="active", index=True)
    location_metadata = Column(JSONB_COMPAT, nullable=False, default=dict)
    created_by = Column(String(64), nullable=False)
    created_at = Column(DateTime, default=_utcnow)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)

    children = relationship("InventoryLocationRecord", remote_side=[parent_location_id], viewonly=True)
