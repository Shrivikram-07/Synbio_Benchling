import { Feature, SequenceStats } from '../types/dna';

const COMPLEMENT_MAP: Record<string, string> = {
  A: 'T', T: 'A', G: 'C', C: 'G',
  U: 'A', R: 'Y', Y: 'R', S: 'S',
  W: 'W', K: 'M', M: 'K', B: 'V',
  D: 'H', H: 'D', V: 'B', N: 'N',
  a: 't', t: 'a', g: 'c', c: 'g',
};

const CODON_TABLE: Record<string, string> = {
  TTT: 'F', TTC: 'F', TTA: 'L', TTG: 'L',
  TCT: 'S', TCC: 'S', TCA: 'S', TCG: 'S',
  TAT: 'Y', TAC: 'Y', TAA: '*', TAG: '*',
  TGT: 'C', TGC: 'C', TGA: '*', TGG: 'W',
  CTT: 'L', CTC: 'L', CTA: 'L', CTG: 'L',
  CCT: 'P', CCC: 'P', CCA: 'P', CCG: 'P',
  CAT: 'H', CAC: 'H', CAA: 'Q', CAG: 'Q',
  CGT: 'R', CGC: 'R', CGA: 'R', CGG: 'R',
  ATT: 'I', ATC: 'I', ATA: 'I', ATG: 'M',
  ACT: 'T', ACC: 'T', ACA: 'T', ACG: 'T',
  AAT: 'N', AAC: 'N', AAA: 'K', AAG: 'K',
  AGT: 'S', AGC: 'S', AGA: 'R', AGG: 'R',
  GTT: 'V', GTC: 'V', GTA: 'V', GTG: 'V',
  GCT: 'A', GCC: 'A', GCA: 'A', GCG: 'A',
  GAT: 'D', GAC: 'D', GAA: 'E', GAG: 'E',
  GGT: 'G', GGC: 'G', GGA: 'G', GGG: 'G',
};

export function sanitizeDna(seq: string): string {
  return seq.replace(/[^A-Za-z]/g, '').toUpperCase();
}

export function reverseComplement(seq: string): string {
  const clean = sanitizeDna(seq);
  let res = '';
  for (let i = clean.length - 1; i >= 0; i--) {
    res += COMPLEMENT_MAP[clean[i]] || clean[i];
  }
  return res;
}

export function complement(seq: string): string {
  const clean = sanitizeDna(seq);
  let res = '';
  for (let i = 0; i < clean.length; i++) {
    res += COMPLEMENT_MAP[clean[i]] || clean[i];
  }
  return res;
}

export function calculateLocalStats(seq: string): SequenceStats {
  const clean = sanitizeDna(seq);
  const len = clean.length;
  const counts: Record<string, number> = { A: 0, C: 0, G: 0, T: 0, N: 0 };
  for (const ch of clean) {
    if (counts[ch] !== undefined) counts[ch]++;
    else counts.N = (counts.N || 0) + 1;
  }
  const known = counts.A + counts.C + counts.G + counts.T;
  const gc = known > 0 ? ((counts.G + counts.C) / known) * 100 : 0;
  const at = known > 0 ? ((counts.A + counts.T) / known) * 100 : 0;

  // Approximate Melting Temp (Tm)
  let tm = 0;
  if (len > 0) {
    if (len < 14) {
      tm = (counts.A + counts.T) * 2 + (counts.G + counts.C) * 4;
    } else {
      tm = 64.9 + (41 * (counts.G + counts.C - 16.4)) / len;
    }
  }

  // Molecular weight approx for dsDNA (average 650 g/mol per bp)
  const mw = len * 650.0;
  const extCoeff = (counts.A * 15200 + counts.C * 7050 + counts.G * 12010 + counts.T * 8400) * 0.9;

  return {
    length: len,
    gc_percent: Math.round(gc * 100) / 100,
    at_percent: Math.round(at * 100) / 100,
    melting_temp_c: Math.round(tm * 100) / 100,
    molecular_weight_da: Math.round(mw * 100) / 100,
    extinction_coefficient: Math.round(extCoeff * 100) / 100,
    counts,
    is_valid_dna: /^[ACGTUNRYWSKMBDHV]+$/.test(clean),
  };
}

export function translateCodon(codon: string): string {
  const c = codon.toUpperCase();
  return CODON_TABLE[c] || '?';
}

export function translateDna(seq: string, frame: number = 1): string {
  const clean = sanitizeDna(seq);
  const offset = Math.max(0, Math.min(frame - 1, 2));
  let protein = '';
  for (let i = offset; i + 3 <= clean.length; i += 3) {
    const codon = clean.slice(i, i + 3);
    protein += translateCodon(codon);
  }
  return protein;
}

/**
 * Assigns visual tracks/lanes to features so that overlapping features
 * are displayed on separate nested concentric rings or vertical rows.
 */
export function assignFeatureLanes(features: Feature[], totalLength: number): Feature[] {
  // Sort features by span length descending so larger features sit on primary track
  const sorted = [...features].map(f => ({ ...f, lane: 0 }));
  
  // Track occupancies: map lane -> list of intervals [start, end]
  const lanes: Array<Array<{ start: number; end: number }>> = [];

  for (const feat of sorted) {
    let assignedLane = 0;
    while (true) {
      if (!lanes[assignedLane]) {
        lanes[assignedLane] = [];
      }
      
      // Check collision in this lane
      const collision = lanes[assignedLane].some(occ => {
        // Handle normal vs origin spanning
        return isIntervalOverlapping(feat.start, feat.end, occ.start, occ.end, totalLength);
      });

      if (!collision) {
        lanes[assignedLane].push({ start: feat.start, end: feat.end });
        feat.lane = assignedLane;
        break;
      }
      assignedLane++;
    }
  }

  return sorted;
}

function isIntervalOverlapping(
  s1: number, e1: number,
  s2: number, e2: number,
  totalLength: number
): boolean {
  // Standard non-origin-spanning check
  if (s1 <= e1 && s2 <= e2) {
    return Math.max(s1, s2) <= Math.min(e1, e2);
  }
  // If one of them spans the origin, split into two intervals and test
  const intervals1 = s1 <= e1 ? [{ s: s1, e: e1 }] : [{ s: s1, e: totalLength }, { s: 1, e: e1 }];
  const intervals2 = s2 <= e2 ? [{ s: s2, e: e2 }] : [{ s: s2, e: totalLength }, { s: 1, e: e2 }];

  for (const int1 of intervals1) {
    for (const int2 of intervals2) {
      if (Math.max(int1.s, int2.s) <= Math.min(int1.e, int2.e)) {
        return true;
      }
    }
  }
  return false;
}

/**
 * Formats base pair numbers with standard biological commas (e.g., 2,686 bp).
 */
export function formatBp(bp: number): string {
  return bp.toLocaleString('en-US');
}
