"""Phase 3: Inventory locations, biological samples, immutable transactions, and ELN sample links.

Revision ID: 0004_phase3_inventory
Revises: 0003_phase2_eln
Create Date: 2026-12-22
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0004_phase3_inventory"
down_revision: Union[str, None] = "0003_phase2_eln"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

JSONB_COMPAT = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    # 1. Hierarchical storage locations
    op.create_table(
        "inventory_locations",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("location_code", sa.String(length=64), nullable=False),
        sa.Column("organization_id", sa.String(length=64), sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("project_id", sa.String(length=64), sa.ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("parent_location_id", sa.String(length=64), sa.ForeignKey("inventory_locations.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("location_type", sa.String(length=32), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("capacity", sa.Integer(), nullable=True),
        sa.Column("capacity_unit", sa.String(length=32), nullable=True),
        sa.Column("temperature_c", sa.Float(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="active"),
        sa.Column("location_metadata", JSONB_COMPAT, nullable=False, server_default="{}"),
        sa.Column("created_by", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("location_code", name="uq_inventory_locations_code"),
        sa.CheckConstraint(
            "location_type IN ('laboratory', 'room', 'refrigerator', 'freezer', 'cabinet', "
            "'rack', 'box', 'drawer', 'shelf', 'container', 'position')",
            name="ck_inventory_location_type",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'inactive', 'decommissioned')",
            name="ck_inventory_location_status",
        ),
        sa.CheckConstraint(
            "parent_location_id IS NULL OR parent_location_id != id",
            name="ck_inventory_location_no_self_parent",
        ),
        sa.CheckConstraint(
            "capacity IS NULL OR capacity >= 0",
            name="ck_inventory_location_capacity_nonneg",
        ),
    )
    for col in ["id", "location_code", "organization_id", "project_id", "parent_location_id", "name", "location_type", "status"]:
        op.create_index(f"ix_inventory_locations_{col}", "inventory_locations", [col], unique=(col == "location_code"))
    op.create_index("ix_inventory_locations_proj_status", "inventory_locations", ["project_id", "status"])

    # 2. Physical biological samples (references canonical Registry/sequence + pinned revision; never duplicates DNA)
    op.create_table(
        "samples",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("sample_code", sa.String(length=64), nullable=False),
        sa.Column("organization_id", sa.String(length=64), sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("project_id", sa.String(length=64), sa.ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("registry_entity_id", sa.String(length=64), sa.ForeignKey("registry_entities.id", ondelete="SET NULL"), nullable=True),
        sa.Column("sequence_id", sa.String(length=64), sa.ForeignKey("sequences.id", ondelete="SET NULL"), nullable=True),
        sa.Column("sequence_revision_id", sa.String(length=64), sa.ForeignKey("sequence_versions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("sequence_revision_number", sa.Integer(), nullable=True),
        sa.Column("sample_type", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("current_location_id", sa.String(length=64), sa.ForeignKey("inventory_locations.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("quantity", sa.Float(), nullable=False, server_default="0"),
        sa.Column("quantity_unit", sa.String(length=32), nullable=False, server_default="uL"),
        sa.Column("concentration", sa.Float(), nullable=True),
        sa.Column("concentration_unit", sa.String(length=32), nullable=True),
        sa.Column("volume", sa.Float(), nullable=True),
        sa.Column("volume_unit", sa.String(length=32), nullable=True),
        sa.Column("purity", sa.Float(), nullable=True),
        sa.Column("storage_temperature_c", sa.Float(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="available"),
        sa.Column("parent_sample_id", sa.String(length=64), sa.ForeignKey("samples.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("sample_metadata", JSONB_COMPAT, nullable=False, server_default="{}"),
        sa.Column("created_by", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("sample_code", name="uq_samples_code"),
        sa.CheckConstraint(
            "sample_type IN ('plasmid', 'DNA', 'RNA', 'protein', 'bacterial_stock', "
            "'cell_line', 'tissue', 'reagent', 'buffer', 'primer', 'oligo', "
            "'PCR_product', 'purified_product', 'other')",
            name="ck_sample_type",
        ),
        sa.CheckConstraint(
            "status IN ('available', 'reserved', 'depleted', 'contaminated', 'discarded', 'archived')",
            name="ck_sample_status",
        ),
        sa.CheckConstraint("quantity >= 0", name="ck_sample_quantity_nonneg"),
        sa.CheckConstraint("concentration IS NULL OR concentration >= 0", name="ck_sample_concentration_nonneg"),
        sa.CheckConstraint("volume IS NULL OR volume >= 0", name="ck_sample_volume_nonneg"),
        sa.CheckConstraint("parent_sample_id IS NULL OR parent_sample_id != id", name="ck_sample_no_self_parent"),
    )
    for col in [
        "id", "sample_code", "organization_id", "project_id", "registry_entity_id",
        "sequence_id", "sequence_revision_id", "sample_type", "name",
        "current_location_id", "status", "parent_sample_id", "created_by",
    ]:
        op.create_index(f"ix_samples_{col}", "samples", [col], unique=(col == "sample_code"))
    op.create_index("ix_samples_proj_status", "samples", ["project_id", "status"])
    op.create_index("ix_samples_proj_type", "samples", ["project_id", "sample_type"])

    # 3. Immutable inventory transactions audit ledger
    op.create_table(
        "inventory_transactions",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("transaction_code", sa.String(length=64), nullable=False),
        sa.Column("organization_id", sa.String(length=64), sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("project_id", sa.String(length=64), sa.ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("sample_id", sa.String(length=64), sa.ForeignKey("samples.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("transaction_type", sa.String(length=32), nullable=False),
        sa.Column("source_location_id", sa.String(length=64), sa.ForeignKey("inventory_locations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("destination_location_id", sa.String(length=64), sa.ForeignKey("inventory_locations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("quantity_before", sa.Float(), nullable=False),
        sa.Column("quantity_change", sa.Float(), nullable=False),
        sa.Column("quantity_after", sa.Float(), nullable=False),
        sa.Column("quantity_unit", sa.String(length=32), nullable=False),
        sa.Column("concentration_before", sa.Float(), nullable=True),
        sa.Column("concentration_after", sa.Float(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("related_notebook_entry_id", sa.String(length=64), sa.ForeignKey("notebook_entries.id", ondelete="SET NULL"), nullable=True),
        sa.Column("performed_by", sa.String(length=64), nullable=False),
        sa.Column("transaction_metadata", JSONB_COMPAT, nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("transaction_code", name="uq_inventory_transactions_code"),
        sa.CheckConstraint(
            "transaction_type IN ('sample_created', 'received', 'moved', 'aliquoted', "
            "'consumed', 'quantity_adjusted', 'concentration_updated', 'reserved', "
            "'reservation_released', 'marked_depleted', 'marked_contaminated', "
            "'discarded', 'archived')",
            name="ck_inventory_transaction_type",
        ),
        sa.CheckConstraint("quantity_before >= 0", name="ck_inv_txn_qbefore_nonneg"),
        sa.CheckConstraint("quantity_after >= 0", name="ck_inv_txn_qafter_nonneg"),
    )
    for col in [
        "id", "transaction_code", "organization_id", "project_id", "sample_id",
        "transaction_type", "related_notebook_entry_id", "performed_by",
    ]:
        op.create_index(f"ix_inventory_transactions_{col}", "inventory_transactions", [col], unique=(col == "transaction_code"))
    op.create_index("ix_inv_txn_sample_created", "inventory_transactions", ["sample_id", "created_at"])
    op.create_index("ix_inv_txn_proj_created", "inventory_transactions", ["project_id", "created_at"])

    # 4. Extend notebook_entity_links so ELN entries can link directly to physical samples
    with op.batch_alter_table("notebook_entity_links") as batch_op:
        batch_op.add_column(sa.Column("sample_id", sa.String(length=64), nullable=True))
        batch_op.create_foreign_key(
            "fk_notebook_links_sample_id",
            "samples",
            ["sample_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index("ix_notebook_entity_links_sample_id", ["sample_id"])
        batch_op.drop_constraint("ck_notebook_link_target_required", type_="check")
        batch_op.create_check_constraint(
            "ck_notebook_link_target_required",
            "registry_entity_id IS NOT NULL OR sequence_id IS NOT NULL OR target_entry_id IS NOT NULL OR sample_id IS NOT NULL",
        )
        batch_op.drop_constraint("ck_notebook_link_rel_type", type_="check")
        batch_op.create_check_constraint(
            "ck_notebook_link_rel_type",
            "relationship_type IN ('subject', 'construct', 'primer', 'template', 'product', "
            "'sample', 'protocol_ref', 'entry_ref', 'reference')",
        )


def downgrade() -> None:
    with op.batch_alter_table("notebook_entity_links") as batch_op:
        batch_op.drop_constraint("ck_notebook_link_rel_type", type_="check")
        batch_op.create_check_constraint(
            "ck_notebook_link_rel_type",
            "relationship_type IN ('subject', 'construct', 'primer', 'template', 'product', "
            "'protocol_ref', 'entry_ref', 'reference')",
        )
        batch_op.drop_constraint("ck_notebook_link_target_required", type_="check")
        batch_op.create_check_constraint(
            "ck_notebook_link_target_required",
            "registry_entity_id IS NOT NULL OR sequence_id IS NOT NULL OR target_entry_id IS NOT NULL",
        )
        batch_op.drop_index("ix_notebook_entity_links_sample_id")
        batch_op.drop_constraint("fk_notebook_links_sample_id", type_="foreignkey")
        batch_op.drop_column("sample_id")

    op.drop_index("ix_inv_txn_proj_created", table_name="inventory_transactions")
    op.drop_index("ix_inv_txn_sample_created", table_name="inventory_transactions")
    for col in [
        "performed_by", "related_notebook_entry_id", "transaction_type", "sample_id",
        "project_id", "organization_id", "transaction_code", "id",
    ]:
        op.drop_index(f"ix_inventory_transactions_{col}", table_name="inventory_transactions")
    op.drop_table("inventory_transactions")

    op.drop_index("ix_samples_proj_type", table_name="samples")
    op.drop_index("ix_samples_proj_status", table_name="samples")
    for col in [
        "created_by", "parent_sample_id", "status", "current_location_id", "name",
        "sample_type", "sequence_revision_id", "sequence_id", "registry_entity_id",
        "project_id", "organization_id", "sample_code", "id",
    ]:
        op.drop_index(f"ix_samples_{col}", table_name="samples")
    op.drop_table("samples")

    op.drop_index("ix_inventory_locations_proj_status", table_name="inventory_locations")
    for col in ["status", "location_type", "name", "parent_location_id", "project_id", "organization_id", "location_code", "id"]:
        op.drop_index(f"ix_inventory_locations_{col}", table_name="inventory_locations")
    op.drop_table("inventory_locations")
