from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import (
    get_current_user,
    list_accessible_project_ids,
    require_project_access,
)
from app.database import get_db
from app.models.db_models import UserRecord
from app.schemas.registry import (
    EntityRelationshipCreate,
    EntityRelationshipDTO,
    EntitySchemaDefinition,
    EntityStatus,
    EntityType,
    LineageResponseDTO,
    RegistryEntityCreate,
    RegistryEntityDTO,
    RegistryEntityListResponse,
    RegistryEntityUpdate,
    RelatedRecordsResponseDTO,
)
from app.services.registry_service import (
    RegistryConflictError,
    RegistryError,
    RegistryNotFoundError,
    RegistryService,
)

router = APIRouter(prefix="/registry", tags=["Biological Registry"])


def _handle_domain_error(exc: Exception):
    if isinstance(exc, HTTPException):
        raise exc
    if isinstance(exc, RegistryNotFoundError):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    if isinstance(exc, RegistryConflictError):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    if isinstance(exc, RegistryError):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    raise exc


async def _load_authorized_entity(db: AsyncSession, entity_id: str, user_id: str, min_role: str = "viewer"):
    ent = await RegistryService.resolve_entity(db, entity_id)
    if not ent:
        raise RegistryNotFoundError(f"Registry entity '{entity_id}' not found.")
    if ent.project_id:
        await require_project_access(db, user_id, ent.project_id, min_role=min_role)
    return ent


@router.get("/schemas", response_model=List[EntitySchemaDefinition])
async def list_entity_schemas(current_user: UserRecord = Depends(get_current_user)):
    """Return configurable entity schema descriptors and validation rules."""
    return RegistryService.list_entity_schemas()


@router.get("/entities", response_model=RegistryEntityListResponse)
async def list_entities(
    q: Optional[str] = Query(None, description="Search by registry ID, name, or description"),
    entity_type: Optional[EntityType] = Query(None),
    status_filter: Optional[EntityStatus] = Query(None, alias="status"),
    project_id: Optional[str] = Query(None),
    sequence_id: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Search, filter, and paginate registered biological entities scoped to authorized projects."""
    try:
        if project_id:
            await require_project_access(db, current_user.id, project_id, min_role="viewer")
            return await RegistryService.list_entities(
                db=db,
                q=q,
                entity_type=entity_type,
                status=status_filter,
                project_id=project_id,
                sequence_id=sequence_id,
                limit=limit,
                offset=offset,
            )
        accessible = set(await list_accessible_project_ids(db, current_user.id))
        if not accessible:
            return RegistryEntityListResponse(total=0, offset=offset, limit=limit, items=[])
        resp = await RegistryService.list_entities(
            db=db,
            q=q,
            entity_type=entity_type,
            status=status_filter,
            sequence_id=sequence_id,
            limit=200,
            offset=0,
        )
        filtered = [i for i in resp.items if i.project_id in accessible]
        return RegistryEntityListResponse(
            total=len(filtered),
            offset=offset,
            limit=limit,
            items=filtered[offset : offset + limit],
        )
    except Exception as exc:
        _handle_domain_error(exc)


@router.post("/entities", response_model=RegistryEntityDTO, status_code=status.HTTP_201_CREATED)
async def create_entity(
    payload: RegistryEntityCreate,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Register a new biological entity inside an authorized project (actor derived from JWT)."""
    try:
        target_proj = payload.project_id or "default_project"
        await require_project_access(db, current_user.id, target_proj, min_role="researcher")
        safe_payload = payload.model_copy(update={"project_id": target_proj, "owner_id": current_user.id})
        return await RegistryService.create_entity(db, safe_payload, actor_id=current_user.id)
    except Exception as exc:
        _handle_domain_error(exc)


@router.get("/entities/{entity_id}", response_model=RegistryEntityDTO)
async def get_entity(
    entity_id: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        await _load_authorized_entity(db, entity_id, current_user.id, min_role="viewer")
        return await RegistryService.get_entity(db, entity_id)
    except Exception as exc:
        _handle_domain_error(exc)


@router.put("/entities/{entity_id}", response_model=RegistryEntityDTO)
async def update_entity(
    entity_id: str,
    payload: RegistryEntityUpdate,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        await _load_authorized_entity(db, entity_id, current_user.id, min_role="researcher")
        if payload.project_id:
            await require_project_access(db, current_user.id, payload.project_id, min_role="editor")
        return await RegistryService.update_entity(db, entity_id, payload)
    except Exception as exc:
        _handle_domain_error(exc)


@router.delete("/entities/{entity_id}")
async def delete_entity(
    entity_id: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        await _load_authorized_entity(db, entity_id, current_user.id, min_role="editor")
        return await RegistryService.delete_entity(db, entity_id)
    except Exception as exc:
        _handle_domain_error(exc)


@router.get("/entities/{entity_id}/lineage", response_model=LineageResponseDTO)
async def get_entity_lineage(
    entity_id: str,
    max_depth: int = Query(4, ge=1, le=8),
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        await _load_authorized_entity(db, entity_id, current_user.id, min_role="viewer")
        return await RegistryService.get_lineage(db, entity_id, max_depth=max_depth)
    except Exception as exc:
        _handle_domain_error(exc)


@router.get("/entities/{entity_id}/related", response_model=RelatedRecordsResponseDTO)
async def get_entity_related(
    entity_id: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        await _load_authorized_entity(db, entity_id, current_user.id, min_role="viewer")
        return await RegistryService.get_related(db, entity_id)
    except Exception as exc:
        _handle_domain_error(exc)


@router.post("/relationships", response_model=EntityRelationshipDTO, status_code=status.HTTP_201_CREATED)
async def create_relationship(
    payload: EntityRelationshipCreate,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        await _load_authorized_entity(db, payload.source_entity_id, current_user.id, min_role="researcher")
        await _load_authorized_entity(db, payload.target_entity_id, current_user.id, min_role="viewer")
        return await RegistryService.create_relationship(db, payload, actor_id=current_user.id)
    except Exception as exc:
        _handle_domain_error(exc)


@router.delete("/relationships/{relationship_id}")
async def delete_relationship(
    relationship_id: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        from app.models.db_models import EntityRelationshipRecord
        rel = await db.get(EntityRelationshipRecord, relationship_id)
        if not rel:
            raise RegistryNotFoundError(f"Relationship '{relationship_id}' not found.")
        await _load_authorized_entity(db, rel.source_entity_id, current_user.id, min_role="researcher")
        return await RegistryService.delete_relationship(db, relationship_id)
    except Exception as exc:
        _handle_domain_error(exc)
