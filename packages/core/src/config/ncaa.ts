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
