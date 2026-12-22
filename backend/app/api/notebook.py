from typing import List, Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user, require_project_access
from app.core.storage import AttachmentValidationError, get_storage_backend
from app.database import get_db
from app.models.db_models import UserRecord
from app.models.notebook import NotebookAttachmentRecord
from app.schemas.experiment_result import (
    ExperimentResultCreate,
    ExperimentResultDTO,
    ExperimentResultUpdate,
)
from app.schemas.notebook import (
    EntryStatus,
    EntryType,
    EntryVersionDetailDTO,
    EntryVersionSummaryDTO,
    NotebookAttachmentDTO,
    NotebookEntryCreate,
    NotebookEntryDetailDTO,
    NotebookEntryListResponse,
    NotebookEntryUpdate,
    NotebookLinkCreate,
    NotebookLinkDTO,
    NotebookStatusUpdate,
)
from app.services.experiment_result_service import ExperimentResultService
from app.services.notebook_revision_service import NotebookRevisionService
from app.services.notebook_service import NotebookService
from app.services.registry_service import RegistryConflictError, RegistryError, RegistryNotFoundError
from app.services.scientific_record_link_service import ScientificRecordLinkService

router = APIRouter(prefix="/notebook", tags=["Electronic Lab Notebook"])


def _handle_err(exc: Exception):
    if isinstance(exc, HTTPException):
        raise exc
    if isinstance(exc, RegistryNotFoundError):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    if isinstance(exc, RegistryConflictError):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    if isinstance(exc, (RegistryError, AttachmentValidationError)):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    raise exc


async def _load_authorized_entry(db: AsyncSession, entry_id: str, user_id: str, min_role: str = "viewer"):
    entry = await NotebookService.resolve_entry(db, entry_id)
    if not entry:
        raise RegistryNotFoundError(f"Notebook entry '{entry_id}' not found.")
    await require_project_access(db, user_id, entry.project_id, min_role=min_role)
    return entry


# ---------------------------------------------------------------------------
# Entries CRUD, Lifecycle, Versions & Restore
# ---------------------------------------------------------------------------

@router.get("/entries", response_model=NotebookEntryListResponse)
async def list_entries(
    project_id: Optional[str] = Query(None),
    q: Optional[str] = Query(None),
    entry_type: Optional[EntryType] = Query(None),
    status_filter: Optional[EntryStatus] = Query(None, alias="status"),
    author_id: Optional[str] = Query(None),
    linked_entity: Optional[str] = Query(None, description="Filter by Registry entity ID or code"),
    sort: str = Query("updated_desc", pattern="^(updated_desc|created_desc|created_asc|title_asc)$"),
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await NotebookService.list_entries(
            db,
            user_id=current_user.id,
            project_id=project_id,
            q=q,
            entry_type=entry_type,
            status=status_filter,
            author_id=author_id,
            linked_entity=linked_entity,
            sort=sort,
            limit=limit,
            offset=offset,
        )
    except Exception as exc:
        _handle_err(exc)


@router.post("/entries", response_model=NotebookEntryDetailDTO, status_code=status.HTTP_201_CREATED)
async def create_entry(
    payload: NotebookEntryCreate,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await NotebookService.create_entry(db, payload, user_id=current_user.id)
    except Exception as exc:
        _handle_err(exc)


@router.get("/entries/{entry_id}", response_model=NotebookEntryDetailDTO)
async def get_entry(
    entry_id: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        entry = await _load_authorized_entry(db, entry_id, current_user.id, min_role="viewer")
        return await NotebookService.hydrate_detail(db, entry)
    except Exception as exc:
        _handle_err(exc)


@router.put("/entries/{entry_id}", response_model=NotebookEntryDetailDTO)
async def update_entry(
    entry_id: str,
    payload: NotebookEntryUpdate,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        entry = await _load_authorized_entry(db, entry_id, current_user.id, min_role="researcher")
        return await NotebookService.update_entry(db, entry, payload, user_id=current_user.id)
    except Exception as exc:
        _handle_err(exc)


@router.patch("/entries/{entry_id}/status", response_model=NotebookEntryDetailDTO)
async def update_entry_status(
    entry_id: str,
    payload: NotebookStatusUpdate,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        entry = await _load_authorized_entry(db, entry_id, current_user.id, min_role="researcher")
        return await NotebookService.change_status(
            db, entry, payload.status, user_id=current_user.id, change_description=payload.change_description
        )
    except Exception as exc:
        _handle_err(exc)


@router.post("/entries/{entry_id}/complete", response_model=NotebookEntryDetailDTO)
async def complete_entry(
    entry_id: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        entry = await _load_authorized_entry(db, entry_id, current_user.id, min_role="researcher")
        if not entry.title.strip():
            raise RegistryError("Entry title is required before completion.")
        return await NotebookService.change_status(
            db, entry, "completed", user_id=current_user.id, change_description="Marked completed"
        )
    except Exception as exc:
        _handle_err(exc)


@router.post("/entries/{entry_id}/duplicate", response_model=NotebookEntryDetailDTO, status_code=status.HTTP_201_CREATED)
async def duplicate_entry(
    entry_id: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        entry = await _load_authorized_entry(db, entry_id, current_user.id, min_role="researcher")
        return await NotebookService.duplicate_entry(db, entry, user_id=current_user.id)
    except Exception as exc:
        _handle_err(exc)


@router.get("/entries/{entry_id}/versions", response_model=List[EntryVersionSummaryDTO])
async def list_entry_versions(
    entry_id: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        entry = await _load_authorized_entry(db, entry_id, current_user.id, min_role="viewer")
        return await NotebookRevisionService.list_versions(db, entry.id)
    except Exception as exc:
        _handle_err(exc)


@router.get("/entries/{entry_id}/versions/{version_number}", response_model=EntryVersionDetailDTO)
async def get_entry_version(
    entry_id: str,
    version_number: int,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        entry = await _load_authorized_entry(db, entry_id, current_user.id, min_role="viewer")
        return await NotebookRevisionService.get_version(db, entry.id, version_number)
    except Exception as exc:
        _handle_err(exc)


@router.post("/entries/{entry_id}/restore/{version_number}", response_model=NotebookEntryDetailDTO)
async def restore_entry_version(
    entry_id: str,
    version_number: int,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        entry = await _load_authorized_entry(db, entry_id, current_user.id, min_role="researcher")
        return await NotebookService.restore_version(db, entry, version_number, user_id=current_user.id)
    except Exception as exc:
        _handle_err(exc)


# ---------------------------------------------------------------------------
# Scientific Record Links (Registry entities, sequences, pinned revisions)
# ---------------------------------------------------------------------------

@router.post("/entries/{entry_id}/links", response_model=NotebookLinkDTO, status_code=status.HTTP_201_CREATED)
async def add_entry_link(
    entry_id: str,
    payload: NotebookLinkCreate,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        entry = await _load_authorized_entry(db, entry_id, current_user.id, min_role="researcher")
        return await ScientificRecordLinkService.create_link(db, entry, payload, user_id=current_user.id)
    except Exception as exc:
        _handle_err(exc)


@router.delete("/entries/{entry_id}/links/{link_id}")
async def delete_entry_link(
    entry_id: str,
    link_id: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        entry = await _load_authorized_entry(db, entry_id, current_user.id, min_role="researcher")
        return await ScientificRecordLinkService.delete_link(db, entry, link_id)
    except Exception as exc:
        _handle_err(exc)


# ---------------------------------------------------------------------------
# Structured Experiment Results
# ---------------------------------------------------------------------------

@router.get("/entries/{entry_id}/results", response_model=List[ExperimentResultDTO])
async def list_entry_results(
    entry_id: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        entry = await _load_authorized_entry(db, entry_id, current_user.id, min_role="viewer")
        return await ExperimentResultService.list_results(db, entry.id)
    except Exception as exc:
        _handle_err(exc)


@router.post("/entries/{entry_id}/results", response_model=ExperimentResultDTO, status_code=status.HTTP_201_CREATED)
async def create_entry_result(
    entry_id: str,
    payload: ExperimentResultCreate,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        entry = await _load_authorized_entry(db, entry_id, current_user.id, min_role="researcher")
        return await ExperimentResultService.create_result(db, entry, payload, user_id=current_user.id)
    except Exception as exc:
        _handle_err(exc)


@router.put("/results/{result_id}", response_model=ExperimentResultDTO)
async def update_result(
    result_id: str,
    payload: ExperimentResultUpdate,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        res_rec = await ExperimentResultService.get_result_or_404(db, result_id)
        entry = await _load_authorized_entry(db, res_rec.entry_id, current_user.id, min_role="researcher")
        return await ExperimentResultService.update_result(db, res_rec, entry, payload)
    except Exception as exc:
        _handle_err(exc)


@router.delete("/results/{result_id}")
async def delete_result(
    result_id: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        res_rec = await ExperimentResultService.get_result_or_404(db, result_id)
        entry = await _load_authorized_entry(db, res_rec.entry_id, current_user.id, min_role="researcher")
        return await ExperimentResultService.delete_result(db, res_rec, entry)
    except Exception as exc:
        _handle_err(exc)


# ---------------------------------------------------------------------------
# Secure File & Gel-Image Attachments
# ---------------------------------------------------------------------------

@router.post("/entries/{entry_id}/attachments", response_model=NotebookAttachmentDTO, status_code=status.HTTP_201_CREATED)
async def upload_attachment(
    entry_id: str,
    file: UploadFile = File(...),
    description: Optional[str] = Form(None),
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        entry = await _load_authorized_entry(db, entry_id, current_user.id, min_role="researcher")
        content = await file.read()
        return await NotebookService.add_attachment(
            db,
            entry=entry,
            filename=file.filename or "",
            content=content,
            user_id=current_user.id,
            description=description,
        )
    except Exception as exc:
        _handle_err(exc)


@router.get("/entries/{entry_id}/attachments/{attachment_id}/download")
async def download_attachment(
    entry_id: str,
    attachment_id: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        entry = await _load_authorized_entry(db, entry_id, current_user.id, min_role="viewer")
        att = await db.get(NotebookAttachmentRecord, attachment_id)
        if not att or att.entry_id != entry.id:
            raise RegistryNotFoundError(f"Attachment '{attachment_id}' not found on entry '{entry.entry_code}'.")
        storage = get_storage_backend()
        file_path = storage.resolve_path(att.stored_filename)
        if not file_path.exists():
            raise RegistryNotFoundError("Stored attachment file could not be found on disk.")
        return FileResponse(
            path=str(file_path),
            media_type=att.content_type,
            filename=att.original_filename,
        )
    except Exception as exc:
        _handle_err(exc)


@router.delete("/entries/{entry_id}/attachments/{attachment_id}")
async def delete_attachment(
    entry_id: str,
    attachment_id: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        entry = await _load_authorized_entry(db, entry_id, current_user.id, min_role="researcher")
        att = await db.get(NotebookAttachmentRecord, attachment_id)
        if not att or att.entry_id != entry.id:
            raise RegistryNotFoundError(f"Attachment '{attachment_id}' not found on entry '{entry.entry_code}'.")
        return await NotebookService.delete_attachment(db, entry, att)
    except Exception as exc:
        _handle_err(exc)
