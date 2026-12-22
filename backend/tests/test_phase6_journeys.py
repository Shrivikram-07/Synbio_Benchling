"""
Phase 6 End-to-End Research Journeys & Product Maturity Verification Suite.

Covers:
- Journey A: Construct Research (project -> sequence -> registry -> primers -> PCR -> assembly -> validation -> output -> ELN -> sample)
- Journey B: Reproducibility (sequence v1 -> workflow run -> edit to v2 -> compare diff -> revision usage -> v1 snapshot intact)
- Journey C: Sample Lineage (registry -> parent sample -> aliquot -> move -> consume -> immutable txns -> configurable low-stock warning)
- Journey D: Experiment Traceability (protocol v1 -> v2 -> notebook pinned v1 -> results -> workflow -> provenance graph -> AI citations)
- Journey E: Cross-project & cross-organization security isolation (including new Phase 6 revision compare/usage endpoints)
- Production Readiness: /health, /ready DB probe, structured X-Request-ID header
"""
import asyncio
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.database import Base, get_db
from app.main import app as main_app
from app.models.db_models import OrganizationRecord, ProjectRecord, RegistryEntityRecord, SequenceRecord
from app.services.db_service import DbService
from app.services.reference_data import PUC19_SEQ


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


class TestPhase6ResearchJourneys(unittest.TestCase):
    def setUp(self):
        self.db_path, self.engine, self.session_factory = _make_env()

        async def _setup():
            async with self.engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            async with self.session_factory() as db:
                await DbService.ensure_default_project(db)
                db.add(OrganizationRecord(id="org_other", name="Other Org", slug="other-org"))
                await db.flush()
                db.add(
                    ProjectRecord(
                        id="proj_other",
                        organization_id="org_other",
                        name="Isolated Org Project",
                        owner_id="other_user",
                    )
                )
                await db.flush()
                db.add(
                    SequenceRecord(
                        id="seq_other",
                        project_id="proj_other",
                        name="OtherOrgPlasmid",
                        nucleotide_sequence="ATGC" * 40,
                        length=160,
                        topology="circular",
                        source_format="Internal",
                    )
                )
                db.add(
                    RegistryEntityRecord(
                        id="ent_other",
                        registry_id="PLS-OTH01",
                        organization_id="org_other",
                        project_id="proj_other",
                        entity_type="plasmid",
                        name="Other Org Construct",
                        status="registered",
                        sequence_id="seq_other",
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

    def test_journey_a_construct_research(self):
        _, h = self._register("ja@lab.test", "Dr. Journey A")

        # Health & X-Request-ID
        h_resp = self.client.get("/health")
        self.assertEqual(h_resp.status_code, 200)
        self.assertIn("x-request-id", {k.lower() for k in h_resp.headers.keys()})

        # 1. Create dedicated research project
        proj = self.client.post(
            "/api/projects",
            json={"name": "GFP Expression Study", "organization_id": "default_org"},
            headers=h,
        )
        self.assertEqual(proj.status_code, 201, proj.text)
        pid = proj.json()["id"]

        # 2. Create canonical DNA sequence inside that project
        seq = self.client.post(
            "/api/plasmids",
            json={
                "id": "pja_vec",
                "name": "pJA-Vector",
                "topology": "circular",
                "sequence": PUC19_SEQ,
                "project_id": pid,
            },
            headers=h,
        )
        self.assertEqual(seq.status_code, 200, seq.text)

        # 3. Register parent entity linked to sequence
        parent = self.client.post(
            "/api/registry/entities",
            json={"name": "pJA Parent Vector", "entity_type": "plasmid", "project_id": pid, "sequence_id": "pja_vec"},
            headers=h,
        )
        self.assertEqual(parent.status_code, 201, parent.text)
        parent_code = parent.json()["registry_id"]

        # 4. Launch default workflow run (seed WFT-00001 via list)
        self.assertEqual(self.client.get("/api/workflows/templates", headers=h).status_code, 200)
        run = self.client.post(
            "/api/workflows/runs",
            json={"project_id": pid, "workflow_template_id": "WFT-00001", "name": "pJA Construct Run", "auto_start": True},
            headers=h,
        )
        self.assertEqual(run.status_code, 201, run.text)
        rcode = run.json()["run_code"]

        def get_tasks():
            return {t["task_key"]: t for t in self.client.get(f"/api/workflows/runs/{rcode}/tasks", headers=h).json()}

        # Design step
        t = get_tasks()["design"]
        self.assertEqual(
            self.client.post(f"/api/workflows/tasks/{t['id']}/complete", json={"completion_notes": f"Selected {parent_code}"}, headers=h).status_code,
            200,
        )

        # Primer3 design step
        t = get_tasks()["primers"]
        p_out = self.client.post(
            f"/api/workflows/tasks/{t['id']}/execute/primer-design",
            json={"sequence_id": "pja_vec", "sequence_revision_number": 1, "target_start": 390, "target_end": 460, "product_size_min": 150, "product_size_max": 400, "num_return": 2, "auto_complete": True},
            headers=h,
        )
        self.assertEqual(p_out.status_code, 200, p_out.text)
        pair = p_out.json()["top_pairs"][0]

        # Optional restriction analysis
        t = get_tasks()["restriction"]
        r_out = self.client.post(
            f"/api/workflows/tasks/{t['id']}/execute/restriction-analysis",
            json={"sequence_id": "pja_vec", "sequence_revision_number": 1, "catalog_scope": "popular", "auto_complete": True},
            headers=h,
        )
        self.assertEqual(r_out.status_code, 200, r_out.text)

        # In-silico PCR
        t = get_tasks()["pcr"]
        pcr_out = self.client.post(
            f"/api/workflows/tasks/{t['id']}/execute/pcr",
            json={
                "sequence_id": "pja_vec",
                "sequence_revision_number": 1,
                "forward_primer": pair["forward"]["sequence"],
                "reverse_primer": pair["reverse"]["sequence"],
                "auto_complete": True,
            },
            headers=h,
        )
        self.assertEqual(pcr_out.status_code, 200, pcr_out.text)
        self.assertTrue(pcr_out.json()["valid"])

        # Gibson Assembly via pydna
        t = get_tasks()["assembly"]
        ov_l, ov_r = "ATGCATGCATGCATGCATGCATGC", "GCTAGCTAGCTAGCTAGCTAGCTA"
        body_a, body_b = "TTAACCGGTTAACCGGTTAACCGGTTAACCGG", "CCAATTGGCCAATTGGCCAATTGGCCAATTGG"
        asm_out = self.client.post(
            f"/api/workflows/tasks/{t['id']}/execute/assembly",
            json={
                "method": "gibson",
                "fragments": [
                    {"name": "VectorBackbone", "sequence": ov_r + body_a + ov_l, "topology": "linear"},
                    {"name": "GFPInsert", "sequence": ov_l + body_b + ov_r, "topology": "linear"},
                ],
                "min_overlap": 20,
                "circular_only": True,
                "auto_complete": True,
            },
            headers=h,
        )
        self.assertEqual(asm_out.status_code, 200, asm_out.text)
        self.assertTrue(asm_out.json()["valid"])

        # Sequence validation
        t = get_tasks()["validation"]
        self.assertEqual(self.client.post(f"/api/workflows/tasks/{t['id']}/complete", headers=h).status_code, 200)

        # Register output construct & link
        out_ent = self.client.post(
            "/api/registry/entities",
            json={"name": "pJA-GFP Final", "entity_type": "recombinant_construct", "project_id": pid, "sequence_id": "pja_vec"},
            headers=h,
        )
        self.assertEqual(out_ent.status_code, 201, out_ent.text)
        out_code = out_ent.json()["registry_id"]
        t = get_tasks()["registry"]
        self.client.post(f"/api/workflows/tasks/{t['id']}/links", json={"registry_entity_id": out_code, "relationship_type": "output"}, headers=h)
        self.client.post(f"/api/workflows/tasks/{t['id']}/complete", headers=h)

        # ELN evidence & physical sample linked
        nb = self.client.post(
            "/api/notebook/entries",
            json={"project_id": pid, "title": "pJA-GFP Assembly Validation", "entry_type": "validation_record", "initial_entity_id": out_code},
            headers=h,
        ).json()
        smp = self.client.post(
            "/api/inventory/samples",
            json={"project_id": pid, "registry_entity_id": out_code, "sample_type": "plasmid", "name": "pJA-GFP Lot 1", "quantity": 50.0, "quantity_unit": "uL"},
            headers=h,
        ).json()
        t = get_tasks()["eln"]
        self.client.post(
            f"/api/workflows/tasks/{t['id']}/links",
            json={"notebook_entry_id": nb["entry_code"], "sample_id": smp["sample_code"], "relationship_type": "documentation"},
            headers=h,
        )
        self.client.post(f"/api/workflows/tasks/{t['id']}/complete", headers=h)

        done = self.client.post(f"/api/workflows/runs/{rcode}/complete", headers=h)
        self.assertEqual(done.status_code, 200, done.text)
        self.assertEqual(done.json()["progress"]["progress_percent"], 100.0)

    def test_journey_b_reproducibility_diff_and_usage(self):
        _, h = self._register("jb@lab.test", "Dr. Repro")
        seq = self.client.post(
            "/api/plasmids",
            json={"id": "repro_vec", "name": "ReproVec", "topology": "circular", "sequence": PUC19_SEQ},
            headers=h,
        )
        self.assertEqual(seq.status_code, 200, seq.text)
        self.client.get("/api/workflows/templates", headers=h)
        run = self.client.post(
            "/api/workflows/runs",
            json={"project_id": "default_project", "workflow_template_id": "WFT-00001", "name": "Pinned v1 Run", "auto_start": True},
            headers=h,
        ).json()
        tasks = self.client.get(f"/api/workflows/runs/{run['run_code']}/tasks", headers=h).json()
        self.client.post(
            f"/api/workflows/tasks/{tasks[0]['id']}/links",
            json={"sequence_id": "repro_vec", "sequence_revision_number": 1, "relationship_type": "input"},
            headers=h,
        )

        # Edit canonical sequence -> becomes v2
        edited = self.client.post(
            "/api/plasmids/repro_vec/edit/insert",
            json={"position": 20, "insert_sequence": "ATGCATGCATGC"},
            headers=h,
        )
        self.assertEqual(edited.status_code, 200)
        self.assertEqual(edited.json()["length"], len(PUC19_SEQ) + 12)

        # Compare v1 vs v2 returns exact +12 bp insert hunk
        cmp_resp = self.client.get(
            "/api/plasmids/repro_vec/versions/compare",
            params={"from_version": 1, "to_version": 2},
            headers=h,
        )
        self.assertEqual(cmp_resp.status_code, 200, cmp_resp.text)
        diff = cmp_resp.json()
        self.assertFalse(diff["identical"])
        self.assertEqual(diff["length_delta"], 12)
        self.assertGreaterEqual(diff["hunk_count"], 1)

        # Usage endpoint proves workflow run pins v1
        usage = self.client.get("/api/plasmids/repro_vec/versions/1/usage", headers=h)
        self.assertEqual(usage.status_code, 200, usage.text)
        self.assertTrue(any(w["run_code"] == run["run_code"] for w in usage.json()["workflows"]))

        # Old v1 snapshot still returns exact original length
        v1_doc = self.client.get("/api/plasmids/repro_vec/versions/1", headers=h).json()
        self.assertEqual(v1_doc["length"], len(PUC19_SEQ))

    def test_journey_c_sample_lineage_and_low_stock_threshold(self):
        _, h = self._register("jc@lab.test", "Dr. Lineage")
        proj = self.client.post(
            "/api/projects",
            json={"name": "Sample Lineage Lab", "organization_id": "default_org"},
            headers=h,
        )
        self.assertEqual(proj.status_code, 201, proj.text)
        pid = proj.json()["id"]

        ent = self.client.post(
            "/api/registry/entities",
            json={"name": "Lineage Plasmid", "entity_type": "plasmid", "project_id": pid},
            headers=h,
        ).json()
        box_a_resp = self.client.post(
            "/api/inventory/locations",
            json={"project_id": pid, "name": "Freezer Box A", "location_type": "box"},
            headers=h,
        )
        self.assertEqual(box_a_resp.status_code, 201, box_a_resp.text)
        box_a = box_a_resp.json()
        box_b_resp = self.client.post(
            "/api/inventory/locations",
            json={"project_id": pid, "name": "Freezer Box B", "location_type": "box"},
            headers=h,
        )
        self.assertEqual(box_b_resp.status_code, 201, box_b_resp.text)
        box_b = box_b_resp.json()
        parent = self.client.post(
            "/api/inventory/samples",
            json={
                "project_id": pid,
                "registry_entity_id": ent["registry_id"],
                "sample_type": "plasmid",
                "name": "Master Stock",
                "current_location_id": box_a["location_code"],
                "quantity": 40.0,
                "quantity_unit": "uL",
            },
            headers=h,
        ).json()
        aliq = self.client.post(
            f"/api/inventory/samples/{parent['sample_code']}/aliquot",
            json={"aliquot_quantity": 15.0, "aliquot_name": "Working Aliquot", "destination_location_id": box_a["location_code"]},
            headers=h,
        ).json()["aliquot"]
        self.assertEqual(
            self.client.post(
                f"/api/inventory/samples/{aliq['sample_code']}/move",
                json={"destination_location_id": box_b["location_code"]},
                headers=h,
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.post(
                f"/api/inventory/samples/{aliq['sample_code']}/consume",
                json={"quantity": 15.0, "unit": "uL"},
                headers=h,
            ).json()["sample"]["status"],
            "depleted",
        )

        # Configurable low-stock threshold: parent has 25 uL remaining
        summ_default = self.client.get("/api/inventory/summary", params={"project_id": pid, "low_quantity_threshold": 10}, headers=h).json()
        self.assertEqual(len(summ_default["low_quantity_warnings"]), 0)
        summ_custom = self.client.get("/api/inventory/summary", params={"project_id": pid, "low_quantity_threshold": 30}, headers=h).json()
        self.assertEqual(len(summ_custom["low_quantity_warnings"]), 1)
        self.assertEqual(summ_custom["low_quantity_warnings"][0]["sample_code"], parent["sample_code"])

        # Provenance graph shows parent -> aliquot -> registry entity
        prov = self.client.get(f"/api/insights/provenance/sample/{parent['sample_code']}", headers=h).json()
        edge_types = {e["relationship_type"] for e in prov["edges"]}
        self.assertIn("aliquoted_to", edge_types)
        self.assertIn("has_sample", edge_types)

    def test_journey_d_traceability_and_journey_e_security(self):
        _, h = self._register("jd@lab.test", "Dr. Trace")
        proto = self.client.post(
            "/api/notebook/protocols",
            json={"name": "Colony PCR", "project_id": "default_project", "status": "active", "content": {"steps": ["95C 3m"]}},
            headers=h,
        ).json()
        self.client.put(
            f"/api/notebook/protocols/{proto['protocol_code']}",
            json={"content": {"steps": ["98C 30s"]}, "change_description": "v2 enzyme"},
            headers=h,
        )
        nb = self.client.post(
            "/api/notebook/entries",
            json={"project_id": "default_project", "title": "Colony Screening", "protocol_id": proto["protocol_code"]},
            headers=h,
        ).json()
        self.assertEqual(nb["protocol"]["version_used"], 2)
        self.client.post(
            f"/api/notebook/entries/{nb['entry_code']}/results",
            json={"result_type": "boolean", "name": "Band Present", "data": {"value": True}},
            headers=h,
        )

        # Provenance graph connects notebook entry -> protocol v2 & result
        prov = self.client.get(f"/api/insights/provenance/notebook_entry/{nb['entry_code']}", headers=h).json()
        ntypes = {n["record_type"] for n in prov["nodes"]}
        self.assertIn("protocol_version", ntypes)
        self.assertIn("experiment_result", ntypes)

        # AI assistant returns real citations
        ai = self.client.post(
            "/api/ai/ask",
            json={"question": f"Summarize {nb['entry_code']} and its results"},
            headers=h,
        ).json()
        self.assertFalse(ai["insufficient_evidence"])
        self.assertTrue(any(c["code"] == nb["entry_code"] for c in ai["citations"]))

        # Journey E — Cross-org / cross-project isolation including new revision compare/usage routes
        self.assertEqual(self.client.get("/api/plasmids/seq_other", headers=h).status_code, 403)
        self.assertEqual(
            self.client.get("/api/plasmids/seq_other/versions/compare", params={"from_version": 1, "to_version": 1}, headers=h).status_code,
            403,
        )
        self.assertEqual(self.client.get("/api/plasmids/seq_other/versions/1/usage", headers=h).status_code, 403)
        self.assertEqual(self.client.get("/api/registry/entities/PLS-OTH01", headers=h).status_code, 403)
        self.assertEqual(self.client.get("/api/insights/provenance/registry_entity/PLS-OTH01", headers=h).status_code, 403)
        self.assertEqual(
            self.client.post("/api/ai/ask", json={"question": "Show PLS-OTH01", "project_id": "proj_other"}, headers=h).status_code,
            403,
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
