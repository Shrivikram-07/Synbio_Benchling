from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user, require_project_access
from app.database import get_db
from app.models.db_models import UserRecord
from app.models.workflow import WorkflowRunRecord, WorkflowTaskRecord
from app.schemas.workflow import (
    DefinitionValidationResponse,
    ExecuteAssemblyRequest,
    ExecutePcrRequest,
    ExecutePrimerDesignRequest,
    ExecuteRestrictionAnalysisRequest,
    RunStatus,
    TaskAssignRequest,
    TaskCompleteRequest,
    TaskFailRequest,
    TaskRetryRequest,
    TaskSkipRequest,
    TaskStartRequest,
    TemplateStatus,
    WorkflowCancelRequest,
    WorkflowDefinition,
    WorkflowGraphDTO,
    WorkflowLinkCreate,
    WorkflowLinkDTO,
    WorkflowProgressDTO,
    WorkflowRunCreate,
    WorkflowRunDTO,
    WorkflowTaskDTO,
    WorkflowTaskEventDTO,
    WorkflowTemplateCreate,
    WorkflowTemplateDTO,
    WorkflowTemplateUpdate,
    WorkflowTemplateVersionDTO,
)
from app.services.registry_service import RegistryConflictError, RegistryError, RegistryNotFoundError
from app.services.workflow_dependency_service import validate_definition
from app.services.workflow_execution_service import WorkflowExecutionService
from app.services.workflow_run_service import WorkflowRunService
from app.services.workflow_task_service import WorkflowTaskService
from app.services.workflow_template_service import WorkflowTemplateService

router = APIRouter(prefix="/workflows", tags=["Research Workflow Engine"])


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


async def _load_run(db: AsyncSession, run_id: str, user_id: str, min_role: str = "viewer") -> WorkflowRunRecord:
    run = await WorkflowRunService.resolve_run(db, run_id)
    if not run:
        raise RegistryNotFoundError(f"Workflow run '{run_id}' not found.")
    await require_project_access(db, user_id, run.project_id, min_role=min_role)
    return run


async def _load_task_and_run(db: AsyncSession, task_id: str, user_id: str, min_role: str = "viewer"):
    task = await WorkflowTaskService.resolve_task(db, task_id)
    if not task:
        raise RegistryNotFoundError(f"Workflow task '{task_id}' not found.")
    run = await db.get(WorkflowRunRecord, task.workflow_run_id)
    if not run:
        raise RegistryNotFoundError("Parent workflow run not found.")
    await require_project_access(db, user_id, run.project_id, min_role=min_role)
    return run, task


# ---------------------------------------------------------------------------
# Templates
# ---------------------------------------------------------------------------

@router.post("/templates/validate", response_model=DefinitionValidationResponse)
async def validate_workflow_definition(
    definition: WorkflowDefinition,
    current_user: UserRecord = Depends(get_current_user),
):
    return validate_definition(definition)


@router.get("/templates", response_model=List[WorkflowTemplateDTO])
async def list_templates(
    project_id: Optional[str] = Query(None),
    status_filter: Optional[TemplateStatus] = Query(None, alias="status"),
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await WorkflowTemplateService.list_templates(
            db, user_id=current_user.id, project_id=project_id, status=status_filter
        )
    except Exception as exc:
        _handle_err(exc)


@router.post("/templates", response_model=WorkflowTemplateDTO, status_code=status.HTTP_201_CREATED)
async def create_template(
    payload: WorkflowTemplateCreate,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await WorkflowTemplateService.create_template(db, payload, user_id=current_user.id)
    except Exception as exc:
        _handle_err(exc)


@router.get("/templates/{template_id}", response_model=WorkflowTemplateDTO)
async def get_template(
    template_id: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        rec = await WorkflowTemplateService.resolve_template(db, template_id)
        if not rec:
            raise RegistryNotFoundError(f"Workflow template '{template_id}' not found.")
        if rec.project_id:
            await require_project_access(db, current_user.id, rec.project_id, min_role="viewer")
        return WorkflowTemplateService.to_dto(rec)
    except Exception as exc:
        _handle_err(exc)


@router.put("/templates/{template_id}", response_model=WorkflowTemplateDTO)
async def update_template(
    template_id: str,
    payload: WorkflowTemplateUpdate,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await WorkflowTemplateService.update_template(db, template_id, payload, user_id=current_user.id)
    except Exception as exc:
        _handle_err(exc)


@router.post("/templates/{template_id}/duplicate", response_model=WorkflowTemplateDTO, status_code=status.HTTP_201_CREATED)
async def duplicate_template(
    template_id: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await WorkflowTemplateService.duplicate_template(db, template_id, user_id=current_user.id)
    except Exception as exc:
        _handle_err(exc)


@router.post("/templates/{template_id}/archive", response_model=WorkflowTemplateDTO)
async def archive_template(
    template_id: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await WorkflowTemplateService.archive_template(db, template_id, user_id=current_user.id)
    except Exception as exc:
        _handle_err(exc)


@router.get("/templates/{template_id}/versions", response_model=List[WorkflowTemplateVersionDTO])
async def list_template_versions(
    template_id: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await WorkflowTemplateService.list_versions(db, template_id, user_id=current_user.id)
    except Exception as exc:
        _handle_err(exc)


# ---------------------------------------------------------------------------
# Runs
# ---------------------------------------------------------------------------

@router.get("/runs", response_model=List[WorkflowRunDTO])
async def list_runs(
    project_id: Optional[str] = Query(None),
    status_filter: Optional[RunStatus] = Query(None, alias="status"),
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await WorkflowRunService.list_runs(
            db, user_id=current_user.id, project_id=project_id, status=status_filter
        )
    except Exception as exc:
        _handle_err(exc)


@router.post("/runs", response_model=WorkflowRunDTO, status_code=status.HTTP_201_CREATED)
async def create_run(
    payload: WorkflowRunCreate,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await WorkflowRunService.create_run(db, payload, user_id=current_user.id)
    except Exception as exc:
        _handle_err(exc)


@router.get("/runs/{run_id}", response_model=WorkflowRunDTO)
async def get_run(
    run_id: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        run = await _load_run(db, run_id, current_user.id, min_role="viewer")
        return await WorkflowRunService.to_dto(db, run)
    except Exception as exc:
        _handle_err(exc)


@router.post("/runs/{run_id}/start", response_model=WorkflowRunDTO)
async def start_run(
    run_id: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        run = await _load_run(db, run_id, current_user.id, min_role="researcher")
        return await WorkflowRunService.start_run(db, run)
    except Exception as exc:
        _handle_err(exc)


@router.post("/runs/{run_id}/pause", response_model=WorkflowRunDTO)
async def pause_run(
    run_id: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        run = await _load_run(db, run_id, current_user.id, min_role="researcher")
        return await WorkflowRunService.pause_run(db, run)
    except Exception as exc:
        _handle_err(exc)


@router.post("/runs/{run_id}/resume", response_model=WorkflowRunDTO)
async def resume_run(
    run_id: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        run = await _load_run(db, run_id, current_user.id, min_role="researcher")
        return await WorkflowRunService.resume_run(db, run)
    except Exception as exc:
        _handle_err(exc)


@router.post("/runs/{run_id}/cancel", response_model=WorkflowRunDTO)
async def cancel_run(
    run_id: str,
    payload: WorkflowCancelRequest,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        run = await _load_run(db, run_id, current_user.id, min_role="researcher")
        return await WorkflowRunService.cancel_run(db, run, payload.reason)
    except Exception as exc:
        _handle_err(exc)


@router.post("/runs/{run_id}/complete", response_model=WorkflowRunDTO)
async def complete_run(
    run_id: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        run = await _load_run(db, run_id, current_user.id, min_role="researcher")
        return await WorkflowRunService.complete_run(db, run)
    except Exception as exc:
        _handle_err(exc)


@router.get("/runs/{run_id}/progress", response_model=WorkflowProgressDTO)
async def get_run_progress(
    run_id: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        run = await _load_run(db, run_id, current_user.id, min_role="viewer")
        return await WorkflowRunService.compute_progress(db, run)
    except Exception as exc:
        _handle_err(exc)


@router.get("/runs/{run_id}/graph", response_model=WorkflowGraphDTO)
async def get_run_graph(
    run_id: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        run = await _load_run(db, run_id, current_user.id, min_role="viewer")
        return await WorkflowRunService.get_graph(db, run)
    except Exception as exc:
        _handle_err(exc)


@router.get("/runs/{run_id}/tasks", response_model=List[WorkflowTaskDTO])
async def list_run_tasks(
    run_id: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        run = await _load_run(db, run_id, current_user.id, min_role="viewer")
        rows = (
            await db.execute(
                select(WorkflowTaskRecord)
                .where(WorkflowTaskRecord.workflow_run_id == run.id)
                .order_by(WorkflowTaskRecord.position.asc())
            )
        ).scalars().all()
        return await WorkflowTaskService.hydrate_tasks(db, rows)
    except Exception as exc:
        _handle_err(exc)


# ---------------------------------------------------------------------------
# Tasks
# ---------------------------------------------------------------------------

@router.get("/tasks/{task_id}", response_model=WorkflowTaskDTO)
async def get_task(
    task_id: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        _, task = await _load_task_and_run(db, task_id, current_user.id, min_role="viewer")
        return (await WorkflowTaskService.hydrate_tasks(db, [task]))[0]
    except Exception as exc:
        _handle_err(exc)


@router.post("/tasks/{task_id}/assign", response_model=WorkflowTaskDTO)
async def assign_task(
    task_id: str,
    payload: TaskAssignRequest,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        _, task = await _load_task_and_run(db, task_id, current_user.id, min_role="editor")
        return await WorkflowTaskService.assign_task(db, task, payload.assigned_to, actor_id=current_user.id)
    except Exception as exc:
        _handle_err(exc)


@router.post("/tasks/{task_id}/start", response_model=WorkflowTaskDTO)
async def start_task(
    task_id: str,
    payload: TaskStartRequest = TaskStartRequest(),
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        run, task = await _load_task_and_run(db, task_id, current_user.id, min_role="researcher")
        return await WorkflowTaskService.start_task(
            db, run, task, current_user.id, payload.expected_lock_version, payload.input_data, payload.notes
        )
    except Exception as exc:
        _handle_err(exc)


@router.post("/tasks/{task_id}/complete", response_model=WorkflowTaskDTO)
async def complete_task(
    task_id: str,
    payload: TaskCompleteRequest = TaskCompleteRequest(),
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        run, task = await _load_task_and_run(db, task_id, current_user.id, min_role="researcher")
        return await WorkflowTaskService.complete_task(
            db, run, task, current_user.id, payload.expected_lock_version, payload.output_data, payload.completion_notes
        )
    except Exception as exc:
        _handle_err(exc)


@router.post("/tasks/{task_id}/skip", response_model=WorkflowTaskDTO)
async def skip_task(
    task_id: str,
    payload: TaskSkipRequest = TaskSkipRequest(),
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        run, task = await _load_task_and_run(db, task_id, current_user.id, min_role="researcher")
        return await WorkflowTaskService.skip_task(db, run, task, current_user.id, payload.notes)
    except Exception as exc:
        _handle_err(exc)


@router.post("/tasks/{task_id}/fail", response_model=WorkflowTaskDTO)
async def fail_task(
    task_id: str,
    payload: TaskFailRequest,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        run, task = await _load_task_and_run(db, task_id, current_user.id, min_role="researcher")
        return await WorkflowTaskService.fail_task(db, run, task, current_user.id, payload.reason)
    except Exception as exc:
        _handle_err(exc)


@router.post("/tasks/{task_id}/retry", response_model=WorkflowTaskDTO)
async def retry_task(
    task_id: str,
    payload: TaskRetryRequest = TaskRetryRequest(),
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        run, task = await _load_task_and_run(db, task_id, current_user.id, min_role="researcher")
        return await WorkflowTaskService.retry_task(db, run, task, current_user.id, payload.notes)
    except Exception as exc:
        _handle_err(exc)


@router.post("/tasks/{task_id}/links", response_model=WorkflowLinkDTO, status_code=status.HTTP_201_CREATED)
async def add_task_link(
    task_id: str,
    payload: WorkflowLinkCreate,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        run, task = await _load_task_and_run(db, task_id, current_user.id, min_role="researcher")
        return await WorkflowTaskService.add_link(db, run, task, payload, actor_id=current_user.id)
    except Exception as exc:
        _handle_err(exc)


@router.get("/tasks/{task_id}/history", response_model=List[WorkflowTaskEventDTO])
async def get_task_history(
    task_id: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        _, task = await _load_task_and_run(db, task_id, current_user.id, min_role="viewer")
        return await WorkflowTaskService.list_events(db, task.id)
    except Exception as exc:
        _handle_err(exc)


# ---------------------------------------------------------------------------
# Scientific Module Executions (delegate directly to existing engines)
# ---------------------------------------------------------------------------

@router.post("/tasks/{task_id}/execute/primer-design")
async def execute_primer_design(
    task_id: str,
    payload: ExecutePrimerDesignRequest,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        run, task = await _load_task_and_run(db, task_id, current_user.id, min_role="researcher")
        return await WorkflowExecutionService.execute_primer_design(db, run, task, payload, actor_id=current_user.id)
    except Exception as exc:
        _handle_err(exc)


@router.post("/tasks/{task_id}/execute/restriction-analysis")
async def execute_restriction_analysis(
    task_id: str,
    payload: ExecuteRestrictionAnalysisRequest,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        run, task = await _load_task_and_run(db, task_id, current_user.id, min_role="researcher")
        return await WorkflowExecutionService.execute_restriction_analysis(db, run, task, payload, actor_id=current_user.id)
    except Exception as exc:
        _handle_err(exc)


@router.post("/tasks/{task_id}/execute/pcr")
async def execute_pcr(
    task_id: str,
    payload: ExecutePcrRequest,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        run, task = await _load_task_and_run(db, task_id, current_user.id, min_role="researcher")
        return await WorkflowExecutionService.execute_pcr(db, run, task, payload, actor_id=current_user.id)
    except Exception as exc:
        _handle_err(exc)


@router.post("/tasks/{task_id}/execute/assembly")
async def execute_assembly(
    task_id: str,
    payload: ExecuteAssemblyRequest,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        run, task = await _load_task_and_run(db, task_id, current_user.id, min_role="researcher")
        return await WorkflowExecutionService.execute_assembly(db, run, task, payload, actor_id=current_user.id)
    except Exception as exc:
        _handle_err(exc)
