from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any

from app.services.restriction_service import (
    get_all_enzymes_catalog,
    get_enzyme_info,
    find_restriction_sites,
    simulate_digestion,
    calculate_gel_migration,
    POPULAR_ENZYMES
)

router = APIRouter(prefix="/restriction", tags=["Restriction Analysis"])

class RestrictionAnalysisRequest(BaseModel):
    sequence: str = Field(..., description="Nucleotide sequence to analyze")
    topology: str = Field("circular", description="Topology: 'circular' or 'linear'")
    selected_enzymes: Optional[List[str]] = Field(None, description="Optional list of enzyme names to filter")
    catalog_scope: Optional[str] = Field("commercial", description="Scope: 'popular' (32), 'commercial' (623), or 'all' (1088)")

class RestrictionDigestRequest(BaseModel):
    sequence: str = Field(..., description="Nucleotide sequence to digest")
    topology: str = Field("circular", description="Topology: 'circular' or 'linear'")
    enzymes: List[str] = Field(..., description="List of enzyme names for digestion")
    ladder_type: Optional[str] = Field("1kb_plus", description="Ladder type for gel simulation ('1kb_plus' or '100bp')")
    gel_percentage: Optional[float] = Field(1.0, description="Agarose gel percentage (0.7 to 2.0)")

@router.get("/enzymes")
async def list_enzymes(
    catalog_mode: str = Query("commercial", description="Catalog scope: 'popular', 'commercial' (623), or 'all' (1088)"),
    popular_only: Optional[bool] = Query(None, description="Legacy flag for backwards compatibility")
):
    """List available restriction enzymes with recognition sites, cut patterns, and overhang types."""
    mode = "popular" if popular_only is True else catalog_mode
    catalog = get_all_enzymes_catalog(catalog_mode=mode)
    return {
        "count": len(catalog),
        "catalog_mode": mode,
        "popular_enzymes": POPULAR_ENZYMES,
        "enzymes": catalog
    }

@router.get("/enzymes/{name}")
async def get_enzyme_details(name: str):
    """Get detailed cleavage properties and recognition motif for a specific restriction enzyme."""
    info = get_enzyme_info(name)
    if not info:
        raise HTTPException(status_code=404, detail=f"Restriction enzyme '{name}' not found.")
    return info

@router.post("/analyze")
async def analyze_restriction(req: RestrictionAnalysisRequest):
    """Analyze sequence for restriction recognition sites and cut frequencies."""
    if not req.sequence:
        raise HTTPException(status_code=400, detail="Sequence cannot be empty.")
    
    results = find_restriction_sites(
        sequence=req.sequence,
        topology=req.topology,
        selected_enzymes=req.selected_enzymes,
        catalog_scope=req.catalog_scope or "commercial"
    )
    return results

@router.post("/digest")
async def digest_sequence(req: RestrictionDigestRequest):
    """
    Simulate restriction enzyme digestion.
    Calculates fragments, overhang types, origin-spanning fragments, and virtual gel migration.
    """
    if not req.sequence:
        raise HTTPException(status_code=400, detail="Sequence cannot be empty.")
    if not req.enzymes:
        raise HTTPException(status_code=400, detail="At least one restriction enzyme must be selected.")

    digest_res = simulate_digestion(
        sequence=req.sequence,
        topology=req.topology,
        enzyme_names=req.enzymes
    )

    gel_res = calculate_gel_migration(
        fragments=digest_res["fragments"],
        uncut_length=len(req.sequence),
        ladder_type=req.ladder_type or "1kb_plus",
        gel_percentage=req.gel_percentage or 1.0
    )

    return {
        **digest_res,
        "gel_migration": gel_res
    }
