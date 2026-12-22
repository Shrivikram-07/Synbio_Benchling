"""Service layer for workflow task lifecycle, optimistic concurrency, events, and scientific links."""
import uuid
from typing import Dict, List, Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import require_project_access, utcnow
from app.models.db_models import (
    RegistryEntityRecord,
    SequenceRecord,
    SequenceVersionRecord,
)
from app.models.notebook import NotebookEntryRecord
from app.models.protocol import ProtocolRecord
from app.models.sample import SampleRecord
from app.models.workflow import (
    WorkflowEntityLinkRecord,
    WorkflowRunRecord,
    WorkflowTaskDependencyRecord,
    WorkflowTaskEventRecord,
    WorkflowTaskRecord,
)
from app.schemas.workflow import (
    WorkflowLinkCreate,
    WorkflowLinkDTO,
    WorkflowTaskDTO,
    WorkflowTaskEventDTO,
)
from app.services.inventory_location_service import InventoryLocationService
from app.services.notebook_service import NotebookService
from app.services.protocol_service import ProtocolService
from app.services.registry_service import (
    RegistryConflictError,
    RegistryError,
    RegistryNotFoundError,
    RegistryService,
)
from app.services.sample_service import SampleService
from app.services.workflow_dependency_service import recompute_run_readiness


class WorkflowTaskService:
    @staticmethod
    async def resolve_task(db: AsyncSession, identifier: str) -> Optional[WorkflowTaskRecord]:
        clean = identifier.strip()
        row = await db.get(WorkflowTaskRecord, clean)
        if row:
            return row
        return (
            await db.execute(
                select(WorkflowTaskRecord).where(
                    func.upper(WorkflowTaskRecord.task_code) == clean.upper()
                )
            )
        ).scalar_one_or_none()

    @staticmethod
    async def record_event(
        db: AsyncSession,
        task: WorkflowTaskRecord,
        event_type: str,
        actor_id: str,
        from_status: Optional[str] = None,
        to_status: Optional[str] = None,
        notes: Optional[str] = None,
        payload: Optional[dict] = None,
    ) -> None:
        db.add(
            WorkflowTaskEventRecord(
                id=f"wfe_{uuid.uuid4().hex[:12]}",
                workflow_run_id=task.workflow_run_id,
                workflow_task_id=task.id,
                event_type=event_type,
                from_status=from_status,
                to_status=to_status,
                actor_id=actor_id,
                notes=notes,
                payload=payload or {},
                created_at=utcnow(),
            )
        )
        await db.flush()

    @staticmethod
    async def hydrate_links(db: AsyncSession, links: List[WorkflowEntityLinkRecord]) -> List[WorkflowLinkDTO]:
        if not links:
            return []
        ent_ids = {l.registry_entity_id for l in links if l.registry_entity_id}
        smp_ids = {l.sample_id for l in links if l.sample_id}
        nb_ids = {l.notebook_entry_id for l in links if l.notebook_entry_id}
        pr_ids = {l.protocol_id for l in links if l.protocol_id}

        ent_map = {r.id: r.registry_id for r in (await db.execute(select(RegistryEntityRecord).where(RegistryEntityRecord.id.in_(ent_ids)))).scalars().all()} if ent_ids else {}
        smp_map = {r.id: r.sample_code for r in (await db.execute(select(SampleRecord).where(SampleRecord.id.in_(smp_ids)))).scalars().all()} if smp_ids else {}
        nb_map = {r.id: r.entry_code for r in (await db.execute(select(NotebookEntryRecord).where(NotebookEntryRecord.id.in_(nb_ids)))).scalars().all()} if nb_ids else {}
        pr_map = {r.id: r.protocol_code for r in (await db.execute(select(ProtocolRecord).where(ProtocolRecord.id.in_(pr_ids)))).scalars().all()} if pr_ids else {}

        return [
            WorkflowLinkDTO(
                id=l.id,
                workflow_run_id=l.workflow_run_id,
                workflow_task_id=l.workflow_task_id,
                registry_entity_id=l.registry_entity_id,
                registry_code=ent_map.get(l.registry_entity_id),
                sequence_id=l.sequence_id,
                sequence_revision_id=l.sequence_revision_id,
                sequence_revision_number=l.sequence_revision_number,
                sample_id=l.sample_id,
                sample_code=smp_map.get(l.sample_id),
                notebook_entry_id=l.notebook_entry_id,
                entry_code=nb_map.get(l.notebook_entry_id),
                protocol_id=l.protocol_id,
                protocol_code=pr_map.get(l.protocol_id),
                protocol_version=l.protocol_version,
                relationship_type=l.relationship_type,
                notes=l.notes,
                created_by=l.created_by,
                created_at=l.created_at,
            )
            for l in links
        ]

    @staticmethod
    async def hydrate_tasks(db: AsyncSession, tasks: List[WorkflowTaskRecord]) -> List[WorkflowTaskDTO]:
        if not tasks:
            return []
        run_id = tasks[0].workflow_run_id
        task_ids = [t.id for t in tasks]
        all_tasks = (
            await db.execute(select(WorkflowTaskRecord.id, WorkflowTaskRecord.task_key).where(WorkflowTaskRecord.workflow_run_id == run_id))
        ).all()
        id_to_key = {tid: key for tid, key in all_tasks}

        deps = (
            await db.execute(
                select(WorkflowTaskDependencyRecord).where(WorkflowTaskDependencyRecord.dependent_task_id.in_(task_ids))
            )
        ).scalars().all()
        preds_map: Dict[str, List[str]] = {tid: [] for tid in task_ids}
        for d in deps:
            if d.predecessor_task_id in id_to_key:
                preds_map[d.dependent_task_id].append(id_to_key[d.predecessor_task_id])

        link_rows = (
            await db.execute(
                select(WorkflowEntityLinkRecord).where(WorkflowEntityLinkRecord.workflow_task_id.in_(task_ids))
            )
        ).scalars().all()
        hydrated_links = await WorkflowTaskService.hydrate_links(db, link_rows)
        links_map: Dict[str, List[WorkflowLinkDTO]] = {tid: [] for tid in task_ids}
        for l in hydrated_links:
            if l.workflow_task_id in links_map:
                links_map[l.workflow_task_id].append(l)

        return [
            WorkflowTaskDTO(
                id=t.id,
                task_code=t.task_code,
                task_key=t.task_key,
                workflow_run_id=t.workflow_run_id,
                name=t.name,
                description=t.description,
                task_type=t.task_type,
                position=t.position,
                status=t.status,
                assigned_to=t.assigned_to,
                required=t.required,
                input_schema=t.input_schema or {},
                input_data=t.input_data or {},
                output_schema=t.output_schema or {},
                output_data=t.output_data or {},
                completion_notes=t.completion_notes,
                failure_reason=t.failure_reason,
                lock_version=t.lock_version,
                predecessor_keys=sorted(preds_map.get(t.id, [])),
                links=links_map.get(t.id, []),
                started_at=t.started_at,
                completed_at=t.completed_at,
                due_at=t.due_at,
                created_at=t.created_at,
                updated_at=t.updated_at,
            )
            for t in tasks
        ]

    @staticmethod
    def _check_run_active(run: WorkflowRunRecord) -> None:
        if run.status in ("cancelled", "completed"):
            raise RegistryConflictError(f"Cannot modify tasks on a '{run.status}' workflow run.")
        if run.status == "paused":
            raise RegistryConflictError("Workflow run is paused. Resume it before modifying tasks.")

    @staticmethod
    def _check_lock(task: WorkflowTaskRecord, expected: Optional[int]) -> None:
        if expected is not None and task.lock_version != expected:
            raise RegistryConflictError(
                f"Concurrent update conflict on task '{task.task_code}': expected v{expected}, server is v{task.lock_version}."
            )

    @staticmethod
    async def assign_task(db: AsyncSession, task: WorkflowTaskRecord, assigned_to: Optional[str], actor_id: str) -> WorkflowTaskDTO:
        task.assigned_to = assigned_to
        task.lock_version += 1
        task.updated_at = utcnow()
        await WorkflowTaskService.record_event(
            db, task, "assigned", actor_id, task.status, task.status, notes=f"Assigned to {assigned_to or 'unassigned'}"
        )
        await db.commit()
        await db.refresh(task)
        return (await WorkflowTaskService.hydrate_tasks(db, [task]))[0]

    @staticmethod
    async def start_task(
        db: AsyncSession,
        run: WorkflowRunRecord,
        task: WorkflowTaskRecord,
        actor_id: str,
        expected_lock_version: Optional[int] = None,
        input_data: Optional[dict] = None,
        notes: Optional[str] = None,
    ) -> WorkflowTaskDTO:
        WorkflowTaskService._check_run_active(run)
        WorkflowTaskService._check_lock(task, expected_lock_version)
        if task.status != "ready":
            raise RegistryConflictError(
                f"Only 'ready' tasks can be started (current status: '{task.status}')."
            )
        old = task.status
        task.status = "in_progress"
        task.started_at = task.started_at or utcnow()
        if input_data is not None:
            task.input_data = input_data
        task.lock_version += 1
        task.updated_at = utcnow()
        if run.status in ("draft", "ready"):
            run.status = "in_progress"
            run.started_at = run.started_at or utcnow()
        await WorkflowTaskService.record_event(db, task, "started", actor_id, old, "in_progress", notes=notes)
        await db.commit()
        await db.refresh(task)
        return (await WorkflowTaskService.hydrate_tasks(db, [task]))[0]

    @staticmethod
    async def complete_task(
        db: AsyncSession,
        run: WorkflowRunRecord,
        task: WorkflowTaskRecord,
        actor_id: str,
        expected_lock_version: Optional[int] = None,
        output_data: Optional[dict] = None,
        completion_notes: Optional[str] = None,
    ) -> WorkflowTaskDTO:
        WorkflowTaskService._check_run_active(run)
        WorkflowTaskService._check_lock(task, expected_lock_version)
        if task.status not in ("ready", "in_progress"):
            raise RegistryConflictError(
                f"Cannot complete task '{task.task_code}' from status '{task.status}'."
            )
        old = task.status
        task.status = "completed"
        task.started_at = task.started_at or utcnow()
        task.completed_at = utcnow()
        if output_data is not None:
            task.output_data = output_data
        if completion_notes is not None:
            task.completion_notes = completion_notes
        task.lock_version += 1
        task.updated_at = utcnow()
        if run.status in ("draft", "ready"):
            run.status = "in_progress"
            run.started_at = run.started_at or utcnow()

        await WorkflowTaskService.record_event(
            db, task, "completed", actor_id, old, "completed", notes=completion_notes, payload=output_data
        )
        await recompute_run_readiness(db, run.id)
        await db.commit()
        await db.refresh(task)
        return (await WorkflowTaskService.hydrate_tasks(db, [task]))[0]

    @staticmethod
    async def skip_task(db: AsyncSession, run: WorkflowRunRecord, task: WorkflowTaskRecord, actor_id: str, notes: Optional[str] = None) -> WorkflowTaskDTO:
        WorkflowTaskService._check_run_active(run)
        if task.required:
            raise RegistryConflictError(f"Task '{task.task_code}' is required and cannot be skipped.")
        if task.status in ("completed", "skipped"):
            raise RegistryConflictError(f"Task '{task.task_code}' is already '{task.status}'.")
        old = task.status
        task.status = "skipped"
        task.completed_at = utcnow()
        task.completion_notes = notes or "Optional task skipped"
        task.lock_version += 1
        task.updated_at = utcnow()
        await WorkflowTaskService.record_event(db, task, "skipped", actor_id, old, "skipped", notes=task.completion_notes)
        await recompute_run_readiness(db, run.id)
        await db.commit()
        await db.refresh(task)
        return (await WorkflowTaskService.hydrate_tasks(db, [task]))[0]

    @staticmethod
    async def fail_task(db: AsyncSession, run: WorkflowRunRecord, task: WorkflowTaskRecord, actor_id: str, reason: str) -> WorkflowTaskDTO:
        WorkflowTaskService._check_run_active(run)
        if task.status in ("completed", "skipped"):
            raise RegistryConflictError(f"Cannot fail an already '{task.status}' task.")
        old = task.status
        task.status = "failed"
        task.failure_reason = reason
        task.lock_version += 1
        task.updated_at = utcnow()
        await WorkflowTaskService.record_event(db, task, "failed", actor_id, old, "failed", notes=reason)
        await recompute_run_readiness(db, run.id)
        if task.required:
            run.status = "failed"
            run.updated_at = utcnow()
        await db.commit()
        await db.refresh(task)
        return (await WorkflowTaskService.hydrate_tasks(db, [task]))[0]

    @staticmethod
    async def retry_task(db: AsyncSession, run: WorkflowRunRecord, task: WorkflowTaskRecord, actor_id: str, notes: Optional[str] = None) -> WorkflowTaskDTO:
        if run.status in ("cancelled", "completed"):
            raise RegistryConflictError(f"Cannot retry tasks on a '{run.status}' run.")
        if task.status != "failed":
            raise RegistryConflictError("Only failed tasks can be retried.")
        old = task.status
        task.status = "pending"
        task.failure_reason = None
        task.lock_version += 1
        task.updated_at = utcnow()
        if run.status == "failed":
            run.status = "in_progress"
            run.updated_at = utcnow()
        await WorkflowTaskService.record_event(db, task, "retried", actor_id, old, "pending", notes=notes or "Task reset for retry")
        await recompute_run_readiness(db, run.id)
        await db.commit()
        await db.refresh(task)
        return (await WorkflowTaskService.hydrate_tasks(db, [task]))[0]

    @staticmethod
    async def add_link(
        db: AsyncSession,
        run: WorkflowRunRecord,
        task: WorkflowTaskRecord,
        payload: WorkflowLinkCreate,
        actor_id: str,
    ) -> WorkflowLinkDTO:
        if not any([
            payload.registry_entity_id,
            payload.sequence_id,
            payload.sample_id,
            payload.notebook_entry_id,
            payload.protocol_id,
        ]):
            raise RegistryError("At least one scientific record target must be provided.")

        ent_id = None
        seq_id = payload.sequence_id
        seq_rev_id = None
        seq_rev_num = None
        smp_id = None
        nb_id = None
        pr_id = None
        pr_ver = payload.protocol_version

        if payload.registry_entity_id:
            ent = await RegistryService.resolve_entity(db, payload.registry_entity_id)
            if not ent:
                raise RegistryNotFoundError(f"Registry entity '{payload.registry_entity_id}' not found.")
            if ent.project_id:
                await require_project_access(db, actor_id, ent.project_id, min_role="viewer")
            ent_id = ent.id
            seq_id = seq_id or ent.sequence_id

        if payload.sample_id:
            smp = await SampleService.resolve_sample(db, payload.sample_id)
            if not smp:
                raise RegistryNotFoundError(f"Sample '{payload.sample_id}' not found.")
            if smp.project_id != run.project_id:
                raise RegistryError("Linked sample must belong to the same project.")
            smp_id = smp.id
            seq_id = seq_id or smp.sequence_id
            if not seq_rev_id and smp.sequence_revision_id and smp.sequence_id == seq_id:
                seq_rev_id = smp.sequence_revision_id
                seq_rev_num = smp.sequence_revision_number

        if seq_id:
            seq = await db.get(SequenceRecord, seq_id)
            if not seq:
                raise RegistryNotFoundError(f"Sequence '{seq_id}' not found.")
            await require_project_access(db, actor_id, seq.project_id or "default_project", min_role="viewer")
            if payload.sequence_revision_number is not None:
                ver = (
                    await db.execute(
                        select(SequenceVersionRecord).where(
                            SequenceVersionRecord.sequence_id == seq.id,
                            SequenceVersionRecord.version_number == payload.sequence_revision_number,
                        )
                    )
                ).scalar_one_or_none()
                if not ver:
                    raise RegistryNotFoundError(f"Sequence '{seq.id}' has no revision v{payload.sequence_revision_number}.")
                seq_rev_id = ver.id
                seq_rev_num = ver.version_number
            elif not seq_rev_id:
                latest = (
                    await db.execute(
                        select(SequenceVersionRecord)
                        .where(SequenceVersionRecord.sequence_id == seq.id)
                        .order_by(SequenceVersionRecord.version_number.desc())
                        .limit(1)
                    )
                ).scalar_one_or_none()
                if latest:
                    seq_rev_id = latest.id
                    seq_rev_num = latest.version_number

        if payload.notebook_entry_id:
            nb = await NotebookService.resolve_entry(db, payload.notebook_entry_id)
            if not nb:
                raise RegistryNotFoundError(f"Notebook entry '{payload.notebook_entry_id}' not found.")
            if nb.project_id != run.project_id:
                raise RegistryError("Linked notebook entry must belong to the same project.")
            nb_id = nb.id

        if payload.protocol_id:
            pr = await ProtocolService.resolve_protocol(db, payload.protocol_id)
            if not pr:
                raise RegistryNotFoundError(f"Protocol '{payload.protocol_id}' not found.")
            if pr.project_id:
                await require_project_access(db, actor_id, pr.project_id, min_role="viewer")
            pr_id = pr.id
            pr_ver = pr_ver or pr.version_number

        rec = WorkflowEntityLinkRecord(
            id=f"wfl_{uuid.uuid4().hex[:12]}",
            workflow_run_id=run.id,
            workflow_task_id=task.id,
            registry_entity_id=ent_id,
            sequence_id=seq_id,
            sequence_revision_id=seq_rev_id,
            sequence_revision_number=seq_rev_num,
            sample_id=smp_id,
            notebook_entry_id=nb_id,
            protocol_id=pr_id,
            protocol_version=pr_ver,
            relationship_type=payload.relationship_type,
            notes=payload.notes,
            created_by=actor_id,
            created_at=utcnow(),
        )
        db.add(rec)
        await db.commit()
        await db.refresh(rec)
        return (await WorkflowTaskService.hydrate_links(db, [rec]))[0]

    @staticmethod
    async def list_events(db: AsyncSession, task_id: str) -> List[WorkflowTaskEventDTO]:
        rows = (
            await db.execute(
                select(WorkflowTaskEventRecord)
                .where(WorkflowTaskEventRecord.workflow_task_id == task_id)
                .order_by(WorkflowTaskEventRecord.created_at.desc())
            )
        ).scalars().all()
        return [
            WorkflowTaskEventDTO(
                id=r.id,
                workflow_run_id=r.workflow_run_id,
                workflow_task_id=r.workflow_task_id,
                event_type=r.event_type,
                from_status=r.from_status,
                to_status=r.to_status,
                actor_id=r.actor_id,
                notes=r.notes,
                payload=r.payload or {},
                created_at=r.created_at,
            )
            for r in rows
        ]
