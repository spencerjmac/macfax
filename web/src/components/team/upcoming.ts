// Upcoming-games helpers (pure; no imports, so `node --test` can load this file directly).
// Rows come from the schedule API (/api/teams/{slug}/schedule/); a finished season sends no games.

export interface UpcomingGame {
  game_id: number;
  date: string;
  tip_time_utc: string | null;
  opponent: { slug: string; name: string; rank: number | null; is_d1: boolean };
  site: 'home' | 'away' | 'neutral';
  win_prob: number | null;
  projected_score: { team: number; opponent: number } | null;
  quadrant: string | null;
}

export interface TeamScheduleData {
  summary: { projected_record: string | null; remaining_sos_rank: number | null };
  games: UpcomingGame[];
}

/** Compact rows under the next game on the Overview card. */
export const NEXT_GAMES = 4;

export const UPCOMING_SITE: Record<UpcomingGame['site'], string> = { home: 'Home', away: 'Away', neutral: 'Neutral' };

/** The two snapshot values; null (shown as "—") without upcoming games: a finished season, or none loaded. */
export function scheduleSnapshot(data: TeamScheduleData | null): { record: string | null; sos: string | null } {
  if (!data || data.games.length === 0) return { record: null, sos: null };
  const { projected_record: record, remaining_sos_rank: rank } = data.summary;
  return { record, sos: rank != null ? `#${rank}` : null };
}

/** Tip-off in US Eastern, the zone the game dates use: "10:00 PM ET"; "TBA" when there is no set time. */
export function tipText(tip: string | null): string {
  const date = tip ? new Date(tip) : null;
  if (!date || Number.isNaN(date.getTime())) return 'TBA';
  const time = date.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit', timeZone: 'America/New_York' });
  return `${time} ET`;
}

/** Whole percent. Never "100%" or "0%" for a game still to be played; "—" without a forecast. */
export function winPctText(prob: number | null): string {
  if (prob == null || Number.isNaN(prob)) return '—';
  const pct = Math.round(prob * 100);
  if (pct >= 100) return '>99%';
  if (pct <= 0) return '<1%';
  return `${pct}%`;
}

/** "at " for a road game, "vs " otherwise. */
export function sitePrefix(site: UpcomingGame['site']): string {
  return site === 'away' ? 'at ' : 'vs ';
}
