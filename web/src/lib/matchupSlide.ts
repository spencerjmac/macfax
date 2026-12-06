/** Numbers for the matchup social slide (?social=1): whole-percent probabilities, whole-point scores and the
 *  head-to-head stat rows with each team's rank among the D-I teams in the rankings. No React here. */

export interface StatSpec {
  key: string;
  label: string;
  /** whether a higher value is better */
  higher: boolean;
  /** decimals shown */
  digits: number;
  suffix: string;
}

/** Adjusted offense and defense and the four factors (the offense's side of each). */
export const STAT_ROWS: StatSpec[] = [
  { key: 'adj_o', label: 'Adjusted offense', higher: true, digits: 1, suffix: '' },
  { key: 'adj_d', label: 'Adjusted defense', higher: false, digits: 1, suffix: '' },
  { key: 'efg_pct', label: 'Effective FG%', higher: true, digits: 1, suffix: '%' },
  { key: 'tov_pct', label: 'Turnover rate', higher: false, digits: 1, suffix: '%' },
  { key: 'orb_pct', label: 'Offensive reb%', higher: true, digits: 1, suffix: '%' },
  { key: 'ftr', label: 'Free throw rate', higher: true, digits: 1, suffix: '%' },
];

export interface StatLine {
  label: string;
  a: { text: string; rank: number };
  b: { text: string; rank: number };
  /** the side with the better rank; null when they rank the same */
  better: 'a' | 'b' | null;
}

type Row = Record<string, unknown>;

/** 1 + the number of teams with a strictly better value; null when the team has no value. */
export function rankOf(rows: Row[], slug: string, spec: StatSpec): number | null {
  const own = rows.find((r) => r.team_slug === slug)?.[spec.key];
  if (typeof own !== 'number') return null;
  const values = rows.map((r) => r[spec.key]).filter((v): v is number => typeof v === 'number');
  return 1 + values.filter((v) => (spec.higher ? v > own : v < own)).length;
}

/** The stat rows for two teams; throws when a team or a value is missing, so the slide is never half filled. */
export function statLines(rows: Row[], slugA: string, slugB: string): StatLine[] {
  const side = (slug: string, spec: StatSpec) => {
    const value = rows.find((r) => r.team_slug === slug)?.[spec.key];
    const rank = rankOf(rows, slug, spec);
    if (typeof value !== 'number' || rank === null) throw new Error(`${slug} has no ${spec.key} in the rankings`);
    return { text: `${value.toFixed(spec.digits)}${spec.suffix}`, rank };
  };
  return STAT_ROWS.map((spec) => {
    const a = side(slugA, spec);
    const b = side(slugB, spec);
    return { label: spec.label, a, b, better: a.rank === b.rank ? null : a.rank < b.rank ? 'a' : 'b' };
  });
}

/** Whole percentages that sum to 100: the first rounded, the second what is left. */
export function wholePercents(probA: number): [number, number] {
  const a = Math.round(probA * 100);
  return [a, 100 - a];
}

/** Whole-point scores. When both round to the same number the projected winner (margin sign) gets one more. */
export function wholeScores(ptsA: number, ptsB: number, margin: number): [number, number] {
  let a = Math.round(ptsA);
  let b = Math.round(ptsB);
  if (a === b) {
    if (margin >= 0) a += 1;
    else b += 1;
  }
  return [a, b];
}
