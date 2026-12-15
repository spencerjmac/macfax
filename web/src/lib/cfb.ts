import { createApi } from '@macfax/core/api-client';
import { LOCALHOST_API_ORIGIN, WEB_FETCH_OPTIONS, isBuildPhase, webApiOrigin } from './api-env';
import type { CfpBracketResponse } from './cfbBracket';
import type { CfbRatingsResponse } from './cfbRatings';

/**
 * The stored CFB ratings table (/api/cfb/ratings/). null when nothing is stored (404) and during the
 * production build, when no backend runs; any other failure throws so the page shows an error.
 */
export async function getCfbRatings(season?: number): Promise<CfbRatingsResponse | null> {
  if (isBuildPhase()) return null;
  const client = createApi({ baseUrl: webApiOrigin(LOCALHOST_API_ORIGIN), fetchOptions: WEB_FETCH_OPTIONS });
  const res = await client.fetch(client.url('/api/cfb/ratings/', { season }));
  if (res.status === 404) return null;
  if (!res.ok) throw new Error(`CFB ratings request failed (${res.status})`);
  return (await res.json()) as CfbRatingsResponse;
}

/**
 * The playoff bracket (/api/cfb/cfp/<season>/). null when there is none (404) and during the production build;
 * any other failure throws so the page shows an error.
 */
export async function getCfpBracket(season: number): Promise<CfpBracketResponse | null> {
  if (isBuildPhase()) return null;
  const client = createApi({ baseUrl: webApiOrigin(LOCALHOST_API_ORIGIN), fetchOptions: WEB_FETCH_OPTIONS });
  const res = await client.fetch(client.url(`/api/cfb/cfp/${season}/`));
  if (res.status === 404) return null;
  if (!res.ok) throw new Error(`CFB bracket request failed (${res.status})`);
  return (await res.json()) as CfpBracketResponse;
}
