import re
from typing import List, Tuple, Dict, Any, Optional
from Bio.Seq import Seq
from Bio.SeqUtils import molecular_weight
from Bio.SeqUtils.MeltingTemp import Tm_NN, Tm_Wallace
from app.models.sequence import (
    Feature, FeatureCreate, SequenceStats, SearchMatch, SearchResponse
)

IUPAC_REGEX_MAP = {
    'A': 'A', 'C': 'C', 'G': 'G', 'T': 'T', 'U': 'T',
    'R': '[AG]', 'Y': '[CT]', 'S': '[GC]', 'W': '[AT]',
    'K': '[GT]', 'M': '[AC]', 'B': '[CGT]', 'D': '[AGT]',
    'H': '[ACT]', 'V': '[ACG]', 'N': '[ACGT]'
}

class SequenceService:
    @staticmethod
    def sanitize_sequence(seq: str) -> str:
        """Removes whitespace, digits, newlines, and converts to uppercase."""
        if not seq:
            return ""
        return re.sub(r'[^A-Za-z]', '', seq).upper()

    @staticmethod
    def calculate_stats(seq_str: str, topology: str = "circular") -> SequenceStats:
        """Calculates real biological sequence stats using Biopython."""
        sanitized = SequenceService.sanitize_sequence(seq_str)
        length = len(sanitized)
        if length == 0:
            return SequenceStats(
                length=0,
                gc_percent=0.0,
                at_percent=0.0,
                melting_temp_c=0.0,
                molecular_weight_da=0.0,
                extinction_coefficient=0.0,
                counts={'A': 0, 'C': 0, 'G': 0, 'T': 0, 'N': 0},
                is_valid_dna=True
            )

        counts = {
            'A': sanitized.count('A'),
            'C': sanitized.count('C'),
            'G': sanitized.count('G'),
            'T': sanitized.count('T'),
            'N': sanitized.count('N'),
        }
        total_known = counts['A'] + counts['C'] + counts['G'] + counts['T']
        
        if total_known > 0:
            gc_percent = round(((counts['G'] + counts['C']) / total_known) * 100.0, 2)
            at_percent = round(((counts['A'] + counts['T']) / total_known) * 100.0, 2)
        else:
            gc_percent = 0.0
            at_percent = 0.0

        # Calculate Melting Temperature (Tm)
        try:
            seq_obj = Seq(sanitized)
            if length < 14:
                tm = round(float(Tm_Wallace(seq_obj)), 2)
            else:
                # Nearest-neighbor method under standard salt (50mM Na+, 300nM primer)
                tm = round(float(Tm_NN(seq_obj, Na=50, dnac1=300)), 2)
        except Exception:
            # Fallback thermodynamic approximation
            tm = round(64.9 + 41.0 * (counts['G'] + counts['C'] - 16.4) / length, 2) if length > 0 else 0.0

        # Molecular Weight (double-stranded dsDNA for circular plasmid, or ssDNA)
        try:
            mw = round(float(molecular_weight(Seq(sanitized), seq_type="DNA", double_stranded=True, circular=(topology == "circular"))), 2)
        except Exception:
            # Approx dsDNA: 650 Da per base pair
            mw = round(length * 650.0, 2)

        # Extinction coefficient approx at 260 nm (M^-1 cm^-1)
        ext_coeff = round((counts['A'] * 15200 + counts['C'] * 7050 + counts['G'] * 12010 + counts['T'] * 8400) * 0.9, 2)

        is_valid = bool(re.match(r'^[ACGTNRYWSKMBDHV]+$', sanitized))

        return SequenceStats(
            length=length,
            gc_percent=gc_percent,
            at_percent=at_percent,
            melting_temp_c=tm,
            molecular_weight_da=mw,
            extinction_coefficient=ext_coeff,
            counts=counts,
            is_valid_dna=is_valid
        )

    @staticmethod
    def reverse_complement(seq_str: str) -> str:
        """Computes true reverse complement using standard Watson-Crick pairing."""
        sanitized = SequenceService.sanitize_sequence(seq_str)
        return str(Seq(sanitized).reverse_complement())

    @staticmethod
    def complement(seq_str: str) -> str:
        """Computes complement without reversing."""
        sanitized = SequenceService.sanitize_sequence(seq_str)
        return str(Seq(sanitized).complement())

    @staticmethod
    def insert_sequence(
        seq: str,
        features: List[Feature],
        position: int,  # 1-based position after which insertion occurs (0 = at start)
        insert_seq: str,
        is_circular: bool = True
    ) -> Tuple[str, List[Feature]]:
        """
        Inserts new nucleotides and synchronizes all feature coordinates.
        Uses 1-based biological coordinates.
        """
        insert_seq = SequenceService.sanitize_sequence(insert_seq)
        insert_len = len(insert_seq)
        if insert_len == 0:
            return seq, features

        pos = max(0, min(position, len(seq)))
        new_seq = seq[:pos] + insert_seq + seq[pos:]
        new_features: List[Feature] = []

        for feat in features:
            f_start = feat.start
            f_end = feat.end

            # Standard non-origin-spanning feature
            if f_start <= f_end:
                if pos < f_start:
                    # Insertion strictly before feature
                    new_start = f_start + insert_len
                    new_end = f_end + insert_len
                elif pos >= f_start and pos < f_end:
                    # Insertion strictly inside feature -> feature expands
                    new_start = f_start
                    new_end = f_end + insert_len
                else:
                    # Insertion strictly after feature
                    new_start = f_start
                    new_end = f_end
            else:
                # Origin-spanning circular feature (e.g. 2600 to 150)
                if pos >= f_start:
                    # Inside before-wrap segment
                    new_start = f_start
                    new_end = f_end + insert_len
                elif pos < f_end:
                    # Inside after-wrap segment
                    new_start = f_start + insert_len
                    new_end = f_end + insert_len
                else:
                    # In between the wrap endpoints
                    new_start = f_start + insert_len
                    new_end = f_end

            new_features.append(
                Feature(
                    id=feat.id,
                    name=feat.name,
                    feature_type=feat.feature_type,
                    start=new_start,
                    end=new_end,
                    strand=feat.strand,
                    color=feat.color,
                    qualifiers=feat.qualifiers,
                    notes=feat.notes
                )
            )

        return new_seq, new_features

    @staticmethod
    def delete_sequence(
        seq: str,
        features: List[Feature],
        del_start: int,  # 1-based start inclusive
        del_end: int,    # 1-based end inclusive
        is_circular: bool = True
    ) -> Tuple[str, List[Feature]]:
        """
        Deletes a slice of sequence and dynamically adjusts feature boundaries.
        Features completely engulfed by deletion are deleted.
        Features partially overlapping deletion are truncated.
        """
        seq_len = len(seq)
        if del_start < 1 or del_end > seq_len or del_start > del_end:
            raise ValueError(f"Invalid deletion range: {del_start}..{del_end} for sequence of length {seq_len}")

        del_len = del_end - del_start + 1
        new_seq = seq[:del_start - 1] + seq[del_end:]
        new_features: List[Feature] = []

        for feat in features:
            f_start = feat.start
            f_end = feat.end

            if f_start <= f_end:
                # Feature completely before deletion
                if f_end < del_start:
                    new_features.append(feat)
                # Feature completely after deletion
                elif f_start > del_end:
                    new_feat = feat.model_copy(update={
                        "start": f_start - del_len,
                        "end": f_end - del_len
                    })
                    new_features.append(new_feat)
                # Feature completely inside deletion -> dropped
                elif f_start >= del_start and f_end <= del_end:
                    continue
                # Feature starts before deletion and ends inside deletion
                elif f_start < del_start and f_end <= del_end:
                    new_end = del_start - 1
                    if new_end >= f_start:
                        new_features.append(feat.model_copy(update={"end": new_end}))
                # Feature starts inside deletion and ends after deletion
                elif f_start >= del_start and f_end > del_end:
                    new_start = del_start
                    new_end = f_end - del_len
                    if new_end >= new_start:
                        new_features.append(feat.model_copy(update={"start": new_start, "end": new_end}))
                # Deletion is strictly inside the feature -> feature shrinks
                elif f_start < del_start and f_end > del_end:
                    new_features.append(feat.model_copy(update={"end": f_end - del_len}))
            else:
                # Origin-spanning circular feature (f_start..seq_len and 1..f_end)
                # Segment A: [f_start, seq_len]; Segment B: [1, f_end]
                new_len = seq_len - del_len
                if new_len <= 0:
                    continue
                # Deletion strictly in the gap between f_end and f_start
                if del_start > f_end and del_end < f_start:
                    new_features.append(feat.model_copy(update={"start": f_start - del_len, "end": f_end}))
                else:
                    # Compute remaining bases for segment A and segment B accurately
                    keep_a_len = (seq_len - f_start + 1) - max(0, min(seq_len, del_end) - max(f_start, del_start) + 1 if del_end >= f_start else 0)
                    keep_b_len = f_end - max(0, min(f_end, del_end) - max(1, del_start) + 1 if del_start <= f_end else 0)
                    if keep_a_len <= 0 and keep_b_len <= 0:
                        continue
                    if keep_b_len <= 0:
                        # Only segment A remains (no longer wraps)
                        ns = f_start if del_start >= f_start else max(1, f_start - del_len)
                        new_features.append(feat.model_copy(update={"start": ns, "end": min(new_len, ns + keep_a_len - 1)}))
                    elif keep_a_len <= 0:
                        # Only segment B remains (no longer wraps)
                        new_features.append(feat.model_copy(update={"start": 1, "end": min(new_len, keep_b_len)}))
                    else:
                        # Still wraps across origin
                        new_features.append(feat.model_copy(update={"start": new_len - keep_a_len + 1, "end": keep_b_len}))

        return new_seq, new_features

    @staticmethod
    def replace_sequence(
        seq: str,
        features: List[Feature],
        start: int,
        end: int,
        replacement: str,
        is_circular: bool = True
    ) -> Tuple[str, List[Feature]]:
        """Replaces a slice [start..end] with replacement string."""
        replacement = SequenceService.sanitize_sequence(replacement)
        temp_seq, temp_features = SequenceService.delete_sequence(seq, features, start, end, is_circular)
        final_seq, final_features = SequenceService.insert_sequence(
            temp_seq, temp_features, start - 1, replacement, is_circular
        )
        return final_seq, final_features

    @staticmethod
    def search_sequence(
        seq: str,
        query: str,
        match_reverse_complement: bool = True,
        allow_iupac: bool = True,
        is_circular: bool = True
    ) -> SearchResponse:
        """
        Performs regex-based motif search with IUPAC degeneracy and circular wrap-around matching.
        """
        clean_query = SequenceService.sanitize_sequence(query)
        if not clean_query:
            return SearchResponse(query=query, total_matches=0, matches=[])

        seq_len = len(seq)
        if seq_len == 0:
            return SearchResponse(query=query, total_matches=0, matches=[])

        # Convert query to regex pattern
        def query_to_regex(q_str: str) -> str:
            if not allow_iupac:
                return re.escape(q_str)
            return "".join(IUPAC_REGEX_MAP.get(ch, ch) for ch in q_str)

        matches: List[SearchMatch] = []
        forward_regex = query_to_regex(clean_query)

        # For circular DNA, append the first len(query)-1 bases to test wrap-around
        wrap_bases = len(clean_query) - 1 if is_circular and len(clean_query) > 1 else 0
        search_target = seq + (seq[:wrap_bases] if wrap_bases > 0 else "")

        # Forward strand search
        for m in re.finditer(f"(?={forward_regex})", search_target):
            idx = m.start()
            if idx >= seq_len:
                break
            matched_len = len(clean_query)
            match_start = idx + 1
            match_end = ((idx + matched_len - 1) % seq_len) + 1
            matched_str = search_target[idx:idx + matched_len]
            matches.append(SearchMatch(
                start=match_start,
                end=match_end,
                strand=1,
                matched_sequence=matched_str
            ))

        # Reverse complement search
        if match_reverse_complement:
            rev_comp = SequenceService.reverse_complement(clean_query)
            rev_regex = query_to_regex(rev_comp)
            for m in re.finditer(f"(?={rev_regex})", search_target):
                idx = m.start()
                if idx >= seq_len:
                    break
                matched_len = len(clean_query)
                match_start = idx + 1
                match_end = ((idx + matched_len - 1) % seq_len) + 1
                matched_str = search_target[idx:idx + matched_len]
                matches.append(SearchMatch(
                    start=match_start,
                    end=match_end,
                    strand=-1,
                    matched_sequence=matched_str
                ))

        # Sort matches by start position
        matches.sort(key=lambda x: (x.start, x.strand))
        return SearchResponse(query=clean_query, total_matches=len(matches), matches=matches)

    @staticmethod
    def translate_sequence(seq_str: str, frame: int = 1) -> str:
        """Translates DNA sequence to protein amino acid sequence (frames +1,+2,+3,-1,-2,-3)."""
        if frame not in (1, 2, 3, -1, -2, -3):
            raise ValueError(f"Invalid reading frame '{frame}'. Expected one of: 1, 2, 3, -1, -2, -3.")
        clean = SequenceService.sanitize_sequence(seq_str)
        if frame < 0:
            clean = SequenceService.reverse_complement(clean)
            offset = abs(frame) - 1
        else:
            offset = frame - 1
        sub = clean[offset:]
        rem = len(sub) % 3
        if rem != 0:
            sub = sub[:-rem]
        if not sub:
            return ""
        return str(Seq(sub).translate(to_stop=False))
