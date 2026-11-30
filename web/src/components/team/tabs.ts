// Team page tab ids, as they appear in ?tab=. No imports, so `node --test` can load it directly.
//
// Final ids from the start (tabs had no URLs before, so nothing maps old ids):
//   overview, schedule (renders today's Game Log), resume, team-stats (renders today's Four Factors), players.
// offense-defense is temporary until 1.4 folds Off/Def into team-stats.

export const TAB_IDS = ['overview', 'team-stats', 'offense-defense', 'resume', 'schedule', 'players'] as const;
export type TabId = (typeof TAB_IDS)[number];

export const DEFAULT_TAB: TabId = 'overview';

/** ?tab= value -> tab id; missing or unknown means overview. */
export function parseTab(raw: string | null | undefined): TabId {
  return (TAB_IDS as readonly string[]).includes(raw ?? '') ? (raw as TabId) : DEFAULT_TAB;
}

/** The query string for `tab`, keeping every other parameter (?season= and the rest) as it was. */
export function tabQuery(current: string, tab: TabId): string {
  const params = new URLSearchParams(current);
  params.set('tab', tab);
  return `?${params.toString()}`;
}

/** The query string for another season, keeping ?tab= and every other parameter. */
export function seasonQuery(current: string, season: number): string {
  const params = new URLSearchParams(current);
  params.set('season', String(season));
  return `?${params.toString()}`;
}
