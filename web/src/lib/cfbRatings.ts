/**
 * CFB ratings page: API row types, header copy and column definitions. Pure (no React, no aliased imports) so
 * `npm test` can run it. The API is /api/cfb/ratings/ (backend/api/cfb_views.py).
 */

export interface CfbTeamRow {
  /** FBS rank by rating, 1 = best. */
  rank: number;
  /** ESPN team id. */
  team_id: number;
  slug: string;
  name: string;
  logo_url: string;
  conference: string;
  wins: number;
  losses: number;
  record: string;
  games: number;
  /** Points better than an average FBS team, neutral field. */
  rating: number;
  adj_points_for: number | null;
  adj_points_against: number | null;
  /** Average opponent rating, road games harder / home games easier by the home-field edge; higher = harder. */
  sos_played: number | null;
}

export interface CfbRatingsResponse {
  model: string;
  season: number;
  season_display: string;
  /** YYYY-MM-DD: games through this Eastern date are in. */
  as_of: string;
  hfa: number;
  games: number;
  available: { season: number; as_of: string }[];
  teams: CfbTeamRow[];
}

/** Header copy (V0-5): no percentages or probabilities anywhere on this page. */
export const CFB_LABEL = 'MacFax CFB v0: margin-based; full model launches 2027';
export const CFB_CLAIM =
  'Since 2014, v0 predicted margins more accurately than Elo in 9 of 11 seasons (late-season, bowl and playoff games).';

export type Better = 'higher' | 'lower' | 'neutral';

export type CfbMetricKey = 'rating' | 'adj_points_for' | 'adj_points_against' | 'sos_played';

export interface CfbMetric {
  key: CfbMetricKey;
  label: string;
  /** Header tooltip. */
  tooltip: string;
  better: Better;
  /** Show the rank (1 = best, or hardest for SOS) as a superscript. */
  showRank: boolean;
  signed: boolean;
  /** Metric Definitions card text. */
  definition: string;
}

export const CFB_METRICS: Record<CfbMetricKey, CfbMetric> = {
  rating: {
    key: 'rating', label: 'Rating', better: 'higher', showRank: true, signed: true,
    tooltip: 'Points better than an average FBS team on a neutral field.',
    definition: 'Points better (+) or worse (-) than an average FBS team on a neutral field, from game margins adjusted for opponent and home field. Last season carries over lightly and fades as games are played.',
  },
  adj_points_for: {
    key: 'adj_points_for', label: 'Adj PF', better: 'higher', showRank: true, signed: false,
    tooltip: 'Points scored per game against an average FBS defense, neutral field.',
    definition: 'Adjusted points for: points per game the team would score against an average FBS defense on a neutral field.',
  },
  adj_points_against: {
    key: 'adj_points_against', label: 'Adj PA', better: 'lower', showRank: true, signed: false,
    tooltip: 'Points allowed per game against an average FBS offense, neutral field.',
    definition: 'Adjusted points against: points per game the team would allow against an average FBS offense on a neutral field; lower is better.',
  },
  sos_played: {
    key: 'sos_played', label: 'SOS', better: 'neutral', showRank: true, signed: true,
    tooltip: 'Schedule played: average opponent rating, road games harder and home games easier. Higher = harder.',
    definition: 'Strength of schedule played: the average rating of the opponents faced (FCS opponents at their rating), with road games counted harder and home games easier by the home-field edge. It is how many points an average FBS team would be expected to lose by, per game, against this schedule. The small number is the rank, 1 = hardest.',
  },
};

export const CFB_DEFINITIONS: { k: string; v: string }[] = [
  ...Object.values(CFB_METRICS).map((m) => ({ k: m.label, v: m.definition })),
  { k: 'Record', v: 'Wins and losses in all completed games through the date shown, FCS opponents included.' },
  {
    k: 'Backtest',
    v: 'Each season from 2014 to 2025 (2020 excluded) was predicted game by game from ratings fitted only to earlier games, with constants chosen on the other seasons, and compared with CFBD\'s Elo on margin error. v0 was closer in 9 of the 11 seasons. This version projects margins and scores only.',
  },
];

/** "+3.4" / "-3.4" / "0.0" (signed) or "38.9" (unsigned); null or undefined -> null (renders '-'). */
export function formatValue(value: number | null | undefined, signed: boolean): string | null {
  if (value == null || Number.isNaN(value)) return null;
  const text = Math.abs(value).toFixed(1);
  if (!signed) return value < 0 ? `-${text}` : text;
  const rounded = Number(value.toFixed(1));
  return rounded > 0 ? `+${text}` : rounded < 0 ? `-${text}` : text;
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

/** "2026-12-08" -> "Dec 8, 2026" (no timezone conversion). */
export function formatAsOf(iso: string): string {
  const [y, m, d] = iso.split('-').map(Number);
  return `${MONTHS[m - 1]} ${d}, ${y}`;
}

/** Sorted distinct conference names, blanks dropped. */
export function conferenceList(rows: CfbTeamRow[]): string[] {
  return Array.from(new Set(rows.map((r) => r.conference).filter(Boolean))).sort();
}

/** Win share for sorting the Record column (0 with no games). */
export function winShare(row: Pick<CfbTeamRow, 'wins' | 'losses'>): number {
  const games = row.wins + row.losses;
  return games ? row.wins / games : 0;
}
