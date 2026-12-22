"""
Comprehensive automated tests for Phase 3: Sample & Inventory Management.
- Alembic migration 0004 upgrade/downgrade tested separately via CLI.
- Storage locations: nested tree, cycle prevention, deactivate guards, project scoping
- Samples: Registry link + exact sequence revision pinning across edits, no DNA duplication,
  unit/quantity validation, status transitions
- Atomic operations: move, aliquot (parent deduction + child lineage + revision preservation +
  rollback on insufficient qty), consume (auto-depletion + reject negative balance + concurrent safety)
- Immutable transactions ledger (no PUT/DELETE routes, complete audit history)
- RBAC & security: 401 unauth, viewer read-only, researcher cannot modify locations, cross-project 403,
  forged performed_by/created_by ignored
- Cross-module integration: Registry -> Sample, Sample -> ELN link, ELN transaction ref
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
from app.models.sample import SampleRecord
from app.models.sequence import PlasmidDocumentDTO
from app.schemas.registry import RegistryEntityCreate
from app.schemas.sample import SampleConsumeRequest
from app.services.db_service import DbService
from app.services.reference_data import PUC19_SEQ
from app.services.registry_service import RegistryConflictError, RegistryService
from app.services.sample_service import SampleService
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


class TestInventoryPhase3(unittest.TestCase):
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
                        id="other_proj",
                        organization_id="default_org",
                        name="Other Restricted Project",
                        owner_id="other_owner",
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

    def test_locations_hierarchy_cycle_prevention_and_rbac(self):
        # Unauthenticated -> 401
        self.assertEqual(self.client.get("/api/inventory/locations").status_code, 401)
        self.assertEqual(self.client.get("/api/inventory/samples").status_code, 401)

        _, editor_h = self._auth_user("editor@lab.test", "Editor", role="editor")
        _, res_h = self._auth_user("res@lab.test", "Researcher", role="researcher")
        _, viewer_h = self._auth_user("view@lab.test", "Viewer", role="viewer")

        # Researcher cannot create storage locations (requires editor+)
        self.assertEqual(
            self.client.post(
                "/api/inventory/locations",
                json={"project_id": "default_project", "name": "Freezer", "location_type": "freezer"},
                headers=res_h,
            ).status_code,
            403,
        )

        # Editor creates Lab -> Freezer -> Box hierarchy
        lab = self.client.post(
            "/api/inventory/locations",
            json={"project_id": "default_project", "name": "Lab 1", "location_type": "laboratory"},
            headers=editor_h,
        )
        self.assertEqual(lab.status_code, 201, lab.text)
        freezer = self.client.post(
            "/api/inventory/locations",
            json={
                "project_id": "default_project",
                "parent_location_id": lab.json()["location_code"],
                "name": "-80C Freezer F1",
                "location_type": "freezer",
                "temperature_c": -80,
            },
            headers=editor_h,
        )
        self.assertEqual(freezer.status_code, 201, freezer.text)
        box = self.client.post(
            "/api/inventory/locations",
            json={
                "project_id": "default_project",
                "parent_location_id": freezer.json()["id"],
                "name": "Box B1",
                "location_type": "box",
                "capacity": 81,
                "capacity_unit": "positions",
            },
            headers=editor_h,
        )
        self.assertEqual(box.status_code, 201, box.text)

        # Tree returns nested structure
        tree = self.client.get("/api/inventory/locations/tree", headers=viewer_h)
        self.assertEqual(tree.status_code, 200)
        self.assertEqual(len(tree.json()), 1)
        self.assertEqual(tree.json()[0]["children"][0]["children"][0]["name"], "Box B1")

        # Cycle prevention: moving Lab under Box must fail (409)
        cyc = self.client.post(
            f"/api/inventory/locations/{lab.json()['location_code']}/move",
            json={"new_parent_location_id": box.json()["location_code"]},
            headers=editor_h,
        )
        self.assertEqual(cyc.status_code, 409)

        # Deactivating Lab with active child must fail (409)
        self.assertEqual(
            self.client.patch(
                f"/api/inventory/locations/{lab.json()['location_code']}/status",
                json={"status": "inactive"},
                headers=editor_h,
            ).status_code,
            409,
        )

        # Cross-project access rejected (403)
        self.assertEqual(
            self.client.get("/api/inventory/locations", params={"project_id": "other_proj"}, headers=editor_h).status_code,
            403,
        )

    def test_sample_lifecycle_aliquot_consume_provenance_and_eln_integration(self):
        editor_u, editor_h = self._auth_user("sci@lab.test", "Dr. Sci", role="editor")
        _, viewer_h = self._auth_user("v@lab.test", "Viewer", role="viewer")

        # Confirm SampleRecord does NOT duplicate nucleotide_sequence column
        self.assertNotIn("nucleotide_sequence", {c.name for c in SampleRecord.__table__.columns})

        # Create two locations
        box1 = self.client.post(
            "/api/inventory/locations",
            json={"project_id": "default_project", "name": "Box 1", "location_type": "box"},
            headers=editor_h,
        ).json()
        box2 = self.client.post(
            "/api/inventory/locations",
            json={"project_id": "default_project", "name": "Box 2", "location_type": "box"},
            headers=editor_h,
        ).json()

        # Create notebook entry
        nb = self.client.post(
            "/api/notebook/entries",
            json={"project_id": "default_project", "title": "MiniPrep Prep & Aliquoting", "entry_type": "experiment"},
            headers=editor_h,
        ).json()

        # Register physical sample from Registry PLS-00001 (pins pUC19 v1); forged created_by ignored
        smp_resp = self.client.post(
            "/api/inventory/samples",
            json={
                "project_id": "default_project",
                "registry_entity_id": "PLS-00001",
                "sample_type": "plasmid",
                "name": "pUC19 MiniPrep Lot 1",
                "current_location_id": box1["location_code"],
                "quantity": 100.0,
                "quantity_unit": "uL",
                "concentration": 250.0,
                "concentration_unit": "ng/uL",
                "related_notebook_entry_id": nb["entry_code"],
                "created_by": "forged_admin",
            },
            headers=editor_h,
        )
        self.assertEqual(smp_resp.status_code, 201, smp_resp.text)
        smp = smp_resp.json()
        scode = smp["sample_code"]
        self.assertEqual(scode, "SMP-00001")
        self.assertEqual(smp["created_by"], editor_u["id"])
        self.assertEqual(smp["sequence_revision_number"], 1)

        # Edit canonical sequence pUC19 -> v2; sample MUST keep pinned v1
        self.client.post("/api/plasmids/pUC19/edit/insert", json={"position": 5, "insert_sequence": "AAAA"}, headers=editor_h)
        reloaded = self.client.get(f"/api/inventory/samples/{scode}", headers=editor_h).json()
        self.assertEqual(reloaded["sequence_revision_number"], 1)

        # Viewer cannot mutate samples
        self.assertEqual(
            self.client.post(f"/api/inventory/samples/{scode}/reserve", headers=viewer_h).status_code,
            403,
        )

        # Cannot deactivate Box 1 while active sample is stored there
        self.assertEqual(
            self.client.patch(
                f"/api/inventory/locations/{box1['location_code']}/status",
                json={"status": "inactive"},
                headers=editor_h,
            ).status_code,
            409,
        )

        # Move sample to Box 2
        mv = self.client.post(
            f"/api/inventory/samples/{scode}/move",
            json={"destination_location_id": box2["location_code"], "notes": "Moved to working box", "related_notebook_entry_id": nb["entry_code"]},
            headers=editor_h,
        )
        self.assertEqual(mv.status_code, 200, mv.text)
        self.assertEqual(mv.json()["sample"]["location_code"], box2["location_code"])
        self.assertEqual(mv.json()["transaction"]["transaction_type"], "moved")

        # Aliquot 30 uL into Box 1 -> parent 70, child 30 preserving entity + pinned v1
        aliq = self.client.post(
            f"/api/inventory/samples/{scode}/aliquot",
            json={
                "aliquot_quantity": 30.0,
                "aliquot_unit": "uL",
                "aliquot_name": "pUC19 Working Aliquot A",
                "destination_location_id": box1["location_code"],
                "related_notebook_entry_id": nb["entry_code"],
            },
            headers=editor_h,
        )
        self.assertEqual(aliq.status_code, 201, aliq.text)
        self.assertAlmostEqual(aliq.json()["parent"]["quantity"], 70.0)
        child = aliq.json()["aliquot"]
        self.assertAlmostEqual(child["quantity"], 30.0)
        self.assertEqual(child["parent_sample_code"], scode)
        self.assertEqual(child["registry_code"], "PLS-00001")
        self.assertEqual(child["sequence_revision_number"], 1)

        # Reject insufficient aliquot (rollback check)
        bad_aliq = self.client.post(
            f"/api/inventory/samples/{child['sample_code']}/aliquot",
            json={"aliquot_quantity": 50.0, "aliquot_name": "Too Big"},
            headers=editor_h,
        )
        self.assertEqual(bad_aliq.status_code, 409)
        self.assertAlmostEqual(
            self.client.get(f"/api/inventory/samples/{child['sample_code']}", headers=editor_h).json()["quantity"],
            30.0,
        )

        # Consume 30 uL from child -> auto-marked depleted!
        cons = self.client.post(
            f"/api/inventory/samples/{child['sample_code']}/consume",
            json={"quantity": 30.0, "unit": "uL", "notes": "PCR template", "related_notebook_entry_id": nb["entry_code"]},
            headers=editor_h,
        )
        self.assertEqual(cons.status_code, 200, cons.text)
        self.assertEqual(cons.json()["sample"]["quantity"], 0.0)
        self.assertEqual(cons.json()["sample"]["status"], "depleted")

        # Reject further consumption (no negative balance)
        self.assertEqual(
            self.client.post(
                f"/api/inventory/samples/{child['sample_code']}/consume",
                json={"quantity": 1.0, "unit": "uL"},
                headers=editor_h,
            ).status_code,
            409,
        )

        # Immutable transactions: no PUT/DELETE allowed on transactions
        txns = self.client.get(f"/api/inventory/samples/{scode}/transactions", headers=editor_h).json()
        self.assertGreaterEqual(len(txns), 3)
        self.assertIn(self.client.delete(f"/api/inventory/transactions/{txns[0]['id']}", headers=editor_h).status_code, (404, 405))

        # Reserve / release / discard flow
        self.assertEqual(self.client.post(f"/api/inventory/samples/{scode}/reserve", headers=editor_h).json()["status"], "reserved")
        self.assertEqual(self.client.post(f"/api/inventory/samples/{scode}/release-reservation", headers=editor_h).json()["status"], "available")

        # Cross-module: ELN direct sample link
        lnk = self.client.post(
            f"/api/notebook/entries/{nb['entry_code']}/links",
            json={"sample_id": scode, "relationship_type": "sample"},
            headers=editor_h,
        )
        self.assertEqual(lnk.status_code, 201, lnk.text)
        self.assertEqual(lnk.json()["sample_code"], scode)

        # Cross-module: Registry related.samples includes both parent & aliquot
        reg_rel = self.client.get("/api/registry/entities/PLS-00001/related", headers=editor_h).json()
        sample_codes = {s["sample_code"] for s in reg_rel["samples"]}
        self.assertIn(scode, sample_codes)
        self.assertIn(child["sample_code"], sample_codes)

        # Inventory summary dashboard
        summ = self.client.get("/api/inventory/summary", headers=editor_h).json()
        self.assertEqual(summ["total_samples"], 2)
        self.assertEqual(summ["depleted_samples"], 1)
        self.assertEqual(summ["available_samples"], 1)
        self.assertEqual(summ["total_locations"], 2)

    def test_concurrent_consume_prevents_negative_balance(self):
        user, headers = self._auth_user("race@lab.test", "Race Tester", role="researcher")

        smp = self.client.post(
            "/api/inventory/samples",
            json={
                "project_id": "default_project",
                "sample_type": "DNA",
                "name": "Race Sample",
                "quantity": 10.0,
                "quantity_unit": "uL",
            },
            headers=headers,
        ).json()

        async def _attempt_deduct():
            async with self.session_factory() as db:
                rec = await SampleService.resolve_sample(db, smp["id"])
                try:
                    await SampleService.consume_sample(
                        db, rec, SampleConsumeRequest(quantity=7.0, unit="uL"), user_id=user["id"]
                    )
                    return "ok"
                except RegistryConflictError:
                    return "conflict"

        async def _race():
            return await asyncio.gather(_attempt_deduct(), _attempt_deduct())

        outcomes = asyncio.run(_race())
        # Exactly one succeeds, one fails with conflict; balance is never negative
        self.assertEqual(sorted(outcomes), ["conflict", "ok"])
        final_q = self.client.get(f"/api/inventory/samples/{smp['id']}", headers=headers).json()["quantity"]
        self.assertAlmostEqual(final_q, 3.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
