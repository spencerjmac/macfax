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
 * NCAA seasons (ending year) whose MPR and W.Add the player tables hide ("—", with LINEUP_INCOMPLETE_NOTE).
 * 2014-15 to 2019-20 stints were rebuilt with the prefixed ESPN shot types (2026-11-28), so lineup data now
 * covers field goals; a season is shown when its Wooden winner ranks inside the MPR top 25 (2019-20 Toppin 23,
 * 2020-21 Garza 18, 2021-22 Tshiebwe 7, 2022-23 Edey 3, 2023-24 Edey 5). 2014-15 to 2018-19 are not table
 * seasons and stay listed (2015-16 Hield ranks 51).
 */
export const NCAA_LINEUP_INCOMPLETE_SEASONS: readonly number[] = [2015, 2016, 2017, 2018, 2019];
export const LINEUP_INCOMPLETE_NOTE = 'Lineup data incomplete for this season';

/**
 * First NCAA season (ending year) whose ESPN play-by-play has substitutions. Before it every stint is a starter
 * riding a full half, so MPR is a box-score estimate plus starting-lineup (starters-only) RAPM: the player tables mark
 * every row † with NO_SUBSTITUTION_NOTE. (2026-11-29: simulating missing substitutions on 2024-25 and 2025-26, box +
 * starters correlated 0.861 / 0.840 with full-data MPR, box alone 0.760 / 0.760.)
 */
export const NCAA_FIRST_SUBSTITUTION_SEASON = 2025;
export const NO_SUBSTITUTION_NOTE = 'No substitution data before 2024-25: box-score estimates plus starting-lineup results';
