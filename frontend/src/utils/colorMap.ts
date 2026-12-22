// Cohesive Blue & Red scientific color palette tuned for pure white backgrounds
export const FEATURE_COLORS: Record<string, string> = {
  CDS: '#1d4ed8',              // Royal Cobalt Blue
  gene: '#2563eb',             // Vivid Blue
  promoter: '#dc2626',         // Crisp Crimson Red
  terminator: '#991b1b',       // Deep Ruby Red
  rep_origin: '#1e3a8a',       // Deep Navy Blue
  origin: '#1e3a8a',           // Deep Navy Blue
  ori: '#1e3a8a',              // Deep Navy Blue
  primer_bind: '#ef4444',      // Bright Coral Red
  restriction_site: '#be123c', // Ruby Rose
  misc_feature: '#3b82f6',     // Soft Azure Blue
  regulatory: '#b91c1c',       // Garnet Red
  enhancer: '#e11d48',         // Berry Red
  polyA_signal: '#9f1239',     // Dark Wine Red
  source: '#64748b',           // Cool Slate
};

export const FEATURE_TYPE_OPTIONS = [
  { value: 'CDS', label: 'CDS (Coding Sequence)', color: '#1d4ed8', desc: 'Protein-coding region' },
  { value: 'gene', label: 'Gene', color: '#2563eb', desc: 'Full gene locus' },
  { value: 'promoter', label: 'Promoter', color: '#dc2626', desc: 'Transcription initiation' },
  { value: 'terminator', label: 'Terminator', color: '#991b1b', desc: 'Transcription stop signal' },
  { value: 'rep_origin', label: 'Origin of Replication', color: '#1e3a8a', desc: 'Plasmid replication start' },
  { value: 'primer_bind', label: 'Primer Binding Site', color: '#ef4444', desc: 'PCR / sequencing primer' },
  { value: 'restriction_site', label: 'Restriction Site', color: '#be123c', desc: 'Enzyme recognition motif' },
  { value: 'regulatory', label: 'Regulatory Region', color: '#b91c1c', desc: 'Operator or enhancer element' },
  { value: 'misc_feature', label: 'Misc Feature', color: '#3b82f6', desc: 'MCS, tag, or custom region' },
];

// Map any legacy bright/low-contrast database color onto the harmonious blue & red palette
const LEGACY_TO_PALETTE: Record<string, string> = {
  '#f59e0b': '#dc2626', // old amber AmpR -> crisp crimson red
  '#eab308': '#ef4444', // old yellow -> bright red
  '#a855f7': '#1e3a8a', // old purple ori -> deep navy blue
  '#22c55e': '#dc2626', // old green promoter -> crimson red
  '#10b981': '#1d4ed8', // old emerald -> royal blue
  '#ec4899': '#be123c', // old pink -> ruby red
};

export function getFeatureColor(type: string, userColor?: string): string {
  if (userColor && userColor.trim().length > 0) {
    const low = userColor.trim().toLowerCase();
    if (LEGACY_TO_PALETTE[low]) return LEGACY_TO_PALETTE[low];
    return userColor;
  }
  return FEATURE_COLORS[type] || FEATURE_COLORS.misc_feature;
}

/** Return high-contrast ink color (#ffffff or #0f172a) for any hex fill. */
export function getContrastTextColor(hexColor: string): string {
  const clean = hexColor.replace('#', '');
  if (clean.length !== 6) return '#ffffff';
  const r = parseInt(clean.slice(0, 2), 16);
  const g = parseInt(clean.slice(2, 4), 16);
  const b = parseInt(clean.slice(4, 6), 16);
  const luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255;
  return luminance > 0.62 ? '#0f172a' : '#ffffff';
}

export function getFeatureTypeDescription(type: string): string {
  const found = FEATURE_TYPE_OPTIONS.find((o) => o.value === type);
  return found?.desc || 'Annotated sequence feature';
}
