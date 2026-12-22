"""SQLAlchemy ORM model for immutable inventory transaction audit ledger."""
import datetime
from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    JSON,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB

from app.database import Base

JSONB_COMPAT = JSON().with_variant(JSONB(), "postgresql")


def _utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)


class InventoryTransactionRecord(Base):
    """
    Append-only immutable audit record for every sample creation, movement,
    aliquot, consumption, reservation, quantity adjustment, or disposal.
    """
    __tablename__ = "inventory_transactions"
    __table_args__ = (
        CheckConstraint(
            "transaction_type IN ('sample_created', 'received', 'moved', 'aliquoted', "
            "'consumed', 'quantity_adjusted', 'concentration_updated', 'reserved', "
            "'reservation_released', 'marked_depleted', 'marked_contaminated', "
            "'discarded', 'archived')",
            name="ck_inventory_transaction_type",
        ),
        CheckConstraint("quantity_before >= 0", name="ck_inv_txn_qbefore_nonneg"),
        CheckConstraint("quantity_after >= 0", name="ck_inv_txn_qafter_nonneg"),
        Index("ix_inv_txn_sample_created", "sample_id", "created_at"),
        Index("ix_inv_txn_proj_created", "project_id", "created_at"),
    )

    id = Column(String(64), primary_key=True, index=True)
    transaction_code = Column(String(64), nullable=False, unique=True, index=True)
    organization_id = Column(String(64), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False, index=True)
    project_id = Column(String(64), ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False, index=True)
    sample_id = Column(String(64), ForeignKey("samples.id", ondelete="RESTRICT"), nullable=False, index=True)
    transaction_type = Column(String(32), nullable=False, index=True)

    source_location_id = Column(String(64), ForeignKey("inventory_locations.id", ondelete="SET NULL"), nullable=True)
    destination_location_id = Column(String(64), ForeignKey("inventory_locations.id", ondelete="SET NULL"), nullable=True)

    quantity_before = Column(Float, nullable=False)
    quantity_change = Column(Float, nullable=False)
    quantity_after = Column(Float, nullable=False)
    quantity_unit = Column(String(32), nullable=False)

    concentration_before = Column(Float, nullable=True)
    concentration_after = Column(Float, nullable=True)

    notes = Column(Text, nullable=True)
    related_notebook_entry_id = Column(String(64), ForeignKey("notebook_entries.id", ondelete="SET NULL"), nullable=True, index=True)
    performed_by = Column(String(64), nullable=False, index=True)
    transaction_metadata = Column(JSONB_COMPAT, nullable=False, default=dict)
    created_at = Column(DateTime, default=_utcnow)
