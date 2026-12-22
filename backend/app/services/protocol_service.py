"""Service layer for reusable scientific protocols and immutable protocol versions."""
import re
import uuid
from typing import List, Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import list_accessible_project_ids, require_project_access, utcnow
from app.models.db_models import ProjectRecord
from app.models.protocol import ProtocolRecord, ProtocolVersionRecord
from app.schemas.protocol import (
    ProtocolCreate,
    ProtocolDTO,
    ProtocolListResponse,
    ProtocolUpdate,
    ProtocolVersionDTO,
)
from app.services.registry_service import RegistryConflictError, RegistryError, RegistryNotFoundError


class ProtocolService:
    @staticmethod
    async def _next_code(db: AsyncSession) -> str:
        from app.core.code_lock import acquire_code_lock
        await acquire_code_lock(db, "PRTC")
        existing = (await db.execute(select(ProtocolRecord.protocol_code))).scalars().all()
        rx = re.compile(r"^PRTC-(\d+)$")
        max_n = 0
        for code in existing:
            m = rx.match(code or "")
            if m:
                max_n = max(max_n, int(m.group(1)))
        return f"PRTC-{max_n + 1:05d}"

    @staticmethod
    def _to_dto(rec: ProtocolRecord) -> ProtocolDTO:
        return ProtocolDTO(
            id=rec.id,
            protocol_code=rec.protocol_code,
            name=rec.name,
            description=rec.description,
            category=rec.category,
            project_id=rec.project_id,
            organization_id=rec.organization_id,
            author_id=rec.author_id,
            version_number=rec.version_number,
            status=rec.status,
            content=rec.content or {},
            created_at=rec.created_at,
            updated_at=rec.updated_at,
        )

    @staticmethod
    async def resolve_protocol(db: AsyncSession, identifier: str) -> Optional[ProtocolRecord]:
        row = await db.get(ProtocolRecord, identifier.strip())
        if row:
            return row
        return (
            await db.execute(
                select(ProtocolRecord).where(
                    func.upper(ProtocolRecord.protocol_code) == identifier.strip().upper()
                )
            )
        ).scalar_one_or_none()

    @staticmethod
    async def list_protocols(
        db: AsyncSession,
        user_id: str,
        project_id: Optional[str] = None,
        status: Optional[str] = None,
        category: Optional[str] = None,
        q: Optional[str] = None,
    ) -> ProtocolListResponse:
        accessible_projects = await list_accessible_project_ids(db, user_id)
        scope_filter = ProtocolRecord.project_id.is_(None)
        if accessible_projects:
            scope_filter = scope_filter | ProtocolRecord.project_id.in_(accessible_projects)

        filters = [scope_filter]
        if project_id:
            await require_project_access(db, user_id, project_id, min_role="viewer")
            filters.append((ProtocolRecord.project_id == project_id) | ProtocolRecord.project_id.is_(None))
        if status:
            filters.append(ProtocolRecord.status == status)
        if category:
            filters.append(ProtocolRecord.category == category)
        if q and q.strip():
            pat = f"%{q.strip()}%"
            filters.append(
                ProtocolRecord.name.ilike(pat)
                | ProtocolRecord.protocol_code.ilike(pat)
                | ProtocolRecord.description.ilike(pat)
            )

        stmt = select(ProtocolRecord).where(*filters).order_by(ProtocolRecord.updated_at.desc(), ProtocolRecord.protocol_code)
        rows = (await db.execute(stmt)).scalars().all()
        return ProtocolListResponse(total=len(rows), items=[ProtocolService._to_dto(r) for r in rows])

    @staticmethod
    async def create_protocol(
        db: AsyncSession,
        payload: ProtocolCreate,
        user_id: str,
    ) -> ProtocolDTO:
        org_id = payload.organization_id
        if payload.project_id:
            await require_project_access(db, user_id, payload.project_id, min_role="researcher")
            proj = await db.get(ProjectRecord, payload.project_id)
            if not proj:
                raise RegistryNotFoundError(f"Project '{payload.project_id}' not found.")
            org_id = org_id or proj.organization_id

        code = await ProtocolService._next_code(db)
        now = utcnow()
        rec = ProtocolRecord(
            id=f"prtc_{uuid.uuid4().hex[:12]}",
            protocol_code=code,
            name=payload.name.strip(),
            description=payload.description,
            category=payload.category,
            project_id=payload.project_id,
            organization_id=org_id,
            author_id=user_id,
            version_number=1,
            status=payload.status,
            content=payload.content or {},
            created_at=now,
            updated_at=now,
        )
        db.add(rec)
        await db.flush()

        snap = ProtocolVersionRecord(
            id=f"pv_{uuid.uuid4().hex[:12]}",
            protocol_id=rec.id,
            version_number=1,
            name_snapshot=rec.name,
            description_snapshot=rec.description,
            content_snapshot=rec.content or {},
            status_snapshot=rec.status,
            author_id=user_id,
            change_description="Initial protocol creation",
            created_at=now,
        )
        db.add(snap)
        await db.commit()
        await db.refresh(rec)
        return ProtocolService._to_dto(rec)

    @staticmethod
    async def get_protocol(db: AsyncSession, identifier: str, user_id: str) -> ProtocolDTO:
        rec = await ProtocolService.resolve_protocol(db, identifier)
        if not rec:
            raise RegistryNotFoundError(f"Protocol '{identifier}' not found.")
        if rec.project_id:
            await require_project_access(db, user_id, rec.project_id, min_role="viewer")
        return ProtocolService._to_dto(rec)

    @staticmethod
    async def update_protocol(
        db: AsyncSession,
        identifier: str,
        payload: ProtocolUpdate,
        user_id: str,
    ) -> ProtocolDTO:
        rec = await ProtocolService.resolve_protocol(db, identifier)
        if not rec:
            raise RegistryNotFoundError(f"Protocol '{identifier}' not found.")
        if rec.project_id:
            await require_project_access(db, user_id, rec.project_id, min_role="researcher")
        elif rec.author_id != user_id:
            raise RegistryConflictError("Only the protocol author can edit this global protocol template.")

        if rec.status == "archived":
            raise RegistryConflictError("Archived protocols cannot be edited. Duplicate it to create a new protocol.")

        updates = payload.model_dump(exclude_unset=True)
        changed = False
        if "name" in updates and updates["name"] is not None:
            rec.name = updates["name"].strip()
            changed = True
        if "description" in updates:
            rec.description = updates["description"]
            changed = True
        if "category" in updates:
            rec.category = updates["category"]
            changed = True
        if "status" in updates and updates["status"] is not None:
            rec.status = updates["status"]
            changed = True
        if "content" in updates and updates["content"] is not None:
            rec.content = updates["content"]
            changed = True

        if changed and payload.bump_version:
            rec.version_number += 1
            db.add(
                ProtocolVersionRecord(
                    id=f"pv_{uuid.uuid4().hex[:12]}",
                    protocol_id=rec.id,
                    version_number=rec.version_number,
                    name_snapshot=rec.name,
                    description_snapshot=rec.description,
                    content_snapshot=rec.content or {},
                    status_snapshot=rec.status,
                    author_id=user_id,
                    change_description=payload.change_description or f"Updated to v{rec.version_number}",
                    created_at=utcnow(),
                )
            )

        rec.updated_at = utcnow()
        await db.commit()
        await db.refresh(rec)
        return ProtocolService._to_dto(rec)

    @staticmethod
    async def duplicate_protocol(
        db: AsyncSession,
        identifier: str,
        user_id: str,
        target_project_id: Optional[str] = None,
    ) -> ProtocolDTO:
        src = await ProtocolService.resolve_protocol(db, identifier)
        if not src:
            raise RegistryNotFoundError(f"Protocol '{identifier}' not found.")
        if src.project_id:
            await require_project_access(db, user_id, src.project_id, min_role="viewer")
        proj_id = target_project_id if target_project_id is not None else src.project_id
        if proj_id:
            await require_project_access(db, user_id, proj_id, min_role="researcher")

        return await ProtocolService.create_protocol(
            db,
            ProtocolCreate(
                name=f"{src.name} (Copy)",
                description=src.description,
                category=src.category,
                project_id=proj_id,
                organization_id=src.organization_id,
                status="draft",
                content=dict(src.content or {}),
            ),
            user_id=user_id,
        )

    @staticmethod
    async def archive_protocol(db: AsyncSession, identifier: str, user_id: str) -> ProtocolDTO:
        rec = await ProtocolService.resolve_protocol(db, identifier)
        if not rec:
            raise RegistryNotFoundError(f"Protocol '{identifier}' not found.")
        if rec.project_id:
            await require_project_access(db, user_id, rec.project_id, min_role="researcher")
        elif rec.author_id != user_id:
            raise RegistryConflictError("Only the protocol author can archive this global protocol template.")

        rec.status = "archived"
        rec.updated_at = utcnow()
        await db.commit()
        await db.refresh(rec)
        return ProtocolService._to_dto(rec)

    @staticmethod
    async def list_versions(db: AsyncSession, identifier: str, user_id: str) -> List[ProtocolVersionDTO]:
        rec = await ProtocolService.resolve_protocol(db, identifier)
        if not rec:
            raise RegistryNotFoundError(f"Protocol '{identifier}' not found.")
        if rec.project_id:
            await require_project_access(db, user_id, rec.project_id, min_role="viewer")

        rows = (
            await db.execute(
                select(ProtocolVersionRecord)
                .where(ProtocolVersionRecord.protocol_id == rec.id)
                .order_by(ProtocolVersionRecord.version_number.desc())
            )
        ).scalars().all()
        return [
            ProtocolVersionDTO(
                id=v.id,
                protocol_id=v.protocol_id,
                version_number=v.version_number,
                name_snapshot=v.name_snapshot,
                description_snapshot=v.description_snapshot,
                content_snapshot=v.content_snapshot or {},
                status_snapshot=v.status_snapshot,
                author_id=v.author_id,
                change_description=v.change_description,
                created_at=v.created_at,
            )
            for v in rows
        ]

    @staticmethod
    async def get_version_snapshot(
        db: AsyncSession,
        protocol_id: str,
        version_number: Optional[int],
    ) -> Optional[ProtocolVersionRecord]:
        if not protocol_id or version_number is None:
            return None
        return (
            await db.execute(
                select(ProtocolVersionRecord).where(
                    ProtocolVersionRecord.protocol_id == protocol_id,
                    ProtocolVersionRecord.version_number == version_number,
                )
            )
        ).scalar_one_or_none()
