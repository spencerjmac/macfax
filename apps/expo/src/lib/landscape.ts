import type { LandscapeTeam, LandscapeTier } from '@/src/charts/landscapeTypes';
import { resolveLogoUrl } from '@/src/lib/api';
import { displayFor, topConference, type FilterSpec } from '@/src/lib/chartFilter';
import type { EfficiencyLandscapeData } from '@macfax/core/types';
import type { NBALandscapeData } from '@macfax/core/types/nba';

/** What the landscape chart and its notes need for one sport and season. */
export interface LandscapeView {
  seasonLabel: string;
  maxNet: number;
  teams: LandscapeTeam[];
  tiers: LandscapeTier[];
  /** Average Adj EM of the top 3 teams (NCAA), or null. */
  referenceNet: number | null;
  /** The conference of the top-ranked team: the conference view's default (NCAA), or null. */
  defaultConferenceCode: string | null;
}

export interface NcaaViewOptions {
  filter: FilterSpec;
  /** Conference code for the conference filter; defaults to the top team's conference. */
  conferenceCode?: string;
  /** Team slugs the user has starred. A starred team gets a ring only if it is in the filter's set. */
  starred: ReadonlySet<string>;
}

const NCAA_COLORS = { title: '#ED713A', final4: '#30A2DA', hit_miss: '#999999' };
const NBA_COLORS = { champion: '#70c070', contender: '#30A2DA', playoff: '#999999' };

/** NCAA ratings for the landscape. Same copy and tier rules as web's /ncaa/viz/landscape. */
export function ncaaLandscapeView(data: EfficiencyLandscapeData, options: NcaaViewOptions): LandscapeView {
  const tiers: LandscapeTier[] = [
    { short: 'Title Favorites', noun: { one: 'Title Favorite', many: 'Title Favorites' }, net: data.lines.title, color: NCAA_COLORS.title, width: 3, dashed: false },
    { short: 'Final 4', noun: { one: 'Final 4 team', many: 'Final 4 teams' }, net: data.lines.final4, color: NCAA_COLORS.final4, width: 2, dashed: true },
    { short: 'Hit or Miss', noun: { one: 'Hit or Miss team', many: 'Hit or Miss teams' }, net: data.lines.hit_miss, color: NCAA_COLORS.hit_miss, width: 2, dashed: true },
  ];

  const defaultConferenceCode = topConference(data.teams.map((t) => ({ rank: t.rank, conference: t.conference })));
  const conferenceCode = options.conferenceCode ?? defaultConferenceCode ?? undefined;

  const teams: LandscapeTeam[] = data.teams.map((t) => ({
    slug: t.team_slug,
    name: t.team_name,
    conferenceCode: t.conference,
    conference: t.conference_name || t.conference,
    record: t.record,
    rank: t.rank,
    off: t.o_rate,
    def: t.d_rate,
    net: t.net,
    logoUrl: resolveLogoUrl(t.logo_url),
    finish: t.tournament_finish ?? null,
    display: displayFor(options.filter, { rank: t.rank, conference: t.conference }, conferenceCode),
    starred: options.starred.has(t.team_slug),
  }));

  return {
    seasonLabel: data.season_display,
    maxNet: data.max_net,
    teams,
    tiers,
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
    champion: { label: 'Champion', width: 3, dashed: false },
    contender: { label: 'Contender', width: 2, dashed: true },
    playoff: { label: 'Playoff', width: 2, dashed: true },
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
      display: 'logo' as const,
      starred: false,
    })),
    tiers: lines.map((line) => ({
      short: copy[line.key].label,
      noun: { one: `${copy[line.key].label}-tier team`, many: `${copy[line.key].label}-tier teams` },
      net: line.net,
      color: NBA_COLORS[line.key],
      width: copy[line.key].width,
      dashed: copy[line.key].dashed,
    })),
    referenceNet: null,
    defaultConferenceCode: null,
  };
}
