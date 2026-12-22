"""
Scientific Insights, Analytics, Unified Search & Provenance Explorer service.

All queries strictly enforce organization and project membership via the caller's
accessible project IDs. No data is fabricated and no edges are inferred.
"""
import datetime
from collections import Counter, defaultdict
from typing import Dict, List, Optional, Sequence, Set, Tuple

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import list_accessible_project_ids, require_project_access
from app.models.db_models import (
    EntityRelationshipRecord,
    ProjectRecord,
    RegistryEntityRecord,
    SequenceRecord,
    SequenceVersionRecord,
)
from app.models.experiment_result import ExperimentResultRecord
from app.models.inventory_location import InventoryLocationRecord
from app.models.notebook import NotebookEntityLinkRecord, NotebookEntryRecord
from app.models.protocol import ProtocolRecord, ProtocolVersionRecord
from app.models.sample import SampleRecord
from app.models.workflow import (
    WorkflowEntityLinkRecord,
    WorkflowRunRecord,
    WorkflowTaskRecord,
    WorkflowTemplateRecord,
)
from app.schemas.insights import (
    ActiveProjectSummaryDTO,
    ActivityItemDTO,
    DailyActivityPointDTO,
    InsightsAnalyticsDTO,
    InsightsDashboardDTO,
    ProvenanceEdgeDTO,
    ProvenanceGraphDTO,
    ProvenanceNodeDTO,
    RecentRevisionDTO,
    SearchResultItemDTO,
    UnifiedSearchResponseDTO,
)


def _iso(dt: Optional[datetime.datetime]) -> Optional[str]:
    return dt.isoformat() if dt else None


async def _resolve_scope(
    db: AsyncSession,
    user_id: str,
    project_id: Optional[str],
) -> List[str]:
    if project_id:
        await require_project_access(db, user_id, project_id, min_role="viewer")
        return [project_id]
    return await list_accessible_project_ids(db, user_id)


async def _accessible_org_ids(db: AsyncSession, project_ids: Sequence[str]) -> Set[str]:
    if not project_ids:
        return set()
    rows = (
        await db.execute(
            select(ProjectRecord.organization_id).where(
                ProjectRecord.id.in_(list(project_ids)),
                ProjectRecord.organization_id.is_not(None),
            )
        )
    ).scalars().all()
    return set(rows)


async def get_dashboard(
    db: AsyncSession,
    user_id: str,
    project_id: Optional[str] = None,
) -> InsightsDashboardDTO:
    scope = await _resolve_scope(db, user_id, project_id)
    if not scope:
        return InsightsDashboardDTO(
            project_id=project_id,
            accessible_project_count=0,
            total_registry_entities=0,
            total_sequences=0,
            total_sequence_revisions=0,
            total_protocols=0,
            total_notebook_entries=0,
            total_samples=0,
            total_inventory_locations=0,
            total_workflow_templates=0,
            total_workflow_runs=0,
            workflow_runs_by_status={},
            recent_activity=[],
        )

    org_ids = await _accessible_org_ids(db, scope)

    total_registry = (
        await db.execute(
            select(func.count(RegistryEntityRecord.id)).where(RegistryEntityRecord.project_id.in_(scope))
        )
    ).scalar_one()
    total_sequences = (
        await db.execute(
            select(func.count(SequenceRecord.id)).where(SequenceRecord.project_id.in_(scope))
        )
    ).scalar_one()
    total_seq_revs = (
        await db.execute(
            select(func.count(SequenceVersionRecord.id))
            .join(SequenceRecord, SequenceVersionRecord.sequence_id == SequenceRecord.id)
            .where(SequenceRecord.project_id.in_(scope))
        )
    ).scalar_one()

    proto_cond = ProtocolRecord.project_id.in_(scope)
    if not project_id:
        global_proto_cond = ProtocolRecord.project_id.is_(None) & (
            ProtocolRecord.organization_id.is_(None)
            if not org_ids
            else or_(ProtocolRecord.organization_id.is_(None), ProtocolRecord.organization_id.in_(list(org_ids)))
        )
        proto_cond = or_(proto_cond, global_proto_cond)
    total_protocols = (await db.execute(select(func.count(ProtocolRecord.id)).where(proto_cond))).scalar_one()

    total_entries = (
        await db.execute(
            select(func.count(NotebookEntryRecord.id)).where(NotebookEntryRecord.project_id.in_(scope))
        )
    ).scalar_one()
    total_samples = (
        await db.execute(select(func.count(SampleRecord.id)).where(SampleRecord.project_id.in_(scope)))
    ).scalar_one()
    total_locations = (
        await db.execute(
            select(func.count(InventoryLocationRecord.id)).where(InventoryLocationRecord.project_id.in_(scope))
        )
    ).scalar_one()

    wf_tpl_cond = WorkflowTemplateRecord.project_id.in_(scope)
    if not project_id:
        global_wf_cond = WorkflowTemplateRecord.project_id.is_(None) & (
            WorkflowTemplateRecord.organization_id.is_(None)
            if not org_ids
            else or_(
                WorkflowTemplateRecord.organization_id.is_(None),
                WorkflowTemplateRecord.organization_id.in_(list(org_ids)),
            )
        )
        wf_tpl_cond = or_(wf_tpl_cond, global_wf_cond)
    total_wf_templates = (
        await db.execute(select(func.count(WorkflowTemplateRecord.id)).where(wf_tpl_cond))
    ).scalar_one()

    wf_status_rows = (
        await db.execute(
            select(WorkflowRunRecord.status, func.count(WorkflowRunRecord.id))
            .where(WorkflowRunRecord.project_id.in_(scope))
            .group_by(WorkflowRunRecord.status)
        )
    ).all()
    wf_by_status = {str(st): int(cnt) for st, cnt in wf_status_rows}
    total_wf_runs = sum(wf_by_status.values())

    # Recent activity across modules (actual timestamps only)
    activity: List[Tuple[datetime.datetime, ActivityItemDTO]] = []

    reg_rows = (
        await db.execute(
            select(RegistryEntityRecord)
            .where(RegistryEntityRecord.project_id.in_(scope))
            .order_by(RegistryEntityRecord.updated_at.desc())
            .limit(8)
        )
    ).scalars().all()
    for r in reg_rows:
        ts = r.updated_at or r.created_at or datetime.datetime.min
        activity.append((
            ts,
            ActivityItemDTO(
                record_type="registry_entity",
                record_id=r.id,
                code=r.registry_id,
                title=r.name,
                status=r.status,
                project_id=r.project_id,
                actor_id=r.created_by,
                timestamp=_iso(r.updated_at or r.created_at),
                detail=f"{r.entity_type} ({r.registry_id})",
            ),
        ))

    nb_rows = (
        await db.execute(
            select(NotebookEntryRecord)
            .where(NotebookEntryRecord.project_id.in_(scope))
            .order_by(NotebookEntryRecord.updated_at.desc())
            .limit(8)
        )
    ).scalars().all()
    for n in nb_rows:
        ts = n.updated_at or n.created_at or datetime.datetime.min
        activity.append((
            ts,
            ActivityItemDTO(
                record_type="notebook_entry",
                record_id=n.id,
                code=n.entry_code,
                title=n.title,
                status=n.status,
                project_id=n.project_id,
                actor_id=n.author_id,
                timestamp=_iso(n.updated_at or n.created_at),
                detail=f"{n.entry_type} ({n.entry_code})",
            ),
        ))

    smp_rows = (
        await db.execute(
            select(SampleRecord)
            .where(SampleRecord.project_id.in_(scope))
            .order_by(SampleRecord.updated_at.desc())
            .limit(8)
        )
    ).scalars().all()
    for s in smp_rows:
        ts = s.updated_at or s.created_at or datetime.datetime.min
        activity.append((
            ts,
            ActivityItemDTO(
                record_type="sample",
                record_id=s.id,
                code=s.sample_code,
                title=s.name,
                status=s.status,
                project_id=s.project_id,
                actor_id=s.created_by,
                timestamp=_iso(s.updated_at or s.created_at),
                detail=f"{s.sample_type}: {s.quantity} {s.quantity_unit}",
            ),
        ))

    wf_rows = (
        await db.execute(
            select(WorkflowRunRecord)
            .where(WorkflowRunRecord.project_id.in_(scope))
            .order_by(WorkflowRunRecord.updated_at.desc())
            .limit(8)
        )
    ).scalars().all()
    for w in wf_rows:
        ts = w.updated_at or w.created_at or datetime.datetime.min
        activity.append((
            ts,
            ActivityItemDTO(
                record_type="workflow_run",
                record_id=w.id,
                code=w.run_code,
                title=w.name,
                status=w.status,
                project_id=w.project_id,
                actor_id=w.started_by,
                timestamp=_iso(w.updated_at or w.created_at),
                detail=f"Workflow run ({w.run_code})",
            ),
        ))

    activity.sort(key=lambda pair: pair[0], reverse=True)

    return InsightsDashboardDTO(
        project_id=project_id,
        accessible_project_count=len(scope),
        total_registry_entities=int(total_registry),
        total_sequences=int(total_sequences),
        total_sequence_revisions=int(total_seq_revs),
        total_protocols=int(total_protocols),
        total_notebook_entries=int(total_entries),
        total_samples=int(total_samples),
        total_inventory_locations=int(total_locations),
        total_workflow_templates=int(total_wf_templates),
        total_workflow_runs=int(total_wf_runs),
        workflow_runs_by_status=wf_by_status,
        recent_activity=[item for _, item in activity[:20]],
    )


async def get_analytics(
    db: AsyncSession,
    user_id: str,
    project_id: Optional[str] = None,
    days: int = 14,
) -> InsightsAnalyticsDTO:
    scope = await _resolve_scope(db, user_id, project_id)
    if not scope:
        return InsightsAnalyticsDTO(project_id=project_id)

    days = max(7, min(days, 90))

    async def _group_counts(model_col, table_filter) -> Dict[str, int]:
        rows = (
            await db.execute(select(model_col, func.count()).where(table_filter).group_by(model_col))
        ).all()
        return {str(k): int(v) for k, v in rows if k is not None}

    exp_by_status = await _group_counts(
        NotebookEntryRecord.status, NotebookEntryRecord.project_id.in_(scope)
    )
    exp_by_type = await _group_counts(
        NotebookEntryRecord.entry_type, NotebookEntryRecord.project_id.in_(scope)
    )
    wf_by_status = await _group_counts(
        WorkflowRunRecord.status, WorkflowRunRecord.project_id.in_(scope)
    )
    total_wf = sum(wf_by_status.values())
    wf_completion_rate = round((wf_by_status.get("completed", 0) / total_wf) * 100.0, 1) if total_wf else 0.0
    wf_failure_rate = round((wf_by_status.get("failed", 0) / total_wf) * 100.0, 1) if total_wf else 0.0

    task_rows = (
        await db.execute(
            select(WorkflowTaskRecord.status, func.count(WorkflowTaskRecord.id))
            .join(WorkflowRunRecord, WorkflowTaskRecord.workflow_run_id == WorkflowRunRecord.id)
            .where(WorkflowRunRecord.project_id.in_(scope))
            .group_by(WorkflowTaskRecord.status)
        )
    ).all()
    task_dist = {str(st): int(cnt) for st, cnt in task_rows}

    reg_by_type = await _group_counts(
        RegistryEntityRecord.entity_type, RegistryEntityRecord.project_id.in_(scope)
    )
    reg_by_status = await _group_counts(
        RegistryEntityRecord.status, RegistryEntityRecord.project_id.in_(scope)
    )
    smp_by_status = await _group_counts(SampleRecord.status, SampleRecord.project_id.in_(scope))
    smp_by_type = await _group_counts(SampleRecord.sample_type, SampleRecord.project_id.in_(scope))

    loc_total = (
        await db.execute(
            select(func.count(InventoryLocationRecord.id)).where(InventoryLocationRecord.project_id.in_(scope))
        )
    ).scalar_one()
    loc_used = (
        await db.execute(
            select(func.count(func.distinct(SampleRecord.current_location_id))).where(
                SampleRecord.project_id.in_(scope),
                SampleRecord.current_location_id.is_not(None),
                SampleRecord.status.in_(("available", "reserved")),
            )
        )
    ).scalar_one()
    inv_util = round((int(loc_used) / int(loc_total)) * 100.0, 1) if int(loc_total) > 0 else 0.0

    # Activity over time (last N days) using real created_at timestamps
    today = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None).date()
    start_date = today - datetime.timedelta(days=days - 1)
    start_dt = datetime.datetime.combine(start_date, datetime.time.min)

    nb_dates: Counter = Counter()
    for (dt,) in (
        await db.execute(
            select(NotebookEntryRecord.created_at).where(
                NotebookEntryRecord.project_id.in_(scope),
                NotebookEntryRecord.created_at >= start_dt,
            )
        )
    ).all():
        if dt:
            nb_dates[dt.date().isoformat()] += 1

    wf_dates: Counter = Counter()
    for (dt,) in (
        await db.execute(
            select(WorkflowRunRecord.created_at).where(
                WorkflowRunRecord.project_id.in_(scope),
                WorkflowRunRecord.created_at >= start_dt,
            )
        )
    ).all():
        if dt:
            wf_dates[dt.date().isoformat()] += 1

    smp_dates: Counter = Counter()
    for (dt,) in (
        await db.execute(
            select(SampleRecord.created_at).where(
                SampleRecord.project_id.in_(scope),
                SampleRecord.created_at >= start_dt,
            )
        )
    ).all():
        if dt:
            smp_dates[dt.date().isoformat()] += 1

    rev_dates: Counter = Counter()
    for (dt,) in (
        await db.execute(
            select(SequenceVersionRecord.created_at)
            .join(SequenceRecord, SequenceVersionRecord.sequence_id == SequenceRecord.id)
            .where(
                SequenceRecord.project_id.in_(scope),
                SequenceVersionRecord.created_at >= start_dt,
            )
        )
    ).all():
        if dt:
            rev_dates[dt.date().isoformat()] += 1

    timeline: List[DailyActivityPointDTO] = []
    for i in range(days):
        d = (start_date + datetime.timedelta(days=i)).isoformat()
        timeline.append(
            DailyActivityPointDTO(
                date=d,
                notebook_entries=nb_dates.get(d, 0),
                workflow_runs=wf_dates.get(d, 0),
                samples_created=smp_dates.get(d, 0),
                sequence_revisions=rev_dates.get(d, 0),
            )
        )

    # Recent sequence revisions
    rev_rows = (
        await db.execute(
            select(SequenceVersionRecord, SequenceRecord.name, SequenceRecord.project_id)
            .join(SequenceRecord, SequenceVersionRecord.sequence_id == SequenceRecord.id)
            .where(SequenceRecord.project_id.in_(scope))
            .order_by(SequenceVersionRecord.created_at.desc())
            .limit(12)
        )
    ).all()
    recent_revs = [
        RecentRevisionDTO(
            id=v.id,
            sequence_id=v.sequence_id,
            sequence_name=seq_name,
            project_id=seq_proj,
            version_number=v.version_number,
            length=len(v.sequence_snapshot or ""),
            operation_description=v.operation_description,
            created_at=_iso(v.created_at),
        )
        for v, seq_name, seq_proj in rev_rows
    ]

    # Projects summary
    proj_rows = (
        await db.execute(select(ProjectRecord).where(ProjectRecord.id.in_(scope)).order_by(ProjectRecord.name.asc()))
    ).scalars().all()
    active_wf_map: Dict[str, int] = defaultdict(int)
    total_wf_map: Dict[str, int] = defaultdict(int)
    for pid, st, cnt in (
        await db.execute(
            select(WorkflowRunRecord.project_id, WorkflowRunRecord.status, func.count(WorkflowRunRecord.id))
            .where(WorkflowRunRecord.project_id.in_(scope))
            .group_by(WorkflowRunRecord.project_id, WorkflowRunRecord.status)
        )
    ).all():
        total_wf_map[pid] += int(cnt)
        if st in ("ready", "in_progress", "paused"):
            active_wf_map[pid] += int(cnt)

    reg_proj_map = {
        pid: int(cnt)
        for pid, cnt in (
            await db.execute(
                select(RegistryEntityRecord.project_id, func.count(RegistryEntityRecord.id))
                .where(RegistryEntityRecord.project_id.in_(scope))
                .group_by(RegistryEntityRecord.project_id)
            )
        ).all()
    }
    nb_proj_map = {
        pid: int(cnt)
        for pid, cnt in (
            await db.execute(
                select(NotebookEntryRecord.project_id, func.count(NotebookEntryRecord.id))
                .where(NotebookEntryRecord.project_id.in_(scope))
                .group_by(NotebookEntryRecord.project_id)
            )
        ).all()
    }
    smp_proj_map = {
        pid: int(cnt)
        for pid, cnt in (
            await db.execute(
                select(SampleRecord.project_id, func.count(SampleRecord.id))
                .where(SampleRecord.project_id.in_(scope))
                .group_by(SampleRecord.project_id)
            )
        ).all()
    }
    proj_summaries = [
        ActiveProjectSummaryDTO(
            project_id=p.id,
            project_name=p.name,
            active_workflows=active_wf_map.get(p.id, 0),
            total_workflows=total_wf_map.get(p.id, 0),
            registry_entities=reg_proj_map.get(p.id, 0),
            notebook_entries=nb_proj_map.get(p.id, 0),
            samples=smp_proj_map.get(p.id, 0),
        )
        for p in proj_rows
    ]

    return InsightsAnalyticsDTO(
        project_id=project_id,
        experiments_by_status=exp_by_status,
        experiments_by_type=exp_by_type,
        workflow_runs_by_status=wf_by_status,
        workflow_completion_rate=wf_completion_rate,
        workflow_failure_rate=wf_failure_rate,
        task_status_distribution=task_dist,
        registry_by_type=reg_by_type,
        registry_by_status=reg_by_status,
        samples_by_status=smp_by_status,
        samples_by_type=smp_by_type,
        inventory_locations_total=int(loc_total),
        inventory_locations_with_samples=int(loc_used),
        inventory_utilization_percent=inv_util,
        activity_over_time=timeline,
        recent_sequence_revisions=recent_revs,
        projects_with_active_workflows=proj_summaries,
    )


async def unified_search(
    db: AsyncSession,
    user_id: str,
    query: str = "",
    project_id: Optional[str] = None,
    record_types: Optional[Sequence[str]] = None,
    status_filter: Optional[str] = None,
    limit: int = 30,
    offset: int = 0,
) -> UnifiedSearchResponseDTO:
    scope = await _resolve_scope(db, user_id, project_id)
    limit = max(1, min(limit, 100))
    offset = max(0, offset)
    q = (query or "").strip()
    like = f"%{q}%"

    if not scope:
        return UnifiedSearchResponseDTO(query=q, total=0, limit=limit, offset=offset, results=[])

    allowed_types = {
        "registry_entity",
        "sequence",
        "sample",
        "notebook_entry",
        "protocol",
        "workflow_run",
    }
    selected_types = (
        [t for t in record_types if t in allowed_types] if record_types else sorted(allowed_types)
    )

    items: List[Tuple[str, SearchResultItemDTO]] = []

    if "registry_entity" in selected_types:
        stmt = select(RegistryEntityRecord).where(RegistryEntityRecord.project_id.in_(scope))
        if status_filter:
            stmt = stmt.where(RegistryEntityRecord.status == status_filter)
        if q:
            stmt = stmt.where(
                or_(
                    RegistryEntityRecord.registry_id.ilike(like),
                    RegistryEntityRecord.name.ilike(like),
                    RegistryEntityRecord.description.ilike(like),
                )
            )
        for r in (await db.execute(stmt.order_by(RegistryEntityRecord.updated_at.desc()).limit(100))).scalars().all():
            ts = _iso(r.updated_at or r.created_at) or ""
            items.append((
                ts,
                SearchResultItemDTO(
                    record_type="registry_entity",
                    id=r.id,
                    code=r.registry_id,
                    title=r.name,
                    summary=r.description or f"{r.entity_type} record",
                    status=r.status,
                    subtype=r.entity_type,
                    project_id=r.project_id,
                    updated_at=ts or None,
                    metadata={"sequence_id": r.sequence_id, "sequence_version_number": r.sequence_version_number},
                ),
            ))

    if "sequence" in selected_types and not status_filter:
        stmt = select(SequenceRecord).where(SequenceRecord.project_id.in_(scope))
        if q:
            stmt = stmt.where(
                or_(
                    SequenceRecord.id.ilike(like),
                    SequenceRecord.name.ilike(like),
                    SequenceRecord.description.ilike(like),
                )
            )
        for s in (await db.execute(stmt.order_by(SequenceRecord.updated_at.desc()).limit(100))).scalars().all():
            ts = _iso(s.updated_at or s.created_at) or ""
            items.append((
                ts,
                SearchResultItemDTO(
                    record_type="sequence",
                    id=s.id,
                    code=s.id,
                    title=s.name,
                    summary=s.description or f"{s.length} bp {s.topology} {s.molecule_type}",
                    status=None,
                    subtype=s.topology,
                    project_id=s.project_id,
                    updated_at=ts or None,
                    metadata={"length": s.length, "topology": s.topology, "source_format": s.source_format},
                ),
            ))

    if "sample" in selected_types:
        stmt = select(SampleRecord).where(SampleRecord.project_id.in_(scope))
        if status_filter:
            stmt = stmt.where(SampleRecord.status == status_filter)
        if q:
            stmt = stmt.where(
                or_(
                    SampleRecord.sample_code.ilike(like),
                    SampleRecord.name.ilike(like),
                    SampleRecord.description.ilike(like),
                )
            )
        for smp in (await db.execute(stmt.order_by(SampleRecord.updated_at.desc()).limit(100))).scalars().all():
            ts = _iso(smp.updated_at or smp.created_at) or ""
            items.append((
                ts,
                SearchResultItemDTO(
                    record_type="sample",
                    id=smp.id,
                    code=smp.sample_code,
                    title=smp.name,
                    summary=f"{smp.sample_type} | {smp.quantity} {smp.quantity_unit}"
                    + (f" — {smp.description}" if smp.description else ""),
                    status=smp.status,
                    subtype=smp.sample_type,
                    project_id=smp.project_id,
                    updated_at=ts or None,
                    metadata={
                        "registry_entity_id": smp.registry_entity_id,
                        "sequence_revision_number": smp.sequence_revision_number,
                    },
                ),
            ))

    if "notebook_entry" in selected_types:
        stmt = select(NotebookEntryRecord).where(NotebookEntryRecord.project_id.in_(scope))
        if status_filter:
            stmt = stmt.where(NotebookEntryRecord.status == status_filter)
        if q:
            stmt = stmt.where(
                or_(
                    NotebookEntryRecord.entry_code.ilike(like),
                    NotebookEntryRecord.title.ilike(like),
                    NotebookEntryRecord.summary.ilike(like),
                )
            )
        for n in (await db.execute(stmt.order_by(NotebookEntryRecord.updated_at.desc()).limit(100))).scalars().all():
            ts = _iso(n.updated_at or n.created_at) or ""
            items.append((
                ts,
                SearchResultItemDTO(
                    record_type="notebook_entry",
                    id=n.id,
                    code=n.entry_code,
                    title=n.title,
                    summary=n.summary or f"{n.entry_type} entry",
                    status=n.status,
                    subtype=n.entry_type,
                    project_id=n.project_id,
                    updated_at=ts or None,
                    metadata={"protocol_id": n.protocol_id, "protocol_version": n.protocol_version},
                ),
            ))

    if "protocol" in selected_types:
        org_ids = await _accessible_org_ids(db, scope)
        proto_cond = ProtocolRecord.project_id.in_(scope)
        if not project_id:
            global_proto_cond = ProtocolRecord.project_id.is_(None) & (
                ProtocolRecord.organization_id.is_(None)
                if not org_ids
                else or_(ProtocolRecord.organization_id.is_(None), ProtocolRecord.organization_id.in_(list(org_ids)))
            )
            proto_cond = or_(proto_cond, global_proto_cond)
        stmt = select(ProtocolRecord).where(proto_cond)
        if status_filter:
            stmt = stmt.where(ProtocolRecord.status == status_filter)
        if q:
            stmt = stmt.where(
                or_(
                    ProtocolRecord.protocol_code.ilike(like),
                    ProtocolRecord.name.ilike(like),
                    ProtocolRecord.description.ilike(like),
                    ProtocolRecord.category.ilike(like),
                )
            )
        for p in (await db.execute(stmt.order_by(ProtocolRecord.updated_at.desc()).limit(100))).scalars().all():
            ts = _iso(p.updated_at or p.created_at) or ""
            items.append((
                ts,
                SearchResultItemDTO(
                    record_type="protocol",
                    id=p.id,
                    code=p.protocol_code,
                    title=p.name,
                    summary=p.description or f"v{p.version_number} {p.category or 'protocol'}",
                    status=p.status,
                    subtype=p.category,
                    project_id=p.project_id,
                    updated_at=ts or None,
                    metadata={"version_number": p.version_number},
                ),
            ))

    if "workflow_run" in selected_types:
        stmt = select(WorkflowRunRecord).where(WorkflowRunRecord.project_id.in_(scope))
        if status_filter:
            stmt = stmt.where(WorkflowRunRecord.status == status_filter)
        if q:
            stmt = stmt.where(
                or_(
                    WorkflowRunRecord.run_code.ilike(like),
                    WorkflowRunRecord.name.ilike(like),
                    WorkflowRunRecord.description.ilike(like),
                )
            )
        for w in (await db.execute(stmt.order_by(WorkflowRunRecord.updated_at.desc()).limit(100))).scalars().all():
            ts = _iso(w.updated_at or w.created_at) or ""
            items.append((
                ts,
                SearchResultItemDTO(
                    record_type="workflow_run",
                    id=w.id,
                    code=w.run_code,
                    title=w.name,
                    summary=w.description or f"Workflow run {w.run_code}",
                    status=w.status,
                    subtype="workflow_run",
                    project_id=w.project_id,
                    updated_at=ts or None,
                    metadata={"workflow_template_version": w.workflow_template_version},
                ),
            ))

    items.sort(key=lambda pair: pair[0], reverse=True)
    total = len(items)
    sliced = [dto for _, dto in items[offset : offset + limit]]
    return UnifiedSearchResponseDTO(query=q, total=total, limit=limit, offset=offset, results=sliced)


async def get_provenance_graph(
    db: AsyncSession,
    user_id: str,
    record_type: str,
    identifier: str,
) -> ProvenanceGraphDTO:
    """
    Build a real, strictly authorized provenance graph rooted at a SynDatax record.
    Only includes edges explicitly recorded in the database.
    """
    accessible = set(await list_accessible_project_ids(db, user_id))
    nodes: Dict[str, ProvenanceNodeDTO] = {}
    edges: Dict[str, ProvenanceEdgeDTO] = {}

    def add_node(node: ProvenanceNodeDTO) -> str:
        nodes[node.node_id] = node
        return node.node_id

    def add_edge(src: str, tgt: str, rel_type: str, label: Optional[str] = None):
        if src == tgt:
            return
        eid = f"{src}|{rel_type}|{tgt}"
        if eid not in edges:
            edges[eid] = ProvenanceEdgeDTO(
                edge_id=eid,
                source_node_id=src,
                target_node_id=tgt,
                relationship_type=rel_type,
                label=label or rel_type.replace("_", " "),
            )

    def ensure_project_ok(pid: Optional[str], allow_global: bool = False):
        if pid is None:
            if allow_global:
                return
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
        if pid not in accessible:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this project.")

    async def attach_registry_node(ent_id: str) -> Optional[str]:
        ent = await db.get(RegistryEntityRecord, ent_id)
        if not ent or (ent.project_id and ent.project_id not in accessible):
            return None
        nid = add_node(
            ProvenanceNodeDTO(
                node_id=f"registry_entity:{ent.id}",
                record_type="registry_entity",
                record_id=ent.id,
                code=ent.registry_id,
                label=f"{ent.registry_id} · {ent.name}",
                status=ent.status,
                project_id=ent.project_id,
                metadata={"entity_type": ent.entity_type, "sequence_id": ent.sequence_id},
            )
        )
        if ent.sequence_id:
            seq_nid = await attach_sequence_node(ent.sequence_id)
            if seq_nid:
                add_edge(nid, seq_nid, "references_sequence", "sequence")
        if ent.sequence_version_id:
            rev_nid = await attach_seq_rev_node(ent.sequence_version_id)
            if rev_nid:
                add_edge(nid, rev_nid, "pinned_revision", "pinned rev")
        return nid

    async def attach_sequence_node(seq_id: str) -> Optional[str]:
        seq = await db.get(SequenceRecord, seq_id)
        if not seq or (seq.project_id and seq.project_id not in accessible):
            return None
        return add_node(
            ProvenanceNodeDTO(
                node_id=f"sequence:{seq.id}",
                record_type="sequence",
                record_id=seq.id,
                code=seq.id,
                label=f"{seq.name} ({seq.length} bp)",
                status=None,
                project_id=seq.project_id,
                metadata={"topology": seq.topology, "length": seq.length},
            )
        )

    async def attach_seq_rev_node(rev_id: str) -> Optional[str]:
        rev = await db.get(SequenceVersionRecord, rev_id)
        if not rev:
            return None
        seq = await db.get(SequenceRecord, rev.sequence_id)
        if not seq or (seq.project_id and seq.project_id not in accessible):
            return None
        seq_nid = add_node(
            ProvenanceNodeDTO(
                node_id=f"sequence:{seq.id}",
                record_type="sequence",
                record_id=seq.id,
                code=seq.id,
                label=f"{seq.name} ({seq.length} bp)",
                project_id=seq.project_id,
                metadata={"topology": seq.topology, "length": seq.length},
            )
        )
        rev_nid = add_node(
            ProvenanceNodeDTO(
                node_id=f"sequence_revision:{rev.id}",
                record_type="sequence_revision",
                record_id=rev.id,
                code=f"v{rev.version_number}",
                label=f"{seq.name} v{rev.version_number}",
                project_id=seq.project_id,
                metadata={
                    "sequence_id": seq.id,
                    "version_number": rev.version_number,
                    "operation": rev.operation_description,
                },
            )
        )
        add_edge(seq_nid, rev_nid, "has_revision", f"v{rev.version_number}")
        return rev_nid

    async def attach_sample_node(smp_id: str) -> Optional[str]:
        smp = await db.get(SampleRecord, smp_id)
        if not smp or smp.project_id not in accessible:
            return None
        return add_node(
            ProvenanceNodeDTO(
                node_id=f"sample:{smp.id}",
                record_type="sample",
                record_id=smp.id,
                code=smp.sample_code,
                label=f"{smp.sample_code} · {smp.name}",
                status=smp.status,
                project_id=smp.project_id,
                metadata={"sample_type": smp.sample_type, "quantity": f"{smp.quantity} {smp.quantity_unit}"},
            )
        )

    async def attach_notebook_node(entry_id: str) -> Optional[str]:
        nb = await db.get(NotebookEntryRecord, entry_id)
        if not nb or nb.project_id not in accessible:
            return None
        return add_node(
            ProvenanceNodeDTO(
                node_id=f"notebook_entry:{nb.id}",
                record_type="notebook_entry",
                record_id=nb.id,
                code=nb.entry_code,
                label=f"{nb.entry_code} · {nb.title}",
                status=nb.status,
                project_id=nb.project_id,
                metadata={"entry_type": nb.entry_type, "protocol_version": nb.protocol_version},
            )
        )

    async def attach_protocol_node(proto_id: str, pinned_version: Optional[int] = None) -> Optional[str]:
        p = await db.get(ProtocolRecord, proto_id)
        if not p:
            return None
        if p.project_id is not None and p.project_id not in accessible:
            return None
        pnid = add_node(
            ProvenanceNodeDTO(
                node_id=f"protocol:{p.id}",
                record_type="protocol",
                record_id=p.id,
                code=p.protocol_code,
                label=f"{p.protocol_code} · {p.name}",
                status=p.status,
                project_id=p.project_id,
                metadata={"version_number": p.version_number},
            )
        )
        if pinned_version is not None:
            pv = (
                await db.execute(
                    select(ProtocolVersionRecord).where(
                        ProtocolVersionRecord.protocol_id == p.id,
                        ProtocolVersionRecord.version_number == pinned_version,
                    )
                )
            ).scalar_one_or_none()
            if pv:
                pvnid = add_node(
                    ProvenanceNodeDTO(
                        node_id=f"protocol_version:{pv.id}",
                        record_type="protocol_version",
                        record_id=pv.id,
                        code=f"{p.protocol_code}@v{pv.version_number}",
                        label=f"{p.name} v{pv.version_number}",
                        status=pv.status_snapshot,
                        project_id=p.project_id,
                        metadata={"protocol_id": p.id, "version_number": pv.version_number},
                    )
                )
                add_edge(pnid, pvnid, "has_version", f"v{pv.version_number}")
                return pvnid
        return pnid

    async def attach_workflow_run_node(run_id: str) -> Optional[str]:
        w = await db.get(WorkflowRunRecord, run_id)
        if not w or w.project_id not in accessible:
            return None
        return add_node(
            ProvenanceNodeDTO(
                node_id=f"workflow_run:{w.id}",
                record_type="workflow_run",
                record_id=w.id,
                code=w.run_code,
                label=f"{w.run_code} · {w.name}",
                status=w.status,
                project_id=w.project_id,
                metadata={"template_version": w.workflow_template_version},
            )
        )

    async def attach_workflow_task_node(task_id: str) -> Optional[str]:
        t = await db.get(WorkflowTaskRecord, task_id)
        if not t:
            return None
        run_nid = await attach_workflow_run_node(t.workflow_run_id)
        if not run_nid:
            return None
        tnid = add_node(
            ProvenanceNodeDTO(
                node_id=f"workflow_task:{t.id}",
                record_type="workflow_task",
                record_id=t.id,
                code=t.task_code,
                label=f"{t.task_code} · {t.name}",
                status=t.status,
                metadata={"task_type": t.task_type, "workflow_run_id": t.workflow_run_id},
            )
        )
        add_edge(run_nid, tnid, "has_task", "task")
        return tnid

    # Locate root record by id or human-readable code
    root_nid: Optional[str] = None
    root_id: Optional[str] = None

    if record_type == "registry_entity":
        ent = (
            await db.execute(
                select(RegistryEntityRecord).where(
                    or_(RegistryEntityRecord.id == identifier, RegistryEntityRecord.registry_id == identifier)
                )
            )
        ).scalar_one_or_none()
        if not ent:
            raise HTTPException(status_code=404, detail=f"Registry entity '{identifier}' not found.")
        ensure_project_ok(ent.project_id)
        root_id = ent.id
        root_nid = await attach_registry_node(ent.id)

        # Entity relationships (lineage)
        rels = (
            await db.execute(
                select(EntityRelationshipRecord).where(
                    or_(
                        EntityRelationshipRecord.source_entity_id == ent.id,
                        EntityRelationshipRecord.target_entity_id == ent.id,
                    )
                )
            )
        ).scalars().all()
        for rel in rels:
            s_nid = await attach_registry_node(rel.source_entity_id)
            t_nid = await attach_registry_node(rel.target_entity_id)
            if s_nid and t_nid:
                add_edge(s_nid, t_nid, rel.relationship_type, rel.label or rel.relationship_type)

        # Samples derived from this entity
        smps = (
            await db.execute(
                select(SampleRecord).where(
                    SampleRecord.registry_entity_id == ent.id,
                    SampleRecord.project_id.in_(list(accessible)),
                )
            )
        ).scalars().all()
        for s in smps:
            snid = await attach_sample_node(s.id)
            if snid and root_nid:
                add_edge(root_nid, snid, "has_sample", "physical sample")

        # Notebook links
        nblinks = (
            await db.execute(
                select(NotebookEntityLinkRecord).where(NotebookEntityLinkRecord.registry_entity_id == ent.id)
            )
        ).scalars().all()
        for lnk in nblinks:
            nnid = await attach_notebook_node(lnk.entry_id)
            if nnid and root_nid:
                add_edge(nnid, root_nid, lnk.relationship_type, f"ELN {lnk.relationship_type}")

        # Workflow links
        wflinks = (
            await db.execute(
                select(WorkflowEntityLinkRecord).where(WorkflowEntityLinkRecord.registry_entity_id == ent.id)
            )
        ).scalars().all()
        for lnk in wflinks:
            src_nid = (
                await attach_workflow_task_node(lnk.workflow_task_id)
                if lnk.workflow_task_id
                else await attach_workflow_run_node(lnk.workflow_run_id)
            )
            if src_nid and root_nid:
                add_edge(src_nid, root_nid, lnk.relationship_type, f"WF {lnk.relationship_type}")

    elif record_type == "sequence":
        seq = await db.get(SequenceRecord, identifier)
        if not seq:
            raise HTTPException(status_code=404, detail=f"Sequence '{identifier}' not found.")
        ensure_project_ok(seq.project_id)
        root_id = seq.id
        root_nid = await attach_sequence_node(seq.id)
        revs = (
            await db.execute(
                select(SequenceVersionRecord)
                .where(SequenceVersionRecord.sequence_id == seq.id)
                .order_by(SequenceVersionRecord.version_number.desc())
                .limit(20)
            )
        ).scalars().all()
        for r in revs:
            await attach_seq_rev_node(r.id)
        ents = (
            await db.execute(
                select(RegistryEntityRecord).where(
                    RegistryEntityRecord.sequence_id == seq.id,
                    RegistryEntityRecord.project_id.in_(list(accessible)),
                )
            )
        ).scalars().all()
        for e in ents:
            await attach_registry_node(e.id)
        nblinks = (
            await db.execute(select(NotebookEntityLinkRecord).where(NotebookEntityLinkRecord.sequence_id == seq.id))
        ).scalars().all()
        for lnk in nblinks:
            nnid = await attach_notebook_node(lnk.entry_id)
            target = (
                f"sequence_revision:{lnk.sequence_revision_id}"
                if lnk.sequence_revision_id and f"sequence_revision:{lnk.sequence_revision_id}" in nodes
                else root_nid
            )
            if nnid and target:
                add_edge(nnid, target, lnk.relationship_type)
        wflinks = (
            await db.execute(select(WorkflowEntityLinkRecord).where(WorkflowEntityLinkRecord.sequence_id == seq.id))
        ).scalars().all()
        for lnk in wflinks:
            wnid = (
                await attach_workflow_task_node(lnk.workflow_task_id)
                if lnk.workflow_task_id
                else await attach_workflow_run_node(lnk.workflow_run_id)
            )
            if wnid and root_nid:
                add_edge(wnid, root_nid, lnk.relationship_type)

    elif record_type == "sample":
        smp = (
            await db.execute(
                select(SampleRecord).where(
                    or_(SampleRecord.id == identifier, SampleRecord.sample_code == identifier)
                )
            )
        ).scalar_one_or_none()
        if not smp:
            raise HTTPException(status_code=404, detail=f"Sample '{identifier}' not found.")
        ensure_project_ok(smp.project_id)
        root_id = smp.id
        root_nid = await attach_sample_node(smp.id)
        if smp.parent_sample_id:
            pnid = await attach_sample_node(smp.parent_sample_id)
            if pnid and root_nid:
                add_edge(pnid, root_nid, "aliquot_of", "parent sample")
        children = (
            await db.execute(
                select(SampleRecord).where(
                    SampleRecord.parent_sample_id == smp.id,
                    SampleRecord.project_id.in_(list(accessible)),
                )
            )
        ).scalars().all()
        for c in children:
            cnid = await attach_sample_node(c.id)
            if cnid and root_nid:
                add_edge(root_nid, cnid, "aliquoted_to", "aliquot")
        if smp.registry_entity_id:
            enid = await attach_registry_node(smp.registry_entity_id)
            if enid and root_nid:
                add_edge(enid, root_nid, "has_sample", "physical sample")
        if smp.sequence_revision_id:
            rvnid = await attach_seq_rev_node(smp.sequence_revision_id)
            if rvnid and root_nid:
                add_edge(root_nid, rvnid, "pinned_revision", "pinned rev")
        nblinks = (
            await db.execute(select(NotebookEntityLinkRecord).where(NotebookEntityLinkRecord.sample_id == smp.id))
        ).scalars().all()
        for lnk in nblinks:
            nnid = await attach_notebook_node(lnk.entry_id)
            if nnid and root_nid:
                add_edge(nnid, root_nid, lnk.relationship_type)
        wflinks = (
            await db.execute(select(WorkflowEntityLinkRecord).where(WorkflowEntityLinkRecord.sample_id == smp.id))
        ).scalars().all()
        for lnk in wflinks:
            wnid = (
                await attach_workflow_task_node(lnk.workflow_task_id)
                if lnk.workflow_task_id
                else await attach_workflow_run_node(lnk.workflow_run_id)
            )
            if wnid and root_nid:
                add_edge(wnid, root_nid, lnk.relationship_type)

    elif record_type == "notebook_entry":
        nb = (
            await db.execute(
                select(NotebookEntryRecord).where(
                    or_(NotebookEntryRecord.id == identifier, NotebookEntryRecord.entry_code == identifier)
                )
            )
        ).scalar_one_or_none()
        if not nb:
            raise HTTPException(status_code=404, detail=f"Notebook entry '{identifier}' not found.")
        ensure_project_ok(nb.project_id)
        root_id = nb.id
        root_nid = await attach_notebook_node(nb.id)
        if nb.protocol_id:
            pnid = await attach_protocol_node(nb.protocol_id, nb.protocol_version)
            if pnid and root_nid:
                add_edge(root_nid, pnid, "used_protocol", f"v{nb.protocol_version}" if nb.protocol_version else "protocol")
        links = (
            await db.execute(select(NotebookEntityLinkRecord).where(NotebookEntityLinkRecord.entry_id == nb.id))
        ).scalars().all()
        for lnk in links:
            if lnk.registry_entity_id:
                enid = await attach_registry_node(lnk.registry_entity_id)
                if enid and root_nid:
                    add_edge(root_nid, enid, lnk.relationship_type)
            if lnk.sample_id:
                snid = await attach_sample_node(lnk.sample_id)
                if snid and root_nid:
                    add_edge(root_nid, snid, lnk.relationship_type)
            if lnk.sequence_revision_id:
                rnid = await attach_seq_rev_node(lnk.sequence_revision_id)
                if rnid and root_nid:
                    add_edge(root_nid, rnid, "pinned_revision", "pinned rev")
            elif lnk.sequence_id:
                seqnid = await attach_sequence_node(lnk.sequence_id)
                if seqnid and root_nid:
                    add_edge(root_nid, seqnid, lnk.relationship_type)
            if lnk.target_entry_id:
                tnid = await attach_notebook_node(lnk.target_entry_id)
                if tnid and root_nid:
                    add_edge(root_nid, tnid, lnk.relationship_type)
        results = (
            await db.execute(select(ExperimentResultRecord).where(ExperimentResultRecord.entry_id == nb.id))
        ).scalars().all()
        for res in results:
            rnid = add_node(
                ProvenanceNodeDTO(
                    node_id=f"experiment_result:{res.id}",
                    record_type="experiment_result",
                    record_id=res.id,
                    label=f"{res.name} ({res.result_type})",
                    project_id=nb.project_id,
                    metadata={"result_type": res.result_type, "unit": res.unit},
                )
            )
            if root_nid:
                add_edge(root_nid, rnid, "produced_result", "result")
        wflinks = (
            await db.execute(select(WorkflowEntityLinkRecord).where(WorkflowEntityLinkRecord.notebook_entry_id == nb.id))
        ).scalars().all()
        for lnk in wflinks:
            wnid = (
                await attach_workflow_task_node(lnk.workflow_task_id)
                if lnk.workflow_task_id
                else await attach_workflow_run_node(lnk.workflow_run_id)
            )
            if wnid and root_nid:
                add_edge(wnid, root_nid, lnk.relationship_type)

    elif record_type == "protocol":
        proto = (
            await db.execute(
                select(ProtocolRecord).where(
                    or_(ProtocolRecord.id == identifier, ProtocolRecord.protocol_code == identifier)
                )
            )
        ).scalar_one_or_none()
        if not proto:
            raise HTTPException(status_code=404, detail=f"Protocol '{identifier}' not found.")
        if proto.project_id is not None:
            ensure_project_ok(proto.project_id)
        elif proto.organization_id is not None:
            org_ids = await _accessible_org_ids(db, list(accessible))
            if proto.organization_id not in org_ids:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this organization's protocol.")
        root_id = proto.id
        root_nid = await attach_protocol_node(proto.id)
        entries = (
            await db.execute(
                select(NotebookEntryRecord).where(
                    NotebookEntryRecord.protocol_id == proto.id,
                    NotebookEntryRecord.project_id.in_(list(accessible)),
                )
            )
        ).scalars().all()
        for e in entries:
            enid = await attach_notebook_node(e.id)
            if enid and root_nid:
                add_edge(enid, root_nid, "used_protocol", f"v{e.protocol_version}" if e.protocol_version else "protocol")
        wflinks = (
            await db.execute(select(WorkflowEntityLinkRecord).where(WorkflowEntityLinkRecord.protocol_id == proto.id))
        ).scalars().all()
        for lnk in wflinks:
            wnid = (
                await attach_workflow_task_node(lnk.workflow_task_id)
                if lnk.workflow_task_id
                else await attach_workflow_run_node(lnk.workflow_run_id)
            )
            if wnid and root_nid:
                add_edge(wnid, root_nid, lnk.relationship_type)

    elif record_type == "workflow_run":
        run = (
            await db.execute(
                select(WorkflowRunRecord).where(
                    or_(WorkflowRunRecord.id == identifier, WorkflowRunRecord.run_code == identifier)
                )
            )
        ).scalar_one_or_none()
        if not run:
            raise HTTPException(status_code=404, detail=f"Workflow run '{identifier}' not found.")
        ensure_project_ok(run.project_id)
        root_id = run.id
        root_nid = await attach_workflow_run_node(run.id)
        tasks = (
            await db.execute(
                select(WorkflowTaskRecord)
                .where(WorkflowTaskRecord.workflow_run_id == run.id)
                .order_by(WorkflowTaskRecord.position.asc())
            )
        ).scalars().all()
        for t in tasks:
            await attach_workflow_task_node(t.id)
        links = (
            await db.execute(select(WorkflowEntityLinkRecord).where(WorkflowEntityLinkRecord.workflow_run_id == run.id))
        ).scalars().all()
        for lnk in links:
            src_nid = f"workflow_task:{lnk.workflow_task_id}" if lnk.workflow_task_id and f"workflow_task:{lnk.workflow_task_id}" in nodes else root_nid
            if not src_nid:
                continue
            if lnk.registry_entity_id:
                enid = await attach_registry_node(lnk.registry_entity_id)
                if enid:
                    add_edge(src_nid, enid, lnk.relationship_type)
            if lnk.sample_id:
                snid = await attach_sample_node(lnk.sample_id)
                if snid:
                    add_edge(src_nid, snid, lnk.relationship_type)
            if lnk.notebook_entry_id:
                nnid = await attach_notebook_node(lnk.notebook_entry_id)
                if nnid:
                    add_edge(src_nid, nnid, lnk.relationship_type)
            if lnk.protocol_id:
                pnid = await attach_protocol_node(lnk.protocol_id, lnk.protocol_version)
                if pnid:
                    add_edge(src_nid, pnid, lnk.relationship_type)
            if lnk.sequence_revision_id:
                rvnid = await attach_seq_rev_node(lnk.sequence_revision_id)
                if rvnid:
                    add_edge(src_nid, rvnid, "pinned_revision", "pinned rev")
            elif lnk.sequence_id:
                seqnid = await attach_sequence_node(lnk.sequence_id)
                if seqnid:
                    add_edge(src_nid, seqnid, lnk.relationship_type)
    else:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported record_type '{record_type}'. Expected one of: registry_entity, sequence, sample, notebook_entry, protocol, workflow_run.",
        )

    return ProvenanceGraphDTO(
        root_node_id=root_nid or f"{record_type}:{root_id}",
        root_record_type=record_type,
        root_record_id=root_id or identifier,
        nodes=list(nodes.values()),
        edges=list(edges.values()),
    )
