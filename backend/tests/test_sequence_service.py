import pytest
from app.services.sequence_service import SequenceService
from app.models.sequence import Feature

def test_sequence_stats():
    seq = "ATGCATGC"
    stats = SequenceService.calculate_stats(seq, topology="linear")
    assert stats.length == 8
    assert stats.gc_percent == 50.0
    assert stats.at_percent == 50.0
    assert stats.counts['A'] == 2
    assert stats.counts['T'] == 2
    assert stats.counts['G'] == 2
    assert stats.counts['C'] == 2
    assert stats.is_valid_dna is True

def test_reverse_complement():
    seq = "ATGCGTAC"
    rev = SequenceService.reverse_complement(seq)
    assert rev == "GTACGCAT"

def test_complement():
    seq = "ATGC"
    comp = SequenceService.complement(seq)
    assert comp == "TACG"

def test_insert_sequence_shifts_features():
    # Sequence of length 10, feature from 5..8
    seq = "AAAAAAAAAA"
    features = [
        Feature(id="f1", name="TestFeat", feature_type="CDS", start=5, end=8, strand=1)
    ]
    # Insert 3 'C's after position 2 (before feature)
    new_seq, new_feats = SequenceService.insert_sequence(seq, features, position=2, insert_seq="CCC")
    assert len(new_seq) == 13
    assert new_seq == "AACCCAAAAAAAA"
    assert new_feats[0].start == 8  # 5 + 3
    assert new_feats[0].end == 11   # 8 + 3

def test_insert_sequence_inside_feature_expands():
    seq = "AAAAAAAAAA"
    features = [
        Feature(id="f1", name="TestFeat", feature_type="CDS", start=5, end=8, strand=1)
    ]
    # Insert 2 'G's inside feature at position 6
    new_seq, new_feats = SequenceService.insert_sequence(seq, features, position=6, insert_seq="GG")
    assert len(new_seq) == 12
    assert new_feats[0].start == 5
    assert new_feats[0].end == 10  # 8 + 2

def test_delete_sequence_adjusts_features():
    seq = "AAACCCGGGTTT"  # length 12
    features = [
        Feature(id="f1", name="Before", feature_type="misc", start=1, end=3, strand=1),
        Feature(id="f2", name="Middle", feature_type="CDS", start=4, end=6, strand=1),
        Feature(id="f3", name="After", feature_type="promoter", start=7, end=9, strand=1)
    ]
    # Delete 'CCC' at 4..6 (length 3)
    new_seq, new_feats = SequenceService.delete_sequence(seq, features, del_start=4, del_end=6)
    assert new_seq == "AAAGGGTTT"
    assert len(new_feats) == 2
    assert new_feats[0].name == "Before"
    assert new_feats[0].start == 1 and new_feats[0].end == 3
    assert new_feats[1].name == "After"
    assert new_feats[1].start == 4 and new_feats[1].end == 6  # 7-3 and 9-3

def test_search_sequence_with_iupac_and_circular():
    seq = "ATGCGTA"
    # Search for R (A or G) followed by T: RT -> matches AT (idx 0), GT (idx 4)
    res = SequenceService.search_sequence(seq, "RT", match_reverse_complement=False, allow_iupac=True, is_circular=False)
    assert res.total_matches == 2

    # Circular wrap test: seq is "ATGCGTA", length 7.
    # Look for query "TAA" across circular boundary: seq[-1] is 'A', seq[0:2] is 'AT' -> "AAT"
    # Or query "TAAT": seq[-2:] is "TA" + seq[:2] is "AT" -> "TAAT"
    circ_seq = "GGGCTAATCCC"  # linear
    circ_res = SequenceService.search_sequence("CCCAGGG", "GCCC", match_reverse_complement=False, is_circular=True)
    assert any(m.start == 7 and m.end == 3 for m in circ_res.matches)
