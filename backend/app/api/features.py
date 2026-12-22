import uuid
from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.security import get_current_user, require_sequence_access
from app.database import get_db
from app.models.db_models import UserRecord
from app.models.sequence import Feature, FeatureCreate, FeatureUpdate, PlasmidDocumentDTO
from app.services.db_service import DbService

router = APIRouter(prefix="/plasmids/{plasmid_id}/features", tags=["Feature Annotations"])

@router.post("", response_model=PlasmidDocumentDTO)
async def add_feature(
    plasmid_id: str,
    payload: FeatureCreate,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Adds a new feature annotation to the plasmid and persists to database."""
    await require_sequence_access(db, current_user.id, plasmid_id, min_role="researcher")
    doc = await DbService.get_plasmid(db, plasmid_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Plasmid not found.")
    
    feat_id = payload.id or f"feat_{str(uuid.uuid4())[:8]}"
    
    # Coordinate validation
    if payload.start < 1 or payload.end < 1:
        raise HTTPException(status_code=400, detail="Coordinates must be positive 1-based integers.")
    if doc.topology == "linear" and payload.start > payload.end:
        raise HTTPException(status_code=400, detail="Linear DNA feature start cannot exceed end.")

    new_feat = Feature(
        id=feat_id,
        name=payload.name,
        feature_type=payload.feature_type,
        start=payload.start,
        end=payload.end,
        strand=payload.strand,
        color=payload.color or "#3b82f6",
        qualifiers=payload.qualifiers or {},
        notes=payload.notes
    )

    updated_features = list(doc.features) + [new_feat]
    updated_doc = doc.copy(update={"features": updated_features})
    return await DbService.save_plasmid(db, updated_doc)

@router.put("/{feat_id}", response_model=PlasmidDocumentDTO)
async def update_feature(
    plasmid_id: str,
    feat_id: str,
    payload: FeatureUpdate,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Updates an existing feature annotation in the database."""
    await require_sequence_access(db, current_user.id, plasmid_id, min_role="researcher")
    doc = await DbService.get_plasmid(db, plasmid_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Plasmid not found.")
    
    target_idx = None
    for idx, f in enumerate(doc.features):
        if f.id == feat_id:
            target_idx = idx
            break
            
    if target_idx is None:
        raise HTTPException(status_code=404, detail=f"Feature '{feat_id}' not found.")

    old = doc.features[target_idx]
    updated_feat = Feature(
        id=old.id,
        name=payload.name if payload.name is not None else old.name,
        feature_type=payload.feature_type if payload.feature_type is not None else old.feature_type,
        start=payload.start if payload.start is not None else old.start,
        end=payload.end if payload.end is not None else old.end,
        strand=payload.strand if payload.strand is not None else old.strand,
        color=payload.color if payload.color is not None else old.color,
        qualifiers=payload.qualifiers if payload.qualifiers is not None else old.qualifiers,
        notes=payload.notes if payload.notes is not None else old.notes
    )

    new_features = list(doc.features)
    new_features[target_idx] = updated_feat
    updated_doc = doc.copy(update={"features": new_features})
    return await DbService.save_plasmid(db, updated_doc)

@router.delete("/{feat_id}", response_model=PlasmidDocumentDTO)
async def delete_feature(
    plasmid_id: str,
    feat_id: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Deletes a feature annotation from the database."""
    await require_sequence_access(db, current_user.id, plasmid_id, min_role="researcher")
    doc = await DbService.get_plasmid(db, plasmid_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Plasmid not found.")
    
    new_features = [f for f in doc.features if f.id != feat_id]
    if len(new_features) == len(doc.features):
        raise HTTPException(status_code=404, detail=f"Feature '{feat_id}' not found.")

    updated_doc = doc.copy(update={"features": new_features})
    return await DbService.save_plasmid(db, updated_doc)
