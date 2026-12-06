/**
 * Plain data the efficiency landscape chart takes as props. No imports, so the
 * DOM component can use it without pulling in the app's modules.
 * Every value is serializable, because props cross into the DOM bridge.
 */

/** How a team is drawn: a logo, a small dot, or not at all. */
export type TeamDisplay = 'logo' | 'dot' | 'hidden';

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
  display: TeamDisplay;
  /** Starred teams are always drawn as logos with a ring, whatever `display` says. */
  starred: boolean;
}

/** One tier line: teams on or above `net` are in that tier. */
export interface LandscapeTier {
  label: string;
  net: number;
  color: string;
  width: number;
  dashed: boolean;
}
