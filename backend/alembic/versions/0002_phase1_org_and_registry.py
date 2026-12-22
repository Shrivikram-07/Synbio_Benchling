"""Phase 1: Organizations, project membership, and biological registry tables.

Revision ID: 0002_phase1_registry
Revises: 0001_baseline
Create Date: 2026-12-22
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0002_phase1_registry"
down_revision: Union[str, None] = "0001_baseline"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

JSONB_COMPAT = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    # 1. Organizations workspace table
    op.create_table(
        "organizations",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("settings", JSONB_COMPAT, nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("slug", name="uq_organizations_slug"),
    )
    op.create_index("ix_organizations_id", "organizations", ["id"])
    op.create_index("ix_organizations_slug", "organizations", ["slug"], unique=True)

    # 2. Backward-compatible extensions on existing projects table
    with op.batch_alter_table("projects") as batch_op:
        batch_op.add_column(sa.Column("organization_id", sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column("description", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("updated_at", sa.DateTime(), nullable=True))
        batch_op.create_foreign_key(
            "fk_projects_organization_id",
            "organizations",
            ["organization_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index("ix_projects_organization_id", ["organization_id"])
        batch_op.create_index("ix_projects_owner_id", ["owner_id"])

    # 3. Project-scoped membership / RBAC foundation
    op.create_table(
        "project_members",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column(
            "project_id",
            sa.String(length=64),
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("user_id", sa.String(length=64), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("display_name", sa.String(length=255), nullable=True),
        sa.Column("role", sa.String(length=32), nullable=False, server_default="viewer"),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("project_id", "user_id", name="uq_project_member_user"),
        sa.CheckConstraint("role IN ('owner', 'admin', 'editor', 'viewer')", name="ck_project_member_role"),
    )
    op.create_index("ix_project_members_id", "project_members", ["id"])
    op.create_index("ix_project_members_project_id", "project_members", ["project_id"])
    op.create_index("ix_project_members_user_id", "project_members", ["user_id"])

    # 4. Widen sequences.source_format from 20 -> 64 (prevents PostgreSQL truncation)
    with op.batch_alter_table("sequences") as batch_op:
        batch_op.alter_column(
            "source_format",
            existing_type=sa.String(length=20),
            type_=sa.String(length=64),
            existing_nullable=True,
        )

    # 5. Registry entities (references canonical sequences.id without duplicating DNA)
    op.create_table(
        "registry_entities",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("registry_id", sa.String(length=64), nullable=False),
        sa.Column(
            "organization_id",
            sa.String(length=64),
            sa.ForeignKey("organizations.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "project_id",
            sa.String(length=64),
            sa.ForeignKey("projects.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("entity_type", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("schema_name", sa.String(length=100), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="registered"),
        sa.Column(
            "sequence_id",
            sa.String(length=64),
            sa.ForeignKey("sequences.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column(
            "sequence_version_id",
            sa.String(length=64),
            sa.ForeignKey("sequence_versions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("sequence_version_number", sa.Integer(), nullable=True),
        sa.Column("entity_metadata", JSONB_COMPAT, nullable=False, server_default="{}"),
        sa.Column("tags", JSONB_COMPAT, nullable=False, server_default="[]"),
        sa.Column("owner_id", sa.String(length=64), nullable=True),
        sa.Column("created_by", sa.String(length=64), nullable=True),
        sa.Column("registered_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("registry_id", name="uq_registry_entities_registry_id"),
        sa.CheckConstraint(
            "entity_type IN ('plasmid', 'dna_sequence', 'rna_sequence', 'protein', "
            "'primer', 'sample', 'recombinant_construct', 'custom')",
            name="ck_registry_entity_type",
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'registered', 'verified', 'archived')",
            name="ck_registry_entity_status",
        ),
    )
    op.create_index("ix_registry_entities_id", "registry_entities", ["id"])
    op.create_index("ix_registry_entities_registry_id", "registry_entities", ["registry_id"], unique=True)
    op.create_index("ix_registry_entities_organization_id", "registry_entities", ["organization_id"])
    op.create_index("ix_registry_entities_project_id", "registry_entities", ["project_id"])
    op.create_index("ix_registry_entities_entity_type", "registry_entities", ["entity_type"])
    op.create_index("ix_registry_entities_name", "registry_entities", ["name"])
    op.create_index("ix_registry_entities_schema_name", "registry_entities", ["schema_name"])
    op.create_index("ix_registry_entities_status", "registry_entities", ["status"])
    op.create_index("ix_registry_entities_sequence_id", "registry_entities", ["sequence_id"])
    op.create_index("ix_registry_entities_sequence_version_id", "registry_entities", ["sequence_version_id"])
    op.create_index("ix_registry_entities_owner_id", "registry_entities", ["owner_id"])
    op.create_index("ix_registry_entities_type_status", "registry_entities", ["entity_type", "status"])
    op.create_index("ix_registry_entities_project_type", "registry_entities", ["project_id", "entity_type"])

    # 6. Typed lineage & cross-module relationship graph
    op.create_table(
        "entity_relationships",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column(
            "source_entity_id",
            sa.String(length=64),
            sa.ForeignKey("registry_entities.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "target_entity_id",
            sa.String(length=64),
            sa.ForeignKey("registry_entities.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("relationship_type", sa.String(length=64), nullable=False),
        sa.Column("label", sa.String(length=255), nullable=True),
        sa.Column("relationship_metadata", JSONB_COMPAT, nullable=False, server_default="{}"),
        sa.Column("created_by", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.CheckConstraint("source_entity_id != target_entity_id", name="ck_entity_rel_no_self_loop"),
        sa.CheckConstraint(
            "relationship_type IN ('derived_from', 'parent_of', 'has_sample', 'used_primer', "
            "'cloned_into', 'encodes', 'references', 'experiment_input', 'experiment_output', "
            "'associated_with')",
            name="ck_entity_rel_type",
        ),
        sa.UniqueConstraint(
            "source_entity_id",
            "target_entity_id",
            "relationship_type",
            name="uq_entity_relationship_edge",
        ),
    )
    op.create_index("ix_entity_relationships_id", "entity_relationships", ["id"])
    op.create_index("ix_entity_relationships_source_entity_id", "entity_relationships", ["source_entity_id"])
    op.create_index("ix_entity_relationships_target_entity_id", "entity_relationships", ["target_entity_id"])
    op.create_index("ix_entity_relationships_relationship_type", "entity_relationships", ["relationship_type"])


def downgrade() -> None:
    op.drop_index("ix_entity_relationships_relationship_type", table_name="entity_relationships")
    op.drop_index("ix_entity_relationships_target_entity_id", table_name="entity_relationships")
    op.drop_index("ix_entity_relationships_source_entity_id", table_name="entity_relationships")
    op.drop_index("ix_entity_relationships_id", table_name="entity_relationships")
    op.drop_table("entity_relationships")

    for idx in [
        "ix_registry_entities_project_type",
        "ix_registry_entities_type_status",
        "ix_registry_entities_owner_id",
        "ix_registry_entities_sequence_version_id",
        "ix_registry_entities_sequence_id",
        "ix_registry_entities_status",
        "ix_registry_entities_schema_name",
        "ix_registry_entities_name",
        "ix_registry_entities_entity_type",
        "ix_registry_entities_project_id",
        "ix_registry_entities_organization_id",
        "ix_registry_entities_registry_id",
        "ix_registry_entities_id",
    ]:
        op.drop_index(idx, table_name="registry_entities")
    op.drop_table("registry_entities")

    with op.batch_alter_table("sequences") as batch_op:
        batch_op.alter_column(
            "source_format",
            existing_type=sa.String(length=64),
            type_=sa.String(length=20),
            existing_nullable=True,
        )

    op.drop_index("ix_project_members_user_id", table_name="project_members")
    op.drop_index("ix_project_members_project_id", table_name="project_members")
    op.drop_index("ix_project_members_id", table_name="project_members")
    op.drop_table("project_members")

    with op.batch_alter_table("projects") as batch_op:
        batch_op.drop_index("ix_projects_owner_id")
        batch_op.drop_index("ix_projects_organization_id")
        batch_op.drop_constraint("fk_projects_organization_id", type_="foreignkey")
        batch_op.drop_column("updated_at")
        batch_op.drop_column("description")
        batch_op.drop_column("organization_id")

    op.drop_index("ix_organizations_slug", table_name="organizations")
    op.drop_index("ix_organizations_id", table_name="organizations")
    op.drop_table("organizations")
