import { authFetch } from './authFetch';
import { apiUrl } from './apiBase';
import {
  PlasmidDocument,
  PlasmidListResponse,
  Feature,
  SearchMatch,
  RestrictionEnzyme,
  RestrictionAnalysisResult,
  DigestionResult,
  SaltConditions,
  PrimerMetrics,
  PrimerPairCompatibility,
  PrimerDesignResult,
  PrimerBindingSite,
  PcrSimulationResult,
  AssemblyFragmentInput,
  AssemblyValidationResult,
  AssemblyResult,
  CloningHistoryEntry,
} from '../types/dna';

const API_BASE = apiUrl('/api');

export const dnaApi = {
  async listPlasmids(): Promise<PlasmidDocument[]> {
    const res = await authFetch(`${API_BASE}/plasmids`);
    if (!res.ok) throw new Error('Failed to fetch plasmids');
    return res.json();
  },

  async listPlasmidSummaries(params?: {
    q?: string;
    topology?: 'circular' | 'linear';
    limit?: number;
    offset?: number;
  }): Promise<PlasmidListResponse> {
    const sp = new URLSearchParams();
    if (params?.q) sp.set('q', params.q);
    if (params?.topology) sp.set('topology', params.topology);
    sp.set('limit', String(params?.limit ?? 100));
    sp.set('offset', String(params?.offset ?? 0));
    const res = await authFetch(`${API_BASE}/plasmids/summary?${sp.toString()}`);
    if (!res.ok) throw new Error('Failed to fetch plasmid summaries');
    return res.json();
  },

  async deletePlasmid(id: string): Promise<void> {
    const res = await authFetch(`${API_BASE}/plasmids/${id}`, { method: 'DELETE' });
    if (!res.ok) throw new Error('Failed to delete plasmid');
  },

  async getPlasmid(id: string): Promise<PlasmidDocument> {
    const res = await authFetch(`${API_BASE}/plasmids/${id}`);
    if (!res.ok) throw new Error('Failed to fetch plasmid');
    return res.json();
  },

  async createPlasmid(data: Partial<PlasmidDocument>): Promise<PlasmidDocument> {
    const res = await authFetch(`${API_BASE}/plasmids`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    });
    if (!res.ok) throw new Error('Failed to create plasmid');
    return res.json();
  },

  async updatePlasmid(id: string, data: Partial<PlasmidDocument>): Promise<PlasmidDocument> {
    const res = await authFetch(`${API_BASE}/plasmids/${id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    });
    if (!res.ok) throw new Error('Failed to update plasmid');
    return res.json();
  },

  async insertNucleotides(id: string, position: number, insertSequence: string): Promise<PlasmidDocument> {
    const res = await authFetch(`${API_BASE}/plasmids/${id}/edit/insert`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ position, insert_sequence: insertSequence }),
    });
    if (!res.ok) throw new Error('Failed to insert sequence');
    return res.json();
  },

  async deleteNucleotides(id: string, start: number, end: number): Promise<PlasmidDocument> {
    const res = await authFetch(`${API_BASE}/plasmids/${id}/edit/delete`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ start, end }),
    });
    if (!res.ok) throw new Error('Failed to delete sequence');
    return res.json();
  },

  async replaceNucleotides(id: string, start: number, end: number, replacement: string): Promise<PlasmidDocument> {
    const res = await authFetch(`${API_BASE}/plasmids/${id}/edit/replace`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ start, end, replacement_sequence: replacement }),
    });
    if (!res.ok) throw new Error('Failed to replace sequence');
    return res.json();
  },

  async transformSequence(id: string, operation: 'reverse_complement' | 'complement', start?: number, end?: number): Promise<PlasmidDocument> {
    const res = await authFetch(`${API_BASE}/plasmids/${id}/transform`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ operation, start, end }),
    });
    if (!res.ok) throw new Error('Failed to transform sequence');
    return res.json();
  },

  async searchMotif(id: string, query: string, matchReverseComplement = true): Promise<{ query: string; total_matches: number; matches: SearchMatch[] }> {
    const res = await authFetch(`${API_BASE}/plasmids/${id}/search`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ query, match_reverse_complement: matchReverseComplement }),
    });
    if (!res.ok) throw new Error('Search failed');
    return res.json();
  },

  async addFeature(plasmidId: string, feature: Omit<Feature, 'id'>): Promise<PlasmidDocument> {
    const res = await authFetch(`${API_BASE}/plasmids/${plasmidId}/features`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(feature),
    });
    if (!res.ok) throw new Error('Failed to add feature');
    return res.json();
  },

  async updateFeature(plasmidId: string, featId: string, updates: Partial<Feature>): Promise<PlasmidDocument> {
    const res = await authFetch(`${API_BASE}/plasmids/${plasmidId}/features/${featId}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(updates),
    });
    if (!res.ok) throw new Error('Failed to update feature');
    return res.json();
  },

  async deleteFeature(plasmidId: string, featId: string): Promise<PlasmidDocument> {
    const res = await authFetch(`${API_BASE}/plasmids/${plasmidId}/features/${featId}`, {
      method: 'DELETE',
    });
    if (!res.ok) throw new Error('Failed to delete feature');
    return res.json();
  },

  async importFile(file: File): Promise<PlasmidDocument> {
    const formData = new FormData();
    formData.append('file', file);
    const res = await authFetch(`${API_BASE}/files/import/file`, {
      method: 'POST',
      body: formData,
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Import failed' }));
      throw new Error(err.detail || 'Import failed');
    }
    return res.json();
  },

  async importText(content: string, format: 'genbank' | 'fasta'): Promise<PlasmidDocument> {
    const res = await authFetch(`${API_BASE}/files/import/text`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ content, format }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Import failed' }));
      throw new Error(err.detail || 'Import failed');
    }
    return res.json();
  },

  async fetchNcbiAccession(accession: string): Promise<PlasmidDocument> {
    const res = await authFetch(`${API_BASE}/ncbi/fetch`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ accession }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'NCBI fetch failed' }));
      throw new Error(err.detail || 'NCBI fetch failed');
    }
    return res.json();
  },

  getGenBankExportUrl(plasmidId: string): string {
    return `${API_BASE}/files/export/genbank/${plasmidId}`;
  },

  getFastaExportUrl(plasmidId: string): string {
    return `${API_BASE}/files/export/fasta/${plasmidId}`;
  },

  async listSequenceVersions(plasmidId: string): Promise<Array<{
    id: string;
    sequence_id: string;
    version_number: number;
    length: number;
    operation_description: string;
    created_at: string | null;
  }>> {
    const res = await authFetch(`${API_BASE}/plasmids/${encodeURIComponent(plasmidId)}/versions`);
    if (!res.ok) throw new Error('Failed to load sequence revisions');
    return res.json();
  },

  async compareSequenceVersions(
    plasmidId: string,
    fromVersion: number,
    toVersion: number
  ): Promise<{
    sequence_id: string;
    from_version: number;
    to_version: number;
    from_length: number;
    to_length: number;
    length_delta: number;
    identical: boolean;
    similarity_percent: number;
    hunk_count: number;
    hunks: Array<{
      op: string;
      from_start: number;
      from_end: number;
      to_start: number;
      to_end: number;
      removed: string;
      removed_length: number;
      added: string;
      added_length: number;
    }>;
  }> {
    const res = await authFetch(
      `${API_BASE}/plasmids/${encodeURIComponent(plasmidId)}/versions/compare?from_version=${fromVersion}&to_version=${toVersion}`
    );
    if (!res.ok) throw new Error('Failed to compare sequence revisions');
    return res.json();
  },

  async getSequenceVersionUsage(plasmidId: string, versionNumber: number): Promise<{
    sequence_id: string;
    version_number: number;
    registry_entities: Array<{ id: string; registry_id: string; name: string; status: string }>;
    samples: Array<{ id: string; sample_code: string; name: string; status: string }>;
    notebook_entries: Array<{ id: string; entry_code: string; title: string; status: string; relationship_type: string }>;
    workflows: Array<{ run_code: string; run_name: string; run_status: string; task_code: string | null; task_name: string | null; relationship_type: string }>;
  }> {
    const res = await authFetch(
      `${API_BASE}/plasmids/${encodeURIComponent(plasmidId)}/versions/${versionNumber}/usage`
    );
    if (!res.ok) throw new Error('Failed to load revision usage');
    return res.json();
  },

  // Restriction Enzyme Endpoints
  async listEnzymes(catalogMode: 'popular' | 'commercial' | 'all' = 'commercial'): Promise<{ count: number; catalog_mode: string; popular_enzymes: string[]; enzymes: RestrictionEnzyme[] }> {
    const res = await authFetch(`${API_BASE}/restriction/enzymes?catalog_mode=${catalogMode}`);
    if (!res.ok) throw new Error('Failed to fetch restriction enzymes');
    return res.json();
  },

  async analyzeRestriction(
    sequence: string,
    topology: string,
    selectedEnzymes?: string[],
    catalogScope: 'popular' | 'commercial' | 'all' = 'commercial'
  ): Promise<RestrictionAnalysisResult> {
    const res = await authFetch(`${API_BASE}/restriction/analyze`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        sequence,
        topology,
        selected_enzymes: selectedEnzymes && selectedEnzymes.length > 0 ? selectedEnzymes : undefined,
        catalog_scope: catalogScope,
      }),
    });
    if (!res.ok) throw new Error('Restriction analysis failed');
    return res.json();
  },

  async simulateDigestion(
    sequence: string,
    topology: string,
    enzymes: string[],
    ladderType = '1kb_plus',
    gelPercentage = 1.0
  ): Promise<DigestionResult> {
    const res = await authFetch(`${API_BASE}/restriction/digest`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        sequence,
        topology,
        enzymes,
        ladder_type: ladderType,
        gel_percentage: gelPercentage,
      }),
    });
    if (!res.ok) throw new Error('Restriction digestion failed');
    return res.json();
  },

  // Primer Design & PCR Endpoints
  async getPrimerSaltPresets(): Promise<{ presets: Record<string, SaltConditions> }> {
    const res = await authFetch(`${API_BASE}/primers/presets`);
    if (!res.ok) throw new Error('Failed to load PCR buffer presets');
    return res.json();
  },

  async analyzePrimer(sequence: string, name = 'Primer', salt?: Partial<SaltConditions>): Promise<PrimerMetrics> {
    const res = await authFetch(`${API_BASE}/primers/analyze`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ sequence, name, ...salt }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Primer analysis failed' }));
      throw new Error(err.detail || 'Primer analysis failed');
    }
    return res.json();
  },

  async checkPrimerPair(
    forwardSequence: string,
    reverseSequence: string,
    forwardName = 'Forward',
    reverseName = 'Reverse',
    salt?: Partial<SaltConditions>
  ): Promise<PrimerPairCompatibility> {
    const res = await authFetch(`${API_BASE}/primers/pair-check`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        forward_sequence: forwardSequence,
        reverse_sequence: reverseSequence,
        forward_name: forwardName,
        reverse_name: reverseName,
        ...salt,
      }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Pair check failed' }));
      throw new Error(err.detail || 'Pair check failed');
    }
    return res.json();
  },

  async designPrimers(params: {
    sequence: string;
    topology: 'circular' | 'linear';
    target_start?: number;
    target_end?: number;
    product_size_min?: number;
    product_size_max?: number;
    primer_min_size?: number;
    primer_opt_size?: number;
    primer_max_size?: number;
    tm_min?: number;
    tm_opt?: number;
    tm_max?: number;
    gc_min?: number;
    gc_max?: number;
    num_return?: number;
    mv_conc?: number;
    dv_conc?: number;
    dntp_conc?: number;
    dna_conc?: number;
  }): Promise<PrimerDesignResult> {
    const res = await authFetch(`${API_BASE}/primers/design`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(params),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Primer design failed' }));
      throw new Error(err.detail || 'Primer design failed');
    }
    return res.json();
  },

  async findPrimerBindingSites(params: {
    sequence: string;
    topology: 'circular' | 'linear';
    primer_sequence: string;
    primer_name?: string;
    min_anneal_len?: number;
    max_mismatches?: number;
  } & Partial<SaltConditions>): Promise<{ primer_name: string; count: number; sites: PrimerBindingSite[] }> {
    const res = await authFetch(`${API_BASE}/primers/binding-sites`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(params),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Binding site search failed' }));
      throw new Error(err.detail || 'Binding site search failed');
    }
    return res.json();
  },

  async simulatePcr(params: {
    sequence: string;
    topology: 'circular' | 'linear';
    forward_primer: string;
    reverse_primer: string;
    forward_name?: string;
    reverse_name?: string;
    plasmid_id?: string;
    features?: Feature[];
    min_anneal_len?: number;
    max_mismatches?: number;
    max_product_size?: number;
    ladder_type?: string;
    gel_percentage?: number;
  } & Partial<SaltConditions>): Promise<PcrSimulationResult> {
    const res = await authFetch(`${API_BASE}/primers/pcr`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(params),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'PCR simulation failed' }));
      throw new Error(err.detail || 'PCR simulation failed');
    }
    return res.json();
  },

  async exportAmpliconAsDocument(payload: {
    name: string;
    sequence: string;
    description?: string;
    features?: Feature[];
  }): Promise<PlasmidDocument> {
    const res = await authFetch(`${API_BASE}/primers/export-amplicon`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Amplicon export failed' }));
      throw new Error(err.detail || 'Amplicon export failed');
    }
    return res.json();
  },

  async savePrimerToPlasmid(
    plasmidId: string,
    payload: {
      name: string;
      primer_sequence: string;
      start: number;
      end: number;
      strand: number;
      tm_c?: number;
      gc_percent?: number;
      notes?: string;
    }
  ): Promise<PlasmidDocument> {
    const res = await authFetch(`${API_BASE}/plasmids/${plasmidId}/primers/save`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Failed to save primer' }));
      throw new Error(err.detail || 'Failed to save primer');
    }
    return res.json();
  },

  // Virtual Cloning & DNA Assembly Endpoints
  async validateAssembly(payload: {
    fragments: AssemblyFragmentInput[];
    method: 'restriction' | 'gibson' | 'golden_gate' | 'ligation';
    enzymes?: string[];
    min_overlap?: number;
    allow_blunt?: boolean;
  }): Promise<AssemblyValidationResult> {
    const res = await authFetch(`${API_BASE}/assembly/validate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Validation failed' }));
      throw new Error(err.detail || 'Validation failed');
    }
    return res.json();
  },

  async simulateFragmentInsertion(payload: {
    vector: AssemblyFragmentInput;
    insert: AssemblyFragmentInput;
    position: number;
    replace_end?: number;
    reverse_complement_insert?: boolean;
  }): Promise<AssemblyResult> {
    const res = await authFetch(`${API_BASE}/assembly/insert`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Insertion failed' }));
      throw new Error(err.detail || 'Insertion failed');
    }
    return res.json();
  },

  async simulateLigation(payload: {
    fragments: AssemblyFragmentInput[];
    allow_blunt?: boolean;
    allow_partial_overlap?: boolean;
    circular_only?: boolean;
  }): Promise<AssemblyResult> {
    const res = await authFetch(`${API_BASE}/assembly/ligation`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Ligation failed' }));
      throw new Error(err.detail || 'Ligation failed');
    }
    return res.json();
  },

  async simulateRestrictionCloning(payload: {
    fragments: AssemblyFragmentInput[];
    enzymes: string[];
    allow_blunt?: boolean;
    circular_only?: boolean;
  }): Promise<AssemblyResult> {
    const res = await authFetch(`${API_BASE}/assembly/restriction`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Restriction cloning failed' }));
      throw new Error(err.detail || 'Restriction cloning failed');
    }
    return res.json();
  },

  async simulateGibsonAssembly(payload: {
    fragments: AssemblyFragmentInput[];
    min_overlap?: number;
    circular_only?: boolean;
  }): Promise<AssemblyResult> {
    const res = await authFetch(`${API_BASE}/assembly/gibson`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Gibson Assembly failed' }));
      throw new Error(err.detail || 'Gibson Assembly failed');
    }
    return res.json();
  },

  async simulateGoldenGate(payload: {
    fragments: AssemblyFragmentInput[];
    enzymes?: string[];
    circular_only?: boolean;
  }): Promise<AssemblyResult> {
    const res = await authFetch(`${API_BASE}/assembly/golden-gate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Golden Gate failed' }));
      throw new Error(err.detail || 'Golden Gate failed');
    }
    return res.json();
  },

  async commitAssemblyProduct(payload: {
    name: string;
    sequence: string;
    topology: 'circular' | 'linear';
    method: string;
    parent_names: string[];
    description?: string;
    features: Feature[];
  }): Promise<PlasmidDocument> {
    const res = await authFetch(`${API_BASE}/assembly/commit`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Commit failed' }));
      throw new Error(err.detail || 'Commit failed');
    }
    return res.json();
  },

  async getCloningHistory(plasmidId: string): Promise<{ plasmid_id: string; count: number; history: CloningHistoryEntry[] }> {
    const res = await authFetch(`${API_BASE}/assembly/history/${plasmidId}`);
    if (!res.ok) throw new Error('Failed to load cloning history');
    return res.json();
  },
};
