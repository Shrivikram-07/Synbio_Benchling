"""Baseline existing SynDatax DNA Engineering Suite schema.

Revision ID: 0001_baseline
Revises:
Create Date: 2026-12-22
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0001_baseline"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

JSONB_COMPAT = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "projects",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("owner_id", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_projects_id", "projects", ["id"])

    op.create_table(
        "sequences",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("project_id", sa.String(length=64), sa.ForeignKey("projects.id"), nullable=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("nucleotide_sequence", sa.Text(), nullable=False),
        sa.Column("length", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("topology", sa.String(length=20), nullable=False, server_default="circular"),
        sa.Column("molecule_type", sa.String(length=20), nullable=True, server_default="DNA"),
        sa.Column("source_format", sa.String(length=20), nullable=True, server_default="GenBank"),
        sa.Column("checksum", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_sequences_id", "sequences", ["id"])
    op.create_index("ix_sequences_project_id", "sequences", ["project_id"])
    op.create_index("ix_sequences_name", "sequences", ["name"])

    op.create_table(
        "sequence_features",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("sequence_id", sa.String(length=64), sa.ForeignKey("sequences.id"), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("feature_type", sa.String(length=64), nullable=False),
        sa.Column("start", sa.BigInteger(), nullable=False),
        sa.Column("end", sa.BigInteger(), nullable=False),
        sa.Column("strand", sa.SmallInteger(), nullable=True, server_default="1"),
        sa.Column("color", sa.String(length=32), nullable=True),
        sa.Column("qualifiers", JSONB_COMPAT, nullable=True),
    )
    op.create_index("ix_sequence_features_id", "sequence_features", ["id"])
    op.create_index("ix_sequence_features_sequence_id", "sequence_features", ["sequence_id"])

    op.create_table(
        "sequence_versions",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("sequence_id", sa.String(length=64), sa.ForeignKey("sequences.id"), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("sequence_snapshot", sa.Text(), nullable=False),
        sa.Column("operation_description", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_sequence_versions_id", "sequence_versions", ["id"])
    op.create_index("ix_sequence_versions_sequence_id", "sequence_versions", ["sequence_id"])

    op.create_table(
        "external_references",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("accession", sa.String(length=64), nullable=False),
        sa.Column("source", sa.String(length=64), nullable=True, server_default="NCBI GenBank"),
        sa.Column("version", sa.String(length=32), nullable=True),
        sa.Column("retrieved_at", sa.DateTime(), nullable=True),
        sa.Column("record_metadata", JSONB_COMPAT, nullable=True),
    )
    op.create_index("ix_external_references_id", "external_references", ["id"])
    op.create_index("ix_external_references_accession", "external_references", ["accession"])


def downgrade() -> None:
    op.drop_index("ix_external_references_accession", table_name="external_references")
    op.drop_index("ix_external_references_id", table_name="external_references")
    op.drop_table("external_references")

    op.drop_index("ix_sequence_versions_sequence_id", table_name="sequence_versions")
    op.drop_index("ix_sequence_versions_id", table_name="sequence_versions")
    op.drop_table("sequence_versions")

    op.drop_index("ix_sequence_features_sequence_id", table_name="sequence_features")
    op.drop_index("ix_sequence_features_id", table_name="sequence_features")
    op.drop_table("sequence_features")

    op.drop_index("ix_sequences_name", table_name="sequences")
    op.drop_index("ix_sequences_project_id", table_name="sequences")
    op.drop_index("ix_sequences_id", table_name="sequences")
    op.drop_table("sequences")

    op.drop_index("ix_projects_id", table_name="projects")
    op.drop_table("projects")
