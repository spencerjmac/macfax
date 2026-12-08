// Schedule tab helpers (pure; no imports, so `node --test` can load this file directly).
// The game log API (/api/teams/{slug}/gamelog/) sends every rate in percentage points (48.4 = 48.4%).

export interface GameLogEntry {
  id: number;
  game_id: number | null;
  game_date: string;
  opponent_name: string;
  opponent_slug: string | null;
  opponent_is_d1: boolean | null;
  opponent_rank: number | null;
  quadrant: string | null;
  home_away: 'H' | 'A' | 'N' | string;
  went_to_ot: boolean | null;
  result: 'W' | 'L' | string | null;
  margin: number | null;
  pts: number;
  game_value: number | null;
  game_score: number | null;
  ortg: number | null;
  drtg: number | null;
  pace: number | null;
  efg_pct: number | null;
  opp_efg_pct: number | null;
  tov_pct: number | null;
  opp_tov_pct: number | null;
  orb_pct: number | null;
  opp_orb_pct: number | null;
  ftr: number | null;
  opp_ftr: number | null;
  fg2m: number | null;
  fg2a: number | null;
  fg2_pct: number | null;
  fg3m: number | null;
  fg3a: number | null;
  fg3_pct: number | null;
  ftm: number | null;
  fta: number | null;
  ft_pct: number | null;
  fg3_rate: number | null;
  ast_pct: number | null;
  stl_pct: number | null;
  blk_pct: number | null;
}

/** The game's page; null when the row has no game id. */
export function gameHref(g: Pick<GameLogEntry, 'game_id'>): string | null {
  return g.game_id != null ? `/ncaa/games/${g.game_id}` : null;
}

/** The table lists played games only: a row without a win or loss (not yet played, canceled) stays out. */
export function isPlayed(g: Pick<GameLogEntry, 'result'>): boolean {
  return g.result === 'W' || g.result === 'L';
}

/** Non-D1 opponent: the row is muted and left out of the team's averages. */
export function isNonD1(g: Pick<GameLogEntry, 'opponent_is_d1'>): boolean {
  return g.opponent_is_d1 === false;
}

/** "W 78-74", "L 61-70 OT"; the opponent's points are pts - margin. */
export function resultText(g: Pick<GameLogEntry, 'result' | 'pts' | 'margin' | 'went_to_ot'>): string {
  const opp = g.margin != null ? g.pts - g.margin : null;
  const score = opp != null ? `${g.pts}-${opp}` : `${g.pts}`;
  return `${g.result ?? ''} ${score}${g.went_to_ot ? ' OT' : ''}`.trim();
}

export const SITE_LABEL: Record<string, string> = { H: 'Home', A: 'Away', N: 'Neutral' };

/** Game value with a sign and two decimals: "+0.68", "-0.42"; "—" when missing. */
export function signed2(v: number | null | undefined): string {
  if (v == null || Number.isNaN(v)) return '—';
  const r = Number(v.toFixed(2));
  if (r === 0) return '0.00';
  return `${r > 0 ? '+' : ''}${r.toFixed(2)}`;
}

/** Game Score with a sign and one decimal: "+24.3", "-8.0"; "—" when missing (non-D1 opponent). */
export function signed1(v: number | null | undefined): string {
  if (v == null || Number.isNaN(v)) return '—';
  const r = Number(v.toFixed(1));
  if (r === 0) return '0.0';
  return `${r > 0 ? '+' : ''}${r.toFixed(1)}`;
}

/**
 * Where the Game Score shading is strongest, either side of 0. Measured once on the 11,502 D1 team-games of
 * 2025-26: 10th percentile -25.5, 90th +28.1; the scale is symmetric, so the cutoff is their average size.
 */
export const GAME_SCORE_CUTOFF = 26.8;

/**
 * Game Score as a 0-1 value for heatStyleFromPercentile: 0 -> 0.5 (no fill), +-cutoff or beyond -> 0.95 / 0.05
 * (strongest fill). Symmetric around 0; null when there is no Game Score.
 */
export function gameScorePercentile(v: number | null | undefined): number | null {
  if (v == null || Number.isNaN(v)) return null;
  return 0.5 + 0.45 * Math.max(-1, Math.min(1, v / GAME_SCORE_CUTOFF));
}

/** A rate already in points: "48.4"; "—" when missing. */
export function pts1(v: number | null | undefined): string {
  return v == null || Number.isNaN(v) ? '—' : v.toFixed(1);
}

/** "24-48" (made-attempted); "—" when there were no attempts on record. */
export function madeAttempted(made: number | null | undefined, att: number | null | undefined): string {
  return made == null || att == null ? '—' : `${made}-${att}`;
}

/** "11-28 (39.3)": made-attempted with the percentage; "—" when the counts are missing. */
export function shotLine(made: number | null | undefined, att: number | null | undefined, pct: number | null | undefined): string {
  return made == null || att == null ? '—' : `${madeAttempted(made, att)} (${pts1(pct)})`;
}

// ── Four Factors view: heat against the team's own average ────────────────────

export type FactorKey = 'efg_pct' | 'opp_efg_pct' | 'tov_pct' | 'opp_tov_pct' | 'orb_pct' | 'drb_pct' | 'ftr' | 'opp_ftr';

/** Which way is good for the team: a lower TOV% and a lower opponent eFG% are better. */
export const FACTOR_BETTER: Record<FactorKey, 'higher' | 'lower'> = {
  efg_pct: 'higher',
  opp_efg_pct: 'lower',
  tov_pct: 'lower',
  opp_tov_pct: 'higher', // forced turnovers
  orb_pct: 'higher',
  drb_pct: 'higher',     // 100 - opponent ORB%
  ftr: 'higher',
  opp_ftr: 'lower',
};

export function factorValue(g: GameLogEntry, key: FactorKey): number | null {
  if (key === 'drb_pct') return g.opp_orb_pct == null ? null : Math.round((100 - g.opp_orb_pct) * 10) / 10;
  const v = g[key];
  return v == null || Number.isNaN(v) ? null : v;
}

export interface FactorStats { mean: number; sd: number; n: number }

/** Mean and sample SD of one factor over the team's D1 games (non-D1 rows left out). */
export function factorStats(games: GameLogEntry[], key: FactorKey): FactorStats | null {
  const vals = games.filter((g) => !isNonD1(g)).map((g) => factorValue(g, key)).filter((v): v is number => v != null);
  const n = vals.length;
  if (n < 2) return null;
  const mean = vals.reduce((a, b) => a + b, 0) / n;
  const sd = Math.sqrt(vals.reduce((a, b) => a + (b - mean) ** 2, 0) / (n - 1));
  return { mean, sd, n };
}

/** Standard normal CDF (Abramowitz-Stegun 7.1.26 erf, |error| < 1.5e-7). */
export function normalCdf(z: number): number {
  const x = Math.abs(z) / Math.SQRT2;
  const t = 1 / (1 + 0.3275911 * x);
  const erf = 1 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * Math.exp(-x * x);
  return z >= 0 ? 0.5 * (1 + erf) : 0.5 * (1 - erf);
}

/** Minimum D1 games before a team's own average is worth shading against. */
export const MIN_HEAT_GAMES = 3;

/**
 * How good this game was against the team's own average, as a 0-1 "goodness percentile" for
 * heatStyleFromPercentile (1 = best): Φ(z) for higher-is-better, 1 - Φ(z) for lower-is-better, where
 * z = (value - mean) / sd over the team's D1 games. Null (no shading) for non-D1 rows, missing values,
 * fewer than MIN_HEAT_GAMES games, or no spread.
 */
export function factorPercentile(g: GameLogEntry, key: FactorKey, stats: FactorStats | null): number | null {
  const v = factorValue(g, key);
  if (v == null || isNonD1(g) || !stats || stats.n < MIN_HEAT_GAMES || !(stats.sd > 0)) return null;
  const p = normalCdf((v - stats.mean) / stats.sd);
  return FACTOR_BETTER[key] === 'higher' ? p : 1 - p;
}
