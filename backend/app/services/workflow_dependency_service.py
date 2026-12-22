"""Workflow DAG validation (Kahn topological sort) and task readiness recalculation."""
from collections import deque
from typing import Dict, List, Set, Tuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.workflow import WorkflowTaskDependencyRecord, WorkflowTaskRecord
from app.schemas.workflow import DefinitionValidationResponse, WorkflowDefinition


def validate_definition(definition: WorkflowDefinition) -> DefinitionValidationResponse:
    """Validate task key uniqueness, dependency references, self-loops, and acyclicity."""
    errors: List[str] = []
    task_map = {}
    for t in definition.tasks:
        if t.key in task_map:
            errors.append(f"Duplicate task key '{t.key}'.")
        task_map[t.key] = t

    if errors:
        return DefinitionValidationResponse(valid=False, errors=errors)

    indegree: Dict[str, int] = {k: 0 for k in task_map}
    adj: Dict[str, List[str]] = {k: [] for k in task_map}

    for t in definition.tasks:
        seen_deps: Set[str] = set()
        for dep in t.dependencies:
            if dep == t.key:
                errors.append(f"Task '{t.key}' cannot depend on itself.")
                continue
            if dep not in task_map:
                errors.append(f"Task '{t.key}' depends on unknown task '{dep}'.")
                continue
            if dep in seen_deps:
                continue
            seen_deps.add(dep)
            adj[dep].append(t.key)
            indegree[t.key] += 1

    if errors:
        return DefinitionValidationResponse(valid=False, errors=errors)

    queue: deque[str] = deque([k for k, d in indegree.items() if d == 0])
    order: List[str] = []
    while queue:
        curr = queue.popleft()
        order.append(curr)
        for nxt in adj[curr]:
            indegree[nxt] -= 1
            if indegree[nxt] == 0:
                queue.append(nxt)

    if len(order) != len(task_map):
        cycle_nodes = sorted(set(task_map.keys()) - set(order))
        errors.append(f"Dependency cycle detected involving task(s): {', '.join(cycle_nodes)}.")
        return DefinitionValidationResponse(valid=False, errors=errors)

    return DefinitionValidationResponse(valid=True, errors=[], execution_order=order)


async def recompute_run_readiness(db: AsyncSession, workflow_run_id: str) -> None:
    """
    Recalculate task readiness/blocked status across all tasks in a workflow run
    after any completion, skip, failure, or retry.
    """
    tasks = (
        await db.execute(
            select(WorkflowTaskRecord).where(WorkflowTaskRecord.workflow_run_id == workflow_run_id)
        )
    ).scalars().all()
    deps = (
        await db.execute(
            select(WorkflowTaskDependencyRecord).where(
                WorkflowTaskDependencyRecord.workflow_run_id == workflow_run_id
            )
        )
    ).scalars().all()

    task_map: Dict[str, WorkflowTaskRecord] = {t.id: t for t in tasks}
    preds_by_task: Dict[str, List[WorkflowTaskRecord]] = {t.id: [] for t in tasks}
    for d in deps:
        if d.predecessor_task_id in task_map and d.dependent_task_id in preds_by_task:
            preds_by_task[d.dependent_task_id].append(task_map[d.predecessor_task_id])

    for t in tasks:
        if t.status in ("completed", "skipped", "in_progress", "failed"):
            continue
        preds = preds_by_task[t.id]
        # Required failed predecessor blocks downstream tasks
        if any(p.required and p.status == "failed" for p in preds):
            t.status = "blocked"
            continue
        # Required predecessor blocked also propagates blocked downstream
        if any(p.required and p.status == "blocked" for p in preds):
            t.status = "blocked"
            continue
        # All required predecessors done (completed, or skipped if optional)?
        all_satisfied = all(
            (p.status == "completed") or (not p.required and p.status == "skipped")
            for p in preds
        )
        t.status = "ready" if all_satisfied else "pending"

    await db.flush()
