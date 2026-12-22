"""Phase 10: Shared DB-backed auth state (JWT revocation & rate-limit events) for multi-worker deployments.

Revision ID: 0006_phase10_auth_state
Revises: 0005_phase4_workflows
Create Date: 2026-12-22
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0006_phase10_auth_state"
down_revision: Union[str, None] = "0005_phase4_workflows"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "revoked_tokens",
        sa.Column("jti", sa.String(length=64), primary_key=True),
        sa.Column("expires_at", sa.Integer(), nullable=False),
        sa.Column("revoked_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_revoked_tokens_expires_at", "revoked_tokens", ["expires_at"])

    op.create_table(
        "auth_rate_events",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("bucket_key", sa.String(length=255), nullable=False),
        sa.Column("occurred_at", sa.Integer(), nullable=False),
    )
    op.create_index("ix_auth_rate_events_bucket_time", "auth_rate_events", ["bucket_key", "occurred_at"])
    op.create_index("ix_auth_rate_events_occurred_at", "auth_rate_events", ["occurred_at"])


def downgrade() -> None:
    op.drop_index("ix_auth_rate_events_occurred_at", table_name="auth_rate_events")
    op.drop_index("ix_auth_rate_events_bucket_time", table_name="auth_rate_events")
    op.drop_table("auth_rate_events")

    op.drop_index("ix_revoked_tokens_expires_at", table_name="revoked_tokens")
    op.drop_table("revoked_tokens")
