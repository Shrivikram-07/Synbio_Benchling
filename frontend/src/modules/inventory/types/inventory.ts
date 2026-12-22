export type LocationType =
  | 'laboratory'
  | 'room'
  | 'refrigerator'
  | 'freezer'
  | 'cabinet'
  | 'rack'
  | 'box'
  | 'drawer'
  | 'shelf'
  | 'container'
  | 'position';

export type LocationStatus = 'active' | 'inactive' | 'decommissioned';

export type SampleType =
  | 'plasmid'
  | 'DNA'
  | 'RNA'
  | 'protein'
  | 'bacterial_stock'
  | 'cell_line'
  | 'tissue'
  | 'reagent'
  | 'buffer'
  | 'primer'
  | 'oligo'
  | 'PCR_product'
  | 'purified_product'
  | 'other';

export type SampleStatus =
  | 'available'
  | 'reserved'
  | 'depleted'
  | 'contaminated'
  | 'discarded'
  | 'archived';

export interface InventoryLocation {
  id: string;
  location_code: string;
  organization_id: string;
  project_id: string;
  parent_location_id?: string | null;
  parent_location_code?: string | null;
  parent_location_name?: string | null;
  name: string;
  location_type: LocationType;
  description?: string | null;
  capacity?: number | null;
  capacity_unit?: string | null;
  temperature_c?: number | null;
  status: LocationStatus;
  location_metadata: Record<string, unknown>;
  created_by: string;
  created_at?: string | null;
  updated_at?: string | null;
  child_count: number;
  sample_count: number;
}

export interface LocationTreeNode extends InventoryLocation {
  children: LocationTreeNode[];
}

export interface SampleSummary {
  id: string;
  sample_code: string;
  organization_id: string;
  project_id: string;
  registry_entity_id?: string | null;
  registry_code?: string | null;
  registry_name?: string | null;
  sequence_id?: string | null;
  sequence_revision_id?: string | null;
  sequence_revision_number?: number | null;
  sample_type: SampleType;
  name: string;
  description?: string | null;
  current_location_id?: string | null;
  location_code?: string | null;
  location_name?: string | null;
  quantity: number;
  quantity_unit: string;
  concentration?: number | null;
  concentration_unit?: string | null;
  volume?: number | null;
  volume_unit?: string | null;
  purity?: number | null;
  storage_temperature_c?: number | null;
  status: SampleStatus;
  parent_sample_id?: string | null;
  parent_sample_code?: string | null;
  sample_metadata: Record<string, unknown>;
  created_by: string;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface SampleDetail extends SampleSummary {
  child_aliquots: SampleSummary[];
  linked_notebook_entries: Array<{
    id: string;
    entry_code: string;
    title: string;
    status: string;
    entry_type: string;
    source: string;
  }>;
  transaction_count: number;
}

export interface InventoryTransaction {
  id: string;
  transaction_code: string;
  organization_id: string;
  project_id: string;
  sample_id: string;
  sample_code?: string | null;
  sample_name?: string | null;
  transaction_type: string;
  source_location_id?: string | null;
  source_location_name?: string | null;
  destination_location_id?: string | null;
  destination_location_name?: string | null;
  quantity_before: number;
  quantity_change: number;
  quantity_after: number;
  quantity_unit: string;
  concentration_before?: number | null;
  concentration_after?: number | null;
  notes?: string | null;
  related_notebook_entry_id?: string | null;
  performed_by: string;
  created_at?: string | null;
}

export interface InventorySummary {
  total_samples: number;
  available_samples: number;
  reserved_samples: number;
  depleted_samples: number;
  contaminated_samples: number;
  discarded_samples: number;
  archived_samples: number;
  total_locations: number;
  low_quantity_warnings: Array<{
    id: string;
    sample_code: string;
    name: string;
    quantity: number;
    quantity_unit: string;
    threshold: number;
  }>;
  samples_by_type: Record<string, number>;
  samples_by_location: Array<{ location_name: string; location_code: string; sample_count: number }>;
  recent_transactions: InventoryTransaction[];
}

export const SAMPLE_TYPE_LABELS: Record<SampleType, string> = {
  plasmid: 'Plasmid',
  DNA: 'DNA',
  RNA: 'RNA',
  protein: 'Protein',
  bacterial_stock: 'Bacterial Stock',
  cell_line: 'Cell Line',
  tissue: 'Tissue',
  reagent: 'Reagent',
  buffer: 'Buffer',
  primer: 'Primer',
  oligo: 'Oligo',
  PCR_product: 'PCR Product',
  purified_product: 'Purified Product',
  other: 'Other',
};

export const LOCATION_TYPE_LABELS: Record<LocationType, string> = {
  laboratory: 'Laboratory',
  room: 'Room',
  refrigerator: 'Refrigerator',
  freezer: 'Freezer',
  cabinet: 'Cabinet',
  rack: 'Rack',
  box: 'Box',
  drawer: 'Drawer',
  shelf: 'Shelf',
  container: 'Container',
  position: 'Position',
};
