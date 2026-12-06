import type { LandscapeTeam, LandscapeTier } from '@/src/charts/landscapeTypes';
import { resolveLogoUrl } from '@/src/lib/api';
import type { EfficiencyLandscapeData } from '@macfax/core/types';
import type { NBALandscapeData } from '@macfax/core/types/nba';

/** What the landscape chart and its notes need for one sport and season. */
export interface LandscapeView {
  seasonLabel: string;
  maxNet: number;
  teams: LandscapeTeam[];
  tiers: LandscapeTier[];
  /** Lines under the tier legend, one per tier, as on the website. */
  captions: string[];
  /** One extra line under the chart (NCAA calibration note), or null. */
  note: string | null;
  /** Average Adj EM of the top 3 teams (NCAA), or null. */
  referenceNet: number | null;
  /** The conference of the top-ranked team: the conference view's default (NCAA), or null. */
  defaultConferenceCode: string | null;
}

/** NCAA views: Top 100 (default), one conference, or All (logos for the top 25). */
export type NcaaMode = 'top100' | 'conference' | 'all';

export interface NcaaViewOptions {
  mode: NcaaMode;
  /** Conference code for the conference view; defaults to the top team's conference. */
  conferenceCode?: string;
  /** Team slugs the user has starred. They are always drawn as logos. */
  starred: ReadonlySet<string>;
}

const TOP_N_FOR_TOP100 = 100;
const TOP_N_FOR_ALL_LOGOS = 25;

const NCAA_COLORS = { title: '#ED713A', final4: '#30A2DA', hit_miss: '#999999' };
const NBA_COLORS = { champion: '#70c070', contender: '#30A2DA', playoff: '#999999' };

/** NCAA ratings for the landscape. Same copy and tier rules as web's /ncaa/viz/landscape. */
export function ncaaLandscapeView(data: EfficiencyLandscapeData, options: NcaaViewOptions): LandscapeView {
  const d = data.defaults;
  const tiers: LandscapeTier[] = [
    { label: `Title Favorites (top-3 average − ${d.title_delta.toFixed(1)})`, net: data.lines.title, color: NCAA_COLORS.title, width: 3, dashed: false },
    { label: `Final 4 (top-3 average − ${d.final4_delta.toFixed(1)})`, net: data.lines.final4, color: NCAA_COLORS.final4, width: 2, dashed: true },
    { label: `Hit or Miss (top-3 average − ${d.hit_miss_delta.toFixed(1)})`, net: data.lines.hit_miss, color: NCAA_COLORS.hit_miss, width: 2, dashed: true },
  ];

  const leader = [...data.teams].sort((a, b) => (a.rank ?? 9999) - (b.rank ?? 9999))[0];
  const defaultConferenceCode = leader?.conference ?? null;
  const conferenceCode = options.conferenceCode ?? defaultConferenceCode ?? undefined;

  const teams: LandscapeTeam[] = data.teams.map((t) => {
    const rank = t.rank;
    let display: LandscapeTeam['display'];
    if (options.mode === 'top100') display = rank != null && rank <= TOP_N_FOR_TOP100 ? 'logo' : 'hidden';
    else if (options.mode === 'conference') display = t.conference === conferenceCode ? 'logo' : 'dot';
    else display = rank != null && rank <= TOP_N_FOR_ALL_LOGOS ? 'logo' : 'dot';
    return {
      slug: t.team_slug,
      name: t.team_name,
      conferenceCode: t.conference,
      conference: t.conference_name || t.conference,
      record: t.record,
      rank,
      off: t.o_rate,
      def: t.d_rate,
      net: t.net,
      logoUrl: resolveLogoUrl(t.logo_url),
      finish: t.tournament_finish ?? null,
      display,
      starred: options.starred.has(t.team_slug),
    };
  });

  return {
    seasonLabel: data.season_display,
    maxNet: data.max_net,
    teams,
    tiers,
    captions: [
      'Title Favorites: Every champion since 2005 except UConn 2011 and 2014 was above this line on Selection Sunday.',
      'Final 4: 3 of every 4 Final Four teams since 2005 came from above this line.',
      'Hit or Miss: Below this line: no champions and 4 of 84 Final Four teams since 2005.',
    ],
    note: data.is_pre_tournament ? null : 'Calibrated on Selection Sunday ratings; early-season ratings still move a lot.',
    referenceNet: data.reference_net,
    defaultConferenceCode,
  };
}

/**
 * The NBA tier lines, from full-precision net ratings (off minus def, not the
 * API's 0.1-rounded `net`). A tier of N teams sits halfway between the Nth and
 * (N+1)th net ratings, so exactly N teams are strictly above it. The API's
 * lines are not used, because rounding can move a boundary team across.
 */
export function nbaTierLines(data: NBALandscapeData): { key: 'champion' | 'contender' | 'playoff'; n: number; net: number }[] {
  const nets = data.teams.map((t) => t.o_rate - t.d_rate).sort((a, b) => b - a);
  const defs = [
    { key: 'champion' as const, n: data.lines.champion.n },
    { key: 'contender' as const, n: data.lines.contender.n },
    { key: 'playoff' as const, n: data.lines.playoff.n },
  ];
  return defs.flatMap(({ key, n }) => (nets.length > n ? [{ key, n, net: (nets[n - 1] + nets[n]) / 2 }] : []));
}

/** NBA ratings for the landscape. Same copy as web's /nba/viz/landscape; every team is drawn as a logo. */
export function nbaLandscapeView(data: NBALandscapeData): LandscapeView {
  const copy = {
    champion: { label: 'Champion', caption: 'Every champion since 2005 was a top-7 team by regular-season net rating.', width: 3, dashed: false },
    contender: { label: 'Contender', caption: '81 of 88 conference finalists since 2005 came from the top 10.', width: 2, dashed: true },
    playoff: { label: 'Playoff', caption: '92% of teams above this line made the playoffs. Below it: no champion, and 2 of 88 conference finalists.', width: 2, dashed: true },
  };
  const lines = nbaTierLines(data);
  return {
    seasonLabel: data.season_display,
    maxNet: data.max_net,
    teams: data.teams.map((t) => ({
      slug: t.team_slug,
      name: t.team_name,
      conferenceCode: t.conference,
      conference: t.conference,
      record: t.record,
      rank: t.rank,
      off: t.o_rate,
      def: t.d_rate,
      net: t.o_rate - t.d_rate,
      logoUrl: t.logo_url,
      finish: t.playoff_finish,
      display: 'logo',
      starred: false,
    })),
    tiers: lines.map((line) => ({
      label: `${copy[line.key].label} (top ${line.n})`,
      net: line.net,
      color: NBA_COLORS[line.key],
      width: copy[line.key].width,
      dashed: copy[line.key].dashed,
    })),
    captions: lines.map((line) => `${copy[line.key].label} (top ${line.n}): ${copy[line.key].caption}`),
    note: null,
    referenceNet: null,
    defaultConferenceCode: null,
  };
}
