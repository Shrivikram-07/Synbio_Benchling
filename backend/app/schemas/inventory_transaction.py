from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel

TransactionType = Literal[
    "sample_created",
    "received",
    "moved",
    "aliquoted",
    "consumed",
    "quantity_adjusted",
    "concentration_updated",
    "reserved",
    "reservation_released",
    "marked_depleted",
    "marked_contaminated",
    "discarded",
    "archived",
]


class InventoryTransactionDTO(BaseModel):
    id: str
    transaction_code: str
    organization_id: str
    project_id: str
    sample_id: str
    sample_code: Optional[str] = None
    sample_name: Optional[str] = None
    transaction_type: TransactionType
    source_location_id: Optional[str] = None
    source_location_name: Optional[str] = None
    destination_location_id: Optional[str] = None
    destination_location_name: Optional[str] = None
    quantity_before: float
    quantity_change: float
    quantity_after: float
    quantity_unit: str
    concentration_before: Optional[float] = None
    concentration_after: Optional[float] = None
    notes: Optional[str] = None
    related_notebook_entry_id: Optional[str] = None
    performed_by: str
    transaction_metadata: Dict[str, Any] = {}
    created_at: Optional[datetime] = None


class InventorySummaryDTO(BaseModel):
    total_samples: int
    available_samples: int
    reserved_samples: int
    depleted_samples: int
    contaminated_samples: int
    discarded_samples: int
    archived_samples: int
    total_locations: int
    low_quantity_warnings: List[Dict[str, Any]] = []
    samples_by_type: Dict[str, int] = {}
    samples_by_location: List[Dict[str, Any]] = []
    recent_transactions: List[InventoryTransactionDTO] = []
