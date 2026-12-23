import datetime
import hashlib
from sqlalchemy import (
    Boolean,
    Column,
    String,
    Integer,
    BigInteger,
    SmallInteger,
    Text,
    DateTime,
    ForeignKey,
    JSON,
    UniqueConstraint,
    CheckConstraint,
    Index,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship
from app.database import Base

# Use PostgreSQL JSONB in production while retaining SQLite JSON compatibility in development.
JSONB_COMPAT = JSON().with_variant(JSONB(), "postgresql")


def _utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)


# ---------------------------------------------------------------------------
# Workspace & Access Foundation
# ---------------------------------------------------------------------------

class OrganizationRecord(Base):
    """Multi-project organization / laboratory workspace."""
    __tablename__ = "organizations"

    id = Column(String(64), primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    slug = Column(String(120), nullable=False, unique=True, index=True)
    description = Column(Text, nullable=True)
    settings = Column(JSONB_COMPAT, nullable=False, default=dict)
    created_at = Column(DateTime, default=_utcnow)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)

    projects = relationship("ProjectRecord", back_populates="organization")
    registry_entities = relationship("RegistryEntityRecord", back_populates="organization")


class ProjectRecord(Base):
    """Core table 1: Group sequences, registry entities, and workflows by project."""
    __tablename__ = "projects"

    id = Column(String(64), primary_key=True, index=True)
    organization_id = Column(String(64), ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True, index=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    owner_id = Column(String(64), nullable=True, index=True)
    created_at = Column(DateTime, default=_utcnow)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)

    organization = relationship("OrganizationRecord", back_populates="projects")
    members = relationship("ProjectMemberRecord", back_populates="project", cascade="all, delete-orphan")
    sequences = relationship("SequenceRecord", back_populates="project", cascade="all, delete-orphan")
    registry_entities = relationship("RegistryEntityRecord", back_populates="project")


class UserRecord(Base):
    """Authenticated user identity foundation."""
    __tablename__ = "users"

    id = Column(String(64), primary_key=True, index=True)
    email = Column(String(255), nullable=False, unique=True, index=True)
    display_name = Column(String(255), nullable=False)
    password_hash = Column(String(255), nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)
    is_admin = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, default=_utcnow)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)


class ProjectMemberRecord(Base):
    """Project-scoped membership and role foundation."""
    __tablename__ = "project_members"
    __table_args__ = (
        UniqueConstraint("project_id", "user_id", name="uq_project_member_user"),
        CheckConstraint(
            "role IN ('owner', 'admin', 'editor', 'researcher', 'viewer')",
            name="ck_project_member_role",
        ),
    )

    id = Column(String(64), primary_key=True, index=True)
    project_id = Column(String(64), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(64), nullable=False, index=True)
    email = Column(String(255), nullable=True)
    display_name = Column(String(255), nullable=True)
    role = Column(String(32), nullable=False, default="viewer")
    created_at = Column(DateTime, default=_utcnow)

    project = relationship("ProjectRecord", back_populates="members")


# ---------------------------------------------------------------------------
# Existing Canonical DNA Tables (preserved)
# ---------------------------------------------------------------------------

class SequenceRecord(Base):
    """Core table 2: Primary single source of truth for DNA sequences."""
    __tablename__ = "sequences"

    id = Column(String(64), primary_key=True, index=True)
    project_id = Column(String(64), ForeignKey("projects.id"), nullable=True, index=True)
    name = Column(String(255), nullable=False, index=True)
    description = Column(Text, nullable=True)
    nucleotide_sequence = Column(Text, nullable=False)
    length = Column(BigInteger, nullable=False, default=0)
    topology = Column(String(20), nullable=False, default="circular")  # "circular" or "linear"
    molecule_type = Column(String(20), default="DNA")
    source_format = Column(String(64), default="GenBank")  # widened from 20 to avoid PG truncation
    checksum = Column(String(64), nullable=True)  # SHA-256 integrity hash
    created_at = Column(DateTime, default=_utcnow)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)

    project = relationship("ProjectRecord", back_populates="sequences")
    features = relationship("SequenceFeatureRecord", back_populates="sequence", cascade="all, delete-orphan")
    versions = relationship("SequenceVersionRecord", back_populates="sequence", cascade="all, delete-orphan")
    registry_entities = relationship("RegistryEntityRecord", back_populates="sequence")

    def compute_checksum(self) -> str:
        return hashlib.sha256(self.nucleotide_sequence.encode("utf-8")).hexdigest()


class SequenceFeatureRecord(Base):
    """Core table 3: Annotations (CDS, promoters, terminators, origins, primers)."""
    __tablename__ = "sequence_features"

    id = Column(String(64), primary_key=True, index=True)
    sequence_id = Column(String(64), ForeignKey("sequences.id"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    feature_type = Column(String(64), nullable=False)  # CDS, promoter, etc.
    start = Column(BigInteger, nullable=False)          # 1-based start inclusive
    end = Column(BigInteger, nullable=False)            # 1-based end inclusive
    strand = Column(SmallInteger, default=1)           # +1 for 5'->3', -1 for 3'->5'
    color = Column(String(32), nullable=True)
    qualifiers = Column(JSONB_COMPAT, default=dict)

    sequence = relationship("SequenceRecord", back_populates="features")


class SequenceVersionRecord(Base):
    """Core table 4: Version control snapshot of DNA sequence revisions."""
    __tablename__ = "sequence_versions"

    id = Column(String(64), primary_key=True, index=True)
    sequence_id = Column(String(64), ForeignKey("sequences.id"), nullable=False, index=True)
    version_number = Column(Integer, nullable=False, default=1)
    sequence_snapshot = Column(Text, nullable=False)
    operation_description = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=_utcnow)

    sequence = relationship("SequenceRecord", back_populates="versions")


class ExternalReferenceRecord(Base):
    """Core table 5: On-demand NCBI / external accession cache."""
    __tablename__ = "external_references"

    id = Column(String(64), primary_key=True, index=True)
    accession = Column(String(64), nullable=False, index=True)
    source = Column(String(64), default="NCBI GenBank")
    version = Column(String(32), nullable=True)
    retrieved_at = Column(DateTime, default=_utcnow)
    record_metadata = Column(JSONB_COMPAT, default=dict)


# ---------------------------------------------------------------------------
# Phase 1: Biological Registry & Lineage Graph
# ---------------------------------------------------------------------------

class RegistryEntityRecord(Base):
    """
    Centralized biological entity registry record.
    Never duplicates nucleotide sequences; references canonical sequences.id
    and optional sequence_versions.id snapshot.
    """
    __tablename__ = "registry_entities"
    __table_args__ = (
        CheckConstraint(
            "entity_type IN ('plasmid', 'dna_sequence', 'rna_sequence', 'protein', "
            "'primer', 'sample', 'recombinant_construct', 'custom')",
            name="ck_registry_entity_type",
        ),
        CheckConstraint(
            "status IN ('draft', 'registered', 'verified', 'archived')",
            name="ck_registry_entity_status",
        ),
        Index("ix_registry_entities_type_status", "entity_type", "status"),
        Index("ix_registry_entities_project_type", "project_id", "entity_type"),
    )

    id = Column(String(64), primary_key=True, index=True)
    registry_id = Column(String(64), nullable=False, unique=True, index=True)
    organization_id = Column(String(64), ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True, index=True)
    project_id = Column(String(64), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True, index=True)
    entity_type = Column(String(32), nullable=False, index=True)
    name = Column(String(255), nullable=False, index=True)
    description = Column(Text, nullable=True)
    schema_name = Column(String(100), nullable=True, index=True)
    status = Column(String(32), nullable=False, default="registered", index=True)

    # Canonical sequence reference (single source of truth; no sequence duplication)
    sequence_id = Column(String(64), ForeignKey("sequences.id", ondelete="RESTRICT"), nullable=True, index=True)
    sequence_version_id = Column(
        String(64), ForeignKey("sequence_versions.id", ondelete="SET NULL"), nullable=True, index=True
    )
    sequence_version_number = Column(Integer, nullable=True)

    entity_metadata = Column(JSONB_COMPAT, nullable=False, default=dict)
    tags = Column(JSONB_COMPAT, nullable=False, default=list)

    owner_id = Column(String(64), nullable=True, index=True)
    created_by = Column(String(64), nullable=True)
    registered_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=_utcnow)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)

    organization = relationship("OrganizationRecord", back_populates="registry_entities")
    project = relationship("ProjectRecord", back_populates="registry_entities")
    sequence = relationship("SequenceRecord", back_populates="registry_entities")
    sequence_version = relationship("SequenceVersionRecord")
    outgoing_relationships = relationship(
        "EntityRelationshipRecord",
        foreign_keys="EntityRelationshipRecord.source_entity_id",
        back_populates="source_entity",
        cascade="all, delete-orphan",
    )
    incoming_relationships = relationship(
        "EntityRelationshipRecord",
        foreign_keys="EntityRelationshipRecord.target_entity_id",
        back_populates="target_entity",
        cascade="all, delete-orphan",
    )


class EntityRelationshipRecord(Base):
    """Typed directed biological lineage and cross-module provenance edge."""
    __tablename__ = "entity_relationships"
    __table_args__ = (
        CheckConstraint("source_entity_id != target_entity_id", name="ck_entity_rel_no_self_loop"),
        CheckConstraint(
            "relationship_type IN ('derived_from', 'parent_of', 'has_sample', 'used_primer', "
            "'cloned_into', 'encodes', 'references', 'experiment_input', 'experiment_output', "
            "'associated_with')",
            name="ck_entity_rel_type",
        ),
        UniqueConstraint(
            "source_entity_id",
            "target_entity_id",
            "relationship_type",
            name="uq_entity_relationship_edge",
        ),
    )

    id = Column(String(64), primary_key=True, index=True)
    source_entity_id = Column(
        String(64), ForeignKey("registry_entities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    target_entity_id = Column(
        String(64), ForeignKey("registry_entities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    relationship_type = Column(String(64), nullable=False, index=True)
    label = Column(String(255), nullable=True)
    relationship_metadata = Column(JSONB_COMPAT, nullable=False, default=dict)
    created_by = Column(String(64), nullable=True)
    created_at = Column(DateTime, default=_utcnow)

    source_entity = relationship(
        "RegistryEntityRecord",
        foreign_keys=[source_entity_id],
        back_populates="outgoing_relationships",
    )
    target_entity = relationship(
        "RegistryEntityRecord",
        foreign_keys=[target_entity_id],
        back_populates="incoming_relationships",
    )

# Re-export Phase 2 modular ORM models so Base.metadata registers all tables
from app.models.protocol import ProtocolRecord, ProtocolVersionRecord  # noqa: E402,F401
from app.models.notebook import (  # noqa: E402,F401
    NotebookEntryRecord,
    NotebookEntityLinkRecord,
    NotebookAttachmentRecord,
)
from app.models.entry_version import EntryVersionRecord  # noqa: E402,F401
from app.models.experiment_result import ExperimentResultRecord  # noqa: E402,F401
# Re-export Phase 3 Inventory ORM models
from app.models.inventory_location import InventoryLocationRecord  # noqa: E402,F401
from app.models.sample import SampleRecord  # noqa: E402,F401
from app.models.inventory_transaction import InventoryTransactionRecord  # noqa: E402,F401
# Re-export Phase 4 Workflow Engine ORM models
from app.models.workflow import (  # noqa: E402,F401
    WorkflowTemplateRecord,
    WorkflowTemplateVersionRecord,
    WorkflowRunRecord,
    WorkflowTaskRecord,
    WorkflowTaskDependencyRecord,
    WorkflowTaskEventRecord,
    WorkflowEntityLinkRecord,
)
# Re-export Phase 10 shared multi-worker auth state ORM models
from app.models.auth_state import (  # noqa: E402,F401
    RevokedTokenRecord,
    AuthRateEventRecord,
)
# Re-export Feedback & Admin Audit ORM models
from app.models.feedback import (  # noqa: E402,F401
    FeedbackRecord,
    AdminAuditLogRecord,
)
