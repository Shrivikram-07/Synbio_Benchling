import re
import uuid
from typing import List, Dict, Any, Optional, Tuple
from Bio.Seq import Seq
from Bio.SeqFeature import SeqFeature, SimpleLocation, CompoundLocation
from Bio.SeqUtils import molecular_weight
import Bio.Restriction as R
from pydna.dseqrecord import Dseqrecord
import pydna.assembly2 as a2

from app.models.sequence import Feature
from app.services.sequence_service import SequenceService


def _sanitize_dna(seq: str) -> str:
    if not seq:
        return ""
    return re.sub(r"[^A-Za-z]", "", seq).upper()


def _gc_percent(seq: str) -> float:
    if not seq:
        return 0.0
    return round(((seq.count("G") + seq.count("C")) / len(seq)) * 100.0, 2)


def _ds_mw(seq: str, circular: bool) -> float:
    try:
        return round(
            float(
                molecular_weight(
                    Seq(seq),
                    seq_type="DNA",
                    double_stranded=True,
                    circular=circular,
                )
            ),
            1,
        )
    except Exception:
        return round((len(seq) * 607.4) + 157.9, 1)


def _reverse_complement(seq: str) -> str:
    return str(Seq(_sanitize_dna(seq)).reverse_complement())


def _resolve_enzymes(enzyme_names: List[str]) -> List[Any]:
    resolved = []
    invalid = []
    for name in enzyme_names:
        clean = name.strip()
        enz = getattr(R, clean, None)
        if enz is None:
            invalid.append(clean)
        else:
            resolved.append(enz)
    if invalid:
        raise ValueError(f"Unknown restriction enzyme(s): {', '.join(invalid)}")
    return resolved


def _feature_to_seqfeature(feat: Feature, seq_len: int) -> Optional[SeqFeature]:
    """Convert 1-based inclusive Feature to 0-based Biopython SeqFeature."""
    if seq_len <= 0:
        return None
    s = max(1, min(seq_len, int(feat.start)))
    e = max(1, min(seq_len, int(feat.end)))
    strand = 1 if feat.strand >= 0 else -1

    if s <= e:
        loc = SimpleLocation(s - 1, e, strand=strand)
    else:
        # Origin-spanning circular feature
        if strand == 1:
            loc = CompoundLocation([SimpleLocation(s - 1, seq_len, strand=1), SimpleLocation(0, e, strand=1)])
        else:
            loc = CompoundLocation([SimpleLocation(0, e, strand=-1), SimpleLocation(s - 1, seq_len, strand=-1)])

    quals: Dict[str, List[str]] = {}
    if feat.qualifiers:
        for k, v in feat.qualifiers.items():
            quals[k] = [str(x) for x in v] if isinstance(v, list) else [str(v)]
    quals.setdefault("label", [feat.name])
    if feat.color:
        quals["ApEinfo_fcolor"] = [feat.color]
    if feat.notes and "note" not in quals:
        quals["note"] = [feat.notes]

    return SeqFeature(location=loc, type=feat.feature_type or "misc_feature", qualifiers=quals)


def _seqfeature_to_feature(sf: SeqFeature, seq_len: int, prefix: str = "asm") -> Optional[Feature]:
    """Convert Biopython SeqFeature (0-based) back to 1-based inclusive Feature."""
    if sf.type == "source":
        return None
    quals = {k: [str(x) for x in v] for k, v in (sf.qualifiers or {}).items()}
    name = (
        quals.get("label", [None])[0]
        or quals.get("gene", [None])[0]
        or quals.get("product", [None])[0]
        or sf.type
    )
    color = quals.get("ApEinfo_fcolor", [None])[0]
    notes = quals.get("note", [None])[0]

    loc = sf.location
    if isinstance(loc, CompoundLocation) and len(loc.parts) >= 2:
        # Reconstruct wrapped 1-based circular span when parts meet origin
        p0, p1 = loc.parts[0], loc.parts[-1]
        if int(p0.end) == seq_len and int(p1.start) == 0:
            start_1 = int(p0.start) + 1
            end_1 = int(p1.end)
        elif int(p0.start) == 0 and int(p1.end) == seq_len:
            start_1 = int(p1.start) + 1
            end_1 = int(p0.end)
        else:
            start_1 = int(min(int(p.start) for p in loc.parts)) + 1
            end_1 = int(max(int(p.end) for p in loc.parts))
        strand = int(p0.strand or 1)
    else:
        start_1 = int(loc.start) + 1
        end_1 = int(loc.end)
        strand = int(loc.strand or 1)

    if start_1 < 1 or end_1 < 1:
        return None

    return Feature(
        id=f"{prefix}_{uuid.uuid4().hex[:8]}",
        name=str(name),
        feature_type=str(sf.type or "misc_feature"),
        start=start_1,
        end=end_1,
        strand=1 if strand >= 0 else -1,
        color=color,
        qualifiers=quals,
        notes=notes,
    )


def _fragment_dict_to_dseqrecord(frag: Dict[str, Any]) -> Dseqrecord:
    """Build a pydna Dseqrecord with preserved annotations from a fragment dict."""
    seq_str = _sanitize_dna(frag.get("sequence", ""))
    if not seq_str:
        raise ValueError(f"Fragment '{frag.get('name', 'Fragment')}' has an empty sequence.")
    is_circular = str(frag.get("topology", "linear")).lower() == "circular"
    name = str(frag.get("name", "Fragment"))[:64]

    rec = Dseqrecord(seq_str, circular=is_circular, name=name)
    for f_raw in frag.get("features") or []:
        if isinstance(f_raw, Feature):
            feat = f_raw
        elif isinstance(f_raw, dict):
            d = dict(f_raw)
            d["id"] = d.get("id") or f"f_{uuid.uuid4().hex[:6]}"
            feat = Feature(**d)
        else:
            d = f_raw.model_dump() if hasattr(f_raw, "model_dump") else f_raw.dict()
            d["id"] = d.get("id") or f"f_{uuid.uuid4().hex[:6]}"
            feat = Feature(**d)
        sf = _feature_to_seqfeature(feat, len(seq_str))
        if sf is not None:
            rec.features.append(sf)
    return rec


def _dseqrecord_to_product_dict(
    rec: Dseqrecord,
    index: int,
    method: str,
    parent_names: List[str],
    junctions: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    seq_str = str(rec.seq).upper()
    is_circular = bool(rec.circular)
    features: List[Dict[str, Any]] = []
    for sf in rec.features:
        f = _seqfeature_to_feature(sf, len(seq_str), prefix="asm")
        if f is not None:
            features.append(f.model_dump() if hasattr(f, "model_dump") else f.dict())
    features.sort(key=lambda x: x["start"])

    # Also detect if the product contains any unique origin marker
    return {
        "index": index,
        "name": f"{'_'.join(n[:14] for n in parent_names[:2])}_{method}_{len(seq_str)}bp",
        "method": method,
        "topology": "circular" if is_circular else "linear",
        "length": len(seq_str),
        "sequence": seq_str,
        "gc_percent": _gc_percent(seq_str),
        "molecular_weight_da": _ds_mw(seq_str, is_circular),
        "feature_count": len(features),
        "features": features,
        "junctions": junctions or [],
        "parent_names": parent_names,
    }


def _deduplicate_products(products: List[Dseqrecord]) -> List[Dseqrecord]:
    """Deduplicate circular/linear Dseqrecords by sequence (accounting for circular rotations)."""
    unique: List[Dseqrecord] = []
    seen = set()
    for p in products:
        seq = str(p.seq).upper()
        circ = bool(p.circular)
        if circ and seq:
            # Canonical circular representation: lexicographically smallest rotation (both strands)
            rc = _reverse_complement(seq)
            canon = min(
                min(seq[i:] + seq[:i] for i in range(0, len(seq), max(1, len(seq) // 64))) if len(seq) > 512 else min(seq[i:] + seq[:i] for i in range(len(seq))),
                min(rc[i:] + rc[:i] for i in range(0, len(rc), max(1, len(rc) // 64))) if len(rc) > 512 else min(rc[i:] + rc[:i] for i in range(len(rc))),
            )
            key = (True, len(seq), canon[:120], hash(canon))
        else:
            key = (False, len(seq), seq, "")
        if key not in seen:
            seen.add(key)
            unique.append(p)
    return unique


def _check_ends_compatible(end_a: Tuple[str, str], end_b: Tuple[str, str], allow_blunt: bool) -> bool:
    """Check if two pydna (type, overhang_seq) ends can ligate."""
    t_a, s_a = str(end_a[0]), str(end_a[1]).upper()
    t_b, s_b = str(end_b[0]), str(end_b[1]).upper()
    if t_a == "blunt" and t_b == "blunt":
        return allow_blunt
    if t_a == t_b and t_a in ("5'", "3'"):
        return s_a == _reverse_complement(s_b)
    return False


def _detect_terminal_overlap(seq_a: str, seq_b: str, min_overlap: int = 15, max_overlap: int = 200) -> int:
    """Find longest exact suffix of seq_a matching prefix of seq_b."""
    limit = min(len(seq_a), len(seq_b), max_overlap)
    for k in range(limit, min_overlap - 1, -1):
        if seq_a[-k:] == seq_b[:k]:
            return k
    return 0


def validate_fragments(
    fragments: List[Dict[str, Any]],
    method: str = "restriction",
    enzymes: Optional[List[str]] = None,
    min_overlap: int = 20,
    allow_blunt: bool = False,
) -> Dict[str, Any]:
    """Validate fragment compatibility before performing cloning or assembly."""
    if len(fragments) < 2:
        return {
            "compatible": False,
            "method": method,
            "warnings": ["At least 2 DNA fragments are required for assembly."],
            "errors": ["Need at least 2 fragments."],
            "fragment_summaries": [],
            "junctions": [],
        }

    warnings: List[str] = []
    errors: List[str] = []
    summaries: List[Dict[str, Any]] = []
    junctions: List[Dict[str, Any]] = []

    recs = [_fragment_dict_to_dseqrecord(f) for f in fragments]
    for f, rec in zip(fragments, recs):
        summaries.append({
            "name": rec.name,
            "length": len(rec),
            "topology": "circular" if rec.circular else "linear",
            "feature_count": len(rec.features),
        })

    if method == "gibson":
        # Check cyclic terminal overlaps between consecutive fragments (A->B, B->C, ..., Z->A)
        for i in range(len(recs)):
            a = recs[i]
            b = recs[(i + 1) % len(recs)]
            if a.circular:
                warnings.append(f"Fragment '{a.name}' is circular; linearize it first for Gibson Assembly.")
            seq_a = str(a.seq).upper()
            seq_b = str(b.seq).upper()
            ov = _detect_terminal_overlap(seq_a, seq_b, min_overlap=min_overlap)
            ov_rc = _detect_terminal_overlap(seq_a, _reverse_complement(seq_b), min_overlap=min_overlap)
            best_ov = max(ov, ov_rc)
            if best_ov == 0:
                errors.append(
                    f"No ≥{min_overlap} bp terminal homology found between '{a.name}' (3') and '{b.name}' (5')."
                )
            else:
                junctions.append({
                    "left_fragment": a.name,
                    "right_fragment": b.name,
                    "type": "gibson_overlap",
                    "overlap_length": best_ov,
                    "overlap_seq": seq_a[-best_ov:],
                    "orientation": "forward" if ov >= ov_rc else "reverse",
                })
                if best_ov < 20:
                    warnings.append(
                        f"Short overlap ({best_ov} bp) between '{a.name}' and '{b.name}'; 20–40 bp recommended."
                    )

    elif method == "golden_gate":
        enz_list = _resolve_enzymes(enzymes or ["BsaI"])
        for rec in recs:
            seq_obj = Seq(str(rec.seq).upper())
            site_counts = {}
            for enz in enz_list:
                cuts = enz.search(seq_obj, linear=(not rec.circular))
                site_counts[str(enz)] = len(cuts)
                if len(cuts) == 0:
                    warnings.append(f"Fragment '{rec.name}' has no {enz} recognition sites.")
                elif len(cuts) > 2:
                    warnings.append(
                        f"Fragment '{rec.name}' has {len(cuts)} internal/flanking {enz} sites (may fragment part)."
                    )
            summaries[-1]  # keep aligned
        # Check palindromic / duplicate overhangs among excised fragments
        overhangs: List[str] = []
        for rec in recs:
            parts = rec.cut(*enz_list) if any(e.search(Seq(str(rec.seq).upper()), linear=(not rec.circular)) for e in enz_list) else []
            for p in parts:
                fe_t, fe_s = p.seq.five_prime_end()
                te_t, te_s = p.seq.three_prime_end()
                for ov_t, ov_s in ((fe_t, fe_s), (te_t, te_s)):
                    ov_up = str(ov_s).upper()
                    if ov_up and ov_t != "blunt":
                        if ov_up == _reverse_complement(ov_up):
                            warnings.append(f"Palindromic overhang '{ov_up}' detected (risk of self-ligation/inversion).")
                        overhangs.append(ov_up)
        # Keep only overhangs that look balanced
        unique_ov = sorted(set(overhangs))
        if unique_ov:
            junctions.append({
                "left_fragment": "All Parts",
                "right_fragment": "Overhang Set",
                "type": "golden_gate_overhangs",
                "overlap_length": len(unique_ov[0]),
                "overlap_seq": ", ".join(unique_ov[:12]),
            })

    elif method == "restriction":
        enz_list = _resolve_enzymes(enzymes or [])
        if not enz_list:
            errors.append("Select at least one restriction enzyme for restriction cloning.")
        else:
            for rec in recs:
                seq_obj = Seq(str(rec.seq).upper())
                total_cuts = sum(len(e.search(seq_obj, linear=(not rec.circular))) for e in enz_list)
                if total_cuts == 0:
                    errors.append(f"Selected enzyme(s) do not cut '{rec.name}'.")
            if len(enz_list) == 1:
                warnings.append(
                    f"Single-enzyme cloning ({enz_list[0]}) is non-directional; expect both sense and antisense insertions."
                )

    elif method == "ligation":
        if any(r.circular for r in recs):
            errors.append("All fragments must be linear for direct ligation simulation.")
        else:
            if allow_blunt:
                warnings.append("Blunt-end ligation enabled; non-directional products may form.")

    return {
        "compatible": len(errors) == 0,
        "method": method,
        "warnings": warnings,
        "errors": errors,
        "fragment_summaries": summaries,
        "junctions": junctions,
    }


def simulate_fragment_insertion(
    vector: Dict[str, Any],
    insert: Dict[str, Any],
    position: int,
    replace_end: Optional[int] = None,
    reverse_complement_insert: bool = False,
) -> Dict[str, Any]:
    """
    Insert a DNA fragment directly into a vector at a 1-based coordinate
    (optionally replacing [position..replace_end]).
    Preserves and shifts all vector and insert annotations.
    """
    vec_seq = _sanitize_dna(vector.get("sequence", ""))
    ins_seq = _sanitize_dna(insert.get("sequence", ""))
    if not vec_seq or not ins_seq:
        raise ValueError("Both vector and insert sequences must be non-empty.")

    vec_len = len(vec_seq)
    is_circular = str(vector.get("topology", "circular")).lower() == "circular"
    vec_feats = [f if isinstance(f, Feature) else Feature(**f) for f in (vector.get("features") or [])]
    ins_feats = [f if isinstance(f, Feature) else Feature(**f) for f in (insert.get("features") or [])]

    if reverse_complement_insert:
        ins_seq = _reverse_complement(ins_seq)
        ins_len_rc = len(ins_seq)
        flipped: List[Feature] = []
        for f in ins_feats:
            flipped.append(
                Feature(
                    id=f.id,
                    name=f.name,
                    feature_type=f.feature_type,
                    start=ins_len_rc - f.end + 1,
                    end=ins_len_rc - f.start + 1,
                    strand=-1 if f.strand >= 0 else 1,
                    color=f.color,
                    qualifiers=f.qualifiers or {},
                    notes=f.notes,
                )
            )
        ins_feats = flipped

    pos_0 = max(0, min(vec_len, int(position)))

    if replace_end is not None and int(replace_end) >= max(1, pos_0):
        # Replace [position .. replace_end] (1-based inclusive)
        rep_start = max(1, min(vec_len, int(position)))
        rep_end = max(rep_start, min(vec_len, int(replace_end)))
        working_seq, working_feats = SequenceService.delete_sequence(
            vec_seq, vec_feats, rep_start, rep_end, is_circular=is_circular
        )
        insert_pos_0 = rep_start - 1
    else:
        working_seq, working_feats = vec_seq, vec_feats
        insert_pos_0 = pos_0

    new_seq, shifted_vec_feats = SequenceService.insert_sequence(
        working_seq, working_feats, insert_pos_0, ins_seq, is_circular=is_circular
    )

    # Shift insert annotations by insert_pos_0
    merged_feats: List[Dict[str, Any]] = []
    for f in shifted_vec_feats:
        merged_feats.append(f.model_dump() if hasattr(f, "model_dump") else f.dict())

    for f in ins_feats:
        merged_feats.append({
            "id": f"ins_{uuid.uuid4().hex[:8]}",
            "name": f.name,
            "feature_type": f.feature_type,
            "start": insert_pos_0 + f.start,
            "end": insert_pos_0 + f.end,
            "strand": f.strand,
            "color": f.color,
            "qualifiers": f.qualifiers or {},
            "notes": f.notes,
        })

    merged_feats.sort(key=lambda x: x["start"])
    parent_names = [str(vector.get("name", "Vector")), str(insert.get("name", "Insert"))]

    junctions = [
        {
            "left_fragment": parent_names[0],
            "right_fragment": parent_names[1],
            "type": "insertion_5prime",
            "position": insert_pos_0 + 1,
            "overlap_length": 0,
            "overlap_seq": "",
        },
        {
            "left_fragment": parent_names[1],
            "right_fragment": parent_names[0],
            "type": "insertion_3prime",
            "position": insert_pos_0 + len(ins_seq),
            "overlap_length": 0,
            "overlap_seq": "",
        },
    ]

    product = {
        "index": 1,
        "name": f"{parent_names[0]}_{parent_names[1]}",
        "method": "Fragment Insertion",
        "topology": "circular" if is_circular else "linear",
        "length": len(new_seq),
        "sequence": new_seq,
        "gc_percent": _gc_percent(new_seq),
        "molecular_weight_da": _ds_mw(new_seq, is_circular),
        "feature_count": len(merged_feats),
        "features": merged_feats,
        "junctions": junctions,
        "parent_names": parent_names,
    }

    return {
        "valid": True,
        "method": "Fragment Insertion",
        "product_count": 1,
        "products": [product],
        "warnings": [],
        "errors": [],
        "validation": {
            "compatible": True,
            "method": "insert",
            "warnings": [],
            "errors": [],
            "junctions": junctions,
        },
    }


def simulate_ligation(
    fragments: List[Dict[str, Any]],
    allow_blunt: bool = True,
    allow_partial_overlap: bool = False,
    circular_only: bool = True,
) -> Dict[str, Any]:
    """Simulate ligation of 2+ linear DNA fragments via pydna.assembly2."""
    validation = validate_fragments(
        fragments, method="ligation", allow_blunt=allow_blunt
    )
    if not validation["compatible"]:
        return {
            "valid": False,
            "method": "Ligation",
            "product_count": 0,
            "products": [],
            "warnings": validation["warnings"],
            "errors": validation["errors"],
            "validation": validation,
        }

    recs = [_fragment_dict_to_dseqrecord(f) for f in fragments]
    parent_names = [r.name for r in recs]

    raw_products = a2.ligation_assembly(
        recs,
        allow_blunt=allow_blunt,
        allow_partial_overlap=allow_partial_overlap,
        circular_only=circular_only,
    )
    unique = _deduplicate_products(raw_products)
    unique.sort(key=lambda r: len(r), reverse=True)
    # Cap returned products to avoid overwhelming UI on blunt multi-way ligations
    unique = unique[:10]

    products = [
        _dseqrecord_to_product_dict(p, idx + 1, "Ligation", parent_names)
        for idx, p in enumerate(unique)
    ]

    errors = [] if products else ["No compatible ligation product found (check overhang complementarity or enable blunt ligation)."]
    return {
        "valid": len(products) > 0,
        "method": "Ligation",
        "product_count": len(products),
        "products": products,
        "warnings": validation["warnings"],
        "errors": errors,
        "validation": validation,
    }


def simulate_restriction_cloning(
    fragments: List[Dict[str, Any]],
    enzymes: List[str],
    allow_blunt: bool = True,
    circular_only: bool = True,
) -> Dict[str, Any]:
    """
    Simulate restriction enzyme digestion + ligation cloning using pydna.assembly2.
    Preserves annotations from backbone and insert fragments natively.
    """
    validation = validate_fragments(
        fragments, method="restriction", enzymes=enzymes, allow_blunt=allow_blunt
    )
    if not validation["compatible"]:
        return {
            "valid": False,
            "method": "Restriction Cloning",
            "product_count": 0,
            "products": [],
            "warnings": validation["warnings"],
            "errors": validation["errors"],
            "validation": validation,
        }

    enz_list = _resolve_enzymes(enzymes)
    recs = [_fragment_dict_to_dseqrecord(f) for f in fragments]
    parent_names = [r.name for r in recs]

    raw_products = a2.restriction_ligation_assembly(
        recs,
        enz_list,
        allow_blunt=allow_blunt,
        circular_only=circular_only,
    )
    unique = _deduplicate_products(raw_products)

    # Filter out exact self-recircularized single-parent vector when user gave >=2 fragments
    parent_lens = {len(r) for r in recs}
    recombinants = [p for p in unique if len(p) not in parent_lens]
    ranked = recombinants if recombinants else unique
    # Largest circular recombinant (vector backbone + insert) first
    ranked.sort(key=lambda r: (bool(r.circular), len(r)), reverse=True)
    ranked = ranked[:12]

    junctions = [
        {
            "left_fragment": parent_names[0],
            "right_fragment": parent_names[1] if len(parent_names) > 1 else parent_names[0],
            "type": "restriction_ligation",
            "overlap_length": 0,
            "overlap_seq": ", ".join(str(e) for e in enz_list),
        }
    ]

    products = [
        _dseqrecord_to_product_dict(p, idx + 1, "Restriction Cloning", parent_names, junctions=junctions)
        for idx, p in enumerate(ranked)
    ]

    warnings = list(validation["warnings"])
    if not recombinants and unique:
        warnings.append("Only parental self-ligation products matched; verify insert overhangs match the vector.")

    errors = [] if products else ["No recombinant plasmid formed with the selected restriction enzyme(s)."]
    return {
        "valid": len(products) > 0,
        "method": "Restriction Cloning",
        "product_count": len(products),
        "products": products,
        "warnings": warnings,
        "errors": errors,
        "validation": validation,
    }


def simulate_gibson_assembly(
    fragments: List[Dict[str, Any]],
    min_overlap: int = 20,
    circular_only: bool = True,
) -> Dict[str, Any]:
    """
    Simulate isothermal Gibson Assembly via terminal homology overlaps using pydna.assembly2.
    """
    validation = validate_fragments(fragments, method="gibson", min_overlap=min_overlap)
    if not validation["compatible"]:
        return {
            "valid": False,
            "method": "Gibson Assembly",
            "product_count": 0,
            "products": [],
            "warnings": validation["warnings"],
            "errors": validation["errors"],
            "validation": validation,
        }

    recs = [_fragment_dict_to_dseqrecord(f) for f in fragments]
    parent_names = [r.name for r in recs]

    raw_products = a2.gibson_assembly(recs, limit=int(min_overlap), circular_only=circular_only)
    unique = _deduplicate_products(raw_products)

    # Sort to prefer full-length recombinant (sum of fragments minus overlaps)
    # Closest to total_len - sum(detected_overlaps) comes first
    total_raw_len = sum(len(r) for r in recs)
    expected_ov = sum(j.get("overlap_length", 0) for j in validation["junctions"])
    expected_len = total_raw_len - expected_ov if expected_ov > 0 else total_raw_len
    unique.sort(key=lambda p: (abs(len(p) - expected_len), -len(p)))
    unique = unique[:10]

    products = [
        _dseqrecord_to_product_dict(
            p,
            idx + 1,
            "Gibson Assembly",
            parent_names,
            junctions=validation["junctions"],
        )
        for idx, p in enumerate(unique)
    ]

    errors = [] if products else [f"No Gibson Assembly product found with ≥{min_overlap} bp terminal homology."]
    return {
        "valid": len(products) > 0,
        "method": "Gibson Assembly",
        "product_count": len(products),
        "products": products,
        "warnings": validation["warnings"],
        "errors": errors,
        "validation": validation,
    }


def simulate_golden_gate(
    fragments: List[Dict[str, Any]],
    enzymes: Optional[List[str]] = None,
    circular_only: bool = True,
) -> Dict[str, Any]:
    """
    Simulate Type IIS Golden Gate assembly (e.g., BsaI, BsmBI, BbsI, SapI) using pydna.assembly2.
    """
    enz_names = enzymes or ["BsaI"]
    validation = validate_fragments(
        fragments, method="golden_gate", enzymes=enz_names, allow_blunt=False
    )
    if not validation["compatible"]:
        return {
            "valid": False,
            "method": "Golden Gate",
            "product_count": 0,
            "products": [],
            "warnings": validation["warnings"],
            "errors": validation["errors"],
            "validation": validation,
        }

    enz_list = _resolve_enzymes(enz_names)
    recs = [_fragment_dict_to_dseqrecord(f) for f in fragments]
    parent_names = [r.name for r in recs]

    raw_products = a2.golden_gate_assembly(
        recs, enz_list, allow_blunt=False, circular_only=circular_only
    )
    unique = _deduplicate_products(raw_products)

    # Prefer scarless products (no remaining Type IIS recognition sites) and larger multi-part constructs
    def _remaining_sites(rec: Dseqrecord) -> int:
        seq_obj = Seq(str(rec.seq).upper())
        return sum(len(e.search(seq_obj, linear=(not rec.circular))) for e in enz_list)

    parent_lens = {len(r) for r in recs}
    recombinants = [p for p in unique if len(p) not in parent_lens]
    ranked = recombinants if recombinants else unique
    ranked.sort(key=lambda r: (_remaining_sites(r), -len(r)))
    ranked = ranked[:10]

    warnings = list(validation["warnings"])
    products: List[Dict[str, Any]] = []
    for idx, p in enumerate(ranked):
        rem = _remaining_sites(p)
        pd = _dseqrecord_to_product_dict(
            p, idx + 1, "Golden Gate", parent_names, junctions=validation["junctions"]
        )
        pd["remaining_type_iis_sites"] = rem
        if rem > 0 and idx == 0:
            warnings.append(
                f"Top assembly product still retains {rem} {', '.join(str(e) for e in enz_list)} recognition site(s)."
            )
        products.append(pd)

    errors = [] if products else [
        f"No compatible Golden Gate product found using {', '.join(str(e) for e in enz_list)}."
    ]
    return {
        "valid": len(products) > 0,
        "method": "Golden Gate",
        "product_count": len(products),
        "products": products,
        "warnings": warnings,
        "errors": errors,
        "validation": validation,
    }
