import uuid
from typing import List, Optional
from fastapi import APIRouter, HTTPException, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import (
    get_current_user,
    list_accessible_project_ids,
    require_project_access,
    require_sequence_access,
)
from app.database import get_db
from app.models.db_models import SequenceRecord, SequenceVersionRecord, UserRecord
from app.models.sequence import (
    PlasmidDocumentDTO, PlasmidListResponse, PlasmidCreate, SequenceStats,
    EditInsertRequest, EditDeleteRequest, EditReplaceRequest,
    TransformRequest, SearchRequest, SearchResponse
)
from app.services.sequence_service import SequenceService
from app.services.db_service import DbService, SequenceInUseError

router = APIRouter(prefix="/plasmids", tags=["Plasmids & Sequences"])


@router.get("/summary", response_model=PlasmidListResponse)
async def list_plasmid_summaries(
    q: Optional[str] = Query(None, description="Search filter by name, description, or ID"),
    topology: Optional[str] = Query(None, description="Optional topology filter ('circular' or 'linear')"),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Fast paginated metadata list scoped to the authenticated user's projects."""
    accessible = list(await list_accessible_project_ids(db, current_user.id))
    if not accessible:
        return PlasmidListResponse(total=0, offset=offset, limit=limit, items=[])
    return await DbService.list_plasmid_summaries(
        db,
        q=q,
        topology=topology,
        limit=limit,
        offset=offset,
        project_ids=accessible,
    )


@router.get("", response_model=List[PlasmidDocumentDTO])
async def list_plasmids(
    limit: Optional[int] = Query(None, ge=1, le=10000),
    offset: int = Query(0, ge=0),
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Returns plasmids accessible to the authenticated user."""
    accessible = set(await list_accessible_project_ids(db, current_user.id))
    if not accessible:
        return []
    docs = await DbService.list_plasmids(db, limit=limit, offset=offset)
    if not docs:
        return []
    seq_rows = (
        await db.execute(
            select(SequenceRecord.id, SequenceRecord.project_id).where(
                SequenceRecord.id.in_([d.id for d in docs])
            )
        )
    ).all()
    proj_map = {sid: (pid or "default_project") for sid, pid in seq_rows}
    return [d for d in docs if proj_map.get(d.id) in accessible]


@router.get("/{plasmid_id}", response_model=PlasmidDocumentDTO)
async def get_plasmid(
    plasmid_id: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Retrieves a specific plasmid document from the database by ID."""
    await require_sequence_access(db, current_user.id, plasmid_id, min_role="viewer")
    doc = await DbService.get_plasmid(db, plasmid_id)
    if not doc:
        raise HTTPException(status_code=404, detail=f"Plasmid '{plasmid_id}' not found.")
    return doc


@router.post("", response_model=PlasmidDocumentDTO)
async def create_plasmid(
    payload: PlasmidCreate,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Creates and persists a new plasmid document in the user's authorized project."""
    target_project = payload.project_id or "default_project"
    await require_project_access(db, current_user.id, target_project, min_role="researcher")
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
        stats=stats,
    )
    return await DbService.save_plasmid(db, doc_dto, project_id=target_project)


@router.put("/{plasmid_id}", response_model=PlasmidDocumentDTO)
async def update_plasmid(
    plasmid_id: str,
    payload: PlasmidCreate,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Updates plasmid document in the database."""
    await require_sequence_access(db, current_user.id, plasmid_id, min_role="researcher")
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
        stats=stats,
    )
    return await DbService.save_plasmid(db, doc_dto)


@router.delete("/{plasmid_id}")
async def delete_plasmid(
    plasmid_id: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Deletes a plasmid from the database unless referenced by registry entities."""
    await require_sequence_access(db, current_user.id, plasmid_id, min_role="editor")
    try:
        success = await DbService.delete_plasmid(db, plasmid_id)
    except SequenceInUseError as e:
        raise HTTPException(status_code=409, detail=str(e))
    if not success:
        raise HTTPException(status_code=404, detail="Plasmid not found.")
    return {"status": "success", "message": f"Plasmid {plasmid_id} deleted."}


@router.post("/{plasmid_id}/edit/insert", response_model=PlasmidDocumentDTO)
async def insert_nucleotides(
    plasmid_id: str,
    req: EditInsertRequest,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await require_sequence_access(db, current_user.id, plasmid_id, min_role="researcher")
    doc = await DbService.get_plasmid(db, plasmid_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Plasmid not found.")

    new_seq, new_features = SequenceService.insert_sequence(
        seq=doc.sequence,
        features=doc.features,
        position=req.position,
        insert_seq=req.insert_sequence,
        is_circular=(doc.topology == "circular"),
    )
    new_stats = SequenceService.calculate_stats(new_seq, doc.topology)
    updated = doc.model_copy(update={
        "sequence": new_seq,
        "length": len(new_seq),
        "features": new_features,
        "stats": new_stats,
    })
    return await DbService.save_plasmid(db, updated)


@router.post("/{plasmid_id}/edit/delete", response_model=PlasmidDocumentDTO)
async def delete_nucleotides(
    plasmid_id: str,
    req: EditDeleteRequest,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await require_sequence_access(db, current_user.id, plasmid_id, min_role="researcher")
    doc = await DbService.get_plasmid(db, plasmid_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Plasmid not found.")

    try:
        new_seq, new_features = SequenceService.delete_sequence(
            seq=doc.sequence,
            features=doc.features,
            del_start=req.start,
            del_end=req.end,
            is_circular=(doc.topology == "circular"),
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    new_stats = SequenceService.calculate_stats(new_seq, doc.topology)
    updated = doc.model_copy(update={
        "sequence": new_seq,
        "length": len(new_seq),
        "features": new_features,
        "stats": new_stats,
    })
    return await DbService.save_plasmid(db, updated)


@router.post("/{plasmid_id}/edit/replace", response_model=PlasmidDocumentDTO)
async def replace_nucleotides(
    plasmid_id: str,
    req: EditReplaceRequest,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await require_sequence_access(db, current_user.id, plasmid_id, min_role="researcher")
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
            is_circular=(doc.topology == "circular"),
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    new_stats = SequenceService.calculate_stats(new_seq, doc.topology)
    updated = doc.model_copy(update={
        "sequence": new_seq,
        "length": len(new_seq),
        "features": new_features,
        "stats": new_stats,
    })
    return await DbService.save_plasmid(db, updated)


@router.post("/{plasmid_id}/transform", response_model=PlasmidDocumentDTO)
async def transform_sequence(
    plasmid_id: str,
    req: TransformRequest,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await require_sequence_access(db, current_user.id, plasmid_id, min_role="researcher")
    doc = await DbService.get_plasmid(db, plasmid_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Plasmid not found.")

    seq = doc.sequence
    L = len(seq)

    if req.operation == "reverse_complement":
        if req.start is None or (req.start == 1 and req.end == L):
            new_seq = SequenceService.reverse_complement(seq)
            new_features = [
                f.model_copy(update={
                    "start": L - f.end + 1,
                    "end": L - f.start + 1,
                    "strand": -f.strand,
                })
                for f in doc.features
            ]
        else:
            s = req.start
            e = req.end or L
            rev_sub = SequenceService.reverse_complement(seq[s - 1 : e])
            new_seq = seq[: s - 1] + rev_sub + seq[e:]
            new_features = doc.features
    elif req.operation == "complement":
        new_seq = SequenceService.complement(seq)
        new_features = doc.features
    else:
        new_seq = seq
        new_features = doc.features

    new_stats = SequenceService.calculate_stats(new_seq, doc.topology)
    updated = doc.model_copy(update={
        "sequence": new_seq,
        "features": new_features,
        "stats": new_stats,
    })
    return await DbService.save_plasmid(db, updated)


@router.post("/{plasmid_id}/search", response_model=SearchResponse)
async def search_motif(
    plasmid_id: str,
    req: SearchRequest,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await require_sequence_access(db, current_user.id, plasmid_id, min_role="viewer")
    doc = await DbService.get_plasmid(db, plasmid_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Plasmid not found.")
    return SequenceService.search_sequence(
        seq=doc.sequence,
        query=req.query,
        match_reverse_complement=req.match_reverse_complement,
        allow_iupac=req.allow_iupac,
        is_circular=(doc.topology == "circular"),
    )


@router.get("/{plasmid_id}/stats", response_model=SequenceStats)
async def get_sequence_stats(
    plasmid_id: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await require_sequence_access(db, current_user.id, plasmid_id, min_role="viewer")
    doc = await DbService.get_plasmid(db, plasmid_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Plasmid not found.")
    return SequenceService.calculate_stats(doc.sequence, doc.topology)


@router.get("/{plasmid_id}/translate")
async def translate_sequence(
    plasmid_id: str,
    frame: int = 1,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await require_sequence_access(db, current_user.id, plasmid_id, min_role="viewer")
    doc = await DbService.get_plasmid(db, plasmid_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Plasmid not found.")
    try:
        protein = SequenceService.translate_sequence(doc.sequence, frame)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {
        "frame": frame,
        "protein_sequence": protein,
        "amino_acid_length": len(protein),
    }


@router.get("/{plasmid_id}/versions")
async def list_sequence_versions(
    plasmid_id: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List immutable version history metadata for a canonical sequence."""
    await require_sequence_access(db, current_user.id, plasmid_id, min_role="viewer")
    rows = (
        await db.execute(
            select(SequenceVersionRecord)
            .where(SequenceVersionRecord.sequence_id == plasmid_id)
            .order_by(SequenceVersionRecord.version_number.desc())
        )
    ).scalars().all()
    return [
        {
            "id": v.id,
            "sequence_id": v.sequence_id,
            "version_number": v.version_number,
            "length": len(v.sequence_snapshot or ""),
            "operation_description": v.operation_description or "Sequence revision",
            "created_at": v.created_at.isoformat() if v.created_at else None,
        }
        for v in rows
    ]


@router.get("/{plasmid_id}/versions/compare")
async def compare_sequence_versions(
    plasmid_id: str,
    from_version: int = Query(..., ge=1),
    to_version: int = Query(..., ge=1),
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Compare two immutable sequence_versions snapshots and return structured DNA diff hunks."""
    import difflib
    import hashlib

    await require_sequence_access(db, current_user.id, plasmid_id, min_role="viewer")
    rows = (
        await db.execute(
            select(SequenceVersionRecord).where(
                SequenceVersionRecord.sequence_id == plasmid_id,
                SequenceVersionRecord.version_number.in_([from_version, to_version]),
            )
        )
    ).scalars().all()
    by_ver = {v.version_number: v for v in rows}
    if from_version not in by_ver or to_version not in by_ver:
        raise HTTPException(
            status_code=404,
            detail=f"One or both revisions (v{from_version}, v{to_version}) not found for '{plasmid_id}'.",
        )
    v_a = by_ver[from_version]
    v_b = by_ver[to_version]
    seq_a = v_a.sequence_snapshot or ""
    seq_b = v_b.sequence_snapshot or ""
    sha_a = hashlib.sha256(seq_a.encode("utf-8")).hexdigest()
    sha_b = hashlib.sha256(seq_b.encode("utf-8")).hexdigest()

    matcher = difflib.SequenceMatcher(a=seq_a, b=seq_b, autojunk=False)
    hunks = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        hunks.append({
            "op": tag,  # insert | delete | replace
            "from_start": i1 + 1,
            "from_end": i2,
            "to_start": j1 + 1,
            "to_end": j2,
            "removed": seq_a[i1:i2][:240],
            "removed_length": i2 - i1,
            "added": seq_b[j1:j2][:240],
            "added_length": j2 - j1,
        })
    return {
        "sequence_id": plasmid_id,
        "from_version": from_version,
        "to_version": to_version,
        "from_length": len(seq_a),
        "to_length": len(seq_b),
        "length_delta": len(seq_b) - len(seq_a),
        "identical": sha_a == sha_b,
        "similarity_percent": round(matcher.ratio() * 100.0, 2),
        "hunk_count": len(hunks),
        "hunks": hunks[:100],
    }


@router.get("/{plasmid_id}/versions/{version_number}/usage")
async def get_sequence_version_usage(
    plasmid_id: str,
    version_number: int,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return authorized cross-module records pinning a specific sequence revision."""
    from app.models.db_models import RegistryEntityRecord
    from app.models.notebook import NotebookEntityLinkRecord, NotebookEntryRecord
    from app.models.sample import SampleRecord
    from app.models.workflow import WorkflowEntityLinkRecord, WorkflowRunRecord, WorkflowTaskRecord

    await require_sequence_access(db, current_user.id, plasmid_id, min_role="viewer")
    accessible = set(await list_accessible_project_ids(db, current_user.id))

    ver = (
        await db.execute(
            select(SequenceVersionRecord).where(
                SequenceVersionRecord.sequence_id == plasmid_id,
                SequenceVersionRecord.version_number == version_number,
            )
        )
    ).scalar_one_or_none()
    if not ver:
        raise HTTPException(
            status_code=404,
            detail=f"Revision v{version_number} not found for plasmid '{plasmid_id}'.",
        )

    reg_rows = (
        await db.execute(
            select(RegistryEntityRecord).where(
                RegistryEntityRecord.sequence_id == plasmid_id,
                RegistryEntityRecord.sequence_version_number == version_number,
                RegistryEntityRecord.project_id.in_(list(accessible)),
            )
        )
    ).scalars().all()

    smp_rows = (
        await db.execute(
            select(SampleRecord).where(
                SampleRecord.sequence_id == plasmid_id,
                SampleRecord.sequence_revision_number == version_number,
                SampleRecord.project_id.in_(list(accessible)),
            )
        )
    ).scalars().all()

    nb_rows = (
        await db.execute(
            select(NotebookEntryRecord, NotebookEntityLinkRecord.relationship_type)
            .join(NotebookEntityLinkRecord, NotebookEntityLinkRecord.entry_id == NotebookEntryRecord.id)
            .where(
                NotebookEntityLinkRecord.sequence_id == plasmid_id,
                NotebookEntityLinkRecord.sequence_revision_number == version_number,
                NotebookEntryRecord.project_id.in_(list(accessible)),
            )
        )
    ).all()

    wf_rows = (
        await db.execute(
            select(
                WorkflowRunRecord.run_code,
                WorkflowRunRecord.name,
                WorkflowRunRecord.status,
                WorkflowTaskRecord.task_code,
                WorkflowTaskRecord.name,
                WorkflowEntityLinkRecord.relationship_type,
            )
            .join(WorkflowRunRecord, WorkflowEntityLinkRecord.workflow_run_id == WorkflowRunRecord.id)
            .outerjoin(WorkflowTaskRecord, WorkflowEntityLinkRecord.workflow_task_id == WorkflowTaskRecord.id)
            .where(
                WorkflowEntityLinkRecord.sequence_id == plasmid_id,
                WorkflowEntityLinkRecord.sequence_revision_number == version_number,
                WorkflowRunRecord.project_id.in_(list(accessible)),
            )
        )
    ).all()

    return {
        "sequence_id": plasmid_id,
        "version_number": version_number,
        "registry_entities": [
            {"id": r.id, "registry_id": r.registry_id, "name": r.name, "status": r.status}
            for r in reg_rows
        ],
        "samples": [
            {"id": s.id, "sample_code": s.sample_code, "name": s.name, "status": s.status}
            for s in smp_rows
        ],
        "notebook_entries": [
            {"id": n.id, "entry_code": n.entry_code, "title": n.title, "status": n.status, "relationship_type": rel}
            for n, rel in nb_rows
        ],
        "workflows": [
            {
                "run_code": rc,
                "run_name": rn,
                "run_status": rs,
                "task_code": tc,
                "task_name": tn,
                "relationship_type": rel,
            }
            for rc, rn, rs, tc, tn, rel in wf_rows
        ],
    }


@router.get("/{plasmid_id}/versions/{version_number}", response_model=PlasmidDocumentDTO)
async def get_sequence_version_document(
    plasmid_id: str,
    version_number: int,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve a read-only PlasmidDocumentDTO reflecting an exact historical sequence_versions snapshot."""
    await require_sequence_access(db, current_user.id, plasmid_id, min_role="viewer")
    doc = await DbService.get_plasmid(db, plasmid_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Plasmid not found.")
    ver = (
        await db.execute(
            select(SequenceVersionRecord).where(
                SequenceVersionRecord.sequence_id == plasmid_id,
                SequenceVersionRecord.version_number == version_number,
            )
        )
    ).scalar_one_or_none()
    if not ver:
        raise HTTPException(
            status_code=404,
            detail=f"Revision v{version_number} not found for plasmid '{plasmid_id}'.",
        )
    snap_seq = ver.sequence_snapshot or ""
    stats = SequenceService.calculate_stats(snap_seq, doc.topology)
    return PlasmidDocumentDTO(
        id=doc.id,
        name=f"{doc.name} (rev v{ver.version_number})",
        description=f"Pinned revision v{ver.version_number}: {ver.operation_description or 'Sequence snapshot'}",
        topology=doc.topology,
        sequence=snap_seq,
        length=len(snap_seq),
        features=doc.features,
        stats=stats,
    )
