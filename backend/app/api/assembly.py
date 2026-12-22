import uuid
from typing import List, Optional, Literal, Dict, Any
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user, get_optional_current_user, require_project_access, require_sequence_access
from app.database import get_db
from app.models.db_models import SequenceVersionRecord, UserRecord
from app.models.sequence import Feature, FeatureCreate, PlasmidDocumentDTO
from app.services.db_service import DbService
from app.services.sequence_service import SequenceService
from app.services.assembly_service import (
    validate_fragments,
    simulate_fragment_insertion,
    simulate_ligation,
    simulate_restriction_cloning,
    simulate_gibson_assembly,
    simulate_golden_gate,
)

router = APIRouter(prefix="/assembly", tags=["Virtual Cloning & Assembly"])


class AssemblyFragmentInput(BaseModel):
    plasmid_id: Optional[str] = Field(None, description="Optional existing plasmid ID to load sequence + features from DB")
    name: str = Field("Fragment", description="Fragment name")
    sequence: Optional[str] = Field(None, description="Raw DNA sequence (optional if plasmid_id is provided)")
    topology: Literal["circular", "linear"] = Field("linear")
    features: List[FeatureCreate] = Field(default_factory=list)


class ValidateAssemblyRequest(BaseModel):
    fragments: List[AssemblyFragmentInput]
    method: Literal["restriction", "gibson", "golden_gate", "ligation"] = "restriction"
    enzymes: Optional[List[str]] = None
    min_overlap: int = Field(20, ge=10, le=100)
    allow_blunt: bool = False


class InsertFragmentRequest(BaseModel):
    vector: AssemblyFragmentInput
    insert: AssemblyFragmentInput
    position: int = Field(..., ge=0, description="1-based coordinate after which to insert (0 for start)")
    replace_end: Optional[int] = Field(None, description="Optional 1-based end coordinate to replace [position..replace_end]")
    reverse_complement_insert: bool = False


class LigationRequest(BaseModel):
    fragments: List[AssemblyFragmentInput]
    allow_blunt: bool = True
    allow_partial_overlap: bool = False
    circular_only: bool = True


class RestrictionCloningRequest(BaseModel):
    fragments: List[AssemblyFragmentInput]
    enzymes: List[str] = Field(..., description="One or more restriction enzyme names (e.g. ['EcoRI', 'BamHI'])")
    allow_blunt: bool = True
    circular_only: bool = True


class GibsonAssemblyRequest(BaseModel):
    fragments: List[AssemblyFragmentInput]
    min_overlap: int = Field(20, ge=10, le=100)
    circular_only: bool = True


class GoldenGateRequest(BaseModel):
    fragments: List[AssemblyFragmentInput]
    enzymes: List[str] = Field(default_factory=lambda: ["BsaI"])
    circular_only: bool = True


class CommitProductRequest(BaseModel):
    name: str = Field(..., description="Name for the new recombinant plasmid document")
    sequence: str = Field(..., description="Recombinant DNA sequence")
    topology: Literal["circular", "linear"] = "circular"
    method: str = Field("Virtual Cloning", description="Assembly method used")
    parent_names: List[str] = Field(default_factory=list)
    description: Optional[str] = ""
    features: List[FeatureCreate] = Field(default_factory=list)


async def _hydrate_fragment(
    frag: AssemblyFragmentInput,
    db: AsyncSession,
    current_user: Optional[UserRecord] = None,
) -> Dict[str, Any]:
    """Load sequence & features from DB when plasmid_id is supplied without explicit sequence."""
    if frag.plasmid_id and not frag.sequence:
        if current_user is None:
            raise HTTPException(
                status_code=401,
                detail="Authentication required to load sequence data by plasmid_id.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        await require_sequence_access(db, current_user.id, frag.plasmid_id, min_role="viewer")
        doc = await DbService.get_plasmid(db, frag.plasmid_id)
        if not doc:
            raise HTTPException(status_code=404, detail=f"Plasmid '{frag.plasmid_id}' not found.")
        return {
            "name": frag.name if frag.name != "Fragment" else doc.name,
            "sequence": doc.sequence,
            "topology": doc.topology,
            "features": doc.features,
        }
    if not frag.sequence:
        raise HTTPException(status_code=400, detail=f"Fragment '{frag.name}' requires either 'sequence' or 'plasmid_id'.")
    return {
        "name": frag.name,
        "sequence": frag.sequence,
        "topology": frag.topology,
        "features": frag.features,
    }


@router.post("/validate")
async def api_validate_assembly(
    req: ValidateAssemblyRequest,
    current_user: Optional[UserRecord] = Depends(get_optional_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Validate fragment compatibility before running assembly."""
    try:
        frags = [await _hydrate_fragment(f, db, current_user) for f in req.fragments]
        return validate_fragments(
            frags,
            method=req.method,
            enzymes=req.enzymes,
            min_overlap=req.min_overlap,
            allow_blunt=req.allow_blunt,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/insert")
async def api_insert_fragment(
    req: InsertFragmentRequest,
    current_user: Optional[UserRecord] = Depends(get_optional_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Direct DNA fragment insertion (or span replacement) with annotation preservation."""
    try:
        vec = await _hydrate_fragment(req.vector, db, current_user)
        ins = await _hydrate_fragment(req.insert, db, current_user)
        return simulate_fragment_insertion(
            vec,
            ins,
            position=req.position,
            replace_end=req.replace_end,
            reverse_complement_insert=req.reverse_complement_insert,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/ligation")
async def api_ligation(
    req: LigationRequest,
    current_user: Optional[UserRecord] = Depends(get_optional_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Simulate sticky-end or blunt-end ligation using pydna.assembly2."""
    try:
        frags = [await _hydrate_fragment(f, db, current_user) for f in req.fragments]
        return simulate_ligation(
            frags,
            allow_blunt=req.allow_blunt,
            allow_partial_overlap=req.allow_partial_overlap,
            circular_only=req.circular_only,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/restriction")
async def api_restriction_cloning(
    req: RestrictionCloningRequest,
    current_user: Optional[UserRecord] = Depends(get_optional_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Simulate restriction-digest + ligation cloning using pydna.assembly2."""
    try:
        frags = [await _hydrate_fragment(f, db, current_user) for f in req.fragments]
        return simulate_restriction_cloning(
            frags,
            enzymes=req.enzymes,
            allow_blunt=req.allow_blunt,
            circular_only=req.circular_only,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/gibson")
async def api_gibson_assembly(
    req: GibsonAssemblyRequest,
    current_user: Optional[UserRecord] = Depends(get_optional_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Simulate Gibson Assembly via terminal homology overlaps using pydna.assembly2."""
    try:
        frags = [await _hydrate_fragment(f, db, current_user) for f in req.fragments]
        return simulate_gibson_assembly(
            frags,
            min_overlap=req.min_overlap,
            circular_only=req.circular_only,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/golden-gate")
async def api_golden_gate(
    req: GoldenGateRequest,
    current_user: Optional[UserRecord] = Depends(get_optional_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Simulate Type IIS Golden Gate assembly (BsaI, BsmBI, BbsI, SapI) using pydna.assembly2."""
    try:
        frags = [await _hydrate_fragment(f, db, current_user) for f in req.fragments]
        return simulate_golden_gate(
            frags,
            enzymes=req.enzymes,
            circular_only=req.circular_only,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/commit", response_model=PlasmidDocumentDTO)
async def api_commit_product(
    req: CommitProductRequest,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Save a simulated recombinant plasmid to the database and record cloning provenance."""
    await require_project_access(db, current_user.id, "default_project", min_role="researcher")
    clean_seq = SequenceService.sanitize_sequence(req.sequence)
    if not clean_seq:
        raise HTTPException(status_code=400, detail="Recombinant sequence cannot be empty.")

    doc_id = f"cln_{uuid.uuid4().hex[:8]}"
    stats = SequenceService.calculate_stats(clean_seq, topology=req.topology)
    parents_str = " + ".join(req.parent_names) if req.parent_names else "custom fragments"
    op_note = f"{req.method}: {parents_str} -> {req.name} ({len(clean_seq)} bp {req.topology})"

    normalized_features = [
        Feature(
            id=f"feat_{doc_id}_{idx+1}",
            name=f.name,
            feature_type=f.feature_type,
            start=f.start,
            end=f.end,
            strand=f.strand,
            color=f.color,
            qualifiers=f.qualifiers or {},
            notes=f.notes,
        )
        for idx, f in enumerate(req.features)
    ]

    dto = PlasmidDocumentDTO(
        id=doc_id,
        name=req.name,
        description=req.description or op_note,
        topology=req.topology,
        sequence=clean_seq,
        length=len(clean_seq),
        features=normalized_features,
        stats=stats,
    )
    saved = await DbService.save_plasmid(
        db,
        dto,
        source_format=req.method,
        operation_note=op_note,
    )
    return saved


@router.get("/history/{plasmid_id}")
async def api_get_cloning_history(
    plasmid_id: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return cloning and edit revision history for a plasmid from sequence_versions."""
    await require_sequence_access(db, current_user.id, plasmid_id, min_role="viewer")
    stmt = (
        select(SequenceVersionRecord)
        .where(SequenceVersionRecord.sequence_id == plasmid_id)
        .order_by(SequenceVersionRecord.version_number.desc())
    )
    res = await db.execute(stmt)
    rows = res.scalars().all()
    return {
        "plasmid_id": plasmid_id,
        "count": len(rows),
        "history": [
            {
                "id": r.id,
                "version_number": r.version_number,
                "length": len(r.sequence_snapshot or ""),
                "operation_description": r.operation_description or "Sequence revision",
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ],
    }
