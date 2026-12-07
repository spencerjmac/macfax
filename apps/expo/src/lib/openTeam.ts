import { router } from 'expo-router';

import { openLink } from '@/src/lib/links';

/**
 * Opens a team from a viz screen: NCAA in the app's team screen (for the
 * season on view), NBA on the website, which is the only place an NBA team page exists.
 */
export function openTeam(sport: 'ncaa' | 'nba', slug: string, season?: number): void {
  if (sport === 'nba') {
    openLink({ kind: 'web', path: `/nba/team/${slug}` });
    return;
  }
  router.push({ pathname: '/team/[slug]', params: season ? { slug, season: String(season) } : { slug } });
}
