import io
import uuid
from typing import List, Dict, Any, Optional
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqRecord import SeqRecord
from Bio.SeqFeature import SeqFeature, FeatureLocation, CompoundLocation, ExactPosition
from app.models.sequence import Feature, PlasmidDocumentDTO, SequenceStats
from app.services.sequence_service import SequenceService

# Scientific SnapGene-style color scheme for feature types
FEATURE_COLOR_MAP = {
    "CDS": "#3b82f6",            # Blue
    "gene": "#60a5fa",           # Light blue
    "promoter": "#22c55e",       # Green
    "terminator": "#ef4444",     # Red
    "rep_origin": "#a855f7",     # Purple
    "origin": "#a855f7",         # Purple
    "ori": "#a855f7",            # Purple
    "primer_bind": "#eab308",    # Yellow/Gold
    "restriction_site": "#ec4899", # Pink
    "misc_feature": "#06b6d4",   # Cyan
    "regulatory": "#10b981",     # Emerald
    "polyA_signal": "#f97316",   # Orange
    "enhancer": "#14b8a6",       # Teal
    "source": "#64748b",         # Slate
}

class GenBankService:
    @staticmethod
    def parse_genbank(content: str) -> PlasmidDocumentDTO:
        """Parses a GenBank (.gb, .gbk) format text into a structured plasmid document."""
        handle = io.StringIO(content)
        try:
            record: SeqRecord = SeqIO.read(handle, "genbank")
        except Exception:
            # Try reading the first record if multiple
            handle.seek(0)
            records = list(SeqIO.parse(handle, "genbank"))
            if not records:
                raise ValueError("Could not parse valid GenBank records from content.")
            record = records[0]

        seq_str = str(record.seq).upper()
        name = record.name or record.id or "Unnamed_Plasmid"
        description = record.description or ""
        
        # Check topology in annotations
        topology = "circular"
        if "topology" in record.annotations:
            top_val = str(record.annotations["topology"]).lower()
            if "linear" in top_val:
                topology = "linear"

        features: List[Feature] = []
        for feat in record.features:
            if feat.type.lower() == "source":
                continue  # skip whole plasmid source feature to keep map clean

            feat_name = ""
            for tag in ["label", "gene", "product", "note", "standard_name"]:
                if tag in feat.qualifiers and feat.qualifiers[tag]:
                    feat_name = str(feat.qualifiers[tag][0])
                    break
            if not feat_name:
                feat_name = f"{feat.type}_{len(features)+1}"

            # Coordinate extraction: Biopython uses 0-based half-open [start, end)
            # Preserve origin-spanning circular CompoundLocation features properly!
            if isinstance(feat.location, CompoundLocation) and len(feat.location.parts) == 2:
                p0, p1 = feat.location.parts[0], feat.location.parts[1]
                seq_len = len(seq_str)
                if int(p0.end) == seq_len and int(p1.start) == 0:
                    start_coord = int(p0.start) + 1
                    end_coord = int(p1.end)
                elif int(p1.end) == seq_len and int(p0.start) == 0:
                    start_coord = int(p1.start) + 1
                    end_coord = int(p0.end)
                else:
                    start_coord = int(feat.location.start) + 1
                    end_coord = int(feat.location.end)
            else:
                start_coord = int(feat.location.start) + 1  # convert to 1-based
                end_coord = int(feat.location.end)          # end is inclusive in 1-based
            strand = 1 if feat.location.strand != -1 else -1

            # Detect color from qualifiers or assign default
            color = None
            for col_tag in ["/ApEinfo_fcolor", "ApEinfo_fcolor", "color", "colour"]:
                if col_tag in feat.qualifiers:
                    color = str(feat.qualifiers[col_tag][0])
                    break
            if not color:
                color = FEATURE_COLOR_MAP.get(feat.type, FEATURE_COLOR_MAP.get("misc_feature"))

            # Collect qualifiers
            cleaned_qualifiers = {k: v if isinstance(v, list) else [v] for k, v in feat.qualifiers.items()}

            features.append(Feature(
                id=str(uuid.uuid4())[:8],
                name=feat_name,
                feature_type=feat.type,
                start=start_coord,
                end=end_coord,
                strand=strand,
                color=color,
                qualifiers=cleaned_qualifiers,
                notes=cleaned_qualifiers.get("note", [None])[0]
            ))

        stats = SequenceService.calculate_stats(seq_str, topology=topology)
        doc_id = str(uuid.uuid4())[:8]

        return PlasmidDocumentDTO(
            id=doc_id,
            name=name,
            description=description,
            topology=topology,
            sequence=seq_str,
            length=len(seq_str),
            features=features,
            stats=stats
        )

    @staticmethod
    def parse_fasta(content: str) -> PlasmidDocumentDTO:
        """Parses a FASTA file into a plasmid document."""
        handle = io.StringIO(content)
        records = list(SeqIO.parse(handle, "fasta"))
        if not records:
            raise ValueError("No valid FASTA records found.")
        record = records[0]

        seq_str = SequenceService.sanitize_sequence(str(record.seq))
        name = record.id or record.name or "Unnamed_Sequence"
        stats = SequenceService.calculate_stats(seq_str, topology="circular")

        return PlasmidDocumentDTO(
            id=str(uuid.uuid4())[:8],
            name=name,
            description=record.description or "",
            topology="circular",
            sequence=seq_str,
            length=len(seq_str),
            features=[],
            stats=stats
        )

    @staticmethod
    def export_genbank(plasmid: PlasmidDocumentDTO) -> str:
        """Serializes a plasmid document back to authentic GenBank format text."""
        seq_obj = Seq(plasmid.sequence)
        record = SeqRecord(
            seq_obj,
            id=plasmid.name[:16] if plasmid.name else "PLASMID",
            name=plasmid.name[:16] if plasmid.name else "PLASMID",
            description=plasmid.description or "Generated with SynDatax DNA Engineering Suite",
        )
        record.annotations["molecule_type"] = "DNA"
        record.annotations["topology"] = plasmid.topology
        record.annotations["data_file_division"] = "SYN"

        bio_features: List[SeqFeature] = []
        for feat in plasmid.features:
            # Convert 1-based inclusive [start, end] to 0-based half-open [start-1, end)
            f_start = max(0, feat.start - 1)
            f_end = min(len(plasmid.sequence), feat.end)
            if feat.start <= feat.end:
                loc = FeatureLocation(f_start, f_end, strand=feat.strand)
            else:
                # Origin-spanning compound location
                loc1 = FeatureLocation(f_start, len(plasmid.sequence), strand=feat.strand)
                loc2 = FeatureLocation(0, f_end, strand=feat.strand)
                loc = CompoundLocation([loc1, loc2])

            qualifiers = {
                "label": [feat.name],
                "note": [feat.notes or feat.name]
            }
            if feat.color:
                qualifiers["ApEinfo_fcolor"] = [feat.color]
            if feat.qualifiers:
                for k, v in feat.qualifiers.items():
                    qualifiers[k] = v if isinstance(v, list) else [str(v)]

            bio_feat = SeqFeature(location=loc, type=feat.feature_type, qualifiers=qualifiers)
            bio_features.append(bio_feat)

        record.features = bio_features

        out_handle = io.StringIO()
        SeqIO.write(record, out_handle, "genbank")
        return out_handle.getvalue()

    @staticmethod
    def export_fasta(plasmid: PlasmidDocumentDTO) -> str:
        """Serializes a plasmid document to FASTA format."""
        record = SeqRecord(
            Seq(plasmid.sequence),
            id=plasmid.name,
            description=f"{plasmid.topology} {len(plasmid.sequence)} bp | {plasmid.description}"
        )
        out_handle = io.StringIO()
        SeqIO.write(record, out_handle, "fasta")
        return out_handle.getvalue()
