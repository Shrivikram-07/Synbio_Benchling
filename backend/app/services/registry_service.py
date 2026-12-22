"""
Biological Registry & Workspace Foundation Service.

Manages:
- Organizations, projects, and project membership foundation
- Configurable entity schema validation
- Stable unique human-readable registry IDs (e.g., PLS-00001, PRM-00001)
- Canonical sequence & sequence_version linking (never duplicates DNA sequence text)
- Entity relationship creation with duplicate, self-loop, and ancestry-cycle checks
"""
import datetime
import re
import uuid
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.code_lock import acquire_code_lock
from app.models.db_models import (
    EntityRelationshipRecord,
    OrganizationRecord,
    ProjectMemberRecord,
    ProjectRecord,
    RegistryEntityRecord,
    SequenceFeatureRecord,
    SequenceRecord,
    SequenceVersionRecord,
)
from app.schemas.registry import (
    EntityRelationshipCreate,
    EntityRelationshipDTO,
    EntitySchemaDefinition,
    EntitySchemaField,
    LinkedSequenceSummary,
    OrganizationCreate,
    OrganizationDTO,
    ProjectCreate,
    ProjectDTO,
    ProjectMemberCreate,
    ProjectMemberDTO,
    RegistryEntityCreate,
    RegistryEntityDTO,
    RegistryEntityListResponse,
    RegistryEntitySummaryDTO,
    RegistryEntityUpdate,
)
from app.services.provenance_service import (
    build_lineage_graph,
    get_related_records,
    would_create_lineage_cycle,
)

DEFAULT_ORG_ID = "default_org"
DEFAULT_PROJECT_ID = "default_project"

ENTITY_PREFIX_MAP: Dict[str, str] = {
    "plasmid": "PLS",
    "dna_sequence": "DNA",
    "rna_sequence": "RNA",
    "protein": "PRT",
    "primer": "PRM",
    "sample": "SMP",
    "recombinant_construct": "RCN",
    "custom": "ENT",
}

ENTITY_SCHEMA_REGISTRY: Dict[str, EntitySchemaDefinition] = {
    "plasmid_v1": EntitySchemaDefinition(
        schema_name="plasmid_v1",
        entity_type="plasmid",
        label="Plasmid Vector",
        prefix="PLS",
        description="Standard circular or linear cloning/expression plasmid construct.",
        fields=[
            EntitySchemaField(name="backbone", label="Backbone", field_type="string", required=False),
            EntitySchemaField(name="resistance_marker", label="Resistance Marker", field_type="string", required=False),
            EntitySchemaField(name="copy_number", label="Copy Number", field_type="select", options=["low", "medium", "high"]),
            EntitySchemaField(name="host_organism", label="Host Organism", field_type="string", required=False),
            EntitySchemaField(name="promoter", label="Primary Promoter", field_type="string", required=False),
        ],
    ),
    "dna_sequence_v1": EntitySchemaDefinition(
        schema_name="dna_sequence_v1",
        entity_type="dna_sequence",
        label="DNA Sequence",
        prefix="DNA",
        description="Linear or circular DNA fragment, gene, cassette, or amplicon.",
        fields=[
            EntitySchemaField(name="origin_source", label="Source / Organism", field_type="string"),
            EntitySchemaField(name="sequence_role", label="Role", field_type="select", options=["gene", "promoter", "terminator", "amplicon", "insert", "other"]),
        ],
    ),
    "rna_sequence_v1": EntitySchemaDefinition(
        schema_name="rna_sequence_v1",
        entity_type="rna_sequence",
        label="RNA Sequence",
        prefix="RNA",
        description="Transcript, sgRNA, mRNA, or non-coding RNA sequence entity.",
        fields=[
            EntitySchemaField(name="rna_class", label="RNA Class", field_type="select", options=["mRNA", "sgRNA", "siRNA", "tRNA", "rRNA", "other"]),
            EntitySchemaField(name="target_gene", label="Target Gene", field_type="string"),
        ],
    ),
    "protein_v1": EntitySchemaDefinition(
        schema_name="protein_v1",
        entity_type="protein",
        label="Protein",
        prefix="PRT",
        description="Encoded polypeptide, enzyme, reporter, or tag entity.",
        fields=[
            EntitySchemaField(name="amino_acid_length", label="Length (aa)", field_type="number"),
            EntitySchemaField(name="molecular_weight_kda", label="MW (kDa)", field_type="number"),
            EntitySchemaField(name="accession", label="UniProt / RefSeq", field_type="string"),
        ],
    ),
    "primer_v1": EntitySchemaDefinition(
        schema_name="primer_v1",
        entity_type="primer",
        label="Oligo / Primer",
        prefix="PRM",
        description="PCR or sequencing oligonucleotide primer.",
        fields=[
            EntitySchemaField(name="oligo_sequence", label="Sequence (5'→3')", field_type="string"),
            EntitySchemaField(name="tm_c", label="Tm (°C)", field_type="number"),
            EntitySchemaField(name="gc_percent", label="GC%", field_type="number"),
            EntitySchemaField(name="orientation", label="Orientation", field_type="select", options=["forward", "reverse", "sequencing"]),
        ],
    ),
    "sample_v1": EntitySchemaDefinition(
        schema_name="sample_v1",
        entity_type="sample",
        label="Biological Sample",
        prefix="SMP",
        description="Physical DNA prep, glycerol stock, or biological aliquot reference.",
        fields=[
            EntitySchemaField(name="sample_type", label="Sample Type", field_type="select", options=["miniprep", "maxiprep", "glycerol_stock", "amplicon", "cell_line", "other"]),
            EntitySchemaField(name="concentration_ng_ul", label="Concentration (ng/µL)", field_type="number"),
            EntitySchemaField(name="volume_ul", label="Volume (µL)", field_type="number"),
            EntitySchemaField(name="storage_hint", label="Storage Location", field_type="string"),
        ],
    ),
    "recombinant_construct_v1": EntitySchemaDefinition(
        schema_name="recombinant_construct_v1",
        entity_type="recombinant_construct",
        label="Recombinant Construct",
        prefix="RCN",
        description="Engineered construct derived via cloning, PCR, Gibson, or Golden Gate assembly.",
        fields=[
            EntitySchemaField(name="assembly_method", label="Assembly Method", field_type="select", options=["Gibson Assembly", "Golden Gate", "Restriction Cloning", "Ligation", "Insertion", "Other"]),
            EntitySchemaField(name="insert_name", label="Insert Name", field_type="string"),
            EntitySchemaField(name="verification_status", label="Verification", field_type="select", options=["in_silico", "pcr_verified", "sanger_verified", "ngs_verified"]),
        ],
    ),
    "custom_v1": EntitySchemaDefinition(
        schema_name="custom_v1",
        entity_type="custom",
        label="Custom Entity",
        prefix="ENT",
        description="Flexible user-defined biological or laboratory entity.",
        fields=[],
    ),
}

DEFAULT_SCHEMA_BY_TYPE: Dict[str, str] = {
    s.entity_type: s.schema_name for s in ENTITY_SCHEMA_REGISTRY.values()
}


class RegistryError(ValueError):
    """Domain validation error mapped to HTTP 400."""


class RegistryNotFoundError(LookupError):
    """Entity or referenced object not found -> HTTP 404."""


class RegistryConflictError(RuntimeError):
    """Uniqueness / referential integrity conflict -> HTTP 409."""


def _utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)


def _validate_metadata(schema_name: Optional[str], entity_type: str, metadata: Dict[str, Any]) -> str:
    """Validate configurable entity metadata against registered schema definitions."""
    if not isinstance(metadata, dict):
        raise RegistryError("entity_metadata must be a JSON object.")

    resolved_schema = schema_name or DEFAULT_SCHEMA_BY_TYPE.get(entity_type, "custom_v1")
    schema = ENTITY_SCHEMA_REGISTRY.get(resolved_schema)
    if not schema:
        # Allow custom user schema names while rejecting empty invalid strings
        return resolved_schema

    for field in schema.fields:
        val = metadata.get(field.name)
        if field.required and (val is None or val == ""):
            raise RegistryError(f"Metadata field '{field.name}' is required for schema '{resolved_schema}'.")
        if val is None or val == "":
            continue
        if field.field_type == "number" and not isinstance(val, (int, float)):
            raise RegistryError(f"Metadata field '{field.name}' must be a number.")
        if field.field_type == "boolean" and not isinstance(val, bool):
            raise RegistryError(f"Metadata field '{field.name}' must be a boolean.")
        if field.field_type == "list" and not isinstance(val, list):
            raise RegistryError(f"Metadata field '{field.name}' must be a list.")
        if field.field_type == "string" and not isinstance(val, str):
            raise RegistryError(f"Metadata field '{field.name}' must be a string.")
        if field.field_type == "select" and field.options and str(val) not in field.options:
            raise RegistryError(
                f"Metadata field '{field.name}' must be one of {field.options}, got '{val}'."
            )

    return resolved_schema


class RegistryService:
    # -----------------------------------------------------------------------
    # Schema Descriptors
    # -----------------------------------------------------------------------
    @staticmethod
    def list_entity_schemas() -> List[EntitySchemaDefinition]:
        return list(ENTITY_SCHEMA_REGISTRY.values())

    # -----------------------------------------------------------------------
    # Organizations & Projects Foundation
    # -----------------------------------------------------------------------
    @staticmethod
    async def ensure_default_organization(db: AsyncSession) -> OrganizationRecord:
        org = await db.get(OrganizationRecord, DEFAULT_ORG_ID)
        if not org:
            org = OrganizationRecord(
                id=DEFAULT_ORG_ID,
                name="SynDatax Research Lab",
                slug="syndatax-lab",
                description="Default research organization workspace.",
                settings={},
            )
            db.add(org)
            await db.flush()
        return org

    @staticmethod
    async def ensure_default_membership(
        db: AsyncSession,
        project_id: str,
        user_id: Optional[str] = None,
    ) -> ProjectMemberRecord:
        actor = user_id or settings.DEFAULT_ACTOR_ID
        existing = (
            await db.execute(
                select(ProjectMemberRecord).where(
                    ProjectMemberRecord.project_id == project_id,
                    ProjectMemberRecord.user_id == actor,
                )
            )
        ).scalar_one_or_none()
        if existing:
            return existing
        member = ProjectMemberRecord(
            id=f"mem_{uuid.uuid4().hex[:12]}",
            project_id=project_id,
            user_id=actor,
            display_name="Default Researcher",
            role="owner",
        )
        db.add(member)
        await db.flush()
        return member

    @staticmethod
    async def list_organizations(db: AsyncSession) -> List[OrganizationDTO]:
        rows = (await db.execute(select(OrganizationRecord).order_by(OrganizationRecord.created_at))).scalars().all()
        return [
            OrganizationDTO(
                id=r.id,
                name=r.name,
                slug=r.slug,
                description=r.description,
                settings=r.settings or {},
                created_at=r.created_at,
                updated_at=r.updated_at,
            )
            for r in rows
        ]

    @staticmethod
    async def create_organization(db: AsyncSession, payload: OrganizationCreate) -> OrganizationDTO:
        existing = (
            await db.execute(select(OrganizationRecord).where(OrganizationRecord.slug == payload.slug))
        ).scalar_one_or_none()
        if existing:
            raise RegistryConflictError(f"Organization slug '{payload.slug}' is already in use.")
        org = OrganizationRecord(
            id=f"org_{uuid.uuid4().hex[:10]}",
            name=payload.name.strip(),
            slug=payload.slug.strip(),
            description=payload.description,
            settings=payload.settings or {},
        )
        db.add(org)
        await db.commit()
        await db.refresh(org)
        return OrganizationDTO(
            id=org.id,
            name=org.name,
            slug=org.slug,
            description=org.description,
            settings=org.settings or {},
            created_at=org.created_at,
            updated_at=org.updated_at,
        )

    @staticmethod
    async def list_projects(db: AsyncSession) -> List[ProjectDTO]:
        projects = (await db.execute(select(ProjectRecord).order_by(ProjectRecord.created_at))).scalars().all()
        if not projects:
            return []
        pids = [p.id for p in projects]

        mem_counts = dict(
            (
                await db.execute(
                    select(ProjectMemberRecord.project_id, func.count(ProjectMemberRecord.id))
                    .where(ProjectMemberRecord.project_id.in_(pids))
                    .group_by(ProjectMemberRecord.project_id)
                )
            ).all()
        )
        seq_counts = dict(
            (
                await db.execute(
                    select(SequenceRecord.project_id, func.count(SequenceRecord.id))
                    .where(SequenceRecord.project_id.in_(pids))
                    .group_by(SequenceRecord.project_id)
                )
            ).all()
        )
        ent_counts = dict(
            (
                await db.execute(
                    select(RegistryEntityRecord.project_id, func.count(RegistryEntityRecord.id))
                    .where(RegistryEntityRecord.project_id.in_(pids))
                    .group_by(RegistryEntityRecord.project_id)
                )
            ).all()
        )
        return [
            ProjectDTO(
                id=p.id,
                organization_id=p.organization_id,
                name=p.name,
                description=p.description,
                owner_id=p.owner_id,
                created_at=p.created_at,
                updated_at=p.updated_at,
                member_count=int(mem_counts.get(p.id, 0)),
                sequence_count=int(seq_counts.get(p.id, 0)),
                entity_count=int(ent_counts.get(p.id, 0)),
            )
            for p in projects
        ]

    @staticmethod
    async def create_project(db: AsyncSession, payload: ProjectCreate, actor_id: Optional[str] = None) -> ProjectDTO:
        org_id = payload.organization_id or DEFAULT_ORG_ID
        org = await db.get(OrganizationRecord, org_id)
        if not org:
            if org_id == DEFAULT_ORG_ID:
                org = await RegistryService.ensure_default_organization(db)
            else:
                raise RegistryNotFoundError(f"Organization '{org_id}' not found.")

        owner = payload.owner_id or actor_id or settings.DEFAULT_ACTOR_ID
        proj = ProjectRecord(
            id=f"proj_{uuid.uuid4().hex[:10]}",
            organization_id=org.id,
            name=payload.name.strip(),
            description=payload.description,
            owner_id=owner,
        )
        db.add(proj)
        await db.flush()
        await RegistryService.ensure_default_membership(db, proj.id, owner)
        await db.commit()
        await db.refresh(proj)
        return ProjectDTO(
            id=proj.id,
            organization_id=proj.organization_id,
            name=proj.name,
            description=proj.description,
            owner_id=proj.owner_id,
            created_at=proj.created_at,
            updated_at=proj.updated_at,
            member_count=1,
            sequence_count=0,
            entity_count=0,
        )

    @staticmethod
    async def add_project_member(
        db: AsyncSession,
        project_id: str,
        payload: ProjectMemberCreate,
    ) -> ProjectMemberDTO:
        proj = await db.get(ProjectRecord, project_id)
        if not proj:
            raise RegistryNotFoundError(f"Project '{project_id}' not found.")
        existing = (
            await db.execute(
                select(ProjectMemberRecord).where(
                    ProjectMemberRecord.project_id == project_id,
                    ProjectMemberRecord.user_id == payload.user_id,
                )
            )
        ).scalar_one_or_none()
        if existing:
            raise RegistryConflictError(
                f"User '{payload.user_id}' is already a member of project '{project_id}'."
            )
        rec = ProjectMemberRecord(
            id=f"mem_{uuid.uuid4().hex[:12]}",
            project_id=project_id,
            user_id=payload.user_id.strip(),
            email=payload.email,
            display_name=payload.display_name,
            role=payload.role,
        )
        db.add(rec)
        await db.commit()
        await db.refresh(rec)
        return ProjectMemberDTO(
            id=rec.id,
            project_id=rec.project_id,
            user_id=rec.user_id,
            email=rec.email,
            display_name=rec.display_name,
            role=rec.role,
            created_at=rec.created_at,
        )

    # -----------------------------------------------------------------------
    # Human-Readable Identifier Generator
    # -----------------------------------------------------------------------
    @staticmethod
    async def _generate_registry_id(db: AsyncSession, entity_type: str) -> str:
        prefix = ENTITY_PREFIX_MAP.get(entity_type, "ENT")
        await acquire_code_lock(db, f"registry:{prefix}")
        pattern = f"{prefix}-%"
        existing_ids = (
            await db.execute(
                select(RegistryEntityRecord.registry_id).where(
                    RegistryEntityRecord.registry_id.like(pattern)
                )
            )
        ).scalars().all()
        max_num = 0
        rx = re.compile(rf"^{re.escape(prefix)}-(\d+)$")
        for rid in existing_ids:
            m = rx.match(rid or "")
            if m:
                max_num = max(max_num, int(m.group(1)))
        return f"{prefix}-{max_num + 1:05d}"

    # -----------------------------------------------------------------------
    # Lookup & Hydration Helpers
    # -----------------------------------------------------------------------
    @staticmethod
    async def resolve_entity(db: AsyncSession, identifier: str) -> Optional[RegistryEntityRecord]:
        """Resolve an entity by internal UUID `id` OR human-readable `registry_id`."""
        clean = identifier.strip()
        row = await db.get(RegistryEntityRecord, clean)
        if row:
            return row
        stmt = select(RegistryEntityRecord).where(
            func.upper(RegistryEntityRecord.registry_id) == clean.upper()
        )
        return (await db.execute(stmt)).scalar_one_or_none()

    @staticmethod
    async def _resolve_sequence_binding(
        db: AsyncSession,
        sequence_id: Optional[str],
        sequence_version_id: Optional[str],
    ) -> Tuple[Optional[str], Optional[str], Optional[int]]:
        """Validate canonical sequence & optional revision binding."""
        if not sequence_id:
            if sequence_version_id:
                raise RegistryError("sequence_version_id cannot be provided without sequence_id.")
            return None, None, None

        seq = await db.get(SequenceRecord, sequence_id)
        if not seq:
            raise RegistryNotFoundError(f"Canonical sequence '{sequence_id}' not found.")

        if sequence_version_id:
            ver = await db.get(SequenceVersionRecord, sequence_version_id)
            if not ver or ver.sequence_id != seq.id:
                raise RegistryError(
                    f"sequence_version_id '{sequence_version_id}' does not belong to sequence '{seq.id}'."
                )
            return seq.id, ver.id, ver.version_number

        # Auto-pin latest known version number if snapshots exist
        latest_ver = (
            await db.execute(
                select(SequenceVersionRecord)
                .where(SequenceVersionRecord.sequence_id == seq.id)
                .order_by(SequenceVersionRecord.version_number.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if latest_ver:
            return seq.id, latest_ver.id, latest_ver.version_number
        return seq.id, None, None

    @staticmethod
    async def _hydrate_entity_dto(db: AsyncSession, entity: RegistryEntityRecord) -> RegistryEntityDTO:
        seq_summary = None
        if entity.sequence_id:
            seq = await db.get(SequenceRecord, entity.sequence_id)
            if seq:
                feat_cnt = int(
                    (
                        await db.execute(
                            select(func.count(SequenceFeatureRecord.id)).where(
                                SequenceFeatureRecord.sequence_id == seq.id
                            )
                        )
                    ).scalar()
                    or 0
                )
                latest_v = (
                    await db.execute(
                        select(func.max(SequenceVersionRecord.version_number)).where(
                            SequenceVersionRecord.sequence_id == seq.id
                        )
                    )
                ).scalar()
                seq_summary = LinkedSequenceSummary(
                    id=seq.id,
                    name=seq.name,
                    length=int(seq.length or len(seq.nucleotide_sequence or "")),
                    topology=seq.topology,
                    molecule_type=seq.molecule_type or "DNA",
                    source_format=seq.source_format,
                    checksum=seq.checksum,
                    feature_count=feat_cnt,
                    latest_version_number=latest_v,
                )

        out_cnt = int(
            (
                await db.execute(
                    select(func.count(EntityRelationshipRecord.id)).where(
                        EntityRelationshipRecord.source_entity_id == entity.id
                    )
                )
            ).scalar()
            or 0
        )
        in_cnt = int(
            (
                await db.execute(
                    select(func.count(EntityRelationshipRecord.id)).where(
                        EntityRelationshipRecord.target_entity_id == entity.id
                    )
                )
            ).scalar()
            or 0
        )

        return RegistryEntityDTO(
            id=entity.id,
            registry_id=entity.registry_id,
            organization_id=entity.organization_id,
            project_id=entity.project_id,
            entity_type=entity.entity_type,
            name=entity.name,
            description=entity.description,
            schema_name=entity.schema_name,
            status=entity.status,
            sequence_id=entity.sequence_id,
            sequence_version_id=entity.sequence_version_id,
            sequence_version_number=entity.sequence_version_number,
            sequence=seq_summary,
            entity_metadata=entity.entity_metadata or {},
            tags=list(entity.tags or []),
            owner_id=entity.owner_id,
            created_by=entity.created_by,
            registered_at=entity.registered_at,
            created_at=entity.created_at,
            updated_at=entity.updated_at,
            outgoing_count=out_cnt,
            incoming_count=in_cnt,
        )

    # -----------------------------------------------------------------------
    # Entity CRUD & Search
    # -----------------------------------------------------------------------
    @staticmethod
    async def list_entities(
        db: AsyncSession,
        q: Optional[str] = None,
        entity_type: Optional[str] = None,
        status: Optional[str] = None,
        project_id: Optional[str] = None,
        sequence_id: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> RegistryEntityListResponse:
        filters = []
        if q and q.strip():
            like_pat = f"%{q.strip()}%"
            filters.append(
                RegistryEntityRecord.registry_id.ilike(like_pat)
                | RegistryEntityRecord.name.ilike(like_pat)
                | RegistryEntityRecord.description.ilike(like_pat)
            )
        if entity_type:
            filters.append(RegistryEntityRecord.entity_type == entity_type)
        if status:
            filters.append(RegistryEntityRecord.status == status)
        if project_id:
            filters.append(RegistryEntityRecord.project_id == project_id)
        if sequence_id:
            filters.append(RegistryEntityRecord.sequence_id == sequence_id)

        count_stmt = select(func.count(RegistryEntityRecord.id))
        if filters:
            count_stmt = count_stmt.where(*filters)
        total = int((await db.execute(count_stmt)).scalar() or 0)

        page_stmt = (
            select(RegistryEntityRecord)
            .order_by(RegistryEntityRecord.created_at.desc(), RegistryEntityRecord.registry_id)
            .offset(max(0, offset))
            .limit(max(1, min(200, limit)))
        )
        if filters:
            page_stmt = page_stmt.where(*filters)
        rows = (await db.execute(page_stmt)).scalars().all()
        if not rows:
            return RegistryEntityListResponse(total=total, offset=offset, limit=limit, items=[])

        # Bulk-load sequence metadata & relationship counts (zero N+1)
        seq_ids = {r.sequence_id for r in rows if r.sequence_id}
        seq_map: Dict[str, Tuple[str, int, str]] = {}
        if seq_ids:
            seq_rows = (
                await db.execute(
                    select(
                        SequenceRecord.id,
                        SequenceRecord.name,
                        SequenceRecord.length,
                        SequenceRecord.topology,
                    ).where(SequenceRecord.id.in_(seq_ids))
                )
            ).all()
            seq_map = {sr.id: (sr.name, int(sr.length or 0), sr.topology) for sr in seq_rows}

        ent_ids = [r.id for r in rows]
        out_counts = dict(
            (
                await db.execute(
                    select(EntityRelationshipRecord.source_entity_id, func.count(EntityRelationshipRecord.id))
                    .where(EntityRelationshipRecord.source_entity_id.in_(ent_ids))
                    .group_by(EntityRelationshipRecord.source_entity_id)
                )
            ).all()
        )
        in_counts = dict(
            (
                await db.execute(
                    select(EntityRelationshipRecord.target_entity_id, func.count(EntityRelationshipRecord.id))
                    .where(EntityRelationshipRecord.target_entity_id.in_(ent_ids))
                    .group_by(EntityRelationshipRecord.target_entity_id)
                )
            ).all()
        )

        items = []
        for r in rows:
            s_info = seq_map.get(r.sequence_id) if r.sequence_id else None
            items.append(
                RegistryEntitySummaryDTO(
                    id=r.id,
                    registry_id=r.registry_id,
                    entity_type=r.entity_type,
                    name=r.name,
                    description=r.description,
                    schema_name=r.schema_name,
                    status=r.status,
                    organization_id=r.organization_id,
                    project_id=r.project_id,
                    sequence_id=r.sequence_id,
                    sequence_name=s_info[0] if s_info else None,
                    sequence_length=s_info[1] if s_info else None,
                    sequence_topology=s_info[2] if s_info else None,
                    sequence_version_number=r.sequence_version_number,
                    tags=list(r.tags or []),
                    owner_id=r.owner_id,
                    relationship_count=int(out_counts.get(r.id, 0)) + int(in_counts.get(r.id, 0)),
                    registered_at=r.registered_at,
                    created_at=r.created_at,
                    updated_at=r.updated_at,
                )
            )
        return RegistryEntityListResponse(total=total, offset=offset, limit=limit, items=items)

    @staticmethod
    async def create_entity(
        db: AsyncSession,
        payload: RegistryEntityCreate,
        actor_id: Optional[str] = None,
    ) -> RegistryEntityDTO:
        actor = actor_id or settings.DEFAULT_ACTOR_ID
        org = await RegistryService.ensure_default_organization(db)

        org_id = payload.organization_id or org.id
        if org_id != org.id and not await db.get(OrganizationRecord, org_id):
            raise RegistryNotFoundError(f"Organization '{org_id}' not found.")

        project_id = payload.project_id or DEFAULT_PROJECT_ID
        if project_id:
            proj = await db.get(ProjectRecord, project_id)
            if not proj:
                if project_id == DEFAULT_PROJECT_ID:
                    proj = ProjectRecord(
                        id=DEFAULT_PROJECT_ID,
                        organization_id=org.id,
                        name="Primary DNA Studio Workspace",
                        owner_id=actor,
                    )
                    db.add(proj)
                    await db.flush()
                    await RegistryService.ensure_default_membership(db, proj.id, actor)
                else:
                    raise RegistryNotFoundError(f"Project '{project_id}' not found.")

        resolved_schema = _validate_metadata(payload.schema_name, payload.entity_type, payload.entity_metadata)

        # Validate unique human-readable registry_id
        explicit_id = bool(payload.registry_id)
        if explicit_id:
            dup = (
                await db.execute(
                    select(RegistryEntityRecord).where(
                        func.upper(RegistryEntityRecord.registry_id) == payload.registry_id.upper()
                    )
                )
            ).scalar_one_or_none()
            if dup:
                raise RegistryConflictError(f"Registry ID '{payload.registry_id}' is already registered.")

        seq_id, seq_ver_id, seq_ver_num = await RegistryService._resolve_sequence_binding(
            db, payload.sequence_id, payload.sequence_version_id
        )

        # Retry auto-generated registry_id on concurrent IntegrityError (PostgreSQL multi-request safety)
        max_attempts = 1 if explicit_id else 12
        entity = None
        for attempt in range(max_attempts):
            registry_id = (
                payload.registry_id
                if explicit_id
                else await RegistryService._generate_registry_id(db, payload.entity_type)
            )
            now = _utcnow()
            entity = RegistryEntityRecord(
                id=f"ent_{uuid.uuid4().hex[:12]}",
                registry_id=registry_id,
                organization_id=org_id,
                project_id=project_id,
                entity_type=payload.entity_type,
                name=payload.name.strip(),
                description=payload.description,
                schema_name=resolved_schema,
                status=payload.status,
                sequence_id=seq_id,
                sequence_version_id=seq_ver_id,
                sequence_version_number=seq_ver_num,
                entity_metadata=payload.entity_metadata or {},
                tags=payload.tags or [],
                owner_id=payload.owner_id or actor,
                created_by=actor,
                registered_at=now if payload.status in ("registered", "verified") else None,
                created_at=now,
                updated_at=now,
            )
            db.add(entity)
            try:
                await db.commit()
                await db.refresh(entity)
                return await RegistryService._hydrate_entity_dto(db, entity)
            except IntegrityError as exc:
                await db.rollback()
                if explicit_id or attempt == max_attempts - 1:
                    raise RegistryConflictError(
                        f"Registry ID '{registry_id}' conflicted under concurrent creation."
                    ) from exc

    @staticmethod
    async def get_entity(db: AsyncSession, identifier: str) -> RegistryEntityDTO:
        entity = await RegistryService.resolve_entity(db, identifier)
        if not entity:
            raise RegistryNotFoundError(f"Registry entity '{identifier}' not found.")
        return await RegistryService._hydrate_entity_dto(db, entity)

    @staticmethod
    async def update_entity(
        db: AsyncSession,
        identifier: str,
        payload: RegistryEntityUpdate,
    ) -> RegistryEntityDTO:
        entity = await RegistryService.resolve_entity(db, identifier)
        if not entity:
            raise RegistryNotFoundError(f"Registry entity '{identifier}' not found.")

        updates = payload.model_dump(exclude_unset=True)

        if "project_id" in updates and updates["project_id"] is not None:
            if not await db.get(ProjectRecord, updates["project_id"]):
                raise RegistryNotFoundError(f"Project '{updates['project_id']}' not found.")
            entity.project_id = updates["project_id"]

        if "name" in updates and updates["name"] is not None:
            entity.name = updates["name"].strip()
        if "description" in updates:
            entity.description = updates["description"]
        if "owner_id" in updates:
            entity.owner_id = updates["owner_id"]
        if "tags" in updates and updates["tags"] is not None:
            entity.tags = updates["tags"]

        if "status" in updates and updates["status"] is not None:
            entity.status = updates["status"]
            if entity.status in ("registered", "verified") and entity.registered_at is None:
                entity.registered_at = _utcnow()

        if "schema_name" in updates or "entity_metadata" in updates:
            target_schema = updates.get("schema_name", entity.schema_name)
            target_meta = updates.get("entity_metadata", entity.entity_metadata or {})
            entity.schema_name = _validate_metadata(target_schema, entity.entity_type, target_meta)
            entity.entity_metadata = target_meta

        if "sequence_id" in updates or "sequence_version_id" in updates:
            target_seq = updates.get("sequence_id", entity.sequence_id)
            target_ver = updates.get("sequence_version_id", None if "sequence_id" in updates and target_seq != entity.sequence_id else entity.sequence_version_id)
            seq_id, seq_ver_id, seq_ver_num = await RegistryService._resolve_sequence_binding(
                db, target_seq, target_ver
            )
            entity.sequence_id = seq_id
            entity.sequence_version_id = seq_ver_id
            entity.sequence_version_number = seq_ver_num

        entity.updated_at = _utcnow()
        await db.commit()
        await db.refresh(entity)
        return await RegistryService._hydrate_entity_dto(db, entity)

    @staticmethod
    async def delete_entity(db: AsyncSession, identifier: str) -> Dict[str, str]:
        entity = await RegistryService.resolve_entity(db, identifier)
        if not entity:
            raise RegistryNotFoundError(f"Registry entity '{identifier}' not found.")

        # Prevent deleting verified constructs or entities with downstream dependents
        if entity.status == "verified":
            raise RegistryConflictError(
                f"Cannot delete verified entity '{entity.registry_id}'. Archive it instead to preserve provenance."
            )

        incoming_cnt = int(
            (
                await db.execute(
                    select(func.count(EntityRelationshipRecord.id)).where(
                        EntityRelationshipRecord.target_entity_id == entity.id
                    )
                )
            ).scalar()
            or 0
        )
        if incoming_cnt > 0:
            raise RegistryConflictError(
                f"Cannot delete '{entity.registry_id}' because {incoming_cnt} other entity relationship(s) depend on it."
            )

        rid = entity.registry_id
        await db.delete(entity)
        await db.commit()
        return {"status": "deleted", "registry_id": rid}

    # -----------------------------------------------------------------------
    # Relationships, Lineage & Related Records
    # -----------------------------------------------------------------------
    @staticmethod
    async def create_relationship(
        db: AsyncSession,
        payload: EntityRelationshipCreate,
        actor_id: Optional[str] = None,
    ) -> EntityRelationshipDTO:
        src = await RegistryService.resolve_entity(db, payload.source_entity_id)
        if not src:
            raise RegistryNotFoundError(f"Source entity '{payload.source_entity_id}' not found.")
        tgt = await RegistryService.resolve_entity(db, payload.target_entity_id)
        if not tgt:
            raise RegistryNotFoundError(f"Target entity '{payload.target_entity_id}' not found.")

        if src.id == tgt.id:
            raise RegistryError("An entity cannot have a relationship to itself.")

        existing = (
            await db.execute(
                select(EntityRelationshipRecord).where(
                    EntityRelationshipRecord.source_entity_id == src.id,
                    EntityRelationshipRecord.target_entity_id == tgt.id,
                    EntityRelationshipRecord.relationship_type == payload.relationship_type,
                )
            )
        ).scalar_one_or_none()
        if existing:
            raise RegistryConflictError(
                f"Relationship '{src.registry_id} -[{payload.relationship_type}]-> {tgt.registry_id}' already exists."
            )

        if await would_create_lineage_cycle(db, src.id, tgt.id, payload.relationship_type):
            raise RegistryConflictError(
                f"Adding '{src.registry_id} -[{payload.relationship_type}]-> {tgt.registry_id}' would create a lineage cycle."
            )

        rel = EntityRelationshipRecord(
            id=f"rel_{uuid.uuid4().hex[:12]}",
            source_entity_id=src.id,
            target_entity_id=tgt.id,
            relationship_type=payload.relationship_type,
            label=payload.label,
            relationship_metadata=payload.relationship_metadata or {},
            created_by=actor_id or settings.DEFAULT_ACTOR_ID,
        )
        db.add(rel)
        await db.commit()
        await db.refresh(rel)
        return EntityRelationshipDTO(
            id=rel.id,
            source_entity_id=src.id,
            source_registry_id=src.registry_id,
            source_name=src.name,
            source_type=src.entity_type,
            target_entity_id=tgt.id,
            target_registry_id=tgt.registry_id,
            target_name=tgt.name,
            target_type=tgt.entity_type,
            relationship_type=rel.relationship_type,
            label=rel.label,
            relationship_metadata=rel.relationship_metadata or {},
            created_by=rel.created_by,
            created_at=rel.created_at,
        )

    @staticmethod
    async def delete_relationship(db: AsyncSession, relationship_id: str) -> Dict[str, str]:
        rel = await db.get(EntityRelationshipRecord, relationship_id)
        if not rel:
            raise RegistryNotFoundError(f"Relationship '{relationship_id}' not found.")
        await db.delete(rel)
        await db.commit()
        return {"status": "deleted", "id": relationship_id}

    @staticmethod
    async def get_lineage(db: AsyncSession, identifier: str, max_depth: int = 4):
        entity = await RegistryService.resolve_entity(db, identifier)
        if not entity:
            raise RegistryNotFoundError(f"Registry entity '{identifier}' not found.")
        return await build_lineage_graph(db, entity, max_depth=max_depth)

    @staticmethod
    async def get_related(db: AsyncSession, identifier: str):
        entity = await RegistryService.resolve_entity(db, identifier)
        if not entity:
            raise RegistryNotFoundError(f"Registry entity '{identifier}' not found.")
        return await get_related_records(db, entity)
