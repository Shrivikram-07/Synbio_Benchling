import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.models.sequence import Feature
from app.services.reference_data import PUC19_SEQ
from app.services.primer_service import (
    analyze_primer,
    check_primer_pair,
    design_primer_pairs,
    find_primer_binding_sites,
    simulate_pcr,
    reverse_complement,
)


class TestPrimerService(unittest.TestCase):
    def test_analyze_primer_thermodynamics(self):
        # Standard M13-F primer that binds pUC19
        m13f = "GTAAAACGACGGCCAGT"
        res = analyze_primer(m13f, name="M13-F")
        self.assertEqual(res["length"], 17)
        self.assertGreater(res["tm_c"], 45.0)
        self.assertLess(res["tm_c"], 70.0)
        self.assertAlmostEqual(res["gc_percent"], round((m13f.count("G") + m13f.count("C")) / 17 * 100, 2))
        self.assertIn("hairpin", res)
        self.assertIn("homodimer", res)
        self.assertIn("warnings", res)

    def test_hairpin_and_homodimer_detection(self):
        # Strong palindromic stem-loop sequence
        hairpin_seq = "CGCGTTTTTTACGCG"
        hp_res = analyze_primer(hairpin_seq, name="HairpinTest")
        self.assertTrue(hp_res["hairpin"]["structure_found"])
        self.assertLess(hp_res["hairpin"]["dg_kcal"], 0.0)

        # Palindromic self-complementary sequence -> strong homodimer
        dimer_seq = "ACGTACGTACGTACGTACGT"
        dm_res = analyze_primer(dimer_seq, name="DimerTest")
        self.assertTrue(dm_res["homodimer"]["structure_found"])
        self.assertLess(dm_res["homodimer"]["dg_kcal"], -5.0)

    def test_analyze_primer_validation_errors(self):
        with self.assertRaises(ValueError):
            analyze_primer("")
        with self.assertRaises(ValueError):
            analyze_primer("ATGCXYZ")

    def test_check_primer_pair_compatibility(self):
        # Good compatible pair
        fwd = "GTAAAACGACGGCCAGTGAA"
        rev = "CAGGAAACAGCTATGACCAT"
        pair = check_primer_pair(fwd, rev, "F", "R")
        self.assertIn(pair["compatibility_status"], ("good", "warning"))
        self.assertIn("recommended_ta_c", pair)
        self.assertIn("heterodimer", pair)
        self.assertEqual(pair["delta_tm_c"], round(abs(pair["forward"]["tm_c"] - pair["reverse"]["tm_c"]), 2))

        # Incompatible pair (huge Tm mismatch)
        short_p = "ATATATATATAT"
        long_p = "GCGCGCGCGCGCGCGCGCGCGCGCGCGC"
        bad_pair = check_primer_pair(short_p, long_p, "Short", "Long")
        self.assertEqual(bad_pair["compatibility_status"], "incompatible")
        self.assertGreater(len(bad_pair["issues"]), 0)

    def test_design_primers_on_puc19_and_rebind(self):
        # Target MCS region of authentic pUC19 (around 396..455)
        design = design_primer_pairs(
            sequence=PUC19_SEQ,
            topology="circular",
            target_start=390,
            target_end=460,
            product_size_min=150,
            product_size_max=600,
            num_return=5,
        )
        self.assertGreaterEqual(design["returned_count"], 1)
        top = design["pairs"][0]
        self.assertGreaterEqual(top["product_size"], 150)
        self.assertLessEqual(top["product_size"], 600)
        self.assertEqual(len(top["amplicon_sequence"]), top["product_size"])

        # Every designed primer must bind back exactly at its reported coordinates
        fwd = top["forward"]
        rev = top["reverse"]
        fwd_sites = find_primer_binding_sites(PUC19_SEQ, fwd["sequence"], topology="circular")
        rev_sites = find_primer_binding_sites(PUC19_SEQ, rev["sequence"], topology="circular")
        self.assertTrue(any(s["strand"] == 1 and s["start"] == fwd["start"] and s["end"] == fwd["end"] for s in fwd_sites))
        self.assertTrue(any(s["strand"] == -1 and s["start"] == rev["start"] and s["end"] == rev["end"] for s in rev_sites))

        # Simulate PCR with the designed pair
        pcr = simulate_pcr(PUC19_SEQ, fwd["sequence"], rev["sequence"], topology="circular")
        self.assertTrue(pcr["valid"])
        self.assertTrue(pcr["is_specific"])
        self.assertEqual(pcr["product_count"], 1)
        self.assertEqual(pcr["products"][0]["sequence"], top["amplicon_sequence"])

    def test_circular_origin_spanning_design_and_pcr(self):
        # Target spanning the origin of pUC19 (2650..40)
        design = design_primer_pairs(
            sequence=PUC19_SEQ,
            topology="circular",
            target_start=2650,
            target_end=40,
            product_size_min=150,
            product_size_max=500,
            num_return=3,
        )
        self.assertGreaterEqual(design["returned_count"], 1)
        top = design["pairs"][0]
        self.assertTrue(top["spans_origin"])

        pcr = simulate_pcr(
            PUC19_SEQ,
            top["forward"]["sequence"],
            top["reverse"]["sequence"],
            topology="circular",
        )
        self.assertTrue(pcr["valid"])
        self.assertEqual(pcr["product_count"], 1)
        prod = pcr["products"][0]
        self.assertTrue(prod["spans_origin"])
        self.assertEqual(prod["length"], top["product_size"])
        self.assertEqual(prod["sequence"], top["amplicon_sequence"])

    def test_pcr_with_5prime_cloning_tails(self):
        # Build primers around coordinates 350..500 of pUC19 with EcoRI/BamHI 5' overhangs
        core_fwd = PUC19_SEQ[349:369]  # 20 bp sense
        core_rev = reverse_complement(PUC19_SEQ[480:500])  # 20 bp antisense
        tail_f = "GCGCGAATTC"
        tail_r = "ATATGGATCC"

        pcr = simulate_pcr(
            PUC19_SEQ,
            tail_f + core_fwd,
            tail_r + core_rev,
            topology="circular",
            forward_name="EcoRI-Fwd",
            reverse_name="BamHI-Rev",
        )
        self.assertTrue(pcr["valid"])
        self.assertTrue(pcr["is_specific"])
        prod = pcr["products"][0]
        expected_core = PUC19_SEQ[349:500]
        expected_amp = tail_f + expected_core + reverse_complement(tail_r)
        self.assertEqual(prod["forward_tail_5prime"], tail_f)
        self.assertEqual(prod["reverse_tail_5prime"], tail_r)
        self.assertEqual(prod["sequence"], expected_amp)
        self.assertEqual(prod["length"], len(expected_amp))
        self.assertEqual(len(pcr["gel_migration"]["sample_lane"]), 1)

    def test_pcr_annotation_preservation(self):
        features = [
            Feature(id="f_inside", name="MCS", feature_type="misc_feature", start=396, end=452, strand=1, color="#ec4899"),
            Feature(id="f_outside", name="FarFeature", feature_type="CDS", start=1500, end=2000, strand=1),
        ]
        core_fwd = PUC19_SEQ[349:369]
        core_rev = reverse_complement(PUC19_SEQ[480:500])
        tail_f = "GAATTC"

        pcr = simulate_pcr(
            PUC19_SEQ,
            tail_f + core_fwd,
            core_rev,
            topology="circular",
            features=features,
        )
        self.assertTrue(pcr["valid"])
        preserved = pcr["products"][0]["preserved_features"]
        names = [f["name"] for f in preserved]
        self.assertIn("MCS", names)
        self.assertNotIn("FarFeature", names)

        mcs = [f for f in preserved if f["name"] == "MCS"][0]
        # Core starts at 350; tail_f is 6 bp -> 396 maps to 6 + (396 - 350) + 1 = 53
        self.assertEqual(mcs["start"], 53)
        self.assertEqual(mcs["end"], 109)

    def test_pcr_validation_failures(self):
        # Non-binding primer
        bad_pcr = simulate_pcr(PUC19_SEQ, "AAAAAAAAAAAAAAAAAAAA", "TTTTTTTTTTTTTTTTTTTT", topology="circular")
        self.assertFalse(bad_pcr["valid"])
        self.assertEqual(bad_pcr["product_count"], 0)
        self.assertGreaterEqual(len(bad_pcr["validation_errors"]), 1)

        # Swapped forward/reverse roles
        fwd = PUC19_SEQ[349:369]
        rev = reverse_complement(PUC19_SEQ[480:500])
        swapped = simulate_pcr(PUC19_SEQ, rev, fwd, topology="circular")
        self.assertFalse(swapped["valid"])
        self.assertTrue(any("reverse" in e.lower() or "swap" in e.lower() for e in swapped["validation_errors"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
