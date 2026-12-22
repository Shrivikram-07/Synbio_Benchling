"""Append-only immutable audit ledger service for inventory transactions."""
import re
import uuid
from typing import Dict, List, Optional, Set

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import utcnow
from app.models.inventory_location import InventoryLocationRecord
from app.models.inventory_transaction import InventoryTransactionRecord
from app.models.sample import SampleRecord
from app.schemas.inventory_transaction import InventoryTransactionDTO


class InventoryTransactionService:
    @staticmethod
    async def next_code(db: AsyncSession) -> str:
        from app.core.code_lock import acquire_code_lock
        await acquire_code_lock(db, "TXN")
        existing = (
            await db.execute(select(InventoryTransactionRecord.transaction_code))
        ).scalars().all()
        rx = re.compile(r"^TXN-(\d+)$")
        max_n = 0
        for code in existing:
            m = rx.match(code or "")
            if m:
                max_n = max(max_n, int(m.group(1)))
        return f"TXN-{max_n + 1:05d}"

    @staticmethod
    async def record(
        db: AsyncSession,
        *,
        organization_id: str,
        project_id: str,
        sample_id: str,
        transaction_type: str,
        quantity_before: float,
        quantity_change: float,
        quantity_after: float,
        quantity_unit: str,
        performed_by: str,
        source_location_id: Optional[str] = None,
        destination_location_id: Optional[str] = None,
        concentration_before: Optional[float] = None,
        concentration_after: Optional[float] = None,
        notes: Optional[str] = None,
        related_notebook_entry_id: Optional[str] = None,
        transaction_metadata: Optional[dict] = None,
    ) -> InventoryTransactionRecord:
        """Append an immutable transaction record (must be committed inside the caller's DB transaction)."""
        if quantity_before < 0 or quantity_after < 0:
            raise ValueError("Transaction balances cannot be negative.")
        txn = InventoryTransactionRecord(
            id=f"txn_{uuid.uuid4().hex[:12]}",
            transaction_code=await InventoryTransactionService.next_code(db),
            organization_id=organization_id,
            project_id=project_id,
            sample_id=sample_id,
            transaction_type=transaction_type,
            source_location_id=source_location_id,
            destination_location_id=destination_location_id,
            quantity_before=round(float(quantity_before), 6),
            quantity_change=round(float(quantity_change), 6),
            quantity_after=round(float(quantity_after), 6),
            quantity_unit=quantity_unit,
            concentration_before=concentration_before,
            concentration_after=concentration_after,
            notes=notes,
            related_notebook_entry_id=related_notebook_entry_id,
            performed_by=performed_by,
            transaction_metadata=transaction_metadata or {},
            created_at=utcnow(),
        )
        db.add(txn)
        await db.flush()
        return txn

    @staticmethod
    async def hydrate_many(
        db: AsyncSession,
        txns: List[InventoryTransactionRecord],
    ) -> List[InventoryTransactionDTO]:
        if not txns:
            return []
        sample_ids: Set[str] = {t.sample_id for t in txns}
        loc_ids: Set[str] = set()
        for t in txns:
            if t.source_location_id:
                loc_ids.add(t.source_location_id)
            if t.destination_location_id:
                loc_ids.add(t.destination_location_id)

        sample_map: Dict[str, SampleRecord] = {}
        if sample_ids:
            rows = (
                await db.execute(select(SampleRecord).where(SampleRecord.id.in_(sample_ids)))
            ).scalars().all()
            sample_map = {r.id: r for r in rows}

        loc_map: Dict[str, InventoryLocationRecord] = {}
        if loc_ids:
            lrows = (
                await db.execute(
                    select(InventoryLocationRecord).where(InventoryLocationRecord.id.in_(loc_ids))
                )
            ).scalars().all()
            loc_map = {r.id: r for r in lrows}

        return [
            InventoryTransactionDTO(
                id=t.id,
                transaction_code=t.transaction_code,
                organization_id=t.organization_id,
                project_id=t.project_id,
                sample_id=t.sample_id,
                sample_code=sample_map[t.sample_id].sample_code if t.sample_id in sample_map else None,
                sample_name=sample_map[t.sample_id].name if t.sample_id in sample_map else None,
                transaction_type=t.transaction_type,
                source_location_id=t.source_location_id,
                source_location_name=loc_map[t.source_location_id].name if t.source_location_id in loc_map else None,
                destination_location_id=t.destination_location_id,
                destination_location_name=loc_map[t.destination_location_id].name if t.destination_location_id in loc_map else None,
                quantity_before=t.quantity_before,
                quantity_change=t.quantity_change,
                quantity_after=t.quantity_after,
                quantity_unit=t.quantity_unit,
                concentration_before=t.concentration_before,
                concentration_after=t.concentration_after,
                notes=t.notes,
                related_notebook_entry_id=t.related_notebook_entry_id,
                performed_by=t.performed_by,
                transaction_metadata=t.transaction_metadata or {},
                created_at=t.created_at,
            )
            for t in txns
        ]
