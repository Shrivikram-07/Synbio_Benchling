import uuid
from typing import List, Optional
from fastapi import APIRouter, HTTPException, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.sequence import (
    PlasmidDocumentDTO, PlasmidListResponse, PlasmidCreate, SequenceStats,
    EditInsertRequest, EditDeleteRequest, EditReplaceRequest,
    TransformRequest, SearchRequest, SearchResponse
)
from app.services.sequence_service import SequenceService
from app.services.db_service import DbService

router = APIRouter(prefix="/plasmids", tags=["Plasmids & Sequences"])

@router.get("/summary", response_model=PlasmidListResponse)
async def list_plasmid_summaries(
    q: Optional[str] = Query(None, description="Search filter by name, description, or ID"),
    topology: Optional[str] = Query(None, description="Optional topology filter ('circular' or 'linear')"),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    """Fast paginated metadata list without transferring full DNA sequences."""
    return await DbService.list_plasmid_summaries(db, q=q, topology=topology, limit=limit, offset=offset)

@router.get("", response_model=List[PlasmidDocumentDTO])
async def list_plasmids(
    limit: Optional[int] = Query(None, ge=1, le=10000),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    """Returns plasmids stored in the database (supports optional limit/offset pagination)."""
    return await DbService.list_plasmids(db, limit=limit, offset=offset)

@router.get("/{plasmid_id}", response_model=PlasmidDocumentDTO)
async def get_plasmid(plasmid_id: str, db: AsyncSession = Depends(get_db)):
    """Retrieves a specific plasmid document from the database by ID."""
    doc = await DbService.get_plasmid(db, plasmid_id)
    if not doc:
        raise HTTPException(status_code=404, detail=f"Plasmid '{plasmid_id}' not found.")
    return doc

@router.post("", response_model=PlasmidDocumentDTO)
async def create_plasmid(payload: PlasmidCreate, db: AsyncSession = Depends(get_db)):
    """Creates and persists a new plasmid document in the database."""
    doc_id = payload.id or str(uuid.uuid4())[:8]
    clean_seq = SequenceService.sanitize_sequence(payload.sequence)
    stats = SequenceService.calculate_stats(clean_seq, payload.topology)

    doc_dto = PlasmidDocumentDTO(
        id=doc_id,
        name=payload.name,
        description=payload.description or "",
        topology=payload.topology,
        sequence=clean_seq,
        length=len(clean_seq),
        features=payload.features,
        stats=stats
    )

    return await DbService.save_plasmid(db, doc_dto)

@router.put("/{plasmid_id}", response_model=PlasmidDocumentDTO)
async def update_plasmid(plasmid_id: str, payload: PlasmidCreate, db: AsyncSession = Depends(get_db)):
    """Updates plasmid document in the database."""
    clean_seq = SequenceService.sanitize_sequence(payload.sequence)
    stats = SequenceService.calculate_stats(clean_seq, payload.topology)

    doc_dto = PlasmidDocumentDTO(
        id=plasmid_id,
        name=payload.name,
        description=payload.description or "",
        topology=payload.topology,
        sequence=clean_seq,
        length=len(clean_seq),
        features=payload.features,
        stats=stats
    )
    return await DbService.save_plasmid(db, doc_dto)

@router.delete("/{plasmid_id}")
async def delete_plasmid(plasmid_id: str, db: AsyncSession = Depends(get_db)):
    """Deletes a plasmid from the database."""
    success = await DbService.delete_plasmid(db, plasmid_id)
    if not success:
        raise HTTPException(status_code=404, detail="Plasmid not found.")
    return {"status": "success", "message": f"Plasmid {plasmid_id} deleted."}

@router.post("/{plasmid_id}/edit/insert", response_model=PlasmidDocumentDTO)
async def insert_nucleotides(plasmid_id: str, req: EditInsertRequest, db: AsyncSession = Depends(get_db)):
    """Inserts nucleotides into the plasmid sequence, synchronizes features, and saves to DB."""
    doc = await DbService.get_plasmid(db, plasmid_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Plasmid not found.")
    
    new_seq, new_features = SequenceService.insert_sequence(
        seq=doc.sequence,
        features=doc.features,
        position=req.position,
        insert_seq=req.insert_sequence,
        is_circular=(doc.topology == "circular")
    )
    new_stats = SequenceService.calculate_stats(new_seq, doc.topology)
    updated = doc.copy(update={
        "sequence": new_seq,
        "length": len(new_seq),
        "features": new_features,
        "stats": new_stats
    })
    return await DbService.save_plasmid(db, updated)

@router.post("/{plasmid_id}/edit/delete", response_model=PlasmidDocumentDTO)
async def delete_nucleotides(plasmid_id: str, req: EditDeleteRequest, db: AsyncSession = Depends(get_db)):
    """Deletes nucleotides from start..end, adjusts affected features, and persists to DB."""
    doc = await DbService.get_plasmid(db, plasmid_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Plasmid not found.")
    
    try:
        new_seq, new_features = SequenceService.delete_sequence(
            seq=doc.sequence,
            features=doc.features,
            del_start=req.start,
            del_end=req.end,
            is_circular=(doc.topology == "circular")
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    new_stats = SequenceService.calculate_stats(new_seq, doc.topology)
    updated = doc.copy(update={
        "sequence": new_seq,
        "length": len(new_seq),
        "features": new_features,
        "stats": new_stats
    })
    return await DbService.save_plasmid(db, updated)

@router.post("/{plasmid_id}/edit/replace", response_model=PlasmidDocumentDTO)
async def replace_nucleotides(plasmid_id: str, req: EditReplaceRequest, db: AsyncSession = Depends(get_db)):
    """Replaces nucleotides in start..end range with new sequence in DB."""
    doc = await DbService.get_plasmid(db, plasmid_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Plasmid not found.")
    
    try:
        new_seq, new_features = SequenceService.replace_sequence(
            seq=doc.sequence,
            features=doc.features,
            start=req.start,
            end=req.end,
            replacement=req.replacement_sequence,
            is_circular=(doc.topology == "circular")
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    new_stats = SequenceService.calculate_stats(new_seq, doc.topology)
    updated = doc.copy(update={
        "sequence": new_seq,
        "length": len(new_seq),
        "features": new_features,
        "stats": new_stats
    })
    return await DbService.save_plasmid(db, updated)

@router.post("/{plasmid_id}/transform", response_model=PlasmidDocumentDTO)
async def transform_sequence(plasmid_id: str, req: TransformRequest, db: AsyncSession = Depends(get_db)):
    """Applies biological sequence transformations and persists to DB."""
    doc = await DbService.get_plasmid(db, plasmid_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Plasmid not found.")
    
    seq = doc.sequence
    L = len(seq)

    if req.operation == "reverse_complement":
        if req.start is None or (req.start == 1 and req.end == L):
            new_seq = SequenceService.reverse_complement(seq)
            new_features = []
            for f in doc.features:
                new_start = L - f.end + 1
                new_end = L - f.start + 1
                new_features.append(f.copy(update={
                    "start": new_start,
                    "end": new_end,
                    "strand": -f.strand
                }))
        else:
            s = req.start
            e = req.end or L
            sub = seq[s - 1:e]
            rev_sub = SequenceService.reverse_complement(sub)
            new_seq = seq[:s - 1] + rev_sub + seq[e:]
            new_features = doc.features
    elif req.operation == "complement":
        new_seq = SequenceService.complement(seq)
        new_features = doc.features
    else:
        new_seq = seq
        new_features = doc.features

    new_stats = SequenceService.calculate_stats(new_seq, doc.topology)
    updated = doc.copy(update={
        "sequence": new_seq,
        "features": new_features,
        "stats": new_stats
    })
    return await DbService.save_plasmid(db, updated)

@router.post("/{plasmid_id}/search", response_model=SearchResponse)
async def search_motif(plasmid_id: str, req: SearchRequest, db: AsyncSession = Depends(get_db)):
    """Searches for nucleotide patterns in the database plasmid."""
    doc = await DbService.get_plasmid(db, plasmid_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Plasmid not found.")
    return SequenceService.search_sequence(
        seq=doc.sequence,
        query=req.query,
        match_reverse_complement=req.match_reverse_complement,
        allow_iupac=req.allow_iupac,
        is_circular=(doc.topology == "circular")
    )

@router.get("/{plasmid_id}/stats", response_model=SequenceStats)
async def get_sequence_stats(plasmid_id: str, db: AsyncSession = Depends(get_db)):
    """Calculates GC%, Tm, MW, base counts for plasmid in DB."""
    doc = await DbService.get_plasmid(db, plasmid_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Plasmid not found.")
    return SequenceService.calculate_stats(doc.sequence, doc.topology)

@router.get("/{plasmid_id}/translate")
async def translate_sequence(plasmid_id: str, frame: int = 1, db: AsyncSession = Depends(get_db)):
    """Translates sequence in reading frame 1, 2, or 3."""
    doc = await DbService.get_plasmid(db, plasmid_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Plasmid not found.")
    protein = SequenceService.translate_sequence(doc.sequence, frame)
    return {
        "frame": frame,
        "protein_sequence": protein,
        "amino_acid_length": len(protein)
    }
