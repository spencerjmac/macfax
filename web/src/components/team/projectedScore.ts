import { wholeScores } from '@/lib/matchupSlide';
import type { UpcomingGame } from './upcoming';

/** "80–79", team first; when both round alike the favorite gets the extra point (as the matchup slide). */
export function projectedScoreText(g: Pick<UpcomingGame, 'projected_score' | 'win_prob'>): string {
  if (!g.projected_score || g.win_prob == null) return '—';
  const { team, opponent } = g.projected_score;
  const [a, b] = wholeScores(team, opponent, g.win_prob - 0.5);
  return `${a}–${b}`;
}
