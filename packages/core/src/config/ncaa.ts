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
 * First NCAA season (ending year) whose ESPN play-by-play has substitutions (2024-25). Before it every stint is a
 * placeholder lineup (a starter riding a full half), so RAPM and the on-court numbers built on those lineups are
 * not real. Mirrors backend/ncaa/constants.py.
 */
export const NCAA_FIRST_SUBSTITUTION_SEASON = 2025;

/** First NCAA season (ending year) with player-level data; the player tables list seasons from here. */
export const NCAA_FIRST_PLAYER_SEASON = 2020;

/**
 * From NCAA_FIRST_PLAYER_SEASON up to NCAA_FIRST_SUBSTITUTION_SEASON (2019-20 to 2023-24) the API serves the
 * box-score MPR (box_bpr / box_obpr / box_dbpr) as bpr / obpr / dbpr, with the on-court fields and lineup
 * possessions null (backend/api/pre_lineup_mpr.py). The tables label the MPR columns "Box ..." and mark it with BOX_MPR_NOTE.
 * (2026-11-29: simulating missing substitutions on 2024-25 and 2025-26, box alone correlated 0.760 / 0.760 with
 * full-data MPR.) Seasons before NCAA_FIRST_PLAYER_SEASON stay masked (NCAA_LINEUP_INCOMPLETE_SEASONS).
 */
export const isBoxMprSeason = (season: number | null | undefined): boolean =>
  season != null && season >= NCAA_FIRST_PLAYER_SEASON && season < NCAA_FIRST_SUBSTITUTION_SEASON;

export const BOX_MPR_NOTE = "box-score estimate; lineup data isn't available before 2024-25.";
