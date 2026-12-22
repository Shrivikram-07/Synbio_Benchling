import { create } from 'zustand';
import {
  PlasmidDocument,
  PlasmidSummary,
  Feature,
  SequenceSelection,
  ActiveView,
  SearchMatch,
  RestrictionEnzyme,
  RestrictionCutSite,
  RestrictionAnalysisResult,
  DigestionResult,
  PrimerDesignResult,
  PrimerBindingSite,
  PcrSimulationResult,
  PcrProduct,
  AssemblyResult,
  AssemblyProduct,
  CloningHistoryEntry,
} from '../types/dna';
import { DEFAULT_PLASMIDS } from '../utils/referencePlasmids';
import { dnaApi } from '../services/api';
import {
  sanitizeDna,
  calculateLocalStats,
  reverseComplement,
  complement,
} from '../utils/dnaUtils';

interface DnaState {
  plasmids: PlasmidDocument[];
  plasmidSummaries: PlasmidSummary[];
  totalPlasmidsInDb: number;
  summarySearchQuery: string;
  isLoadingSummaries: boolean;
  activePlasmidId: string;
  activeView: ActiveView;
  selection: SequenceSelection | null;
  caretPosition: number;
  selectedFeatureId: string | null;
  featureVisibility: Record<string, boolean>;
  
  // Transform states
  zoom: number;
  rotation: number;
  panOffset: { x: number; y: number };
  
  // Editor view states
  showTranslation: boolean;
  translationFrame: 1 | 2 | 3;
  showComplementStrand: boolean;
  nucleotidesPerRow: number;
  
  // Search state
  searchOpen: boolean;
  searchQuery: string;
  searchMatches: SearchMatch[];
  searchIndex: number;
  searchMatchRevComp: boolean;

  // Restriction Enzyme State
  availableEnzymes: RestrictionEnzyme[];
  enzymeCatalogScope: 'popular' | 'commercial' | 'all';
  restrictionResult: RestrictionAnalysisResult | null;
  selectedEnzymesForDigest: string[];
  digestionResult: DigestionResult | null;
  showRestrictionSites: boolean;
  restrictionFilterMode: 'unique' | 'all' | 'selected';
  gelLadderType: string;
  gelPercentage: number;
  isAnalyzingEnzymes: boolean;
  isDigesting: boolean;

  // Primer Design & PCR State
  primerForwardName: string;
  primerForwardSeq: string;
  primerReverseName: string;
  primerReverseSeq: string;
  primerSaltPreset: 'standard' | 'taq' | 'phusion' | 'q5';
  primerDesignResult: PrimerDesignResult | null;
  pcrResult: PcrSimulationResult | null;
  primerBindingSites: PrimerBindingSite[];
  showPrimerBindings: boolean;
  isDesigningPrimers: boolean;
  isSimulatingPcr: boolean;
  primerError: string | null;

  // Virtual Cloning & Assembly State
  assemblyResult: AssemblyResult | null;
  cloningHistory: CloningHistoryEntry[];
  isAssembling: boolean;
  assemblyError: string | null;

  // History for Undo/Redo
  undoStack: PlasmidDocument[];
  redoStack: PlasmidDocument[];
  
  // Modals
  isAddFeatureModalOpen: boolean;
  isFindReplaceModalOpen: boolean;

  // Actions
  init: () => Promise<void>;
  searchPlasmidSummaries: (q?: string, append?: boolean) => Promise<void>;
  setActivePlasmidId: (id: string) => void;
  openSequenceRevision: (plasmidId: string, versionNumber: number) => Promise<void>;
  setActiveView: (view: ActiveView) => void;
  setSelection: (sel: SequenceSelection | null) => void;
  setCaretPosition: (pos: number) => void;
  setSelectedFeatureId: (id: string | null) => void;
  toggleFeatureVisibility: (featureType: string) => void;
  setAllFeatureVisibility: (visible: boolean) => void;
  
  // Map navigation
  setZoom: (zoom: number) => void;
  setRotation: (angle: number) => void;
  setPanOffset: (offset: { x: number; y: number }) => void;
  resetMapTransform: () => void;

  // Editor configuration
  setShowTranslation: (show: boolean) => void;
  setTranslationFrame: (frame: 1 | 2 | 3) => void;
  setShowComplementStrand: (show: boolean) => void;
  setNucleotidesPerRow: (n: number) => void;

  // Sequence edits
  insertSequence: (pos: number, insertDna: string) => Promise<void>;
  deleteSequence: (start: number, end: number) => Promise<void>;
  replaceSequence: (start: number, end: number, replacementDna: string) => Promise<void>;
  reverseComplementSequence: () => Promise<void>;
  complementSequence: () => Promise<void>;
  
  // Feature edits
  addFeature: (feat: Omit<Feature, 'id'>) => Promise<void>;
  updateFeature: (featId: string, updates: Partial<Feature>) => Promise<void>;
  deleteFeature: (featId: string) => Promise<void>;
  
  // Search
  openSearch: () => void;
  closeSearch: () => void;
  setSearchQuery: (query: string, matchRevComp?: boolean) => void;
  nextMatch: () => void;
  prevMatch: () => void;

  // Restriction Analysis Actions
  loadEnzymesCatalog: () => Promise<void>;
  setEnzymeCatalogScope: (scope: 'popular' | 'commercial' | 'all') => Promise<void>;
  runRestrictionAnalysis: () => Promise<void>;
  toggleShowRestrictionSites: () => void;
  setRestrictionFilterMode: (mode: 'unique' | 'all' | 'selected') => void;
  toggleEnzymeSelection: (name: string) => void;
  setSelectedEnzymes: (names: string[]) => void;
  clearEnzymeSelection: () => void;
  runDigestion: () => Promise<void>;
  setGelLadderType: (ladder: string) => void;
  setGelPercentage: (pct: number) => void;

  // Primer Design & PCR Actions
  setForwardPrimer: (name: string, seq: string) => void;
  setReversePrimer: (name: string, seq: string) => void;
  swapPrimers: () => void;
  setPrimerSaltPreset: (preset: 'standard' | 'taq' | 'phusion' | 'q5') => void;
  toggleShowPrimerBindings: () => void;
  runPrimerDesign: (opts?: {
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
  }) => Promise<void>;
  runPcrSimulation: (opts?: { min_anneal_len?: number; max_mismatches?: number; ladder_type?: string; gel_percentage?: number }) => Promise<void>;
  loadDesignedPairIntoPcr: (pairIndex: number) => Promise<void>;
  savePrimerAsFeature: (name: string, seq: string, start: number, end: number, strand: number, tm_c?: number, gc_percent?: number) => Promise<void>;
  createDocumentFromAmplicon: (product: PcrProduct, customName?: string) => Promise<void>;
  clearPrimerResults: () => void;

  // Virtual Cloning & Assembly Actions
  setAssemblyResult: (res: AssemblyResult | null) => void;
  setAssemblyError: (err: string | null) => void;
  commitAssemblyProduct: (product: AssemblyProduct, customName?: string) => Promise<void>;
  loadCloningHistory: (plasmidId?: string) => Promise<void>;

  // Document Management
  createPlasmid: (name: string, seq: string, topology?: 'circular' | 'linear') => Promise<void>;
  importFile: (file: File) => Promise<void>;
  importText: (text: string, format: 'genbank' | 'fasta') => Promise<void>;
  fetchFromNcbi: (accession: string) => Promise<void>;
  deleteActivePlasmid: () => void;

  // Undo / Redo
  undo: () => void;
  redo: () => void;
}

export const useDnaStore = create<DnaState>((set, get) => ({
  plasmids: DEFAULT_PLASMIDS,
  plasmidSummaries: [],
  totalPlasmidsInDb: DEFAULT_PLASMIDS.length,
  summarySearchQuery: '',
  isLoadingSummaries: false,
  activePlasmidId: 'pUC19',
  activeView: 'circular',
  selection: null,
  caretPosition: 1,
  selectedFeatureId: null,
  featureVisibility: {
    CDS: true,
    gene: true,
    promoter: true,
    terminator: true,
    rep_origin: true,
    primer_bind: true,
    restriction_site: true,
    misc_feature: true,
  },
  zoom: 1.0,
  rotation: 0,
  panOffset: { x: 0, y: 0 },
  showTranslation: true,
  translationFrame: 1,
  showComplementStrand: true,
  nucleotidesPerRow: 60,
  searchOpen: false,
  searchQuery: '',
  searchMatches: [],
  searchIndex: 0,
  searchMatchRevComp: true,

  // Restriction state defaults
  availableEnzymes: [],
  enzymeCatalogScope: 'commercial',
  restrictionResult: null,
  selectedEnzymesForDigest: ['EcoRI', 'BamHI'],
  digestionResult: null,
  showRestrictionSites: true,
  restrictionFilterMode: 'unique',
  gelLadderType: '1kb_plus',
  gelPercentage: 1.0,
  isAnalyzingEnzymes: false,
  isDigesting: false,

  // Primer & PCR state defaults
  primerForwardName: 'Forward',
  primerForwardSeq: '',
  primerReverseName: 'Reverse',
  primerReverseSeq: '',
  primerSaltPreset: 'standard',
  primerDesignResult: null,
  pcrResult: null,
  primerBindingSites: [],
  showPrimerBindings: true,
  isDesigningPrimers: false,
  isSimulatingPcr: false,
  primerError: null,

  // Assembly defaults
  assemblyResult: null,
  cloningHistory: [],
  isAssembling: false,
  assemblyError: null,

  undoStack: [],
  redoStack: [],
  isAddFeatureModalOpen: false,
  isFindReplaceModalOpen: false,

  init: async () => {
    try {
      const summaryPage = await dnaApi.listPlasmidSummaries({ limit: 100, offset: 0 });
      if (summaryPage && summaryPage.items.length > 0) {
        const firstId = summaryPage.items[0].id;
        const firstDoc = await dnaApi.getPlasmid(firstId);
        set({
          plasmidSummaries: summaryPage.items,
          totalPlasmidsInDb: summaryPage.total,
          plasmids: [firstDoc],
          activePlasmidId: firstDoc.id,
        });
      }
    } catch {
      // Backend not reached or starting up; retain DEFAULT_PLASMIDS
      set({
        plasmids: DEFAULT_PLASMIDS,
        plasmidSummaries: DEFAULT_PLASMIDS.map((p) => ({
          id: p.id,
          name: p.name,
          description: p.description,
          topology: p.topology,
          length: p.length,
          feature_count: p.features.length,
          source_format: 'Built-in',
        })),
        totalPlasmidsInDb: DEFAULT_PLASMIDS.length,
        activePlasmidId: 'pUC19',
      });
    }
    await get().loadEnzymesCatalog();
    await get().runRestrictionAnalysis();
  },

  searchPlasmidSummaries: async (q = '', append = false) => {
    const state = get();
    const offset = append ? state.plasmidSummaries.length : 0;
    set({ isLoadingSummaries: true, summarySearchQuery: q });
    try {
      const page = await dnaApi.listPlasmidSummaries({ q, limit: 100, offset });
      set((s) => ({
        plasmidSummaries: append
          ? [...s.plasmidSummaries, ...page.items.filter((i) => !s.plasmidSummaries.some((e) => e.id === i.id))]
          : page.items,
        totalPlasmidsInDb: page.total,
        isLoadingSummaries: false,
      }));
    } catch {
      set({ isLoadingSummaries: false });
    }
  },

  setActivePlasmidId: (id) => {
    set({
      activePlasmidId: id,
      selection: null,
      selectedFeatureId: null,
      caretPosition: 1,
      rotation: 0,
      zoom: 1.0,
      panOffset: { x: 0, y: 0 },
      undoStack: [],
      redoStack: [],
      digestionResult: null,
      primerDesignResult: null,
      pcrResult: null,
      primerBindingSites: [],
      primerError: null,
    });
    const existing = get().plasmids.find((p) => p.id === id);
    if (existing && existing.sequence) {
      get().runRestrictionAnalysis();
    } else {
      dnaApi
        .getPlasmid(id)
        .then((doc) => {
          set((state) => ({
            plasmids: state.plasmids.some((p) => p.id === doc.id)
              ? state.plasmids.map((p) => (p.id === doc.id ? doc : p))
              : [...state.plasmids, doc],
          }));
          if (get().activePlasmidId === id) {
            get().runRestrictionAnalysis();
          }
        })
        .catch(() => {});
    }
  },

  openSequenceRevision: async (plasmidId, versionNumber) => {
    try {
      const res = await fetch(`/api/plasmids/${encodeURIComponent(plasmidId)}/versions/${versionNumber}`);
      if (!res.ok) {
        get().setActivePlasmidId(plasmidId);
        return;
      }
      const doc = (await res.json()) as PlasmidDocument;
      const revViewId = `${plasmidId}@v${versionNumber}`;
      const revDoc: PlasmidDocument = { ...doc, id: revViewId };
      set((state) => ({
        plasmids: state.plasmids.some((p) => p.id === revViewId)
          ? state.plasmids.map((p) => (p.id === revViewId ? revDoc : p))
          : [...state.plasmids, revDoc],
        activePlasmidId: revViewId,
        selection: null,
        selectedFeatureId: null,
        caretPosition: 1,
        rotation: 0,
        zoom: 1.0,
        panOffset: { x: 0, y: 0 },
      }));
      get().runRestrictionAnalysis();
    } catch {
      get().setActivePlasmidId(plasmidId);
    }
  },

  setActiveView: (view) => set({ activeView: view }),
  setSelection: (selection) => set({ selection }),
  setCaretPosition: (caretPosition) => set({ caretPosition }),
  setSelectedFeatureId: (id) => set({ selectedFeatureId: id }),
  
  toggleFeatureVisibility: (type) => set((state) => ({
    featureVisibility: {
      ...state.featureVisibility,
      [type]: state.featureVisibility[type] === undefined ? false : !state.featureVisibility[type],
    },
  })),

  setAllFeatureVisibility: (visible) => set((state) => {
    const updated: Record<string, boolean> = {};
    for (const key of Object.keys(state.featureVisibility)) {
      updated[key] = visible;
    }
    return { featureVisibility: updated };
  }),

  setZoom: (zoom) => set({ zoom: Math.max(0.2, Math.min(zoom, 10.0)) }),
  setRotation: (angle) => set({ rotation: ((angle % 360) + 360) % 360 }),
  setPanOffset: (panOffset) => set({ panOffset }),
  resetMapTransform: () => set({ zoom: 1.0, rotation: 0, panOffset: { x: 0, y: 0 } }),

  setShowTranslation: (show) => set({ showTranslation: show }),
  setTranslationFrame: (frame) => set({ translationFrame: frame }),
  setShowComplementStrand: (show) => set({ showComplementStrand: show }),
  setNucleotidesPerRow: (n) => set({ nucleotidesPerRow: n }),

  // Restriction actions
  loadEnzymesCatalog: async () => {
    try {
      const scope = get().enzymeCatalogScope;
      const data = await dnaApi.listEnzymes(scope);
      set({ availableEnzymes: data.enzymes });
    } catch (e) {
      console.warn('Failed to load enzymes catalog from server', e);
    }
  },

  setEnzymeCatalogScope: async (scope) => {
    set({ enzymeCatalogScope: scope });
    await get().loadEnzymesCatalog();
    await get().runRestrictionAnalysis();
  },

  runRestrictionAnalysis: async () => {
    const { activePlasmidId, plasmids, enzymeCatalogScope } = get();
    const curr = plasmids.find(p => p.id === activePlasmidId);
    if (!curr || !curr.sequence) return;

    set({ isAnalyzingEnzymes: true });
    try {
      const res = await dnaApi.analyzeRestriction(curr.sequence, curr.topology, undefined, enzymeCatalogScope);
      set({ restrictionResult: res, isAnalyzingEnzymes: false });
    } catch (e) {
      console.warn('Restriction analysis error', e);
      set({ isAnalyzingEnzymes: false });
    }
  },

  toggleShowRestrictionSites: () => set((state) => ({ showRestrictionSites: !state.showRestrictionSites })),
  setRestrictionFilterMode: (mode) => set({ restrictionFilterMode: mode }),

  toggleEnzymeSelection: (name) => set((state) => {
    const current = state.selectedEnzymesForDigest;
    const next = current.includes(name)
      ? current.filter(e => e !== name)
      : [...current, name];
    return { selectedEnzymesForDigest: next };
  }),

  setSelectedEnzymes: (names) => set({ selectedEnzymesForDigest: names }),
  clearEnzymeSelection: () => set({ selectedEnzymesForDigest: [] }),

  runDigestion: async () => {
    const { activePlasmidId, plasmids, selectedEnzymesForDigest, gelLadderType, gelPercentage } = get();
    const curr = plasmids.find(p => p.id === activePlasmidId);
    if (!curr || !curr.sequence || selectedEnzymesForDigest.length === 0) return;

    set({ isDigesting: true });
    try {
      const res = await dnaApi.simulateDigestion(
        curr.sequence,
        curr.topology,
        selectedEnzymesForDigest,
        gelLadderType,
        gelPercentage
      );
      set({ digestionResult: res, isDigesting: false });
    } catch (e: any) {
      alert(`Digestion error: ${e.message}`);
      set({ isDigesting: false });
    }
  },

  setGelLadderType: (ladder) => {
    set({ gelLadderType: ladder });
    get().runDigestion();
  },

  setGelPercentage: (pct) => {
    set({ gelPercentage: pct });
    get().runDigestion();
  },

  // Primer Design & PCR Actions
  setForwardPrimer: (name, seq) => set({ primerForwardName: name, primerForwardSeq: seq, primerError: null }),
  setReversePrimer: (name, seq) => set({ primerReverseName: name, primerReverseSeq: seq, primerError: null }),
  swapPrimers: () => set((state) => ({
    primerForwardName: state.primerReverseName,
    primerForwardSeq: state.primerReverseSeq,
    primerReverseName: state.primerForwardName,
    primerReverseSeq: state.primerForwardSeq,
  })),
  setPrimerSaltPreset: (preset) => set({ primerSaltPreset: preset }),
  toggleShowPrimerBindings: () => set((state) => ({ showPrimerBindings: !state.showPrimerBindings })),
  clearPrimerResults: () => set({ primerDesignResult: null, pcrResult: null, primerBindingSites: [], primerError: null }),

  // Virtual Cloning & Assembly Actions
  setAssemblyResult: (assemblyResult) => set({ assemblyResult }),
  setAssemblyError: (assemblyError) => set({ assemblyError }),

  commitAssemblyProduct: async (product, customName) => {
    const finalName = customName?.trim() || product.name;
    try {
      const doc = await dnaApi.commitAssemblyProduct({
        name: finalName,
        sequence: product.sequence,
        topology: product.topology,
        method: product.method,
        parent_names: product.parent_names,
        features: product.features,
      });
      set((state) => ({
        plasmids: [doc, ...state.plasmids.filter((p) => p.id !== doc.id)],
        plasmidSummaries: [
          {
            id: doc.id,
            name: doc.name,
            description: doc.description,
            topology: doc.topology,
            length: doc.length,
            feature_count: doc.features.length,
            source_format: product.method,
          },
          ...state.plasmidSummaries.filter((s) => s.id !== doc.id),
        ],
        totalPlasmidsInDb: state.totalPlasmidsInDb + (state.plasmidSummaries.some((s) => s.id === doc.id) ? 0 : 1),
        activePlasmidId: doc.id,
        activeView: doc.topology === 'circular' ? 'circular' : 'linear',
        selection: null,
        selectedFeatureId: null,
        assemblyResult: null,
      }));
      get().runRestrictionAnalysis();
      await get().loadCloningHistory(doc.id);
    } catch (e: any) {
      set({ assemblyError: e.message || 'Failed to save recombinant construct.' });
    }
  },

  loadCloningHistory: async (plasmidId) => {
    const id = plasmidId || get().activePlasmidId;
    if (!id) return;
    try {
      const res = await dnaApi.getCloningHistory(id);
      set({ cloningHistory: res.history });
    } catch {
      set({ cloningHistory: [] });
    }
  },

  runPrimerDesign: async (opts = {}) => {
    const { activePlasmidId, plasmids, primerSaltPreset } = get();
    const curr = plasmids.find((p) => p.id === activePlasmidId);
    if (!curr || !curr.sequence) return;

    const SALT_MAP = {
      standard: { mv_conc: 50, dv_conc: 1.5, dntp_conc: 0.6, dna_conc: 50 },
      taq: { mv_conc: 50, dv_conc: 1.5, dntp_conc: 0.2, dna_conc: 50 },
      phusion: { mv_conc: 50, dv_conc: 1.5, dntp_conc: 0.2, dna_conc: 500 },
      q5: { mv_conc: 50, dv_conc: 2.0, dntp_conc: 0.2, dna_conc: 500 },
    };

    set({ isDesigningPrimers: true, primerError: null });
    try {
      const res = await dnaApi.designPrimers({
        sequence: curr.sequence,
        topology: curr.topology,
        ...SALT_MAP[primerSaltPreset],
        ...opts,
      });
      set({ primerDesignResult: res, isDesigningPrimers: false });
      // Automatically show top designed pair bindings on map for immediate visual feedback
      if (res.pairs.length > 0) {
        const top = res.pairs[0];
        const previewSites: PrimerBindingSite[] = [];
        if (top.forward.start && top.forward.end) {
          previewSites.push({
            name: top.forward.name,
            strand: 1,
            start: top.forward.start,
            end: top.forward.end,
            spans_origin: top.forward.start > top.forward.end,
            full_sequence: top.forward.sequence,
            anneal_sequence: top.forward.sequence,
            tail_5prime: '',
            anneal_length: top.forward.length,
            mismatches: 0,
            anneal_tm_c: top.forward.tm_c,
            gc_percent: top.forward.gc_percent,
            is_exact_full: true,
          });
        }
        if (top.reverse.start && top.reverse.end) {
          previewSites.push({
            name: top.reverse.name,
            strand: -1,
            start: top.reverse.start,
            end: top.reverse.end,
            spans_origin: top.reverse.start > top.reverse.end,
            full_sequence: top.reverse.sequence,
            anneal_sequence: top.reverse.sequence,
            tail_5prime: '',
            anneal_length: top.reverse.length,
            mismatches: 0,
            anneal_tm_c: top.reverse.tm_c,
            gc_percent: top.reverse.gc_percent,
            is_exact_full: true,
          });
        }
        set({ primerBindingSites: previewSites, showPrimerBindings: true });
      }
    } catch (e: any) {
      set({ primerError: e.message || 'Primer design failed', isDesigningPrimers: false });
    }
  },

  runPcrSimulation: async (opts = {}) => {
    const {
      activePlasmidId,
      plasmids,
      primerForwardSeq,
      primerReverseSeq,
      primerForwardName,
      primerReverseName,
      primerSaltPreset,
      gelLadderType,
      gelPercentage,
    } = get();
    const curr = plasmids.find((p) => p.id === activePlasmidId);
    if (!curr || !curr.sequence) return;
    if (!primerForwardSeq.trim() || !primerReverseSeq.trim()) {
      set({ primerError: 'Enter both Forward and Reverse primer sequences.' });
      return;
    }

    const SALT_MAP = {
      standard: { mv_conc: 50, dv_conc: 1.5, dntp_conc: 0.6, dna_conc: 50 },
      taq: { mv_conc: 50, dv_conc: 1.5, dntp_conc: 0.2, dna_conc: 50 },
      phusion: { mv_conc: 50, dv_conc: 1.5, dntp_conc: 0.2, dna_conc: 500 },
      q5: { mv_conc: 50, dv_conc: 2.0, dntp_conc: 0.2, dna_conc: 500 },
    };

    set({ isSimulatingPcr: true, primerError: null });
    try {
      const res = await dnaApi.simulatePcr({
        sequence: curr.sequence,
        topology: curr.topology,
        forward_primer: primerForwardSeq,
        reverse_primer: primerReverseSeq,
        forward_name: primerForwardName || 'Forward',
        reverse_name: primerReverseName || 'Reverse',
        plasmid_id: curr.id,
        features: curr.features,
        ladder_type: opts.ladder_type || gelLadderType,
        gel_percentage: opts.gel_percentage || gelPercentage,
        min_anneal_len: opts.min_anneal_len ?? 15,
        max_mismatches: opts.max_mismatches ?? 0,
        ...SALT_MAP[primerSaltPreset],
      });
      set({
        pcrResult: res,
        primerBindingSites: res.binding_sites,
        showPrimerBindings: true,
        isSimulatingPcr: false,
      });
    } catch (e: any) {
      set({ primerError: e.message || 'PCR simulation failed', isSimulatingPcr: false });
    }
  },

  loadDesignedPairIntoPcr: async (pairIndex) => {
    const pair = get().primerDesignResult?.pairs.find((p) => p.index === pairIndex);
    if (!pair) return;
    set({
      primerForwardName: pair.forward.name,
      primerForwardSeq: pair.forward.sequence,
      primerReverseName: pair.reverse.name,
      primerReverseSeq: pair.reverse.sequence,
    });
    await get().runPcrSimulation();
  },

  savePrimerAsFeature: async (name, seq, start, end, strand, tm_c, gc_percent) => {
    const { activePlasmidId, plasmids, undoStack } = get();
    const curr = plasmids.find((p) => p.id === activePlasmidId);
    if (!curr) return;

    const newUndo = [...undoStack, JSON.parse(JSON.stringify(curr))];
    try {
      const updated = await dnaApi.savePrimerToPlasmid(activePlasmidId, {
        name,
        primer_sequence: seq,
        start,
        end,
        strand,
        tm_c,
        gc_percent,
      });
      set((state) => ({
        plasmids: state.plasmids.map((p) => (p.id === activePlasmidId ? updated : p)),
        undoStack: newUndo,
        redoStack: [],
      }));
    } catch (e: any) {
      alert(`Failed to save primer feature: ${e.message}`);
    }
  },

  createDocumentFromAmplicon: async (product, customName) => {
    const { activePlasmidId, plasmids } = get();
    const curr = plasmids.find((p) => p.id === activePlasmidId);
    const name = customName || `${curr?.name || 'Template'}_PCR_${product.length}bp`;
    try {
      const doc = await dnaApi.exportAmpliconAsDocument({
        name,
        sequence: product.sequence,
        description: `PCR amplicon from ${curr?.name || 'template'} (${product.template_start}..${product.template_end}, ${product.length} bp)`,
        features: product.preserved_features,
      });
      set((state) => ({
        plasmids: [doc, ...state.plasmids.filter((p) => p.id !== doc.id)],
        plasmidSummaries: [
          {
            id: doc.id,
            name: doc.name,
            description: doc.description,
            topology: doc.topology,
            length: doc.length,
            feature_count: doc.features.length,
            source_format: 'PCR Simulation',
          },
          ...state.plasmidSummaries.filter((s) => s.id !== doc.id),
        ],
        totalPlasmidsInDb: state.totalPlasmidsInDb + (state.plasmidSummaries.some((s) => s.id === doc.id) ? 0 : 1),
        activePlasmidId: doc.id,
        activeView: 'linear',
        selection: null,
        selectedFeatureId: null,
        pcrResult: null,
        primerDesignResult: null,
        primerBindingSites: [],
      }));
      get().runRestrictionAnalysis();
    } catch (e: any) {
      alert(`Failed to create amplicon document: ${e.message}`);
    }
  },

  insertSequence: async (pos, insertDna) => {
    const { activePlasmidId, plasmids, undoStack } = get();
    const curr = plasmids.find(p => p.id === activePlasmidId);
    if (!curr) return;

    // Save for undo
    const newUndo = [...undoStack, JSON.parse(JSON.stringify(curr))];

    try {
      const updated = await dnaApi.insertNucleotides(activePlasmidId, pos, insertDna);
      set((state) => ({
        plasmids: state.plasmids.map(p => p.id === activePlasmidId ? updated : p),
        undoStack: newUndo,
        redoStack: [],
        caretPosition: pos + insertDna.length,
        selection: null,
      }));
      get().runRestrictionAnalysis();
    } catch {
      // Local fallback
      const clean = sanitizeDna(insertDna);
      if (!clean) return;
      const original = curr.sequence;
      const index = Math.max(0, Math.min(pos - 1, original.length));
      const newSeq = original.slice(0, index) + clean + original.slice(index);
      const shift = clean.length;

      const shiftedFeatures: Feature[] = curr.features.map(f => {
        if (f.start > pos - 1) {
          return { ...f, start: f.start + shift, end: f.end + shift };
        } else if (f.end >= pos - 1) {
          return { ...f, end: f.end + shift };
        }
        return f;
      });

      const updated: PlasmidDocument = {
        ...curr,
        sequence: newSeq,
        length: newSeq.length,
        features: shiftedFeatures,
        stats: calculateLocalStats(newSeq),
      };

      set((state) => ({
        plasmids: state.plasmids.map(p => p.id === activePlasmidId ? updated : p),
        undoStack: newUndo,
        redoStack: [],
        caretPosition: pos + shift,
        selection: null,
      }));
      get().runRestrictionAnalysis();
    }
  },

  deleteSequence: async (start, end) => {
    const { activePlasmidId, plasmids, undoStack } = get();
    const curr = plasmids.find(p => p.id === activePlasmidId);
    if (!curr) return;

    const newUndo = [...undoStack, JSON.parse(JSON.stringify(curr))];

    try {
      const updated = await dnaApi.deleteNucleotides(activePlasmidId, start, end);
      set((state) => ({
        plasmids: state.plasmids.map(p => p.id === activePlasmidId ? updated : p),
        undoStack: newUndo,
        redoStack: [],
        caretPosition: Math.max(1, start),
        selection: null,
      }));
      get().runRestrictionAnalysis();
    } catch {
      // Local fallback
      const original = curr.sequence;
      const delLen = end - start + 1;
      const newSeq = original.slice(0, start - 1) + original.slice(end);

      const shiftedFeatures: Feature[] = [];
      for (const f of curr.features) {
        if (f.end < start) {
          shiftedFeatures.push(f);
        } else if (f.start > end) {
          shiftedFeatures.push({ ...f, start: f.start - delLen, end: f.end - delLen });
        } else if (f.start >= start && f.end <= end) {
          // Feature completely deleted
          continue;
        } else if (f.start < start && f.end > end) {
          // Feature truncated from inside
          shiftedFeatures.push({ ...f, end: f.end - delLen });
        } else if (f.start < start && f.end <= end) {
          shiftedFeatures.push({ ...f, end: start - 1 });
        } else if (f.start >= start && f.end > end) {
          shiftedFeatures.push({ ...f, start, end: f.end - delLen });
        }
      }

      const updated: PlasmidDocument = {
        ...curr,
        sequence: newSeq,
        length: newSeq.length,
        features: shiftedFeatures,
        stats: calculateLocalStats(newSeq),
      };

      set((state) => ({
        plasmids: state.plasmids.map(p => p.id === activePlasmidId ? updated : p),
        undoStack: newUndo,
        redoStack: [],
        caretPosition: Math.max(1, start),
        selection: null,
      }));
      get().runRestrictionAnalysis();
    }
  },

  replaceSequence: async (start, end, replacementDna) => {
    const { activePlasmidId, plasmids, undoStack } = get();
    const curr = plasmids.find(p => p.id === activePlasmidId);
    if (!curr) return;

    const newUndo = [...undoStack, JSON.parse(JSON.stringify(curr))];

    try {
      const updated = await dnaApi.replaceNucleotides(activePlasmidId, start, end, replacementDna);
      set((state) => ({
        plasmids: state.plasmids.map(p => p.id === activePlasmidId ? updated : p),
        undoStack: newUndo,
        redoStack: [],
        selection: null,
      }));
      get().runRestrictionAnalysis();
    } catch {
      const clean = sanitizeDna(replacementDna);
      const original = curr.sequence;
      const oldLen = end - start + 1;
      const newLen = clean.length;
      const delta = newLen - oldLen;

      const newSeq = original.slice(0, start - 1) + clean + original.slice(end);

      const shiftedFeatures: Feature[] = curr.features.map(f => {
        if (f.start > end) {
          return { ...f, start: f.start + delta, end: f.end + delta };
        }
        return f;
      });

      const updated: PlasmidDocument = {
        ...curr,
        sequence: newSeq,
        length: newSeq.length,
        features: shiftedFeatures,
        stats: calculateLocalStats(newSeq),
      };

      set((state) => ({
        plasmids: state.plasmids.map(p => p.id === activePlasmidId ? updated : p),
        undoStack: newUndo,
        redoStack: [],
        selection: null,
      }));
      get().runRestrictionAnalysis();
    }
  },

  reverseComplementSequence: async () => {
    const { activePlasmidId, plasmids, selection, undoStack } = get();
    const curr = plasmids.find(p => p.id === activePlasmidId);
    if (!curr) return;

    const newUndo = [...undoStack, JSON.parse(JSON.stringify(curr))];

    try {
      const updated = await dnaApi.transformSequence(
        activePlasmidId,
        'reverse_complement',
        selection?.start,
        selection?.end
      );
      set((state) => ({
        plasmids: state.plasmids.map(p => p.id === activePlasmidId ? updated : p),
        undoStack: newUndo,
        redoStack: [],
      }));
      get().runRestrictionAnalysis();
    } catch {
      // Local fallback
      let newSeq = curr.sequence;
      if (!selection) {
        newSeq = reverseComplement(curr.sequence);
      } else {
        const sub = curr.sequence.slice(selection.start - 1, selection.end);
        newSeq = curr.sequence.slice(0, selection.start - 1) + reverseComplement(sub) + curr.sequence.slice(selection.end);
      }

      const updated: PlasmidDocument = {
        ...curr,
        sequence: newSeq,
        stats: calculateLocalStats(newSeq),
      };

      set((state) => ({
        plasmids: state.plasmids.map(p => p.id === activePlasmidId ? updated : p),
        undoStack: newUndo,
        redoStack: [],
      }));
      get().runRestrictionAnalysis();
    }
  },

  complementSequence: async () => {
    const { activePlasmidId, plasmids, selection, undoStack } = get();
    const curr = plasmids.find(p => p.id === activePlasmidId);
    if (!curr) return;

    const newUndo = [...undoStack, JSON.parse(JSON.stringify(curr))];

    try {
      const updated = await dnaApi.transformSequence(
        activePlasmidId,
        'complement',
        selection?.start,
        selection?.end
      );
      set((state) => ({
        plasmids: state.plasmids.map(p => p.id === activePlasmidId ? updated : p),
        undoStack: newUndo,
        redoStack: [],
      }));
      get().runRestrictionAnalysis();
    } catch {
      let newSeq = curr.sequence;
      if (!selection) {
        newSeq = complement(curr.sequence);
      } else {
        const sub = curr.sequence.slice(selection.start - 1, selection.end);
        newSeq = curr.sequence.slice(0, selection.start - 1) + complement(sub) + curr.sequence.slice(selection.end);
      }

      const updated: PlasmidDocument = {
        ...curr,
        sequence: newSeq,
        stats: calculateLocalStats(newSeq),
      };

      set((state) => ({
        plasmids: state.plasmids.map(p => p.id === activePlasmidId ? updated : p),
        undoStack: newUndo,
        redoStack: [],
      }));
      get().runRestrictionAnalysis();
    }
  },

  addFeature: async (feat) => {
    const { activePlasmidId, plasmids, undoStack } = get();
    const curr = plasmids.find(p => p.id === activePlasmidId);
    if (!curr) return;

    const newUndo = [...undoStack, JSON.parse(JSON.stringify(curr))];

    try {
      const updated = await dnaApi.addFeature(activePlasmidId, feat);
      set((state) => ({
        plasmids: state.plasmids.map(p => p.id === activePlasmidId ? updated : p),
        undoStack: newUndo,
        redoStack: [],
      }));
    } catch {
      const newFeature: Feature = {
        ...feat,
        id: `feat_${Date.now()}_${Math.random().toString(36).substring(2, 7)}`,
      };
      const updated: PlasmidDocument = {
        ...curr,
        features: [...curr.features, newFeature],
      };
      set((state) => ({
        plasmids: state.plasmids.map(p => p.id === activePlasmidId ? updated : p),
        undoStack: newUndo,
        redoStack: [],
      }));
    }
  },

  updateFeature: async (featId, updates) => {
    const { activePlasmidId, plasmids, undoStack } = get();
    const curr = plasmids.find(p => p.id === activePlasmidId);
    if (!curr) return;

    const newUndo = [...undoStack, JSON.parse(JSON.stringify(curr))];

    try {
      const updated = await dnaApi.updateFeature(activePlasmidId, featId, updates);
      set((state) => ({
        plasmids: state.plasmids.map(p => p.id === activePlasmidId ? updated : p),
        undoStack: newUndo,
        redoStack: [],
      }));
    } catch {
      const updated: PlasmidDocument = {
        ...curr,
        features: curr.features.map(f => f.id === featId ? { ...f, ...updates } : f),
      };
      set((state) => ({
        plasmids: state.plasmids.map(p => p.id === activePlasmidId ? updated : p),
        undoStack: newUndo,
        redoStack: [],
      }));
    }
  },

  deleteFeature: async (featId) => {
    const { activePlasmidId, plasmids, undoStack } = get();
    const curr = plasmids.find(p => p.id === activePlasmidId);
    if (!curr) return;

    const newUndo = [...undoStack, JSON.parse(JSON.stringify(curr))];

    try {
      const updated = await dnaApi.deleteFeature(activePlasmidId, featId);
      set((state) => ({
        plasmids: state.plasmids.map(p => p.id === activePlasmidId ? updated : p),
        undoStack: newUndo,
        redoStack: [],
        selectedFeatureId: null,
      }));
    } catch {
      const updated: PlasmidDocument = {
        ...curr,
        features: curr.features.filter(f => f.id !== featId),
      };
      set((state) => ({
        plasmids: state.plasmids.map(p => p.id === activePlasmidId ? updated : p),
        undoStack: newUndo,
        redoStack: [],
        selectedFeatureId: null,
      }));
    }
  },

  openSearch: () => set({ searchOpen: true }),
  closeSearch: () => set({ searchOpen: false, searchMatches: [], searchIndex: 0 }),

  setSearchQuery: (query, matchRevComp = true) => {
    const { activePlasmidId, plasmids } = get();
    const curr = plasmids.find(p => p.id === activePlasmidId);
    if (!curr || !query.trim()) {
      set({ searchQuery: query, searchMatches: [], searchIndex: 0 });
      return;
    }

    const cleanQuery = query.toUpperCase().trim();
    const seq = curr.sequence.toUpperCase();
    const matches: SearchMatch[] = [];

    // Sense search
    let pos = seq.indexOf(cleanQuery);
    while (pos !== -1) {
      matches.push({
        start: pos + 1,
        end: pos + cleanQuery.length,
        strand: 1,
        matched_sequence: cleanQuery,
      });
      pos = seq.indexOf(cleanQuery, pos + 1);
    }

    // Antisense search
    if (matchRevComp) {
      const rcQuery = reverseComplement(cleanQuery);
      if (rcQuery !== cleanQuery) {
        let rcPos = seq.indexOf(rcQuery);
        while (rcPos !== -1) {
          matches.push({
            start: rcPos + 1,
            end: rcPos + rcQuery.length,
            strand: -1,
            matched_sequence: rcQuery,
          });
          rcPos = seq.indexOf(rcQuery, rcPos + 1);
        }
      }
    }

    matches.sort((a, b) => a.start - b.start);

    set({
      searchQuery: query,
      searchMatches: matches,
      searchIndex: matches.length > 0 ? 0 : 0,
      searchMatchRevComp: matchRevComp,
    });

    if (matches.length > 0) {
      set({
        selection: { start: matches[0].start, end: matches[0].end },
        caretPosition: matches[0].start,
      });
    }
  },

  nextMatch: () => {
    const { searchMatches, searchIndex } = get();
    if (searchMatches.length === 0) return;
    const nextIdx = (searchIndex + 1) % searchMatches.length;
    const m = searchMatches[nextIdx];
    set({
      searchIndex: nextIdx,
      selection: { start: m.start, end: m.end },
      caretPosition: m.start,
    });
  },

  prevMatch: () => {
    const { searchMatches, searchIndex } = get();
    if (searchMatches.length === 0) return;
    const prevIdx = (searchIndex - 1 + searchMatches.length) % searchMatches.length;
    const m = searchMatches[prevIdx];
    set({
      searchIndex: prevIdx,
      selection: { start: m.start, end: m.end },
      caretPosition: m.start,
    });
  },

  createPlasmid: async (name, seq, topology = 'circular') => {
    const cleanSeq = sanitizeDna(seq);
    const docData: Partial<PlasmidDocument> = {
      name,
      sequence: cleanSeq,
      topology,
      length: cleanSeq.length,
      features: [],
    };

    try {
      const created = await dnaApi.createPlasmid(docData);
      set((state) => ({
        plasmids: [...state.plasmids, created],
        activePlasmidId: created.id,
      }));
      get().runRestrictionAnalysis();
    } catch {
      const localDoc: PlasmidDocument = {
        id: `plasmid_${Date.now()}`,
        name,
        topology,
        sequence: cleanSeq,
        length: cleanSeq.length,
        features: [],
        stats: calculateLocalStats(cleanSeq),
      };
      set((state) => ({
        plasmids: [...state.plasmids, localDoc],
        activePlasmidId: localDoc.id,
      }));
      get().runRestrictionAnalysis();
    }
  },

  importFile: async (file) => {
    try {
      const doc = await dnaApi.importFile(file);
      set((state) => {
        const exists = state.plasmids.some(p => p.id === doc.id);
        return {
          plasmids: exists ? state.plasmids.map(p => p.id === doc.id ? doc : p) : [...state.plasmids, doc],
          activePlasmidId: doc.id,
        };
      });
      get().runRestrictionAnalysis();
    } catch (err: any) {
      alert(`Import error: ${err.message}`);
    }
  },

  importText: async (content, format) => {
    try {
      const doc = await dnaApi.importText(content, format);
      set((state) => {
        const exists = state.plasmids.some(p => p.id === doc.id);
        return {
          plasmids: exists ? state.plasmids.map(p => p.id === doc.id ? doc : p) : [...state.plasmids, doc],
          activePlasmidId: doc.id,
        };
      });
      get().runRestrictionAnalysis();
    } catch (err: any) {
      alert(`Import error: ${err.message}`);
    }
  },

  fetchFromNcbi: async (accession) => {
    try {
      const doc = await dnaApi.fetchNcbiAccession(accession);
      set((state) => {
        const exists = state.plasmids.some(p => p.id === doc.id);
        return {
          plasmids: exists ? state.plasmids.map(p => p.id === doc.id ? doc : p) : [...state.plasmids, doc],
          activePlasmidId: doc.id,
        };
      });
      get().runRestrictionAnalysis();
    } catch (err: any) {
      alert(`NCBI Accession Fetch Error: ${err.message}`);
    }
  },

  deleteActivePlasmid: () => {
    const { activePlasmidId, plasmids, plasmidSummaries, totalPlasmidsInDb } = get();
    if (plasmidSummaries.length <= 1 && plasmids.length <= 1) {
      alert('Cannot delete the last remaining plasmid.');
      return;
    }
    dnaApi.deletePlasmid(activePlasmidId).catch(() => {});
    const remainingSummaries = plasmidSummaries.filter((p) => p.id !== activePlasmidId);
    const remainingDocs = plasmids.filter((p) => p.id !== activePlasmidId);
    const nextId = remainingSummaries[0]?.id || remainingDocs[0]?.id;
    set({
      plasmids: remainingDocs,
      plasmidSummaries: remainingSummaries,
      totalPlasmidsInDb: Math.max(0, totalPlasmidsInDb - 1),
      selection: null,
      selectedFeatureId: null,
    });
    if (nextId) {
      get().setActivePlasmidId(nextId);
    }
  },

  undo: () => {
    const { activePlasmidId, plasmids, undoStack, redoStack } = get();
    if (undoStack.length === 0) return;
    const curr = plasmids.find(p => p.id === activePlasmidId);
    if (!curr) return;

    const prev = undoStack[undoStack.length - 1];
    set({
      plasmids: plasmids.map(p => p.id === activePlasmidId ? prev : p),
      undoStack: undoStack.slice(0, -1),
      redoStack: [...redoStack, curr],
    });
    get().runRestrictionAnalysis();
  },

  redo: () => {
    const { activePlasmidId, plasmids, undoStack, redoStack } = get();
    if (redoStack.length === 0) return;
    const curr = plasmids.find(p => p.id === activePlasmidId);
    if (!curr) return;

    const next = redoStack[redoStack.length - 1];
    set({
      plasmids: plasmids.map(p => p.id === activePlasmidId ? next : p),
      redoStack: redoStack.slice(0, -1),
      undoStack: [...undoStack, curr],
    });
    get().runRestrictionAnalysis();
  },
}));
