import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.models.sequence import Feature
from app.services.reference_data import PUC19_SEQ
from app.services.primer_service import simulate_pcr, reverse_complement
from app.services.assembly_service import (
    validate_fragments,
    simulate_fragment_insertion,
    simulate_ligation,
    simulate_restriction_cloning,
    simulate_gibson_assembly,
    simulate_golden_gate,
)


class TestAssemblyService(unittest.TestCase):
    def test_restriction_cloning_into_puc19(self):
        # Authentic pUC19 (2,686 bp) has EcoRI (397) and BamHI (418), excising 21 bp MCS snippet
        vector = {
            "name": "pUC19",
            "sequence": PUC19_SEQ,
            "topology": "circular",
            "features": [
                Feature(id="amp", name="AmpR", feature_type="CDS", start=1629, end=2489, strand=-1, color="#f59e0b"),
            ],
        }
        # Insert carrying 120 bp coding sequence flanked by EcoRI and BamHI
        insert_body = "ATG" + "GCTAGCTTACGA" * 9 + "TAA"  # 114 bp
        insert_seq = "CCCC" + "GAATTC" + insert_body + "GGATCC" + "CCCC"
        insert = {
            "name": "TestGene",
            "sequence": insert_seq,
            "topology": "linear",
            "features": [
                Feature(id="tg", name="TestGene_CDS", feature_type="CDS", start=11, end=10 + len(insert_body), strand=1, color="#10b981"),
            ],
        }

        res = simulate_restriction_cloning([vector, insert], enzymes=["EcoRI", "BamHI"], allow_blunt=False, circular_only=True)
        self.assertTrue(res["valid"])
        self.assertGreaterEqual(res["product_count"], 1)

        top = res["products"][0]
        # Excised vector backbone = 2686 - 21 = 2665 bp; cut insert (between EcoRI & BamHI cuts) = len(insert_body) + 6 + 6?
        # Wait: EcoRI cuts G|AATTC (keeps 5 bases on left + AATTC overhang); BamHI cuts G|GATCC (keeps G on left + 4nt overhang).
        # Specifically: 2665 + (len(insert_body) + 6 + 1 + 4) = 2665 + 125 = 2790? Let's assert exact biological formula!
        # Better: cut_insert = 'AATTC' + insert_body + 'G' + 'GATC'? Wait: pydna aligns exact overhangs:
        # EcoRI cut at top=1: 'AATTC' (5) + body (114) + BamHI cut at top=1: 'G' (1) = 120 bp core + 5' overhang?
        # Total circular length = 2665 + (5 + len(insert_body) + 1) = 2785 bp.
        self.assertEqual(top["topology"], "circular")
        self.assertEqual(top["length"], 2665 + len(insert_body) + 6)
        feat_names = [f["name"] for f in top["features"]]
        self.assertIn("AmpR", feat_names)
        self.assertIn("TestGene_CDS", feat_names)

    def test_fragment_insertion_and_replacement(self):
        vector = {
            "name": "pTest",
            "sequence": "A" * 100 + "C" * 100,
            "topology": "circular",
            "features": [
                Feature(id="f1", name="Before", feature_type="promoter", start=10, end=30, strand=1),
                Feature(id="f2", name="After", feature_type="CDS", start=120, end=150, strand=1),
            ],
        }
        insert = {
            "name": "Tag",
            "sequence": "ATGGCCAAATGA",
            "topology": "linear",
            "features": [
                Feature(id="tag", name="MiniTag", feature_type="CDS", start=1, end=12, strand=1),
            ],
        }
        res = simulate_fragment_insertion(vector, insert, position=50)
        self.assertTrue(res["valid"])
        prod = res["products"][0]
        self.assertEqual(prod["length"], 212)
        fmap = {f["name"]: f for f in prod["features"]}
        self.assertEqual((fmap["Before"]["start"], fmap["Before"]["end"]), (10, 30))
        self.assertEqual((fmap["MiniTag"]["start"], fmap["MiniTag"]["end"]), (51, 62))
        self.assertEqual((fmap["After"]["start"], fmap["After"]["end"]), (132, 162))

    def test_gibson_assembly_2_fragments_and_validation(self):
        # Unique non-homopolymer overlaps (25 bp each)
        ov1 = "ACTGGATCGTACGATCGTTAGCCTA"
        ov2 = "GCTATAGCTAGCGTTACGAACTGGA"
        body1 = "TTAACCGGAATTCCGGTTAACCGGAATTCCGG"
        body2 = "CGTACGTAGCATCGATCGTACGTAGCATCGAT"

        f1 = {
            "name": "Backbone",
            "sequence": ov2 + body1 + ov1,
            "topology": "linear",
            "features": [
                Feature(id="ori", name="ori", feature_type="rep_origin", start=26, end=57, strand=1),
            ],
        }
        f2 = {
            "name": "Insert",
            "sequence": ov1 + body2 + ov2,
            "topology": "linear",
            "features": [
                Feature(id="gfp", name="GFP", feature_type="CDS", start=26, end=57, strand=1),
            ],
        }

        res = simulate_gibson_assembly([f1, f2], min_overlap=20, circular_only=True)
        self.assertTrue(res["valid"])
        prod = res["products"][0]
        # Exact circular recombinant length = len(ov1) + len(body1) + len(ov2) + len(body2)
        expected_len = len(ov1) + len(body1) + len(ov2) + len(body2)
        self.assertEqual(prod["length"], expected_len)
        self.assertEqual(prod["topology"], "circular")
        names = [f["name"] for f in prod["features"]]
        self.assertIn("ori", names)
        self.assertIn("GFP", names)

        # Incompatible fragments (no homology) must fail validation
        bad = simulate_gibson_assembly(
            [
                {"name": "A", "sequence": "ACGT" * 20, "topology": "linear"},
                {"name": "B", "sequence": "TTTTGGGGCCCCAAAA" * 5, "topology": "linear"},
            ],
            min_overlap=20,
        )
        self.assertFalse(bad["valid"])
        self.assertGreater(len(bad["errors"]), 0)

    def test_golden_gate_bsai_scarless(self):
        # Construct vector + insert with outward/inward BsaI sites leaving unique 4nt overhangs GGAG & CGCT
        # BsaI: 5'-GGTCTC(N)^NNNN-3' / 3'-CCAGAG(N)_NNNN-5'
        # Vector keeps backbone flanking GGAG (right) and CGCT (left) once excised:
        #   ...CGCT + BACKBONE + GGAG + G_GAGACC + spacer + GGTCTC_C + CGCT...
        # When BsaI cuts inward-facing sites flanking the dropout spacer, both BsaI sites leave with the spacer!
        backbone = "ATGC" * 15  # 60 bp
        spacer = "TTTT" * 6     # 24 bp dropout
        insert_body = "GCTA" * 12  # 48 bp

        vec_seq = (
            "CGCT" + backbone + "GGAG"
            + "A" + "GAGACC" + spacer + "GGTCTC" + "T"
        )
        ins_seq = (
            "TT" + "GGTCTC" + "A" + "GGAG"
            + insert_body
            + "CGCT" + "T" + "GAGACC" + "TT"
        )
        # Double-check flanking sites are removed in recombinant:
        vec = {
            "name": "GG_Dest",
            "sequence": vec_seq,
            "topology": "circular",
            "features": [Feature(id="bb", name="Backbone", feature_type="rep_origin", start=5, end=64, strand=1)],
        }
        ins = {
            "name": "GG_Part",
            "sequence": ins_seq,
            "topology": "linear",
            "features": [Feature(id="pt", name="PartCDS", feature_type="CDS", start=14, end=61, strand=1)],
        }

        res = simulate_golden_gate([vec, ins], enzymes=["BsaI"], circular_only=True)
        self.assertTrue(res["valid"])
        top = res["products"][0]
        # Scarless circular product = CGCT(4) + backbone(60) + GGAG(4) + insert_body(48) = 116 bp
        self.assertEqual(top["length"], 116)
        self.assertEqual(top["remaining_type_iis_sites"], 0)
        self.assertNotIn("GGTCTC", top["sequence"])
        self.assertNotIn("GAGACC", top["sequence"])
        names = [f["name"] for f in top["features"]]
        self.assertIn("Backbone", names)
        self.assertIn("PartCDS", names)

    def test_ligation_validation_and_circular_rejection(self):
        res = simulate_ligation([
            {"name": "Vec", "sequence": "ATGC" * 20, "topology": "circular"},
            {"name": "Ins", "sequence": "CGTA" * 20, "topology": "linear"},
        ])
        self.assertFalse(res["valid"])
        self.assertTrue(any("linear" in e.lower() for e in res["errors"]))

    def test_phase3_pcr_to_phase4_gibson_pipeline(self):
        # End-to-end: amplify a segment of pUC19 with 25 bp homologous tails, then Gibson-assemble with a matching backbone!
        tail_left = "ACTGGATCGTACGATCGTTAGCCTA"
        tail_right = "GCTATAGCTAGCGTTACGAACTGGA"
        core_f = PUC19_SEQ[349:369]
        core_r = reverse_complement(PUC19_SEQ[480:500])

        pcr = simulate_pcr(
            PUC19_SEQ,
            tail_left + core_f,
            reverse_complement(tail_right) + core_r,
            topology="circular",
            features=[Feature(id="mcs", name="MCS", feature_type="misc_feature", start=396, end=452, strand=1)],
        )
        self.assertTrue(pcr["valid"])
        amplicon = pcr["products"][0]

        # Backbone carrying matching overlaps (tail_right at 5' end, tail_left at 3' end)
        bb_body = "CCGGAATTCCGGTTAACCGGAATTCCGGTTAA"
        backbone = {
            "name": "GibsonBB",
            "sequence": tail_right + bb_body + tail_left,
            "topology": "linear",
            "features": [Feature(id="bb_ori", name="BB_Ori", feature_type="rep_origin", start=26, end=57, strand=1)],
        }
        ins_frag = {
            "name": "PCR_Insert",
            "sequence": amplicon["sequence"],
            "topology": "linear",
            "features": amplicon["preserved_features"],
        }

        gib = simulate_gibson_assembly([backbone, ins_frag], min_overlap=20, circular_only=True)
        self.assertTrue(gib["valid"])
        prod = gib["products"][0]
        # Length = len(bb_body) + len(tail_left) + len(core) + len(tail_right)
        expected = len(bb_body) + amplicon["length"]
        self.assertEqual(prod["length"], expected)
        names = [f["name"] for f in prod["features"]]
        self.assertIn("BB_Ori", names)
        self.assertIn("MCS", names)


if __name__ == "__main__":
    unittest.main(verbosity=2)
