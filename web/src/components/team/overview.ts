// Overview tab helpers (pure; no imports, so `node --test` can load this file directly).
// Rows come from the game log API (/api/teams/{slug}/gamelog/) and the roster API (/api/team/{slug}/players/).

export interface OverviewGame {
  id?: number;
  game_id: number | null;
  game_date: string;
  opponent_name: string;
  opponent_rank: number | null;
  home_away: 'H' | 'A' | 'N' | string;
  went_to_ot?: boolean | null;
  result: 'W' | 'L' | string | null;
  margin: number | null;
  pts: number;
}

/** Recent Games: the last game as a headline, then this many chips before it. */
export const PREVIOUS_GAMES = 9;

/** Played games only (a win or a loss), newest first. */
export function playedNewestFirst<T extends OverviewGame>(log: T[]): T[] {
  return log
    .filter((g) => g.result === 'W' || g.result === 'L')
    .sort((a, b) => {
      if (a.game_date !== b.game_date) return a.game_date < b.game_date ? 1 : -1;
      return (b.id ?? b.game_id ?? 0) - (a.id ?? a.game_id ?? 0);
    });
}

export function recentGames<T extends OverviewGame>(log: T[]): { last: T | null; previous: T[] } {
  const played = playedNewestFirst(log);
  return { last: played[0] ?? null, previous: played.slice(1, 1 + PREVIOUS_GAMES) };
}

/** "78–74" with an en dash (the opponent's points are pts - margin), " OT" after an overtime game. */
export function scoreDash(g: Pick<OverviewGame, 'pts' | 'margin' | 'went_to_ot'>): string {
  const opp = g.margin != null ? g.pts - g.margin : null;
  return `${g.pts}${opp != null ? `–${opp}` : ''}${g.went_to_ot ? ' OT' : ''}`;
}

/** "vs USC", "at USC", "vs USC (N)": a neutral site says so, home and away are in the preposition. */
export function opponentText(g: Pick<OverviewGame, 'opponent_name' | 'home_away'>): string {
  if (g.home_away === 'A') return `at ${g.opponent_name}`;
  if (g.home_away === 'N') return `vs ${g.opponent_name} (N)`;
  return `vs ${g.opponent_name}`;
}

/** "W 78–74 vs USC (N)"; the date follows in the page ("· Nov 26"). */
export function headlineText(g: OverviewGame): string {
  return `${g.result} ${scoreDash(g)} ${opponentText(g)}`;
}

/** A marker position on a 0–100 track from a percentile (0–1); null when there is none. */
export function markerPercent(percentile: number | null | undefined): number | null {
  if (percentile == null || Number.isNaN(percentile)) return null;
  return Math.round(Math.max(0, Math.min(1, percentile)) * 1000) / 10;
}

/** Kill shot margin per game with a sign and two decimals ("+0.38"); "—" when there is none (before 2015). */
export function killShotText(v: number | null | undefined): string {
  if (v == null || Number.isNaN(v)) return '—';
  const r = Number(v.toFixed(2));
  if (r === 0) return '0.00';
  return `${r > 0 ? '+' : ''}${r.toFixed(2)}`;
}

/** Luck in wins above expectation, "+1.2"; "—" when missing. */
export function luckText(v: number | null | undefined): string {
  if (v == null || Number.isNaN(v)) return '—';
  const r = Number(v.toFixed(1));
  if (r === 0) return '0.0';
  return `${r > 0 ? '+' : ''}${r.toFixed(1)}`;
}

export interface TopPlayerRow {
  player_id: string;
  player_name: string;
  gp: number;
  mpg: number;
  bpr: number | null;
  obpr: number | null;
  dbpr: number | null;
  bpr_source?: string | null;
}

export const TOP_PLAYERS = 8;

/**
 * The Impact view's default pool on /ncaa/players, so the two agree: players over the minutes floor whose MPR
 * comes from lineup data (RAPM), none at all in a season with incomplete lineup data. In a box-MPR season
 * (2020-2024) every MPR is a box-score estimate and the pool is every player over the floor with one.
 * Heat shades against this pool.
 */
export function impactPool<T extends TopPlayerRow>(
  players: T[], minMinutes: number, lineupIncomplete: boolean, boxMpr = false,
): T[] {
  if (lineupIncomplete) return [];
  return players.filter((p) => p.mpg * p.gp >= minMinutes && (boxMpr || p.bpr_source === 'rapm') && p.bpr != null);
}

/** Top players by MPR, best first. */
export function topByMpr<T extends TopPlayerRow>(pool: T[], n = TOP_PLAYERS): T[] {
  return [...pool].sort((a, b) => (b.bpr as number) - (a.bpr as number)).slice(0, n);
}

export interface CheckLike {
  key: string;
  label: string;
  passed: boolean;
  active: boolean;
  valueDisplay: string;
  thresholdDisplay: string;
  inactiveReason?: string | null;
}

/** The compact Crystal Ball lists only what needs a look: active checks that failed, then inactive ones. */
export function checksToList<T extends CheckLike>(items: T[]): { failed: T[]; inactive: T[] } {
  return { failed: items.filter((c) => c.active && !c.passed), inactive: items.filter((c) => !c.active) };
}

/** What the pass count is scored on, after "13 / 13 · ": "current profile" or "Selection Sunday profile". */
export function basisText(basis: string): string {
  return basis === 'selection_sunday' ? 'Selection Sunday profile' : 'current profile';
}
