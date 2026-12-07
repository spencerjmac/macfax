import { createApi, unwrapResults } from '@macfax/core/api-client';
import { getSport } from '@macfax/core/config/sports';
import type {
  CinderellaData,
  Conference,
  CrystalBallData,
  EfficiencyLandscapeData,
  SeasonInfo,
  TeamSeason,
  TrapezoidData,
} from '@macfax/core/types';
import type { GameDetailResponse, GameTeamRef, WPPoint } from '@macfax/core/types/games';
import type {
  NBACrystalBallData,
  NBALandscapeData,
  NBALuckChartData,
  NBASeasonInfo,
  NBATeamSeasonRatings,
  RatingScale,
} from '@macfax/core/types/nba';

/** Used when EXPO_PUBLIC_API_BASE_URL is unset, so phones always reach a real host. */
const DEFAULT_API_ORIGIN = 'https://macfax.usu.edu';

/** The public website. Used for links to pages the app does not have yet. */
export const WEB_ORIGIN = 'https://macfax.usu.edu';

/**
 * EXPO_PUBLIC_ values are inlined into the bundle at build time: never secrets.
 * Must be read as a literal `process.env.EXPO_PUBLIC_*` access for Expo to inline it.
 */
export const API_ORIGIN = (process.env.EXPO_PUBLIC_API_BASE_URL || DEFAULT_API_ORIGIN).replace(/\/$/, '');

/** The origin is used as-is, so request paths carry their own /api prefix (same as web). */
export const api = createApi({ baseUrl: API_ORIGIN });

const API_RANKINGS_PATH = '/api/rankings/';
const API_SEASONS_PATH = '/api/seasons/';

/**
 * The API returns logo paths relative to the site ("/static/logos/x.png").
 * The website can use them as-is because it is served from the same host; the
 * app has no host of its own, so prefix the API origin. Null means "no logo":
 * callers draw the team's initial instead, as the web tables do.
 */
export function resolveLogoUrl(path: string | null | undefined): string | null {
  if (!path) return null;
  if (/^https?:\/\//.test(path)) return path;
  return `${API_ORIGIN}${path.startsWith('/') ? '' : '/'}${path}`;
}

/** The TeamSeason fields the app's screens use so far. Field names match web's TeamSeason. */
export type RankingRow = Pick<
  TeamSeason,
  | 'teamId'
  | 'teamName'
  | 'conference'
  | 'record'
  | 'season'
  | 'rank'
  | 'adjEM'
  | 'adjO'
  | 'adjD'
  | 'adjTempo'
  | 'four_factor_index_100'
  | 'tournament_seed'
> & {
  /** Absolute URL, or null when the team has no logo. */
  logoUrl: string | null;
};

export interface RankingsData {
  /** Season label such as "2025-26". */
  season: string;
  /** Latest ratings timestamp across the rows, or null if the API sent none. */
  lastUpdated: string | null;
  teams: RankingRow[];
}

/**
 * DUPLICATED MAPPING: a subset of mapApiRowToTeamSeason in web/src/lib/data.ts
 * (the snake_case -> camelCase step behind getAllTeams), with the same defaults
 * except logoUrl (absolute or null here; web keeps the relative path).
 * If the web mapping changes, change this too, or move the mapping into
 * packages/core and share it.
 */
function mapApiRowToRankingRow(team: Record<string, unknown>): RankingRow {
  const num = (v: unknown): number | null => (v != null && typeof v === 'number' ? v : null);
  return {
    teamId: (team.team_slug as string) || '',
    teamName: (team.team_name as string) || '',
    conference: (team.conference as string) || 'Ind',
    record: (team.record as string) || '0-0',
    season: (team.season_display as string) || '',
    rank: (team.rank as number) ?? 0,
    adjEM: (team.adj_em as number) ?? 0,
    adjO: (team.adj_o as number) ?? 0,
    adjD: (team.adj_d as number) ?? 0,
    adjTempo: (team.adj_tempo as number) ?? 0,
    four_factor_index_100: num(team.four_factor_index_100),
    tournament_seed: (team.tournament_seed as number) ?? null,
    logoUrl: resolveLogoUrl(team.team_logo as string | null),
  };
}

// One in-flight or finished request per season, so Home, Rankings and the team
// screen share a single download. Failed requests are dropped so Retry refetches.
const rankingsCache = new Map<string, Promise<RankingsData>>();

/**
 * NCAA team rankings for a season (the current one when omitted). Unlike
 * web's getAllTeams, a failed request throws (with core's readable message)
 * so screens can show it. Pass `force` to bypass the cache.
 */
export function fetchRankings(season?: number, options: { force?: boolean } = {}): Promise<RankingsData> {
  const key = season ? String(season) : 'current';
  const cached = rankingsCache.get(key);
  if (cached && !options.force) return cached;

  const query = season ? `?season=${season}` : '';
  const request = api
    .getJson<{ results?: Record<string, unknown>[] }>(api.rawUrl(`${API_RANKINGS_PATH}${query}`))
    .then((json): RankingsData => {
      const results = json.results ?? [];
      const teams = results.map(mapApiRowToRankingRow);
      const timestamps = results
        .map((r) => (r.updated_at as string | undefined) || (r.computed_at as string | undefined))
        .filter((t): t is string => Boolean(t));
      return {
        season: teams[0]?.season || (season ? `${season - 1}-${String(season).slice(2)}` : ''),
        lastUpdated: timestamps.length ? timestamps.reduce((a, b) => (a > b ? a : b)) : null,
        teams,
      };
    });

  rankingsCache.set(key, request);
  request.catch(() => rankingsCache.delete(key));
  return request;
}

/** Seasons that have computed ratings, newest first (same call as web's getAllSeasons). */
export async function fetchSeasons(): Promise<SeasonInfo[]> {
  const json = await api.getJson<SeasonInfo[] | { results?: SeasonInfo[] }>(
    api.rawUrl(`${API_SEASONS_PATH}?has_ratings=true`),
  );
  return Array.isArray(json) ? json : (json.results ?? []);
}

const NBA_API_PATH = getSport('nba').apiPrefix;

export type NbaSeasonType = 'regular' | 'playoffs';

/** One /api/nba/rankings/ row (core's NBATeamSeasonRatings, snake_case as the API sends it) plus an absolute logo URL. */
export type NbaRankingRow = NBATeamSeasonRatings & {
  /** Absolute URL, or null when the team has no logo. */
  logoUrl: string | null;
};

export interface NbaRankingsData {
  /** Season label such as "2025-26"; empty when there are no rows. */
  season: string;
  /** Latest ratings timestamp across the rows, or null if there are none. */
  lastUpdated: string | null;
  teams: NbaRankingRow[];
}

// Same idea as rankingsCache: one request per season and season type, shared by Home and Rankings.
const nbaRankingsCache = new Map<string, Promise<NbaRankingsData>>();

/**
 * NBA team ratings for a season (the current one when omitted) and season
 * type (the API's default when omitted). Same endpoint as getRankings in
 * web/src/lib/nba-api.ts; a failed request throws so screens can show it.
 * Pass `force` to bypass the cache.
 */
export function fetchNbaRankings(
  season?: number,
  seasonType?: NbaSeasonType,
  options: { force?: boolean } = {},
): Promise<NbaRankingsData> {
  const key = `${season ?? 'current'}:${seasonType ?? 'default'}`;
  const cached = nbaRankingsCache.get(key);
  if (cached && !options.force) return cached;

  const params: string[] = [];
  if (season) params.push(`season=${season}`);
  if (seasonType) params.push(`season_type=${seasonType}`);
  const query = params.length ? `?${params.join('&')}` : '';

  const request = api.getJson<unknown>(api.rawUrl(`${NBA_API_PATH}/rankings/${query}`)).then((json): NbaRankingsData => {
    const teams = unwrapResults<NBATeamSeasonRatings>(json).map((t): NbaRankingRow => ({ ...t, logoUrl: resolveLogoUrl(t.team_logo_url) }));
    const timestamps = teams.map((t) => t.updated_at).filter(Boolean);
    return {
      season: teams[0]?.season_display ?? '',
      lastUpdated: timestamps.length ? timestamps.reduce((a, b) => (a > b ? a : b)) : null,
      teams,
    };
  });

  nbaRankingsCache.set(key, request);
  request.catch(() => nbaRankingsCache.delete(key));
  return request;
}

/** NBA seasons, newest first (same call as getSeasons in web/src/lib/nba-api.ts). */
export async function fetchNbaSeasons(): Promise<NBASeasonInfo[]> {
  return unwrapResults<NBASeasonInfo>(await api.getJson<unknown>(api.rawUrl(`${NBA_API_PATH}/seasons/`)));
}

/**
 * The NBA Home screen's data: the current regular season's teams as hub rows
 * (the shape SportHub shows), best adjusted net rating first, like the web hub.
 * The ratings endpoint has no win-loss record, so `record` carries "N GP",
 * as the web hub's meta line does.
 */
export async function fetchNbaHubRankings(options: { force?: boolean } = {}): Promise<RankingRow[]> {
  const { teams } = await fetchNbaRankings(undefined, undefined, options);
  return [...teams]
    .sort((a, b) => (a.rank_adj_net ?? 999) - (b.rank_adj_net ?? 999))
    .map((t) => ({
      teamId: t.team_slug,
      teamName: t.team_name,
      conference: t.team_conference,
      record: `${t.games} GP`,
      season: t.season_display,
      rank: t.rank_adj_net ?? 0,
      adjEM: t.adj_net ?? 0,
      adjO: t.adj_off ?? 0,
      adjD: t.adj_def ?? 0,
      adjTempo: t.pace ?? 0,
      four_factor_index_100: null,
      tournament_seed: null,
      logoUrl: t.logoUrl,
    }));
}

/**
 * The fields the player tables use from one /api/players/ (NCAA) or
 * /api/nba/players/ (NBA) row. The API sends about 100 fields per player and
 * the NCAA list has thousands of players, so the rest are dropped here.
 * Field names are the API's, so core's helpers (meetsAttemptFloor,
 * nbaRowMeetsPlayingTime) can read the row directly.
 */
export interface PlayerRow {
  /** Unique per row: NCAA player_id, NBA row id. */
  rowId: string;
  player_name: string;
  team_name: string | null;
  team_slug: string | null;
  team_abbreviation: string | null;
  /** Absolute URL, or null when the team has no logo. */
  logoUrl: string | null;
  position: string | null;
  age: number | null;
  gp: number;
  mpg: number | null;
  bpr: number | null;
  obpr: number | null;
  dbpr: number | null;
  wins_added: number | null;
  /** Possessions: NCAA off_poss, NBA on_court_poss. */
  poss: number | null;
  on_court_poss: number | null;
  /** NCAA: 'rapm' when MPR comes from lineup data, anything else is a box-score estimate. */
  bpr_source: string | null;
  rating_scale?: RatingScale;
  nba_archetype: string | null;
  pts: number | null;
  reb: number | null;
  ast: number | null;
  stl: number | null;
  blk: number | null;
  tov: number | null;
  fg_pct: number | null;
  fg3_pct: number | null;
  ft_pct: number | null;
  ts_pct: number | null;
  fg3a_pg: number | null;
  fta_pg: number | null;
}

function mapPlayerRow(raw: Record<string, unknown>, sport: 'ncaa' | 'nba'): PlayerRow {
  const num = (v: unknown): number | null => (typeof v === 'number' ? v : null);
  const str = (v: unknown): string | null => (typeof v === 'string' && v ? v : null);
  const nba = sport === 'nba';
  return {
    rowId: String(nba ? raw.id : raw.player_id),
    player_name: str(raw.player_name) ?? '',
    team_name: str(raw.team_name),
    team_slug: str(raw.team_slug),
    team_abbreviation: str(raw.team_abbreviation),
    logoUrl: resolveLogoUrl(str(nba ? raw.team_logo_url : raw.team_logo)),
    position: str(raw.position),
    age: num(raw.age),
    gp: num(raw.gp) ?? 0,
    mpg: num(raw.mpg),
    bpr: num(raw.bpr),
    obpr: num(raw.obpr),
    dbpr: num(raw.dbpr),
    wins_added: num(raw.wins_added),
    poss: num(nba ? raw.on_court_poss : raw.off_poss),
    on_court_poss: num(raw.on_court_poss),
    bpr_source: str(raw.bpr_source),
    rating_scale: (str(raw.rating_scale) ?? undefined) as RatingScale | undefined,
    nba_archetype: str(raw.nba_archetype),
    pts: num(raw.pts),
    reb: num(raw.reb),
    ast: num(raw.ast),
    stl: num(raw.stl),
    blk: num(raw.blk),
    tov: num(raw.tov),
    fg_pct: num(raw.fg_pct),
    fg3_pct: num(raw.fg3_pct),
    ft_pct: num(raw.ft_pct),
    ts_pct: num(raw.ts_pct),
    fg3a_pg: num(raw.fg3a_pg),
    fta_pg: num(raw.fta_pg),
  };
}

const playersCache = new Map<string, Promise<PlayerRow[]>>();

function fetchPlayers(sport: 'ncaa' | 'nba', path: string, key: string, force: boolean | undefined): Promise<PlayerRow[]> {
  const cached = playersCache.get(key);
  if (cached && !force) return cached;
  const request = api
    .getJson<unknown>(api.rawUrl(path))
    .then((json) => unwrapResults<Record<string, unknown>>(json).map((raw) => mapPlayerRow(raw, sport)));
  playersCache.set(key, request);
  request.catch(() => playersCache.delete(key));
  return request;
}

/**
 * Every NCAA player with at least one game for a season (the current one when
 * omitted), same call as the website's players page (getLeaguePlayers in
 * web/src/lib/api.ts). The response is large (about 11 MB for a full
 * season), so it is cached per season. Pass `force` to bypass the cache.
 */
export function fetchNcaaPlayers(season?: number, options: { force?: boolean } = {}): Promise<PlayerRow[]> {
  const params = [...(season ? [`season=${season}`] : []), 'ordering=-pts', 'min_gp=1'];
  return fetchPlayers('ncaa', `${getSport('ncaa').apiPrefix}/players/?${params.join('&')}`, `ncaa:${season ?? 'current'}`, options.force);
}

/**
 * Every NBA player with at least one game for a season and season type, same
 * call as the website's players page (getLeaguePlayers in web/src/lib/nba-api.ts).
 */
export function fetchNbaPlayers(
  season: number | undefined,
  seasonType: NbaSeasonType,
  options: { force?: boolean } = {},
): Promise<PlayerRow[]> {
  const params = [...(season ? [`season=${season}`] : []), 'ordering=-pts', 'min_gp=1', `season_type=${seasonType}`];
  return fetchPlayers('nba', `${NBA_API_PATH}/players/?${params.join('&')}`, `nba:${season ?? 'current'}:${seasonType}`, options.force);
}

/**
 * NCAA efficiency landscape for a season (the current one when omitted): every
 * D-I team, with the tier lines. Same call as web's api.getLandscape with the
 * website's default `top` (all teams).
 */
export function fetchNcaaLandscape(season?: number): Promise<EfficiencyLandscapeData> {
  const params = [...(season ? [`season=${season}`] : []), 'top=365'];
  return api.getJson<EfficiencyLandscapeData>(api.rawUrl(`/api/viz/landscape/?${params.join('&')}`));
}

/** NCAA conferences for a season (the current one when omitted), as web's api.getConferences. */
export async function fetchConferences(season?: number): Promise<Conference[]> {
  const query = season ? `?season=${season}` : '';
  const json = await api.getJson<Conference[] | { results?: Conference[] }>(api.rawUrl(`/api/conferences/${query}`));
  return Array.isArray(json) ? json : (json.results ?? []);
}

/**
 * NBA efficiency landscape for a season (the current one when omitted). The
 * endpoint is under the NCAA API namespace, as in web's api.getNBALandscape.
 */
export function fetchNbaLandscape(season?: number): Promise<NBALandscapeData> {
  const query = season ? `?season=${season}` : '';
  return api.getJson<NBALandscapeData>(api.rawUrl(`/api/viz/nba-landscape/${query}`));
}

/** A `?a=1&b=2` query string from the params that are set; empty when none are. */
function query(params: Record<string, string | number | boolean | undefined>): string {
  const parts = Object.entries(params)
    .filter(([, value]) => value !== undefined)
    .map(([key, value]) => `${key}=${encodeURIComponent(String(value))}`);
  return parts.length ? `?${parts.join('&')}` : '';
}

/** NCAA Trapezoid of Excellence: same call as web's api.getTrapezoid (all teams unless `top` is given). */
export function fetchTrapezoid(season?: number, conference?: string, top = 365): Promise<TrapezoidData> {
  return api.getJson<TrapezoidData>(api.rawUrl(`/api/viz/trapezoid/${query({ season, conference, top })}`));
}

/** NBA Luck chart: same call as web's api.getNBALuckChart. */
export function fetchNbaLuckChart(season?: number): Promise<NBALuckChartData> {
  return api.getJson<NBALuckChartData>(api.rawUrl(`/api/viz/nba-luck-chart/${query({ season })}`));
}

/** NCAA Crystal Ball: same call as web's api.getCrystalBall. */
export function fetchCrystalBall(season?: number, filter: 'all' | 'tournament' = 'all'): Promise<CrystalBallData> {
  return api.getJson<CrystalBallData>(api.rawUrl(`/api/viz/crystal-ball/${query({ season, filter })}`));
}

/** NBA Crystal Ball: same call as web's api.getNBACrystalBall. */
export function fetchNbaCrystalBall(season?: number): Promise<NBACrystalBallData> {
  return api.getJson<NBACrystalBallData>(api.rawUrl(`/api/viz/nba-crystal-ball/${query({ season })}`));
}

/**
 * NCAA Cinderella Index: same call as web's api.getCinderella. Web's page
 * default is "Seeds 9-16" with show_all on until the season has a bracket.
 */
export function fetchCinderella(
  season: number | undefined,
  options: { minSeed: number; maxSeed: number; showAll: boolean },
): Promise<CinderellaData> {
  return api.getJson<CinderellaData>(
    api.rawUrl(`/api/viz/cinderella/${query({ season, min_seed: options.minSeed, max_seed: options.maxSeed, show_all: options.showAll })}`),
  );
}

/**
 * The API's season year for a label: "2025-26" -> 2026 (the ending year),
 * the same rule web's TeamPageTabs uses. Null if the label is not "YYYY-YY".
 */
export function seasonYearFromLabel(label: string): number | null {
  const start = parseInt(label.split('-')[0], 10);
  return Number.isNaN(start) ? null : start + 1;
}

/**
 * One game from /api/teams/<slug>/gamelog/. Only the fields the app shows are
 * typed; the API sends about 60 more. Percentages are percentage points
 * (64.3 means 64.3%).
 */
export interface GameLogEntry {
  id: number;
  /** Id for /ncaa/games/<game_id> on the website, when the game has a detail page. */
  game_id: number | null;
  game_date: string;
  opponent_name: string;
  opponent_slug: string | null;
  opponent_is_d1: boolean;
  home_away: 'H' | 'A' | 'N';
  result: 'W' | 'L';
  went_to_ot: boolean;
  pts: number;
  /** Team points minus opponent points; null when unknown. */
  margin: number | null;
  ortg: number | null;
  drtg: number | null;
  efg_pct: number | null;
  tov_pct: number | null;
  orb_pct: number | null;
  ftr: number | null;
}

/**
 * A team's games for one season (the API's ending-year number, e.g. 2026).
 * Same endpoint as fetchTeamGameLog in web/src/lib/api.ts; unlike web, a
 * failed request throws so the screen can offer Retry.
 */
export async function fetchTeamGameLog(teamId: string, seasonYear: number): Promise<GameLogEntry[]> {
  const json = await api.getJson<{ game_log?: GameLogEntry[] }>(
    api.rawUrl(`/api/teams/${encodeURIComponent(teamId)}/gamelog/?season=${seasonYear}`),
  );
  return json.game_log ?? [];
}

const API_FAVORITES_PATH = '/api/favorites/';

/** /api/favorites/ response for GET and PUT. team_slugs are newest first. */
interface FavoritesResponse {
  device_id: string;
  team_slugs: string[];
}

/**
 * The device's saved My Teams, newest first. The ids are team slugs, the same
 * value as RankingRow.teamId. An unknown device gets an empty list.
 */
export async function fetchFavoriteTeamIds(deviceId: string): Promise<string[]> {
  const json = await api.getJson<FavoritesResponse>(
    api.rawUrl(`${API_FAVORITES_PATH}?device_id=${encodeURIComponent(deviceId)}`),
  );
  return json.team_slugs ?? [];
}

/**
 * Replace the device's whole My Teams list (newest first) with PUT
 * /api/favorites/ and return the list the server saved. The ids are team slugs, the same value as RankingRow.teamId.
 * Throws with the server's message on a bad request (unknown slug, more than 50, ...).
 */
export async function saveFavoriteTeamIds(deviceId: string, teamIds: string[]): Promise<string[]> {
  const json = await api.putJson<FavoritesResponse>(api.rawUrl(API_FAVORITES_PATH), {
    device_id: deviceId,
    team_slugs: teamIds,
  });
  return json.team_slugs ?? [];
}

/** What the win-probability chart needs from /api/games/<id>/detail/. Small and serializable. */
export interface WPChartData {
  gameId: number;
  date: string;
  homeTeam: GameTeamRef;
  awayTeam: GameTeamRef;
  curve: WPPoint[];
}

const SAMPLE_GAME_CANDIDATES = 5;

/**
 * A recent finished game that has a win-probability curve, for the dev gate
 * screen. Game ids differ between databases, so the id is looked up rather
 * than hard-coded.
 */
export async function fetchSampleWPChartData(): Promise<WPChartData> {
  const list = await api.getJson<{ results?: { id: number; status?: string }[] }>(api.rawUrl('/api/games/'));
  const finals = (list.results ?? []).filter((g) => g.status === 'final').slice(0, SAMPLE_GAME_CANDIDATES);
  for (const game of finals) {
    const detail = await api.getJson<GameDetailResponse>(api.rawUrl(`/api/games/${game.id}/detail/`));
    if (detail.wp_curve?.length) {
      return {
        gameId: detail.game_meta.id,
        date: detail.game_meta.date,
        homeTeam: detail.game_meta.home_team,
        awayTeam: detail.game_meta.away_team,
        curve: detail.wp_curve,
      };
    }
  }
  throw new Error('No recent game has a win-probability curve.');
}
