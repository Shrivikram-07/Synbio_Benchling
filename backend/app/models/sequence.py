from typing import List, Optional, Dict, Any, Literal
from pydantic import BaseModel, Field

class FeatureBase(BaseModel):
    id: Optional[str] = None
    name: str
    feature_type: str = "misc_feature"
    start: int = Field(..., description="1-based coordinate start inclusive")
    end: int = Field(..., description="1-based coordinate end inclusive")
    strand: int = Field(default=1, description="1 for forward (5'->3'), -1 for reverse (3'->5')")
    color: Optional[str] = None
    qualifiers: Dict[str, Any] = Field(default_factory=dict)
    notes: Optional[str] = None

class FeatureCreate(FeatureBase):
    pass

class FeatureUpdate(BaseModel):
    name: Optional[str] = None
    feature_type: Optional[str] = None
    start: Optional[int] = None
    end: Optional[int] = None
    strand: Optional[int] = None
    color: Optional[str] = None
    qualifiers: Optional[Dict[str, Any]] = None
    notes: Optional[str] = None

class Feature(FeatureBase):
    id: str

class SequenceStats(BaseModel):
    length: int
    gc_percent: float
    at_percent: float
    melting_temp_c: float
    molecular_weight_da: float
    extinction_coefficient: float
    counts: Dict[str, int]
    is_valid_dna: bool

class PlasmidBase(BaseModel):
    id: Optional[str] = None
    name: str
    description: Optional[str] = ""
    topology: Literal["circular", "linear"] = "circular"
    sequence: str
    features: List[Feature] = Field(default_factory=list)

class PlasmidCreate(PlasmidBase):
    project_id: Optional[str] = None

class PlasmidDocumentDTO(PlasmidBase):
    id: str
    length: int
    stats: Optional[SequenceStats] = None

class PlasmidSummaryDTO(BaseModel):
    id: str
    name: str
    description: Optional[str] = ""
    topology: Literal["circular", "linear"] = "circular"
    length: int
    feature_count: int = 0
    source_format: Optional[str] = "GenBank"

class PlasmidListResponse(BaseModel):
    total: int
    offset: int
    limit: int
    items: List[PlasmidSummaryDTO]

# Operations
class EditInsertRequest(BaseModel):
    position: int = Field(..., description="1-based coordinate after which to insert (0 for start)")
    insert_sequence: str

class EditDeleteRequest(BaseModel):
    start: int = Field(..., description="1-based start coordinate")
    end: int = Field(..., description="1-based end coordinate inclusive")

class EditReplaceRequest(BaseModel):
    start: int = Field(..., description="1-based start coordinate")
    end: int = Field(..., description="1-based end coordinate inclusive")
    replacement_sequence: str

class TransformRequest(BaseModel):
    operation: Literal["reverse_complement", "complement", "uppercase", "lowercase"]
    start: Optional[int] = None  # None means full sequence
    end: Optional[int] = None

class SearchRequest(BaseModel):
    query: str
    match_reverse_complement: bool = True
    allow_iupac: bool = True

class SearchMatch(BaseModel):
    start: int  # 1-based
    end: int    # 1-based
    strand: int
    matched_sequence: str

class SearchResponse(BaseModel):
    query: str
    total_matches: int
    matches: List[SearchMatch]

class BatchReplaceRequest(BaseModel):
    search_query: str
    replacement_sequence: str
    match_reverse_complement: bool = False
