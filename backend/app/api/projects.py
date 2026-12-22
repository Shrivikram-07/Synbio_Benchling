from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import (
    get_current_user,
    list_accessible_project_ids,
    require_project_access,
)
from app.database import get_db
from app.models.db_models import ProjectRecord, UserRecord
from app.schemas.registry import (
    OrganizationCreate,
    OrganizationDTO,
    ProjectCreate,
    ProjectDTO,
    ProjectMemberCreate,
    ProjectMemberDTO,
)
from app.services.registry_service import (
    RegistryConflictError,
    RegistryError,
    RegistryNotFoundError,
    RegistryService,
)

router = APIRouter(tags=["Organizations & Projects"])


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


@router.get("/organizations", response_model=List[OrganizationDTO])
async def list_organizations(
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List workspace organizations associated with the authenticated user's projects."""
    accessible_pids = await list_accessible_project_ids(db, current_user.id)
    all_orgs = await RegistryService.list_organizations(db)
    if not accessible_pids:
        return []
    org_ids = {
        oid for oid in (
            await db.execute(
                select(ProjectRecord.organization_id).where(ProjectRecord.id.in_(accessible_pids))
            )
        ).scalars().all() if oid
    }
    return [o for o in all_orgs if o.id in org_ids]


@router.post("/organizations", response_model=OrganizationDTO, status_code=status.HTTP_201_CREATED)
async def create_organization(
    payload: OrganizationCreate,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Create a new workspace organization."""
    try:
        return await RegistryService.create_organization(db, payload)
    except Exception as exc:
        _handle_err(exc)


@router.get("/projects", response_model=List[ProjectDTO])
async def list_projects(
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List projects accessible to the authenticated user."""
    accessible = set(await list_accessible_project_ids(db, current_user.id))
    all_projects = await RegistryService.list_projects(db)
    return [p for p in all_projects if p.id in accessible]


@router.post("/projects", response_model=ProjectDTO, status_code=status.HTTP_201_CREATED)
async def create_project(
    payload: ProjectCreate,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Create a project owned by the authenticated user (never trusts client owner_id)."""
    try:
        safe_payload = payload.model_copy(update={"owner_id": current_user.id})
        return await RegistryService.create_project(db, safe_payload, actor_id=current_user.id)
    except Exception as exc:
        _handle_err(exc)


@router.post(
    "/projects/{project_id}/members",
    response_model=ProjectMemberDTO,
    status_code=status.HTTP_201_CREATED,
)
async def add_project_member(
    project_id: str,
    payload: ProjectMemberCreate,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Add a member with a scoped role to a project (requires admin or owner)."""
    try:
        await require_project_access(db, current_user.id, project_id, min_role="admin")
        return await RegistryService.add_project_member(db, project_id, payload)
    except Exception as exc:
        _handle_err(exc)
