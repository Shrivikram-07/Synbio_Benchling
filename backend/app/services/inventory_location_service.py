"""Service layer for hierarchical physical laboratory storage locations."""
import re
import uuid
from typing import Dict, List, Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import list_accessible_project_ids, require_project_access, utcnow
from app.models.db_models import ProjectRecord
from app.models.inventory_location import InventoryLocationRecord
from app.models.sample import SampleRecord
from app.schemas.inventory_location import (
    LocationCreate,
    LocationDTO,
    LocationTreeNodeDTO,
    LocationUpdate,
)
from app.services.registry_service import (
    RegistryConflictError,
    RegistryError,
    RegistryNotFoundError,
    RegistryService,
)

ACTIVE_SAMPLE_STATUSES = ("available", "reserved")


class InventoryLocationService:
    @staticmethod
    async def _next_code(db: AsyncSession) -> str:
        from app.core.code_lock import acquire_code_lock
        await acquire_code_lock(db, "LOC")
        existing = (
            await db.execute(select(InventoryLocationRecord.location_code))
        ).scalars().all()
        rx = re.compile(r"^LOC-(\d+)$")
        max_n = 0
        for code in existing:
            m = rx.match(code or "")
            if m:
                max_n = max(max_n, int(m.group(1)))
        return f"LOC-{max_n + 1:05d}"

    @staticmethod
    async def resolve_location(db: AsyncSession, identifier: str) -> Optional[InventoryLocationRecord]:
        clean = identifier.strip()
        row = await db.get(InventoryLocationRecord, clean)
        if row:
            return row
        return (
            await db.execute(
                select(InventoryLocationRecord).where(
                    func.upper(InventoryLocationRecord.location_code) == clean.upper()
                )
            )
        ).scalar_one_or_none()

    @staticmethod
    async def _would_create_cycle(db: AsyncSession, location_id: str, new_parent_id: Optional[str]) -> bool:
        if not new_parent_id:
            return False
        if new_parent_id == location_id:
            return True
        curr = new_parent_id
        seen = set()
        while curr:
            if curr == location_id:
                return True
            if curr in seen:
                return True
            seen.add(curr)
            parent = (
                await db.execute(
                    select(InventoryLocationRecord.parent_location_id).where(
                        InventoryLocationRecord.id == curr
                    )
                )
            ).scalar_one_or_none()
            curr = parent
        return False

    @staticmethod
    async def _hydrate_list(
        db: AsyncSession,
        rows: List[InventoryLocationRecord],
    ) -> List[LocationDTO]:
        if not rows:
            return []
        ids = [r.id for r in rows]
        parent_ids = {r.parent_location_id for r in rows if r.parent_location_id}
        parent_map: Dict[str, InventoryLocationRecord] = {}
        if parent_ids:
            prows = (
                await db.execute(
                    select(InventoryLocationRecord).where(InventoryLocationRecord.id.in_(parent_ids))
                )
            ).scalars().all()
            parent_map = {p.id: p for p in prows}

        child_counts = dict(
            (
                await db.execute(
                    select(InventoryLocationRecord.parent_location_id, func.count(InventoryLocationRecord.id))
                    .where(InventoryLocationRecord.parent_location_id.in_(ids))
                    .group_by(InventoryLocationRecord.parent_location_id)
                )
            ).all()
        )
        sample_counts = dict(
            (
                await db.execute(
                    select(SampleRecord.current_location_id, func.count(SampleRecord.id))
                    .where(SampleRecord.current_location_id.in_(ids))
                    .group_by(SampleRecord.current_location_id)
                )
            ).all()
        )

        return [
            LocationDTO(
                id=r.id,
                location_code=r.location_code,
                organization_id=r.organization_id,
                project_id=r.project_id,
                parent_location_id=r.parent_location_id,
                parent_location_code=parent_map[r.parent_location_id].location_code if r.parent_location_id in parent_map else None,
                parent_location_name=parent_map[r.parent_location_id].name if r.parent_location_id in parent_map else None,
                name=r.name,
                location_type=r.location_type,
                description=r.description,
                capacity=r.capacity,
                capacity_unit=r.capacity_unit,
                temperature_c=r.temperature_c,
                status=r.status,
                location_metadata=r.location_metadata or {},
                created_by=r.created_by,
                created_at=r.created_at,
                updated_at=r.updated_at,
                child_count=int(child_counts.get(r.id, 0)),
                sample_count=int(sample_counts.get(r.id, 0)),
            )
            for r in rows
        ]

    @staticmethod
    async def list_locations(
        db: AsyncSession,
        user_id: str,
        project_id: Optional[str] = None,
        status: Optional[str] = None,
        q: Optional[str] = None,
    ) -> List[LocationDTO]:
        if project_id:
            await require_project_access(db, user_id, project_id, min_role="viewer")
            filters = [InventoryLocationRecord.project_id == project_id]
        else:
            accessible = await list_accessible_project_ids(db, user_id)
            if not accessible:
                return []
            filters = [InventoryLocationRecord.project_id.in_(accessible)]
        if status:
            filters.append(InventoryLocationRecord.status == status)
        if q and q.strip():
            pat = f"%{q.strip()}%"
            filters.append(
                InventoryLocationRecord.name.ilike(pat)
                | InventoryLocationRecord.location_code.ilike(pat)
            )
        rows = (
            await db.execute(
                select(InventoryLocationRecord)
                .where(*filters)
                .order_by(InventoryLocationRecord.location_code.asc())
            )
        ).scalars().all()
        return await InventoryLocationService._hydrate_list(db, rows)

    @staticmethod
    async def get_tree(
        db: AsyncSession,
        user_id: str,
        project_id: Optional[str] = None,
    ) -> List[LocationTreeNodeDTO]:
        flat = await InventoryLocationService.list_locations(db, user_id, project_id=project_id)
        node_map: Dict[str, LocationTreeNodeDTO] = {
            item.id: LocationTreeNodeDTO(**item.model_dump(), children=[]) for item in flat
        }
        roots: List[LocationTreeNodeDTO] = []
        for node in node_map.values():
            if node.parent_location_id and node.parent_location_id in node_map:
                node_map[node.parent_location_id].children.append(node)
            else:
                roots.append(node)
        return roots

    @staticmethod
    async def get_location(db: AsyncSession, identifier: str, user_id: str) -> LocationDTO:
        loc = await InventoryLocationService.resolve_location(db, identifier)
        if not loc:
            raise RegistryNotFoundError(f"Location '{identifier}' not found.")
        await require_project_access(db, user_id, loc.project_id, min_role="viewer")
        return (await InventoryLocationService._hydrate_list(db, [loc]))[0]

    @staticmethod
    async def create_location(db: AsyncSession, payload: LocationCreate, user_id: str) -> LocationDTO:
        await require_project_access(db, user_id, payload.project_id, min_role="editor")
        proj = await db.get(ProjectRecord, payload.project_id)
        if not proj:
            raise RegistryNotFoundError(f"Project '{payload.project_id}' not found.")
        org_id = proj.organization_id or (await RegistryService.ensure_default_organization(db)).id

        parent_id = None
        if payload.parent_location_id:
            parent = await InventoryLocationService.resolve_location(db, payload.parent_location_id)
            if not parent:
                raise RegistryNotFoundError(f"Parent location '{payload.parent_location_id}' not found.")
            if parent.project_id != proj.id:
                raise RegistryError("Parent location must belong to the same project.")
            if parent.status != "active":
                raise RegistryConflictError("Cannot create a child location inside an inactive/decommissioned location.")
            parent_id = parent.id

        now = utcnow()
        rec = InventoryLocationRecord(
            id=f"loc_{uuid.uuid4().hex[:12]}",
            location_code=await InventoryLocationService._next_code(db),
            organization_id=org_id,
            project_id=proj.id,
            parent_location_id=parent_id,
            name=payload.name.strip(),
            location_type=payload.location_type,
            description=payload.description,
            capacity=payload.capacity,
            capacity_unit=payload.capacity_unit,
            temperature_c=payload.temperature_c,
            status="active",
            location_metadata=payload.location_metadata or {},
            created_by=user_id,
            created_at=now,
            updated_at=now,
        )
        db.add(rec)
        await db.commit()
        await db.refresh(rec)
        return (await InventoryLocationService._hydrate_list(db, [rec]))[0]

    @staticmethod
    async def update_location(
        db: AsyncSession,
        identifier: str,
        payload: LocationUpdate,
        user_id: str,
    ) -> LocationDTO:
        loc = await InventoryLocationService.resolve_location(db, identifier)
        if not loc:
            raise RegistryNotFoundError(f"Location '{identifier}' not found.")
        await require_project_access(db, user_id, loc.project_id, min_role="editor")

        updates = payload.model_dump(exclude_unset=True)
        for field in ("name", "location_type", "description", "capacity", "capacity_unit", "temperature_c", "location_metadata"):
            if field in updates:
                val = updates[field]
                if field == "name" and val is not None:
                    val = val.strip()
                setattr(loc, field, val)
        loc.updated_at = utcnow()
        await db.commit()
        await db.refresh(loc)
        return (await InventoryLocationService._hydrate_list(db, [loc]))[0]

    @staticmethod
    async def update_status(
        db: AsyncSession,
        identifier: str,
        new_status: str,
        user_id: str,
    ) -> LocationDTO:
        loc = await InventoryLocationService.resolve_location(db, identifier)
        if not loc:
            raise RegistryNotFoundError(f"Location '{identifier}' not found.")
        await require_project_access(db, user_id, loc.project_id, min_role="editor")

        if new_status in ("inactive", "decommissioned"):
            active_samples = int(
                (
                    await db.execute(
                        select(func.count(SampleRecord.id)).where(
                            SampleRecord.current_location_id == loc.id,
                            SampleRecord.status.in_(ACTIVE_SAMPLE_STATUSES),
                        )
                    )
                ).scalar()
                or 0
            )
            if active_samples > 0:
                raise RegistryConflictError(
                    f"Cannot set location '{loc.location_code}' to '{new_status}' while {active_samples} active sample(s) are stored here."
                )
            active_children = int(
                (
                    await db.execute(
                        select(func.count(InventoryLocationRecord.id)).where(
                            InventoryLocationRecord.parent_location_id == loc.id,
                            InventoryLocationRecord.status == "active",
                        )
                    )
                ).scalar()
                or 0
            )
            if active_children > 0:
                raise RegistryConflictError(
                    f"Cannot set location '{loc.location_code}' to '{new_status}' while {active_children} active child location(s) exist."
                )

        loc.status = new_status
        loc.updated_at = utcnow()
        await db.commit()
        await db.refresh(loc)
        return (await InventoryLocationService._hydrate_list(db, [loc]))[0]

    @staticmethod
    async def move_location(
        db: AsyncSession,
        identifier: str,
        new_parent_identifier: Optional[str],
        user_id: str,
    ) -> LocationDTO:
        loc = await InventoryLocationService.resolve_location(db, identifier)
        if not loc:
            raise RegistryNotFoundError(f"Location '{identifier}' not found.")
        await require_project_access(db, user_id, loc.project_id, min_role="editor")

        new_parent_id = None
        if new_parent_identifier:
            parent = await InventoryLocationService.resolve_location(db, new_parent_identifier)
            if not parent:
                raise RegistryNotFoundError(f"Parent location '{new_parent_identifier}' not found.")
            if parent.project_id != loc.project_id:
                raise RegistryError("Cannot move a location into a parent belonging to a different project.")
            if await InventoryLocationService._would_create_cycle(db, loc.id, parent.id):
                raise RegistryConflictError(
                    f"Moving '{loc.location_code}' under '{parent.location_code}' would create a circular hierarchy."
                )
            new_parent_id = parent.id

        loc.parent_location_id = new_parent_id
        loc.updated_at = utcnow()
        await db.commit()
        await db.refresh(loc)
        return (await InventoryLocationService._hydrate_list(db, [loc]))[0]

    @staticmethod
    async def list_children(db: AsyncSession, identifier: str, user_id: str) -> List[LocationDTO]:
        loc = await InventoryLocationService.resolve_location(db, identifier)
        if not loc:
            raise RegistryNotFoundError(f"Location '{identifier}' not found.")
        await require_project_access(db, user_id, loc.project_id, min_role="viewer")
        rows = (
            await db.execute(
                select(InventoryLocationRecord)
                .where(InventoryLocationRecord.parent_location_id == loc.id)
                .order_by(InventoryLocationRecord.location_code.asc())
            )
        ).scalars().all()
        return await InventoryLocationService._hydrate_list(db, rows)
