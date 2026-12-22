import os
from typing import List
from app.models.sequence import PlasmidDocumentDTO, Feature, SequenceStats
from app.services.sequence_service import SequenceService
from app.services.genbank_service import GenBankService

# Exact authentic pUC19 sequence (2,686 bp, NCBI L09137)
PUC19_SEQ = (
    "TCGCGCGTTTCGGTGATGACGGTGAAAACCTCTGACACATGCAGCTCCCGGAGACGGTCACAGCTTGTCTGTAAGCGGATGCCGGGAGCAGACAAGCCCG"
    "TCAGGGCGCGTCAGCGGGTGTTGGCGGGTGTCGGGGCTGGCTTAACTATGCGGCATCAGAGCAGATTGTACTGAGAGTGCACCATATGCGGTGTGAAATA"
    "CCGCACAGATGCGTAAGGAGAAAATACCGCATCAGGCGCCATTCGCCATTCAGGCTGCGCAACTGTTGGGAAGGGCGATCGGTGCGGGCCTCTTCGCTAT"
    "TACGCCAGCTGGCGAAAGGGGGATGTGCTGCAAGGCGATTAAGTTGGGTAACGCCAGGGTTTTCCCAGTCACGACGTTGTAAAACGACGGCCAGTGAATT"
    "CGAGCTCGGTACCCGGGGATCCTCTAGAGTCGACCTGCAGGCATGCAAGCTTGGCGTAATCATGGTCATAGCTGTTTCCTGTGTGAAATTGTTATCCGCT"
    "CACAATTCCACACAACATACGAGCCGGAAGCATAAAGTGTAAAGCCTGGGGTGCCTAATGAGTGAGCTAACTCACATTAATTGCGTTGCGCTCACTGCCC"
    "GCTTTCCAGTCGGGAAACCTGTCGTGCCAGCTGCATTAATGAATCGGCCAACGCGCGGGGAGAGGCGGTTTGCGTATTGGGCGCTCTTCCGCTTCCTCGC"
    "TCACTGACTCGCTGCGCTCGGTCGTTCGGCTGCGGCGAGCGGTATCAGCTCACTCAAAGGCGGTAATACGGTTATCCACAGAATCAGGGGATAACGCAGG"
    "AAAGAACATGTGAGCAAAAGGCCAGCAAAAGGCCAGGAACCGTAAAAAGGCCGCGTTGCTGGCGTTTTTCCATAGGCTCCGCCCCCCTGACGAGCATCAC"
    "AAAAATCGACGCTCAAGTCAGAGGTGGCGAAACCCGACAGGACTATAAAGATACCAGGCGTTTCCCCCTGGAAGCTCCCTCGTGCGCTCTCCTGTTCCGA"
    "CCCTGCCGCTTACCGGATACCTGTCCGCCTTTCTCCCTTCGGGAAGCGTGGCGCTTTCTCATAGCTCACGCTGTAGGTATCTCAGTTCGGTGTAGGTCGT"
    "TCGCTCCAAGCTGGGCTGTGTGCACGAACCCCCCGTTCAGCCCGACCGCTGCGCCTTATCCGGTAACTATCGTCTTGAGTCCAACCCGGTAAGACACGAC"
    "TTATCGCCACTGGCAGCAGCCACTGGTAACAGGATTAGCAGAGCGAGGTATGTAGGCGGTGCTACAGAGTTCTTGAAGTGGTGGCCTAACTACGGCTACA"
    "CTAGAAGGACAGTATTTGGTATCTGCGCTCTGCTGAAGCCAGTTACCTTCGGAAAAAGAGTTGGTAGCTCTTGATCCGGCAAACAAACCACCGCTGGTAG"
    "CGGTGGTTTTTTTGTTTGCAAGCAGCAGATTACGCGCAGAAAAAAAGGATCTCAAGAAGATCCTTTGATCTTTTCTACGGGGTCTGACGCTCAGTGGAAC"
    "GAAAACTCACGTTAAGGGATTTTGGTCATGAGATTATCAAAAAGGATCTTCACCTAGATCCTTTTAAATTAAAAATGAAGTTTTAAATCAATCTAAAGTA"
    "TATATGAGTAAACTTGGTCTGACAGTTACCAATGCTTAATCAGTGAGGCACCTATCTCAGCGATCTGTCTATTTCGTTCATCCATAGTTGCCTGACTCCCC"
    "GTCGTGTAGATAACTACGATACGGGAGGGCTTACCATCTGGCCCCAGTGCTGCAATGATACCGCGAGACCCACGCTCACCGGCTCCAGATTTATCAGCAAT"
    "AAACCAGCCAGCCGGAAGGGCCGAGCGCAGAAGTGGTCCTGCAACTTTATCCGCCTCCATCCAGTCTATTAATTGTTGCCGGGAAGCTAGAGTAAGTAGTT"
    "CGCCAGTTAATAGTTTGCGCAACGTTGTTGCCATTGCTACAGGCATCGTGGTGTCACGCTCGTCGTTTGGTATGGCTTCATTCAGCTCCGGTTCCCAACG"
    "ATCAAGGCGAGTTACATGATCCCCCATGTTGTGCAAAAAAGCGGTTAGCTCCTTCGGTCCTCCGATCGTTGTCAGAAGTAAGTTGGCCGCAGTGTTATCA"
    "CTCATGGTTATGGCAGCACTGCATAATTCTCTTACTGTCATGCCATCCGTAAGATGCTTTTCTGTGACTGGTGAGTACTCAACCAAGTCATTCTGAGAATA"
    "GTGTATGCGGCGACCGAGTTGCTCTTGCCCGGCGTCAATACGGGATAATACCGCGCCACATAGCAGAACTTTAAAAGTGCTCATCATTGGAAAACGTTCT"
    "TCGGGGCGAAAACTCTCAAGGATCTTACCGCTGTTGAGATCCAGTTCGATGTAACCCACTCGTGCACCCAACTGATCTTCAGCATCTTTTACTTTCACCAG"
    "CGTTTCTGGGTGAGCAAAAACAGGAAGGCAAAATGCCGCAAAAAAGGGAATAAGGGCGACACGGAAATGTTGAATACTCATACTCTTCCTTTTTCAATAT"
    "TATTGAAGCATTTATCAGGGTTATTGTCTCATGAGCGGATACATATTTGAATGTATTTAGAAAAATAAACAAATAGGGGTTCCGCGCACATTTCCCCGAAA"
    "AGTGCCACCTGACGTCTAAGAAACCATTATTATCATGACATTAACCTATAAAAATAGGCGTATCACGAGGCCCTTTCGTC"
)

def get_reference_plasmids() -> List[PlasmidDocumentDTO]:
    puc19_features = [
        Feature(
            id="feat_lacZ",
            name="lacZ (alpha peptide)",
            feature_type="CDS",
            start=146,
            end=469,
            strand=1,
            color="#3b82f6",
            notes="Beta-galactosidase alpha peptide for blue/white screening"
        ),
        Feature(
            id="feat_plac",
            name="Plac promoter",
            feature_type="promoter",
            start=81,
            end=109,
            strand=1,
            color="#22c55e",
            notes="lac promoter"
        ),
        Feature(
            id="feat_mcs",
            name="Multiple Cloning Site (MCS)",
            feature_type="misc_feature",
            start=396,
            end=454,
            strand=1,
            color="#ec4899",
            notes="EcoRI, SacI, KpnI, SmaI, BamHI, XbaI, SalI, PstI, SphI, HindIII"
        ),
        Feature(
            id="feat_ampR",
            name="AmpR (bla)",
            feature_type="CDS",
            start=1629,
            end=2489,
            strand=-1,
            color="#f59e0b",
            notes="Beta-lactamase conferring ampicillin resistance"
        ),
        Feature(
            id="feat_ori",
            name="ori (pMB1)",
            feature_type="rep_origin",
            start=867,
            end=1455,
            strand=-1,
            color="#a855f7",
            notes="High-copy plasmid origin of replication"
        ),
        Feature(
            id="feat_m13_rev",
            name="M13 reverse primer binding",
            feature_type="primer_bind",
            start=205,
            end=221,
            strand=-1,
            color="#eab308",
            notes="Universal M13 reverse primer site"
        ),
        Feature(
            id="feat_m13_fwd",
            name="M13 forward primer binding",
            feature_type="primer_bind",
            start=491,
            end=507,
            strand=1,
            color="#eab308",
            notes="Universal M13 forward (-20) primer site"
        )
    ]

    puc19_stats = SequenceService.calculate_stats(PUC19_SEQ, topology="circular")
    puc19 = PlasmidDocumentDTO(
        id="pUC19",
        name="pUC19",
        description="Standard 2686 bp E. coli cloning vector with AmpR, lacZ alpha, and high-copy pMB1 origin.",
        topology="circular",
        sequence=PUC19_SEQ,
        length=len(PUC19_SEQ),
        features=puc19_features,
        stats=puc19_stats
    )

    plasmids = [puc19]

    # Try loading authentic pBR322 from pbr322.gb if file exists
    pbr_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "backend", "pbr322.gb")
    if not os.path.exists(pbr_path):
        pbr_path = "pbr322.gb"

    if os.path.exists(pbr_path):
        try:
            with open(pbr_path, "r") as f:
                pbr = GenBankService.parse_genbank(f.read())
                pbr.id = "pBR322"
                pbr.name = "pBR322"
                pbr.description = "Benchmark 4361 bp E. coli vector carrying AmpR, TetR, and rop."
                plasmids.append(pbr)
        except Exception:
            pass

    return plasmids
