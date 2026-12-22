export type FeatureType =
  | 'CDS'
  | 'gene'
  | 'promoter'
  | 'terminator'
  | 'rep_origin'
  | 'primer_bind'
  | 'restriction_site'
  | 'misc_feature'
  | 'regulatory'
  | 'enhancer'
  | 'polyA_signal'
  | 'source'
  | string;

export interface Feature {
  id: string;
  name: string;
  feature_type: FeatureType;
  start: number; // 1-based inclusive
  end: number;   // 1-based inclusive
  strand: number; // 1 for 5'->3', -1 for 3'->5'
  color?: string;
  qualifiers?: Record<string, string[]>;
  notes?: string;
  lane?: number; // Calculated visual track/lane
}

export interface SequenceStats {
  length: number;
  gc_percent: number;
  at_percent: number;
  melting_temp_c: number;
  molecular_weight_da: number;
  extinction_coefficient: number;
  counts: Record<string, number>;
  is_valid_dna: boolean;
}

export interface PlasmidDocument {
  id: string;
  name: string;
  description?: string;
  topology: 'circular' | 'linear';
  sequence: string;
  length: number;
  features: Feature[];
  stats?: SequenceStats;
}

export interface PlasmidSummary {
  id: string;
  name: string;
  description?: string;
  topology: 'circular' | 'linear';
  length: number;
  feature_count: number;
  source_format?: string;
}

export interface PlasmidListResponse {
  total: number;
  offset: number;
  limit: number;
  items: PlasmidSummary[];
}

export interface SearchMatch {
  start: number; // 1-based
  end: number;   // 1-based
  strand: number;
  matched_sequence: string;
}

export interface SequenceSelection {
  start: number; // 1-based inclusive
  end: number;   // 1-based inclusive
}

export type ActiveView = 'circular' | 'linear' | 'sequence' | 'split';

// Restriction Analysis Types
export interface RestrictionEnzyme {
  name: string;
  site: string;
  length: number;
  is_blunt: boolean;
  overhang_type: '5_prime' | '3_prime' | 'blunt';
  overhang_size: number;
  overhang_seq: string;
  elucidate: string;
  is_commercial: boolean;
  is_popular: boolean;
}

export interface RestrictionCutSite {
  enzyme: string;
  position: number; // 1-based cleavage coordinate
  recognition_start: number;
  recognition_end: number;
  site: string;
  is_blunt: boolean;
  overhang_type: '5_prime' | '3_prime' | 'blunt';
  overhang_size: number;
  overhang_seq: string;
  elucidate: string;
}

export interface DigestFragment {
  index: number;
  length: number;
  start: number;
  end: number;
  spans_origin: boolean;
  left_enzyme: string;
  left_end_type: string;
  left_overhang: string;
  right_enzyme: string;
  right_end_type: string;
  right_overhang: string;
  sequence: string;
  gc_percent: number;
  molecular_weight_da: number;
}

export interface GelBand {
  bp: number;
  y_percent: number;
  intensity: number;
  label: string;
  fragment_index?: number;
  start?: number;
  end?: number;
  left_enzyme?: string;
  right_enzyme?: string;
}

export interface GelMigration {
  ladder_type: string;
  gel_percentage: number;
  ladder_lane: GelBand[];
  uncut_lane: GelBand[];
  sample_lane: GelBand[];
}

export interface RestrictionAnalysisResult {
  sites: RestrictionCutSite[];
  frequency: Record<string, number>;
  unique_cutters: string[];
  two_cutters: string[];
  non_cutters: string[];
}

export interface DigestionResult {
  cut_count: number;
  cuts: Array<{ position: number; enzyme: string }>;
  fragments: DigestFragment[];
  gel_migration: GelMigration;
}

// Primer Design & PCR Simulation Types
export interface SaltConditions {
  mv_conc: number;
  dv_conc: number;
  dntp_conc: number;
  dna_conc: number;
}

export interface SecondaryStructure {
  structure_found: boolean;
  tm_c: number;
  dg_kcal: number;
  ascii_structure: string;
}

export interface PrimerMetrics {
  name: string;
  sequence: string;
  length: number;
  gc_percent: number;
  tm_c: number;
  gc_clamp: number;
  max_homopolymer: number;
  end_stability_dg_kcal: number | null;
  hairpin: SecondaryStructure;
  homodimer: SecondaryStructure;
  warnings: string[];
  // Present on designed primers
  start?: number;
  end?: number;
  strand?: number;
}

export interface PrimerPairCompatibility {
  forward: PrimerMetrics;
  reverse: PrimerMetrics;
  delta_tm_c: number;
  recommended_ta_c: number;
  heterodimer: SecondaryStructure;
  compatibility_status: 'good' | 'warning' | 'incompatible';
  issues: string[];
}

export interface DesignedPrimerPair extends PrimerPairCompatibility {
  index: number;
  penalty: number;
  product_size: number;
  spans_origin: boolean;
  amplicon_sequence: string;
}

export interface PrimerDesignResult {
  returned_count: number;
  left_explain: string;
  right_explain: string;
  pair_explain: string;
  pairs: DesignedPrimerPair[];
}

export interface PrimerBindingSite {
  name: string;
  strand: number;
  start: number;
  end: number;
  spans_origin: boolean;
  full_sequence: string;
  anneal_sequence: string;
  tail_5prime: string;
  anneal_length: number;
  mismatches: number;
  anneal_tm_c: number;
  gc_percent: number;
  is_exact_full: boolean;
}

export interface PcrProduct {
  index: number;
  length: number;
  core_length: number;
  template_start: number;
  template_end: number;
  spans_origin: boolean;
  forward_tail_5prime: string;
  reverse_tail_5prime: string;
  forward_binding: PrimerBindingSite;
  reverse_binding: PrimerBindingSite;
  sequence: string;
  gc_percent: number;
  molecular_weight_da: number;
  preserved_features: Feature[];
}

export interface PcrSimulationResult {
  valid: boolean;
  is_specific: boolean;
  specificity_note: string;
  validation_errors: string[];
  pair_analysis: PrimerPairCompatibility;
  binding_sites: PrimerBindingSite[];
  forward_binding_count: number;
  reverse_binding_count: number;
  product_count: number;
  products: PcrProduct[];
  gel_migration: GelMigration;
}

// Virtual Cloning & DNA Assembly Types
export interface AssemblyFragmentInput {
  plasmid_id?: string;
  name: string;
  sequence?: string;
  topology: 'circular' | 'linear';
  features?: Feature[];
}

export interface AssemblyJunction {
  left_fragment: string;
  right_fragment: string;
  type: string;
  overlap_length: number;
  overlap_seq: string;
  position?: number;
  orientation?: string;
}

export interface AssemblyValidationResult {
  compatible: boolean;
  method: string;
  warnings: string[];
  errors: string[];
  fragment_summaries?: Array<{
    name: string;
    length: number;
    topology: string;
    feature_count: number;
  }>;
  junctions: AssemblyJunction[];
}

export interface AssemblyProduct {
  index: number;
  name: string;
  method: string;
  topology: 'circular' | 'linear';
  length: number;
  sequence: string;
  gc_percent: number;
  molecular_weight_da: number;
  feature_count: number;
  features: Feature[];
  junctions: AssemblyJunction[];
  parent_names: string[];
  remaining_type_iis_sites?: number;
}

export interface AssemblyResult {
  valid: boolean;
  method: string;
  product_count: number;
  products: AssemblyProduct[];
  warnings: string[];
  errors: string[];
  validation: AssemblyValidationResult;
}

export interface CloningHistoryEntry {
  id: string;
  version_number: number;
  length: number;
  operation_description: string;
  created_at: string | null;
}
