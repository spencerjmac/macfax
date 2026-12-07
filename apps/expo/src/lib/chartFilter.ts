/** How a team is drawn on a chart: a logo, a faint dot, or not at all. */
export type TeamDisplay = 'logo' | 'dot' | 'hidden';

/**
 * One choice of a chart's team filter. A filter is strict: it names the set of
 * teams the chart shows. `topN` keeps the top N by rank; `conference` keeps one
 * conference; `all` keeps every team, with logos only for the top
 * ALL_LOGO_CUTOFF (the rest are faint dots).
 */
export interface FilterSpec {
  id: string;
  label: string;
  topN?: number;
  kind?: 'conference' | 'all';
}

/** In an "All" view, the top this-many teams are logos and the rest faint dots. */
export const ALL_LOGO_CUTOFF = 25;

export const LANDSCAPE_FILTERS: FilterSpec[] = [
  { id: 'top25', label: 'Top 25', topN: 25 },
  { id: 'top100', label: 'Top 100', topN: 100 },
  { id: 'conference', label: 'Conference', kind: 'conference' },
  { id: 'all', label: 'All', kind: 'all' },
];

export const TRAPEZOID_FILTERS: FilterSpec[] = [
  { id: 'top25', label: 'Top 25', topN: 25 },
  { id: 'top68', label: 'Top 68', topN: 68 },
  { id: 'conference', label: 'Conference', kind: 'conference' },
  { id: 'all', label: 'All', kind: 'all' },
];

export function filterById(filters: FilterSpec[], id: string): FilterSpec {
  return filters.find((f) => f.id === id) ?? filters[0];
}

/**
 * How one team is drawn under a filter. `conferenceCode` is the conference the
 * conference filter is showing. Teams outside the filter are 'hidden'.
 */
export function displayFor(
  filter: FilterSpec,
  team: { rank: number | null; conference: string },
  conferenceCode: string | undefined,
): TeamDisplay {
  if (filter.topN != null) return team.rank != null && team.rank <= filter.topN ? 'logo' : 'hidden';
  if (filter.kind === 'conference') return team.conference === conferenceCode ? 'logo' : 'hidden';
  return team.rank != null && team.rank <= ALL_LOGO_CUTOFF ? 'logo' : 'dot';
}

/** The conference of the top-ranked team: where the conference filter starts. */
export function topConference(teams: { rank: number | null; conference: string }[]): string | null {
  let best: { rank: number; conference: string } | null = null;
  for (const t of teams) {
    if (t.rank != null && (best == null || t.rank < best.rank)) best = { rank: t.rank, conference: t.conference };
  }
  return best?.conference ?? null;
}
