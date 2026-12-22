"""
Physical sample & atomic inventory operations service.

Guarantees:
- Never duplicates canonical DNA sequences (pins exact sequence_versions revision).
- Atomic quantity deductions via conditional UPDATE (... WHERE quantity >= :amount)
  to prevent race conditions and negative balances on both SQLite and PostgreSQL.
- Every physical creation, movement, aliquot, consumption, reservation, and status
  change writes an immutable inventory_transactions audit entry in the same DB transaction.
"""
import re
import uuid
from datetime import datetime
from typing import Dict, List, Optional, Set, Tuple

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import list_accessible_project_ids, require_project_access, utcnow
from app.models.db_models import (
    ProjectRecord,
    RegistryEntityRecord,
    SequenceRecord,
    SequenceVersionRecord,
)
from app.models.inventory_location import InventoryLocationRecord
from app.models.inventory_transaction import InventoryTransactionRecord
from app.models.notebook import NotebookEntityLinkRecord, NotebookEntryRecord
from app.models.sample import SampleRecord
from app.schemas.inventory_transaction import InventorySummaryDTO, InventoryTransactionDTO
from app.schemas.sample import (
    SampleAliquotRequest,
    SampleConsumeRequest,
    SampleCreate,
    SampleDetailDTO,
    SampleListResponse,
    SampleMoveRequest,
    SampleSummaryDTO,
    SampleUpdate,
    VALID_SAMPLE_STATUS_TRANSITIONS,
)
from app.services.inventory_location_service import InventoryLocationService
from app.services.inventory_transaction_service import InventoryTransactionService
from app.services.registry_service import (
    RegistryConflictError,
    RegistryError,
    RegistryNotFoundError,
    RegistryService,
)

LOW_QUANTITY_THRESHOLD = 10.0


class SampleService:
    @staticmethod
    async def _next_code(db: AsyncSession) -> str:
        from app.core.code_lock import acquire_code_lock
        await acquire_code_lock(db, "SMP")
        existing = (await db.execute(select(SampleRecord.sample_code))).scalars().all()
        rx = re.compile(r"^SMP-(\d+)$")
        max_n = 0
        for code in existing:
            m = rx.match(code or "")
            if m:
                max_n = max(max_n, int(m.group(1)))
        return f"SMP-{max_n + 1:05d}"

    @staticmethod
    async def resolve_sample(db: AsyncSession, identifier: str) -> Optional[SampleRecord]:
        clean = identifier.strip()
        row = await db.get(SampleRecord, clean)
        if row:
            return row
        return (
            await db.execute(
                select(SampleRecord).where(func.upper(SampleRecord.sample_code) == clean.upper())
            )
        ).scalar_one_or_none()

    @staticmethod
    async def _resolve_notebook_ref(
        db: AsyncSession,
        entry_identifier: Optional[str],
        project_id: str,
    ) -> Optional[str]:
        if not entry_identifier:
            return None
        clean = entry_identifier.strip()
        row = await db.get(NotebookEntryRecord, clean)
        if not row:
            row = (
                await db.execute(
                    select(NotebookEntryRecord).where(
                        func.upper(NotebookEntryRecord.entry_code) == clean.upper()
                    )
                )
            ).scalar_one_or_none()
        if not row:
            raise RegistryNotFoundError(f"Notebook entry '{entry_identifier}' not found.")
        if row.project_id != project_id:
            raise RegistryError("Related notebook entry must belong to the same project.")
        return row.id

    @staticmethod
    async def _pin_sequence_revision(
        db: AsyncSession,
        registry_entity: Optional[RegistryEntityRecord],
        explicit_sequence_id: Optional[str],
        explicit_rev_num: Optional[int],
    ) -> Tuple[Optional[str], Optional[str], Optional[int]]:
        seq_id = explicit_sequence_id or (registry_entity.sequence_id if registry_entity else None)
        if not seq_id:
            return None, None, None
        seq = await db.get(SequenceRecord, seq_id)
        if not seq:
            raise RegistryNotFoundError(f"Sequence '{seq_id}' not found.")

        if explicit_rev_num is not None:
            ver = (
                await db.execute(
                    select(SequenceVersionRecord).where(
                        SequenceVersionRecord.sequence_id == seq.id,
                        SequenceVersionRecord.version_number == explicit_rev_num,
                    )
                )
            ).scalar_one_or_none()
            if not ver:
                raise RegistryNotFoundError(f"Sequence '{seq.id}' has no revision v{explicit_rev_num}.")
            return seq.id, ver.id, ver.version_number

        # Prefer entity's pinned version if matching, otherwise pin latest known revision
        if (
            registry_entity
            and registry_entity.sequence_id == seq.id
            and registry_entity.sequence_version_id
        ):
            return (
                seq.id,
                registry_entity.sequence_version_id,
                registry_entity.sequence_version_number,
            )

        latest = (
            await db.execute(
                select(SequenceVersionRecord)
                .where(SequenceVersionRecord.sequence_id == seq.id)
                .order_by(SequenceVersionRecord.version_number.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if latest:
            return seq.id, latest.id, latest.version_number
        return seq.id, None, None

    @staticmethod
    async def _hydrate_summaries(db: AsyncSession, rows: List[SampleRecord]) -> List[SampleSummaryDTO]:
        if not rows:
            return []
        ent_ids: Set[str] = {r.registry_entity_id for r in rows if r.registry_entity_id}
        loc_ids: Set[str] = {r.current_location_id for r in rows if r.current_location_id}
        parent_ids: Set[str] = {r.parent_sample_id for r in rows if r.parent_sample_id}

        ent_map: Dict[str, RegistryEntityRecord] = {}
        if ent_ids:
            erows = (
                await db.execute(select(RegistryEntityRecord).where(RegistryEntityRecord.id.in_(ent_ids)))
            ).scalars().all()
            ent_map = {e.id: e for e in erows}

        loc_map: Dict[str, InventoryLocationRecord] = {}
        if loc_ids:
            lrows = (
                await db.execute(select(InventoryLocationRecord).where(InventoryLocationRecord.id.in_(loc_ids)))
            ).scalars().all()
            loc_map = {l.id: l for l in lrows}

        parent_map: Dict[str, str] = {}
        if parent_ids:
            prows = (
                await db.execute(
                    select(SampleRecord.id, SampleRecord.sample_code).where(SampleRecord.id.in_(parent_ids))
                )
            ).all()
            parent_map = {pid: code for pid, code in prows}

        return [
            SampleSummaryDTO(
                id=r.id,
                sample_code=r.sample_code,
                organization_id=r.organization_id,
                project_id=r.project_id,
                registry_entity_id=r.registry_entity_id,
                registry_code=ent_map[r.registry_entity_id].registry_id if r.registry_entity_id in ent_map else None,
                registry_name=ent_map[r.registry_entity_id].name if r.registry_entity_id in ent_map else None,
                sequence_id=r.sequence_id,
                sequence_revision_id=r.sequence_revision_id,
                sequence_revision_number=r.sequence_revision_number,
                sample_type=r.sample_type,
                name=r.name,
                description=r.description,
                current_location_id=r.current_location_id,
                location_code=loc_map[r.current_location_id].location_code if r.current_location_id in loc_map else None,
                location_name=loc_map[r.current_location_id].name if r.current_location_id in loc_map else None,
                quantity=r.quantity,
                quantity_unit=r.quantity_unit,
                concentration=r.concentration,
                concentration_unit=r.concentration_unit,
                volume=r.volume,
                volume_unit=r.volume_unit,
                purity=r.purity,
                storage_temperature_c=r.storage_temperature_c,
                status=r.status,
                parent_sample_id=r.parent_sample_id,
                parent_sample_code=parent_map.get(r.parent_sample_id) if r.parent_sample_id else None,
                sample_metadata=r.sample_metadata or {},
                created_by=r.created_by,
                created_at=r.created_at,
                updated_at=r.updated_at,
            )
            for r in rows
        ]

    @staticmethod
    async def list_samples(
        db: AsyncSession,
        user_id: str,
        project_id: Optional[str] = None,
        sample_type: Optional[str] = None,
        status: Optional[str] = None,
        registry_entity: Optional[str] = None,
        location_id: Optional[str] = None,
        created_by: Optional[str] = None,
        q: Optional[str] = None,
        created_after: Optional[datetime] = None,
        created_before: Optional[datetime] = None,
        sort: str = "updated_desc",
        limit: int = 25,
        offset: int = 0,
    ) -> SampleListResponse:
        if project_id:
            await require_project_access(db, user_id, project_id, min_role="viewer")
            filters = [SampleRecord.project_id == project_id]
        else:
            accessible = await list_accessible_project_ids(db, user_id)
            if not accessible:
                return SampleListResponse(total=0, offset=offset, limit=limit, items=[])
            filters = [SampleRecord.project_id.in_(accessible)]

        if sample_type:
            filters.append(SampleRecord.sample_type == sample_type)
        if status:
            filters.append(SampleRecord.status == status)
        if created_by:
            filters.append(SampleRecord.created_by == created_by)
        if created_after:
            filters.append(SampleRecord.created_at >= created_after)
        if created_before:
            filters.append(SampleRecord.created_at <= created_before)
        if registry_entity:
            ent = await RegistryService.resolve_entity(db, registry_entity)
            if not ent:
                return SampleListResponse(total=0, offset=offset, limit=limit, items=[])
            filters.append(SampleRecord.registry_entity_id == ent.id)
        if location_id:
            loc = await InventoryLocationService.resolve_location(db, location_id)
            if not loc:
                return SampleListResponse(total=0, offset=offset, limit=limit, items=[])
            filters.append(SampleRecord.current_location_id == loc.id)
        if q and q.strip():
            pat = f"%{q.strip()}%"
            filters.append(
                SampleRecord.sample_code.ilike(pat)
                | SampleRecord.name.ilike(pat)
                | SampleRecord.description.ilike(pat)
            )

        total = int((await db.execute(select(func.count(SampleRecord.id)).where(*filters))).scalar() or 0)
        order_col = {
            "updated_desc": SampleRecord.updated_at.desc(),
            "created_desc": SampleRecord.created_at.desc(),
            "name_asc": SampleRecord.name.asc(),
            "quantity_asc": SampleRecord.quantity.asc(),
            "quantity_desc": SampleRecord.quantity.desc(),
        }.get(sort, SampleRecord.updated_at.desc())

        rows = (
            await db.execute(
                select(SampleRecord)
                .where(*filters)
                .order_by(order_col, SampleRecord.sample_code.desc())
                .offset(max(0, offset))
                .limit(max(1, min(100, limit)))
            )
        ).scalars().all()
        items = await SampleService._hydrate_summaries(db, rows)
        return SampleListResponse(total=total, offset=offset, limit=limit, items=items)

    @staticmethod
    async def get_detail(db: AsyncSession, sample: SampleRecord) -> SampleDetailDTO:
        summary = (await SampleService._hydrate_summaries(db, [sample]))[0]
        children_rows = (
            await db.execute(
                select(SampleRecord)
                .where(SampleRecord.parent_sample_id == sample.id)
                .order_by(SampleRecord.created_at.asc())
            )
        ).scalars().all()
        children = await SampleService._hydrate_summaries(db, children_rows)

        txn_count = int(
            (
                await db.execute(
                    select(func.count(InventoryTransactionRecord.id)).where(
                        InventoryTransactionRecord.sample_id == sample.id
                    )
                )
            ).scalar()
            or 0
        )

        # Linked notebook entries (via direct notebook_entity_links.sample_id OR transactions)
        linked_entries_map: Dict[str, Dict] = {}
        link_rows = (
            await db.execute(
                select(NotebookEntryRecord)
                .join(NotebookEntityLinkRecord, NotebookEntityLinkRecord.entry_id == NotebookEntryRecord.id)
                .where(NotebookEntityLinkRecord.sample_id == sample.id)
            )
        ).scalars().all()
        for e in link_rows:
            linked_entries_map[e.id] = {
                "id": e.id,
                "entry_code": e.entry_code,
                "title": e.title,
                "status": e.status,
                "entry_type": e.entry_type,
                "source": "link",
            }
        txn_entry_rows = (
            await db.execute(
                select(NotebookEntryRecord)
                .join(
                    InventoryTransactionRecord,
                    InventoryTransactionRecord.related_notebook_entry_id == NotebookEntryRecord.id,
                )
                .where(InventoryTransactionRecord.sample_id == sample.id)
            )
        ).scalars().all()
        for e in txn_entry_rows:
            if e.id not in linked_entries_map:
                linked_entries_map[e.id] = {
                    "id": e.id,
                    "entry_code": e.entry_code,
                    "title": e.title,
                    "status": e.status,
                    "entry_type": e.entry_type,
                    "source": "transaction",
                }

        return SampleDetailDTO(
            **summary.model_dump(),
            child_aliquots=children,
            linked_notebook_entries=list(linked_entries_map.values()),
            transaction_count=txn_count,
        )

    @staticmethod
    async def create_sample(
        db: AsyncSession,
        payload: SampleCreate,
        user_id: str,
    ) -> SampleDetailDTO:
        await require_project_access(db, user_id, payload.project_id, min_role="researcher")
        proj = await db.get(ProjectRecord, payload.project_id)
        if not proj:
            raise RegistryNotFoundError(f"Project '{payload.project_id}' not found.")
        org_id = proj.organization_id or (await RegistryService.ensure_default_organization(db)).id

        ent = None
        if payload.registry_entity_id:
            ent = await RegistryService.resolve_entity(db, payload.registry_entity_id)
            if not ent:
                raise RegistryNotFoundError(f"Registry entity '{payload.registry_entity_id}' not found.")
            if ent.project_id and ent.project_id != proj.id:
                raise RegistryError("Linked Registry entity must belong to the same project.")

        parent_id = None
        if payload.parent_sample_id:
            parent = await SampleService.resolve_sample(db, payload.parent_sample_id)
            if not parent:
                raise RegistryNotFoundError(f"Parent sample '{payload.parent_sample_id}' not found.")
            if parent.project_id != proj.id:
                raise RegistryError("Parent sample must belong to the same project.")
            parent_id = parent.id

        loc_id = None
        if payload.current_location_id:
            loc = await InventoryLocationService.resolve_location(db, payload.current_location_id)
            if not loc:
                raise RegistryNotFoundError(f"Location '{payload.current_location_id}' not found.")
            if loc.project_id != proj.id:
                raise RegistryError("Storage location must belong to the same project.")
            if loc.status != "active":
                raise RegistryConflictError(f"Location '{loc.location_code}' is not active.")
            loc_id = loc.id

        nb_id = await SampleService._resolve_notebook_ref(db, payload.related_notebook_entry_id, proj.id)
        seq_id, seq_rev_id, seq_rev_num = await SampleService._pin_sequence_revision(
            db, ent, payload.sequence_id, payload.sequence_revision_number
        )
        if seq_id:
            seq_check = await db.get(SequenceRecord, seq_id)
            if seq_check and (seq_check.project_id or "default_project") != proj.id:
                raise RegistryError("Linked sequence must belong to the same project.")

        now = utcnow()
        sample = SampleRecord(
            id=f"smp_{uuid.uuid4().hex[:12]}",
            sample_code=await SampleService._next_code(db),
            organization_id=org_id,
            project_id=proj.id,
            registry_entity_id=ent.id if ent else None,
            sequence_id=seq_id,
            sequence_revision_id=seq_rev_id,
            sequence_revision_number=seq_rev_num,
            sample_type=payload.sample_type,
            name=payload.name.strip(),
            description=payload.description,
            current_location_id=loc_id,
            quantity=round(float(payload.quantity), 6),
            quantity_unit=payload.quantity_unit.strip(),
            concentration=payload.concentration,
            concentration_unit=payload.concentration_unit,
            volume=payload.volume,
            volume_unit=payload.volume_unit,
            purity=payload.purity,
            storage_temperature_c=payload.storage_temperature_c,
            status="depleted" if payload.quantity == 0 else "available",
            parent_sample_id=parent_id,
            sample_metadata=payload.sample_metadata or {},
            created_by=user_id,
            created_at=now,
            updated_at=now,
        )
        db.add(sample)
        await db.flush()

        await InventoryTransactionService.record(
            db,
            organization_id=org_id,
            project_id=proj.id,
            sample_id=sample.id,
            transaction_type="sample_created",
            destination_location_id=loc_id,
            quantity_before=0.0,
            quantity_change=sample.quantity,
            quantity_after=sample.quantity,
            quantity_unit=sample.quantity_unit,
            concentration_before=None,
            concentration_after=sample.concentration,
            notes=f"Registered sample {sample.sample_code}",
            related_notebook_entry_id=nb_id,
            performed_by=user_id,
        )
        await db.commit()
        await db.refresh(sample)
        return await SampleService.get_detail(db, sample)

    @staticmethod
    async def update_sample(
        db: AsyncSession,
        sample: SampleRecord,
        payload: SampleUpdate,
        user_id: str,
    ) -> SampleDetailDTO:
        if sample.status in ("discarded", "archived"):
            raise RegistryConflictError(f"Cannot edit a '{sample.status}' sample.")

        updates = payload.model_dump(exclude_unset=True)
        conc_before = sample.concentration
        for field in (
            "name", "description", "sample_type", "concentration",
            "concentration_unit", "volume", "volume_unit", "purity",
            "storage_temperature_c", "sample_metadata",
        ):
            if field in updates:
                val = updates[field]
                if field == "name" and val is not None:
                    val = val.strip()
                setattr(sample, field, val)

        sample.updated_at = utcnow()
        if "concentration" in updates and updates["concentration"] != conc_before:
            await InventoryTransactionService.record(
                db,
                organization_id=sample.organization_id,
                project_id=sample.project_id,
                sample_id=sample.id,
                transaction_type="concentration_updated",
                quantity_before=sample.quantity,
                quantity_change=0.0,
                quantity_after=sample.quantity,
                quantity_unit=sample.quantity_unit,
                concentration_before=conc_before,
                concentration_after=sample.concentration,
                notes=payload.notes or "Concentration updated",
                performed_by=user_id,
            )
        await db.commit()
        await db.refresh(sample)
        return await SampleService.get_detail(db, sample)

    @staticmethod
    async def change_status(
        db: AsyncSession,
        sample: SampleRecord,
        new_status: str,
        user_id: str,
        notes: Optional[str] = None,
        related_notebook_entry_id: Optional[str] = None,
    ) -> SampleDetailDTO:
        allowed = VALID_SAMPLE_STATUS_TRANSITIONS.get(sample.status, set())
        if new_status not in allowed:
            raise RegistryError(f"Invalid sample status transition: '{sample.status}' -> '{new_status}'.")
        if new_status == sample.status:
            return await SampleService.get_detail(db, sample)

        nb_id = await SampleService._resolve_notebook_ref(db, related_notebook_entry_id, sample.project_id)
        old_status = sample.status
        sample.status = new_status
        sample.updated_at = utcnow()

        txn_type = {
            "reserved": "reserved",
            "available": "reservation_released" if old_status == "reserved" else "quantity_adjusted",
            "depleted": "marked_depleted",
            "contaminated": "marked_contaminated",
            "discarded": "discarded",
            "archived": "archived",
        }.get(new_status, "quantity_adjusted")

        await InventoryTransactionService.record(
            db,
            organization_id=sample.organization_id,
            project_id=sample.project_id,
            sample_id=sample.id,
            transaction_type=txn_type,
            source_location_id=sample.current_location_id,
            destination_location_id=sample.current_location_id,
            quantity_before=sample.quantity,
            quantity_change=0.0,
            quantity_after=sample.quantity,
            quantity_unit=sample.quantity_unit,
            notes=notes or f"Status changed: {old_status} -> {new_status}",
            related_notebook_entry_id=nb_id,
            performed_by=user_id,
        )
        await db.commit()
        await db.refresh(sample)
        return await SampleService.get_detail(db, sample)

    @staticmethod
    async def move_sample(
        db: AsyncSession,
        sample: SampleRecord,
        payload: SampleMoveRequest,
        user_id: str,
    ) -> Tuple[SampleDetailDTO, InventoryTransactionDTO]:
        if sample.status in ("discarded", "archived"):
            raise RegistryConflictError(f"Cannot move a '{sample.status}' sample.")

        dest_id = None
        if payload.destination_location_id:
            dest = await InventoryLocationService.resolve_location(db, payload.destination_location_id)
            if not dest:
                raise RegistryNotFoundError(f"Destination location '{payload.destination_location_id}' not found.")
            if dest.project_id != sample.project_id:
                raise RegistryError("Destination location must belong to the same project.")
            if dest.status != "active":
                raise RegistryConflictError(f"Destination location '{dest.location_code}' is not active.")
            dest_id = dest.id

        nb_id = await SampleService._resolve_notebook_ref(db, payload.related_notebook_entry_id, sample.project_id)
        src_id = sample.current_location_id
        sample.current_location_id = dest_id
        sample.updated_at = utcnow()

        txn = await InventoryTransactionService.record(
            db,
            organization_id=sample.organization_id,
            project_id=sample.project_id,
            sample_id=sample.id,
            transaction_type="moved",
            source_location_id=src_id,
            destination_location_id=dest_id,
            quantity_before=sample.quantity,
            quantity_change=0.0,
            quantity_after=sample.quantity,
            quantity_unit=sample.quantity_unit,
            notes=payload.notes or "Sample moved",
            related_notebook_entry_id=nb_id,
            performed_by=user_id,
        )
        await db.commit()
        await db.refresh(sample)
        return (
            await SampleService.get_detail(db, sample),
            (await InventoryTransactionService.hydrate_many(db, [txn]))[0],
        )

    @staticmethod
    async def _atomic_deduct(
        db: AsyncSession,
        sample: SampleRecord,
        amount: float,
    ) -> Tuple[float, float]:
        """
        Atomically deduct `amount` from `sample.quantity` at the SQL level so
        concurrent requests cannot produce negative balances.
        """
        if amount <= 0:
            raise RegistryError("Deduction quantity must be positive.")

        before = float(sample.quantity)
        sample_id = sample.id
        sample_code = sample.sample_code
        stmt = (
            update(SampleRecord)
            .where(
                SampleRecord.id == sample_id,
                SampleRecord.quantity >= amount,
                SampleRecord.status.notin_(["discarded", "archived", "contaminated"]),
            )
            .values(
                quantity=SampleRecord.quantity - amount,
                updated_at=utcnow(),
            )
        )
        res = await db.execute(stmt)
        if res.rowcount != 1:
            await db.rollback()
            raise RegistryConflictError(
                f"Insufficient quantity or unavailable status on sample '{sample_code}'."
            )
        # Read authoritative persisted balance
        after = float(
            (await db.execute(select(SampleRecord.quantity).where(SampleRecord.id == sample_id))).scalar_one()
        )
        if after < 0:
            await db.rollback()
            raise RegistryConflictError("Negative inventory balance prevented.")
        sample.quantity = round(after, 6)
        if abs(sample.quantity) < 1e-9:
            sample.quantity = 0.0
            sample.status = "depleted"
            await db.execute(
                update(SampleRecord).where(SampleRecord.id == sample_id).values(quantity=0.0, status="depleted")
            )
        return round(before, 6), round(sample.quantity, 6)

    @staticmethod
    async def consume_sample(
        db: AsyncSession,
        sample: SampleRecord,
        payload: SampleConsumeRequest,
        user_id: str,
    ) -> Tuple[SampleDetailDTO, InventoryTransactionDTO]:
        if sample.status in ("discarded", "archived", "contaminated"):
            raise RegistryConflictError(f"Cannot consume a '{sample.status}' sample.")
        if payload.unit and payload.unit.strip() != sample.quantity_unit:
            raise RegistryError(
                f"Unit mismatch: sample uses '{sample.quantity_unit}', got '{payload.unit}'."
            )

        nb_id = await SampleService._resolve_notebook_ref(db, payload.related_notebook_entry_id, sample.project_id)
        before, after = await SampleService._atomic_deduct(db, sample, float(payload.quantity))

        txn = await InventoryTransactionService.record(
            db,
            organization_id=sample.organization_id,
            project_id=sample.project_id,
            sample_id=sample.id,
            transaction_type="consumed",
            source_location_id=sample.current_location_id,
            quantity_before=before,
            quantity_change=-round(float(payload.quantity), 6),
            quantity_after=after,
            quantity_unit=sample.quantity_unit,
            notes=payload.notes or "Sample consumed",
            related_notebook_entry_id=nb_id,
            performed_by=user_id,
        )
        await db.commit()
        await db.refresh(sample)
        return (
            await SampleService.get_detail(db, sample),
            (await InventoryTransactionService.hydrate_many(db, [txn]))[0],
        )

    @staticmethod
    async def aliquot_sample(
        db: AsyncSession,
        parent: SampleRecord,
        payload: SampleAliquotRequest,
        user_id: str,
    ) -> Tuple[SampleDetailDTO, SampleDetailDTO]:
        if parent.status in ("discarded", "archived", "contaminated"):
            raise RegistryConflictError(f"Cannot aliquot a '{parent.status}' sample.")
        unit = (payload.aliquot_unit or parent.quantity_unit).strip()
        if unit != parent.quantity_unit:
            raise RegistryError(
                f"Unit mismatch: parent sample uses '{parent.quantity_unit}', got '{unit}'."
            )

        dest_id = parent.current_location_id
        if payload.destination_location_id:
            dest = await InventoryLocationService.resolve_location(db, payload.destination_location_id)
            if not dest:
                raise RegistryNotFoundError(f"Destination location '{payload.destination_location_id}' not found.")
            if dest.project_id != parent.project_id:
                raise RegistryError("Destination location must belong to the same project.")
            if dest.status != "active":
                raise RegistryConflictError(f"Destination location '{dest.location_code}' is not active.")
            dest_id = dest.id

        nb_id = await SampleService._resolve_notebook_ref(db, payload.related_notebook_entry_id, parent.project_id)
        before, after = await SampleService._atomic_deduct(db, parent, float(payload.aliquot_quantity))

        now = utcnow()
        child = SampleRecord(
            id=f"smp_{uuid.uuid4().hex[:12]}",
            sample_code=await SampleService._next_code(db),
            organization_id=parent.organization_id,
            project_id=parent.project_id,
            registry_entity_id=parent.registry_entity_id,
            sequence_id=parent.sequence_id,
            sequence_revision_id=parent.sequence_revision_id,
            sequence_revision_number=parent.sequence_revision_number,
            sample_type=parent.sample_type,
            name=payload.aliquot_name.strip(),
            description=f"Aliquot derived from {parent.sample_code}",
            current_location_id=dest_id,
            quantity=round(float(payload.aliquot_quantity), 6),
            quantity_unit=unit,
            concentration=parent.concentration,
            concentration_unit=parent.concentration_unit,
            purity=parent.purity,
            storage_temperature_c=parent.storage_temperature_c,
            status="available",
            parent_sample_id=parent.id,
            sample_metadata=dict(parent.sample_metadata or {}),
            created_by=user_id,
            created_at=now,
            updated_at=now,
        )
        db.add(child)
        await db.flush()

        # Parent deduction transaction
        await InventoryTransactionService.record(
            db,
            organization_id=parent.organization_id,
            project_id=parent.project_id,
            sample_id=parent.id,
            transaction_type="aliquoted",
            source_location_id=parent.current_location_id,
            destination_location_id=dest_id,
            quantity_before=before,
            quantity_change=-round(float(payload.aliquot_quantity), 6),
            quantity_after=after,
            quantity_unit=unit,
            notes=payload.notes or f"Created aliquot {child.sample_code}",
            related_notebook_entry_id=nb_id,
            performed_by=user_id,
            transaction_metadata={"child_sample_id": child.id, "child_sample_code": child.sample_code},
        )
        # Child creation transaction
        await InventoryTransactionService.record(
            db,
            organization_id=child.organization_id,
            project_id=child.project_id,
            sample_id=child.id,
            transaction_type="sample_created",
            source_location_id=parent.current_location_id,
            destination_location_id=dest_id,
            quantity_before=0.0,
            quantity_change=child.quantity,
            quantity_after=child.quantity,
            quantity_unit=unit,
            concentration_after=child.concentration,
            notes=payload.notes or f"Derived aliquot from {parent.sample_code}",
            related_notebook_entry_id=nb_id,
            performed_by=user_id,
            transaction_metadata={"parent_sample_id": parent.id, "parent_sample_code": parent.sample_code},
        )
        await db.commit()
        await db.refresh(parent)
        await db.refresh(child)
        return (
            await SampleService.get_detail(db, parent),
            await SampleService.get_detail(db, child),
        )

    @staticmethod
    async def list_samples_for_entity(
        db: AsyncSession,
        entity_id: str,
    ) -> List[Dict]:
        rows = (
            await db.execute(
                select(SampleRecord)
                .where(SampleRecord.registry_entity_id == entity_id)
                .order_by(SampleRecord.created_at.desc())
            )
        ).scalars().all()
        summaries = await SampleService._hydrate_summaries(db, rows)
        return [
            {
                "id": s.id,
                "sample_code": s.sample_code,
                "name": s.name,
                "sample_type": s.sample_type,
                "status": s.status,
                "quantity": s.quantity,
                "quantity_unit": s.quantity_unit,
                "location_code": s.location_code,
                "location_name": s.location_name,
                "sequence_revision_number": s.sequence_revision_number,
            }
            for s in summaries
        ]

    @staticmethod
    async def get_summary(
        db: AsyncSession,
        user_id: str,
        project_id: Optional[str] = None,
        low_quantity_threshold: float = LOW_QUANTITY_THRESHOLD,
    ) -> InventorySummaryDTO:
        if project_id:
            await require_project_access(db, user_id, project_id, min_role="viewer")
            proj_ids = [project_id]
        else:
            proj_ids = await list_accessible_project_ids(db, user_id)

        if not proj_ids:
            return InventorySummaryDTO(
                total_samples=0, available_samples=0, reserved_samples=0,
                depleted_samples=0, contaminated_samples=0, discarded_samples=0,
                archived_samples=0, total_locations=0,
            )

        status_counts = dict(
            (
                await db.execute(
                    select(SampleRecord.status, func.count(SampleRecord.id))
                    .where(SampleRecord.project_id.in_(proj_ids))
                    .group_by(SampleRecord.status)
                )
            ).all()
        )
        type_counts = dict(
            (
                await db.execute(
                    select(SampleRecord.sample_type, func.count(SampleRecord.id))
                    .where(SampleRecord.project_id.in_(proj_ids))
                    .group_by(SampleRecord.sample_type)
                )
            ).all()
        )
        total_locs = int(
            (
                await db.execute(
                    select(func.count(InventoryLocationRecord.id)).where(
                        InventoryLocationRecord.project_id.in_(proj_ids),
                        InventoryLocationRecord.status == "active",
                    )
                )
            ).scalar()
            or 0
        )
        low_rows = (
            await db.execute(
                select(SampleRecord)
                .where(
                    SampleRecord.project_id.in_(proj_ids),
                    SampleRecord.status.in_(["available", "reserved"]),
                    SampleRecord.quantity > 0,
                    SampleRecord.quantity <= low_quantity_threshold,
                )
                .order_by(SampleRecord.quantity.asc())
                .limit(10)
            )
        ).scalars().all()
        low_warnings = [
            {
                "id": s.id,
                "sample_code": s.sample_code,
                "name": s.name,
                "quantity": s.quantity,
                "quantity_unit": s.quantity_unit,
                "threshold": low_quantity_threshold,
            }
            for s in low_rows
        ]
        loc_group = (
            await db.execute(
                select(InventoryLocationRecord.name, InventoryLocationRecord.location_code, func.count(SampleRecord.id))
                .join(SampleRecord, SampleRecord.current_location_id == InventoryLocationRecord.id)
                .where(SampleRecord.project_id.in_(proj_ids))
                .group_by(InventoryLocationRecord.id, InventoryLocationRecord.name, InventoryLocationRecord.location_code)
            )
        ).all()
        recent_txns = (
            await db.execute(
                select(InventoryTransactionRecord)
                .where(InventoryTransactionRecord.project_id.in_(proj_ids))
                .order_by(InventoryTransactionRecord.created_at.desc())
                .limit(15)
            )
        ).scalars().all()

        total_samples = sum(int(v) for v in status_counts.values())
        return InventorySummaryDTO(
            total_samples=total_samples,
            available_samples=int(status_counts.get("available", 0)),
            reserved_samples=int(status_counts.get("reserved", 0)),
            depleted_samples=int(status_counts.get("depleted", 0)),
            contaminated_samples=int(status_counts.get("contaminated", 0)),
            discarded_samples=int(status_counts.get("discarded", 0)),
            archived_samples=int(status_counts.get("archived", 0)),
            total_locations=total_locs,
            low_quantity_warnings=low_warnings,
            samples_by_type={k: int(v) for k, v in type_counts.items()},
            samples_by_location=[
                {"location_name": n, "location_code": c, "sample_count": int(cnt)}
                for n, c, cnt in loc_group
            ],
            recent_transactions=await InventoryTransactionService.hydrate_many(db, recent_txns),
        )
