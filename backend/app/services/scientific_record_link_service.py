"""
Relational linking service connecting notebook entries to Registry entities,
canonical DNA sequences, exact pinned sequence revisions, and other entries.
"""
import uuid
from typing import Dict, List, Set

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import require_project_access, utcnow
from app.models.db_models import (
    RegistryEntityRecord,
    SequenceRecord,
    SequenceVersionRecord,
)
from app.models.notebook import NotebookEntityLinkRecord, NotebookEntryRecord
from app.schemas.notebook import NotebookLinkCreate, NotebookLinkDTO
from app.services.registry_service import (
    RegistryConflictError,
    RegistryError,
    RegistryNotFoundError,
    RegistryService,
)


class ScientificRecordLinkService:
    @staticmethod
    async def hydrate_links(db: AsyncSession, links: List[NotebookEntityLinkRecord]) -> List[NotebookLinkDTO]:
        if not links:
            return []

        ent_ids: Set[str] = {l.registry_entity_id for l in links if l.registry_entity_id}
        sample_ids: Set[str] = {l.sample_id for l in links if getattr(l, "sample_id", None)}
        seq_ids: Set[str] = {l.sequence_id for l in links if l.sequence_id}
        tgt_entry_ids: Set[str] = {l.target_entry_id for l in links if l.target_entry_id}

        sample_map = {}
        if sample_ids:
            from app.models.sample import SampleRecord
            srows = (await db.execute(select(SampleRecord).where(SampleRecord.id.in_(sample_ids)))).scalars().all()
            sample_map = {sr.id: sr for sr in srows}

        ent_map: Dict[str, RegistryEntityRecord] = {}
        if ent_ids:
            rows = (
                await db.execute(select(RegistryEntityRecord).where(RegistryEntityRecord.id.in_(ent_ids)))
            ).scalars().all()
            ent_map = {r.id: r for r in rows}

        seq_map: Dict[str, SequenceRecord] = {}
        latest_ver_map: Dict[str, int] = {}
        if seq_ids:
            s_rows = (
                await db.execute(select(SequenceRecord).where(SequenceRecord.id.in_(seq_ids)))
            ).scalars().all()
            seq_map = {s.id: s for s in s_rows}
            lv_rows = (
                await db.execute(
                    select(SequenceVersionRecord.sequence_id, func.max(SequenceVersionRecord.version_number))
                    .where(SequenceVersionRecord.sequence_id.in_(seq_ids))
                    .group_by(SequenceVersionRecord.sequence_id)
                )
            ).all()
            latest_ver_map = {sid: int(vn) for sid, vn in lv_rows if vn is not None}

        tgt_map: Dict[str, NotebookEntryRecord] = {}
        if tgt_entry_ids:
            t_rows = (
                await db.execute(select(NotebookEntryRecord).where(NotebookEntryRecord.id.in_(tgt_entry_ids)))
            ).scalars().all()
            tgt_map = {t.id: t for t in t_rows}

        out: List[NotebookLinkDTO] = []
        for l in links:
            ent = ent_map.get(l.registry_entity_id) if l.registry_entity_id else None
            smp = sample_map.get(l.sample_id) if getattr(l, "sample_id", None) else None
            seq = seq_map.get(l.sequence_id) if l.sequence_id else None
            tgt = tgt_map.get(l.target_entry_id) if l.target_entry_id else None
            out.append(
                NotebookLinkDTO(
                    id=l.id,
                    entry_id=l.entry_id,
                    registry_entity_id=l.registry_entity_id,
                    registry_code=ent.registry_id if ent else None,
                    registry_name=ent.name if ent else None,
                    registry_type=ent.entity_type if ent else None,
                    sample_id=l.sample_id,
                    sample_code=smp.sample_code if smp else None,
                    sample_name=smp.name if smp else None,
                    sequence_id=l.sequence_id,
                    sequence_name=seq.name if seq else None,
                    sequence_revision_id=l.sequence_revision_id,
                    sequence_revision_number=l.sequence_revision_number,
                    latest_sequence_version=latest_ver_map.get(l.sequence_id) if l.sequence_id else None,
                    target_entry_id=l.target_entry_id,
                    target_entry_code=tgt.entry_code if tgt else None,
                    target_entry_title=tgt.title if tgt else None,
                    relationship_type=l.relationship_type,
                    notes=l.notes,
                    created_by=l.created_by,
                    created_at=l.created_at,
                )
            )
        return out

    @staticmethod
    async def create_link(
        db: AsyncSession,
        entry: NotebookEntryRecord,
        payload: NotebookLinkCreate,
        user_id: str,
    ) -> NotebookLinkDTO:
        if entry.status == "archived":
            raise RegistryConflictError("Cannot add links to an archived notebook entry.")

        if not any([payload.registry_entity_id, payload.sample_id, payload.sequence_id, payload.target_entry_id]):
            raise RegistryError(
                "At least one of registry_entity_id, sample_id, sequence_id, or target_entry_id is required."
            )

        smp_rec = None
        if payload.sample_id:
            from app.services.sample_service import SampleService
            smp_rec = await SampleService.resolve_sample(db, payload.sample_id)
            if not smp_rec:
                raise RegistryNotFoundError(f"Physical sample '{payload.sample_id}' not found.")
            if smp_rec.project_id != entry.project_id:
                raise RegistryError("Linked sample must belong to the same project.")

        ent_rec = None
        if payload.registry_entity_id:
            ent_rec = await RegistryService.resolve_entity(db, payload.registry_entity_id)
            if not ent_rec:
                raise RegistryNotFoundError(
                    f"Registry entity '{payload.registry_entity_id}' not found."
                )
            if ent_rec.project_id:
                await require_project_access(db, user_id, ent_rec.project_id, min_role="viewer")

        # Resolve canonical sequence ID (explicit or inherited from linked registry entity / sample)
        resolved_seq_id = (
            payload.sequence_id
            or (ent_rec.sequence_id if ent_rec else None)
            or (smp_rec.sequence_id if smp_rec else None)
        )
        resolved_rev_id = None
        resolved_rev_num = None

        if resolved_seq_id:
            seq_rec = await db.get(SequenceRecord, resolved_seq_id)
            if not seq_rec:
                raise RegistryNotFoundError(f"Sequence '{resolved_seq_id}' not found.")
            await require_project_access(db, user_id, seq_rec.project_id or "default_project", min_role="viewer")

            if payload.sequence_revision_id:
                ver = await db.get(SequenceVersionRecord, payload.sequence_revision_id)
                if not ver or ver.sequence_id != seq_rec.id:
                    raise RegistryError(
                        f"Sequence revision '{payload.sequence_revision_id}' does not belong to sequence '{seq_rec.id}'."
                    )
                resolved_rev_id = ver.id
                resolved_rev_num = ver.version_number
            elif payload.sequence_revision_number is not None:
                ver = (
                    await db.execute(
                        select(SequenceVersionRecord).where(
                            SequenceVersionRecord.sequence_id == seq_rec.id,
                            SequenceVersionRecord.version_number == payload.sequence_revision_number,
                        )
                    )
                ).scalar_one_or_none()
                if not ver:
                    raise RegistryNotFoundError(
                        f"Sequence '{seq_rec.id}' has no revision v{payload.sequence_revision_number}."
                    )
                resolved_rev_id = ver.id
                resolved_rev_num = ver.version_number
            else:
                # Pin the exact current revision at the moment the link is recorded!
                latest_ver = (
                    await db.execute(
                        select(SequenceVersionRecord)
                        .where(SequenceVersionRecord.sequence_id == seq_rec.id)
                        .order_by(SequenceVersionRecord.version_number.desc())
                        .limit(1)
                    )
                ).scalar_one_or_none()
                if latest_ver:
                    resolved_rev_id = latest_ver.id
                    resolved_rev_num = latest_ver.version_number

        target_entry_rec = None
        if payload.target_entry_id:
            target_entry_rec = await db.get(NotebookEntryRecord, payload.target_entry_id)
            if not target_entry_rec:
                target_entry_rec = (
                    await db.execute(
                        select(NotebookEntryRecord).where(
                            func.upper(NotebookEntryRecord.entry_code) == payload.target_entry_id.strip().upper()
                        )
                    )
                ).scalar_one_or_none()
            if not target_entry_rec:
                raise RegistryNotFoundError(f"Target notebook entry '{payload.target_entry_id}' not found.")
            if target_entry_rec.project_id != entry.project_id:
                await require_project_access(db, user_id, target_entry_rec.project_id, min_role="viewer")
            if target_entry_rec.id == entry.id:
                raise RegistryError("A notebook entry cannot link to itself.")

        link = NotebookEntityLinkRecord(
            id=f"nbl_{uuid.uuid4().hex[:12]}",
            entry_id=entry.id,
            registry_entity_id=ent_rec.id if ent_rec else (smp_rec.registry_entity_id if smp_rec else None),
            sample_id=smp_rec.id if smp_rec else None,
            sequence_id=resolved_seq_id,
            sequence_revision_id=resolved_rev_id or (smp_rec.sequence_revision_id if smp_rec and smp_rec.sequence_id == resolved_seq_id else None),
            sequence_revision_number=resolved_rev_num or (smp_rec.sequence_revision_number if smp_rec and smp_rec.sequence_id == resolved_seq_id else None),
            target_entry_id=target_entry_rec.id if target_entry_rec else None,
            relationship_type=payload.relationship_type,
            notes=payload.notes,
            created_by=user_id,
            created_at=utcnow(),
        )
        db.add(link)
        await db.commit()
        await db.refresh(link)
        return (await ScientificRecordLinkService.hydrate_links(db, [link]))[0]

    @staticmethod
    async def delete_link(db: AsyncSession, entry: NotebookEntryRecord, link_id: str) -> dict:
        if entry.status in ("reviewed", "archived"):
            raise RegistryConflictError(f"Cannot remove links from a '{entry.status}' notebook entry.")
        link = await db.get(NotebookEntityLinkRecord, link_id)
        if not link or link.entry_id != entry.id:
            raise RegistryNotFoundError(f"Link '{link_id}' not found on entry '{entry.entry_code}'.")
        await db.delete(link)
        await db.commit()
        return {"status": "deleted", "id": link_id}

    @staticmethod
    async def list_entries_for_entity(
        db: AsyncSession,
        entity_id: str,
        sequence_id: str | None = None,
    ) -> List[dict]:
        """Return notebook entries linked to a Registry entity (or its canonical sequence)."""
        cond = NotebookEntityLinkRecord.registry_entity_id == entity_id
        if sequence_id:
            cond = cond | (NotebookEntityLinkRecord.sequence_id == sequence_id)

        rows = (
            await db.execute(
                select(NotebookEntityLinkRecord, NotebookEntryRecord)
                .join(NotebookEntryRecord, NotebookEntityLinkRecord.entry_id == NotebookEntryRecord.id)
                .where(cond)
                .order_by(NotebookEntryRecord.updated_at.desc())
            )
        ).all()

        seen = set()
        results: List[dict] = []
        for link, entry in rows:
            if entry.id in seen:
                continue
            seen.add(entry.id)
            results.append(
                {
                    "id": entry.id,
                    "entry_code": entry.entry_code,
                    "title": entry.title,
                    "entry_type": entry.entry_type,
                    "status": entry.status,
                    "project_id": entry.project_id,
                    "author_id": entry.author_id,
                    "protocol_id": entry.protocol_id,
                    "protocol_version": entry.protocol_version,
                    "relationship_type": link.relationship_type,
                    "sequence_id": link.sequence_id,
                    "sequence_revision_id": link.sequence_revision_id,
                    "sequence_revision_number": link.sequence_revision_number,
                    "updated_at": entry.updated_at.isoformat() if entry.updated_at else None,
                }
            )
        return results
