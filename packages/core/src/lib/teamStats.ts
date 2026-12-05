/**
 * Ranks and heat percentiles for the NCAA team page's Team Stats tab, computed exactly as the ratings
 * tables compute theirs: computeRanks over the season's teams, with each metric's `better` from
 * METRIC_DEFINITIONS, so a team's rank and heat colour match its row on /ncaa/ratings.
 */
import type { TeamSeason } from '../types';
import { METRIC_DEFINITIONS, type Better } from './metricMetadata';
import { computeRanks, type RankData } from './rankingUtils';

export const TEAM_STAT_KEYS = [
  'four_factor_index_100',
  'eFG', 'eFG_d', 'eFG_margin', 'raw_eFG', 'raw_eFG_d',
  'tov', 'tov_d', 'tov_edge', 'raw_tov', 'raw_tov_d',
  'orb', 'drb', 'reb_edge', 'raw_orb', 'raw_drb',
  'ftr', 'ftr_d', 'ftr_margin', 'raw_ftr', 'raw_ftr_d',
  'fg2_pct', 'fg3_pct', 'fg3_rate', 'ft_pct',
  'fg2_pct_d', 'fg3_pct_d', 'fg3_rate_d', 'ft_pct_d',
] as const;
export type TeamStatKey = (typeof TEAM_STAT_KEYS)[number];

/** Directions for keys the ratings tables don't show (3PA rate is a style, so neutral). */
const EXTRA_BETTER: Partial<Record<TeamStatKey, Better>> = {
  fg3_rate: 'neutral',
  fg3_rate_d: 'neutral',
  fg2_pct_d: 'lower',
  fg3_pct_d: 'lower',
  ft_pct_d: 'lower',
};

export function statBetter(key: TeamStatKey): Better {
  return METRIC_DEFINITIONS[key]?.better ?? EXTRA_BETTER[key] ?? 'higher';
}

/** Heat only where the ratings tables shade the metric. */
export function statHeat(key: TeamStatKey): boolean {
  return METRIC_DEFINITIONS[key]?.heatmap ?? false;
}

export type TeamStatRanks = Record<TeamStatKey, RankData>;

export function buildTeamStatRanks(teams: TeamSeason[], team: TeamSeason): TeamStatRanks {
  const out = {} as TeamStatRanks;
  for (const key of TEAM_STAT_KEYS) {
    const ranks = computeRanks(
      teams.map((t) => ({ id: t.teamId, value: (t[key as keyof TeamSeason] as number | null | undefined) ?? null })),
      statBetter(key),
    );
    out[key] = ranks.get(team.teamId) ?? { rank: null, percentile: null };
  }
  return out;
}
