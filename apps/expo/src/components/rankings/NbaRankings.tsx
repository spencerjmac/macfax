import { NBA_METRIC_DEFINITIONS } from '@macfax/core/config/nba';
import { computeRanks, type RankData } from '@macfax/core/lib/rankingUtils';
import { type ColumnDef } from '@tanstack/react-table';
import { useMemo, useState } from 'react';
import { Pressable, Text, View } from 'react-native';

import { DataTable } from '@/src/components/DataTable';
import { MetricCell } from '@/src/components/MetricCell';
import { SeasonSelect } from '@/src/components/SeasonSelect';
import { Container } from '@/src/components/ui/Screen';
import { AsyncView } from '@/src/components/ui/StateViews';
import { TeamLogo } from '@/src/components/ui/TeamLogo';
import { fetchNbaRankings, fetchNbaSeasons, type NbaRankingRow, type NbaSeasonType } from '@/src/lib/api';
import { formatUpdated } from '@/src/lib/format';
import { useAsync } from '@/src/lib/useAsync';

/** The metric columns of web's NBARankingsTable "Overview" tab, in order. Keys index core's NBA_METRIC_DEFINITIONS. */
const METRIC_KEYS = ['adj_net', 'adj_off', 'adj_def', 'pace', 'ffi'] as const;
type MetricKey = (typeof METRIC_KEYS)[number];
type MetricRanks = Map<MetricKey, Map<string, RankData>>;

/**
 * A metric cell: value, small league rank, and heat background, like the NCAA table.
 * Missing values are undefined (not null) so they sort last in both directions.
 */
function metricColumn(key: MetricKey, ranks: MetricRanks): ColumnDef<NbaRankingRow, any> {
  const meta = NBA_METRIC_DEFINITIONS[key];
  return {
    id: key,
    accessorFn: (row) => row[key] ?? undefined,
    header: meta.label,
    sortDescFirst: meta.better === 'higher',
    sortUndefined: 'last',
    enableGlobalFilter: false,
    meta: { width: 92, custom: true },
    cell: (info) => (
      <MetricCell
        value={info.getValue() as number | undefined}
        format={meta.format}
        better={meta.better}
        heatmap={meta.heatmap}
        showRank={meta.showRank}
        rankData={ranks.get(key)?.get(info.row.original.team_slug)}
      />
    ),
  };
}

function buildColumns(ranks: MetricRanks): ColumnDef<NbaRankingRow, any>[] {
  return [
    {
      id: 'rank_adj_net',
      accessorFn: (row) => row.rank_adj_net ?? undefined,
      header: 'Rk',
      sortUndefined: 'last',
      enableGlobalFilter: false,
      meta: { width: 48, align: 'right' },
      cell: (info) => info.getValue() ?? '-',
    },
    {
      accessorKey: 'team_name',
      header: 'Team',
      meta: { width: 200, grow: true, custom: true },
      // No star and no link: starred teams are NCAA-only, and the app has no NBA team page yet.
      cell: (info) => {
        const team = info.row.original;
        return (
          <View className="flex-row items-center gap-2">
            <TeamLogo uri={team.logoUrl} name={team.team_name} size={26} />
            <Text numberOfLines={1} className="flex-1 font-sans-medium text-sm text-text-onDark">
              {team.team_name}
            </Text>
          </View>
        );
      },
    },
    {
      accessorKey: 'team_conference',
      header: 'Conf',
      meta: { width: 64, custom: true },
      cell: (info) => <Text className="font-sans text-xs uppercase text-ink-fg2">{info.getValue() as string}</Text>,
    },
    { accessorKey: 'games', header: 'G', enableGlobalFilter: false, meta: { width: 52, align: 'right' } },
    ...METRIC_KEYS.map((key) => metricColumn(key, ranks)),
  ];
}

const getRowId = (row: NbaRankingRow) => row.team_slug;
const INITIAL_SORTING = [{ id: 'rank_adj_net', desc: false }];

const SEASON_TYPES: { id: NbaSeasonType; label: string }[] = [
  { id: 'regular', label: 'Regular season' },
  { id: 'playoffs', label: 'Playoffs' },
];

/** Regular season / Playoffs switch: the app's stand-in for the <select> in web's NBARankingsTable. */
function SeasonTypeToggle({ value, onChange }: { value: NbaSeasonType; onChange: (type: NbaSeasonType) => void }) {
  return (
    <View className="h-10 flex-row overflow-hidden rounded-lg border border-ink-line bg-ink-2">
      {SEASON_TYPES.map((type, i) => {
        const active = type.id === value;
        return (
          <Pressable
            key={type.id}
            onPress={() => onChange(type.id)}
            accessibilityRole="button"
            accessibilityState={{ selected: active }}
            className={`justify-center px-3 ${i > 0 ? 'border-l border-ink-line' : ''} ${active ? 'bg-brand/20' : 'active:bg-ink-3'}`}
          >
            <Text className={`font-sans-medium text-sm ${active ? 'text-brand2' : 'text-ink-fg'}`}>{type.label}</Text>
          </Pressable>
        );
      })}
    </View>
  );
}

/**
 * NBA team ratings: the Overview columns of web's /nba/ratings, with season
 * and regular season / playoffs pickers. Rows do not open a team page yet.
 * Not ported: the Four Factors and Traditional tabs and the conference filter.
 */
export function NbaRankings() {
  // undefined = the API's current season, same as web without ?season=.
  const [season, setSeason] = useState<number | undefined>(undefined);
  const [seasonType, setSeasonType] = useState<NbaSeasonType>('regular');

  const seasons = useAsync(() => fetchNbaSeasons(), []);
  const rankings = useAsync(({ force }) => fetchNbaRankings(season, seasonType, { force }), [season, seasonType]);

  const teams = rankings.status === 'ready' ? rankings.data.teams : null;

  // Ranks come from all 30 teams, so heat colors mean the same thing whatever the search shows.
  const columns = useMemo(() => {
    const ranks: MetricRanks = new Map();
    for (const key of METRIC_KEYS) {
      const entries = (teams ?? []).map((t) => ({ id: t.team_slug, value: t[key] }));
      ranks.set(key, computeRanks(entries, NBA_METRIC_DEFINITIONS[key].better));
    }
    return buildColumns(ranks);
  }, [teams]);

  const seasonLabel = rankings.status === 'ready' ? rankings.data.season : '';
  const updated = rankings.status === 'ready' ? formatUpdated(rankings.data.lastUpdated) : null;

  // Same wording as noDataMessage in web/src/lib/nbaNoData.ts.
  const seasonName =
    seasons.status === 'ready'
      ? (seasons.data.find((s) => (season ? s.year === season : s.is_current)) ?? seasons.data[0])?.display_name
      : undefined;
  const noData = `No ${seasonType === 'playoffs' ? 'playoff' : 'regular season'} data for ${seasonName ?? 'this season'} yet.`;

  return (
    <View className="flex-1 bg-bg">
      <View className="border-b border-ink-line bg-ink">
        <Container className="gap-2 py-5 md:py-8">
          <Text className="font-display-semibold text-[13px] uppercase tracking-[2px] text-brand">
            Pro Basketball{seasonLabel ? ` · ${seasonLabel}` : ''}
            {seasonType === 'playoffs' ? ' · Playoffs' : ''}
          </Text>
          <Text className="font-display text-3xl uppercase text-text-onDark md:text-5xl">NBA Team Ratings</Text>
          <View className="flex-row flex-wrap items-center gap-3">
            <Text className="hidden font-sans text-[15px] text-ink-fg2 md:flex">
              Opponent-adjusted efficiency for all 30 teams.
            </Text>
            {updated ? (
              <View className="flex-row items-center gap-2 rounded-md border border-ink-line bg-ink-2 px-2.5 py-1">
                <View className="h-1.5 w-1.5 rounded-full bg-brand2" />
                <Text className="font-mono text-xs text-ink-fg2">Updated {updated}</Text>
              </View>
            ) : null}
          </View>
        </Container>
      </View>

      <Container className="flex-1 pt-4">
        {/* Above the table, not in its toolbar: a season with no playoff games shows an empty state, and the way back must stay on screen. */}
        <View className="flex-row flex-wrap items-center gap-3 pb-3">
          {seasons.status === 'ready' ? <SeasonSelect seasons={seasons.data} value={season} onChange={setSeason} /> : null}
          <SeasonTypeToggle value={seasonType} onChange={setSeasonType} />
        </View>
        <AsyncView
          state={rankings}
          loadingLabel="Loading ratings…"
          errorTitle="Could not load ratings"
          isEmpty={(data) => data.teams.length === 0}
          emptyTitle={noData}
        >
          {(data) => (
            <DataTable
              data={data.teams}
              columns={columns}
              getRowId={getRowId}
              initialSorting={INITIAL_SORTING}
              searchPlaceholder="Search teams..."
              emptyTitle="No teams found matching your search."
            />
          )}
        </AsyncView>
      </Container>
    </View>
  );
}
