import uuid
import hashlib
from typing import List, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete, func
from app.models.db_models import (
    ProjectRecord, SequenceRecord, SequenceFeatureRecord,
    SequenceVersionRecord, ExternalReferenceRecord, RegistryEntityRecord,
)
from app.models.sequence import (
    PlasmidDocumentDTO, PlasmidSummaryDTO, PlasmidListResponse,
    Feature, SequenceStats
)
from app.services.sequence_service import SequenceService
from app.services.reference_data import get_reference_plasmids
from app.services.registry_service import RegistryService, DEFAULT_ORG_ID, DEFAULT_PROJECT_ID


class SequenceInUseError(RuntimeError):
    """Raised when attempting to delete a canonical sequence referenced by registry entities."""


class DbService:
    @staticmethod
    async def ensure_default_project(db: AsyncSession) -> ProjectRecord:
        """Ensures the default organization, project workspace, and owner membership exist."""
        org = await RegistryService.ensure_default_organization(db)
        project = await db.get(ProjectRecord, DEFAULT_PROJECT_ID)
        if not project:
            project = ProjectRecord(
                id=DEFAULT_PROJECT_ID,
                organization_id=org.id,
                name="Primary DNA Studio Workspace",
                description="Default project workspace for DNA design and biological registry.",
                owner_id="researcher_default"
            )
            db.add(project)
            await db.flush()
        elif not project.organization_id:
            project.organization_id = org.id
            await db.flush()
        await RegistryService.ensure_default_membership(db, project.id, project.owner_id or "researcher_default")
        await db.commit()
        return project

    @staticmethod
    async def get_plasmid(db: AsyncSession, sequence_id: str) -> Optional[PlasmidDocumentDTO]:
        """Loads a sequence record with features from the 5-table schema."""
        seq_rec = await db.get(SequenceRecord, sequence_id)
        if not seq_rec:
            return None

        # Fetch features
        feat_stmt = (
            select(SequenceFeatureRecord)
            .where(SequenceFeatureRecord.sequence_id == sequence_id)
            .order_by(SequenceFeatureRecord.start)
        )
        feat_res = await db.execute(feat_stmt)
        db_feats = feat_res.scalars().all()

        features = [
            Feature(
                id=f.id,
                name=f.name,
                feature_type=f.feature_type,
                start=f.start,
                end=f.end,
                strand=f.strand,
                color=f.color,
                qualifiers=f.qualifiers or {},
                notes=f.qualifiers.get("note", [None])[0] if f.qualifiers else None
            )
            for f in db_feats
        ]

        stats = SequenceService.calculate_stats(seq_rec.nucleotide_sequence, seq_rec.topology)
        return PlasmidDocumentDTO(
            id=seq_rec.id,
            name=seq_rec.name,
            description=seq_rec.description or "",
            topology=seq_rec.topology,
            sequence=seq_rec.nucleotide_sequence,
            length=len(seq_rec.nucleotide_sequence),
            features=features,
            stats=stats
        )

    @staticmethod
    async def list_plasmid_summaries(
        db: AsyncSession,
        q: Optional[str] = None,
        topology: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
        project_ids: Optional[List[str]] = None,
    ) -> PlasmidListResponse:
        """Fast paginated metadata listing without transferring sequence blobs."""
        filters = []
        if project_ids is not None:
            if not project_ids:
                return PlasmidListResponse(total=0, offset=offset, limit=limit, items=[])
            if "default_project" in project_ids:
                filters.append(
                    SequenceRecord.project_id.in_(project_ids) | SequenceRecord.project_id.is_(None)
                )
            else:
                filters.append(SequenceRecord.project_id.in_(project_ids))
        if q and q.strip():
            like_pat = f"%{q.strip()}%"
            filters.append(
                (SequenceRecord.name.ilike(like_pat))
                | (SequenceRecord.description.ilike(like_pat))
                | (SequenceRecord.id.ilike(like_pat))
            )
        if topology in ("circular", "linear"):
            filters.append(SequenceRecord.topology == topology)

        count_stmt = select(func.count(SequenceRecord.id))
        if filters:
            count_stmt = count_stmt.where(*filters)
        total = int((await db.execute(count_stmt)).scalar() or 0)

        page_stmt = (
            select(
                SequenceRecord.id,
                SequenceRecord.name,
                SequenceRecord.description,
                SequenceRecord.topology,
                SequenceRecord.length,
                SequenceRecord.source_format,
            )
            .order_by(SequenceRecord.created_at)
            .offset(max(0, offset))
            .limit(max(1, min(500, limit)))
        )
        if filters:
            page_stmt = page_stmt.where(*filters)

        rows = (await db.execute(page_stmt)).all()
        if not rows:
            return PlasmidListResponse(total=total, offset=offset, limit=limit, items=[])

        ids = [r.id for r in rows]
        fc_stmt = (
            select(SequenceFeatureRecord.sequence_id, func.count(SequenceFeatureRecord.id))
            .where(SequenceFeatureRecord.sequence_id.in_(ids))
            .group_by(SequenceFeatureRecord.sequence_id)
        )
        fc_map = {sid: int(cnt) for sid, cnt in (await db.execute(fc_stmt)).all()}

        items = [
            PlasmidSummaryDTO(
                id=r.id,
                name=r.name,
                description=r.description or "",
                topology=r.topology,
                length=int(r.length or 0),
                feature_count=fc_map.get(r.id, 0),
                source_format=r.source_format or "GenBank",
            )
            for r in rows
        ]
        return PlasmidListResponse(total=total, offset=offset, limit=limit, items=items)

    @staticmethod
    async def list_plasmids(db: AsyncSession, limit: Optional[int] = None, offset: int = 0) -> List[PlasmidDocumentDTO]:
        """Bulk loads plasmids efficiently using 2 optimized queries instead of N+1."""
        stmt = select(SequenceRecord).order_by(SequenceRecord.created_at).offset(max(0, offset))
        if limit:
            stmt = stmt.limit(limit)
        res = await db.execute(stmt)
        seqs = res.scalars().all()
        if not seqs:
            return []

        seq_ids = [s.id for s in seqs]
        # Fetch features in bulk
        feat_stmt = (
            select(SequenceFeatureRecord)
            .where(SequenceFeatureRecord.sequence_id.in_(seq_ids))
            .order_by(SequenceFeatureRecord.start)
        )
        feat_res = await db.execute(feat_stmt)
        all_feats = feat_res.scalars().all()

        features_by_seq = {}
        for f in all_feats:
            if f.sequence_id not in features_by_seq:
                features_by_seq[f.sequence_id] = []
            features_by_seq[f.sequence_id].append(
                Feature(
                    id=f.id,
                    name=f.name,
                    feature_type=f.feature_type,
                    start=f.start,
                    end=f.end,
                    strand=f.strand,
                    color=f.color,
                    qualifiers=f.qualifiers or {},
                    notes=f.qualifiers.get("note", [None])[0] if f.qualifiers else None
                )
            )

        results = []
        for s in seqs:
            feats = features_by_seq.get(s.id, [])
            results.append(PlasmidDocumentDTO(
                id=s.id,
                name=s.name,
                description=s.description or "",
                topology=s.topology,
                sequence=s.nucleotide_sequence,
                length=len(s.nucleotide_sequence),
                features=feats,
                stats=None
            ))
        return results

    @staticmethod
    async def save_plasmid(
        db: AsyncSession,
        dto: PlasmidDocumentDTO,
        source_format: str = "GenBank",
        operation_note: Optional[str] = None,
        project_id: Optional[str] = None,
    ) -> PlasmidDocumentDTO:
        """Saves sequence and features into the core tables, logging a version if modified."""
        await DbService.ensure_default_project(db)
        
        checksum = hashlib.sha256(dto.sequence.encode('utf-8')).hexdigest()
        existing_seq = await db.get(SequenceRecord, dto.id)

        if not existing_seq:
            seq_rec = SequenceRecord(
                id=dto.id,
                project_id=project_id or DEFAULT_PROJECT_ID,
                name=dto.name,
                description=dto.description or "",
                nucleotide_sequence=dto.sequence,
                length=len(dto.sequence),
                topology=dto.topology,
                molecule_type="DNA",
                source_format=source_format,
                checksum=checksum
            )
            db.add(seq_rec)

            # Record initial version 1
            v_rec = SequenceVersionRecord(
                id=str(uuid.uuid4())[:16],
                sequence_id=dto.id,
                version_number=1,
                sequence_snapshot=dto.sequence,
                operation_description=operation_note or "Initial record creation"
            )
            db.add(v_rec)
        else:
            sequence_changed = existing_seq.nucleotide_sequence != dto.sequence
            existing_seq.name = dto.name
            existing_seq.description = dto.description or ""
            existing_seq.nucleotide_sequence = dto.sequence
            existing_seq.length = len(dto.sequence)
            existing_seq.topology = dto.topology
            existing_seq.checksum = checksum

            if sequence_changed:
                # Query highest version number
                v_stmt = select(func.max(SequenceVersionRecord.version_number)).where(
                    SequenceVersionRecord.sequence_id == dto.id
                )
                v_res = await db.execute(v_stmt)
                curr_max = v_res.scalar() or 1

                v_rec = SequenceVersionRecord(
                    id=str(uuid.uuid4())[:16],
                    sequence_id=dto.id,
                    version_number=curr_max + 1,
                    sequence_snapshot=dto.sequence,
                    operation_description=operation_note or "Sequence edit"
                )
                db.add(v_rec)

            # Clear old features to replace with updated list
            await db.execute(delete(SequenceFeatureRecord).where(SequenceFeatureRecord.sequence_id == dto.id))

        # Insert features
        for f in dto.features:
            f_rec = SequenceFeatureRecord(
                id=f.id or str(uuid.uuid4())[:16],
                sequence_id=dto.id,
                name=f.name,
                feature_type=f.feature_type,
                start=f.start,
                end=f.end,
                strand=f.strand,
                color=f.color,
                qualifiers=f.qualifiers or ({"note": [f.notes]} if f.notes else {})
            )
            db.add(f_rec)

        await db.commit()
        return await DbService.get_plasmid(db, dto.id)

    @staticmethod
    async def delete_plasmid(db: AsyncSession, sequence_id: str) -> bool:
        """Deletes a sequence record and all child features and versions unless registered."""
        seq_rec = await db.get(SequenceRecord, sequence_id)
        if not seq_rec:
            return False
        linked_rids = (
            await db.execute(
                select(RegistryEntityRecord.registry_id).where(
                    RegistryEntityRecord.sequence_id == sequence_id
                )
            )
        ).scalars().all()
        if linked_rids:
            joined = ", ".join(linked_rids[:5])
            raise SequenceInUseError(
                f"Cannot delete sequence '{sequence_id}' because it is linked to registered "
                f"entity/entities: {joined}. Unlink or archive them first."
            )
        await db.delete(seq_rec)
        await db.commit()
        return True

    @staticmethod
    async def save_external_reference(db: AsyncSession, accession: str, metadata: dict) -> ExternalReferenceRecord:
        """Caches metadata for on-demand NCBI lookups."""
        ref = ExternalReferenceRecord(
            id=str(uuid.uuid4())[:16],
            accession=accession,
            source="NCBI GenBank",
            record_metadata=metadata
        )
        db.add(ref)
        await db.commit()
        return ref

    @staticmethod
    async def seed_initial_data(db: AsyncSession):
        """Seeds authentic benchmark plasmids and baseline registry records if empty."""
        await DbService.ensure_default_project(db)
        stmt = select(SequenceRecord)
        res = await db.execute(stmt)
        existing = res.scalars().first()
        if existing is None:
            refs = get_reference_plasmids()
            for r in refs:
                await DbService.save_plasmid(db, r, source_format="NCBI GenBank Reference")
            print(f"Database seeded with {len(refs)} reference plasmids.")

        # Register reference plasmids in biological registry if registry is empty
        reg_existing = (await db.execute(select(RegistryEntityRecord.id).limit(1))).scalar_one_or_none()
        if reg_existing is None:
            from app.schemas.registry import RegistryEntityCreate
            for ref_id, schema_meta in [
                ("pUC19", {"backbone": "pUC19", "resistance_marker": "AmpR", "copy_number": "high", "host_organism": "E. coli", "promoter": "Plac"}),
                ("pBR322", {"backbone": "pBR322", "resistance_marker": "AmpR, TetR", "copy_number": "medium", "host_organism": "E. coli"}),
            ]:
                seq_rec = await db.get(SequenceRecord, ref_id)
                if seq_rec:
                    await RegistryService.create_entity(
                        db,
                        RegistryEntityCreate(
                            name=seq_rec.name,
                            entity_type="plasmid",
                            description=seq_rec.description,
                            schema_name="plasmid_v1",
                            status="registered",
                            organization_id=DEFAULT_ORG_ID,
                            project_id=DEFAULT_PROJECT_ID,
                            sequence_id=seq_rec.id,
                            entity_metadata=schema_meta,
                            tags=["reference", "benchmark"],
                        ),
                    )

