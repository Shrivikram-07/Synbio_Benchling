"""
Phase 10 Final Qualification Suite:
1. Multi-worker shared DB-backed auth state (JWT revocation & failed-login lockout across
   two separate in-memory worker states hitting the same PostgreSQL database).
2. AI retrieval guard for arbitrary / non-SynDatax prefixes (e.g. XYZ-99999, EXT-42001).
3. Live HTTP restriction-analysis regression on pUC19 (catalog, site positions, double digest).
4. 5,000-row plasmid pagination, commit-history, and delete verification on an isolated DB.
5. Scientific edge cases: circular feature boundary adjustment & GenBank export/import.
"""
import asyncio
import os
import sys
import unittest
import uuid

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import httpx
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core import rate_limit, security
from app.database import Base, get_db
from app.main import app
from app.models.sequence import Feature, PlasmidDocumentDTO
from app.services.genbank_service import GenBankService
from app.services.reference_data import PUC19_SEQ
from app.services.sequence_service import SequenceService


class TestPhase10FinalQualification(unittest.TestCase):
    def test_multiworker_auth_ai_guard_restriction_http_and_5k_pagination(self):
        pg_url = os.getenv("TEST_PG_URL", "")
        use_pg = bool(pg_url)
        db_url = pg_url if use_pg else f"sqlite+aiosqlite:///{os.path.join(os.path.dirname(__file__), '_phase10_tmp.db').replace(chr(92), '/')}"

        async def _run():
            engine_a = create_async_engine(db_url, pool_pre_ping=True, future=True)
            engine_b = create_async_engine(db_url, pool_pre_ping=True, future=True)
            maker_a = async_sessionmaker(engine_a, class_=AsyncSession, expire_on_commit=False)
            maker_b = async_sessionmaker(engine_b, class_=AsyncSession, expire_on_commit=False)

            if not use_pg:
                async with engine_a.begin() as conn:
                    await conn.run_sync(Base.metadata.create_all)

            async def _db_a():
                async with maker_a() as s:
                    yield s

            async def _db_b():
                async with maker_b() as s:
                    yield s

            try:
                # 1. Worker A registers, creates project/sample/entity, then logs out
                app.dependency_overrides[get_db] = _db_a
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://worker-a") as ca:
                    tag = uuid.uuid4().hex[:8]
                    email = f"mw.{tag}@lab.org"
                    reg = await ca.post("/api/auth/register", json={"email": email, "display_name": "Multi Worker", "password": "StrongPassword!1"})
                    self.assertEqual(reg.status_code, 201)
                    token = reg.json()["access_token"]
                    headers = {"Authorization": f"Bearer {token}"}

                    proj = await ca.post("/api/projects", headers=headers, json={"name": f"P10 Project {tag}"})
                    self.assertEqual(proj.status_code, 201)
                    pid = proj.json()["id"]

                    # Seed sample so domain keyword "sample" matches if the code guard fails
                    smp = await ca.post(
                        "/api/inventory/samples",
                        headers=headers,
                        json={"name": "Real Sample A", "sample_type": "plasmid", "project_id": pid, "quantity": 50, "quantity_unit": "µL"},
                    )
                    self.assertEqual(smp.status_code, 201)

                    # 2. AI retrieval guard for arbitrary / non-SynDatax codes
                    for bad_q in [
                        "What is the mass spec peak for Mars sample XYZ-99999?",
                        "Show details for sample EXT-42001 please.",
                    ]:
                        ai_resp = await ca.post("/api/ai/ask", headers=headers, json={"question": bad_q, "project_id": pid})
                        self.assertEqual(ai_resp.status_code, 200)
                        body = ai_resp.json()
                        self.assertEqual(body["citations"], [], f"Expected zero citations for {bad_q}, got {body['citations']}")
                        self.assertTrue(body["insufficient_evidence"])
                    print("[P10-AI] Non-SynDatax prefix guard (XYZ-99999, EXT-42001) -> 0 citations, honest refusal OK")

                    # 3. Restriction service HTTP regression on authentic pUC19
                    r_cat = await ca.get("/api/restriction/enzymes?catalog_mode=popular", headers=headers)
                    self.assertEqual(r_cat.status_code, 200)
                    self.assertGreaterEqual(len(r_cat.json()["enzymes"]), 30)

                    r_sites = await ca.post(
                        "/api/restriction/analyze",
                        headers=headers,
                        json={"sequence": PUC19_SEQ, "topology": "circular", "selected_enzymes": ["EcoRI", "BamHI", "PstI", "HindIII"]},
                    )
                    self.assertEqual(r_sites.status_code, 200)
                    pos = {s["enzyme"]: s["position"] for s in r_sites.json()["sites"]}
                    self.assertEqual(pos["EcoRI"], 397)
                    self.assertEqual(pos["BamHI"], 418)
                    self.assertEqual(pos["PstI"], 440)
                    self.assertEqual(pos["HindIII"], 448)

                    r_dig = await ca.post(
                        "/api/restriction/digest",
                        headers=headers,
                        json={"sequence": PUC19_SEQ, "topology": "circular", "enzymes": ["EcoRI", "BamHI"]},
                    )
                    self.assertEqual(r_dig.status_code, 200)
                    self.assertEqual(sum(f["length"] for f in r_dig.json()["fragments"]), len(PUC19_SEQ))
                    print("[P10-SCI] Restriction HTTP regression (catalog, EcoRI/BamHI/PstI/HindIII, double digest) OK")

                    # 4. Logout on Worker A revokes JWT in shared DB
                    lo = await ca.post("/api/auth/logout", headers=headers)
                    self.assertEqual(lo.status_code, 200)

                    # Trigger 3 failed logins on Worker A
                    for _ in range(3):
                        bad = await ca.post("/api/auth/login", json={"email": email, "password": "wrong"})
                        self.assertEqual(bad.status_code, 401)

                # Simulate fresh Worker B process (wipe all process-local in-memory caches!)
                security._revoked_jtis.clear()
                rate_limit.reset_all()
                app.dependency_overrides[get_db] = _db_b
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://worker-b") as cb:
                    # Revoked JWT from Worker A MUST be rejected by Worker B
                    me_b = await cb.get("/api/auth/me", headers=headers)
                    self.assertEqual(me_b.status_code, 401, "Worker B must reject JWT revoked on Worker A")

                    # 2 more failed logins on Worker B reach shared threshold (3 + 2 = 5) -> 6th returns 429
                    for _ in range(2):
                        bad_b = await cb.post("/api/auth/login", json={"email": email, "password": "wrong"})
                        self.assertEqual(bad_b.status_code, 401)
                    locked = await cb.post("/api/auth/login", json={"email": email, "password": "wrong"})
                    self.assertEqual(locked.status_code, 429, "Worker B must share failed-login lockout with Worker A")
                    self.assertIn("retry-after", {k.lower() for k in locked.headers.keys()})
                    print("[P10-MW] Multi-worker shared logout revocation (401) & lockout (3+2->429) OK")

                    # 5. 5,000-row pagination, commit-history, and delete check
                    ok_login = await cb.post("/api/auth/login", json={"email": f"other.{tag}@lab.org", "password": "StrongPassword!1"})
                    self.assertEqual(ok_login.status_code, 401)
                    reg2 = await cb.post("/api/auth/register", json={"email": f"scale.{tag}@lab.org", "display_name": "Scale User", "password": "StrongPassword!1"})
                    self.assertEqual(reg2.status_code, 201)
                    h2 = {"Authorization": f"Bearer {reg2.json()['access_token']}"}
                    p2 = (await cb.post("/api/projects", headers=h2, json={"name": f"Scale 5k {tag}"})).json()["id"]

                    from app.models.db_models import SequenceRecord
                    async with maker_b() as s:
                        batch = [
                            SequenceRecord(
                                id=f"s5k_{tag}_{i:04d}",
                                name=f"Plasmid_{i:04d}",
                                description="5k pagination check",
                                topology="circular",
                                nucleotide_sequence="ATGC" * 20,
                                length=80,
                                project_id=p2,
                            )
                            for i in range(5000)
                        ]
                        s.add_all(batch)
                        await s.commit()

                    page_resp = await cb.get("/api/plasmids/summary?limit=50&offset=4950", headers=h2)
                    self.assertEqual(page_resp.status_code, 200)
                    pj = page_resp.json()
                    self.assertGreaterEqual(pj["total"], 5000)
                    self.assertEqual(len(pj["items"]), 50)

                    target_id = f"s5k_{tag}_0001"
                    upd = await cb.put(
                        f"/api/plasmids/{target_id}",
                        headers=h2,
                        json={"id": target_id, "name": "Plasmid_0001_v2", "sequence": "ATGC" * 22, "is_circular": True, "project_id": p2, "features": []},
                    )
                    self.assertEqual(upd.status_code, 200)
                    vers = await cb.get(f"/api/plasmids/{target_id}/versions", headers=h2)
                    self.assertEqual(vers.status_code, 200)
                    self.assertGreaterEqual(len(vers.json()), 1)

                    dele = await cb.delete(f"/api/plasmids/{target_id}", headers=h2)
                    self.assertEqual(dele.status_code, 200)
                    gone = await cb.get(f"/api/plasmids/{target_id}", headers=h2)
                    self.assertEqual(gone.status_code, 404)
                    print("[P10-5K] 5,000-row pagination (total=5000, offset=4950 -> 50), revision history & delete OK")
            finally:
                app.dependency_overrides.clear()
                await engine_a.dispose()
                await engine_b.dispose()
                if not use_pg:
                    tmp = os.path.join(os.path.dirname(__file__), "_phase10_tmp.db")
                    if os.path.exists(tmp):
                        os.remove(tmp)

        asyncio.run(_run())

    def test_scientific_boundary_circular_wrap_and_genbank_roundtrip(self):
        # Circular origin-spanning feature surviving deletion + GenBank export/import
        seq = "ACGT" * 50  # 200 bp
        feats = [Feature(id="ori", name="OriWrap", feature_type="rep_origin", start=180, end=20, strand=1, color="#0ea5e9")]
        new_seq, new_feats = SequenceService.delete_sequence(seq, feats, del_start=51, del_end=70, is_circular=True)
        self.assertEqual(len(new_seq), 180)
        self.assertEqual(len(new_feats), 1)
        self.assertEqual(new_feats[0].start, 160)
        self.assertEqual(new_feats[0].end, 20)

        dto = PlasmidDocumentDTO(
            id="p10_wrap",
            name="p10_wrap",
            description="Origin-spanning round-trip",
            topology="circular",
            sequence=new_seq,
            length=len(new_seq),
            features=new_feats,
            stats=SequenceService.calculate_stats(new_seq, "circular"),
        )
        gb = GenBankService.export_genbank(dto)
        self.assertIn("join(", gb)
        parsed = GenBankService.parse_genbank(gb)
        self.assertEqual(parsed.sequence, new_seq)
        wrap_f = next(f for f in parsed.features if f.name == "OriWrap")
        self.assertGreater(wrap_f.start, wrap_f.end)
        print("[P10-SCI] Circular origin-spanning delete + GenBank join() round-trip OK")


if __name__ == "__main__":
    unittest.main(verbosity=2)
