"""Immutable revision history service for notebook entries."""
import uuid
from typing import List, Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import utcnow
from app.models.entry_version import EntryVersionRecord
from app.models.notebook import NotebookEntryRecord
from app.schemas.notebook import EntryVersionDetailDTO, EntryVersionSummaryDTO
from app.services.registry_service import RegistryNotFoundError


class NotebookRevisionService:
    @staticmethod
    async def create_snapshot(
        db: AsyncSession,
        entry: NotebookEntryRecord,
        author_id: str,
        change_description: Optional[str] = None,
    ) -> EntryVersionRecord:
        max_ver = int(
            (
                await db.execute(
                    select(func.max(EntryVersionRecord.version_number)).where(
                        EntryVersionRecord.entry_id == entry.id
                    )
                )
            ).scalar()
            or 0
        )
        snap = EntryVersionRecord(
            id=f"ev_{uuid.uuid4().hex[:12]}",
            entry_id=entry.id,
            version_number=max_ver + 1,
            title_snapshot=entry.title,
            content_snapshot=dict(entry.content or {}),
            status_snapshot=entry.status,
            summary_snapshot=entry.summary,
            author_id=author_id,
            change_description=change_description or f"Revision {max_ver + 1}",
            created_at=utcnow(),
        )
        db.add(snap)
        await db.flush()
        return snap

    @staticmethod
    async def list_versions(db: AsyncSession, entry_id: str) -> List[EntryVersionSummaryDTO]:
        rows = (
            await db.execute(
                select(EntryVersionRecord)
                .where(EntryVersionRecord.entry_id == entry_id)
                .order_by(EntryVersionRecord.version_number.desc())
            )
        ).scalars().all()
        return [
            EntryVersionSummaryDTO(
                id=v.id,
                version_number=v.version_number,
                title_snapshot=v.title_snapshot,
                status_snapshot=v.status_snapshot,
                author_id=v.author_id,
                change_description=v.change_description,
                created_at=v.created_at,
            )
            for v in rows
        ]

    @staticmethod
    async def get_version(
        db: AsyncSession, entry_id: str, version_number: int
    ) -> EntryVersionDetailDTO:
        row = (
            await db.execute(
                select(EntryVersionRecord).where(
                    EntryVersionRecord.entry_id == entry_id,
                    EntryVersionRecord.version_number == version_number,
                )
            )
        ).scalar_one_or_none()
        if not row:
            raise RegistryNotFoundError(
                f"Version {version_number} not found for notebook entry '{entry_id}'."
            )
        return EntryVersionDetailDTO(
            id=row.id,
            entry_id=row.entry_id,
            version_number=row.version_number,
            title_snapshot=row.title_snapshot,
            content_snapshot=row.content_snapshot or {},
            status_snapshot=row.status_snapshot,
            summary_snapshot=row.summary_snapshot,
            author_id=row.author_id,
            change_description=row.change_description,
            created_at=row.created_at,
        )
