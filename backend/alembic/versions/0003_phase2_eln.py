"""Phase 2: Auth users foundation, protocols, ELN entries, revisions, results, links, and attachments.

Revision ID: 0003_phase2_eln
Revises: 0002_phase1_registry
Create Date: 2026-12-22
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0003_phase2_eln"
down_revision: Union[str, None] = "0002_phase1_registry"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

JSONB_COMPAT = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    # 1. Users authentication foundation
    op.create_table(
        "users",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("display_name", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("email", name="uq_users_email"),
    )
    op.create_index("ix_users_id", "users", ["id"])
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    # 2. Allow 'researcher' role in project_members while preserving existing roles
    with op.batch_alter_table("project_members") as batch_op:
        batch_op.drop_constraint("ck_project_member_role", type_="check")
        batch_op.create_check_constraint(
            "ck_project_member_role",
            "role IN ('owner', 'admin', 'editor', 'researcher', 'viewer')",
        )

    # 3. Protocols
    op.create_table(
        "protocols",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("protocol_code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("category", sa.String(length=100), nullable=True),
        sa.Column("project_id", sa.String(length=64), sa.ForeignKey("projects.id", ondelete="SET NULL"), nullable=True),
        sa.Column("organization_id", sa.String(length=64), sa.ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("author_id", sa.String(length=64), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="draft"),
        sa.Column("content", JSONB_COMPAT, nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("protocol_code", name="uq_protocols_protocol_code"),
        sa.CheckConstraint("status IN ('draft', 'active', 'archived')", name="ck_protocol_status"),
    )
    op.create_index("ix_protocols_id", "protocols", ["id"])
    op.create_index("ix_protocols_protocol_code", "protocols", ["protocol_code"], unique=True)
    op.create_index("ix_protocols_name", "protocols", ["name"])
    op.create_index("ix_protocols_category", "protocols", ["category"])
    op.create_index("ix_protocols_project_id", "protocols", ["project_id"])
    op.create_index("ix_protocols_organization_id", "protocols", ["organization_id"])
    op.create_index("ix_protocols_author_id", "protocols", ["author_id"])
    op.create_index("ix_protocols_status", "protocols", ["status"])
    op.create_index("ix_protocols_project_status", "protocols", ["project_id", "status"])

    # 4. Immutable protocol version snapshots
    op.create_table(
        "protocol_versions",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("protocol_id", sa.String(length=64), sa.ForeignKey("protocols.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("name_snapshot", sa.String(length=255), nullable=False),
        sa.Column("description_snapshot", sa.Text(), nullable=True),
        sa.Column("content_snapshot", JSONB_COMPAT, nullable=False, server_default="{}"),
        sa.Column("status_snapshot", sa.String(length=32), nullable=False),
        sa.Column("author_id", sa.String(length=64), nullable=False),
        sa.Column("change_description", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("protocol_id", "version_number", name="uq_protocol_version_number"),
    )
    op.create_index("ix_protocol_versions_id", "protocol_versions", ["id"])
    op.create_index("ix_protocol_versions_protocol_id", "protocol_versions", ["protocol_id"])

    # 5. Notebook entries
    op.create_table(
        "notebook_entries",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("entry_code", sa.String(length=64), nullable=False),
        sa.Column("project_id", sa.String(length=64), sa.ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("organization_id", sa.String(length=64), sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("entry_type", sa.String(length=64), nullable=False, server_default="experiment"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="draft"),
        sa.Column("author_id", sa.String(length=64), nullable=False),
        sa.Column("protocol_id", sa.String(length=64), sa.ForeignKey("protocols.id", ondelete="SET NULL"), nullable=True),
        sa.Column("protocol_version", sa.Integer(), nullable=True),
        sa.Column("content", JSONB_COMPAT, nullable=False, server_default="{}"),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("lock_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("started_at", sa.DateTime(), nullable=True),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("entry_code", name="uq_notebook_entries_entry_code"),
        sa.CheckConstraint(
            "status IN ('draft', 'in_progress', 'completed', 'reviewed', 'archived')",
            name="ck_notebook_entry_status",
        ),
        sa.CheckConstraint(
            "entry_type IN ('experiment', 'observation', 'protocol_execution', "
            "'analysis', 'research_note', 'validation_record')",
            name="ck_notebook_entry_type",
        ),
    )
    for col in [
        "id", "entry_code", "project_id", "organization_id", "title",
        "entry_type", "status", "author_id", "protocol_id",
    ]:
        op.create_index(f"ix_notebook_entries_{col}", "notebook_entries", [col], unique=(col == "entry_code"))
    op.create_index("ix_notebook_entries_project_status", "notebook_entries", ["project_id", "status"])
    op.create_index("ix_notebook_entries_type_status", "notebook_entries", ["entry_type", "status"])

    # 6. Entry version snapshots
    op.create_table(
        "entry_versions",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("entry_id", sa.String(length=64), sa.ForeignKey("notebook_entries.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("title_snapshot", sa.String(length=255), nullable=False),
        sa.Column("content_snapshot", JSONB_COMPAT, nullable=False, server_default="{}"),
        sa.Column("status_snapshot", sa.String(length=32), nullable=False),
        sa.Column("summary_snapshot", sa.Text(), nullable=True),
        sa.Column("author_id", sa.String(length=64), nullable=False),
        sa.Column("change_description", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("entry_id", "version_number", name="uq_entry_version_number"),
    )
    op.create_index("ix_entry_versions_id", "entry_versions", ["id"])
    op.create_index("ix_entry_versions_entry_id", "entry_versions", ["entry_id"])

    # 7. Structured experiment results
    op.create_table(
        "experiment_results",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("entry_id", sa.String(length=64), sa.ForeignKey("notebook_entries.id", ondelete="CASCADE"), nullable=False),
        sa.Column("result_type", sa.String(length=64), nullable=False, server_default="text"),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("data", JSONB_COMPAT, nullable=False, server_default="{}"),
        sa.Column("unit", sa.String(length=64), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("source_reference", sa.String(length=255), nullable=True),
        sa.Column("created_by", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.CheckConstraint(
            "result_type IN ('text', 'numeric', 'boolean', 'table', "
            "'analysis_output', 'gel_image', 'validation_observation', 'custom')",
            name="ck_experiment_result_type",
        ),
    )
    op.create_index("ix_experiment_results_id", "experiment_results", ["id"])
    op.create_index("ix_experiment_results_entry_id", "experiment_results", ["entry_id"])
    op.create_index("ix_experiment_results_result_type", "experiment_results", ["result_type"])

    # 8. Notebook-to-Registry / Sequence Revision / Entry links
    op.create_table(
        "notebook_entity_links",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("entry_id", sa.String(length=64), sa.ForeignKey("notebook_entries.id", ondelete="CASCADE"), nullable=False),
        sa.Column("registry_entity_id", sa.String(length=64), sa.ForeignKey("registry_entities.id", ondelete="SET NULL"), nullable=True),
        sa.Column("sequence_id", sa.String(length=64), sa.ForeignKey("sequences.id", ondelete="SET NULL"), nullable=True),
        sa.Column("sequence_revision_id", sa.String(length=64), sa.ForeignKey("sequence_versions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("sequence_revision_number", sa.Integer(), nullable=True),
        sa.Column("target_entry_id", sa.String(length=64), sa.ForeignKey("notebook_entries.id", ondelete="SET NULL"), nullable=True),
        sa.Column("relationship_type", sa.String(length=64), nullable=False, server_default="reference"),
        sa.Column("notes", sa.String(length=255), nullable=True),
        sa.Column("created_by", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.CheckConstraint(
            "registry_entity_id IS NOT NULL OR sequence_id IS NOT NULL OR target_entry_id IS NOT NULL",
            name="ck_notebook_link_target_required",
        ),
        sa.CheckConstraint(
            "relationship_type IN ('subject', 'construct', 'primer', 'template', 'product', "
            "'protocol_ref', 'entry_ref', 'reference')",
            name="ck_notebook_link_rel_type",
        ),
    )
    for col in ["id", "entry_id", "registry_entity_id", "sequence_id", "sequence_revision_id", "target_entry_id", "relationship_type"]:
        op.create_index(f"ix_notebook_entity_links_{col}", "notebook_entity_links", [col])
    op.create_index("ix_notebook_links_entry_entity", "notebook_entity_links", ["entry_id", "registry_entity_id"])

    # 9. Validated attachments metadata
    op.create_table(
        "notebook_attachments",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("entry_id", sa.String(length=64), sa.ForeignKey("notebook_entries.id", ondelete="CASCADE"), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("stored_filename", sa.String(length=255), nullable=False),
        sa.Column("content_type", sa.String(length=128), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256_checksum", sa.String(length=64), nullable=False),
        sa.Column("attachment_kind", sa.String(length=32), nullable=False, server_default="document"),
        sa.Column("description", sa.String(length=255), nullable=True),
        sa.Column("uploaded_by", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("stored_filename", name="uq_notebook_attachments_stored_filename"),
        sa.CheckConstraint(
            "attachment_kind IN ('gel_image', 'photo', 'protocol_doc', 'csv_data', 'sequence_file', 'document')",
            name="ck_notebook_attachment_kind",
        ),
    )
    op.create_index("ix_notebook_attachments_id", "notebook_attachments", ["id"])
    op.create_index("ix_notebook_attachments_entry_id", "notebook_attachments", ["entry_id"])


def downgrade() -> None:
    op.drop_index("ix_notebook_attachments_entry_id", table_name="notebook_attachments")
    op.drop_index("ix_notebook_attachments_id", table_name="notebook_attachments")
    op.drop_table("notebook_attachments")

    op.drop_index("ix_notebook_links_entry_entity", table_name="notebook_entity_links")
    for col in ["relationship_type", "target_entry_id", "sequence_revision_id", "sequence_id", "registry_entity_id", "entry_id", "id"]:
        op.drop_index(f"ix_notebook_entity_links_{col}", table_name="notebook_entity_links")
    op.drop_table("notebook_entity_links")

    op.drop_index("ix_experiment_results_result_type", table_name="experiment_results")
    op.drop_index("ix_experiment_results_entry_id", table_name="experiment_results")
    op.drop_index("ix_experiment_results_id", table_name="experiment_results")
    op.drop_table("experiment_results")

    op.drop_index("ix_entry_versions_entry_id", table_name="entry_versions")
    op.drop_index("ix_entry_versions_id", table_name="entry_versions")
    op.drop_table("entry_versions")

    op.drop_index("ix_notebook_entries_type_status", table_name="notebook_entries")
    op.drop_index("ix_notebook_entries_project_status", table_name="notebook_entries")
    for col in ["protocol_id", "author_id", "status", "entry_type", "title", "organization_id", "project_id", "entry_code", "id"]:
        op.drop_index(f"ix_notebook_entries_{col}", table_name="notebook_entries")
    op.drop_table("notebook_entries")

    op.drop_index("ix_protocol_versions_protocol_id", table_name="protocol_versions")
    op.drop_index("ix_protocol_versions_id", table_name="protocol_versions")
    op.drop_table("protocol_versions")

    op.drop_index("ix_protocols_project_status", table_name="protocols")
    for col in ["status", "author_id", "organization_id", "project_id", "category", "name", "protocol_code", "id"]:
        op.drop_index(f"ix_protocols_{col}", table_name="protocols")
    op.drop_table("protocols")

    with op.batch_alter_table("project_members") as batch_op:
        batch_op.drop_constraint("ck_project_member_role", type_="check")
        batch_op.create_check_constraint(
            "ck_project_member_role",
            "role IN ('owner', 'admin', 'editor', 'viewer')",
        )

    op.drop_index("ix_users_email", table_name="users")
    op.drop_index("ix_users_id", table_name="users")
    op.drop_table("users")
