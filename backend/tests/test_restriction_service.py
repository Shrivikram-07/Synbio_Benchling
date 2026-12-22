import sys
import os
import unittest
import urllib.request
import json

# Ensure backend root is on sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app.services.restriction_service import (
    get_all_enzymes_catalog,
    get_enzyme_info,
    find_restriction_sites,
    simulate_digestion,
    calculate_gel_migration,
    POPULAR_ENZYMES
)
from app.services.reference_data import PUC19_SEQ as PUC19_SEQUENCE

class TestRestrictionService(unittest.TestCase):
    def test_catalog_and_enzyme_info(self):
        """Test enzyme catalog retrieval and metadata accuracy."""
        catalog = get_all_enzymes_catalog(catalog_mode="popular")
        self.assertGreaterEqual(len(catalog), 30)

        # Check EcoRI details
        ecori = get_enzyme_info("EcoRI")
        self.assertIsNotNone(ecori)
        self.assertEqual(ecori["site"], "GAATTC")
        self.assertEqual(ecori["overhang_type"], "5_prime")
        self.assertEqual(ecori["overhang_size"], 4)
        self.assertEqual(ecori["overhang_seq"], "AATT")
        self.assertFalse(ecori["is_blunt"])

        # Check SmaI blunt cutter details
        smai = get_enzyme_info("SmaI")
        self.assertIsNotNone(smai)
        self.assertEqual(smai["site"], "CCCGGG")
        self.assertTrue(smai["is_blunt"])
        self.assertEqual(smai["overhang_type"], "blunt")
        self.assertEqual(smai["overhang_size"], 0)

        # Check PstI 3' overhang cutter details
        psti = get_enzyme_info("PstI")
        self.assertIsNotNone(psti)
        self.assertEqual(psti["site"], "CTGCAG")
        self.assertEqual(psti["overhang_type"], "3_prime")
        self.assertEqual(psti["overhang_size"], 4)

    def test_restriction_sites_on_puc19(self):
        """Test restriction site finding on authentic pUC19 plasmid."""
        res = find_restriction_sites(
            sequence=PUC19_SEQUENCE,
            topology="circular",
            selected_enzymes=["EcoRI", "BamHI", "HindIII", "PstI"]
        )

        sites = res["sites"]
        self.assertEqual(len(sites), 4)

        site_names = {s["enzyme"]: s["position"] for s in sites}
        self.assertIn("EcoRI", site_names)
        self.assertIn("BamHI", site_names)
        self.assertIn("HindIII", site_names)
        self.assertIn("PstI", site_names)

        # In pUC19 (2,686 bp), MCS order is EcoRI (397), BamHI (418), PstI (440), HindIII (448)
        self.assertEqual(site_names["EcoRI"], 397)
        self.assertEqual(site_names["BamHI"], 418)
        self.assertEqual(site_names["PstI"], 440)
        self.assertEqual(site_names["HindIII"], 448)

        # Check unique cutters classification
        self.assertIn("EcoRI", res["unique_cutters"])
        self.assertIn("BamHI", res["unique_cutters"])

    def test_single_cut_circular_digestion(self):
        """Test single-cut linearization of circular DNA."""
        dig = simulate_digestion(
            sequence=PUC19_SEQUENCE,
            topology="circular",
            enzyme_names=["EcoRI"]
        )
        self.assertEqual(dig["cut_count"], 1)
        self.assertEqual(len(dig["fragments"]), 1)

        frag = dig["fragments"][0]
        self.assertEqual(frag["length"], len(PUC19_SEQUENCE))
        self.assertTrue(frag["spans_origin"])
        self.assertEqual(frag["left_enzyme"], "EcoRI")
        self.assertEqual(frag["right_enzyme"], "EcoRI")
        self.assertEqual(frag["left_end_type"], "5_prime")
        self.assertEqual(frag["left_overhang"], "AATT")

    def test_double_digest_origin_spanning(self):
        """Test double digestion with circular origin-spanning fragment."""
        dig = simulate_digestion(
            sequence=PUC19_SEQUENCE,
            topology="circular",
            enzyme_names=["EcoRI", "BamHI"]
        )
        self.assertEqual(dig["cut_count"], 2)
        self.assertEqual(len(dig["fragments"]), 2)

        # Total fragment lengths must equal intact plasmid length
        total_len = sum(f["length"] for f in dig["fragments"])
        self.assertEqual(total_len, len(PUC19_SEQUENCE))

        # Check fragments (sorted descending by length)
        large_frag = dig["fragments"][0]
        small_frag = dig["fragments"][1]

        self.assertEqual(small_frag["length"], 21)
        self.assertFalse(small_frag["spans_origin"])
        self.assertEqual(small_frag["start"], 398)
        self.assertEqual(small_frag["end"], 418)
        self.assertEqual(small_frag["left_enzyme"], "EcoRI")
        self.assertEqual(small_frag["right_enzyme"], "BamHI")

        self.assertEqual(large_frag["length"], 2665)
        self.assertTrue(large_frag["spans_origin"])
        self.assertEqual(large_frag["start"], 419)
        self.assertEqual(large_frag["end"], 397)
        self.assertEqual(large_frag["left_enzyme"], "BamHI")
        self.assertEqual(large_frag["right_enzyme"], "EcoRI")

    def test_linear_dna_digestion(self):
        """Test linear DNA digestion producing N+1 fragments."""
        linear_seq = "GAATTC" + "A" * 100 + "GGATCC" + "T" * 200
        dig = simulate_digestion(
            sequence=linear_seq,
            topology="linear",
            enzyme_names=["EcoRI", "BamHI"]
        )
        self.assertEqual(dig["cut_count"], 2)
        self.assertEqual(len(dig["fragments"]), 3)

        total_len = sum(f["length"] for f in dig["fragments"])
        self.assertEqual(total_len, len(linear_seq))

        # Check end types of first and last fragments
        first_frag = [f for f in dig["fragments"] if f["start"] == 1][0]
        self.assertEqual(first_frag["left_enzyme"], "DNA 5' End")
        self.assertEqual(first_frag["left_end_type"], "blunt")

        last_frag = [f for f in dig["fragments"] if f["end"] == len(linear_seq)][0]
        self.assertEqual(last_frag["right_enzyme"], "DNA 3' End")
        self.assertEqual(last_frag["right_end_type"], "blunt")

    def test_virtual_agarose_gel_migration(self):
        """Test virtual agarose gel electrophoretic mobility calculation."""
        fragments = [
            {"index": 1, "length": 4000, "start": 1, "end": 4000, "left_enzyme": "EcoRI", "right_enzyme": "BamHI"},
            {"index": 2, "length": 1500, "start": 4001, "end": 5500, "left_enzyme": "BamHI", "right_enzyme": "EcoRI"},
            {"index": 3, "length": 300, "start": 5501, "end": 5800, "left_enzyme": "EcoRI", "right_enzyme": "BamHI"},
        ]
        gel = calculate_gel_migration(
            fragments=fragments,
            uncut_length=5800,
            ladder_type="1kb_plus",
            gel_percentage=1.0
        )

        self.assertGreater(len(gel["ladder_lane"]), 10)
        self.assertEqual(len(gel["sample_lane"]), 3)

        # In agarose electrophoresis, smaller fragments migrate further down the gel
        # So band for 300 bp must have higher y_percent than band for 4000 bp
        band_4kb = [b for b in gel["sample_lane"] if b["bp"] == 4000][0]
        band_1500bp = [b for b in gel["sample_lane"] if b["bp"] == 1500][0]
        band_300bp = [b for b in gel["sample_lane"] if b["bp"] == 300][0]

        self.assertLess(band_4kb["y_percent"], band_1500bp["y_percent"])
        self.assertLess(band_1500bp["y_percent"], band_300bp["y_percent"])

    def test_live_api_endpoints(self):
        """Test live FastAPI endpoints via HTTP loopback."""
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

        # 1. Test /api/restriction/enzymes
        res_enz = opener.open("http://127.0.0.1:8000/api/restriction/enzymes?popular_only=true")
        self.assertEqual(res_enz.status, 200)
        enz_data = json.loads(res_enz.read().decode("utf-8"))
        self.assertIn("enzymes", enz_data)
        self.assertGreaterEqual(enz_data["count"], 30)

        # 2. Test /api/restriction/analyze
        req_an = urllib.request.Request(
            "http://127.0.0.1:8000/api/restriction/analyze",
            data=json.dumps({
                "sequence": PUC19_SEQUENCE,
                "topology": "circular"
            }).encode("utf-8"),
            headers={"Content-Type": "application/json"}
        )
        res_an = opener.open(req_an)
        self.assertEqual(res_an.status, 200)
        an_data = json.loads(res_an.read().decode("utf-8"))
        self.assertIn("sites", an_data)
        self.assertIn("unique_cutters", an_data)

        # 3. Test /api/restriction/digest
        req_dig = urllib.request.Request(
            "http://127.0.0.1:8000/api/restriction/digest",
            data=json.dumps({
                "sequence": PUC19_SEQUENCE,
                "topology": "circular",
                "enzymes": ["EcoRI", "BamHI"],
                "ladder_type": "1kb_plus",
                "gel_percentage": 1.0
            }).encode("utf-8"),
            headers={"Content-Type": "application/json"}
        )
        res_dig = opener.open(req_dig)
        self.assertEqual(res_dig.status, 200)
        dig_data = json.loads(res_dig.read().decode("utf-8"))
        self.assertEqual(dig_data["cut_count"], 2)
        self.assertEqual(len(dig_data["fragments"]), 2)
        self.assertIn("gel_migration", dig_data)

if __name__ == "__main__":
    unittest.main()
