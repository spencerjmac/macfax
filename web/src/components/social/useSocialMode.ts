'use client';

import { useMemo, useSyncExternalStore } from 'react';

export interface SocialParams {
  /** ?season=YYYY; undefined = the API's current season */
  season?: number;
  /** ?through=YYYY-MM-DD replaces the API's through_date */
  through?: string;
  /** ?count=N shows N teams instead of the slide's own rule */
  count?: number;
  /** Matchup slide: ?teamA=&teamB=&site= (as the matchup page) and ?when= the line under the title */
  teamA?: string;
  teamB?: string;
  site?: 'neutral' | 'home' | 'away';
  when?: string;
}

const noSubscribe = () => () => {};

/** The ?social=1 slide's parameters, or null for the normal page (always null on the server, so the
 *  server-rendered page is unchanged). */
export function useSocialMode(): SocialParams | null {
  const search = useSyncExternalStore(noSubscribe, () => window.location.search, () => '');
  return useMemo(() => {
    const query = new URLSearchParams(search);
    if (query.get('social') !== '1') return null;
    return {
      season: Number(query.get('season')) || undefined,
      through: query.get('through') ?? undefined,
      count: Number(query.get('count')) || undefined,
      teamA: query.get('teamA') ?? undefined,
      teamB: query.get('teamB') ?? undefined,
      site: (['neutral', 'home', 'away'].includes(query.get('site') ?? '') ? query.get('site') : undefined) as
        SocialParams['site'],
      when: query.get('when') ?? undefined,
    };
  }, [search]);
}
