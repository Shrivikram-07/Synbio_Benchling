import pytest
from app.services.genbank_service import GenBankService
from app.services.reference_data import get_reference_plasmids
from app.models.sequence import PlasmidDocumentDTO, Feature

SAMPLE_GENBANK = """LOCUS       test_plasmid             20 bp    DNA     circular SYN 20-NOV-2026
DEFINITION  Synthetic test plasmid.
ACCESSION   test_plasmid
VERSION     test_plasmid.1
KEYWORDS    .
SOURCE      synthetic DNA construct
  ORGANISM  synthetic DNA construct
            .
FEATURES             Location/Qualifiers
     CDS             5..15
                     /label="test_gene"
                     /note="A test CDS"
                     /ApEinfo_fcolor="#3b82f6"
ORIGIN
        1 atgcatgcat gcatgcatgc
//
"""

def test_parse_and_export_genbank():
    plasmid = GenBankService.parse_genbank(SAMPLE_GENBANK)
    assert plasmid.length == 20
    assert plasmid.name == "test_plasmid"
    assert plasmid.topology == "circular"
    assert len(plasmid.features) == 1
    assert plasmid.features[0].name == "test_gene"
    assert plasmid.features[0].start == 5
    assert plasmid.features[0].end == 15
    assert plasmid.features[0].color == "#3b82f6"

    # Export back to GenBank format
    exported_gb = GenBankService.export_genbank(plasmid)
    assert "LOCUS" in exported_gb
    assert "test_plasmid" in exported_gb
    assert "CDS" in exported_gb
    assert "5..15" in exported_gb

    # Re-parse exported text to ensure true idempotence
    reparsed = GenBankService.parse_genbank(exported_gb)
    assert reparsed.length == plasmid.length
    assert reparsed.sequence == plasmid.sequence
    assert len(reparsed.features) == len(plasmid.features)

def test_reference_plasmids():
    refs = get_reference_plasmids()
    assert len(refs) >= 2
    puc19 = next(p for p in refs if p.name == "pUC19")
    assert puc19.length == 2686
    assert any(f.name == "lacZ (alpha peptide)" for f in puc19.features)
    assert any(f.name == "AmpR (bla)" for f in puc19.features)
    assert any(f.name == "ori (pMB1)" for f in puc19.features)
