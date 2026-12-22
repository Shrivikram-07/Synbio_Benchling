"""
Phase 8 Live PostgreSQL Release-Gate Verification, Adversarial Validation & Benchmarks.

Runs against a real PostgreSQL instance specified by PG_TEST_URL
(e.g., postgresql+asyncpg://postgres@127.0.0.1:5432/syndatax_phase8_test).
Never fabricates results; skips if PG_TEST_URL is not configured.
"""
import asyncio
import os
import statistics
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.pool import NullPool
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.database import Base, get_db
from app.main import app as main_app
from app.models.db_models import (
    OrganizationRecord,
    ProjectRecord,
    RegistryEntityRecord,
    SequenceRecord,
)
from app.models.sample import SampleRecord
from app.schemas.registry import RegistryEntityCreate
from app.schemas.sample import SampleConsumeRequest
from app.schemas.workflow import WorkflowDefinition, WorkflowTaskDefinition
from app.services.db_service import DbService
from app.services.reference_data import PUC19_SEQ
from app.services.registry_service import RegistryConflictError, RegistryService
from app.services.sample_service import SampleService
from app.services.sequence_service import SequenceService
from app.services.workflow_dependency_service import validate_definition

PG_URL = os.environ.get("PG_TEST_URL", "")


def _pct95(samples: list[float]) -> float:
    if not samples:
        return 0.0
    s = sorted(samples)
    idx = max(0, min(len(s) - 1, int(round(0.95 * (len(s) - 1)))))
    return round(s[idx], 2)


@unittest.skipUnless(PG_URL.startswith("postgresql"), "Set PG_TEST_URL to a live postgresql+asyncpg:// URL")
class TestPhase8PostgresReleaseGate(unittest.TestCase):
    def setUp(self):
        # NullPool avoids cross-loop connection reuse between asyncio.run() and Starlette TestClient's loop.
        self.engine = create_async_engine(PG_URL, poolclass=NullPool)
        self.session_factory = async_sessionmaker(bind=self.engine, class_=AsyncSession, expire_on_commit=False)

        async def _reset():
            # Wipe public tables cleanly between test methods while keeping Alembic schema intact
            async with self.engine.begin() as conn:
                tables = (
                    await conn.execute(
                        text(
                            "SELECT tablename FROM pg_tables "
                            "WHERE schemaname = 'public' AND tablename != 'alembic_version'"
                        )
                    )
                ).scalars().all()
                if tables:
                    joined = ", ".join(f'"{t}"' for t in tables)
                    await conn.execute(text(f"TRUNCATE TABLE {joined} RESTART IDENTITY CASCADE"))
            async with self.session_factory() as db:
                await DbService.ensure_default_project(db)
                db.add(OrganizationRecord(id="org_pg_other", name="PG Other Org", slug="pg-other-org"))
                await db.flush()
                db.add(
                    ProjectRecord(
                        id="proj_pg_other",
                        organization_id="org_pg_other",
                        name="PG Restricted Project",
                        owner_id="other_pg_user",
                    )
                )
                await db.flush()
                db.add(
                    SequenceRecord(
                        id="seq_pg_other",
                        project_id="proj_pg_other",
                        name="SecretPGVec",
                        nucleotide_sequence=PUC19_SEQ,
                        length=len(PUC19_SEQ),
                        topology="circular",
                        source_format="NCBI GenBank Reference",
                    )
                )
                db.add(
                    RegistryEntityRecord(
                        id="ent_pg_other",
                        registry_id="PLS-PGSEC1",
                        organization_id="org_pg_other",
                        project_id="proj_pg_other",
                        entity_type="plasmid",
                        name="PG Secret Entity",
                        status="registered",
                        sequence_id="seq_pg_other",
                        entity_metadata={"resistance_marker": "KanR"},
                    )
                )
                await db.commit()

        asyncio.run(_reset())

        async def _override_db():
            async with self.session_factory() as session:
                yield session

        main_app.dependency_overrides[get_db] = _override_db
        self.client = TestClient(main_app)

    def tearDown(self):
        main_app.dependency_overrides.pop(get_db, None)
        self.client.close()
        asyncio.run(self.engine.dispose())

    def _register(self, email: str, name: str):
        r = self.client.post(
            "/api/auth/register",
            json={"email": email, "display_name": name, "password": "StrongPassword123!"},
        )
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["user"], {"Authorization": f"Bearer {r.json()['access_token']}"}

    def test_pg_full_platform_journeys_jsonb_and_security(self):
        user, h = self._register("pg_lead@lab.test", "Dr. PG Lead")

        # Confirm PostgreSQL version & JSONB query operator (@>)
        async def _verify_pg():
            async with self.engine.connect() as conn:
                ver = (await conn.execute(text("SELECT version()"))).scalar_one()
                self.assertIn("PostgreSQL", ver)
                hit = (
                    await conn.execute(
                        text(
                            "SELECT registry_id FROM registry_entities "
                            "WHERE entity_metadata @> '{\"resistance_marker\": \"KanR\"}'::jsonb"
                        )
                    )
                ).scalar_one()
                self.assertEqual(hit, "PLS-PGSEC1")
        asyncio.run(_verify_pg())

        # Create project -> sequence -> registry -> protocol v1/v2 -> ELN -> inventory -> workflow -> insights -> AI
        proj = self.client.post(
            "/api/projects",
            json={"name": "PG Release Study", "organization_id": "default_org"},
            headers=h,
        )
        self.assertEqual(proj.status_code, 201, proj.text)
        pid = proj.json()["id"]

        seq = self.client.post(
            "/api/plasmids",
            json={"id": "pg_puc19", "name": "PG-pUC19", "topology": "circular", "sequence": PUC19_SEQ, "project_id": pid},
            headers=h,
        )
        self.assertEqual(seq.status_code, 200, seq.text)

        ent = self.client.post(
            "/api/registry/entities",
            json={
                "name": "PG pUC19 Master",
                "entity_type": "plasmid",
                "project_id": pid,
                "sequence_id": "pg_puc19",
                "entity_metadata": {"resistance_marker": "AmpR", "copy_number": "high"},
            },
            headers=h,
        )
        self.assertEqual(ent.status_code, 201, ent.text)
        ecode = ent.json()["registry_id"]

        # Edit sequence -> v2, verify diff & usage
        self.assertEqual(
            self.client.post("/api/plasmids/pg_puc19/edit/insert", json={"position": 10, "insert_sequence": "ATGCATGC"}, headers=h).status_code,
            200,
        )
        cmp_r = self.client.get("/api/plasmids/pg_puc19/versions/compare", params={"from_version": 1, "to_version": 2}, headers=h)
        self.assertEqual(cmp_r.status_code, 200, cmp_r.text)
        self.assertEqual(cmp_r.json()["length_delta"], 8)

        # Protocol v1 -> v2, Notebook pinned to v1
        proto = self.client.post("/api/notebook/protocols", json={"name": "PG PCR Proto", "project_id": pid, "status": "active", "content": {"steps": ["95C 3m"]}}, headers=h).json()
        nb = self.client.post("/api/notebook/entries", json={"project_id": pid, "title": "PG Assay", "protocol_id": proto["protocol_code"], "initial_entity_id": ecode, "initial_sequence_revision_number": 1}, headers=h).json()
        self.client.put(f"/api/notebook/protocols/{proto['protocol_code']}", json={"content": {"steps": ["98C 30s"]}, "change_description": "v2"}, headers=h)
        nb_after = self.client.get(f"/api/notebook/entries/{nb['entry_code']}", headers=h).json()
        self.assertEqual(nb_after["protocol"]["version_used"], 1)
        self.assertEqual(nb_after["links"][0]["sequence_revision_number"], 1)

        # Inventory hierarchy, aliquot, move, consume
        lab = self.client.post("/api/inventory/locations", json={"project_id": pid, "name": "PG Lab", "location_type": "laboratory"}, headers=h).json()
        box = self.client.post("/api/inventory/locations", json={"project_id": pid, "parent_location_id": lab["location_code"], "name": "PG Box 1", "location_type": "box"}, headers=h).json()
        smp = self.client.post("/api/inventory/samples", json={"project_id": pid, "registry_entity_id": ecode, "sample_type": "plasmid", "name": "PG Tube", "current_location_id": box["location_code"], "quantity": 50.0, "quantity_unit": "uL"}, headers=h).json()
        aliq = self.client.post(f"/api/inventory/samples/{smp['sample_code']}/aliquot", json={"aliquot_quantity": 20.0, "aliquot_name": "PG Aliquot"}, headers=h).json()["aliquot"]
        self.assertAlmostEqual(aliq["quantity"], 20.0)
        self.assertEqual(self.client.post(f"/api/inventory/samples/{aliq['sample_code']}/consume", json={"quantity": 20.0, "unit": "uL"}, headers=h).json()["sample"]["status"], "depleted")

        # Workflow execution (real Primer3 + Restriction + PCR + pydna)
        self.client.get("/api/workflows/templates", headers=h)
        run = self.client.post("/api/workflows/runs", json={"project_id": pid, "workflow_template_id": "WFT-00001", "name": "PG Workflow Run", "auto_start": True}, headers=h).json()
        rcode = run["run_code"]
        tasks = {t["task_key"]: t for t in self.client.get(f"/api/workflows/runs/{rcode}/tasks", headers=h).json()}
        self.client.post(f"/api/workflows/tasks/{tasks['design']['id']}/complete", headers=h)
        tasks = {t["task_key"]: t for t in self.client.get(f"/api/workflows/runs/{rcode}/tasks", headers=h).json()}
        # Optimistic locking test on PG
        lv = tasks["primers"]["lock_version"]
        p_out = self.client.post(f"/api/workflows/tasks/{tasks['primers']['id']}/execute/primer-design", json={"sequence_id": "pg_puc19", "sequence_revision_number": 1, "target_start": 390, "target_end": 460, "product_size_min": 150, "product_size_max": 400, "num_return": 2, "auto_complete": True}, headers=h)
        self.assertEqual(p_out.status_code, 200, p_out.text)
        # Stale lock fails with 409
        self.assertEqual(self.client.post(f"/api/workflows/tasks/{tasks['primers']['id']}/complete", json={"expected_lock_version": lv}, headers=h).status_code, 409)

        # Insights, Unified Search, Provenance & AI
        dash = self.client.get("/api/insights/dashboard", params={"project_id": pid}, headers=h).json()
        self.assertEqual(dash["total_registry_entities"], 1)
        self.assertEqual(dash["total_samples"], 2)
        srch = self.client.get("/api/insights/search", params={"q": "PG-pUC19"}, headers=h).json()
        self.assertGreaterEqual(srch["total"], 1)
        prov = self.client.get(f"/api/insights/provenance/registry_entity/{ecode}", headers=h).json()
        self.assertGreaterEqual(len(prov["edges"]), 3)
        ai = self.client.post("/api/ai/ask", json={"question": f"Show {ecode} and samples", "project_id": pid}, headers=h).json()
        self.assertTrue(any(c["code"] == ecode for c in ai["citations"]))

        # SQL injection & cross-project IDOR on live PostgreSQL
        sqli = self.client.get("/api/insights/search", params={"q": "'; DROP TABLE registry_entities; --"}, headers=h)
        self.assertEqual(sqli.status_code, 200)
        self.assertEqual(sqli.json()["total"], 0)
        self.assertEqual(self.client.get("/api/registry/entities/PLS-PGSEC1", headers=h).status_code, 403)
        self.assertEqual(self.client.get("/api/plasmids/seq_pg_other", headers=h).status_code, 403)
        self.assertEqual(self.client.post(f"/api/workflows/tasks/{tasks['pcr']['id']}/execute/restriction-analysis", json={"sequence_id": "seq_pg_other"}, headers=h).status_code, 403)

    def test_pg_transaction_rollback_and_concurrency(self):
        user, h = self._register("pg_conc@lab.test", "PG Concurrency")

        # 1. Explicit rollback leaves zero partial rows
        async def _rollback_check():
            async with self.session_factory() as db:
                db.add(OrganizationRecord(id="org_roll_tmp", name="Rollback Org", slug="rollback-org"))
                await db.flush()
                await db.rollback()
            async with self.session_factory() as db:
                self.assertIsNone(await db.get(OrganizationRecord, "org_roll_tmp"))
        asyncio.run(_rollback_check())

        # 2. 5-way concurrent consume on REAL PostgreSQL asyncpg!
        smp = self.client.post(
            "/api/inventory/samples",
            json={"project_id": "default_project", "sample_type": "DNA", "name": "PG Race Tube", "quantity": 10.0, "quantity_unit": "uL"},
            headers=h,
        ).json()

        async def _try_deduct():
            async with self.session_factory() as db:
                rec = await SampleService.resolve_sample(db, smp["id"])
                try:
                    await SampleService.consume_sample(db, rec, SampleConsumeRequest(quantity=4.0, unit="uL"), user_id=user["id"])
                    return "ok"
                except RegistryConflictError:
                    return "conflict"

        outcomes = asyncio.run(self._run_gather([_try_deduct for _ in range(5)]))
        self.assertEqual(outcomes.count("ok"), 2, f"PG concurrency violation: {outcomes}")
        self.assertEqual(outcomes.count("conflict"), 3)
        final_q = self.client.get(f"/api/inventory/samples/{smp['id']}", headers=h).json()["quantity"]
        self.assertAlmostEqual(final_q, 2.0)
        print(f"[PG-CONC] 5-way consume: outcomes={outcomes}, final_qty={final_q} uL")

        # 3. HONEST probe: 8-way concurrent Registry code generation under real PostgreSQL!
        async def _try_reg(i: int):
            async with self.session_factory() as db:
                try:
                    ent = await RegistryService.create_entity(
                        db,
                        RegistryEntityCreate(name=f"ConcEnt {i}", entity_type="plasmid"),
                    )
                    return ("ok", ent.registry_id)
                except Exception as exc:
                    return ("error", type(exc).__name__)

        reg_results = asyncio.run(self._run_gather([lambda idx=i: _try_reg(idx) for i in range(8)]))
        ok_cnt = sum(1 for k, _ in reg_results if k == "ok")
        err_cnt = sum(1 for k, _ in reg_results if k == "error")
        print(f"[PG-CONC] 8-way Registry max+1 code gen (with retry): ok={ok_cnt}, errors={err_cnt}, details={reg_results}")
        self.assertEqual(ok_cnt, 8, f"Expected 8/8 concurrent Registry creations to succeed: {reg_results}")
        self.assertEqual(err_cnt, 0)

    @staticmethod
    async def _run_gather(callables):
        return await asyncio.gather(*[c() for c in callables])

    def test_pg_performance_benchmarks(self):
        _, h = self._register("pg_perf@lab.test", "PG Bench")

        # Seed 100 Registry entities on PostgreSQL
        async def _seed_100():
            async with self.session_factory() as db:
                for i in range(100):
                    db.add(
                        RegistryEntityRecord(
                            id=f"ent_pgb_{i}",
                            registry_id=f"PLS-B{i:04d}",
                            organization_id="default_org",
                            project_id="default_project",
                            entity_type="plasmid",
                            name=f"BenchConstruct {i}",
                            status="registered",
                            entity_metadata={"index": i},
                        )
                    )
                await db.commit()
        t0 = time.perf_counter()
        asyncio.run(_seed_100())
        t_ins = round((time.perf_counter() - t0) * 1000, 1)

        # Measure 10 repeated dashboard, analytics, search & provenance latencies on PG
        dash_ms, an_ms, srch_ms, prov_ms = [], [], [], []
        for _ in range(10):
            s = time.perf_counter()
            self.assertEqual(self.client.get("/api/insights/dashboard", headers=h).status_code, 200)
            dash_ms.append((time.perf_counter() - s) * 1000)

            s = time.perf_counter()
            self.assertEqual(self.client.get("/api/insights/analytics", headers=h).status_code, 200)
            an_ms.append((time.perf_counter() - s) * 1000)

            s = time.perf_counter()
            r = self.client.get("/api/insights/search", params={"q": "BenchConstruct", "limit": 20}, headers=h)
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.json()["total"], 100)
            srch_ms.append((time.perf_counter() - s) * 1000)

            s = time.perf_counter()
            self.assertEqual(self.client.get("/api/insights/provenance/registry_entity/PLS-B0001", headers=h).status_code, 200)
            prov_ms.append((time.perf_counter() - s) * 1000)

        print(f"[PG-PERF] 100 Registry bulk inserts: {t_ins} ms")
        print(f"[PG-PERF] Dashboard (n=10):  median={statistics.median(dash_ms):.1f} ms, p95={_pct95(dash_ms):.1f} ms")
        print(f"[PG-PERF] Analytics (n=10):  median={statistics.median(an_ms):.1f} ms, p95={_pct95(an_ms):.1f} ms")
        print(f"[PG-PERF] Search (n=10):     median={statistics.median(srch_ms):.1f} ms, p95={_pct95(srch_ms):.1f} ms")
        print(f"[PG-PERF] Provenance (n=10): median={statistics.median(prov_ms):.1f} ms, p95={_pct95(prov_ms):.1f} ms")


if __name__ == "__main__":
    unittest.main(verbosity=2)
