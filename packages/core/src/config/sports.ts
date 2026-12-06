/**
 * The sports Macfax covers, and which screens each one has built.
 *
 * Pure constants: no env, React or DOM, so web and Expo can read the same file.
 * The Expo app reads it to fill the sport picker and to decide, per screen,
 * between the real screen and a "coming soon" view.
 */

export type SportId = 'ncaa' | 'nba';

/** The screens a sport can have in the Expo app. */
export type SportScreen = 'hub' | 'teamRankings' | 'playerRankings' | 'viz' | 'matchup';

export interface SportConfig {
  id: SportId;
  /** Shown in the sport picker and the header chip. */
  label: string;
  /** Start of this sport's API paths (no trailing slash); e.g. `${apiPrefix}/rankings/`. */
  apiPrefix: string;
  /**
   * Which screens the Expo app has built for this sport. A false flag shows
   * the ComingSoon view; flip it to true when that screen is ported.
   */
  screens: Record<SportScreen, boolean>;
}

export const SPORTS: readonly SportConfig[] = [
  {
    id: 'ncaa',
    label: 'NCAA',
    apiPrefix: '/api',
    screens: { hub: true, teamRankings: true, playerRankings: false, viz: false, matchup: false },
  },
  {
    id: 'nba',
    label: 'NBA',
    apiPrefix: '/api/nba',
    screens: { hub: false, teamRankings: false, playerRankings: false, viz: false, matchup: false },
  },
];

export const DEFAULT_SPORT_ID: SportId = 'ncaa';

export function isSportId(value: unknown): value is SportId {
  return SPORTS.some((sport) => sport.id === value);
}

/** The registry entry for an id. */
export function getSport(id: SportId): SportConfig {
  const sport = SPORTS.find((s) => s.id === id);
  if (!sport) throw new Error(`Unknown sport id: ${id}`);
  return sport;
}
