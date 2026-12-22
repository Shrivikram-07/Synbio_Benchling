"""Phase 4: Research Workflow Engine tables.

Revision ID: 0005_phase4_workflows
Revises: 0004_phase3_inventory
Create Date: 2026-12-22
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0005_phase4_workflows"
down_revision: Union[str, None] = "0004_phase3_inventory"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

JSONB_COMPAT = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    # 1. workflow_templates
    op.create_table(
        "workflow_templates",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("workflow_code", sa.String(length=64), nullable=False),
        sa.Column("organization_id", sa.String(length=64), sa.ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("project_id", sa.String(length=64), sa.ForeignKey("projects.id", ondelete="SET NULL"), nullable=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("category", sa.String(length=64), nullable=False, server_default="experiment"),
        sa.Column("version_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="active"),
        sa.Column("definition", JSONB_COMPAT, nullable=False, server_default="{}"),
        sa.Column("created_by", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("workflow_code", name="uq_wf_templates_code"),
        sa.CheckConstraint(
            "category IN ('plasmid_construction', 'cloning', 'PCR', 'primer_validation', "
            "'restriction_analysis', 'sequence_validation', 'sample_preparation', 'experiment', 'custom')",
            name="ck_workflow_template_category",
        ),
        sa.CheckConstraint("status IN ('draft', 'active', 'archived')", name="ck_workflow_template_status"),
    )
    for col in ["id", "workflow_code", "organization_id", "project_id", "name", "category", "status", "created_by"]:
        op.create_index(f"ix_workflow_templates_{col}", "workflow_templates", [col], unique=(col == "workflow_code"))

    # 2. workflow_template_versions
    op.create_table(
        "workflow_template_versions",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("template_id", sa.String(length=64), sa.ForeignKey("workflow_templates.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("name_snapshot", sa.String(length=255), nullable=False),
        sa.Column("description_snapshot", sa.Text(), nullable=True),
        sa.Column("definition_snapshot", JSONB_COMPAT, nullable=False, server_default="{}"),
        sa.Column("status_snapshot", sa.String(length=32), nullable=False),
        sa.Column("author_id", sa.String(length=64), nullable=False),
        sa.Column("change_description", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("template_id", "version_number", name="uq_wf_template_ver"),
    )
    op.create_index("ix_workflow_template_versions_id", "workflow_template_versions", ["id"])
    op.create_index("ix_workflow_template_versions_template_id", "workflow_template_versions", ["template_id"])

    # 3. workflow_runs
    op.create_table(
        "workflow_runs",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("run_code", sa.String(length=64), nullable=False),
        sa.Column("workflow_template_id", sa.String(length=64), sa.ForeignKey("workflow_templates.id", ondelete="SET NULL"), nullable=True),
        sa.Column("workflow_template_version", sa.Integer(), nullable=True),
        sa.Column("definition_snapshot", JSONB_COMPAT, nullable=False, server_default="{}"),
        sa.Column("organization_id", sa.String(length=64), sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("project_id", sa.String(length=64), sa.ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="ready"),
        sa.Column("started_by", sa.String(length=64), nullable=False),
        sa.Column("started_at", sa.DateTime(), nullable=True),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(), nullable=True),
        sa.Column("cancel_reason", sa.Text(), nullable=True),
        sa.Column("run_metadata", JSONB_COMPAT, nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("run_code", name="uq_wf_runs_code"),
        sa.CheckConstraint(
            "status IN ('draft', 'ready', 'in_progress', 'paused', 'completed', 'failed', 'cancelled')",
            name="ck_workflow_run_status",
        ),
    )
    for col in ["id", "run_code", "workflow_template_id", "organization_id", "project_id", "name", "status", "started_by"]:
        op.create_index(f"ix_workflow_runs_{col}", "workflow_runs", [col], unique=(col == "run_code"))
    op.create_index("ix_workflow_runs_proj_status", "workflow_runs", ["project_id", "status"])

    # 4. workflow_tasks
    op.create_table(
        "workflow_tasks",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("task_code", sa.String(length=64), nullable=False),
        sa.Column("task_key", sa.String(length=64), nullable=False),
        sa.Column("workflow_run_id", sa.String(length=64), sa.ForeignKey("workflow_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("task_type", sa.String(length=64), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("assigned_to", sa.String(length=64), nullable=True),
        sa.Column("required", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("input_schema", JSONB_COMPAT, nullable=False, server_default="{}"),
        sa.Column("input_data", JSONB_COMPAT, nullable=False, server_default="{}"),
        sa.Column("output_schema", JSONB_COMPAT, nullable=False, server_default="{}"),
        sa.Column("output_data", JSONB_COMPAT, nullable=False, server_default="{}"),
        sa.Column("completion_notes", sa.Text(), nullable=True),
        sa.Column("failure_reason", sa.Text(), nullable=True),
        sa.Column("lock_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("started_at", sa.DateTime(), nullable=True),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
        sa.Column("due_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("task_code", name="uq_wf_tasks_code"),
        sa.UniqueConstraint("workflow_run_id", "task_key", name="uq_wf_run_task_key"),
        sa.CheckConstraint(
            "status IN ('pending', 'ready', 'in_progress', 'blocked', 'completed', 'skipped', 'failed')",
            name="ck_workflow_task_status",
        ),
        sa.CheckConstraint(
            "task_type IN ('sequence_design', 'primer_design', 'restriction_analysis', 'PCR', "
            "'assembly', 'sequence_validation', 'registry_registration', 'notebook_entry', "
            "'sample_creation', 'sample_transfer', 'sample_consumption', 'result_review', "
            "'manual', 'custom')",
            name="ck_workflow_task_type",
        ),
    )
    for col in ["id", "task_code", "workflow_run_id", "task_type", "status", "assigned_to"]:
        op.create_index(f"ix_workflow_tasks_{col}", "workflow_tasks", [col], unique=(col == "task_code"))
    op.create_index("ix_workflow_tasks_run_pos", "workflow_tasks", ["workflow_run_id", "position"])

    # 5. workflow_task_dependencies
    op.create_table(
        "workflow_task_dependencies",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("workflow_run_id", sa.String(length=64), sa.ForeignKey("workflow_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("predecessor_task_id", sa.String(length=64), sa.ForeignKey("workflow_tasks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("dependent_task_id", sa.String(length=64), sa.ForeignKey("workflow_tasks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.CheckConstraint("predecessor_task_id != dependent_task_id", name="ck_wf_dep_no_self_loop"),
        sa.UniqueConstraint("predecessor_task_id", "dependent_task_id", name="uq_wf_task_dep_edge"),
    )
    for col in ["id", "workflow_run_id", "predecessor_task_id", "dependent_task_id"]:
        op.create_index(f"ix_workflow_task_dependencies_{col}", "workflow_task_dependencies", [col])

    # 6. workflow_task_events
    op.create_table(
        "workflow_task_events",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("workflow_run_id", sa.String(length=64), sa.ForeignKey("workflow_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("workflow_task_id", sa.String(length=64), sa.ForeignKey("workflow_tasks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("from_status", sa.String(length=32), nullable=True),
        sa.Column("to_status", sa.String(length=32), nullable=True),
        sa.Column("actor_id", sa.String(length=64), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("payload", JSONB_COMPAT, nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(), nullable=True),
    )
    for col in ["id", "workflow_run_id", "workflow_task_id", "event_type"]:
        op.create_index(f"ix_workflow_task_events_{col}", "workflow_task_events", [col])
    op.create_index("ix_wf_task_events_task_created", "workflow_task_events", ["workflow_task_id", "created_at"])

    # 7. workflow_entity_links
    op.create_table(
        "workflow_entity_links",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("workflow_run_id", sa.String(length=64), sa.ForeignKey("workflow_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("workflow_task_id", sa.String(length=64), sa.ForeignKey("workflow_tasks.id", ondelete="SET NULL"), nullable=True),
        sa.Column("registry_entity_id", sa.String(length=64), sa.ForeignKey("registry_entities.id", ondelete="SET NULL"), nullable=True),
        sa.Column("sequence_id", sa.String(length=64), sa.ForeignKey("sequences.id", ondelete="SET NULL"), nullable=True),
        sa.Column("sequence_revision_id", sa.String(length=64), sa.ForeignKey("sequence_versions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("sequence_revision_number", sa.Integer(), nullable=True),
        sa.Column("sample_id", sa.String(length=64), sa.ForeignKey("samples.id", ondelete="SET NULL"), nullable=True),
        sa.Column("notebook_entry_id", sa.String(length=64), sa.ForeignKey("notebook_entries.id", ondelete="SET NULL"), nullable=True),
        sa.Column("protocol_id", sa.String(length=64), sa.ForeignKey("protocols.id", ondelete="SET NULL"), nullable=True),
        sa.Column("protocol_version", sa.Integer(), nullable=True),
        sa.Column("relationship_type", sa.String(length=64), nullable=False, server_default="input"),
        sa.Column("notes", sa.String(length=255), nullable=True),
        sa.Column("created_by", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.CheckConstraint(
            "registry_entity_id IS NOT NULL OR sequence_id IS NOT NULL OR sample_id IS NOT NULL "
            "OR notebook_entry_id IS NOT NULL OR protocol_id IS NOT NULL",
            name="ck_wf_link_target_required",
        ),
    )
    for col in [
        "id", "workflow_run_id", "workflow_task_id", "registry_entity_id",
        "sequence_id", "sequence_revision_id", "sample_id", "notebook_entry_id", "protocol_id",
    ]:
        op.create_index(f"ix_workflow_entity_links_{col}", "workflow_entity_links", [col])


def downgrade() -> None:
    for col in [
        "protocol_id", "notebook_entry_id", "sample_id", "sequence_revision_id",
        "sequence_id", "registry_entity_id", "workflow_task_id", "workflow_run_id", "id",
    ]:
        op.drop_index(f"ix_workflow_entity_links_{col}", table_name="workflow_entity_links")
    op.drop_table("workflow_entity_links")

    op.drop_index("ix_wf_task_events_task_created", table_name="workflow_task_events")
    for col in ["event_type", "workflow_task_id", "workflow_run_id", "id"]:
        op.drop_index(f"ix_workflow_task_events_{col}", table_name="workflow_task_events")
    op.drop_table("workflow_task_events")

    for col in ["dependent_task_id", "predecessor_task_id", "workflow_run_id", "id"]:
        op.drop_index(f"ix_workflow_task_dependencies_{col}", table_name="workflow_task_dependencies")
    op.drop_table("workflow_task_dependencies")

    op.drop_index("ix_workflow_tasks_run_pos", table_name="workflow_tasks")
    for col in ["assigned_to", "status", "task_type", "workflow_run_id", "task_code", "id"]:
        op.drop_index(f"ix_workflow_tasks_{col}", table_name="workflow_tasks")
    op.drop_table("workflow_tasks")

    op.drop_index("ix_workflow_runs_proj_status", table_name="workflow_runs")
    for col in ["started_by", "status", "name", "project_id", "organization_id", "workflow_template_id", "run_code", "id"]:
        op.drop_index(f"ix_workflow_runs_{col}", table_name="workflow_runs")
    op.drop_table("workflow_runs")

    op.drop_index("ix_workflow_template_versions_template_id", table_name="workflow_template_versions")
    op.drop_index("ix_workflow_template_versions_id", table_name="workflow_template_versions")
    op.drop_table("workflow_template_versions")

    for col in ["created_by", "status", "category", "name", "project_id", "organization_id", "workflow_code", "id"]:
        op.drop_index(f"ix_workflow_templates_{col}", table_name="workflow_templates")
    op.drop_table("workflow_templates")
