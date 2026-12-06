// Résumé tab helpers (pure; no imports, so `node --test` can load this file directly).
// Rows come from the game log API (/api/teams/{slug}/gamelog/).

export interface ResumeGame {
  game_id: number | null;
  game_date: string;
  opponent_name: string;
  opponent_rank: number | null;
  quadrant: string | null;
  home_away: 'H' | 'A' | 'N' | string;
  went_to_ot?: boolean | null;
  result: 'W' | 'L' | string | null;
  margin: number | null;
  pts: number;
  game_value: number | null;
}

export const QUADS = ['Q1', 'Q2', 'Q3', 'Q4'] as const;
export type Quad = (typeof QUADS)[number];
export type Site = 'H' | 'A' | 'N';
export const SITES: { id: Site; label: string }[] = [
  { id: 'H', label: 'Home' },
  { id: 'A', label: 'Away' },
  { id: 'N', label: 'Neutral' },
];

export interface Record2 { w: number; l: number }

/** A record counts a win or a loss and nothing else: a canceled, unplayed or unknown result is not a loss. */
export function isWin(g: Pick<ResumeGame, 'result'>): boolean {
  return g.result === 'W';
}
export function isLoss(g: Pick<ResumeGame, 'result'>): boolean {
  return g.result === 'L';
}
export function isDecided(g: Pick<ResumeGame, 'result'>): boolean {
  return isWin(g) || isLoss(g);
}

export function tally(games: Pick<ResumeGame, 'result'>[]): Record2 {
  let w = 0;
  let l = 0;
  for (const g of games) {
    if (isWin(g)) w++;
    else if (isLoss(g)) l++;
  }
  return { w, l };
}

/** "3–1" with an en dash, the form the quad headers use. */
export function recordText(r: Record2): string {
  return `${r.w}–${r.l}`;
}

function isQuad(q: string | null): q is Quad {
  return q === 'Q1' || q === 'Q2' || q === 'Q3' || q === 'Q4';
}

/** Best opponent first; no rank last; then the earlier game. */
function byOpponentRank(a: ResumeGame, b: ResumeGame): number {
  const ra = a.opponent_rank ?? Infinity;
  const rb = b.opponent_rank ?? Infinity;
  if (ra !== rb) return ra < rb ? -1 : 1;
  return a.game_date < b.game_date ? -1 : a.game_date > b.game_date ? 1 : 0;
}

/** A game that counts toward the résumé: decided (W or L) and placed in a quad. */
export function inQuad(g: ResumeGame): boolean {
  return isDecided(g) && isQuad(g.quadrant);
}

export interface Sheet {
  quads: Record<Quad, { record: Record2; games: ResumeGame[] }>;
  /** Decided games with no quad (an opponent without a D-I rank that season); in no record below. */
  unplaced: ResumeGame[];
  splits: Record<Site, Record2>;
  bestWins: ResumeGame[];
  worstLosses: ResumeGame[];
}

/** Best wins / worst losses: placed in a quad (so the opponent has a rank) and valued, by game value. */
export const LIST_SIZE = 5;

export function buildSheet(all: ResumeGame[]): Sheet {
  const decided = all.filter(isDecided);
  const quads = {} as Sheet['quads'];
  for (const q of QUADS) {
    const games = decided.filter((g) => g.quadrant === q).sort(byOpponentRank);
    quads[q] = { record: tally(games), games };
  }
  const splits = {} as Sheet['splits'];
  for (const s of SITES) splits[s.id] = tally(decided.filter((g) => g.home_away === s.id));
  const valued = decided.filter((g) => inQuad(g) && g.game_value != null && !Number.isNaN(g.game_value));
  const value = (g: ResumeGame) => g.game_value as number;
  return {
    quads,
    unplaced: decided.filter((g) => !isQuad(g.quadrant)).sort((a, b) => (a.game_date < b.game_date ? -1 : 1)),
    splits,
    bestWins: valued.filter(isWin).sort((a, b) => value(b) - value(a)).slice(0, LIST_SIZE),
    worstLosses: valued.filter(isLoss).sort((a, b) => value(a) - value(b)).slice(0, LIST_SIZE),
  };
}

/**
 * The NCAA NET as a labeled reference. The API carries no payload date: fetch_net_rankings only writes a NET
 * rank from a payload dated inside that season (Nov 1 - Apr 30) and a stale one was cleared, so a stored rank
 * is an in-season one and a missing or non-positive value means leave it out.
 */
export function netReference(netRank: number | null | undefined): number | null {
  return netRank != null && Number.isFinite(netRank) && netRank > 0 ? netRank : null;
}

/** Game value with a sign and two decimals ("+0.68", "-0.42"); "—" when missing. */
export function valueText(v: number | null | undefined): string {
  if (v == null || Number.isNaN(v)) return '—';
  const r = Number(v.toFixed(2));
  if (r === 0) return '0.00';
  return `${r > 0 ? '+' : ''}${r.toFixed(2)}`;
}

/** "W 78-74" / "L 61-70 OT" without the W/L letter: "78-74", the opponent's points are pts - margin. */
export function scoreText(g: Pick<ResumeGame, 'pts' | 'margin' | 'went_to_ot'>): string {
  const opp = g.margin != null ? g.pts - g.margin : null;
  return `${g.pts}${opp != null ? `-${opp}` : ''}${g.went_to_ot ? ' OT' : ''}`;
}

export const FOOTNOTE =
  "Quadrants use the Macfax rating rank with the NCAA's site-adjusted ranges, so lines near the cutoffs can differ from the committee's team sheets.";
