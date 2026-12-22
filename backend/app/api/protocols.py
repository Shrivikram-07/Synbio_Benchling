from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user
from app.database import get_db
from app.models.db_models import UserRecord
from app.schemas.protocol import (
    ProtocolCreate,
    ProtocolDTO,
    ProtocolListResponse,
    ProtocolStatus,
    ProtocolUpdate,
    ProtocolVersionDTO,
)
from app.services.protocol_service import ProtocolService
from app.services.registry_service import RegistryConflictError, RegistryError, RegistryNotFoundError

router = APIRouter(prefix="/notebook/protocols", tags=["ELN Protocols"])


def _handle_err(exc: Exception):
    if isinstance(exc, HTTPException):
        raise exc
    if isinstance(exc, RegistryNotFoundError):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    if isinstance(exc, RegistryConflictError):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    if isinstance(exc, RegistryError):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    raise exc


@router.get("", response_model=ProtocolListResponse)
async def list_protocols(
    project_id: Optional[str] = Query(None),
    status_filter: Optional[ProtocolStatus] = Query(None, alias="status"),
    category: Optional[str] = Query(None),
    q: Optional[str] = Query(None),
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List reusable global and project-scoped protocols accessible to the current user."""
    try:
        return await ProtocolService.list_protocols(
            db, user_id=current_user.id, project_id=project_id, status=status_filter, category=category, q=q
        )
    except Exception as exc:
        _handle_err(exc)


@router.post("", response_model=ProtocolDTO, status_code=status.HTTP_201_CREATED)
async def create_protocol(
    payload: ProtocolCreate,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Create a new versioned protocol template (author set server-side)."""
    try:
        return await ProtocolService.create_protocol(db, payload, user_id=current_user.id)
    except Exception as exc:
        _handle_err(exc)


@router.get("/{protocol_id}", response_model=ProtocolDTO)
async def get_protocol(
    protocol_id: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await ProtocolService.get_protocol(db, protocol_id, user_id=current_user.id)
    except Exception as exc:
        _handle_err(exc)


@router.put("/{protocol_id}", response_model=ProtocolDTO)
async def update_protocol(
    protocol_id: str,
    payload: ProtocolUpdate,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await ProtocolService.update_protocol(db, protocol_id, payload, user_id=current_user.id)
    except Exception as exc:
        _handle_err(exc)


@router.post("/{protocol_id}/duplicate", response_model=ProtocolDTO, status_code=status.HTTP_201_CREATED)
async def duplicate_protocol(
    protocol_id: str,
    project_id: Optional[str] = Query(None),
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await ProtocolService.duplicate_protocol(
            db, protocol_id, user_id=current_user.id, target_project_id=project_id
        )
    except Exception as exc:
        _handle_err(exc)


@router.get("/{protocol_id}/versions", response_model=List[ProtocolVersionDTO])
async def list_protocol_versions(
    protocol_id: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await ProtocolService.list_versions(db, protocol_id, user_id=current_user.id)
    except Exception as exc:
        _handle_err(exc)


@router.post("/{protocol_id}/archive", response_model=ProtocolDTO)
async def archive_protocol(
    protocol_id: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await ProtocolService.archive_protocol(db, protocol_id, user_id=current_user.id)
    except Exception as exc:
        _handle_err(exc)
