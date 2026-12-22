"""Service layer for structured experiment results tied to notebook entries."""
import uuid
from typing import List

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import utcnow
from app.models.experiment_result import ExperimentResultRecord
from app.models.notebook import NotebookEntryRecord
from app.schemas.experiment_result import (
    ExperimentResultCreate,
    ExperimentResultDTO,
    ExperimentResultUpdate,
)
from app.services.registry_service import RegistryConflictError, RegistryNotFoundError


class ExperimentResultService:
    @staticmethod
    def to_dto(r: ExperimentResultRecord) -> ExperimentResultDTO:
        return ExperimentResultDTO(
            id=r.id,
            entry_id=r.entry_id,
            result_type=r.result_type,
            name=r.name,
            data=r.data or {},
            unit=r.unit,
            notes=r.notes,
            source_reference=r.source_reference,
            created_by=r.created_by,
            created_at=r.created_at,
        )

    @staticmethod
    async def list_results(db: AsyncSession, entry_id: str) -> List[ExperimentResultDTO]:
        rows = (
            await db.execute(
                select(ExperimentResultRecord)
                .where(ExperimentResultRecord.entry_id == entry_id)
                .order_by(ExperimentResultRecord.created_at.asc())
            )
        ).scalars().all()
        return [ExperimentResultService.to_dto(r) for r in rows]

    @staticmethod
    async def create_result(
        db: AsyncSession,
        entry: NotebookEntryRecord,
        payload: ExperimentResultCreate,
        user_id: str,
    ) -> ExperimentResultDTO:
        if entry.status == "archived":
            raise RegistryConflictError("Cannot add results to an archived notebook entry.")

        rec = ExperimentResultRecord(
            id=f"res_{uuid.uuid4().hex[:12]}",
            entry_id=entry.id,
            result_type=payload.result_type,
            name=payload.name.strip(),
            data=payload.data or {},
            unit=payload.unit,
            notes=payload.notes,
            source_reference=payload.source_reference,
            created_by=user_id,
            created_at=utcnow(),
        )
        db.add(rec)
        await db.commit()
        await db.refresh(rec)
        return ExperimentResultService.to_dto(rec)

    @staticmethod
    async def update_result(
        db: AsyncSession,
        result_rec: ExperimentResultRecord,
        entry: NotebookEntryRecord,
        payload: ExperimentResultUpdate,
    ) -> ExperimentResultDTO:
        if entry.status in ("reviewed", "archived"):
            raise RegistryConflictError(
                f"Cannot modify results on a '{entry.status}' notebook entry."
            )

        updates = payload.model_dump(exclude_unset=True)
        for field in ("result_type", "name", "data", "unit", "notes", "source_reference"):
            if field in updates:
                val = updates[field]
                if field == "name" and val is not None:
                    val = val.strip()
                setattr(result_rec, field, val)
        await db.commit()
        await db.refresh(result_rec)
        return ExperimentResultService.to_dto(result_rec)

    @staticmethod
    async def delete_result(
        db: AsyncSession,
        result_rec: ExperimentResultRecord,
        entry: NotebookEntryRecord,
    ) -> dict:
        if entry.status in ("completed", "reviewed", "archived"):
            raise RegistryConflictError(
                f"Cannot delete results from a '{entry.status}' entry. Record integrity requires preserving completed records."
            )
        rid = result_rec.id
        await db.delete(result_rec)
        await db.commit()
        return {"status": "deleted", "id": rid}

    @staticmethod
    async def get_result_or_404(db: AsyncSession, result_id: str) -> ExperimentResultRecord:
        rec = await db.get(ExperimentResultRecord, result_id)
        if not rec:
            raise RegistryNotFoundError(f"Experiment result '{result_id}' not found.")
        return rec
