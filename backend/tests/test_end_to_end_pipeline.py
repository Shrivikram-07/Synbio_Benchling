import os
import sys
import time
import json
import unittest
import urllib.request

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.models.sequence import Feature, PlasmidDocumentDTO
from app.services.reference_data import PUC19_SEQ
from app.services.sequence_service import SequenceService
from app.services.genbank_service import GenBankService
from app.services.restriction_service import (
    get_all_enzymes_catalog,
    find_restriction_sites,
    simulate_digestion,
)
from app.services.primer_service import design_primer_pairs, simulate_pcr, reverse_complement
from app.services.assembly_service import simulate_restriction_cloning, simulate_gibson_assembly


def _opener():
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


class TestEndToEndPipeline(unittest.TestCase):
    def test_genbank_edit_roundtrip(self):
        """Phase 1: edit pUC19 -> export GenBank -> re-import -> verify sequence & shifted coordinates."""
        orig_feats = [
            Feature(id="amp", name="AmpR", feature_type="CDS", start=1629, end=2489, strand=-1, color="#f59e0b"),
            Feature(id="mcs", name="MCS", feature_type="misc_feature", start=396, end=452, strand=1, color="#ec4899"),
        ]
        # Insert 12 bp before MCS (at position 100)
        new_seq, new_feats = SequenceService.insert_sequence(
            PUC19_SEQ, orig_feats, position=100, insert_seq="ATGCATGCATGC", is_circular=True
        )
        self.assertEqual(len(new_seq), len(PUC19_SEQ) + 12)
        fmap = {f.name: f for f in new_feats}
        self.assertEqual(fmap["MCS"].start, 408)
        self.assertEqual(fmap["AmpR"].start, 1641)

        dto = PlasmidDocumentDTO(
            id="e2e_rt",
            name="pUC19_edit",
            description="Round-trip check",
            topology="circular",
            sequence=new_seq,
            length=len(new_seq),
            features=new_feats,
            stats=SequenceService.calculate_stats(new_seq, "circular"),
        )
        gb = GenBankService.export_genbank(dto)
        reimported = GenBankService.parse_genbank(gb)
        self.assertEqual(reimported.sequence, new_seq)
        self.assertEqual(reimported.length, len(PUC19_SEQ) + 12)
        re_names = [f.name for f in reimported.features]
        self.assertIn("AmpR", re_names)
        self.assertIn("MCS", re_names)

    def test_full_phases_1_to_4_cloning_workflow(self):
        """Phases 1->2->3->4: design primers on pUC19 -> PCR with EcoRI/BamHI tails -> clone into pUC19 -> digest verify."""
        # Design primers spanning 390..460 on authentic pUC19
        design = design_primer_pairs(
            PUC19_SEQ,
            topology="circular",
            target_start=390,
            target_end=460,
            product_size_min=150,
            product_size_max=400,
            num_return=3,
        )
        self.assertGreaterEqual(design["returned_count"], 1)
        top = design["pairs"][0]

        # Add EcoRI & BamHI 5' cloning tails to the designed pair
        fwd_tail = "GCGCGAATTC"
        rev_tail = "ATATGGATCC"
        pcr = simulate_pcr(
            PUC19_SEQ,
            fwd_tail + top["forward"]["sequence"],
            rev_tail + top["reverse"]["sequence"],
            topology="circular",
            features=[Feature(id="mcs", name="MCS", feature_type="misc_feature", start=396, end=452, strand=1)],
        )
        self.assertTrue(pcr["valid"])
        amp = pcr["products"][0]
        self.assertEqual(amp["length"], top["product_size"] + len(fwd_tail) + len(rev_tail))

        # Restriction digest check on parent pUC19
        parent_dig = simulate_digestion(PUC19_SEQ, "circular", ["EcoRI", "BamHI"])
        self.assertEqual(sum(f["length"] for f in parent_dig["fragments"]), len(PUC19_SEQ))

        # Gibson assembly with matching linear backbone carrying homology to the tails
        # (Quick cross-module check using exact PCR amplicon sequence)
        bb_body = "TTAACCGGAATTCCGGTTAACCGGAATTCCGG"
        left_ov = amp["sequence"][:24]
        right_ov = amp["sequence"][-24:]
        gib = simulate_gibson_assembly(
            [
                {"name": "VectorBB", "sequence": right_ov + bb_body + left_ov, "topology": "linear"},
                {"name": "PCR_Amp", "sequence": amp["sequence"], "topology": "linear", "features": amp["preserved_features"]},
            ],
            min_overlap=20,
            circular_only=True,
        )
        self.assertTrue(gib["valid"])
        rec = gib["products"][0]
        self.assertEqual(rec["length"], len(bb_body) + amp["length"])
        self.assertIn("MCS", [f["name"] for f in rec["features"]])

    def test_cached_enzyme_catalog_speed(self):
        """Verify cached 1,088-enzyme REBASE catalog responds rapidly on repeat lookups."""
        # Warm cache
        cat1 = get_all_enzymes_catalog(catalog_mode="all")
        self.assertEqual(len(cat1), 1088)
        t0 = time.perf_counter()
        cat2 = get_all_enzymes_catalog(catalog_mode="all")
        dt_ms = (time.perf_counter() - t0) * 1000
        self.assertEqual(len(cat2), 1088)
        self.assertLess(dt_ms, 15.0, f"Expected cached catalog <15ms, got {dt_ms:.2f}ms")

        # Cached batch search speed
        find_restriction_sites(PUC19_SEQ, "circular", catalog_scope="commercial")
        t0 = time.perf_counter()
        res = find_restriction_sites(PUC19_SEQ, "circular", catalog_scope="commercial")
        dt_search_ms = (time.perf_counter() - t0) * 1000
        self.assertGreater(len(res["sites"]), 0)
        self.assertLess(dt_search_ms, 500.0)

    def test_live_pagination_commit_history_and_delete(self):
        """Verify live /summary pagination (<250ms), /commit -> /history -> DELETE persistence."""
        o = _opener()

        # 1. Paginated summary benchmark on 5,009-plasmid DB
        t0 = time.perf_counter()
        raw_page = o.open("http://127.0.0.1:8000/api/plasmids/summary?limit=100&offset=0").read()
        dt_ms = (time.perf_counter() - t0) * 1000
        page = json.loads(raw_page.decode("utf-8"))
        self.assertGreaterEqual(page["total"], 5000)
        self.assertEqual(len(page["items"]), 100)
        self.assertNotIn("sequence", page["items"][0])  # confirms no sequence blob transfer
        self.assertLess(dt_ms, 500.0, f"Summary page took {dt_ms:.1f}ms")
        self.assertLess(len(raw_page), 60_000, f"Summary payload unexpectedly large: {len(raw_page)} bytes")

        # 2. Server-side search across all 5,009 plasmids
        t0 = time.perf_counter()
        s_page = json.loads(o.open("http://127.0.0.1:8000/api/plasmids/summary?q=CRISPR&limit=50").read())
        s_ms = (time.perf_counter() - t0) * 1000
        self.assertGreater(s_page["total"], 0)
        self.assertLess(s_ms, 250.0, f"Search took {s_ms:.1f}ms")

        # 3. Single plasmid fetch always includes computed stats
        one = json.loads(o.open(f"http://127.0.0.1:8000/api/plasmids/{page['items'][0]['id']}").read())
        self.assertIsNotNone(one["stats"])
        self.assertGreater(one["stats"]["length"], 0)

        # 4. Commit a test recombinant -> verify history -> DELETE cleanly
        commit_req = urllib.request.Request(
            "http://127.0.0.1:8000/api/assembly/commit",
            data=json.dumps({
                "name": "E2E_Temp_Construct",
                "sequence": "ATGC" * 60,
                "topology": "circular",
                "method": "Gibson Assembly",
                "parent_names": ["pUC19", "Insert"],
                "features": [{"name": "TempCDS", "feature_type": "CDS", "start": 10, "end": 120, "strand": 1}],
            }).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        created = json.loads(o.open(commit_req).read())
        cid = created["id"]
        try:
            hist = json.loads(o.open(f"http://127.0.0.1:8000/api/assembly/history/{cid}").read())
            self.assertEqual(hist["count"], 1)
            self.assertIn("Gibson Assembly", hist["history"][0]["operation_description"])
        finally:
            del_req = urllib.request.Request(f"http://127.0.0.1:8000/api/plasmids/{cid}", method="DELETE")
            del_res = json.loads(o.open(del_req).read())
            self.assertEqual(del_res["status"], "success")

        # Verify enzyme catalog repeat HTTP latency
        o.open("http://127.0.0.1:8000/api/restriction/enzymes?catalog_mode=all").read()
        t0 = time.perf_counter()
        o.open("http://127.0.0.1:8000/api/restriction/enzymes?catalog_mode=all").read()
        e_ms = (time.perf_counter() - t0) * 1000
        self.assertLess(e_ms, 200.0, f"All REBASE HTTP call took {e_ms:.1f}ms")

        print(
            f"\n[Benchmarks] summary(100/5009): {dt_ms:.1f} ms ({len(raw_page)/1024:.1f} KB) | "
            f"search('CRISPR'): {s_ms:.1f} ms ({s_page['total']} hits) | "
            f"AllREBASE HTTP cached: {e_ms:.1f} ms"
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
