/**
 * Plain data the efficiency landscape chart takes as props. Type-only imports,
 * so the DOM component pulls in no app modules.
 * Every value is serializable, because props cross into the DOM bridge.
 */

import type { TeamDisplay } from '@/src/lib/chartFilter';

export type { TeamDisplay };

export interface LandscapeTeam {
  slug: string;
  name: string;
  /** Conference code (for example "B10"), used to pick a conference. */
  conferenceCode: string;
  /** Conference name shown in the tooltip. */
  conference: string;
  record: string;
  /** Rank by net rating, or null when unranked. */
  rank: number | null;
  /** Adjusted offensive and defensive rating (points per 100 possessions). */
  off: number;
  def: number;
  /** Adjusted net rating, off minus def. */
  net: number;
  /** Absolute logo URL; null draws a plain dot in place of the logo. */
  logoUrl: string | null;
  /** Tournament or playoff result, or null. */
  finish: string | null;
  /** The filter's verdict: drawn as a logo or dot, or not in the set (hidden). */
  display: TeamDisplay;
  /** Starred. Gets a ring and a logo only when it is in the filter's set (`display` is not hidden). */
  starred: boolean;
}

/** One tier line: teams on or above `net` are in that tier. */
export interface LandscapeTier {
  /** Legend chip text. */
  short: string;
  /** How the takeaway names a count of teams in this tier ("1 Title Favorite", "2 Title Favorites"). */
  noun: { one: string; many: string };
  net: number;
  color: string;
  width: number;
  dashed: boolean;
}
