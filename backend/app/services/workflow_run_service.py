"""Service layer for workflow run lifecycle, pinned template snapshots, progress, and DAG graph."""
import re
import uuid
from typing import Dict, List, Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import list_accessible_project_ids, require_project_access, utcnow
from app.models.db_models import ProjectRecord
from app.models.workflow import (
    WorkflowRunRecord,
    WorkflowTaskDependencyRecord,
    WorkflowTaskRecord,
    WorkflowTemplateVersionRecord,
)
from app.schemas.workflow import (
    WorkflowDefinition,
    WorkflowGraphDTO,
    WorkflowProgressDTO,
    WorkflowRunCreate,
    WorkflowRunDTO,
)
from app.services.registry_service import RegistryConflictError, RegistryError, RegistryNotFoundError
from app.services.workflow_dependency_service import recompute_run_readiness, validate_definition
from app.services.workflow_task_service import WorkflowTaskService
from app.services.workflow_template_service import WorkflowTemplateService


class WorkflowRunService:
    @staticmethod
    async def _next_run_code(db: AsyncSession) -> str:
        from app.core.code_lock import acquire_code_lock
        await acquire_code_lock(db, "WFR")
        existing = (await db.execute(select(WorkflowRunRecord.run_code))).scalars().all()
        rx = re.compile(r"^WFR-(\d+)$")
        max_n = 0
        for c in existing:
            m = rx.match(c or "")
            if m:
                max_n = max(max_n, int(m.group(1)))
        return f"WFR-{max_n + 1:05d}"

    @staticmethod
    async def _next_task_counter(db: AsyncSession) -> int:
        from app.core.code_lock import acquire_code_lock
        await acquire_code_lock(db, "TSK")
        existing = (await db.execute(select(WorkflowTaskRecord.task_code))).scalars().all()
        rx = re.compile(r"^TSK-(\d+)$")
        max_n = 0
        for c in existing:
            m = rx.match(c or "")
            if m:
                max_n = max(max_n, int(m.group(1)))
        return max_n

    @staticmethod
    async def resolve_run(db: AsyncSession, identifier: str) -> Optional[WorkflowRunRecord]:
        clean = identifier.strip()
        row = await db.get(WorkflowRunRecord, clean)
        if row:
            return row
        return (
            await db.execute(
                select(WorkflowRunRecord).where(
                    func.upper(WorkflowRunRecord.run_code) == clean.upper()
                )
            )
        ).scalar_one_or_none()

    @staticmethod
    async def compute_progress(db: AsyncSession, run: WorkflowRunRecord) -> WorkflowProgressDTO:
        tasks = (
            await db.execute(
                select(WorkflowTaskRecord).where(WorkflowTaskRecord.workflow_run_id == run.id)
            )
        ).scalars().all()
        total = len(tasks)
        required = sum(1 for t in tasks if t.required)
        completed = sum(1 for t in tasks if t.status == "completed")
        skipped = sum(1 for t in tasks if t.status == "skipped")
        failed = sum(1 for t in tasks if t.status == "failed")
        blocked = sum(1 for t in tasks if t.status == "blocked")
        ready = sum(1 for t in tasks if t.status == "ready")
        in_progress = sum(1 for t in tasks if t.status == "in_progress")
        done_required = sum(1 for t in tasks if t.required and t.status == "completed")
        pct = round((done_required / required) * 100.0, 1) if required > 0 else (100.0 if total == 0 else round(((completed + skipped) / total) * 100.0, 1))
        return WorkflowProgressDTO(
            run_id=run.id,
            run_code=run.run_code,
            status=run.status,
            total_tasks=total,
            required_tasks=required,
            completed_tasks=completed,
            skipped_tasks=skipped,
            failed_tasks=failed,
            blocked_tasks=blocked,
            ready_tasks=ready,
            in_progress_tasks=in_progress,
            progress_percent=pct,
        )

    @staticmethod
    async def to_dto(db: AsyncSession, run: WorkflowRunRecord) -> WorkflowRunDTO:
        return WorkflowRunDTO(
            id=run.id,
            run_code=run.run_code,
            workflow_template_id=run.workflow_template_id,
            workflow_template_version=run.workflow_template_version,
            definition_snapshot=run.definition_snapshot or {},
            organization_id=run.organization_id,
            project_id=run.project_id,
            name=run.name,
            description=run.description,
            status=run.status,
            started_by=run.started_by,
            started_at=run.started_at,
            completed_at=run.completed_at,
            cancelled_at=run.cancelled_at,
            cancel_reason=run.cancel_reason,
            run_metadata=run.run_metadata or {},
            progress=await WorkflowRunService.compute_progress(db, run),
            created_at=run.created_at,
            updated_at=run.updated_at,
        )

    @staticmethod
    async def list_runs(
        db: AsyncSession,
        user_id: str,
        project_id: Optional[str] = None,
        status: Optional[str] = None,
    ) -> List[WorkflowRunDTO]:
        if project_id:
            await require_project_access(db, user_id, project_id, min_role="viewer")
            filters = [WorkflowRunRecord.project_id == project_id]
        else:
            accessible = await list_accessible_project_ids(db, user_id)
            if not accessible:
                return []
            filters = [WorkflowRunRecord.project_id.in_(accessible)]
        if status:
            filters.append(WorkflowRunRecord.status == status)
        rows = (
            await db.execute(
                select(WorkflowRunRecord).where(*filters).order_by(WorkflowRunRecord.created_at.desc())
            )
        ).scalars().all()
        return [await WorkflowRunService.to_dto(db, r) for r in rows]

    @staticmethod
    async def create_run(db: AsyncSession, payload: WorkflowRunCreate, user_id: str) -> WorkflowRunDTO:
        await require_project_access(db, user_id, payload.project_id, min_role="researcher")
        proj = await db.get(ProjectRecord, payload.project_id)
        if not proj:
            raise RegistryNotFoundError(f"Project '{payload.project_id}' not found.")

        tpl = await WorkflowTemplateService.resolve_template(db, payload.workflow_template_id)
        if not tpl:
            raise RegistryNotFoundError(f"Workflow template '{payload.workflow_template_id}' not found.")
        if tpl.project_id and tpl.project_id != proj.id:
            await require_project_access(db, user_id, tpl.project_id, min_role="viewer")

        pinned_version = payload.template_version or tpl.version_number
        ver_snap = (
            await db.execute(
                select(WorkflowTemplateVersionRecord).where(
                    WorkflowTemplateVersionRecord.template_id == tpl.id,
                    WorkflowTemplateVersionRecord.version_number == pinned_version,
                )
            )
        ).scalar_one_or_none()
        definition_raw = dict((ver_snap.definition_snapshot if ver_snap else tpl.definition) or {})
        def_obj = WorkflowDefinition(**definition_raw)
        val = validate_definition(def_obj)
        if not val.valid:
            raise RegistryError(f"Template definition is invalid: {'; '.join(val.errors)}")

        now = utcnow()
        run = WorkflowRunRecord(
            id=f"wfr_{uuid.uuid4().hex[:12]}",
            run_code=await WorkflowRunService._next_run_code(db),
            workflow_template_id=tpl.id,
            workflow_template_version=pinned_version,
            definition_snapshot=definition_raw,
            organization_id=proj.organization_id or "default_org",
            project_id=proj.id,
            name=payload.name.strip(),
            description=payload.description,
            status="in_progress" if payload.auto_start else "ready",
            started_by=user_id,
            started_at=now if payload.auto_start else None,
            run_metadata=payload.run_metadata or {},
            created_at=now,
            updated_at=now,
        )
        db.add(run)
        await db.flush()

        # Instantiate tasks in topological order
        task_counter = await WorkflowRunService._next_task_counter(db)
        task_by_key: Dict[str, WorkflowTaskRecord] = {}
        tdef_by_key = {t.key: t for t in def_obj.tasks}
        for pos, key in enumerate(val.execution_order):
            td = tdef_by_key[key]
            task_counter += 1
            t_rec = WorkflowTaskRecord(
                id=f"tsk_{uuid.uuid4().hex[:12]}",
                task_code=f"TSK-{task_counter:05d}",
                task_key=td.key,
                workflow_run_id=run.id,
                name=td.name,
                description=td.description,
                task_type=td.type,
                position=pos,
                status="pending",
                required=td.required,
                input_schema=td.input_schema or {},
                output_schema=td.output_schema or {},
                created_at=now,
                updated_at=now,
            )
            db.add(t_rec)
            task_by_key[td.key] = t_rec
        await db.flush()

        # Create DAG dependency edges
        for td in def_obj.tasks:
            dep_task = task_by_key[td.key]
            for pred_key in set(td.dependencies):
                pred_task = task_by_key[pred_key]
                db.add(
                    WorkflowTaskDependencyRecord(
                        id=f"wfd_{uuid.uuid4().hex[:12]}",
                        workflow_run_id=run.id,
                        predecessor_task_id=pred_task.id,
                        dependent_task_id=dep_task.id,
                        created_at=now,
                    )
                )
        await db.flush()
        await recompute_run_readiness(db, run.id)
        await db.commit()
        await db.refresh(run)
        return await WorkflowRunService.to_dto(db, run)

    @staticmethod
    async def start_run(db: AsyncSession, run: WorkflowRunRecord) -> WorkflowRunDTO:
        if run.status not in ("draft", "ready", "paused"):
            raise RegistryConflictError(f"Cannot start run from status '{run.status}'.")
        run.status = "in_progress"
        run.started_at = run.started_at or utcnow()
        run.updated_at = utcnow()
        await recompute_run_readiness(db, run.id)
        await db.commit()
        return await WorkflowRunService.to_dto(db, run)

    @staticmethod
    async def pause_run(db: AsyncSession, run: WorkflowRunRecord) -> WorkflowRunDTO:
        if run.status != "in_progress":
            raise RegistryConflictError("Only 'in_progress' runs can be paused.")
        run.status = "paused"
        run.updated_at = utcnow()
        await db.commit()
        return await WorkflowRunService.to_dto(db, run)

    @staticmethod
    async def resume_run(db: AsyncSession, run: WorkflowRunRecord) -> WorkflowRunDTO:
        if run.status != "paused":
            raise RegistryConflictError("Only 'paused' runs can be resumed.")
        run.status = "in_progress"
        run.updated_at = utcnow()
        await db.commit()
        return await WorkflowRunService.to_dto(db, run)

    @staticmethod
    async def cancel_run(db: AsyncSession, run: WorkflowRunRecord, reason: str) -> WorkflowRunDTO:
        if run.status in ("completed", "cancelled"):
            raise RegistryConflictError(f"Cannot cancel a '{run.status}' run.")
        run.status = "cancelled"
        run.cancelled_at = utcnow()
        run.cancel_reason = reason
        run.updated_at = utcnow()
        await db.commit()
        return await WorkflowRunService.to_dto(db, run)

    @staticmethod
    async def complete_run(db: AsyncSession, run: WorkflowRunRecord) -> WorkflowRunDTO:
        if run.status in ("completed", "cancelled"):
            raise RegistryConflictError(f"Run is already '{run.status}'.")
        prog = await WorkflowRunService.compute_progress(db, run)
        if prog.completed_tasks < prog.required_tasks:
            tasks = (
                await db.execute(select(WorkflowTaskRecord).where(WorkflowTaskRecord.workflow_run_id == run.id))
            ).scalars().all()
            incomplete = [t.name for t in tasks if t.required and t.status != "completed"]
            raise RegistryConflictError(
                f"Cannot complete run: required task(s) remain incomplete: {', '.join(incomplete)}."
            )
        run.status = "completed"
        run.completed_at = utcnow()
        run.updated_at = utcnow()
        await db.commit()
        return await WorkflowRunService.to_dto(db, run)

    @staticmethod
    async def get_graph(db: AsyncSession, run: WorkflowRunRecord) -> WorkflowGraphDTO:
        tasks = (
            await db.execute(
                select(WorkflowTaskRecord)
                .where(WorkflowTaskRecord.workflow_run_id == run.id)
                .order_by(WorkflowTaskRecord.position.asc())
            )
        ).scalars().all()
        deps = (
            await db.execute(
                select(WorkflowTaskDependencyRecord).where(
                    WorkflowTaskDependencyRecord.workflow_run_id == run.id
                )
            )
        ).scalars().all()
        task_dtos = await WorkflowTaskService.hydrate_tasks(db, tasks)
        return WorkflowGraphDTO(
            run_id=run.id,
            run_code=run.run_code,
            nodes=[
                {
                    "id": t.id,
                    "task_code": t.task_code,
                    "task_key": t.task_key,
                    "name": t.name,
                    "task_type": t.task_type,
                    "status": t.status,
                    "required": t.required,
                    "position": t.position,
                    "assigned_to": t.assigned_to,
                }
                for t in task_dtos
            ],
            edges=[
                {
                    "id": d.id,
                    "source": d.predecessor_task_id,
                    "target": d.dependent_task_id,
                }
                for d in deps
            ],
        )
