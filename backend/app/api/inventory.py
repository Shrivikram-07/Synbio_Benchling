from datetime import datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user, require_project_access
from app.database import get_db
from app.models.db_models import UserRecord
from app.models.inventory_transaction import InventoryTransactionRecord
from app.models.sample import SampleRecord
from app.schemas.inventory_location import (
    LocationCreate,
    LocationDTO,
    LocationMoveRequest,
    LocationStatus,
    LocationStatusUpdate,
    LocationTreeNodeDTO,
    LocationUpdate,
)
from app.schemas.inventory_transaction import InventorySummaryDTO, InventoryTransactionDTO
from app.schemas.sample import (
    SampleAliquotRequest,
    SampleConsumeRequest,
    SampleCreate,
    SampleDetailDTO,
    SampleListResponse,
    SampleMoveRequest,
    SampleReserveRequest,
    SampleStatus,
    SampleStatusUpdate,
    SampleType,
    SampleUpdate,
)
from app.services.inventory_location_service import InventoryLocationService
from app.services.inventory_transaction_service import InventoryTransactionService
from app.services.registry_service import RegistryConflictError, RegistryError, RegistryNotFoundError
from app.services.sample_service import SampleService

router = APIRouter(prefix="/inventory", tags=["Sample & Inventory Management"])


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


async def _load_authorized_sample(db: AsyncSession, identifier: str, user_id: str, min_role: str = "viewer") -> SampleRecord:
    sample = await SampleService.resolve_sample(db, identifier)
    if not sample:
        raise RegistryNotFoundError(f"Sample '{identifier}' not found.")
    await require_project_access(db, user_id, sample.project_id, min_role=min_role)
    return sample


# ---------------------------------------------------------------------------
# Dashboard Summary
# ---------------------------------------------------------------------------

@router.get("/summary", response_model=InventorySummaryDTO)
async def get_inventory_summary(
    project_id: Optional[str] = Query(None),
    low_quantity_threshold: float = Query(10.0, ge=0.0, le=1_000_000.0),
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await SampleService.get_summary(
            db,
            user_id=current_user.id,
            project_id=project_id,
            low_quantity_threshold=low_quantity_threshold,
        )
    except Exception as exc:
        _handle_err(exc)


# ---------------------------------------------------------------------------
# Locations API
# ---------------------------------------------------------------------------

@router.get("/locations", response_model=List[LocationDTO])
async def list_locations(
    project_id: Optional[str] = Query(None),
    status_filter: Optional[LocationStatus] = Query(None, alias="status"),
    q: Optional[str] = Query(None),
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await InventoryLocationService.list_locations(
            db, user_id=current_user.id, project_id=project_id, status=status_filter, q=q
        )
    except Exception as exc:
        _handle_err(exc)


@router.get("/locations/tree", response_model=List[LocationTreeNodeDTO])
async def get_location_tree(
    project_id: Optional[str] = Query(None),
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await InventoryLocationService.get_tree(db, user_id=current_user.id, project_id=project_id)
    except Exception as exc:
        _handle_err(exc)


@router.get("/locations/{location_id}", response_model=LocationDTO)
async def get_location(
    location_id: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await InventoryLocationService.get_location(db, location_id, user_id=current_user.id)
    except Exception as exc:
        _handle_err(exc)


@router.post("/locations", response_model=LocationDTO, status_code=status.HTTP_201_CREATED)
async def create_location(
    payload: LocationCreate,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await InventoryLocationService.create_location(db, payload, user_id=current_user.id)
    except Exception as exc:
        _handle_err(exc)


@router.put("/locations/{location_id}", response_model=LocationDTO)
async def update_location(
    location_id: str,
    payload: LocationUpdate,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await InventoryLocationService.update_location(db, location_id, payload, user_id=current_user.id)
    except Exception as exc:
        _handle_err(exc)


@router.patch("/locations/{location_id}/status", response_model=LocationDTO)
async def update_location_status(
    location_id: str,
    payload: LocationStatusUpdate,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await InventoryLocationService.update_status(
            db, location_id, payload.status, user_id=current_user.id
        )
    except Exception as exc:
        _handle_err(exc)


@router.post("/locations/{location_id}/move", response_model=LocationDTO)
async def move_location(
    location_id: str,
    payload: LocationMoveRequest,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await InventoryLocationService.move_location(
            db, location_id, payload.new_parent_location_id, user_id=current_user.id
        )
    except Exception as exc:
        _handle_err(exc)


@router.get("/locations/{location_id}/children", response_model=List[LocationDTO])
async def list_location_children(
    location_id: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await InventoryLocationService.list_children(db, location_id, user_id=current_user.id)
    except Exception as exc:
        _handle_err(exc)


@router.get("/locations/{location_id}/contents", response_model=SampleListResponse)
async def list_location_contents(
    location_id: str,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        loc = await InventoryLocationService.resolve_location(db, location_id)
        if not loc:
            raise RegistryNotFoundError(f"Location '{location_id}' not found.")
        await require_project_access(db, current_user.id, loc.project_id, min_role="viewer")
        return await SampleService.list_samples(
            db, user_id=current_user.id, project_id=loc.project_id, location_id=loc.id, limit=limit, offset=offset
        )
    except Exception as exc:
        _handle_err(exc)


# ---------------------------------------------------------------------------
# Samples API
# ---------------------------------------------------------------------------

@router.get("/samples", response_model=SampleListResponse)
async def list_samples(
    project_id: Optional[str] = Query(None),
    sample_type: Optional[SampleType] = Query(None),
    status_filter: Optional[SampleStatus] = Query(None, alias="status"),
    registry_entity: Optional[str] = Query(None),
    location_id: Optional[str] = Query(None),
    created_by: Optional[str] = Query(None),
    q: Optional[str] = Query(None),
    created_after: Optional[datetime] = Query(None),
    created_before: Optional[datetime] = Query(None),
    sort: str = Query("updated_desc", pattern="^(updated_desc|created_desc|name_asc|quantity_asc|quantity_desc)$"),
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await SampleService.list_samples(
            db,
            user_id=current_user.id,
            project_id=project_id,
            sample_type=sample_type,
            status=status_filter,
            registry_entity=registry_entity,
            location_id=location_id,
            created_by=created_by,
            q=q,
            created_after=created_after,
            created_before=created_before,
            sort=sort,
            limit=limit,
            offset=offset,
        )
    except Exception as exc:
        _handle_err(exc)


@router.post("/samples", response_model=SampleDetailDTO, status_code=status.HTTP_201_CREATED)
async def create_sample(
    payload: SampleCreate,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await SampleService.create_sample(db, payload, user_id=current_user.id)
    except Exception as exc:
        _handle_err(exc)


@router.get("/samples/{sample_id}", response_model=SampleDetailDTO)
async def get_sample(
    sample_id: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        sample = await _load_authorized_sample(db, sample_id, current_user.id, min_role="viewer")
        return await SampleService.get_detail(db, sample)
    except Exception as exc:
        _handle_err(exc)


@router.put("/samples/{sample_id}", response_model=SampleDetailDTO)
async def update_sample(
    sample_id: str,
    payload: SampleUpdate,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        sample = await _load_authorized_sample(db, sample_id, current_user.id, min_role="researcher")
        return await SampleService.update_sample(db, sample, payload, user_id=current_user.id)
    except Exception as exc:
        _handle_err(exc)


@router.patch("/samples/{sample_id}/status", response_model=SampleDetailDTO)
async def update_sample_status(
    sample_id: str,
    payload: SampleStatusUpdate,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        sample = await _load_authorized_sample(db, sample_id, current_user.id, min_role="researcher")
        return await SampleService.change_status(
            db, sample, payload.status, user_id=current_user.id, notes=payload.notes
        )
    except Exception as exc:
        _handle_err(exc)


@router.get("/samples/{sample_id}/transactions", response_model=List[InventoryTransactionDTO])
async def list_sample_transactions(
    sample_id: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        sample = await _load_authorized_sample(db, sample_id, current_user.id, min_role="viewer")
        rows = (
            await db.execute(
                select(InventoryTransactionRecord)
                .where(InventoryTransactionRecord.sample_id == sample.id)
                .order_by(InventoryTransactionRecord.created_at.desc())
            )
        ).scalars().all()
        return await InventoryTransactionService.hydrate_many(db, rows)
    except Exception as exc:
        _handle_err(exc)


@router.get("/samples/{sample_id}/history", response_model=List[InventoryTransactionDTO])
async def get_sample_history(
    sample_id: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await list_sample_transactions(sample_id, current_user, db)


@router.get("/samples/{sample_id}/related")
async def get_sample_related(
    sample_id: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        sample = await _load_authorized_sample(db, sample_id, current_user.id, min_role="viewer")
        detail = await SampleService.get_detail(db, sample)
        return {
            "sample_id": detail.id,
            "sample_code": detail.sample_code,
            "registry_entity_id": detail.registry_entity_id,
            "registry_code": detail.registry_code,
            "sequence_id": detail.sequence_id,
            "sequence_revision_number": detail.sequence_revision_number,
            "parent_sample_id": detail.parent_sample_id,
            "parent_sample_code": detail.parent_sample_code,
            "child_aliquots": detail.child_aliquots,
            "linked_notebook_entries": detail.linked_notebook_entries,
        }
    except Exception as exc:
        _handle_err(exc)


@router.post("/samples/{sample_id}/move")
async def move_sample(
    sample_id: str,
    payload: SampleMoveRequest,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        sample = await _load_authorized_sample(db, sample_id, current_user.id, min_role="researcher")
        updated, txn = await SampleService.move_sample(db, sample, payload, user_id=current_user.id)
        return {"sample": updated, "transaction": txn}
    except Exception as exc:
        _handle_err(exc)


@router.post("/samples/{sample_id}/aliquot", status_code=status.HTTP_201_CREATED)
async def aliquot_sample(
    sample_id: str,
    payload: SampleAliquotRequest,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        parent = await _load_authorized_sample(db, sample_id, current_user.id, min_role="researcher")
        updated_parent, child = await SampleService.aliquot_sample(db, parent, payload, user_id=current_user.id)
        return {"parent": updated_parent, "aliquot": child}
    except Exception as exc:
        _handle_err(exc)


@router.post("/samples/{sample_id}/consume")
async def consume_sample(
    sample_id: str,
    payload: SampleConsumeRequest,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        sample = await _load_authorized_sample(db, sample_id, current_user.id, min_role="researcher")
        updated, txn = await SampleService.consume_sample(db, sample, payload, user_id=current_user.id)
        return {"sample": updated, "transaction": txn}
    except Exception as exc:
        _handle_err(exc)


@router.post("/samples/{sample_id}/reserve", response_model=SampleDetailDTO)
async def reserve_sample(
    sample_id: str,
    payload: SampleReserveRequest = SampleReserveRequest(),
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        sample = await _load_authorized_sample(db, sample_id, current_user.id, min_role="researcher")
        if sample.status != "available":
            raise RegistryConflictError(f"Only 'available' samples can be reserved (current: '{sample.status}').")
        return await SampleService.change_status(
            db, sample, "reserved", user_id=current_user.id, notes=payload.notes,
            related_notebook_entry_id=payload.related_notebook_entry_id,
        )
    except Exception as exc:
        _handle_err(exc)


@router.post("/samples/{sample_id}/release-reservation", response_model=SampleDetailDTO)
async def release_reservation(
    sample_id: str,
    payload: SampleReserveRequest = SampleReserveRequest(),
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        sample = await _load_authorized_sample(db, sample_id, current_user.id, min_role="researcher")
        if sample.status != "reserved":
            raise RegistryConflictError(f"Sample '{sample.sample_code}' is not reserved (current: '{sample.status}').")
        return await SampleService.change_status(
            db, sample, "available", user_id=current_user.id, notes=payload.notes,
            related_notebook_entry_id=payload.related_notebook_entry_id,
        )
    except Exception as exc:
        _handle_err(exc)


@router.post("/samples/{sample_id}/discard", response_model=SampleDetailDTO)
async def discard_sample(
    sample_id: str,
    payload: SampleReserveRequest = SampleReserveRequest(),
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        sample = await _load_authorized_sample(db, sample_id, current_user.id, min_role="researcher")
        return await SampleService.change_status(
            db, sample, "discarded", user_id=current_user.id, notes=payload.notes or "Sample discarded",
            related_notebook_entry_id=payload.related_notebook_entry_id,
        )
    except Exception as exc:
        _handle_err(exc)
