"""
Scientific workflow task execution adapter.

Delegates directly to existing SynDatax molecular biology engines
(primer_service, restriction_service, assembly_service) using canonical sequences
or pinned sequence_versions snapshots. Never duplicates scientific calculations
and never executes arbitrary dynamic code.
"""
from typing import Optional, Tuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import require_project_access
from app.models.db_models import SequenceRecord, SequenceVersionRecord
from app.models.workflow import WorkflowRunRecord, WorkflowTaskRecord
from app.schemas.workflow import (
    ExecuteAssemblyRequest,
    ExecutePcrRequest,
    ExecutePrimerDesignRequest,
    ExecuteRestrictionAnalysisRequest,
    WorkflowLinkCreate,
)
from app.services import assembly_service, primer_service, restriction_service
from app.services.registry_service import RegistryError, RegistryNotFoundError
from app.services.workflow_task_service import WorkflowTaskService


async def _load_sequence_snapshot(
    db: AsyncSession,
    sequence_id: str,
    version_number: Optional[int],
    actor_id: Optional[str] = None,
) -> Tuple[str, str, Optional[int]]:
    """Return (dna_sequence, topology, pinned_version_number) after enforcing project authorization."""
    seq = await db.get(SequenceRecord, sequence_id)
    if not seq:
        raise RegistryNotFoundError(f"Canonical sequence '{sequence_id}' not found.")
    if actor_id is not None:
        await require_project_access(db, actor_id, seq.project_id or "default_project", min_role="viewer")
    if version_number is not None:
        ver = (
            await db.execute(
                select(SequenceVersionRecord).where(
                    SequenceVersionRecord.sequence_id == seq.id,
                    SequenceVersionRecord.version_number == version_number,
                )
            )
        ).scalar_one_or_none()
        if not ver:
            raise RegistryNotFoundError(f"Sequence '{seq.id}' has no revision v{version_number}.")
        return ver.sequence_snapshot, seq.topology, ver.version_number
    latest = (
        await db.execute(
            select(SequenceVersionRecord)
            .where(SequenceVersionRecord.sequence_id == seq.id)
            .order_by(SequenceVersionRecord.version_number.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if latest:
        return latest.sequence_snapshot, seq.topology, latest.version_number
    return seq.nucleotide_sequence, seq.topology, None


class WorkflowExecutionService:
    @staticmethod
    async def execute_primer_design(
        db: AsyncSession,
        run: WorkflowRunRecord,
        task: WorkflowTaskRecord,
        payload: ExecutePrimerDesignRequest,
        actor_id: str,
    ) -> dict:
        if task.status not in ("ready", "in_progress"):
            raise RegistryError(f"Task must be 'ready' or 'in_progress' to execute (current: '{task.status}').")
        dna, topology, rev_num = await _load_sequence_snapshot(
            db, payload.sequence_id, payload.sequence_revision_number, actor_id=actor_id
        )
        result = primer_service.design_primer_pairs(
            sequence=dna,
            topology=topology,
            target_start=payload.target_start,
            target_end=payload.target_end,
            product_size_min=payload.product_size_min,
            product_size_max=payload.product_size_max,
            num_return=payload.num_return,
        )
        output = {
            "engine": "primer3-py",
            "sequence_id": payload.sequence_id,
            "sequence_revision_number": rev_num,
            "returned_count": result.get("returned_count", 0),
            "top_pairs": result.get("pairs", [])[:3],
        }
        task.input_data = payload.model_dump()
        task.output_data = output
        await WorkflowTaskService.add_link(
            db,
            run,
            task,
            WorkflowLinkCreate(
                sequence_id=payload.sequence_id,
                sequence_revision_number=rev_num,
                relationship_type="input",
                notes="Primer design template",
            ),
            actor_id=actor_id,
        )
        if payload.auto_complete:
            await WorkflowTaskService.complete_task(
                db, run, task, actor_id, output_data=output, completion_notes="Executed primer3-py design"
            )
        else:
            await WorkflowTaskService.record_event(
                db, task, "executed_primer_design", actor_id, task.status, task.status, payload={"returned_count": output["returned_count"]}
            )
            await db.commit()
        return output

    @staticmethod
    async def execute_restriction_analysis(
        db: AsyncSession,
        run: WorkflowRunRecord,
        task: WorkflowTaskRecord,
        payload: ExecuteRestrictionAnalysisRequest,
        actor_id: str,
    ) -> dict:
        if task.status not in ("ready", "in_progress"):
            raise RegistryError(f"Task must be 'ready' or 'in_progress' to execute (current: '{task.status}').")
        dna, topology, rev_num = await _load_sequence_snapshot(
            db, payload.sequence_id, payload.sequence_revision_number, actor_id=actor_id
        )
        result = restriction_service.find_restriction_sites(
            sequence=dna,
            topology=topology,
            selected_enzymes=payload.selected_enzymes,
            catalog_scope=payload.catalog_scope,
        )
        output = {
            "engine": "Bio.Restriction",
            "sequence_id": payload.sequence_id,
            "sequence_revision_number": rev_num,
            "catalog_scope": payload.catalog_scope,
            "site_count": len(result.get("sites", [])),
            "unique_cutters": result.get("unique_cutters", [])[:40],
            "two_cutters": result.get("two_cutters", [])[:20],
        }
        task.input_data = payload.model_dump()
        task.output_data = output
        await WorkflowTaskService.add_link(
            db,
            run,
            task,
            WorkflowLinkCreate(
                sequence_id=payload.sequence_id,
                sequence_revision_number=rev_num,
                relationship_type="input",
                notes="Restriction analysis template",
            ),
            actor_id=actor_id,
        )
        if payload.auto_complete:
            await WorkflowTaskService.complete_task(
                db, run, task, actor_id, output_data=output, completion_notes="Executed Bio.Restriction analysis"
            )
        else:
            await WorkflowTaskService.record_event(
                db, task, "executed_restriction_analysis", actor_id, task.status, task.status, payload={"site_count": output["site_count"]}
            )
            await db.commit()
        return output

    @staticmethod
    async def execute_pcr(
        db: AsyncSession,
        run: WorkflowRunRecord,
        task: WorkflowTaskRecord,
        payload: ExecutePcrRequest,
        actor_id: str,
    ) -> dict:
        if task.status not in ("ready", "in_progress"):
            raise RegistryError(f"Task must be 'ready' or 'in_progress' to execute (current: '{task.status}').")
        dna, topology, rev_num = await _load_sequence_snapshot(
            db, payload.sequence_id, payload.sequence_revision_number, actor_id=actor_id
        )
        result = primer_service.simulate_pcr(
            template_sequence=dna,
            forward_primer=payload.forward_primer,
            reverse_primer=payload.reverse_primer,
            topology=topology,
            forward_name=payload.forward_name,
            reverse_name=payload.reverse_name,
        )
        products_summary = [
            {"index": p.get("index"), "length": p.get("length"), "gc_percent": p.get("gc_percent")}
            for p in result.get("products", [])
        ]
        output = {
            "engine": "primer3-py + in-silico PCR",
            "sequence_id": payload.sequence_id,
            "sequence_revision_number": rev_num,
            "valid": result.get("valid", False),
            "is_specific": result.get("is_specific", False),
            "product_count": result.get("product_count", 0),
            "products": products_summary,
        }
        task.input_data = payload.model_dump()
        task.output_data = output
        await WorkflowTaskService.add_link(
            db,
            run,
            task,
            WorkflowLinkCreate(
                sequence_id=payload.sequence_id,
                sequence_revision_number=rev_num,
                relationship_type="input",
                notes="PCR template",
            ),
            actor_id=actor_id,
        )
        if payload.auto_complete:
            await WorkflowTaskService.complete_task(
                db, run, task, actor_id, output_data=output, completion_notes="Executed in-silico PCR"
            )
        else:
            await WorkflowTaskService.record_event(
                db, task, "executed_pcr", actor_id, task.status, task.status, payload={"product_count": output["product_count"]}
            )
            await db.commit()
        return output

    @staticmethod
    async def execute_assembly(
        db: AsyncSession,
        run: WorkflowRunRecord,
        task: WorkflowTaskRecord,
        payload: ExecuteAssemblyRequest,
        actor_id: str,
    ) -> dict:
        if task.status not in ("ready", "in_progress"):
            raise RegistryError(f"Task must be 'ready' or 'in_progress' to execute (current: '{task.status}').")

        hydrated_frags = []
        for f in payload.fragments:
            if f.sequence_id and not f.sequence:
                dna, topo, _ = await _load_sequence_snapshot(db, f.sequence_id, f.sequence_revision_number, actor_id=actor_id)
                hydrated_frags.append({"name": f.name, "sequence": dna, "topology": topo, "features": []})
            elif f.sequence:
                hydrated_frags.append({"name": f.name, "sequence": f.sequence, "topology": f.topology, "features": []})
            else:
                raise RegistryError(f"Fragment '{f.name}' requires either 'sequence' or 'sequence_id'.")

        if payload.method == "gibson":
            result = assembly_service.simulate_gibson_assembly(
                hydrated_frags, min_overlap=payload.min_overlap, circular_only=payload.circular_only
            )
        elif payload.method == "golden_gate":
            result = assembly_service.simulate_golden_gate(
                hydrated_frags, enzymes=payload.enzymes or ["BsaI"], circular_only=payload.circular_only
            )
        elif payload.method == "restriction":
            if not payload.enzymes:
                raise RegistryError("Restriction cloning requires at least one enzyme.")
            result = assembly_service.simulate_restriction_cloning(
                hydrated_frags, enzymes=payload.enzymes, circular_only=payload.circular_only
            )
        else:
            result = assembly_service.simulate_ligation(
                hydrated_frags, circular_only=payload.circular_only
            )

        output = {
            "engine": "pydna.assembly2",
            "method": payload.method,
            "valid": result.get("valid", False),
            "product_count": result.get("product_count", 0),
            "products": [
                {"name": p.get("name"), "length": p.get("length"), "topology": p.get("topology"), "gc_percent": p.get("gc_percent")}
                for p in result.get("products", [])
            ],
            "warnings": result.get("warnings", []),
        }
        task.input_data = {"method": payload.method, "fragment_names": [f.name for f in payload.fragments]}
        task.output_data = output
        if payload.auto_complete:
            await WorkflowTaskService.complete_task(
                db, run, task, actor_id, output_data=output, completion_notes=f"Executed {payload.method} assembly"
            )
        else:
            await WorkflowTaskService.record_event(
                db, task, "executed_assembly", actor_id, task.status, task.status, payload={"product_count": output["product_count"]}
            )
            await db.commit()
        return output
