import re
import math
from typing import List, Dict, Any, Optional
from Bio.Seq import Seq
import Bio.Restriction as R

# Standard popular molecular biology enzymes (NEB / Thermo common cloning set)
POPULAR_ENZYMES = [
    "EcoRI", "BamHI", "HindIII", "NotI", "XhoI", "PstI", "SmaI", "EcoRV",
    "KpnI", "NdeI", "SpeI", "XbaI", "BglII", "ClaI", "SalI", "SacI",
    "ApaI", "DpnI", "BsaI", "BsmBI", "SapI", "PacI", "AscI", "FseI",
    "AgeI", "MluI", "NcoI", "PvuI", "PvuII", "SphI", "StuI", "XmaI"
]

POPULAR_ENZYME_SET = set(POPULAR_ENZYMES)
COMM_ONLY_NAMES = {str(e) for e in R.CommOnly}
_ENZYME_INFO_CACHE: Dict[str, Optional[Dict[str, Any]]] = {}
_CATALOG_CACHE: Dict[str, List[Dict[str, Any]]] = {}
_BATCH_CACHE: Dict[str, R.RestrictionBatch] = {}

def get_enzyme_info(name: str) -> Optional[Dict[str, Any]]:
    """Return cached structured metadata for a restriction enzyme by name."""
    if name in _ENZYME_INFO_CACHE:
        return _ENZYME_INFO_CACHE[name]
    try:
        enz = getattr(R, name, None)
        if enz is None:
            _ENZYME_INFO_CACHE[name] = None
            return None
        
        # Determine overhang type
        if enz.is_blunt():
            overhang_type = "blunt"
            overhang_size = 0
            overhang_seq = ""
        elif enz.is_5overhang():
            overhang_type = "5_prime"
            overhang_size = abs(enz.ovhg)
            overhang_seq = str(enz.ovhgseq) if hasattr(enz, "ovhgseq") and enz.ovhgseq else ""
        elif enz.is_3overhang():
            overhang_type = "3_prime"
            overhang_size = abs(enz.ovhg)
            overhang_seq = str(enz.ovhgseq) if hasattr(enz, "ovhgseq") and enz.ovhgseq else ""
        else:
            overhang_type = "blunt"
            overhang_size = 0
            overhang_seq = ""

        enz_name = str(enz)
        info = {
            "name": enz_name,
            "site": str(enz.site),
            "length": len(enz.site),
            "is_blunt": enz.is_blunt(),
            "overhang_type": overhang_type,
            "overhang_size": overhang_size,
            "overhang_seq": overhang_seq,
            "elucidate": enz.elucidate() if hasattr(enz, "elucidate") else str(enz.site),
            "is_commercial": enz_name in COMM_ONLY_NAMES,
            "is_popular": enz_name in POPULAR_ENZYME_SET
        }
        _ENZYME_INFO_CACHE[name] = info
        return info
    except Exception:
        _ENZYME_INFO_CACHE[name] = None
        return None

def get_all_enzymes_catalog(catalog_mode: str = "commercial") -> List[Dict[str, Any]]:
    """
    Retrieve cached catalog of available restriction enzymes.
    catalog_mode: 'popular' (32), 'commercial' (623), or 'all' (1,088 REBASE enzymes).
    """
    if catalog_mode in _CATALOG_CACHE:
        return _CATALOG_CACHE[catalog_mode]

    catalog = []
    if catalog_mode == "popular":
        source = POPULAR_ENZYMES
    elif catalog_mode == "all":
        source = R.AllEnzymes
    else:
        source = R.CommOnly
    
    for enz_item in source:
        name = str(enz_item)
        info = get_enzyme_info(name)
        if info:
            catalog.append(info)
            
    # Sort: popular first, then alphabetically
    catalog.sort(key=lambda e: (not e["is_popular"], e["name"]))
    _CATALOG_CACHE[catalog_mode] = catalog
    return catalog

def find_restriction_sites(
    sequence: str,
    topology: str = "circular",
    selected_enzymes: Optional[List[str]] = None,
    catalog_scope: str = "commercial"
) -> Dict[str, Any]:
    """
    Search DNA sequence for restriction enzyme cut sites.
    Handles linear vs circular topology and provides cut frequencies across full REBASE.
    """
    seq_str = sequence.upper().strip()
    seq_len = len(seq_str)
    if seq_len == 0:
        return {"sites": [], "frequency": {}, "unique_cutters": [], "two_cutters": [], "non_cutters": []}

    is_linear = (topology.lower() == "linear")
    bio_seq = Seq(seq_str)

    # Use selected enzymes or cached full catalog batch
    if selected_enzymes and len(selected_enzymes) > 0:
        enz_names = [e for e in selected_enzymes if hasattr(R, e)]
        batch = R.RestrictionBatch(enz_names)
    else:
        if catalog_scope not in _BATCH_CACHE:
            if catalog_scope == "all":
                _BATCH_CACHE[catalog_scope] = R.RestrictionBatch(R.AllEnzymes)
            elif catalog_scope == "popular":
                _BATCH_CACHE[catalog_scope] = R.RestrictionBatch(POPULAR_ENZYMES)
            else:
                _BATCH_CACHE[catalog_scope] = R.RestrictionBatch(R.CommOnly)
        batch = _BATCH_CACHE[catalog_scope]

    search_results = batch.search(bio_seq, linear=is_linear)

    sites = []
    frequency = {}
    unique_cutters = []
    two_cutters = []
    non_cutters = []

    for enz, positions in search_results.items():
        enz_name = str(enz)
        count = len(positions)
        frequency[enz_name] = count

        if count == 0:
            non_cutters.append(enz_name)
        elif count == 1:
            unique_cutters.append(enz_name)
        elif count == 2:
            two_cutters.append(enz_name)

        enz_info = get_enzyme_info(enz_name)
        site_seq = enz_info["site"] if enz_info else str(enz.site)
        site_len = len(site_seq)

        for pos in positions:
            # pos is 1-based cleavage position
            # Find the recognition site bounding coordinates
            rec_start = max(1, pos - site_len + 1)
            rec_end = min(seq_len, pos + site_len)
            
            # Refine recognition start/end by exact regex/pattern match around cut position
            match_found = False
            # Check a localized window around pos
            search_window_start = max(0, pos - site_len * 2)
            search_window_end = min(seq_len, pos + site_len * 2)
            subseq = seq_str[search_window_start:search_window_end]
            
            # Convert IUPAC recognition site to regex
            iupac_map = {
                'A': 'A', 'C': 'C', 'G': 'G', 'T': 'T',
                'R': '[AG]', 'Y': '[CT]', 'S': '[GC]', 'W': '[AT]',
                'K': '[GT]', 'M': '[AC]', 'B': '[CGT]', 'D': '[AGT]',
                'H': '[ACT]', 'V': '[ACG]', 'N': '[ACGT]'
            }
            regex_pat = "".join(iupac_map.get(b, b) for b in site_seq)
            for m in re.finditer(regex_pat, subseq):
                m_start = search_window_start + m.start() + 1
                m_end = search_window_start + m.end()
                if m_start <= pos + 2 and m_end >= pos - 2:
                    rec_start = m_start
                    rec_end = m_end
                    match_found = True
                    break

            sites.append({
                "enzyme": enz_name,
                "position": pos,  # 1-based cleavage coordinate
                "recognition_start": rec_start,
                "recognition_end": rec_end,
                "site": site_seq,
                "is_blunt": enz_info["is_blunt"] if enz_info else True,
                "overhang_type": enz_info["overhang_type"] if enz_info else "blunt",
                "overhang_size": enz_info["overhang_size"] if enz_info else 0,
                "overhang_seq": enz_info["overhang_seq"] if enz_info else "",
                "elucidate": enz_info["elucidate"] if enz_info else site_seq,
            })

    # Sort sites by position
    sites.sort(key=lambda s: s["position"])

    return {
        "sites": sites,
        "frequency": frequency,
        "unique_cutters": sorted(unique_cutters),
        "two_cutters": sorted(two_cutters),
        "non_cutters": sorted(non_cutters)
    }

def simulate_digestion(
    sequence: str,
    topology: str,
    enzyme_names: List[str]
) -> Dict[str, Any]:
    """
    Simulate single, double, or multi-enzyme restriction digestion.
    Generates exact fragments with sticky/blunt end definitions,
    accurately handling circular origin-spanning fragments.
    """
    seq_str = sequence.upper().strip()
    seq_len = len(seq_str)
    is_circular = (topology.lower() == "circular")

    if seq_len == 0 or not enzyme_names:
        return {"fragments": [], "cut_count": 0, "cuts": []}

    valid_enzymes = [e for e in enzyme_names if hasattr(R, e)]
    if not valid_enzymes:
        return {"fragments": [], "cut_count": 0, "cuts": []}

    batch = R.RestrictionBatch(valid_enzymes)
    search_results = batch.search(Seq(seq_str), linear=(not is_circular))

    # Collect all cut points: (cut_pos, enzyme_name, enzyme_obj)
    all_cuts = []
    for enz, positions in search_results.items():
        for pos in positions:
            all_cuts.append((pos, str(enz), enz))

    # Sort cuts by coordinate
    all_cuts.sort(key=lambda c: c[0])
    total_cuts = len(all_cuts)

    fragments = []

    if total_cuts == 0:
        # Uncut plasmid / linear DNA
        fragments.append({
            "index": 1,
            "length": seq_len,
            "start": 1,
            "end": seq_len,
            "spans_origin": False,
            "left_enzyme": "None (Uncut)",
            "left_end_type": "circular" if is_circular else "blunt",
            "left_overhang": "",
            "right_enzyme": "None (Uncut)",
            "right_end_type": "circular" if is_circular else "blunt",
            "right_overhang": "",
            "sequence": seq_str,
            "gc_percent": round((seq_str.count("G") + seq_str.count("C")) / seq_len * 100, 2),
            "molecular_weight_da": round((seq_len * 607.4) + 157.9, 1)
        })
        return {
            "fragments": fragments,
            "cut_count": 0,
            "cuts": []
        }

    if is_circular:
        if total_cuts == 1:
            # Single cut linearizes the circular DNA into 1 fragment of full length
            cut_pos, enz_name, enz_obj = all_cuts[0]
            enz_info = get_enzyme_info(enz_name)
            
            # The linearized sequence starts at cut_pos and goes all the way around
            linearized_seq = seq_str[cut_pos:] + seq_str[:cut_pos]
            
            fragments.append({
                "index": 1,
                "length": seq_len,
                "start": cut_pos + 1 if cut_pos < seq_len else 1,
                "end": cut_pos,
                "spans_origin": True,
                "left_enzyme": enz_name,
                "left_end_type": enz_info["overhang_type"] if enz_info else "blunt",
                "left_overhang": enz_info["overhang_seq"] if enz_info else "",
                "right_enzyme": enz_name,
                "right_end_type": enz_info["overhang_type"] if enz_info else "blunt",
                "right_overhang": enz_info["overhang_seq"] if enz_info else "",
                "sequence": linearized_seq,
                "gc_percent": round((linearized_seq.count("G") + linearized_seq.count("C")) / seq_len * 100, 2),
                "molecular_weight_da": round((seq_len * 607.4) + 157.9, 1)
            })
        else:
            # 2 or more cuts in circular DNA -> generates exactly total_cuts fragments
            # Fragments between consecutive cuts:
            for i in range(total_cuts - 1):
                c1_pos, c1_enz, _ = all_cuts[i]
                c2_pos, c2_enz, _ = all_cuts[i + 1]
                
                frag_start = c1_pos + 1
                frag_end = c2_pos
                frag_len = frag_end - frag_start + 1
                frag_seq = seq_str[c1_pos:c2_pos]
                
                e1_info = get_enzyme_info(c1_enz)
                e2_info = get_enzyme_info(c2_enz)

                fragments.append({
                    "index": i + 1,
                    "length": frag_len,
                    "start": frag_start,
                    "end": frag_end,
                    "spans_origin": False,
                    "left_enzyme": c1_enz,
                    "left_end_type": e1_info["overhang_type"] if e1_info else "blunt",
                    "left_overhang": e1_info["overhang_seq"] if e1_info else "",
                    "right_enzyme": c2_enz,
                    "right_end_type": e2_info["overhang_type"] if e2_info else "blunt",
                    "right_overhang": e2_info["overhang_seq"] if e2_info else "",
                    "sequence": frag_seq,
                    "gc_percent": round((frag_seq.count("G") + frag_seq.count("C")) / max(1, frag_len) * 100, 2),
                    "molecular_weight_da": round((frag_len * 607.4) + 157.9, 1)
                })

            # Origin-spanning fragment (from last cut around to first cut)
            c_last_pos, c_last_enz, _ = all_cuts[-1]
            c_first_pos, c_first_enz, _ = all_cuts[0]

            frag_len = (seq_len - c_last_pos) + c_first_pos
            frag_seq = seq_str[c_last_pos:] + seq_str[:c_first_pos]
            e_last_info = get_enzyme_info(c_last_enz)
            e_first_info = get_enzyme_info(c_first_enz)

            fragments.append({
                "index": total_cuts,
                "length": frag_len,
                "start": c_last_pos + 1 if c_last_pos < seq_len else 1,
                "end": c_first_pos,
                "spans_origin": True,
                "left_enzyme": c_last_enz,
                "left_end_type": e_last_info["overhang_type"] if e_last_info else "blunt",
                "left_overhang": e_last_info["overhang_seq"] if e_last_info else "",
                "right_enzyme": c_first_enz,
                "right_end_type": e_first_info["overhang_type"] if e_first_info else "blunt",
                "right_overhang": e_first_info["overhang_seq"] if e_first_info else "",
                "sequence": frag_seq,
                "gc_percent": round((frag_seq.count("G") + frag_seq.count("C")) / max(1, frag_len) * 100, 2),
                "molecular_weight_da": round((frag_len * 607.4) + 157.9, 1)
            })

    else:
        # Linear DNA: N cuts produce N+1 fragments
        # 1. 5' end to first cut
        c1_pos, c1_enz, _ = all_cuts[0]
        frag_seq = seq_str[0:c1_pos]
        frag_len = len(frag_seq)
        e1_info = get_enzyme_info(c1_enz)

        fragments.append({
            "index": 1,
            "length": frag_len,
            "start": 1,
            "end": c1_pos,
            "spans_origin": False,
            "left_enzyme": "DNA 5' End",
            "left_end_type": "blunt",
            "left_overhang": "",
            "right_enzyme": c1_enz,
            "right_end_type": e1_info["overhang_type"] if e1_info else "blunt",
            "right_overhang": e1_info["overhang_seq"] if e1_info else "",
            "sequence": frag_seq,
            "gc_percent": round((frag_seq.count("G") + frag_seq.count("C")) / max(1, frag_len) * 100, 2),
            "molecular_weight_da": round((frag_len * 607.4) + 157.9, 1)
        })

        # Internal fragments between cuts
        for i in range(total_cuts - 1):
            ca_pos, ca_enz, _ = all_cuts[i]
            cb_pos, cb_enz, _ = all_cuts[i + 1]
            frag_seq = seq_str[ca_pos:cb_pos]
            frag_len = len(frag_seq)
            ea_info = get_enzyme_info(ca_enz)
            eb_info = get_enzyme_info(cb_enz)

            fragments.append({
                "index": i + 2,
                "length": frag_len,
                "start": ca_pos + 1,
                "end": cb_pos,
                "spans_origin": False,
                "left_enzyme": ca_enz,
                "left_end_type": ea_info["overhang_type"] if ea_info else "blunt",
                "left_overhang": ea_info["overhang_seq"] if ea_info else "",
                "right_enzyme": cb_enz,
                "right_end_type": eb_info["overhang_type"] if eb_info else "blunt",
                "right_overhang": eb_info["overhang_seq"] if eb_info else "",
                "sequence": frag_seq,
                "gc_percent": round((frag_seq.count("G") + frag_seq.count("C")) / max(1, frag_len) * 100, 2),
                "molecular_weight_da": round((frag_len * 607.4) + 157.9, 1)
            })

        # Last fragment from last cut to 3' end
        cl_pos, cl_enz, _ = all_cuts[-1]
        frag_seq = seq_str[cl_pos:]
        frag_len = len(frag_seq)
        el_info = get_enzyme_info(cl_enz)

        fragments.append({
            "index": total_cuts + 1,
            "length": frag_len,
            "start": cl_pos + 1,
            "end": seq_len,
            "spans_origin": False,
            "left_enzyme": cl_enz,
            "left_end_type": el_info["overhang_type"] if el_info else "blunt",
            "left_overhang": el_info["overhang_seq"] if el_info else "",
            "right_enzyme": "DNA 3' End",
            "right_end_type": "blunt",
            "right_overhang": "",
            "sequence": frag_seq,
            "gc_percent": round((frag_seq.count("G") + frag_seq.count("C")) / max(1, frag_len) * 100, 2),
            "molecular_weight_da": round((frag_len * 607.4) + 157.9, 1)
        })

    # Sort fragments by size descending (like on an agarose gel)
    fragments.sort(key=lambda f: f["length"], reverse=True)

    # Format cut list for response
    cut_summary = [
        {"position": pos, "enzyme": enz}
        for pos, enz, _ in all_cuts
    ]

    return {
        "fragments": fragments,
        "cut_count": total_cuts,
        "cuts": cut_summary
    }

# Standard Commercial DNA Ladders
DNA_LADDERS = {
    "1kb_plus": [
        {"bp": 10000, "is_reference": False},
        {"bp": 8000, "is_reference": False},
        {"bp": 6000, "is_reference": False},
        {"bp": 5000, "is_reference": False},
        {"bp": 4000, "is_reference": False},
        {"bp": 3000, "is_reference": True},  # brighter reference band
        {"bp": 2000, "is_reference": False},
        {"bp": 1500, "is_reference": False},
        {"bp": 1000, "is_reference": True},  # brighter reference band
        {"bp": 850, "is_reference": False},
        {"bp": 650, "is_reference": False},
        {"bp": 500, "is_reference": True},   # brighter reference band
        {"bp": 400, "is_reference": False},
        {"bp": 300, "is_reference": False},
        {"bp": 200, "is_reference": False},
        {"bp": 100, "is_reference": False},
    ],
    "100bp": [
        {"bp": 1517, "is_reference": False},
        {"bp": 1200, "is_reference": False},
        {"bp": 1000, "is_reference": True},
        {"bp": 900, "is_reference": False},
        {"bp": 800, "is_reference": False},
        {"bp": 700, "is_reference": False},
        {"bp": 600, "is_reference": False},
        {"bp": 500, "is_reference": True},
        {"bp": 400, "is_reference": False},
        {"bp": 300, "is_reference": False},
        {"bp": 200, "is_reference": False},
        {"bp": 100, "is_reference": False},
    ]
}

def calculate_gel_migration(
    fragments: List[Dict[str, Any]],
    uncut_length: int,
    ladder_type: str = "1kb_plus",
    gel_percentage: float = 1.0
) -> Dict[str, Any]:
    """
    Calculate virtual agarose gel migration coordinates.
    Mobility model: Migration distance is inversely proportional to log10(bp),
    adjusted for gel agarose concentration.
    Returns relative vertical coordinates (0% at top/well to 100% at gel bottom).
    """
    ladder_bands = DNA_LADDERS.get(ladder_type, DNA_LADDERS["1kb_plus"])
    
    # Calibration bounds for mobility:
    # Smallest detectable ~ 50 bp, largest ~ 20,000 bp
    min_bp = 50
    max_bp = 15000 if ladder_type == "1kb_plus" else 2000

    log_min = math.log10(min_bp)
    log_max = math.log10(max_bp)

    def bp_to_migration_y(bp: int) -> float:
        # Clamp
        clamped_bp = max(min_bp, min(max_bp, bp))
        # Logarithmic migration
        val = (math.log10(max_bp) - math.log10(clamped_bp)) / (log_max - log_min)
        # Apply gel percentage friction curve
        # Higher agarose % compresses larger bands near the top and resolves smaller bands
        factor = 1.0 + (gel_percentage - 1.0) * 0.35
        y_pos = (val ** factor) * 85.0 + 8.0  # 8% well offset, max 93%
        return round(y_pos, 2)

    # Process ladder lane
    ladder_lane = []
    for band in ladder_bands:
        ladder_lane.append({
            "bp": band["bp"],
            "y_percent": bp_to_migration_y(band["bp"]),
            "intensity": 1.0 if band["is_reference"] else 0.55,
            "label": f"{band['bp']} bp" if band["bp"] < 1000 else f"{band['bp']/1000:g} kb"
        })

    # Process uncut lane (supercoiled / circular migrates slightly faster or linearized)
    uncut_lane = [{
        "bp": uncut_length,
        "y_percent": bp_to_migration_y(uncut_length),
        "intensity": 0.95,
        "label": f"{uncut_length} bp (Uncut)"
    }]

    # Process digested fragment lane
    sample_lane = []
    max_len = max([f["length"] for f in fragments]) if fragments else 1
    for f in fragments:
        # Fluorescence intensity is proportional to fragment mass (length in bp)
        rel_intensity = max(0.35, min(1.0, f["length"] / max_len))
        sample_lane.append({
            "bp": f["length"],
            "y_percent": bp_to_migration_y(f["length"]),
            "intensity": round(rel_intensity, 2),
            "fragment_index": f["index"],
            "start": f["start"],
            "end": f["end"],
            "left_enzyme": f["left_enzyme"],
            "right_enzyme": f["right_enzyme"],
            "label": f"{f['length']} bp"
        })

    return {
        "ladder_type": ladder_type,
        "gel_percentage": gel_percentage,
        "ladder_lane": ladder_lane,
        "uncut_lane": uncut_lane,
        "sample_lane": sample_lane
    }
