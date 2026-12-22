"""Service layer for versioned reusable workflow templates."""
import re
import uuid
from typing import List, Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import list_accessible_project_ids, require_project_access, utcnow
from app.models.db_models import ProjectRecord
from app.models.workflow import WorkflowTemplateRecord, WorkflowTemplateVersionRecord
from app.schemas.workflow import (
    WorkflowDefinition,
    WorkflowTemplateCreate,
    WorkflowTemplateDTO,
    WorkflowTemplateUpdate,
    WorkflowTemplateVersionDTO,
)
from app.services.registry_service import RegistryConflictError, RegistryError, RegistryNotFoundError
from app.services.workflow_dependency_service import validate_definition

CONSTRUCT_VALIDATION_DEFINITION = {
    "name": "Construct Design and Validation",
    "version": 1,
    "tasks": [
        {"key": "design", "name": "Sequence Design", "type": "sequence_design", "required": True, "dependencies": []},
        {"key": "primers", "name": "Primer Design", "type": "primer_design", "required": True, "dependencies": ["design"]},
        {"key": "restriction", "name": "Restriction Analysis", "type": "restriction_analysis", "required": False, "dependencies": ["design"]},
        {"key": "pcr", "name": "PCR Simulation", "type": "PCR", "required": True, "dependencies": ["primers"]},
        {"key": "assembly", "name": "Construct Assembly", "type": "assembly", "required": True, "dependencies": ["pcr"]},
        {"key": "validation", "name": "Sequence Validation", "type": "sequence_validation", "required": True, "dependencies": ["assembly"]},
        {"key": "registry", "name": "Registry Registration", "type": "registry_registration", "required": True, "dependencies": ["validation"]},
        {"key": "eln", "name": "Experimental Documentation", "type": "notebook_entry", "required": True, "dependencies": ["registry"]},
    ],
}


class WorkflowTemplateService:
    @staticmethod
    async def _next_code(db: AsyncSession) -> str:
        from app.core.code_lock import acquire_code_lock
        await acquire_code_lock(db, "WFT")
        existing = (await db.execute(select(WorkflowTemplateRecord.workflow_code))).scalars().all()
        rx = re.compile(r"^WFT-(\d+)$")
        max_n = 0
        for c in existing:
            m = rx.match(c or "")
            if m:
                max_n = max(max_n, int(m.group(1)))
        return f"WFT-{max_n + 1:05d}"

    @staticmethod
    def to_dto(rec: WorkflowTemplateRecord) -> WorkflowTemplateDTO:
        return WorkflowTemplateDTO(
            id=rec.id,
            workflow_code=rec.workflow_code,
            organization_id=rec.organization_id,
            project_id=rec.project_id,
            name=rec.name,
            description=rec.description,
            category=rec.category,
            version_number=rec.version_number,
            status=rec.status,
            definition=rec.definition or {},
            created_by=rec.created_by,
            created_at=rec.created_at,
            updated_at=rec.updated_at,
        )

    @staticmethod
    async def resolve_template(db: AsyncSession, identifier: str) -> Optional[WorkflowTemplateRecord]:
        clean = identifier.strip()
        row = await db.get(WorkflowTemplateRecord, clean)
        if row:
            return row
        return (
            await db.execute(
                select(WorkflowTemplateRecord).where(
                    func.upper(WorkflowTemplateRecord.workflow_code) == clean.upper()
                )
            )
        ).scalar_one_or_none()

    @staticmethod
    async def ensure_default_template(db: AsyncSession) -> None:
        """Seed the global 'Construct Design and Validation' template if no templates exist."""
        existing = (await db.execute(select(WorkflowTemplateRecord.id).limit(1))).scalar_one_or_none()
        if existing is not None:
            return
        now = utcnow()
        tpl = WorkflowTemplateRecord(
            id="wft_default_construct",
            workflow_code="WFT-00001",
            organization_id="default_org",
            project_id=None,
            name="Construct Design and Validation",
            description="End-to-end plasmid design, Primer3 design, restriction check, PCR, pydna assembly, validation, registry, and ELN documentation.",
            category="plasmid_construction",
            version_number=1,
            status="active",
            definition=CONSTRUCT_VALIDATION_DEFINITION,
            created_by="system",
            created_at=now,
            updated_at=now,
        )
        db.add(tpl)
        await db.flush()
        db.add(
            WorkflowTemplateVersionRecord(
                id="wtv_default_construct_v1",
                template_id=tpl.id,
                version_number=1,
                name_snapshot=tpl.name,
                description_snapshot=tpl.description,
                definition_snapshot=CONSTRUCT_VALIDATION_DEFINITION,
                status_snapshot="active",
                author_id="system",
                change_description="Initial built-in template",
                created_at=now,
            )
        )
        await db.commit()

    @staticmethod
    async def list_templates(
        db: AsyncSession,
        user_id: str,
        project_id: Optional[str] = None,
        status: Optional[str] = None,
    ) -> List[WorkflowTemplateDTO]:
        await WorkflowTemplateService.ensure_default_template(db)
        accessible = await list_accessible_project_ids(db, user_id)
        scope = WorkflowTemplateRecord.project_id.is_(None)
        if accessible:
            scope = scope | WorkflowTemplateRecord.project_id.in_(accessible)
        filters = [scope]
        if project_id:
            await require_project_access(db, user_id, project_id, min_role="viewer")
            filters.append((WorkflowTemplateRecord.project_id == project_id) | WorkflowTemplateRecord.project_id.is_(None))
        if status:
            filters.append(WorkflowTemplateRecord.status == status)
        rows = (
            await db.execute(
                select(WorkflowTemplateRecord)
                .where(*filters)
                .order_by(WorkflowTemplateRecord.workflow_code.asc())
            )
        ).scalars().all()
        return [WorkflowTemplateService.to_dto(r) for r in rows]

    @staticmethod
    async def create_template(
        db: AsyncSession,
        payload: WorkflowTemplateCreate,
        user_id: str,
    ) -> WorkflowTemplateDTO:
        val = validate_definition(payload.definition)
        if not val.valid:
            raise RegistryError(f"Invalid workflow definition: {'; '.join(val.errors)}")

        org_id = payload.organization_id
        if payload.project_id:
            await require_project_access(db, user_id, payload.project_id, min_role="editor")
            proj = await db.get(ProjectRecord, payload.project_id)
            if not proj:
                raise RegistryNotFoundError(f"Project '{payload.project_id}' not found.")
            org_id = org_id or proj.organization_id

        now = utcnow()
        def_dict = payload.definition.model_dump()
        def_dict["name"] = def_dict.get("name") or payload.name
        def_dict["version"] = 1

        rec = WorkflowTemplateRecord(
            id=f"wft_{uuid.uuid4().hex[:12]}",
            workflow_code=await WorkflowTemplateService._next_code(db),
            organization_id=org_id,
            project_id=payload.project_id,
            name=payload.name.strip(),
            description=payload.description,
            category=payload.category,
            version_number=1,
            status=payload.status,
            definition=def_dict,
            created_by=user_id,
            created_at=now,
            updated_at=now,
        )
        db.add(rec)
        await db.flush()
        db.add(
            WorkflowTemplateVersionRecord(
                id=f"wtv_{uuid.uuid4().hex[:12]}",
                template_id=rec.id,
                version_number=1,
                name_snapshot=rec.name,
                description_snapshot=rec.description,
                definition_snapshot=def_dict,
                status_snapshot=rec.status,
                author_id=user_id,
                change_description="Initial template version",
                created_at=now,
            )
        )
        await db.commit()
        await db.refresh(rec)
        return WorkflowTemplateService.to_dto(rec)

    @staticmethod
    async def update_template(
        db: AsyncSession,
        identifier: str,
        payload: WorkflowTemplateUpdate,
        user_id: str,
    ) -> WorkflowTemplateDTO:
        rec = await WorkflowTemplateService.resolve_template(db, identifier)
        if not rec:
            raise RegistryNotFoundError(f"Workflow template '{identifier}' not found.")
        if rec.project_id:
            await require_project_access(db, user_id, rec.project_id, min_role="editor")
        elif rec.created_by != user_id:
            raise RegistryConflictError("Only the template creator can modify a global template.")
        if rec.status == "archived":
            raise RegistryConflictError("Archived templates cannot be edited. Duplicate it instead.")

        updates = payload.model_dump(exclude_unset=True)
        if "definition" in updates and payload.definition is not None:
            val = validate_definition(payload.definition)
            if not val.valid:
                raise RegistryError(f"Invalid workflow definition: {'; '.join(val.errors)}")
            d = payload.definition.model_dump()
            d["version"] = rec.version_number + 1
            rec.definition = d
        if "name" in updates and updates["name"] is not None:
            rec.name = updates["name"].strip()
        if "description" in updates:
            rec.description = updates["description"]
        if "category" in updates and updates["category"] is not None:
            rec.category = updates["category"]
        if "status" in updates and updates["status"] is not None:
            rec.status = updates["status"]

        rec.version_number += 1
        rec.updated_at = utcnow()
        db.add(
            WorkflowTemplateVersionRecord(
                id=f"wtv_{uuid.uuid4().hex[:12]}",
                template_id=rec.id,
                version_number=rec.version_number,
                name_snapshot=rec.name,
                description_snapshot=rec.description,
                definition_snapshot=dict(rec.definition or {}),
                status_snapshot=rec.status,
                author_id=user_id,
                change_description=payload.change_description or f"Updated to v{rec.version_number}",
                created_at=utcnow(),
            )
        )
        await db.commit()
        await db.refresh(rec)
        return WorkflowTemplateService.to_dto(rec)

    @staticmethod
    async def duplicate_template(db: AsyncSession, identifier: str, user_id: str) -> WorkflowTemplateDTO:
        src = await WorkflowTemplateService.resolve_template(db, identifier)
        if not src:
            raise RegistryNotFoundError(f"Workflow template '{identifier}' not found.")
        if src.project_id:
            await require_project_access(db, user_id, src.project_id, min_role="viewer")
        return await WorkflowTemplateService.create_template(
            db,
            WorkflowTemplateCreate(
                name=f"{src.name} (Copy)",
                description=src.description,
                category=src.category,
                project_id=src.project_id,
                organization_id=src.organization_id,
                status="draft",
                definition=WorkflowDefinition(**(src.definition or {})),
            ),
            user_id=user_id,
        )

    @staticmethod
    async def archive_template(db: AsyncSession, identifier: str, user_id: str) -> WorkflowTemplateDTO:
        rec = await WorkflowTemplateService.resolve_template(db, identifier)
        if not rec:
            raise RegistryNotFoundError(f"Workflow template '{identifier}' not found.")
        if rec.project_id:
            await require_project_access(db, user_id, rec.project_id, min_role="editor")
        elif rec.created_by != user_id:
            raise RegistryConflictError("Only the template creator can archive a global template.")
        rec.status = "archived"
        rec.updated_at = utcnow()
        await db.commit()
        await db.refresh(rec)
        return WorkflowTemplateService.to_dto(rec)

    @staticmethod
    async def list_versions(db: AsyncSession, identifier: str, user_id: str) -> List[WorkflowTemplateVersionDTO]:
        rec = await WorkflowTemplateService.resolve_template(db, identifier)
        if not rec:
            raise RegistryNotFoundError(f"Workflow template '{identifier}' not found.")
        if rec.project_id:
            await require_project_access(db, user_id, rec.project_id, min_role="viewer")
        rows = (
            await db.execute(
                select(WorkflowTemplateVersionRecord)
                .where(WorkflowTemplateVersionRecord.template_id == rec.id)
                .order_by(WorkflowTemplateVersionRecord.version_number.desc())
            )
        ).scalars().all()
        return [
            WorkflowTemplateVersionDTO(
                id=v.id,
                template_id=v.template_id,
                version_number=v.version_number,
                name_snapshot=v.name_snapshot,
                description_snapshot=v.description_snapshot,
                definition_snapshot=v.definition_snapshot or {},
                status_snapshot=v.status_snapshot,
                author_id=v.author_id,
                change_description=v.change_description,
                created_at=v.created_at,
            )
            for v in rows
        ]
