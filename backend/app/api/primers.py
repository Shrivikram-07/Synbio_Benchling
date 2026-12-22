import uuid
from typing import List, Optional, Literal
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user, get_optional_current_user, require_project_access, require_sequence_access
from app.database import get_db
from app.models.db_models import UserRecord
from app.models.sequence import Feature, FeatureCreate, PlasmidDocumentDTO
from app.services.db_service import DbService
from app.services.sequence_service import SequenceService
from app.services.primer_service import (
    PCR_SALT_PRESETS,
    analyze_primer,
    check_primer_pair,
    design_primer_pairs,
    find_primer_binding_sites,
    simulate_pcr,
)

router = APIRouter(prefix="/primers", tags=["Primers & PCR"])
plasmid_primers_router = APIRouter(prefix="/plasmids/{plasmid_id}/primers", tags=["Primers & PCR"])


class SaltConditions(BaseModel):
    mv_conc: float = Field(50.0, ge=0.1, le=1000.0, description="Monovalent salt (Na+/K+) concentration in mM")
    dv_conc: float = Field(1.5, ge=0.0, le=50.0, description="Divalent salt (Mg2+) concentration in mM")
    dntp_conc: float = Field(0.6, ge=0.0, le=20.0, description="dNTP concentration in mM")
    dna_conc: float = Field(50.0, ge=1.0, le=10000.0, description="Primer DNA concentration in nM")


class PrimerAnalyzeRequest(SaltConditions):
    sequence: str = Field(..., description="Primer DNA sequence (5'->3')")
    name: str = Field("Primer", description="Primer name")


class PrimerPairCheckRequest(SaltConditions):
    forward_sequence: str = Field(..., description="Forward primer DNA sequence (5'->3')")
    reverse_sequence: str = Field(..., description="Reverse primer DNA sequence (5'->3')")
    forward_name: str = Field("Forward")
    reverse_name: str = Field("Reverse")


class PrimerDesignRequest(SaltConditions):
    sequence: str = Field(..., description="Template DNA sequence")
    topology: Literal["circular", "linear"] = Field("circular")
    target_start: Optional[int] = Field(None, description="Optional 1-based target start coordinate")
    target_end: Optional[int] = Field(None, description="Optional 1-based target end coordinate")
    product_size_min: int = Field(100, ge=40, le=20000)
    product_size_max: Optional[int] = Field(None, ge=40, le=50000)
    primer_min_size: int = Field(18, ge=12, le=40)
    primer_opt_size: int = Field(20, ge=12, le=40)
    primer_max_size: int = Field(25, ge=12, le=50)
    tm_min: float = Field(57.0, ge=35.0, le=85.0)
    tm_opt: float = Field(60.0, ge=35.0, le=85.0)
    tm_max: float = Field(65.0, ge=35.0, le=90.0)
    gc_min: float = Field(40.0, ge=10.0, le=80.0)
    gc_max: float = Field(65.0, ge=20.0, le=95.0)
    num_return: int = Field(5, ge=1, le=20)


class PrimerBindingRequest(SaltConditions):
    sequence: str = Field(..., description="Template DNA sequence")
    topology: Literal["circular", "linear"] = Field("circular")
    primer_sequence: str = Field(..., description="Primer DNA sequence (5'->3')")
    primer_name: str = Field("Primer")
    min_anneal_len: int = Field(15, ge=10, le=40)
    max_mismatches: int = Field(0, ge=0, le=5)


class PcrSimulationRequest(SaltConditions):
    sequence: str = Field(..., description="Template DNA sequence")
    topology: Literal["circular", "linear"] = Field("circular")
    forward_primer: str = Field(..., description="Forward primer sequence (5'->3')")
    reverse_primer: str = Field(..., description="Reverse primer sequence (5'->3')")
    forward_name: str = Field("Forward")
    reverse_name: str = Field("Reverse")
    plasmid_id: Optional[str] = Field(None, description="Optional plasmid ID to inherit annotations onto amplicon")
    features: Optional[List[FeatureCreate]] = Field(None, description="Optional features to map onto amplicon")
    min_anneal_len: int = Field(15, ge=10, le=40)
    max_mismatches: int = Field(0, ge=0, le=5)
    max_product_size: int = Field(15000, ge=50, le=50000)
    ladder_type: str = Field("1kb_plus")
    gel_percentage: float = Field(1.0, ge=0.5, le=3.0)


class ExportAmpliconRequest(BaseModel):
    name: str = Field(..., description="Document name for the new linear PCR amplicon")
    sequence: str = Field(..., description="Amplicon DNA sequence")
    description: Optional[str] = Field("")
    features: List[FeatureCreate] = Field(default_factory=list)


class SavePrimerFeatureRequest(BaseModel):
    name: str
    primer_sequence: str
    start: int = Field(..., ge=1)
    end: int = Field(..., ge=1)
    strand: int = Field(..., description="1 for forward, -1 for reverse")
    tm_c: Optional[float] = None
    gc_percent: Optional[float] = None
    notes: Optional[str] = None


@router.get("/presets")
async def list_salt_presets():
    """List standard PCR buffer salt presets."""
    return {"presets": PCR_SALT_PRESETS}


@router.post("/analyze")
async def api_analyze_primer(req: PrimerAnalyzeRequest):
    """Analyze a single primer sequence with Primer3 thermodynamics."""
    try:
        return analyze_primer(
            sequence=req.sequence,
            name=req.name,
            mv_conc=req.mv_conc,
            dv_conc=req.dv_conc,
            dntp_conc=req.dntp_conc,
            dna_conc=req.dna_conc,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/pair-check")
async def api_check_primer_pair(req: PrimerPairCheckRequest):
    """Check forward/reverse primer pair compatibility and heterodimer formation."""
    try:
        return check_primer_pair(
            forward_seq=req.forward_sequence,
            reverse_seq=req.reverse_sequence,
            forward_name=req.forward_name,
            reverse_name=req.reverse_name,
            mv_conc=req.mv_conc,
            dv_conc=req.dv_conc,
            dntp_conc=req.dntp_conc,
            dna_conc=req.dna_conc,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/design")
async def api_design_primers(req: PrimerDesignRequest):
    """Design ranked forward/reverse primer pairs using Primer3."""
    try:
        return design_primer_pairs(
            sequence=req.sequence,
            topology=req.topology,
            target_start=req.target_start,
            target_end=req.target_end,
            product_size_min=req.product_size_min,
            product_size_max=req.product_size_max,
            primer_min_size=req.primer_min_size,
            primer_opt_size=req.primer_opt_size,
            primer_max_size=req.primer_max_size,
            tm_min=req.tm_min,
            tm_opt=req.tm_opt,
            tm_max=req.tm_max,
            gc_min=req.gc_min,
            gc_max=req.gc_max,
            num_return=req.num_return,
            mv_conc=req.mv_conc,
            dv_conc=req.dv_conc,
            dntp_conc=req.dntp_conc,
            dna_conc=req.dna_conc,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Primer3 design error: {str(e)}")


@router.post("/binding-sites")
async def api_find_binding_sites(req: PrimerBindingRequest):
    """Locate and validate all binding sites for a primer on the template."""
    sites = find_primer_binding_sites(
        template_sequence=req.sequence,
        primer_sequence=req.primer_sequence,
        topology=req.topology,
        primer_name=req.primer_name,
        min_anneal_len=req.min_anneal_len,
        max_mismatches=req.max_mismatches,
        mv_conc=req.mv_conc,
        dv_conc=req.dv_conc,
        dntp_conc=req.dntp_conc,
        dna_conc=req.dna_conc,
    )
    return {"primer_name": req.primer_name, "count": len(sites), "sites": sites}


@router.post("/pcr")
async def api_simulate_pcr(
    req: PcrSimulationRequest,
    current_user: Optional[UserRecord] = Depends(get_optional_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Validate primer binding and simulate PCR amplification."""
    try:
        features: List[Feature] = []
        if req.features:
            for f in req.features:
                d = f.model_dump() if hasattr(f, "model_dump") else f.dict()
                d["id"] = d.get("id") or f"f_{uuid.uuid4().hex[:6]}"
                features.append(Feature(**d))
        if not features and req.plasmid_id:
            if current_user is None:
                raise HTTPException(
                    status_code=401,
                    detail="Authentication required to load sequence annotations by plasmid_id.",
                    headers={"WWW-Authenticate": "Bearer"},
                )
            await require_sequence_access(db, current_user.id, req.plasmid_id, min_role="viewer")
            doc = await DbService.get_plasmid(db, req.plasmid_id)
            if doc:
                features = doc.features

        return simulate_pcr(
            template_sequence=req.sequence,
            forward_primer=req.forward_primer,
            reverse_primer=req.reverse_primer,
            topology=req.topology,
            forward_name=req.forward_name,
            reverse_name=req.reverse_name,
            features=features,
            min_anneal_len=req.min_anneal_len,
            max_mismatches=req.max_mismatches,
            max_product_size=req.max_product_size,
            ladder_type=req.ladder_type,
            gel_percentage=req.gel_percentage,
            mv_conc=req.mv_conc,
            dv_conc=req.dv_conc,
            dntp_conc=req.dntp_conc,
            dna_conc=req.dna_conc,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/export-amplicon", response_model=PlasmidDocumentDTO)
async def api_export_amplicon(
    req: ExportAmpliconRequest,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Persist a simulated PCR amplicon as a new linear DNA document in the database."""
    await require_project_access(db, current_user.id, "default_project", min_role="researcher")
    clean_seq = SequenceService.sanitize_sequence(req.sequence)
    if not clean_seq:
        raise HTTPException(status_code=400, detail="Amplicon sequence cannot be empty.")

    doc_id = f"pcr_{uuid.uuid4().hex[:8]}"
    stats = SequenceService.calculate_stats(clean_seq, topology="linear")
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
        description=req.description or f"PCR amplicon ({len(clean_seq)} bp)",
        topology="linear",
        sequence=clean_seq,
        length=len(clean_seq),
        features=normalized_features,
        stats=stats,
    )
    return await DbService.save_plasmid(db, dto, source_format="PCR Simulation", operation_note="Generated from PCR")


@plasmid_primers_router.post("/save", response_model=PlasmidDocumentDTO)
async def api_save_primer_to_plasmid(
    plasmid_id: str,
    req: SavePrimerFeatureRequest,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Save a primer as a primer_bind feature annotation on an existing plasmid."""
    await require_sequence_access(db, current_user.id, plasmid_id, min_role="researcher")
    doc = await DbService.get_plasmid(db, plasmid_id)
    if not doc:
        raise HTTPException(status_code=404, detail=f"Plasmid '{plasmid_id}' not found.")

    note_parts = [f"5'-{req.primer_sequence.upper()}-3'"]
    if req.tm_c is not None:
        note_parts.append(f"Tm: {req.tm_c} °C")
    if req.gc_percent is not None:
        note_parts.append(f"GC: {req.gc_percent}%")
    if req.notes:
        note_parts.append(req.notes)
    note_str = " | ".join(note_parts)

    new_feat = Feature(
        id=f"primer_{uuid.uuid4().hex[:8]}",
        name=req.name,
        feature_type="primer_bind",
        start=req.start,
        end=req.end,
        strand=1 if req.strand >= 0 else -1,
        color="#eab308",
        qualifiers={"note": [note_str], "label": [req.name]},
        notes=note_str,
    )

    updated_doc = doc.model_copy(update={"features": list(doc.features) + [new_feat]})
    return await DbService.save_plasmid(db, updated_doc, operation_note=f"Added primer {req.name}")
