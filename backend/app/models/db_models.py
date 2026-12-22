import datetime
import hashlib
from sqlalchemy import Column, String, Integer, BigInteger, SmallInteger, Text, DateTime, ForeignKey, JSON
from sqlalchemy.orm import relationship
from app.database import Base

class ProjectRecord(Base):
    """Core table 1: Group sequences and cloning workflows by project."""
    __tablename__ = "projects"

    id = Column(String(64), primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    owner_id = Column(String(64), nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    sequences = relationship("SequenceRecord", back_populates="project", cascade="all, delete-orphan")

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
    source_format = Column(String(20), default="GenBank")  # "GenBank", "FASTA", "NCBI", "UserCreated"
    checksum = Column(String(64), nullable=True)  # SHA-256 integrity hash
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    project = relationship("ProjectRecord", back_populates="sequences")
    features = relationship("SequenceFeatureRecord", back_populates="sequence", cascade="all, delete-orphan")
    versions = relationship("SequenceVersionRecord", back_populates="sequence", cascade="all, delete-orphan")

    def compute_checksum(self) -> str:
        return hashlib.sha256(self.nucleotide_sequence.encode('utf-8')).hexdigest()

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
    qualifiers = Column(JSON, default=dict)

    sequence = relationship("SequenceRecord", back_populates="features")

class SequenceVersionRecord(Base):
    """Core table 4: Version control snapshot of DNA sequence revisions."""
    __tablename__ = "sequence_versions"

    id = Column(String(64), primary_key=True, index=True)
    sequence_id = Column(String(64), ForeignKey("sequences.id"), nullable=False, index=True)
    version_number = Column(Integer, nullable=False, default=1)
    sequence_snapshot = Column(Text, nullable=False)
    operation_description = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    sequence = relationship("SequenceRecord", back_populates="versions")

class ExternalReferenceRecord(Base):
    """Core table 5: On-demand NCBI / external accession cache."""
    __tablename__ = "external_references"

    id = Column(String(64), primary_key=True, index=True)
    accession = Column(String(64), nullable=False, index=True)
    source = Column(String(64), default="NCBI GenBank")
    version = Column(String(32), nullable=True)
    retrieved_at = Column(DateTime, default=datetime.datetime.utcnow)
    record_metadata = Column(JSON, default=dict)
