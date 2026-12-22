"""SQLAlchemy ORM models for Phase 4 Research Workflow Engine."""
import datetime
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB

from app.database import Base

JSONB_COMPAT = JSON().with_variant(JSONB(), "postgresql")


def _utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)


class WorkflowTemplateRecord(Base):
    """Reusable versioned scientific workflow blueprint."""
    __tablename__ = "workflow_templates"
    __table_args__ = (
        CheckConstraint(
            "category IN ('plasmid_construction', 'cloning', 'PCR', 'primer_validation', "
            "'restriction_analysis', 'sequence_validation', 'sample_preparation', 'experiment', 'custom')",
            name="ck_workflow_template_category",
        ),
        CheckConstraint(
            "status IN ('draft', 'active', 'archived')",
            name="ck_workflow_template_status",
        ),
    )

    id = Column(String(64), primary_key=True, index=True)
    workflow_code = Column(String(64), nullable=False, unique=True, index=True)
    organization_id = Column(String(64), ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True, index=True)
    project_id = Column(String(64), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True, index=True)
    name = Column(String(255), nullable=False, index=True)
    description = Column(Text, nullable=True)
    category = Column(String(64), nullable=False, default="experiment", index=True)
    version_number = Column(Integer, nullable=False, default=1)
    status = Column(String(32), nullable=False, default="active", index=True)
    definition = Column(JSONB_COMPAT, nullable=False, default=dict)
    created_by = Column(String(64), nullable=False, index=True)
    created_at = Column(DateTime, default=_utcnow)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)


class WorkflowTemplateVersionRecord(Base):
    """Immutable snapshot of each workflow template version."""
    __tablename__ = "workflow_template_versions"
    __table_args__ = (
        UniqueConstraint("template_id", "version_number", name="uq_wf_template_ver"),
    )

    id = Column(String(64), primary_key=True, index=True)
    template_id = Column(String(64), ForeignKey("workflow_templates.id", ondelete="CASCADE"), nullable=False, index=True)
    version_number = Column(Integer, nullable=False, default=1)
    name_snapshot = Column(String(255), nullable=False)
    description_snapshot = Column(Text, nullable=True)
    definition_snapshot = Column(JSONB_COMPAT, nullable=False, default=dict)
    status_snapshot = Column(String(32), nullable=False)
    author_id = Column(String(64), nullable=False)
    change_description = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=_utcnow)


class WorkflowRunRecord(Base):
    """Specific execution instance of a pinned workflow template version."""
    __tablename__ = "workflow_runs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'ready', 'in_progress', 'paused', 'completed', 'failed', 'cancelled')",
            name="ck_workflow_run_status",
        ),
        Index("ix_workflow_runs_proj_status", "project_id", "status"),
    )

    id = Column(String(64), primary_key=True, index=True)
    run_code = Column(String(64), nullable=False, unique=True, index=True)
    workflow_template_id = Column(String(64), ForeignKey("workflow_templates.id", ondelete="SET NULL"), nullable=True, index=True)
    workflow_template_version = Column(Integer, nullable=True)
    definition_snapshot = Column(JSONB_COMPAT, nullable=False, default=dict)
    organization_id = Column(String(64), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False, index=True)
    project_id = Column(String(64), ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False, index=True)
    name = Column(String(255), nullable=False, index=True)
    description = Column(Text, nullable=True)
    status = Column(String(32), nullable=False, default="ready", index=True)
    started_by = Column(String(64), nullable=False, index=True)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    cancelled_at = Column(DateTime, nullable=True)
    cancel_reason = Column(Text, nullable=True)
    run_metadata = Column(JSONB_COMPAT, nullable=False, default=dict)
    created_at = Column(DateTime, default=_utcnow)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)


class WorkflowTaskRecord(Base):
    """Individual executable step in a workflow run."""
    __tablename__ = "workflow_tasks"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'ready', 'in_progress', 'blocked', 'completed', 'skipped', 'failed')",
            name="ck_workflow_task_status",
        ),
        CheckConstraint(
            "task_type IN ('sequence_design', 'primer_design', 'restriction_analysis', 'PCR', "
            "'assembly', 'sequence_validation', 'registry_registration', 'notebook_entry', "
            "'sample_creation', 'sample_transfer', 'sample_consumption', 'result_review', "
            "'manual', 'custom')",
            name="ck_workflow_task_type",
        ),
        UniqueConstraint("workflow_run_id", "task_key", name="uq_wf_run_task_key"),
        Index("ix_workflow_tasks_run_pos", "workflow_run_id", "position"),
    )

    id = Column(String(64), primary_key=True, index=True)
    task_code = Column(String(64), nullable=False, unique=True, index=True)
    task_key = Column(String(64), nullable=False)
    workflow_run_id = Column(String(64), ForeignKey("workflow_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    task_type = Column(String(64), nullable=False, index=True)
    position = Column(Integer, nullable=False, default=0)
    status = Column(String(32), nullable=False, default="pending", index=True)
    assigned_to = Column(String(64), nullable=True, index=True)
    required = Column(Boolean, nullable=False, default=True)
    input_schema = Column(JSONB_COMPAT, nullable=False, default=dict)
    input_data = Column(JSONB_COMPAT, nullable=False, default=dict)
    output_schema = Column(JSONB_COMPAT, nullable=False, default=dict)
    output_data = Column(JSONB_COMPAT, nullable=False, default=dict)
    completion_notes = Column(Text, nullable=True)
    failure_reason = Column(Text, nullable=True)
    lock_version = Column(Integer, nullable=False, default=1)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    due_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=_utcnow)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)


class WorkflowTaskDependencyRecord(Base):
    """Directed DAG dependency edge between two tasks within the same workflow run."""
    __tablename__ = "workflow_task_dependencies"
    __table_args__ = (
        CheckConstraint("predecessor_task_id != dependent_task_id", name="ck_wf_dep_no_self_loop"),
        UniqueConstraint("predecessor_task_id", "dependent_task_id", name="uq_wf_task_dep_edge"),
    )

    id = Column(String(64), primary_key=True, index=True)
    workflow_run_id = Column(String(64), ForeignKey("workflow_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    predecessor_task_id = Column(String(64), ForeignKey("workflow_tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    dependent_task_id = Column(String(64), ForeignKey("workflow_tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = Column(DateTime, default=_utcnow)


class WorkflowTaskEventRecord(Base):
    """Immutable audit log of task lifecycle transitions, failures, retries, and executions."""
    __tablename__ = "workflow_task_events"
    __table_args__ = (
        Index("ix_wf_task_events_task_created", "workflow_task_id", "created_at"),
    )

    id = Column(String(64), primary_key=True, index=True)
    workflow_run_id = Column(String(64), ForeignKey("workflow_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    workflow_task_id = Column(String(64), ForeignKey("workflow_tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    event_type = Column(String(64), nullable=False, index=True)
    from_status = Column(String(32), nullable=True)
    to_status = Column(String(32), nullable=True)
    actor_id = Column(String(64), nullable=False)
    notes = Column(Text, nullable=True)
    payload = Column(JSONB_COMPAT, nullable=False, default=dict)
    created_at = Column(DateTime, default=_utcnow)


class WorkflowEntityLinkRecord(Base):
    """Scientific provenance link connecting workflow runs/tasks to canonical SynDatax records."""
    __tablename__ = "workflow_entity_links"
    __table_args__ = (
        CheckConstraint(
            "registry_entity_id IS NOT NULL OR sequence_id IS NOT NULL OR sample_id IS NOT NULL "
            "OR notebook_entry_id IS NOT NULL OR protocol_id IS NOT NULL",
            name="ck_wf_link_target_required",
        ),
    )

    id = Column(String(64), primary_key=True, index=True)
    workflow_run_id = Column(String(64), ForeignKey("workflow_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    workflow_task_id = Column(String(64), ForeignKey("workflow_tasks.id", ondelete="SET NULL"), nullable=True, index=True)
    registry_entity_id = Column(String(64), ForeignKey("registry_entities.id", ondelete="SET NULL"), nullable=True, index=True)
    sequence_id = Column(String(64), ForeignKey("sequences.id", ondelete="SET NULL"), nullable=True, index=True)
    sequence_revision_id = Column(String(64), ForeignKey("sequence_versions.id", ondelete="SET NULL"), nullable=True, index=True)
    sequence_revision_number = Column(Integer, nullable=True)
    sample_id = Column(String(64), ForeignKey("samples.id", ondelete="SET NULL"), nullable=True, index=True)
    notebook_entry_id = Column(String(64), ForeignKey("notebook_entries.id", ondelete="SET NULL"), nullable=True, index=True)
    protocol_id = Column(String(64), ForeignKey("protocols.id", ondelete="SET NULL"), nullable=True, index=True)
    protocol_version = Column(Integer, nullable=True)
    relationship_type = Column(String(64), nullable=False, default="input")
    notes = Column(String(255), nullable=True)
    created_by = Column(String(64), nullable=False)
    created_at = Column(DateTime, default=_utcnow)
