"""
Phase 9 Production Candidate Qualification Suite (Live PostgreSQL + Auth Hardening + Pooled Benchmarks).

Requires PG_TEST_URL=postgresql+asyncpg://... for live PostgreSQL tests.
"""
import asyncio
import os
import statistics
import sys
import time
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import httpx
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import settings
from app.core.rate_limit import reset_all as reset_rate_limits
from app.database import get_db
from app.main import app as main_app
from app.models.db_models import ProjectMemberRecord, ProjectRecord, RegistryEntityRecord
from app.models.inventory_transaction import InventoryTransactionRecord
from app.models.workflow import WorkflowTaskRecord
from app.schemas.inventory_location import LocationCreate
from app.schemas.notebook import NotebookEntryCreate
from app.schemas.protocol import ProtocolCreate
from app.schemas.registry import RegistryEntityCreate
from app.schemas.sample import SampleCreate
from app.schemas.workflow import (
    WorkflowDefinition,
    WorkflowRunCreate,
    WorkflowTaskDefinition,
    WorkflowTemplateCreate,
)
from app.services.db_service import DbService
from app.services.inventory_location_service import InventoryLocationService
from app.services.notebook_service import NotebookService
from app.services.protocol_service import ProtocolService
from app.services.registry_service import RegistryService
from app.services.sample_service import SampleService
from app.services.workflow_run_service import WorkflowRunService
from app.services.workflow_template_service import WorkflowTemplateService

PG_URL = os.environ.get("PG_TEST_URL", "")


def _pct95(vals: list[float]) -> float:
    s = sorted(vals)
    return round(s[max(0, min(len(s) - 1, int(round(0.95 * (len(s) - 1)))))], 2)


@unittest.skipUnless(PG_URL.startswith("postgresql"), "Set PG_TEST_URL to a live postgresql+asyncpg:// URL")
class TestPhase9PgProductionQualification(unittest.TestCase):
    def setUp(self):
        reset_rate_limits()

    def test_all_identifier_generators_concurrent_pooled_and_auth_hardening(self):
        async def _run_all():
            engine = create_async_engine(PG_URL, pool_pre_ping=True, pool_size=10, max_overflow=10)
            session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

            async def _override_db():
                async with session_factory() as session:
                    yield session

            main_app.dependency_overrides[get_db] = _override_db
            try:
                # Reset tables cleanly while keeping Alembic schema intact
                async with engine.begin() as conn:
                    tables = (
                        await conn.execute(
                            text(
                                "SELECT tablename FROM pg_tables "
                                "WHERE schemaname = 'public' AND tablename != 'alembic_version'"
                            )
                        )
                    ).scalars().all()
                    if tables:
                        await conn.execute(text(f"TRUNCATE TABLE {', '.join(chr(34)+t+chr(34) for t in tables)} RESTART IDENTITY CASCADE"))

                async with session_factory() as db:
                    await DbService.ensure_default_project(db)

                transport = httpx.ASGITransport(app=main_app)
                async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                    # 1. Register owner & promote on default_project
                    reg = await client.post(
                        "/api/auth/register",
                        json={"email": "p9@lab.test", "display_name": "Phase9 Lead", "password": "StrongPassword123!"},
                    )
                    self.assertEqual(reg.status_code, 201, reg.text)
                    self.assertEqual(reg.headers.get("x-content-type-options"), "nosniff")
                    self.assertEqual(reg.headers.get("x-frame-options"), "DENY")
                    self.assertEqual(reg.headers.get("cache-control"), "no-store")
                    self.assertIn("referrer-policy", {k.lower() for k in reg.headers.keys()})
                    user_id = reg.json()["user"]["id"]
                    token = reg.json()["access_token"]
                    headers = {"Authorization": f"Bearer {token}"}

                    async with session_factory() as db:
                        mem = (
                            await db.execute(
                                select(ProjectMemberRecord).where(
                                    ProjectMemberRecord.project_id == "default_project",
                                    ProjectMemberRecord.user_id == user_id,
                                )
                            )
                        ).scalar_one()
                        mem.role = "owner"
                        await db.commit()

                    # 2. ALL 7 CODE GENERATORS CONCURRENTLY (6-way parallel each on pooled PG!)
                    N = 6

                    async def _mk_reg(i):
                        async with session_factory() as db:
                            e = await RegistryService.create_entity(
                                db, RegistryEntityCreate(name=f"Reg {i}", entity_type="plasmid"), actor_id=user_id
                            )
                            return e.registry_id

                    async def _mk_loc(i):
                        async with session_factory() as db:
                            l = await InventoryLocationService.create_location(
                                db, LocationCreate(project_id="default_project", name=f"Box {i}", location_type="box"), user_id=user_id
                            )
                            return l.location_code

                    async def _mk_smp(i):
                        async with session_factory() as db:
                            s = await SampleService.create_sample(
                                db, SampleCreate(project_id="default_project", sample_type="plasmid", name=f"Smp {i}", quantity=25.0), user_id=user_id
                            )
                            return s.sample_code

                    async def _mk_nb(i):
                        async with session_factory() as db:
                            n = await NotebookService.create_entry(
                                db, NotebookEntryCreate(project_id="default_project", title=f"NB {i}"), user_id=user_id
                            )
                            return n.entry_code

                    async def _mk_prtc(i):
                        async with session_factory() as db:
                            p = await ProtocolService.create_protocol(
                                db, ProtocolCreate(project_id="default_project", name=f"Proto {i}"), user_id=user_id
                            )
                            return p.protocol_code

                    async def _mk_wft(i):
                        async with session_factory() as db:
                            t = await WorkflowTemplateService.create_template(
                                db,
                                WorkflowTemplateCreate(
                                    project_id="default_project",
                                    name=f"Tpl {i}",
                                    definition=WorkflowDefinition(
                                        version=1,
                                        tasks=[WorkflowTaskDefinition(key="t1", name="Step 1", type="manual")],
                                    ),
                                ),
                                user_id=user_id,
                            )
                            return t.workflow_code

                    pls_ids = await asyncio.gather(*[_mk_reg(i) for i in range(N)])
                    loc_ids = await asyncio.gather(*[_mk_loc(i) for i in range(N)])
                    smp_ids = await asyncio.gather(*[_mk_smp(i) for i in range(N)])
                    nb_ids = await asyncio.gather(*[_mk_nb(i) for i in range(N)])
                    prtc_ids = await asyncio.gather(*[_mk_prtc(i) for i in range(N)])
                    wft_ids = await asyncio.gather(*[_mk_wft(i) for i in range(N)])

                    async def _mk_wfr(i):
                        async with session_factory() as db:
                            r = await WorkflowRunService.create_run(
                                db,
                                WorkflowRunCreate(project_id="default_project", workflow_template_id=wft_ids[0], name=f"Run {i}"),
                                user_id=user_id,
                            )
                            return r.run_code

                    wfr_ids = await asyncio.gather(*[_mk_wfr(i) for i in range(N)])

                    for label, ids in [
                        ("PLS", pls_ids),
                        ("LOC", loc_ids),
                        ("SMP", smp_ids),
                        ("NB", nb_ids),
                        ("PRTC", prtc_ids),
                        ("WFT", wft_ids),
                        ("WFR", wfr_ids),
                    ]:
                        self.assertEqual(len(set(ids)), N, f"Duplicate {label} codes generated: {ids}")
                        print(f"[PG-ID-CONC] {label}: {N}/{N} unique -> {sorted(ids)}")

                    # Confirm TXN and TSK codes are also all unique
                    async with session_factory() as db:
                        txns = (await db.execute(select(InventoryTransactionRecord.transaction_code))).scalars().all()
                        tsks = (await db.execute(select(WorkflowTaskRecord.task_code))).scalars().all()
                        self.assertEqual(len(txns), N)
                        self.assertEqual(len(set(txns)), N)
                        self.assertEqual(len(tsks), N)
                        self.assertEqual(len(set(tsks)), N)
                        print(f"[PG-ID-CONC] TXN: {len(txns)}/{N} unique | TSK: {len(tsks)}/{N} unique")

                    # 3. Pooled Performance Benchmarks (REAL connection pool reuse!)
                    async with session_factory() as db:
                        for i in range(100):
                            db.add(
                                RegistryEntityRecord(
                                    id=f"ent_p9_{i}",
                                    registry_id=f"PLS-P9{i:03d}",
                                    organization_id="default_org",
                                    project_id="default_project",
                                    entity_type="plasmid",
                                    name=f"PooledBench {i}",
                                    status="registered",
                                )
                            )
                        await db.commit()

                    # Warm pool
                    await client.get("/api/insights/dashboard", headers=headers)

                    dash_ms, an_ms, srch_ms, prov_ms = [], [], [], []
                    for _ in range(15):
                        t0 = time.perf_counter()
                        self.assertEqual((await client.get("/api/insights/dashboard", headers=headers)).status_code, 200)
                        dash_ms.append((time.perf_counter() - t0) * 1000)

                        t0 = time.perf_counter()
                        self.assertEqual((await client.get("/api/insights/analytics", headers=headers)).status_code, 200)
                        an_ms.append((time.perf_counter() - t0) * 1000)

                        t0 = time.perf_counter()
                        sr = await client.get("/api/insights/search", params={"q": "PooledBench", "limit": 20}, headers=headers)
                        self.assertEqual(sr.status_code, 200)
                        self.assertEqual(sr.json()["total"], 100)
                        srch_ms.append((time.perf_counter() - t0) * 1000)

                        t0 = time.perf_counter()
                        self.assertEqual((await client.get("/api/insights/provenance/registry_entity/PLS-P9001", headers=headers)).status_code, 200)
                        prov_ms.append((time.perf_counter() - t0) * 1000)

                    # Moderate concurrent API burst (12 simultaneous read requests)
                    t0 = time.perf_counter()
                    burst = await asyncio.gather(*[client.get("/api/insights/dashboard", headers=headers) for _ in range(12)])
                    burst_ms = round((time.perf_counter() - t0) * 1000, 1)
                    self.assertTrue(all(r.status_code == 200 for r in burst))

                    print(f"[PG-POOLED] Dashboard (n=15):  median={statistics.median(dash_ms):.1f} ms, p95={_pct95(dash_ms):.1f} ms")
                    print(f"[PG-POOLED] Analytics (n=15):  median={statistics.median(an_ms):.1f} ms, p95={_pct95(an_ms):.1f} ms")
                    print(f"[PG-POOLED] Search (n=15):     median={statistics.median(srch_ms):.1f} ms, p95={_pct95(srch_ms):.1f} ms")
                    print(f"[PG-POOLED] Provenance (n=15): median={statistics.median(prov_ms):.1f} ms, p95={_pct95(prov_ms):.1f} ms")
                    print(f"[PG-POOLED] 12-way concurrent dashboard burst: {burst_ms} ms ({12 / (burst_ms / 1000):.1f} req/s)")

                    # Connection leak check!
                    checked_out = engine.pool.checkedout()
                    self.assertEqual(checked_out, 0, f"Connection leak detected: {checked_out} checked out")
                    print(f"[PG-POOLED] Pool checked out after workload: {checked_out} (no leaks)")

                    # 4. Brute-force rate-limiting check (5 wrong logins -> 6th returns 429)
                    for attempt in range(5):
                        bad = await client.post("/api/auth/login", json={"email": "p9@lab.test", "password": "wrong-password"})
                        self.assertEqual(bad.status_code, 401, f"Expected 401 on failure {attempt + 1}")
                    locked = await client.post("/api/auth/login", json={"email": "p9@lab.test", "password": "StrongPassword123!"})
                    self.assertEqual(locked.status_code, 429)
                    self.assertIn("retry-after", {k.lower() for k in locked.headers.keys()})
                    print("[AUTH] Brute-force lockout verified: 5 fails -> 429 Retry-After")

                    # 5. Server-side JWT logout revocation check
                    self.assertEqual((await client.get("/api/auth/me", headers=headers)).status_code, 200)
                    lo = await client.post("/api/auth/logout", headers=headers)
                    self.assertEqual(lo.status_code, 200)
                    after_lo = await client.get("/api/auth/me", headers=headers)
                    self.assertEqual(after_lo.status_code, 401)
                    print("[AUTH] Server-side JWT revocation on logout verified: /me -> 401")

                    # 6. Production HSTS header check
                    orig_env = settings.ENVIRONMENT
                    try:
                        settings.ENVIRONMENT = "production"
                        prod_h = await client.get("/health")
                        self.assertIn("strict-transport-security", {k.lower() for k in prod_h.headers.keys()})
                    finally:
                        settings.ENVIRONMENT = orig_env
                    print("[AUTH] Production HSTS & security headers verified")
            finally:
                main_app.dependency_overrides.pop(get_db, None)
                await engine.dispose()

        asyncio.run(_run_all())


if __name__ == "__main__":
    unittest.main(verbosity=2)
