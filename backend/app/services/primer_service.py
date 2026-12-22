import re
import uuid
from typing import List, Dict, Any, Optional, Tuple
from Bio.Seq import Seq
from Bio.SeqUtils import molecular_weight
import primer3

from app.models.sequence import Feature
from app.services.restriction_service import calculate_gel_migration

# Standard PCR buffer salt presets (concentrations in mM / nM)
PCR_SALT_PRESETS: Dict[str, Dict[str, float]] = {
    "standard": {"mv_conc": 50.0, "dv_conc": 1.5, "dntp_conc": 0.6, "dna_conc": 50.0},
    "taq": {"mv_conc": 50.0, "dv_conc": 1.5, "dntp_conc": 0.2, "dna_conc": 50.0},
    "phusion": {"mv_conc": 50.0, "dv_conc": 1.5, "dntp_conc": 0.2, "dna_conc": 500.0},
    "q5": {"mv_conc": 50.0, "dv_conc": 2.0, "dntp_conc": 0.2, "dna_conc": 500.0},
}


def sanitize_dna(seq: str) -> str:
    """Remove non-letter characters and uppercase."""
    if not seq:
        return ""
    return re.sub(r"[^A-Za-z]", "", seq).upper()


def reverse_complement(seq: str) -> str:
    return str(Seq(sanitize_dna(seq)).reverse_complement())


def _resolve_salt(
    mv_conc: float = 50.0,
    dv_conc: float = 1.5,
    dntp_conc: float = 0.6,
    dna_conc: float = 50.0,
) -> Dict[str, float]:
    return {
        "mv_conc": float(mv_conc),
        "dv_conc": float(dv_conc),
        "dntp_conc": float(dntp_conc),
        "dna_conc": float(dna_conc),
    }


def _gc_percent(seq: str) -> float:
    if not seq:
        return 0.0
    gc = seq.count("G") + seq.count("C")
    return round((gc / len(seq)) * 100.0, 2)


def _gc_clamp(seq: str) -> int:
    """Count G/C nucleotides in the final 5 bases at the 3' end."""
    tail = seq[-5:]
    return tail.count("G") + tail.count("C")


def _max_homopolymer(seq: str) -> int:
    if not seq:
        return 0
    best = 1
    run = 1
    for i in range(1, len(seq)):
        if seq[i] == seq[i - 1]:
            run += 1
            if run > best:
                best = run
        else:
            run = 1
    return best


def _cal_to_kcal(val: float) -> float:
    return round(float(val) / 1000.0, 2)


def analyze_primer(
    sequence: str,
    name: str = "Primer",
    mv_conc: float = 50.0,
    dv_conc: float = 1.5,
    dntp_conc: float = 0.6,
    dna_conc: float = 50.0,
    template_context: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Analyze a single DNA primer using Primer3 nearest-neighbor thermodynamics.
    Reports length, GC%, Tm, GC clamp, hairpin, self-dimer, 3' stability, and warnings.
    """
    seq = sanitize_dna(sequence)
    if not seq:
        raise ValueError("Primer sequence cannot be empty.")

    if not re.match(r"^[ACGTN]+$", seq):
        raise ValueError("Primer sequence contains invalid DNA characters (allowed: A, C, G, T, N).")

    salt = _resolve_salt(mv_conc, dv_conc, dntp_conc, dna_conc)
    length = len(seq)
    gc = _gc_percent(seq)
    gc_c = _gc_clamp(seq)
    max_run = _max_homopolymer(seq)

    tm = round(float(primer3.calc_tm(seq, **salt)), 2) if length >= 2 else 0.0

    hairpin_res = primer3.calc_hairpin(seq, output_structure=True, **salt)
    homodimer_res = primer3.calc_homodimer(seq, output_structure=True, **salt)

    end_stab_dg = None
    if template_context:
        ctx = sanitize_dna(template_context)
        if len(ctx) >= length:
            es = primer3.calc_end_stability(seq, ctx, **salt)
            end_stab_dg = _cal_to_kcal(es.dg)
    elif length >= 5:
        es = primer3.calc_end_stability(seq, seq, **salt)
        end_stab_dg = _cal_to_kcal(es.dg)

    hairpin = {
        "structure_found": bool(hairpin_res.structure_found),
        "tm_c": round(float(hairpin_res.tm), 2) if hairpin_res.structure_found else 0.0,
        "dg_kcal": _cal_to_kcal(hairpin_res.dg) if hairpin_res.structure_found else 0.0,
        "ascii_structure": hairpin_res.ascii_structure or "",
    }
    homodimer = {
        "structure_found": bool(homodimer_res.structure_found),
        "tm_c": round(float(homodimer_res.tm), 2) if homodimer_res.structure_found else 0.0,
        "dg_kcal": _cal_to_kcal(homodimer_res.dg) if homodimer_res.structure_found else 0.0,
        "ascii_structure": homodimer_res.ascii_structure or "",
    }

    warnings: List[str] = []
    if length < 15:
        warnings.append(f"Short primer ({length} nt); specificity may be low.")
    elif length > 35:
        warnings.append(f"Long primer ({length} nt); check for secondary structures.")
    if gc < 40.0 or gc > 65.0:
        warnings.append(f"GC content ({gc}%) is outside ideal 40–65% range.")
    if tm < 52.0:
        warnings.append(f"Low Tm ({tm} °C); consider lengthening primer.")
    elif tm > 72.0:
        warnings.append(f"High Tm ({tm} °C); consider shortening annealing region.")
    if gc_c == 0:
        warnings.append("No 3' GC clamp (0 G/C in last 5 bases).")
    elif gc_c >= 4:
        warnings.append(f"Strong 3' GC clamp ({gc_c}/5 G/C); may cause mispriming.")
    if max_run >= 5:
        warnings.append(f"Contains homopolymer run of {max_run} identical bases.")
    if hairpin["structure_found"] and (hairpin["dg_kcal"] <= -2.0 or hairpin["tm_c"] >= tm - 10.0):
        warnings.append(f"Significant hairpin (ΔG = {hairpin['dg_kcal']} kcal/mol, Tm = {hairpin['tm_c']} °C).")
    if homodimer["structure_found"] and homodimer["dg_kcal"] <= -5.0:
        warnings.append(f"Strong self-dimer (ΔG = {homodimer['dg_kcal']} kcal/mol, Tm = {homodimer['tm_c']} °C).")

    return {
        "name": name,
        "sequence": seq,
        "length": length,
        "gc_percent": gc,
        "tm_c": tm,
        "gc_clamp": gc_c,
        "max_homopolymer": max_run,
        "end_stability_dg_kcal": end_stab_dg,
        "hairpin": hairpin,
        "homodimer": homodimer,
        "warnings": warnings,
    }


def check_primer_pair(
    forward_seq: str,
    reverse_seq: str,
    forward_name: str = "Forward",
    reverse_name: str = "Reverse",
    mv_conc: float = 50.0,
    dv_conc: float = 1.5,
    dntp_conc: float = 0.6,
    dna_conc: float = 50.0,
) -> Dict[str, Any]:
    """
    Evaluate forward/reverse primer pair compatibility via Primer3 heterodimer analysis,
    Tm difference, and recommended annealing temperature.
    """
    salt = _resolve_salt(mv_conc, dv_conc, dntp_conc, dna_conc)
    fwd = analyze_primer(forward_seq, name=forward_name, **salt)
    rev = analyze_primer(reverse_seq, name=reverse_name, **salt)

    het_res = primer3.calc_heterodimer(fwd["sequence"], rev["sequence"], output_structure=True, **salt)
    heterodimer = {
        "structure_found": bool(het_res.structure_found),
        "tm_c": round(float(het_res.tm), 2) if het_res.structure_found else 0.0,
        "dg_kcal": _cal_to_kcal(het_res.dg) if het_res.structure_found else 0.0,
        "ascii_structure": het_res.ascii_structure or "",
    }

    delta_tm = round(abs(fwd["tm_c"] - rev["tm_c"]), 2)
    # Standard guideline: Ta ≈ min(Tm_fwd, Tm_rev) - 3°C (capped between 45 and 72°C)
    recommended_ta = round(max(45.0, min(72.0, min(fwd["tm_c"], rev["tm_c"]) - 3.0)), 1)

    issues: List[str] = []
    status = "good"

    if delta_tm > 8.0:
        status = "incompatible"
        issues.append(f"Large Tm mismatch (ΔTm = {delta_tm} °C > 8 °C).")
    elif delta_tm > 4.0:
        if status == "good":
            status = "warning"
        issues.append(f"Moderate Tm mismatch (ΔTm = {delta_tm} °C; ideal ≤ 4 °C).")

    if heterodimer["structure_found"]:
        if heterodimer["dg_kcal"] <= -9.0:
            status = "incompatible"
            issues.append(
                f"Very strong cross-dimer (ΔG = {heterodimer['dg_kcal']} kcal/mol, Tm = {heterodimer['tm_c']} °C)."
            )
        elif heterodimer["dg_kcal"] <= -5.0:
            if status == "good":
                status = "warning"
            issues.append(
                f"Moderate cross-dimer (ΔG = {heterodimer['dg_kcal']} kcal/mol, Tm = {heterodimer['tm_c']} °C)."
            )

    if fwd["hairpin"]["structure_found"] and fwd["hairpin"]["dg_kcal"] <= -4.0:
        if status == "good":
            status = "warning"
        issues.append(f"Forward primer forms stable hairpin ({fwd['hairpin']['dg_kcal']} kcal/mol).")
    if rev["hairpin"]["structure_found"] and rev["hairpin"]["dg_kcal"] <= -4.0:
        if status == "good":
            status = "warning"
        issues.append(f"Reverse primer forms stable hairpin ({rev['hairpin']['dg_kcal']} kcal/mol).")

    return {
        "forward": fwd,
        "reverse": rev,
        "delta_tm_c": delta_tm,
        "recommended_ta_c": recommended_ta,
        "heterodimer": heterodimer,
        "compatibility_status": status,
        "issues": issues,
    }


def _normalize_coord_1based(pos: int, seq_len: int) -> int:
    """Wrap a 1-based coordinate into [1, seq_len] for circular sequences."""
    return ((pos - 1) % seq_len) + 1


def design_primer_pairs(
    sequence: str,
    topology: str = "circular",
    target_start: Optional[int] = None,
    target_end: Optional[int] = None,
    product_size_min: int = 100,
    product_size_max: Optional[int] = None,
    primer_min_size: int = 18,
    primer_opt_size: int = 20,
    primer_max_size: int = 25,
    tm_min: float = 57.0,
    tm_opt: float = 60.0,
    tm_max: float = 65.0,
    gc_min: float = 40.0,
    gc_max: float = 65.0,
    num_return: int = 5,
    mv_conc: float = 50.0,
    dv_conc: float = 1.5,
    dntp_conc: float = 0.6,
    dna_conc: float = 50.0,
) -> Dict[str, Any]:
    """
    Design forward/reverse primer pairs using Primer3.
    Supports circular origin-spanning target regions by rotating the template
    and remapping returned coordinates back to 1-based plasmid coordinates.
    """
    seq = sanitize_dna(sequence)
    seq_len = len(seq)
    is_circular = topology.lower() == "circular"

    if seq_len < 60:
        raise ValueError("Template sequence must be at least 60 bp to design primers.")

    # Resolve target window and possible circular rotation offset (0-based shift)
    rotation_offset = 0
    working_seq = seq
    seq_args: Dict[str, Any] = {}

    if target_start is not None and target_end is not None:
        t_start = max(1, min(seq_len, int(target_start)))
        t_end = max(1, min(seq_len, int(target_end)))

        if t_start <= t_end:
            target_len = t_end - t_start + 1
            if is_circular:
                # Pad flanks around target so Primer3 can place primers outside target
                # even when target sits near position 1 or seq_len
                flank = min(seq_len - target_len, max(400, product_size_min))
                left_pad = flank // 2
                rotation_offset = (t_start - 1 - left_pad) % seq_len
                working_seq = seq[rotation_offset:] + seq[:rotation_offset]
                new_t_start_0 = left_pad
            else:
                working_seq = seq
                new_t_start_0 = t_start - 1
        else:
            # Origin-spanning circular target (e.g. 2500..200)
            if not is_circular:
                raise ValueError("Linear DNA target start cannot exceed target end.")
            target_len = (seq_len - t_start + 1) + t_end
            flank = min(seq_len - target_len, max(400, product_size_min))
            left_pad = flank // 2
            rotation_offset = (t_start - 1 - left_pad) % seq_len
            working_seq = seq[rotation_offset:] + seq[:rotation_offset]
            new_t_start_0 = left_pad

        seq_args["SEQUENCE_TARGET"] = [new_t_start_0, target_len]
        min_prod = max(product_size_min, target_len)
    else:
        min_prod = max(40, product_size_min)

    if product_size_max is None or product_size_max <= 0:
        max_prod = min(seq_len, max(min_prod + 400, 1200))
    else:
        max_prod = min(seq_len, max(min_prod, product_size_max))

    # Avoid exceeding working template length
    if min_prod >= len(working_seq):
        min_prod = max(40, len(working_seq) - 20)
    if max_prod > len(working_seq):
        max_prod = len(working_seq)

    seq_args["SEQUENCE_TEMPLATE"] = working_seq

    salt = _resolve_salt(mv_conc, dv_conc, dntp_conc, dna_conc)

    global_args: Dict[str, Any] = {
        "PRIMER_TASK": "generic",
        "PRIMER_PICK_LEFT_PRIMER": 1,
        "PRIMER_PICK_RIGHT_PRIMER": 1,
        "PRIMER_PICK_INTERNAL_OLIGO": 0,
        "PRIMER_NUM_RETURN": max(1, min(20, int(num_return))),
        "PRIMER_MIN_SIZE": int(primer_min_size),
        "PRIMER_OPT_SIZE": int(primer_opt_size),
        "PRIMER_MAX_SIZE": int(primer_max_size),
        "PRIMER_MIN_TM": float(tm_min),
        "PRIMER_OPT_TM": float(tm_opt),
        "PRIMER_MAX_TM": float(tm_max),
        "PRIMER_MIN_GC": float(gc_min),
        "PRIMER_MAX_GC": float(gc_max),
        "PRIMER_PRODUCT_SIZE_RANGE": [[int(min_prod), int(max_prod)]],
        "PRIMER_SALT_MONOVALENT": salt["mv_conc"],
        "PRIMER_SALT_DIVALENT": salt["dv_conc"],
        "PRIMER_DNTP_CONC": salt["dntp_conc"],
        "PRIMER_DNA_CONC": salt["dna_conc"],
        "PRIMER_MAX_POLY_X": 5,
    }

    raw = primer3.design_primers(seq_args=seq_args, global_args=global_args)
    returned_count = int(raw.get("PRIMER_PAIR_NUM_RETURNED", 0))

    pairs: List[Dict[str, Any]] = []
    for i in range(returned_count):
        left_seq = raw[f"PRIMER_LEFT_{i}_SEQUENCE"]
        right_seq = raw[f"PRIMER_RIGHT_{i}_SEQUENCE"]
        left_pos_0, left_len = raw[f"PRIMER_LEFT_{i}"]
        right_pos_0, right_len = raw[f"PRIMER_RIGHT_{i}"]
        prod_size = int(raw[f"PRIMER_PAIR_{i}_PRODUCT_SIZE"])
        penalty = round(float(raw.get(f"PRIMER_PAIR_{i}_PENALTY", 0.0)), 3)

        # In Primer3:
        # - left_pos_0 is 0-based 5' start of forward primer on working_seq
        # - right_pos_0 is 0-based 5' start of reverse primer (highest index on sense strand)
        if is_circular:
            fwd_start = _normalize_coord_1based(rotation_offset + left_pos_0 + 1, seq_len)
            fwd_end = _normalize_coord_1based(rotation_offset + left_pos_0 + left_len, seq_len)
            rev_end = _normalize_coord_1based(rotation_offset + right_pos_0 + 1, seq_len)
            rev_start = _normalize_coord_1based(rotation_offset + right_pos_0 - right_len + 2, seq_len)
        else:
            fwd_start = left_pos_0 + 1
            fwd_end = left_pos_0 + left_len
            rev_end = right_pos_0 + 1
            rev_start = right_pos_0 - right_len + 2

        pair_eval = check_primer_pair(
            left_seq,
            right_seq,
            forward_name=f"Fwd_{i+1}",
            reverse_name=f"Rev_{i+1}",
            **salt,
        )

        # Extract amplicon sequence (respecting circular wrap-around)
        if fwd_start <= rev_end:
            amplicon_seq = seq[fwd_start - 1 : rev_end]
            spans_origin = False
        else:
            amplicon_seq = seq[fwd_start - 1 :] + seq[:rev_end]
            spans_origin = True

        pairs.append({
            "index": i + 1,
            "penalty": penalty,
            "product_size": prod_size,
            "spans_origin": spans_origin,
            "amplicon_sequence": amplicon_seq,
            "forward": {
                **pair_eval["forward"],
                "start": fwd_start,
                "end": fwd_end,
                "strand": 1,
            },
            "reverse": {
                **pair_eval["reverse"],
                "start": rev_start,
                "end": rev_end,
                "strand": -1,
            },
            "delta_tm_c": pair_eval["delta_tm_c"],
            "recommended_ta_c": pair_eval["recommended_ta_c"],
            "heterodimer": pair_eval["heterodimer"],
            "compatibility_status": pair_eval["compatibility_status"],
            "issues": pair_eval["issues"],
        })

    return {
        "returned_count": returned_count,
        "left_explain": raw.get("PRIMER_LEFT_EXPLAIN", ""),
        "right_explain": raw.get("PRIMER_RIGHT_EXPLAIN", ""),
        "pair_explain": raw.get("PRIMER_PAIR_EXPLAIN", ""),
        "pairs": pairs,
    }


def find_primer_binding_sites(
    template_sequence: str,
    primer_sequence: str,
    topology: str = "circular",
    primer_name: str = "Primer",
    min_anneal_len: int = 15,
    max_mismatches: int = 0,
    mv_conc: float = 50.0,
    dv_conc: float = 1.5,
    dntp_conc: float = 0.6,
    dna_conc: float = 50.0,
) -> List[Dict[str, Any]]:
    """
    Find all binding sites for a primer on both strands of a template.
    Supports:
    - Circular origin-spanning sites (deduplicated)
    - 5' non-binding overhangs/tails (matches longest exact 3' annealing core >= min_anneal_len)
    - Optional mismatch tolerance on the annealing region
    """
    tmpl = sanitize_dna(template_sequence)
    primer = sanitize_dna(primer_sequence)
    tmpl_len = len(tmpl)
    p_len = len(primer)
    is_circular = topology.lower() == "circular"

    if tmpl_len == 0 or p_len == 0:
        return []

    eff_min_anneal = min(p_len, max(10, int(min_anneal_len)))
    salt = _resolve_salt(mv_conc, dv_conc, dntp_conc, dna_conc)
    search_tmpl = (tmpl + tmpl[: p_len - 1]) if is_circular and tmpl_len >= p_len else tmpl

    def _mismatch_count(a: str, b: str) -> int:
        return sum(1 for x, y in zip(a, b) if x != y)

    sites: List[Dict[str, Any]] = []
    seen_keys = set()

    # Check sense (+1) strand: primer 5'->3' matches template 5'->3'
    # Check antisense (-1) strand: reverse_complement(primer) matches template 5'->3'
    for strand in (1, -1):
        query_full = primer if strand == 1 else reverse_complement(primer)

        # 1. Exact full-length matches first
        if max_mismatches == 0:
            start_idx = search_tmpl.find(query_full, 0)
            while start_idx != -1:
                if is_circular and start_idx >= tmpl_len:
                    break
                b_start = start_idx + 1
                b_end = _normalize_coord_1based(start_idx + p_len, tmpl_len) if is_circular else start_idx + p_len
                if b_start <= tmpl_len and (is_circular or b_end <= tmpl_len):
                    key = (strand, b_start, b_end)
                    if key not in seen_keys:
                        seen_keys.add(key)
                        tm = round(float(primer3.calc_tm(primer, **salt)), 2) if p_len >= 2 else 0.0
                        sites.append({
                            "name": primer_name,
                            "strand": strand,
                            "start": b_start,
                            "end": b_end,
                            "spans_origin": b_start > b_end,
                            "full_sequence": primer,
                            "anneal_sequence": primer,
                            "tail_5prime": "",
                            "anneal_length": p_len,
                            "mismatches": 0,
                            "anneal_tm_c": tm,
                            "gc_percent": _gc_percent(primer),
                            "is_exact_full": True,
                        })
                start_idx = search_tmpl.find(query_full, start_idx + 1)
        else:
            max_start = tmpl_len if is_circular else tmpl_len - p_len + 1
            for start_idx in range(max(0, max_start)):
                window = search_tmpl[start_idx : start_idx + p_len]
                if len(window) < p_len:
                    continue
                mm = _mismatch_count(window, query_full)
                if mm <= max_mismatches:
                    b_start = start_idx + 1
                    b_end = _normalize_coord_1based(start_idx + p_len, tmpl_len) if is_circular else start_idx + p_len
                    key = (strand, b_start, b_end)
                    if key not in seen_keys:
                        seen_keys.add(key)
                        tm = round(float(primer3.calc_tm(primer, **salt)), 2) if p_len >= 2 else 0.0
                        sites.append({
                            "name": primer_name,
                            "strand": strand,
                            "start": b_start,
                            "end": b_end,
                            "spans_origin": b_start > b_end,
                            "full_sequence": primer,
                            "anneal_sequence": primer,
                            "tail_5prime": "",
                            "anneal_length": p_len,
                            "mismatches": mm,
                            "anneal_tm_c": tm,
                            "gc_percent": _gc_percent(primer),
                            "is_exact_full": mm == 0,
                        })

        # 2. If no full-length match on this strand (or primer is longer than core),
        #    check for 5' overhang/tail with exact 3' annealing seed.
        #    Match positions whose 3' end is NOT already covered by a longer match.
        covered_3p = {
            (s["end"] if s["strand"] == 1 else s["start"])
            for s in sites
            if s["strand"] == strand
        }
        if p_len > eff_min_anneal:
            # Find matches for the minimal 3' seed, then extend 5' as far as exact match holds
            seed_len = eff_min_anneal
            seed_primer = primer[-seed_len:]
            seed_query = seed_primer if strand == 1 else reverse_complement(seed_primer)
            search_s = (tmpl + tmpl[: seed_len - 1]) if is_circular and tmpl_len >= seed_len else tmpl

            pos = search_s.find(seed_query, 0)
            while pos != -1:
                if is_circular and pos >= tmpl_len:
                    break
                # Extend toward primer's 5' end
                matched_len = seed_len
                if strand == 1:
                    three_p_1based = _normalize_coord_1based(pos + seed_len, tmpl_len) if is_circular else pos + seed_len
                    while matched_len < p_len:
                        next_t_0 = pos + seed_len - matched_len - 1
                        if next_t_0 < 0:
                            if is_circular:
                                next_t_0 = (next_t_0 + tmpl_len) % tmpl_len
                            else:
                                break
                        if tmpl[next_t_0] == primer[p_len - matched_len - 1]:
                            matched_len += 1
                        else:
                            break
                    b_start = _normalize_coord_1based(pos + seed_len - matched_len + 1, tmpl_len) if is_circular else pos + seed_len - matched_len + 1
                    b_end = three_p_1based
                else:
                    # On antisense strand, primer 3' end maps to the lowest template index (pos + 1)
                    three_p_1based = pos + 1
                    while matched_len < p_len:
                        next_t_0 = (pos + matched_len)
                        if next_t_0 >= tmpl_len:
                            if is_circular:
                                next_t_0 %= tmpl_len
                            else:
                                break
                        expected_base = reverse_complement(primer[p_len - matched_len - 1])
                        if tmpl[next_t_0] == expected_base:
                            matched_len += 1
                        else:
                            break
                    b_start = three_p_1based
                    b_end = _normalize_coord_1based(pos + matched_len, tmpl_len) if is_circular else pos + matched_len

                if three_p_1based not in covered_3p and matched_len < p_len:
                    covered_3p.add(three_p_1based)
                    anneal_seq = primer[-matched_len:]
                    tail_seq = primer[:-matched_len]
                    tm = round(float(primer3.calc_tm(anneal_seq, **salt)), 2) if matched_len >= 2 else 0.0
                    sites.append({
                        "name": primer_name,
                        "strand": strand,
                        "start": b_start,
                        "end": b_end,
                        "spans_origin": b_start > b_end,
                        "full_sequence": primer,
                        "anneal_sequence": anneal_seq,
                        "tail_5prime": tail_seq,
                        "anneal_length": matched_len,
                        "mismatches": 0,
                        "anneal_tm_c": tm,
                        "gc_percent": _gc_percent(anneal_seq),
                        "is_exact_full": False,
                    })

                pos = search_s.find(seed_query, pos + 1)

    sites.sort(key=lambda s: s["start"])
    return sites


def _extract_template_span(seq: str, start_1: int, end_1: int, is_circular: bool) -> Tuple[str, int, bool]:
    """Return (subsequence, length, spans_origin) for 1-based inclusive span."""
    n = len(seq)
    if start_1 <= end_1:
        sub = seq[start_1 - 1 : end_1]
        return sub, len(sub), False
    if not is_circular:
        return "", 0, False
    sub = seq[start_1 - 1 :] + seq[:end_1]
    return sub, len(sub), True


def _map_features_to_amplicon(
    features: List[Feature],
    template_len: int,
    core_start: int,
    core_len: int,
    tail_fwd_len: int,
) -> List[Dict[str, Any]]:
    """
    Preserve parent plasmid annotations that overlap the PCR amplicon core,
    shifting their 1-based coordinates to the new linear amplicon.
    """
    preserved: List[Dict[str, Any]] = []

    def _to_offset(pos: int) -> int:
        # Distance clockwise from core_start (0-based)
        return (pos - core_start) % template_len

    for feat in features:
        f_start = feat.start
        f_end = feat.end

        # Expand feature segments if origin-spanning
        if f_start <= f_end:
            f_len = f_end - f_start + 1
        else:
            f_len = (template_len - f_start + 1) + f_end

        rel_start = _to_offset(f_start)
        rel_end = rel_start + f_len - 1

        # Case 1: starts before amplicon and extends into amplicon
        if rel_start < core_len:
            ov_start = max(0, rel_start)
            ov_end = min(core_len - 1, rel_end)
            if ov_end >= ov_start:
                preserved.append({
                    "id": f"amp_{feat.id}",
                    "name": feat.name,
                    "feature_type": feat.feature_type,
                    "start": tail_fwd_len + ov_start + 1,
                    "end": tail_fwd_len + ov_end + 1,
                    "strand": feat.strand,
                    "color": feat.color,
                    "qualifiers": feat.qualifiers or {},
                    "notes": feat.notes,
                })
        else:
            # Case 2: feature started before core_start and wraps past it into the amplicon
            wrapped_end = rel_end - template_len
            if wrapped_end >= 0:
                ov_end = min(core_len - 1, wrapped_end)
                preserved.append({
                    "id": f"amp_{feat.id}",
                    "name": feat.name,
                    "feature_type": feat.feature_type,
                    "start": tail_fwd_len + 1,
                    "end": tail_fwd_len + ov_end + 1,
                    "strand": feat.strand,
                    "color": feat.color,
                    "qualifiers": feat.qualifiers or {},
                    "notes": feat.notes,
                })

    preserved.sort(key=lambda f: f["start"])
    return preserved


def simulate_pcr(
    template_sequence: str,
    forward_primer: str,
    reverse_primer: str,
    topology: str = "circular",
    forward_name: str = "Forward",
    reverse_name: str = "Reverse",
    features: Optional[List[Feature]] = None,
    min_anneal_len: int = 15,
    max_mismatches: int = 0,
    max_product_size: int = 15000,
    ladder_type: str = "1kb_plus",
    gel_percentage: float = 1.0,
    mv_conc: float = 50.0,
    dv_conc: float = 1.5,
    dntp_conc: float = 0.6,
    dna_conc: float = 50.0,
) -> Dict[str, Any]:
    """
    Validate primer binding and simulate PCR amplification on linear or circular DNA.
    Handles 5' cloning overhangs, circular origin-spanning amplicons, off-target detection,
    annotation preservation, and virtual agarose gel band generation.
    """
    tmpl = sanitize_dna(template_sequence)
    fwd_seq = sanitize_dna(forward_primer)
    rev_seq = sanitize_dna(reverse_primer)
    tmpl_len = len(tmpl)
    is_circular = topology.lower() == "circular"

    if tmpl_len == 0:
        raise ValueError("Template sequence cannot be empty.")
    if not fwd_seq or not rev_seq:
        raise ValueError("Both forward and reverse primer sequences are required.")

    salt = _resolve_salt(mv_conc, dv_conc, dntp_conc, dna_conc)
    pair_analysis = check_primer_pair(
        fwd_seq, rev_seq, forward_name=forward_name, reverse_name=reverse_name, **salt
    )

    fwd_sites = find_primer_binding_sites(
        tmpl, fwd_seq, topology=topology, primer_name=forward_name,
        min_anneal_len=min_anneal_len, max_mismatches=max_mismatches, **salt
    )
    rev_sites = find_primer_binding_sites(
        tmpl, rev_seq, topology=topology, primer_name=reverse_name,
        min_anneal_len=min_anneal_len, max_mismatches=max_mismatches, **salt
    )

    validation_errors: List[str] = []
    if not fwd_sites:
        validation_errors.append(
            f"Forward primer '{forward_name}' does not bind the template (min {min_anneal_len} bp 3' match)."
        )
    if not rev_sites:
        validation_errors.append(
            f"Reverse primer '{reverse_name}' does not bind the template (min {min_anneal_len} bp 3' match)."
        )

    # Productive primer orientation:
    # sense primer (+1) at 5' upstream position, antisense primer (-1) at 3' downstream position
    # Also allow swapped input roles (where user pasted reverse as forward) and flag clearly.
    products: List[Dict[str, Any]] = []
    all_fwd_plus = [s for s in fwd_sites if s["strand"] == 1]
    all_rev_minus = [s for s in rev_sites if s["strand"] == -1]

    candidate_pairs: List[Tuple[Dict[str, Any], Dict[str, Any], str]] = []
    for fs in all_fwd_plus:
        for rs in all_rev_minus:
            candidate_pairs.append((fs, rs, "standard"))

    # Also detect self-priming products (e.g., same primer binding opposite strands)
    if not candidate_pairs:
        all_fwd_minus = [s for s in fwd_sites if s["strand"] == -1]
        all_rev_plus = [s for s in rev_sites if s["strand"] == 1]
        if all_rev_plus and all_fwd_minus:
            validation_errors.append(
                "Primers are oriented in reverse (Forward binds '-' strand, Reverse binds '+' strand). Try swapping them."
            )
        elif fwd_sites and rev_sites:
            validation_errors.append(
                "Both primers bind the same strand; opposite-strand orientation is required for exponential PCR."
            )

    seen_amplicons = set()
    for fs, rs, mode in candidate_pairs:
        core_start = fs["start"]
        core_end = rs["end"]

        if not is_circular and core_start > core_end:
            continue

        core_seq, core_len, spans_origin = _extract_template_span(tmpl, core_start, core_end, is_circular)
        if core_len == 0 or core_len > max_product_size:
            continue

        key = (core_start, core_end, fs["tail_5prime"], rs["tail_5prime"])
        if key in seen_amplicons:
            continue
        seen_amplicons.add(key)

        tail_fwd = fs["tail_5prime"]
        tail_rev_rc = reverse_complement(rs["tail_5prime"]) if rs["tail_5prime"] else ""
        amplicon_seq = tail_fwd + core_seq + tail_rev_rc
        amp_len = len(amplicon_seq)

        try:
            mw = round(float(molecular_weight(Seq(amplicon_seq), seq_type="DNA", double_stranded=True)), 1)
        except Exception:
            mw = round((amp_len * 607.4) + 157.9, 1)

        preserved_features = _map_features_to_amplicon(
            features or [], tmpl_len, core_start, core_len, len(tail_fwd)
        )

        # Add forward & reverse primer_bind annotations to the amplicon itself
        preserved_features.append({
            "id": f"amp_fwd_{uuid.uuid4().hex[:6]}",
            "name": fs["name"],
            "feature_type": "primer_bind",
            "start": 1,
            "end": len(fs["full_sequence"]),
            "strand": 1,
            "color": "#eab308",
            "qualifiers": {"note": [f"Forward primer (Tm: {fs['anneal_tm_c']} °C)"]},
            "notes": f"Forward primer (Tm: {fs['anneal_tm_c']} °C)",
        })
        preserved_features.append({
            "id": f"amp_rev_{uuid.uuid4().hex[:6]}",
            "name": rs["name"],
            "feature_type": "primer_bind",
            "start": amp_len - len(rs["full_sequence"]) + 1,
            "end": amp_len,
            "strand": -1,
            "color": "#eab308",
            "qualifiers": {"note": [f"Reverse primer (Tm: {rs['anneal_tm_c']} °C)"]},
            "notes": f"Reverse primer (Tm: {rs['anneal_tm_c']} °C)",
        })
        preserved_features.sort(key=lambda f: f["start"])

        products.append({
            "index": len(products) + 1,
            "length": amp_len,
            "core_length": core_len,
            "template_start": core_start,
            "template_end": core_end,
            "spans_origin": spans_origin,
            "forward_tail_5prime": tail_fwd,
            "reverse_tail_5prime": rs["tail_5prime"],
            "forward_binding": fs,
            "reverse_binding": rs,
            "sequence": amplicon_seq,
            "gc_percent": _gc_percent(amplicon_seq),
            "molecular_weight_da": mw,
            "preserved_features": preserved_features,
        })

    # Sort shortest-to-longest (dominant PCR product usually smallest efficient product)
    products.sort(key=lambda p: p["length"])
    for idx, p in enumerate(products, start=1):
        p["index"] = idx

    if not products and not validation_errors:
        validation_errors.append(
            f"No productive amplicon ≤ {max_product_size} bp found between '{forward_name}' and '{reverse_name}'."
        )

    is_specific = len(products) == 1
    specificity_note = (
        "Specific single amplicon predicted."
        if is_specific
        else (
            f"Non-specific amplification: {len(products)} products predicted."
            if len(products) > 1
            else "No valid PCR product."
        )
    )

    gel_fragments = [
        {
            "index": p["index"],
            "length": p["length"],
            "start": p["template_start"],
            "end": p["template_end"],
            "left_enzyme": forward_name,
            "right_enzyme": reverse_name,
        }
        for p in products
    ]
    gel_migration = calculate_gel_migration(
        fragments=gel_fragments,
        uncut_length=tmpl_len,
        ladder_type=ladder_type,
        gel_percentage=gel_percentage,
    )

    return {
        "valid": len(products) > 0,
        "is_specific": is_specific,
        "specificity_note": specificity_note,
        "validation_errors": validation_errors,
        "pair_analysis": pair_analysis,
        "binding_sites": fwd_sites + rev_sites,
        "forward_binding_count": len(fwd_sites),
        "reverse_binding_count": len(rev_sites),
        "product_count": len(products),
        "products": products,
        "gel_migration": gel_migration,
    }
