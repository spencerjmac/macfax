// League-relative heat for a team's roster (pure; no imports, so `node --test` can load this file directly).
// The roster API sends bpr/obpr/dbpr_percentile: the player's place among all D-I players over the Auto minutes
// floor with lineup-rated MPR (the /ncaa/players Impact pool). Players outside that pool, and every player in
// 2015-2019, have none, and those cells fall back to the colors that compare against this roster.

export type MprKey = 'bpr' | 'obpr' | 'dbpr';
export const MPR_KEYS: readonly MprKey[] = ['bpr', 'obpr', 'dbpr'];

export type HeatSource = 'league' | 'roster';

export interface PercentileRow {
  bpr?: number | null;
  obpr?: number | null;
  dbpr?: number | null;
  bpr_percentile?: number | null;
  obpr_percentile?: number | null;
  dbpr_percentile?: number | null;
}

/** The league percentile (0-1) the API sent for this metric, or null. */
export function leaguePercentile(p: PercentileRow, key: MprKey): number | null {
  const v = p[`${key}_percentile` as const];
  return v != null && Number.isFinite(v) ? v : null;
}

/**
 * The percentile a cell is shaded by, and what it was measured against: the league's when the API sent one,
 * else this roster's (`rosterPercentile`); none when the player has no value for the metric.
 */
export function heatFor(
  p: PercentileRow,
  key: MprKey,
  rosterPercentile: number | null | undefined,
): { percentile: number | null; source: HeatSource | null } {
  if (p[key] == null) return { percentile: null, source: null };
  const league = leaguePercentile(p, key);
  if (league != null) return { percentile: league, source: 'league' };
  if (rosterPercentile != null && !Number.isNaN(rosterPercentile)) return { percentile: rosterPercentile, source: 'roster' };
  return { percentile: null, source: null };
}

/** What a set of shaded cells was measured against: all league, all roster, a mix, or null when nothing is shaded. */
export function heatBasis(sources: Iterable<HeatSource | null>): HeatSource | 'mixed' | null {
  let league = false;
  let roster = false;
  for (const s of sources) {
    if (s === 'league') league = true;
    else if (s === 'roster') roster = true;
  }
  if (league && roster) return 'mixed';
  if (league) return 'league';
  if (roster) return 'roster';
  return null;
}

/** The legend's "percentile vs. ..." wording. */
export function heatBasisLabel(basis: HeatSource | 'mixed' | null): string {
  if (basis === 'league') return 'all D-I players';
  if (basis === 'mixed') return 'all D-I players, or this roster for a player outside the league pool';
  return 'this roster';
}
