"""Core service layer for Electronic Lab Notebook entries, lifecycle, revisions, and attachments."""
import re
import uuid
from typing import Dict, List, Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import list_accessible_project_ids, require_project_access, utcnow
from app.core.storage import get_storage_backend, validate_upload
from app.models.db_models import ProjectRecord, UserRecord
from app.models.experiment_result import ExperimentResultRecord
from app.models.notebook import (
    NotebookAttachmentRecord,
    NotebookEntityLinkRecord,
    NotebookEntryRecord,
)
from app.schemas.notebook import (
    AuthorRefDTO,
    NotebookAttachmentDTO,
    NotebookEntryCreate,
    NotebookEntryDetailDTO,
    NotebookEntryListResponse,
    NotebookEntrySummaryDTO,
    NotebookEntryUpdate,
    NotebookLinkCreate,
    ProjectRefDTO,
    ProtocolRefDTO,
    VALID_STATUS_TRANSITIONS,
)
from app.services.experiment_result_service import ExperimentResultService
from app.services.notebook_revision_service import NotebookRevisionService
from app.services.protocol_service import ProtocolService
from app.services.registry_service import (
    RegistryConflictError,
    RegistryError,
    RegistryNotFoundError,
    RegistryService,
)
from app.services.scientific_record_link_service import ScientificRecordLinkService


class NotebookService:
    @staticmethod
    async def _next_code(db: AsyncSession) -> str:
        from app.core.code_lock import acquire_code_lock
        await acquire_code_lock(db, "NB")
        existing = (await db.execute(select(NotebookEntryRecord.entry_code))).scalars().all()
        rx = re.compile(r"^NB-(\d+)$")
        max_n = 0
        for code in existing:
            m = rx.match(code or "")
            if m:
                max_n = max(max_n, int(m.group(1)))
        return f"NB-{max_n + 1:05d}"

    @staticmethod
    async def resolve_entry(db: AsyncSession, identifier: str) -> Optional[NotebookEntryRecord]:
        row = await db.get(NotebookEntryRecord, identifier.strip())
        if row:
            return row
        return (
            await db.execute(
                select(NotebookEntryRecord).where(
                    func.upper(NotebookEntryRecord.entry_code) == identifier.strip().upper()
                )
            )
        ).scalar_one_or_none()

    @staticmethod
    async def list_entries(
        db: AsyncSession,
        user_id: str,
        project_id: Optional[str] = None,
        q: Optional[str] = None,
        entry_type: Optional[str] = None,
        status: Optional[str] = None,
        author_id: Optional[str] = None,
        linked_entity: Optional[str] = None,
        sort: str = "updated_desc",
        limit: int = 25,
        offset: int = 0,
    ) -> NotebookEntryListResponse:
        accessible_projects = await list_accessible_project_ids(db, user_id)
        if project_id:
            await require_project_access(db, user_id, project_id, min_role="viewer")
            filters = [NotebookEntryRecord.project_id == project_id]
        else:
            if not accessible_projects:
                return NotebookEntryListResponse(total=0, offset=offset, limit=limit, items=[])
            filters = [NotebookEntryRecord.project_id.in_(accessible_projects)]

        if q and q.strip():
            pat = f"%{q.strip()}%"
            filters.append(
                NotebookEntryRecord.title.ilike(pat)
                | NotebookEntryRecord.entry_code.ilike(pat)
                | NotebookEntryRecord.summary.ilike(pat)
            )
        if entry_type:
            filters.append(NotebookEntryRecord.entry_type == entry_type)
        if status:
            filters.append(NotebookEntryRecord.status == status)
        if author_id:
            filters.append(NotebookEntryRecord.author_id == author_id)
        if linked_entity and linked_entity.strip():
            ent = await RegistryService.resolve_entity(db, linked_entity.strip())
            if not ent:
                return NotebookEntryListResponse(total=0, offset=offset, limit=limit, items=[])
            linked_entry_ids = (
                await db.execute(
                    select(NotebookEntityLinkRecord.entry_id).where(
                        NotebookEntityLinkRecord.registry_entity_id == ent.id
                    )
                )
            ).scalars().all()
            if not linked_entry_ids:
                return NotebookEntryListResponse(total=0, offset=offset, limit=limit, items=[])
            filters.append(NotebookEntryRecord.id.in_(linked_entry_ids))

        total = int(
            (await db.execute(select(func.count(NotebookEntryRecord.id)).where(*filters))).scalar() or 0
        )

        order_clause = NotebookEntryRecord.updated_at.desc()
        if sort == "created_desc":
            order_clause = NotebookEntryRecord.created_at.desc()
        elif sort == "created_asc":
            order_clause = NotebookEntryRecord.created_at.asc()
        elif sort == "title_asc":
            order_clause = NotebookEntryRecord.title.asc()

        rows = (
            await db.execute(
                select(NotebookEntryRecord)
                .where(*filters)
                .order_by(order_clause, NotebookEntryRecord.entry_code.desc())
                .offset(max(0, offset))
                .limit(max(1, min(100, limit)))
            )
        ).scalars().all()
        if not rows:
            return NotebookEntryListResponse(total=total, offset=offset, limit=limit, items=[])

        ids = [r.id for r in rows]
        p_ids = {r.project_id for r in rows}
        a_ids = {r.author_id for r in rows}

        proj_names = dict(
            (
                await db.execute(
                    select(ProjectRecord.id, ProjectRecord.name).where(ProjectRecord.id.in_(p_ids))
                )
            ).all()
        )
        author_names = dict(
            (
                await db.execute(
                    select(UserRecord.id, UserRecord.display_name).where(UserRecord.id.in_(a_ids))
                )
            ).all()
        )
        link_counts = dict(
            (
                await db.execute(
                    select(NotebookEntityLinkRecord.entry_id, func.count(NotebookEntityLinkRecord.id))
                    .where(NotebookEntityLinkRecord.entry_id.in_(ids))
                    .group_by(NotebookEntityLinkRecord.entry_id)
                )
            ).all()
        )
        res_counts = dict(
            (
                await db.execute(
                    select(ExperimentResultRecord.entry_id, func.count(ExperimentResultRecord.id))
                    .where(ExperimentResultRecord.entry_id.in_(ids))
                    .group_by(ExperimentResultRecord.entry_id)
                )
            ).all()
        )
        att_counts = dict(
            (
                await db.execute(
                    select(NotebookAttachmentRecord.entry_id, func.count(NotebookAttachmentRecord.id))
                    .where(NotebookAttachmentRecord.entry_id.in_(ids))
                    .group_by(NotebookAttachmentRecord.entry_id)
                )
            ).all()
        )

        items = [
            NotebookEntrySummaryDTO(
                id=r.id,
                entry_code=r.entry_code,
                project_id=r.project_id,
                project_name=proj_names.get(r.project_id),
                organization_id=r.organization_id,
                title=r.title,
                entry_type=r.entry_type,
                status=r.status,
                author_id=r.author_id,
                author_name=author_names.get(r.author_id, r.author_id),
                protocol_id=r.protocol_id,
                protocol_version=r.protocol_version,
                summary=r.summary,
                lock_version=r.lock_version,
                link_count=int(link_counts.get(r.id, 0)),
                result_count=int(res_counts.get(r.id, 0)),
                attachment_count=int(att_counts.get(r.id, 0)),
                started_at=r.started_at,
                completed_at=r.completed_at,
                created_at=r.created_at,
                updated_at=r.updated_at,
            )
            for r in rows
        ]
        return NotebookEntryListResponse(total=total, offset=offset, limit=limit, items=items)

    @staticmethod
    async def hydrate_detail(db: AsyncSession, entry: NotebookEntryRecord) -> NotebookEntryDetailDTO:
        proj = await db.get(ProjectRecord, entry.project_id)
        author = await db.get(UserRecord, entry.author_id)

        proto_ref = None
        if entry.protocol_id:
            proto = await ProtocolService.resolve_protocol(db, entry.protocol_id)
            if proto:
                snap = await ProtocolService.get_version_snapshot(db, proto.id, entry.protocol_version)
                proto_ref = ProtocolRefDTO(
                    id=proto.id,
                    protocol_code=proto.protocol_code,
                    name=snap.name_snapshot if snap else proto.name,
                    version_used=entry.protocol_version,
                    current_version=proto.version_number,
                    content_snapshot=(snap.content_snapshot if snap else proto.content) or {},
                )

        link_rows = (
            await db.execute(
                select(NotebookEntityLinkRecord)
                .where(NotebookEntityLinkRecord.entry_id == entry.id)
                .order_by(NotebookEntityLinkRecord.created_at.asc())
            )
        ).scalars().all()
        links = await ScientificRecordLinkService.hydrate_links(db, link_rows)
        results = await ExperimentResultService.list_results(db, entry.id)
        att_rows = (
            await db.execute(
                select(NotebookAttachmentRecord)
                .where(NotebookAttachmentRecord.entry_id == entry.id)
                .order_by(NotebookAttachmentRecord.created_at.desc())
            )
        ).scalars().all()
        attachments = [
            NotebookAttachmentDTO(
                id=a.id,
                entry_id=a.entry_id,
                original_filename=a.original_filename,
                content_type=a.content_type,
                size_bytes=a.size_bytes,
                sha256_checksum=a.sha256_checksum,
                attachment_kind=a.attachment_kind,
                description=a.description,
                uploaded_by=a.uploaded_by,
                created_at=a.created_at,
            )
            for a in att_rows
        ]
        versions = await NotebookRevisionService.list_versions(db, entry.id)

        return NotebookEntryDetailDTO(
            id=entry.id,
            entry_code=entry.entry_code,
            project_id=entry.project_id,
            organization_id=entry.organization_id,
            title=entry.title,
            entry_type=entry.entry_type,
            status=entry.status,
            author_id=entry.author_id,
            summary=entry.summary,
            content=entry.content or {},
            lock_version=entry.lock_version,
            started_at=entry.started_at,
            completed_at=entry.completed_at,
            created_at=entry.created_at,
            updated_at=entry.updated_at,
            project=ProjectRefDTO(id=proj.id, name=proj.name, organization_id=proj.organization_id) if proj else None,
            author=AuthorRefDTO(
                id=author.id if author else entry.author_id,
                display_name=author.display_name if author else entry.author_id,
                email=author.email if author else None,
            ),
            protocol=proto_ref,
            links=links,
            results=results,
            attachments=attachments,
            versions=versions,
        )

    @staticmethod
    async def create_entry(
        db: AsyncSession,
        payload: NotebookEntryCreate,
        user_id: str,
    ) -> NotebookEntryDetailDTO:
        await require_project_access(db, user_id, payload.project_id, min_role="researcher")
        proj = await db.get(ProjectRecord, payload.project_id)
        if not proj:
            raise RegistryNotFoundError(f"Project '{payload.project_id}' not found.")

        org_id = proj.organization_id
        if not org_id:
            default_org = await RegistryService.ensure_default_organization(db)
            org_id = default_org.id

        proto_id = None
        proto_ver = None
        initial_content = dict(payload.content or {})
        if payload.protocol_id:
            proto = await ProtocolService.resolve_protocol(db, payload.protocol_id)
            if not proto:
                raise RegistryNotFoundError(f"Protocol '{payload.protocol_id}' not found.")
            if proto.project_id and proto.project_id != proj.id:
                await require_project_access(db, user_id, proto.project_id, min_role="viewer")
            proto_id = proto.id
            proto_ver = proto.version_number
            if not initial_content:
                initial_content = {
                    "objectives": "",
                    "methods": proto.description or "",
                    "protocol_steps": (proto.content or {}).get("steps", []),
                    "observations": "",
                    "conclusions": "",
                    "tables": [],
                }
        elif not initial_content:
            initial_content = {
                "objectives": "",
                "methods": "",
                "observations": "",
                "conclusions": "",
                "tables": [],
            }

        code = await NotebookService._next_code(db)
        now = utcnow()
        entry = NotebookEntryRecord(
            id=f"nb_{uuid.uuid4().hex[:12]}",
            entry_code=code,
            project_id=proj.id,
            organization_id=org_id,
            title=payload.title.strip(),
            entry_type=payload.entry_type,
            status="draft",
            author_id=user_id,  # always server-derived from authenticated user
            protocol_id=proto_id,
            protocol_version=proto_ver,
            content=initial_content,
            summary=payload.summary,
            lock_version=1,
            started_at=payload.started_at or now,
            created_at=now,
            updated_at=now,
        )
        db.add(entry)
        await db.flush()

        await NotebookRevisionService.create_snapshot(
            db, entry, author_id=user_id, change_description="Initial entry created"
        )
        await db.commit()
        await db.refresh(entry)

        if payload.initial_entity_id:
            await ScientificRecordLinkService.create_link(
                db,
                entry,
                NotebookLinkCreate(
                    registry_entity_id=payload.initial_entity_id,
                    sequence_revision_number=payload.initial_sequence_revision_number,
                    relationship_type="subject",
                ),
                user_id=user_id,
            )

        return await NotebookService.hydrate_detail(db, entry)

    @staticmethod
    async def update_entry(
        db: AsyncSession,
        entry: NotebookEntryRecord,
        payload: NotebookEntryUpdate,
        user_id: str,
    ) -> NotebookEntryDetailDTO:
        if entry.status in ("reviewed", "archived"):
            raise RegistryConflictError(f"Entries with status '{entry.status}' are locked and cannot be edited.")

        if payload.expected_lock_version is not None and payload.expected_lock_version != entry.lock_version:
            raise RegistryConflictError(
                f"Concurrent modification detected: expected version {payload.expected_lock_version}, "
                f"but server is at version {entry.lock_version}. Reload to avoid overwriting newer changes."
            )

        updates = payload.model_dump(exclude_unset=True)
        if "title" in updates and updates["title"] is not None:
            entry.title = updates["title"].strip()
        if "entry_type" in updates and updates["entry_type"] is not None:
            entry.entry_type = updates["entry_type"]
        if "summary" in updates:
            entry.summary = updates["summary"]
        if "content" in updates and updates["content"] is not None:
            entry.content = updates["content"]
        if "protocol_id" in updates:
            if updates["protocol_id"]:
                proto = await ProtocolService.resolve_protocol(db, updates["protocol_id"])
                if not proto:
                    raise RegistryNotFoundError(f"Protocol '{updates['protocol_id']}' not found.")
                entry.protocol_id = proto.id
                entry.protocol_version = proto.version_number
            else:
                entry.protocol_id = None
                entry.protocol_version = None

        entry.lock_version += 1
        entry.updated_at = utcnow()

        if payload.create_version:
            await NotebookRevisionService.create_snapshot(
                db,
                entry,
                author_id=user_id,
                change_description=payload.change_description or f"Checkpoint save (lock v{entry.lock_version})",
            )

        await db.commit()
        await db.refresh(entry)
        return await NotebookService.hydrate_detail(db, entry)

    @staticmethod
    async def change_status(
        db: AsyncSession,
        entry: NotebookEntryRecord,
        new_status: str,
        user_id: str,
        change_description: Optional[str] = None,
    ) -> NotebookEntryDetailDTO:
        allowed = VALID_STATUS_TRANSITIONS.get(entry.status, set())
        if new_status not in allowed:
            raise RegistryError(f"Invalid status transition from '{entry.status}' to '{new_status}'.")

        old_status = entry.status
        entry.status = new_status
        if new_status == "completed" and not entry.completed_at:
            entry.completed_at = utcnow()
        entry.lock_version += 1
        entry.updated_at = utcnow()

        if new_status != old_status:
            await NotebookRevisionService.create_snapshot(
                db,
                entry,
                author_id=user_id,
                change_description=change_description or f"Status changed: {old_status} -> {new_status}",
            )

        await db.commit()
        await db.refresh(entry)
        return await NotebookService.hydrate_detail(db, entry)

    @staticmethod
    async def restore_version(
        db: AsyncSession,
        entry: NotebookEntryRecord,
        version_number: int,
        user_id: str,
    ) -> NotebookEntryDetailDTO:
        if entry.status in ("reviewed", "archived"):
            raise RegistryConflictError(f"Cannot restore revisions on a '{entry.status}' entry.")

        snap = await NotebookRevisionService.get_version(db, entry.id, version_number)
        entry.title = snap.title_snapshot
        entry.content = dict(snap.content_snapshot or {})
        entry.summary = snap.summary_snapshot
        entry.lock_version += 1
        entry.updated_at = utcnow()

        await NotebookRevisionService.create_snapshot(
            db,
            entry,
            author_id=user_id,
            change_description=f"Restored from revision v{version_number}",
        )
        await db.commit()
        await db.refresh(entry)
        return await NotebookService.hydrate_detail(db, entry)

    @staticmethod
    async def duplicate_entry(
        db: AsyncSession,
        src: NotebookEntryRecord,
        user_id: str,
    ) -> NotebookEntryDetailDTO:
        await require_project_access(db, user_id, src.project_id, min_role="researcher")
        new_detail = await NotebookService.create_entry(
            db,
            NotebookEntryCreate(
                project_id=src.project_id,
                title=f"{src.title} (Copy)",
                entry_type=src.entry_type,
                protocol_id=src.protocol_id,
                summary=src.summary,
                content=dict(src.content or {}),
            ),
            user_id=user_id,
        )
        new_entry = await db.get(NotebookEntryRecord, new_detail.id)
        # Preserve linked entities & exact pinned sequence revisions on duplicate
        src_links = (
            await db.execute(
                select(NotebookEntityLinkRecord).where(NotebookEntityLinkRecord.entry_id == src.id)
            )
        ).scalars().all()
        for l in src_links:
            db.add(
                NotebookEntityLinkRecord(
                    id=f"nbl_{uuid.uuid4().hex[:12]}",
                    entry_id=new_entry.id,
                    registry_entity_id=l.registry_entity_id,
                    sequence_id=l.sequence_id,
                    sequence_revision_id=l.sequence_revision_id,
                    sequence_revision_number=l.sequence_revision_number,
                    target_entry_id=l.target_entry_id,
                    relationship_type=l.relationship_type,
                    notes=l.notes,
                    created_by=user_id,
                    created_at=utcnow(),
                )
            )
        await db.commit()
        return await NotebookService.hydrate_detail(db, new_entry)

    # -----------------------------------------------------------------------
    # Secure Attachments
    # -----------------------------------------------------------------------
    @staticmethod
    async def add_attachment(
        db: AsyncSession,
        entry: NotebookEntryRecord,
        filename: str,
        content: bytes,
        user_id: str,
        description: Optional[str] = None,
    ) -> NotebookAttachmentDTO:
        if entry.status in ("reviewed", "archived"):
            raise RegistryConflictError(f"Cannot upload attachments to a '{entry.status}' entry.")

        safe_name, canonical_mime, kind, sha256_hex = validate_upload(filename, content)
        storage = get_storage_backend()
        stored_name = storage.save(safe_name, content)

        rec = NotebookAttachmentRecord(
            id=f"att_{uuid.uuid4().hex[:12]}",
            entry_id=entry.id,
            original_filename=safe_name,
            stored_filename=stored_name,
            content_type=canonical_mime,
            size_bytes=len(content),
            sha256_checksum=sha256_hex,
            attachment_kind=kind,
            description=description,
            uploaded_by=user_id,
            created_at=utcnow(),
        )
        db.add(rec)
        await db.commit()
        await db.refresh(rec)
        return NotebookAttachmentDTO(
            id=rec.id,
            entry_id=rec.entry_id,
            original_filename=rec.original_filename,
            content_type=rec.content_type,
            size_bytes=rec.size_bytes,
            sha256_checksum=rec.sha256_checksum,
            attachment_kind=rec.attachment_kind,
            description=rec.description,
            uploaded_by=rec.uploaded_by,
            created_at=rec.created_at,
        )

    @staticmethod
    async def delete_attachment(
        db: AsyncSession,
        entry: NotebookEntryRecord,
        att: NotebookAttachmentRecord,
    ) -> dict:
        if entry.status in ("completed", "reviewed", "archived"):
            raise RegistryConflictError(
                f"Cannot delete attachments from a '{entry.status}' entry."
            )
        storage = get_storage_backend()
        storage.delete(att.stored_filename)
        aid = att.id
        await db.delete(att)
        await db.commit()
        return {"status": "deleted", "id": aid}
