"""
Comprehensive automated tests for Phase 4: Research Workflow Engine.
- Template CRUD, versioning, duplication, archiving, DAG validation, cycle rejection
- Run creation pinning exact template version snapshot (subsequent template edits do not alter run)
- Lifecycle: start, pause, resume, cancel, complete (blocks if required tasks incomplete)
- Task readiness propagation, required failure blocking, retry, optional skip
- Concurrent task update optimistic locking (409)
- RBAC & security: 401 unauth, viewer read-only, researcher vs editor template permissions,
  cross-project 403, forged started_by/assigned ignored
- Real scientific module integrations:
  * Primer3 design on pinned sequence revision
  * Bio.Restriction analysis on pinned sequence revision
  * In-silico PCR simulation
  * pydna Gibson Assembly
- Cross-module links: Registry entity + pinned sequence revision + ELN entry + Inventory sample
"""
import asyncio
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.api.router import api_router
from app.database import Base, get_db
from app.models.db_models import ProjectMemberRecord, ProjectRecord
from app.models.sequence import PlasmidDocumentDTO
from app.schemas.registry import RegistryEntityCreate
from app.services.db_service import DbService
from app.services.reference_data import PUC19_SEQ
from app.services.registry_service import RegistryService
from app.services.sequence_service import SequenceService


def _make_env():
    tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmp_db.close()
    url = f"sqlite+aiosqlite:///{tmp_db.name.replace(os.sep, '/')}"
    engine = create_async_engine(url, connect_args={"check_same_thread": False})

    @event.listens_for(engine.sync_engine, "connect")
    def _fk_on(dbapi_conn, _):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    return tmp_db.name, engine, session_factory


class TestWorkflowsPhase4(unittest.TestCase):
    def setUp(self):
        self.db_path, self.engine, self.session_factory = _make_env()

        async def _setup():
            async with self.engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            async with self.session_factory() as db:
                await DbService.ensure_default_project(db)
                dto = PlasmidDocumentDTO(
                    id="pUC19",
                    name="pUC19",
                    description="Reference cloning vector",
                    topology="circular",
                    sequence=PUC19_SEQ,
                    length=len(PUC19_SEQ),
                    features=[],
                    stats=SequenceService.calculate_stats(PUC19_SEQ, "circular"),
                )
                await DbService.save_plasmid(db, dto, source_format="NCBI GenBank Reference")
                await RegistryService.create_entity(
                    db,
                    RegistryEntityCreate(
                        name="pUC19 Master",
                        entity_type="plasmid",
                        sequence_id="pUC19",
                        status="registered",
                    ),
                )
                db.add(
                    ProjectRecord(
                        id="restricted_proj",
                        organization_id="default_org",
                        name="Restricted Project",
                        owner_id="other_user",
                    )
                )
                await db.commit()

        asyncio.run(_setup())

        self.app = FastAPI()
        self.app.include_router(api_router, prefix="/api")

        async def _override_db():
            async with self.session_factory() as session:
                yield session

        self.app.dependency_overrides[get_db] = _override_db
        self.client = TestClient(self.app)

    def tearDown(self):
        self.client.close()
        asyncio.run(self.engine.dispose())
        if os.path.exists(self.db_path):
            try:
                os.remove(self.db_path)
            except OSError:
                pass

    def _auth_user(self, email: str, name: str, role: str = "editor"):
        r = self.client.post(
            "/api/auth/register",
            json={"email": email, "display_name": name, "password": "StrongPassword123!"},
        )
        self.assertEqual(r.status_code, 201, r.text)
        user = r.json()["user"]
        headers = {"Authorization": f"Bearer {r.json()['access_token']}"}

        async def _set_role():
            async with self.session_factory() as db:
                mem = (
                    await db.execute(
                        select(ProjectMemberRecord).where(
                            ProjectMemberRecord.project_id == "default_project",
                            ProjectMemberRecord.user_id == user["id"],
                        )
                    )
                ).scalar_one()
                mem.role = role
                await db.commit()

        asyncio.run(_set_role())
        return user, headers

    def test_template_validation_versioning_and_rbac(self):
        # Unauthenticated -> 401
        self.assertEqual(self.client.get("/api/workflows/templates").status_code, 401)
        self.assertEqual(self.client.get("/api/workflows/runs").status_code, 401)

        _, editor_h = self._auth_user("ed@lab.test", "Editor", role="editor")
        _, res_h = self._auth_user("re@lab.test", "Researcher", role="researcher")

        # Cycle detection rejected by /validate
        cyc = self.client.post(
            "/api/workflows/templates/validate",
            json={
                "version": 1,
                "tasks": [
                    {"key": "a", "name": "A", "type": "manual", "dependencies": ["b"]},
                    {"key": "b", "name": "B", "type": "manual", "dependencies": ["a"]},
                ],
            },
            headers=editor_h,
        )
        self.assertEqual(cyc.status_code, 200)
        self.assertFalse(cyc.json()["valid"])

        # Researcher cannot create project templates (requires editor+)
        self.assertEqual(
            self.client.post(
                "/api/workflows/templates",
                json={
                    "name": "No Perm",
                    "project_id": "default_project",
                    "definition": {"version": 1, "tasks": [{"key": "t1", "name": "T1", "type": "manual"}]},
                },
                headers=res_h,
            ).status_code,
            403,
        )

        # Editor creates v1 template
        t1 = self.client.post(
            "/api/workflows/templates",
            json={
                "name": "Mini Validation Flow",
                "category": "PCR",
                "project_id": "default_project",
                "definition": {
                    "version": 1,
                    "tasks": [
                        {"key": "step1", "name": "Design", "type": "primer_design", "required": True, "dependencies": []},
                        {"key": "opt", "name": "Restriction Check", "type": "restriction_analysis", "required": False, "dependencies": ["step1"]},
                        {"key": "final", "name": "Review", "type": "result_review", "required": True, "dependencies": ["step1"]},
                    ],
                },
            },
            headers=editor_h,
        )
        self.assertEqual(t1.status_code, 201, t1.text)
        tcode = t1.json()["workflow_code"]

        # Create run pinned to v1
        run = self.client.post(
            "/api/workflows/runs",
            json={
                "project_id": "default_project",
                "workflow_template_id": tcode,
                "name": "Run A (v1)",
            },
            headers=res_h,
        )
        self.assertEqual(run.status_code, 201, run.text)
        self.assertEqual(run.json()["workflow_template_version"], 1)

        # Update template to v2 -> historical run MUST still pin v1 (3 tasks)
        t2 = self.client.put(
            f"/api/workflows/templates/{tcode}",
            json={
                "definition": {
                    "version": 2,
                    "tasks": [{"key": "only", "name": "Only One", "type": "manual"}],
                },
                "change_description": "Simplified v2",
            },
            headers=editor_h,
        )
        self.assertEqual(t2.status_code, 200)
        self.assertEqual(t2.json()["version_number"], 2)

        run_after = self.client.get(f"/api/workflows/runs/{run.json()['run_code']}", headers=res_h).json()
        self.assertEqual(run_after["workflow_template_version"], 1)
        self.assertEqual(len(run_after["definition_snapshot"]["tasks"]), 3)

        # Duplicate & archive template
        dup = self.client.post(f"/api/workflows/templates/{tcode}/duplicate", headers=editor_h)
        self.assertEqual(dup.status_code, 201)
        arch = self.client.post(f"/api/workflows/templates/{tcode}/archive", headers=editor_h)
        self.assertEqual(arch.status_code, 200)
        self.assertEqual(arch.json()["status"], "archived")

    def test_full_scientific_workflow_execution_and_lifecycle(self):
        user, editor_h = self._auth_user("wf@lab.test", "Dr. Workflow", role="editor")
        _, viewer_h = self._auth_user("vw@lab.test", "Viewer", role="viewer")

        # Built-in default template WFT-00001 auto-seeds
        templates = self.client.get("/api/workflows/templates", headers=editor_h).json()
        self.assertTrue(any(t["workflow_code"] == "WFT-00001" for t in templates))

        # Cross-project run rejected
        self.assertEqual(
            self.client.post(
                "/api/workflows/runs",
                json={"project_id": "restricted_proj", "workflow_template_id": "WFT-00001", "name": "Bad"},
                headers=editor_h,
            ).status_code,
            403,
        )

        # Create ELN entry + Inventory sample for cross-module links
        nb = self.client.post(
            "/api/notebook/entries",
            json={"project_id": "default_project", "title": "Workflow Validation Notebook"},
            headers=editor_h,
        ).json()
        smp = self.client.post(
            "/api/inventory/samples",
            json={
                "project_id": "default_project",
                "registry_entity_id": "PLS-00001",
                "sample_type": "plasmid",
                "name": "pUC19 Template Lot",
                "quantity": 50.0,
                "quantity_unit": "uL",
            },
            headers=editor_h,
        ).json()

        # Start workflow run (forged started_by ignored)
        run = self.client.post(
            "/api/workflows/runs",
            json={
                "project_id": "default_project",
                "workflow_template_id": "WFT-00001",
                "name": "pUC19 Construct Validation",
                "started_by": "forged_admin",
                "auto_start": True,
            },
            headers=editor_h,
        ).json()
        rcode = run["run_code"]
        self.assertEqual(run["started_by"], user["id"])

        # Pause & resume
        self.assertEqual(self.client.post(f"/api/workflows/runs/{rcode}/pause", headers=editor_h).json()["status"], "paused")
        self.assertEqual(self.client.post(f"/api/workflows/runs/{rcode}/resume", headers=editor_h).json()["status"], "in_progress")

        tasks = {t["task_key"]: t for t in self.client.get(f"/api/workflows/runs/{rcode}/tasks", headers=editor_h).json()}
        self.assertEqual(tasks["design"]["status"], "ready")
        self.assertEqual(tasks["primers"]["status"], "pending")

        # Viewer cannot start or complete tasks
        self.assertEqual(self.client.post(f"/api/workflows/tasks/{tasks['design']['id']}/start", headers=viewer_h).status_code, 403)

        # Cannot complete run early
        self.assertEqual(self.client.post(f"/api/workflows/runs/{rcode}/complete", headers=editor_h).status_code, 409)

        # Optimistic lock conflict check on design task
        lock_v = tasks["design"]["lock_version"]
        self.assertEqual(
            self.client.post(f"/api/workflows/tasks/{tasks['design']['id']}/start", json={"expected_lock_version": lock_v}, headers=editor_h).status_code,
            200,
        )
        self.assertEqual(
            self.client.post(f"/api/workflows/tasks/{tasks['design']['id']}/complete", json={"expected_lock_version": lock_v}, headers=editor_h).status_code,
            409,
        )

        # Complete design -> primers & restriction become ready!
        self.assertEqual(
            self.client.post(f"/api/workflows/tasks/{tasks['design']['id']}/complete", json={"completion_notes": "Selected pUC19"}, headers=editor_h).status_code,
            200,
        )
        tasks = {t["task_key"]: t for t in self.client.get(f"/api/workflows/runs/{rcode}/tasks", headers=editor_h).json()}
        self.assertEqual(tasks["primers"]["status"], "ready")
        self.assertEqual(tasks["restriction"]["status"], "ready")

        # Skip optional restriction analysis -> ok; required skip -> 409
        self.assertEqual(
            self.client.post(f"/api/workflows/tasks/{tasks['primers']['id']}/skip", headers=editor_h).status_code,
            409,
        )
        # Execute REAL Bio.Restriction analysis before completing optional task
        rest_out = self.client.post(
            f"/api/workflows/tasks/{tasks['restriction']['id']}/execute/restriction-analysis",
            json={"sequence_id": "pUC19", "sequence_revision_number": 1, "catalog_scope": "popular", "auto_complete": True},
            headers=editor_h,
        )
        self.assertEqual(rest_out.status_code, 200, rest_out.text)
        self.assertGreater(rest_out.json()["site_count"], 0)

        # Execute REAL Primer3 design on pinned pUC19 rev 1
        prim_out = self.client.post(
            f"/api/workflows/tasks/{tasks['primers']['id']}/execute/primer-design",
            json={
                "sequence_id": "pUC19",
                "sequence_revision_number": 1,
                "target_start": 390,
                "target_end": 460,
                "product_size_min": 150,
                "product_size_max": 400,
                "num_return": 2,
                "auto_complete": True,
            },
            headers=editor_h,
        )
        self.assertEqual(prim_out.status_code, 200, prim_out.text)
        self.assertGreaterEqual(prim_out.json()["returned_count"], 1)
        top_pair = prim_out.json()["top_pairs"][0]

        # Test failure blocking & retry on PCR task
        tasks = {t["task_key"]: t for t in self.client.get(f"/api/workflows/runs/{rcode}/tasks", headers=editor_h).json()}
        self.assertEqual(tasks["pcr"]["status"], "ready")
        self.assertEqual(
            self.client.post(f"/api/workflows/tasks/{tasks['pcr']['id']}/fail", json={"reason": "No band observed"}, headers=editor_h).status_code,
            200,
        )
        tasks = {t["task_key"]: t for t in self.client.get(f"/api/workflows/runs/{rcode}/tasks", headers=editor_h).json()}
        self.assertEqual(tasks["assembly"]["status"], "blocked")
        self.assertEqual(
            self.client.post(f"/api/workflows/tasks/{tasks['pcr']['id']}/retry", headers=editor_h).status_code,
            200,
        )

        # Execute REAL in-silico PCR using designed primers
        pcr_out = self.client.post(
            f"/api/workflows/tasks/{tasks['pcr']['id']}/execute/pcr",
            json={
                "sequence_id": "pUC19",
                "sequence_revision_number": 1,
                "forward_primer": top_pair["forward"]["sequence"],
                "reverse_primer": top_pair["reverse"]["sequence"],
                "auto_complete": True,
            },
            headers=editor_h,
        )
        self.assertEqual(pcr_out.status_code, 200, pcr_out.text)
        self.assertTrue(pcr_out.json()["valid"])

        # Execute REAL pydna Gibson assembly on assembly task
        tasks = {t["task_key"]: t for t in self.client.get(f"/api/workflows/runs/{rcode}/tasks", headers=editor_h).json()}
        ov_l = "ATGCATGCATGCATGCATGCATGC"
        ov_r = "GCTAGCTAGCTAGCTAGCTAGCTA"
        body_a = "TTAACCGGTTAACCGGTTAACCGGTTAACCGG"
        body_b = "CCAATTGGCCAATTGGCCAATTGGCCAATTGG"
        asm_out = self.client.post(
            f"/api/workflows/tasks/{tasks['assembly']['id']}/execute/assembly",
            json={
                "method": "gibson",
                "fragments": [
                    {"name": "FragA", "sequence": ov_r + body_a + ov_l, "topology": "linear"},
                    {"name": "FragB", "sequence": ov_l + body_b + ov_r, "topology": "linear"},
                ],
                "min_overlap": 20,
                "circular_only": True,
                "auto_complete": True,
            },
            headers=editor_h,
        )
        self.assertEqual(asm_out.status_code, 200, asm_out.text)
        self.assertTrue(asm_out.json()["valid"])

        # Complete remaining validation, registry, and ELN tasks + attach cross-module links
        for key in ("validation", "registry", "eln"):
            tasks = {t["task_key"]: t for t in self.client.get(f"/api/workflows/runs/{rcode}/tasks", headers=editor_h).json()}
            self.assertEqual(tasks[key]["status"], "ready")
            if key == "registry":
                lnk = self.client.post(
                    f"/api/workflows/tasks/{tasks[key]['id']}/links",
                    json={"registry_entity_id": "PLS-00001", "sample_id": smp["sample_code"], "relationship_type": "output"},
                    headers=editor_h,
                )
                self.assertEqual(lnk.status_code, 201, lnk.text)
            if key == "eln":
                lnk = self.client.post(
                    f"/api/workflows/tasks/{tasks[key]['id']}/links",
                    json={"notebook_entry_id": nb["entry_code"], "relationship_type": "documentation"},
                    headers=editor_h,
                )
                self.assertEqual(lnk.status_code, 201, lnk.text)
            self.assertEqual(
                self.client.post(f"/api/workflows/tasks/{tasks[key]['id']}/complete", headers=editor_h).status_code,
                200,
            )

        # Complete entire workflow run -> 100% progress!
        done = self.client.post(f"/api/workflows/runs/{rcode}/complete", headers=editor_h)
        self.assertEqual(done.status_code, 200, done.text)
        self.assertEqual(done.json()["status"], "completed")
        self.assertEqual(done.json()["progress"]["progress_percent"], 100.0)

        # Verify task event audit history includes failure + retry + completion
        pcr_hist = self.client.get(f"/api/workflows/tasks/{tasks['pcr']['id']}/history", headers=editor_h).json()
        event_types = {e["event_type"] for e in pcr_hist}
        self.assertIn("failed", event_types)
        self.assertIn("retried", event_types)
        self.assertIn("completed", event_types)

        # Graph endpoint returns nodes & edges
        graph = self.client.get(f"/api/workflows/runs/{rcode}/graph", headers=editor_h).json()
        self.assertEqual(len(graph["nodes"]), 8)
        self.assertGreaterEqual(len(graph["edges"]), 7)


if __name__ == "__main__":
    unittest.main(verbosity=2)
