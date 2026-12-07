import { FEATURES } from '@macfax/core/config/features';
import { NCAA_FIRST_SUBSTITUTION_SEASON, NO_SUBSTITUTION_NOTE } from '@macfax/core/config/ncaa';
import { autoNbaMinPoss, autoNcaaMinMinutes, NBA_NATIVE_MIN_PER_TEAM_GAME, nbaRowMeetsPlayingTime } from '@macfax/core/lib/playerThresholds';
import {
  formatPlayerMetric,
  meetsAttemptFloor,
  NBA_IMPACT_METRICS,
  NCAA_IMPACT_METRICS,
  PLAYER_TRADITIONAL_METRICS,
  type PlayerMetricMeta,
} from '@macfax/core/lib/playerMetricMetadata';
import { computeRanks, type RankData } from '@macfax/core/lib/rankingUtils';
import type { SportId } from '@macfax/core/config/sports';
import { type ColumnDef } from '@tanstack/react-table';
import { useMemo, useState } from 'react';
import { Pressable, Text, View } from 'react-native';

import { DataTable } from '@/src/components/DataTable';
import { MetricCell } from '@/src/components/MetricCell';
import { SeasonSelect } from '@/src/components/SeasonSelect';
import { Check } from '@/src/components/ui/icons';
import { Container } from '@/src/components/ui/Screen';
import { SegmentedControl } from '@/src/components/ui/SegmentedControl';
import { AsyncView } from '@/src/components/ui/StateViews';
import { TeamLogo } from '@/src/components/ui/TeamLogo';
import {
  fetchNbaPlayers,
  fetchNbaRankings,
  fetchNbaSeasons,
  fetchNcaaPlayers,
  fetchSeasons,
  type NbaSeasonType,
  type PlayerRow,
} from '@/src/lib/api';
import { nbaNoDataMessage } from '@/src/lib/format';
import { useAsync } from '@/src/lib/useAsync';
import { palette } from '@/src/theme/tokens';

/** First NCAA season with player-level data (same cutoff as web's NCAAPlayerRankingsTable). */
const NCAA_FIRST_PLAYER_SEASON = 2020;
/** Rank numbers beside values stop here; heat colors still cover everyone (as on web). */
const MAX_SUPERSCRIPT_RANK = 100;

const SEASON_TYPES: { id: NbaSeasonType; label: string }[] = [
  { id: 'regular', label: 'Regular season' },
  { id: 'playoffs', label: 'Playoffs' },
];

// W.Add is on the row but not in core's metric lists, so it is defined here (as on web).
const WINS_ADDED_META: PlayerMetricMeta = {
  key: 'wins_added',
  label: 'W.Add',
  tooltip: 'Wins Added above replacement.',
  format: 'signed1',
  better: 'higher',
  showRank: true,
  heatmap: true,
};

const NBA_ROLE_LABELS: Record<string, string> = {
  creator: 'Creator',
  scorer: 'Scorer',
  interior: 'Interior',
  three_and_d: '3&D',
  stretch: 'Stretch',
  connector: 'Connector',
};

/** A table column that shows one number from a PlayerRow, as a MetricCell. */
interface MetricSpec {
  /** Column id, also the key into the rank maps. */
  id: string;
  field: keyof PlayerRow;
  meta: PlayerMetricMeta;
  width?: number;
}

type TableView = 'impact' | 'traditional';
type Ranks = Map<string, Map<string, RankData>>;

const TRADITIONAL_KEYS = ['pts', 'reb', 'ast', 'stl', 'blk', 'tov', 'fg_pct', 'fg3_pct', 'ft_pct', 'ts_pct'] as const;

function metaLookup(sportId: SportId): Record<string, PlayerMetricMeta> {
  const map: Record<string, PlayerMetricMeta> = { wins_added: WINS_ADDED_META };
  for (const m of [...PLAYER_TRADITIONAL_METRICS, ...(sportId === 'nba' ? NBA_IMPACT_METRICS : NCAA_IMPACT_METRICS)]) map[m.key] = m;
  return map;
}

/** The MPR columns, in the order of web's Impact tab. W.Add is left out when the season has none. */
function impactSpecs(sportId: SportId, meta: Record<string, PlayerMetricMeta>, hasWinsAdded: boolean): MetricSpec[] {
  const poss = meta[sportId === 'nba' ? 'on_court_poss' : 'off_poss'];
  return [
    { id: 'bpr', field: 'bpr', meta: meta.bpr, width: 112 },
    { id: 'obpr', field: 'obpr', meta: meta.obpr },
    { id: 'dbpr', field: 'dbpr', meta: meta.dbpr },
    ...(hasWinsAdded ? [{ id: 'wins_added', field: 'wins_added' as const, meta: meta.wins_added }] : []),
    { id: 'poss', field: 'poss', meta: poss },
  ];
}

/** Web opens on Traditional when a season has no MPR yet (and NBA playoffs have none): MPR if present, then the box stats. */
function traditionalSpecs(meta: Record<string, PlayerMetricMeta>, hasBpr: boolean): MetricSpec[] {
  return [
    ...(hasBpr ? [{ id: 'bpr', field: 'bpr' as const, meta: meta.bpr, width: 92 }] : []),
    ...TRADITIONAL_KEYS.map((key) => ({ id: key, field: key, meta: meta[key] })),
  ];
}

function buildColumns(opts: {
  sportId: SportId;
  specs: MetricSpec[];
  ranks: Ranks;
  rankId: string;
  hasArchetype: boolean;
  /** NCAA before substitution data: every MPR and W.Add is a box-score estimate. */
  noSubstitutions: boolean;
}): ColumnDef<PlayerRow, any>[] {
  const { sportId, specs, ranks, rankId, hasArchetype, noSubstitutions } = opts;
  const nba = sportId === 'nba';

  const metricColumn = ({ id, field, meta, width = 78 }: MetricSpec): ColumnDef<PlayerRow, any> => ({
    id,
    // Missing values are undefined (not null) so they sort last in both directions.
    accessorFn: (row) => (row[field] as number | null) ?? undefined,
    header: meta.label,
    sortDescFirst: meta.better !== 'lower',
    sortUndefined: 'last',
    enableGlobalFilter: false,
    meta: { width, custom: true },
    cell: (info) => {
      const row = info.row.original;
      const value = info.getValue() as number | undefined;
      // Below an attempt floor a shooting % is shown plain: no heat, no rank.
      const graded = meetsAttemptFloor(row, meta.key);
      // MPR and W.Add that do not come from lineup data get a † (NCAA only).
      const estimate = !nba && (id === 'bpr' || id === 'wins_added') && value != null && (noSubstitutions || row.bpr_source !== 'rapm');
      return (
        <MetricCell
          value={value}
          formatValue={(v) => formatPlayerMetric(v, meta.format)}
          better={meta.better}
          heatmap={graded && meta.heatmap}
          showRank={graded && meta.showRank}
          maxRank={MAX_SUPERSCRIPT_RANK}
          rankData={graded ? ranks.get(id)?.get(row.rowId) : undefined}
          marker={estimate ? <Text className="ml-0.5 font-sans text-[10px] text-ink-fg2">†</Text> : undefined}
        />
      );
    },
  });

  const numberColumn = (id: 'gp' | 'age', header: string, width: number): ColumnDef<PlayerRow, any> => ({
    id,
    accessorFn: (row) => row[id] ?? undefined,
    header,
    sortUndefined: 'last',
    sortDescFirst: id === 'gp',
    enableGlobalFilter: false,
    meta: { width, align: 'right' },
    cell: (info) => (info.getValue() as number | undefined) ?? '-',
  });

  return [
    {
      id: 'rk',
      header: 'Rk',
      enableSorting: false,
      enableGlobalFilter: false,
      meta: { width: 48, align: 'right' },
      // The rank of the view's main metric (MPR, or PPG on the Traditional fallback), so it stays with the player when the sort changes.
      cell: (info) => ranks.get(rankId)?.get(info.row.original.rowId)?.rank ?? '-',
    },
    {
      accessorKey: 'player_name',
      header: 'Player',
      meta: { width: 170, grow: true, custom: true },
      // Rows do not open a player page yet.
      cell: (info) => (
        <Text numberOfLines={1} className="font-sans-medium text-sm text-text-onDark">
          {info.getValue() as string}
        </Text>
      ),
    },
    {
      accessorKey: 'team_name',
      header: 'Team',
      meta: { width: nba ? 92 : 168, custom: true },
      // Logo plus name (NCAA) or abbreviation (NBA), as on web.
      cell: (info) => {
        const row = info.row.original;
        if (!row.team_name) return <Text className="font-sans text-sm text-ink-fg2">-</Text>;
        return (
          <View className="flex-row items-center gap-2">
            <TeamLogo uri={row.logoUrl} name={row.team_name} size={22} />
            <Text numberOfLines={1} className="flex-1 font-sans-medium text-sm text-text-onDark">
              {nba ? (row.team_abbreviation ?? row.team_name) : row.team_name}
            </Text>
          </View>
        );
      },
    },
    nba
      ? numberColumn('age', 'Age', 52)
      : {
          accessorKey: 'position',
          header: 'Pos',
          enableSorting: false,
          enableGlobalFilter: false,
          meta: { width: 52, custom: true },
          cell: (info) => <Text className="font-sans text-xs uppercase text-ink-fg2">{(info.getValue() as string | null) || '-'}</Text>,
        },
    numberColumn('gp', 'GP', 52),
    {
      id: 'mpg',
      accessorFn: (row) => row.mpg ?? undefined,
      header: 'MPG',
      sortUndefined: 'last',
      sortDescFirst: true,
      enableGlobalFilter: false,
      meta: { width: 60, align: 'right' },
      cell: (info) => ((info.getValue() as number | undefined) ?? 0).toFixed(1),
    },
    ...specs.map(metricColumn),
    ...(nba && hasArchetype
      ? [
          {
            id: 'role',
            accessorFn: (row: PlayerRow) => row.nba_archetype ?? '',
            header: 'Role',
            enableSorting: false,
            enableGlobalFilter: false,
            meta: { width: 84 },
            cell: (info: { row: { original: PlayerRow } }) =>
              info.row.original.nba_archetype ? (NBA_ROLE_LABELS[info.row.original.nba_archetype] ?? info.row.original.nba_archetype) : '-',
          } as ColumnDef<PlayerRow, any>,
        ]
      : []),
  ];
}

const getRowId = (row: PlayerRow) => row.rowId;

interface PlayersTableProps {
  rows: PlayerRow[];
  sportId: SportId;
  /** The season's ending year, once known; decides the NCAA † footnote. */
  seasonYear: number | undefined;
  isPlayoffs: boolean;
  /** NBA team slug -> games played, for the Auto playing-time rule on native-scale rows. */
  teamGames: Readonly<Record<string, number>>;
  includeBoxEstimates: boolean;
  onIncludeBoxEstimates: (include: boolean) => void;
}

/**
 * The player table for one loaded season. Shows the default view of web's
 * player tables: MPR impact (Poss, W.Add), or the box stats where web opens
 * on Traditional (a season with no MPR yet, and NBA playoffs). The playing-time
 * filter is web's "Auto" option.
 */
function PlayersTable({ rows, sportId, seasonYear, isPlayoffs, teamGames, includeBoxEstimates, onIncludeBoxEstimates }: PlayersTableProps) {
  const nba = sportId === 'nba';
  const hasBpr = useMemo(() => rows.some((p) => p.bpr != null), [rows]);
  const view: TableView = !hasBpr || (nba && isPlayoffs) ? 'traditional' : 'impact';
  const hasWinsAdded = useMemo(
    () => nba || (FEATURES.ncaaPlayerWinsAdded && rows.some((p) => p.wins_added != null)),
    [nba, rows],
  );
  const hasArchetype = useMemo(() => rows.some((p) => p.nba_archetype), [rows]);
  const noSubstitutions = !nba && seasonYear != null && seasonYear < NCAA_FIRST_SUBSTITUTION_SEASON;

  // Auto playing-time floor, scaled to games played so far (core's playerThresholds).
  const { qualified, minLabel } = useMemo(() => {
    if (!nba) {
      const min = autoNcaaMinMinutes(rows);
      return { qualified: rows.filter((p) => (p.mpg ?? 0) * p.gp >= min), minLabel: `Auto · min ${min} min` };
    }
    if (isPlayoffs) return { qualified: rows, minLabel: null };
    const min = autoNbaMinPoss(rows);
    const native = rows.some((p) => p.rating_scale === 'native-1');
    return {
      qualified: rows.filter((p) => nbaRowMeetsPlayingTime(p, true, min, teamGames)),
      minLabel: native ? `Auto · min ${NBA_NATIVE_MIN_PER_TEAM_GAME} min × team games` : `Auto · min ${min} poss`,
    };
  }, [rows, nba, isPlayoffs, teamGames]);

  // NCAA MPR: lineup-rated players only, unless box-score estimates are switched on (never players with no MPR).
  const pool = useMemo(() => {
    if (nba || view !== 'impact') return qualified;
    return qualified.filter(includeBoxEstimates ? (p) => p.bpr != null : (p) => p.bpr_source === 'rapm');
  }, [qualified, nba, view, includeBoxEstimates]);

  const meta = useMemo(() => metaLookup(sportId), [sportId]);
  const specs = useMemo(
    () => (view === 'impact' ? impactSpecs(sportId, meta, hasWinsAdded) : traditionalSpecs(meta, hasBpr)),
    [view, sportId, meta, hasWinsAdded, hasBpr],
  );

  // Ranks and heat compare players in the pool, so colors mean the same thing whatever the search shows.
  const ranks = useMemo(() => {
    const result: Ranks = new Map();
    for (const spec of specs) {
      const entries = pool.map((p) => ({
        id: p.rowId,
        value: meetsAttemptFloor(p, spec.meta.key) ? (p[spec.field] as number | null) : null,
      }));
      result.set(spec.id, computeRanks(entries, spec.meta.better));
    }
    return result;
  }, [pool, specs]);

  // The metric the table opens sorted by, and whose rank the Rk column shows: MPR, or PPG on the Traditional fallback.
  const mainId = view === 'impact' ? 'bpr' : 'pts';
  const columns = useMemo(
    () => buildColumns({ sportId, specs, ranks, rankId: mainId, hasArchetype, noSubstitutions }),
    [sportId, specs, ranks, mainId, hasArchetype, noSubstitutions],
  );
  const initialSorting = useMemo(() => [{ id: mainId, desc: true }], [mainId]);

  const toolbar = (
    <View className="flex-row flex-wrap items-center gap-3">
      {!nba && view === 'impact' ? (
        <Pressable
          onPress={() => onIncludeBoxEstimates(!includeBoxEstimates)}
          accessibilityRole="checkbox"
          accessibilityState={{ checked: includeBoxEstimates }}
          className="h-10 flex-row items-center gap-2 rounded-lg border border-ink-line bg-ink-2 px-3 active:border-brand"
        >
          <View
            className={`h-4 w-4 items-center justify-center rounded border ${includeBoxEstimates ? 'border-brand bg-brand' : 'border-ink-line'}`}
          >
            {includeBoxEstimates ? <Check color={palette.textOnDark} size={12} strokeWidth={3} /> : null}
          </View>
          <Text className="font-sans-medium text-sm text-text-onDark">Include box-score-only estimates</Text>
        </Pressable>
      ) : null}
      {minLabel ? <Text className="font-sans text-xs text-ink-fg2">{minLabel}</Text> : null}
    </View>
  );

  return (
    <>
      {noSubstitutions ? <Text className="pb-3 font-sans text-xs text-ink-fg2">† {NO_SUBSTITUTION_NOTE}.</Text> : null}
      <DataTable
        key={view}
        data={pool}
        columns={columns}
        getRowId={getRowId}
        initialSorting={initialSorting}
        searchPlaceholder="Search players or teams..."
        emptyTitle="No players found. Try adjusting the filters."
        toolbar={toolbar}
      />
    </>
  );
}

/**
 * Players view of the Rankings tab, for the selected sport: web's NCAA and NBA
 * player ratings pages, default view only (MPR impact; no extra tabs, conference
 * or position filters). Rows do not open a player page yet.
 */
export function PlayerRankings({ sportId }: { sportId: SportId }) {
  const nba = sportId === 'nba';
  // undefined = the API's current season, same as web without ?season=.
  const [season, setSeason] = useState<number | undefined>(undefined);
  const [seasonType, setSeasonType] = useState<NbaSeasonType>('regular');
  const [includeBoxEstimates, setIncludeBoxEstimates] = useState(false);

  const seasons = useAsync(async () => {
    if (nba) return fetchNbaSeasons();
    return (await fetchSeasons()).filter((s) => s.year >= NCAA_FIRST_PLAYER_SEASON).sort((a, b) => b.year - a.year);
  }, [nba]);

  const players = useAsync(
    async ({ force }) => {
      if (!nba) return { rows: await fetchNcaaPlayers(season, { force }), teamGames: {} as Record<string, number> };
      // Team games come from the same season's team ratings; without them the Auto rule falls back to possessions.
      const [rows, teamRatings] = await Promise.all([
        fetchNbaPlayers(season, seasonType, { force }),
        fetchNbaRankings(season, seasonType, { force }).catch(() => null),
      ]);
      const teamGames = Object.fromEntries((teamRatings?.teams ?? []).map((t) => [t.team_slug, t.games]));
      return { rows, teamGames };
    },
    [nba, season, seasonType],
  );

  const selected =
    seasons.status === 'ready' ? (seasons.data.find((s) => (season ? s.year === season : s.is_current)) ?? seasons.data[0]) : undefined;
  const isPlayoffs = nba && seasonType === 'playoffs';
  const noData = nba ? nbaNoDataMessage(seasonType, selected?.display_name) : `No player ratings for ${selected?.display_name ?? 'this season'} yet.`;

  return (
    <View className="flex-1 bg-bg">
      <View className="border-b border-ink-line bg-ink">
        <Container className="gap-2 py-5 md:py-8">
          <Text className="font-display-semibold text-[13px] uppercase tracking-[2px] text-brand">
            {nba ? 'Pro Basketball' : 'College Basketball'}
            {selected ? ` · ${selected.display_name}` : ''}
            {isPlayoffs ? ' · Playoffs' : ''}
          </Text>
          <Text className="font-display text-3xl uppercase text-text-onDark md:text-5xl">{nba ? 'NBA' : 'NCAA'} Player Ratings</Text>
          <Text className="hidden font-sans text-[15px] text-ink-fg2 md:flex">
            {nba ? 'MPR impact for every NBA player.' : 'MPR impact for every Division I player.'}
          </Text>
        </Container>
      </View>

      <Container className="flex-1 pt-4">
        {/* Above the table, not in its toolbar: a season with no rows shows an empty state, and the way back must stay on screen. */}
        <View className="flex-row flex-wrap items-center gap-3 pb-3">
          {seasons.status === 'ready' ? <SeasonSelect seasons={seasons.data} value={season} onChange={setSeason} /> : null}
          {nba ? <SegmentedControl value={seasonType} options={SEASON_TYPES} onChange={setSeasonType} /> : null}
        </View>
        <AsyncView
          state={players}
          loadingLabel="Loading players…"
          errorTitle="Could not load players"
          isEmpty={(data) => data.rows.length === 0}
          emptyTitle={noData}
        >
          {(data) => (
            <PlayersTable
              rows={data.rows}
              sportId={sportId}
              seasonYear={selected?.year}
              isPlayoffs={isPlayoffs}
              teamGames={data.teamGames}
              includeBoxEstimates={includeBoxEstimates}
              onIncludeBoxEstimates={setIncludeBoxEstimates}
            />
          )}
        </AsyncView>
      </Container>
    </View>
  );
}
