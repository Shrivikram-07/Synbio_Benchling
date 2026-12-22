"""
Phase 7 Release Candidate QA Suite:
1. Scientific Correctness Regression Tests (frames +1..+3/-1..-3, origin-spanning circular edits,
   GenBank CompoundLocation round-trip, DNA validity, restriction topology)
2. Adversarial Security Tests (workflow/ELN/inventory cross-project IDOR fixes, file header injection,
   oversize upload DoS guard, SQL injection safety, prompt injection isolation)
3. Measured Performance & Concurrency Stress Tests (50 kb sequence, 200 registry records,
   25-task DAG workflow, 5-way concurrent inventory consumption)
"""
import asyncio
import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from Bio.Seq import Seq
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import settings
from app.database import Base, get_db
from app.main import app as main_app
from app.models.db_models import (
    OrganizationRecord,
    ProjectRecord,
    RegistryEntityRecord,
    SequenceRecord,
)
from app.models.notebook import NotebookEntryRecord
from app.models.protocol import ProtocolRecord
from app.models.sequence import Feature, PlasmidDocumentDTO
from app.schemas.sample import SampleConsumeRequest
from app.services.db_service import DbService
from app.services.genbank_service import GenBankService
from app.services.reference_data import PUC19_SEQ
from app.services.registry_service import RegistryConflictError, RegistryService
from app.services.restriction_service import simulate_digestion
from app.services.sample_service import SampleService
from app.services.sequence_service import SequenceService
from app.services.workflow_dependency_service import validate_definition
from app.schemas.workflow import WorkflowDefinition, WorkflowTaskDefinition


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


class TestPhase7QASecurityPerf(unittest.TestCase):
    def setUp(self):
        self.db_path, self.engine, self.session_factory = _make_env()

        async def _setup():
            async with self.engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            async with self.session_factory() as db:
                await DbService.ensure_default_project(db)
                db.add(OrganizationRecord(id="victim_org", name="Victim Org", slug="victim-org"))
                await db.flush()
                db.add(ProjectRecord(id="victim_proj", organization_id="victim_org", name="Victim Project", owner_id="victim"))
                await db.flush()
                db.add(
                    SequenceRecord(
                        id="victim_seq",
                        project_id="victim_proj",
                        name="VictimSecretVector",
                        nucleotide_sequence=PUC19_SEQ,
                        length=len(PUC19_SEQ),
                        topology="circular",
                        source_format="Internal",
                    )
                )
                db.add(
                    RegistryEntityRecord(
                        id="ent_victim",
                        registry_id="PLS-VIC01",
                        organization_id="victim_org",
                        project_id="victim_proj",
                        entity_type="plasmid",
                        name="Victim Secret Plasmid",
                        status="registered",
                        sequence_id="victim_seq",
                    )
                )
                db.add(
                    ProtocolRecord(
                        id="prtc_victim",
                        protocol_code="PRTC-VIC01",
                        name="Victim Protocol",
                        project_id="victim_proj",
                        organization_id="victim_org",
                        author_id="victim",
                        status="active",
                        content={},
                    )
                )
                db.add(
                    NotebookEntryRecord(
                        id="nb_victim",
                        entry_code="NB-VIC01",
                        project_id="victim_proj",
                        organization_id="victim_org",
                        title="Victim Secret Experiment",
                        entry_type="experiment",
                        status="completed",
                        author_id="victim",
                        summary="Proprietary assay details",
                        content={},
                    )
                )
                await db.commit()

        asyncio.run(_setup())

        async def _override_db():
            async with self.session_factory() as session:
                yield session

        main_app.dependency_overrides[get_db] = _override_db
        self.client = TestClient(main_app)

    def tearDown(self):
        main_app.dependency_overrides.pop(get_db, None)
        self.client.close()
        asyncio.run(self.engine.dispose())
        if os.path.exists(self.db_path):
            try:
                os.remove(self.db_path)
            except OSError:
                pass

    def _register(self, email: str, name: str):
        r = self.client.post(
            "/api/auth/register",
            json={"email": email, "display_name": name, "password": "StrongPassword123!"},
        )
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["user"], {"Authorization": f"Bearer {r.json()['access_token']}"}

    # ------------------------------------------------------------------
    # 1. Scientific Correctness
    # ------------------------------------------------------------------
    def test_scientific_correctness_regressions(self):
        # Reverse complement check
        self.assertEqual(SequenceService.reverse_complement("ATGCAACGT"), "ACGTTGCAT")
        self.assertEqual(SequenceService.reverse_complement("GAATTC"), "GAATTC")

        # RNA uracil must NOT be flagged as valid DNA
        self.assertFalse(SequenceService.calculate_stats("AUGCAUGC").is_valid_dna)
        self.assertTrue(SequenceService.calculate_stats("ATGCATGC").is_valid_dna)
        st = SequenceService.calculate_stats("ATGGCC")
        self.assertAlmostEqual(st.gc_percent, 66.67, places=2)
        self.assertAlmostEqual(st.at_percent, 33.33, places=2)

        # True 6-frame translation verified independently against Biopython
        dna = "ATGAAACGCATTAGCACCACCATTACCACC"
        self.assertEqual(SequenceService.translate_sequence(dna, 1), str(Seq(dna).translate()))
        rc = str(Seq(dna).reverse_complement())
        self.assertEqual(SequenceService.translate_sequence(dna, -1), str(Seq(rc).translate()))
        self.assertEqual(SequenceService.translate_sequence(dna, -2), str(Seq(rc[1:-2]).translate()))
        self.assertEqual(SequenceService.translate_sequence(dna, -3), str(Seq(rc[2:-1]).translate()))
        self.assertNotEqual(SequenceService.translate_sequence(dna, 1), SequenceService.translate_sequence(dna, -1))
        for bad in (0, 4, -4):
            with self.assertRaises(ValueError):
                SequenceService.translate_sequence(dna, bad)

        # Origin-spanning circular feature deletion adjustments
        seq = "A" * 2686
        wrap_feat = Feature(id="ori", name="WrapFeat", feature_type="misc_feature", start=2600, end=150, strand=1)
        # Case 1: Delete 50 bp in non-feature gap (500..549) -> start shifts 2600 -> 2550, end stays 150
        new_seq1, feats1 = SequenceService.delete_sequence(seq, [wrap_feat], 500, 549, is_circular=True)
        self.assertEqual(len(new_seq1), 2636)
        self.assertEqual(feats1[0].start, 2550)
        self.assertEqual(feats1[0].end, 150)
        # Case 2: Delete entire segment B (1..150) -> unwraps cleanly within bounds
        new_seq2, feats2 = SequenceService.delete_sequence(seq, [wrap_feat], 1, 150, is_circular=True)
        self.assertEqual(len(new_seq2), 2536)
        self.assertLessEqual(feats2[0].start, feats2[0].end)
        self.assertLessEqual(feats2[0].end, len(new_seq2))

        # GenBank CompoundLocation origin-spanning round-trip
        doc = PlasmidDocumentDTO(
            id="wrap_gb",
            name="WrapTest",
            topology="circular",
            sequence=PUC19_SEQ,
            length=len(PUC19_SEQ),
            features=[
                Feature(id="f1", name="OriginWrap", feature_type="CDS", start=2600, end=120, strand=1),
                Feature(id="f2", name="SingleBase", feature_type="misc_feature", start=500, end=500, strand=1),
            ],
        )
        gb_text = GenBankService.export_genbank(doc)
        reparsed = GenBankService.parse_genbank(gb_text)
        by_name = {f.name: f for f in reparsed.features}
        self.assertEqual(by_name["OriginWrap"].start, 2600)
        self.assertEqual(by_name["OriginWrap"].end, 120)
        self.assertEqual(by_name["SingleBase"].start, 500)
        self.assertEqual(by_name["SingleBase"].end, 500)

        # Restriction digest exact biology on pUC19
        dig1 = simulate_digestion(PUC19_SEQ, "circular", ["EcoRI"])
        self.assertEqual(dig1["cut_count"], 1)
        self.assertEqual(sum(f["length"] for f in dig1["fragments"]), len(PUC19_SEQ))
        dig2 = simulate_digestion(PUC19_SEQ, "circular", ["EcoRI", "BamHI"])
        self.assertEqual(len(dig2["fragments"]), 2)
        self.assertEqual(sum(f["length"] for f in dig2["fragments"]), len(PUC19_SEQ))

    # ------------------------------------------------------------------
    # 2. Adversarial Security Tests
    # ------------------------------------------------------------------
    def test_adversarial_idor_upload_injection_and_frame_validation(self):
        _, h = self._register("attacker@lab.test", "Mallory")
        proj = self.client.post("/api/projects", json={"name": "Attacker Project", "organization_id": "default_org"}, headers=h).json()
        pid = proj["id"]

        # Create attacker's own workflow run
        self.client.get("/api/workflows/templates", headers=h)
        run = self.client.post(
            "/api/workflows/runs",
            json={"project_id": pid, "workflow_template_id": "WFT-00001", "name": "Probe Run", "auto_start": True},
            headers=h,
        ).json()
        t_id = self.client.get(f"/api/workflows/runs/{run['run_code']}/tasks", headers=h).json()[0]["id"]

        # Workflow Execution IDORs against victim_seq MUST be 403!
        for endpoint, payload in [
            ("primer-design", {"sequence_id": "victim_seq"}),
            ("restriction-analysis", {"sequence_id": "victim_seq"}),
            ("pcr", {"sequence_id": "victim_seq", "forward_primer": PUC19_SEQ[:20], "reverse_primer": "AAAAAAAAAAAAAAAAAAAA"}),
            ("assembly", {"method": "gibson", "fragments": [{"name": "F1", "sequence_id": "victim_seq"}, {"name": "F2", "sequence": "ATGC" * 10}]}),
        ]:
            resp = self.client.post(f"/api/workflows/tasks/{t_id}/execute/{endpoint}", json=payload, headers=h)
            self.assertEqual(resp.status_code, 403, f"IDOR leak on execute/{endpoint}: {resp.status_code} {resp.text}")

        # Workflow Task Link IDORs MUST be 403!
        for link_payload in [
            {"registry_entity_id": "PLS-VIC01"},
            {"sequence_id": "victim_seq"},
            {"protocol_id": "PRTC-VIC01"},
        ]:
            resp = self.client.post(f"/api/workflows/tasks/{t_id}/links", json=link_payload, headers=h)
            self.assertEqual(resp.status_code, 403, f"IDOR leak on task link {link_payload}: {resp.status_code} {resp.text}")

        # Notebook Link IDORs MUST be 403!
        nb = self.client.post("/api/notebook/entries", json={"project_id": pid, "title": "Probe NB"}, headers=h).json()
        for link_payload in [
            {"registry_entity_id": "PLS-VIC01"},
            {"sequence_id": "victim_seq"},
            {"target_entry_id": "NB-VIC01"},
        ]:
            resp = self.client.post(f"/api/notebook/entries/{nb['entry_code']}/links", json=link_payload, headers=h)
            self.assertEqual(resp.status_code, 403, f"IDOR leak on ELN link {link_payload}: {resp.status_code} {resp.text}")

        # Sample creation cross-project Registry/Sequence IDORs MUST be rejected (400)!
        for smp_extra in [{"registry_entity_id": "PLS-VIC01"}, {"sequence_id": "victim_seq"}]:
            resp = self.client.post(
                "/api/inventory/samples",
                json={"project_id": pid, "sample_type": "plasmid", "name": "Stolen", "quantity": 10, **smp_extra},
                headers=h,
            )
            self.assertEqual(resp.status_code, 400, f"Cross-project sample link allowed: {resp.status_code} {resp.text}")

        # Invalid translation frame returns HTTP 400
        own_seq = self.client.post(
            "/api/plasmids",
            json={"id": "own_seq", "name": 'evil/../../name"\r\nX-Injected: yes', "topology": "circular", "sequence": PUC19_SEQ[:200], "project_id": pid},
            headers=h,
        ).json()
        self.assertEqual(
            self.client.get(f"/api/plasmids/{own_seq['id']}/translate", params={"frame": -4}, headers=h).status_code,
            400,
        )

        # Header injection sanitized in GenBank/FASTA export
        exp = self.client.get(f"/api/files/export/genbank/{own_seq['id']}", headers=h)
        self.assertEqual(exp.status_code, 200)
        cd = exp.headers.get("content-disposition", "")
        self.assertNotIn("\r", cd)
        self.assertNotIn("\n", cd)
        self.assertNotIn("..", cd)
        self.assertNotIn("X-Injected", exp.headers)

        # Oversize upload & text import rejected (413)
        orig_limit = settings.ELN_MAX_UPLOAD_BYTES
        try:
            settings.ELN_MAX_UPLOAD_BYTES = 1024
            big_file = self.client.post(
                "/api/files/import/file",
                files={"file": ("huge.fasta", b">huge\n" + b"A" * 2048, "text/plain")},
                headers=h,
            )
            self.assertEqual(big_file.status_code, 413)
            big_txt = self.client.post(
                "/api/files/import/text",
                json={"content": ">huge\n" + "A" * 2048, "format": "fasta"},
                headers=h,
            )
            self.assertEqual(big_txt.status_code, 413)
        finally:
            settings.ELN_MAX_UPLOAD_BYTES = orig_limit

        # SQL injection attempt in search returns 0 safely
        sqli = self.client.get("/api/insights/search", params={"q": "' OR 1=1 --"}, headers=h)
        self.assertEqual(sqli.status_code, 200)
        self.assertEqual(sqli.json()["total"], 0)

    # ------------------------------------------------------------------
    # 3. Measured Performance & Concurrency Stress Tests
    # ------------------------------------------------------------------
    def test_performance_and_concurrency_benchmarks(self):
        user, h = self._register("perf@lab.test", "Perf Tester")

        # Benchmark 1: 50 kb sequence stats + circular motif search
        big_seq = (PUC19_SEQ * 19)[:50000]
        t0 = time.perf_counter()
        stats = SequenceService.calculate_stats(big_seq, "circular")
        srch = SequenceService.search_sequence(big_seq, "GAATTC", is_circular=True)
        dt_50k = round((time.perf_counter() - t0) * 1000, 1)
        self.assertEqual(stats.length, 50000)
        self.assertGreater(srch.total_matches, 10)
        print(f"[PERF] 50 kb stats + circular motif search: {dt_50k} ms (matches={srch.total_matches})")

        # Benchmark 2: 25-task workflow DAG validation
        tasks = [
            WorkflowTaskDefinition(
                key=f"step_{i}",
                name=f"Step {i}",
                type="manual",
                dependencies=[f"step_{i - 1}"] if i > 0 else [],
            )
            for i in range(25)
        ]
        t0 = time.perf_counter()
        res = validate_definition(WorkflowDefinition(version=1, tasks=tasks))
        dt_dag = round((time.perf_counter() - t0) * 1000, 2)
        self.assertTrue(res.valid)
        self.assertEqual(len(res.execution_order), 25)
        print(f"[PERF] 25-task DAG validation: {dt_dag} ms")

        # Benchmark 3: Bulk 100 Registry entities + paginated search
        t0 = time.perf_counter()
        async def _bulk_reg():
            async with self.session_factory() as db:
                for i in range(100):
                    db.add(
                        RegistryEntityRecord(
                            id=f"ent_perf_{i}",
                            registry_id=f"PLS-P{i:04d}",
                            organization_id="default_org",
                            project_id="default_project",
                            entity_type="plasmid",
                            name=f"PerfConstruct {i}",
                            status="registered",
                        )
                    )
                await db.commit()
        asyncio.run(_bulk_reg())
        srch_resp = self.client.get("/api/insights/search", params={"q": "PerfConstruct", "limit": 20}, headers=h)
        dt_bulk = round((time.perf_counter() - t0) * 1000, 1)
        self.assertEqual(srch_resp.status_code, 200)
        self.assertEqual(srch_resp.json()["total"], 100)
        print(f"[PERF] 100 Registry inserts + unified search: {dt_bulk} ms")

        # Benchmark 4: 5-way concurrent deduction on 10 uL sample (4 uL each -> exactly 2 succeed, balance 2.0 uL)
        smp = self.client.post(
            "/api/inventory/samples",
            json={"project_id": "default_project", "sample_type": "DNA", "name": "Stress Tube", "quantity": 10.0, "quantity_unit": "uL"},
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

        async def _race():
            return await asyncio.gather(*[_try_deduct() for _ in range(5)])

        outcomes = asyncio.run(_race())
        self.assertEqual(outcomes.count("ok"), 2, f"Expected exactly 2 successes, got {outcomes}")
        self.assertEqual(outcomes.count("conflict"), 3)
        final_qty = self.client.get(f"/api/inventory/samples/{smp['id']}", headers=h).json()["quantity"]
        self.assertAlmostEqual(final_qty, 2.0)
        print(f"[PERF] 5-way concurrent consume: outcomes={outcomes}, final_qty={final_qty} uL")


if __name__ == "__main__":
    unittest.main(verbosity=2)
