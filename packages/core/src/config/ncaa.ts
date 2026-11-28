/**
 * NCAA sport configuration — column definitions, labels, thresholds.
 *
 * This file exists so shared components (RankingsTable, etc.) can be
 * sport-aware without hard-coding NCAA assumptions.
 */

export const NCAA_SPORT_CONFIG = {
  id: 'ncaa' as const,
  label: 'NCAA Basketball',
  shortLabel: 'NCAA',
  baseRoute: '/',
  rankingsRoute: '/ncaa/ratings',
  teamRoute: (slug: string) => `/team/${slug}`,
  vizRoute: '/viz',
} as const;

/**
 * NCAA seasons (ending year) whose lineup data can't support MPR or W.Add: ESPN's play-by-play then had no
 * substitutions (every stint is a starter riding a full half) and shot types the stint parser didn't read
 * (2014-15 to 2018-19 stints have no field goals, 2019-20 27%). Player tables show "—" for MPR and W.Add
 * in these seasons, with LINEUP_INCOMPLETE_NOTE.
 */
export const NCAA_LINEUP_INCOMPLETE_SEASONS: readonly number[] = [2015, 2016, 2017, 2018, 2019, 2020];
export const LINEUP_INCOMPLETE_NOTE = 'Lineup data incomplete for this season';

/**
 * First NCAA season (ending year) whose ESPN play-by-play has substitutions. Before it every stint is a starter
 * riding a full half, so MPR is a box-score estimate plus starting-lineup (starters-only) RAPM: the player tables mark
 * every row † with NO_SUBSTITUTION_NOTE. (2026-11-29: simulating missing substitutions on 2024-25 and 2025-26, box +
 * starters correlated 0.861 / 0.840 with full-data MPR, box alone 0.760 / 0.760.)
 */
export const NCAA_FIRST_SUBSTITUTION_SEASON = 2025;
export const NO_SUBSTITUTION_NOTE = 'No substitution data before 2024-25: box-score estimates plus starting-lineup results';
