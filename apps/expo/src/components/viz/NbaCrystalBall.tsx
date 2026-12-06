import { NBA_METRIC_DEFINITIONS } from '@macfax/core/config/nba';
import { computeRanks, type RankData } from '@macfax/core/lib/rankingUtils';
import type { NBACrystalBallData, NBACrystalBallTeam } from '@macfax/core/types/nba';
import type { ColumnDef } from '@tanstack/react-table';
import { useMemo, useState } from 'react';
import { Text, View } from 'react-native';

import { DataTable } from '@/src/components/DataTable';
import { MetricCell } from '@/src/components/MetricCell';
import { SeasonSelect } from '@/src/components/SeasonSelect';
import { Container } from '@/src/components/ui/Screen';
import { AsyncView } from '@/src/components/ui/StateViews';
import { ChecklistDetail, CheckDots, ScoreBadge } from '@/src/components/viz/ChecklistDetail';
import { DetailModal } from '@/src/components/viz/DetailModal';
import { TeamCell } from '@/src/components/viz/TeamCell';
import { fetchNbaCrystalBall, fetchNbaSeasons, resolveLogoUrl } from '@/src/lib/api';
import { openTeam } from '@/src/lib/openTeam';
import { useAsync } from '@/src/lib/useAsync';

type Row = NBACrystalBallTeam & { order: number; logoUrl: string | null };

/** Tiers by checks passed, the same cut-offs and names as web's NBACrystalBallTable. */
interface Tier {
  id: 'champion' | 'contender' | 'threat' | 'pretender';
  label: string;
  range: string;
  color: string;
}
const TIERS: Tier[] = [
  { id: 'champion', label: 'Championship Tier', range: '8–10', color: '#fbbf24' },
  { id: 'contender', label: 'Contender', range: '6–7', color: '#4ade80' },
  { id: 'threat', label: 'Threat', range: '4–5', color: '#60a5fa' },
  { id: 'pretender', label: 'Pretender', range: '0–3', color: '#94a3b8' },
];

function tierFor(passed: number): Tier {
  if (passed >= 8) return TIERS[0];
  if (passed >= 6) return TIERS[1];
  if (passed >= 4) return TIERS[2];
  return TIERS[3];
}

type RankKey = 'adj_net' | 'adj_off' | 'adj_def';
const RANK_KEYS: RankKey[] = ['adj_net', 'adj_off', 'adj_def'];
type Ranks = Record<RankKey, Map<string, RankData>>;

function ratingColumn(key: RankKey, ranks: Ranks): ColumnDef<Row, any> {
  const meta = NBA_METRIC_DEFINITIONS[key];
  return {
    id: key,
    accessorFn: (row) => row[key],
    header: meta.label,
    sortDescFirst: meta.better === 'higher',
    enableGlobalFilter: false,
    meta: { width: 88, custom: true },
    cell: (info) => (
      <MetricCell
        value={info.getValue() as number}
        format={meta.format}
        better={meta.better}
        heatmap={meta.heatmap}
        rankData={ranks[key].get(info.row.original.team_slug)}
      />
    ),
  };
}

/** Web's default columns: Rk, Team, Record, Adj Net / Off / Def, Score, the 10-check Profile, and Tier. */
function buildColumns(ranks: Ranks): ColumnDef<Row, any>[] {
  return [
    {
      id: 'order',
      accessorFn: (row) => row.order,
      header: 'Rk',
      enableGlobalFilter: false,
      meta: { width: 48, align: 'right' },
    },
    {
      id: 'team',
      accessorFn: (row) => `${row.team_name} ${row.conference}`,
      header: 'Team',
      meta: { width: 220, grow: true, custom: true },
      cell: (info) => {
        const team = info.row.original;
        return (
          <TeamCell
            logoUrl={team.logoUrl}
            name={team.team_name}
            seed={team.conference_seed}
            seedPrefix="#"
            finish={team.playoff_finish}
            subtitle={team.conference}
          />
        );
      },
    },
    { accessorKey: 'record', header: 'Record', enableGlobalFilter: false, meta: { width: 76, align: 'right' } },
    ...RANK_KEYS.map((key) => ratingColumn(key, ranks)),
    {
      id: 'score',
      accessorFn: (row) => row.checklist.passedCount,
      header: 'Score',
      sortDescFirst: true,
      enableGlobalFilter: false,
      meta: { width: 84, custom: true },
      cell: (info) => {
        const { checklist } = info.row.original;
        return <ScoreBadge passed={checklist.passedCount} total={checklist.totalCount} color={tierFor(checklist.passedCount).color} />;
      },
    },
    {
      id: 'profile',
      header: 'Profile (10 checks)',
      enableSorting: false,
      enableGlobalFilter: false,
      meta: { width: 140, custom: true },
      cell: (info) => <CheckDots items={info.row.original.checklist.items} />,
    },
    {
      id: 'tier',
      accessorFn: (row) => row.checklist.passedCount,
      header: 'Tier',
      sortDescFirst: true,
      enableGlobalFilter: false,
      meta: { width: 130, custom: true },
      cell: (info) => {
        const tier = tierFor(info.row.original.checklist.passedCount);
        return (
          <Text numberOfLines={1} style={{ color: tier.color }} className="font-sans-medium text-xs">
            {tier.label}
          </Text>
        );
      },
    },
  ];
}

const getRowId = (row: Row) => row.team_slug;
const INITIAL_SORTING = [{ id: 'order', desc: false }];

/** NBA Crystal Ball: every team against the 10-item championship checklist. Same endpoint as web's page. */
export function NbaCrystalBall() {
  // undefined = the API's current season, same as web without ?season=.
  const [season, setSeason] = useState<number | undefined>(undefined);
  const [selected, setSelected] = useState<Row | null>(null);

  const seasons = useAsync(() => fetchNbaSeasons(), []);
  const ball = useAsync<NBACrystalBallData>(() => fetchNbaCrystalBall(season), [season]);

  const ready = ball.status === 'ready' ? ball.data : null;
  const rows: Row[] = useMemo(
    () => (ready?.teams ?? []).map((team, i) => ({ ...team, order: i + 1, logoUrl: resolveLogoUrl(team.team_logo) })),
    [ready],
  );
  const columns = useMemo(() => {
    const ranks = {} as Ranks;
    for (const key of RANK_KEYS) {
      ranks[key] = computeRanks(rows.map((t) => ({ id: t.team_slug, value: t[key] })), NBA_METRIC_DEFINITIONS[key].better);
    }
    return buildColumns(ranks);
  }, [rows]);
  const counts = useMemo(() => {
    const result: Record<Tier['id'], number> = { champion: 0, contender: 0, threat: 0, pretender: 0 };
    for (const team of rows) result[tierFor(team.checklist.passedCount).id] += 1;
    return result;
  }, [rows]);

  return (
    <View className="flex-1 bg-bg">
      <Container className="flex-1 pt-4">
        <View className="gap-3 pb-3">
          <View className="flex-row flex-wrap items-center gap-3">
            {seasons.status === 'ready' ? <SeasonSelect seasons={seasons.data} value={season} onChange={setSeason} /> : null}
          </View>
          <Text className="font-sans text-xs leading-5 text-ink-fg2">
            Every team against a 10-item championship checklist, backtested against 10 seasons of NBA history. Tap a row for all 10 checks.
          </Text>
          <View className="flex-row flex-wrap gap-2">
            {TIERS.map((tier) => (
              <View key={tier.id} className="flex-row items-center gap-1.5 rounded-lg border border-ink-line bg-ink-2 px-2.5 py-1">
                <Text style={{ color: tier.color }} className="font-sans-bold text-xs">
                  {tier.range}
                </Text>
                <Text className="font-sans text-xs text-ink-fg">{tier.label}</Text>
                {tier.id !== 'pretender' ? <Text className="font-mono text-xs font-bold text-text-onDark">{counts[tier.id]}</Text> : null}
              </View>
            ))}
          </View>
        </View>
        <AsyncView
          state={ball}
          loadingLabel="Loading championship profiles…"
          errorTitle="Could not load Crystal Ball"
          isEmpty={(data) => data.teams.length === 0}
          emptyTitle="No teams found"
          emptyMessage="Ratings have not been computed for the selected season."
        >
          {() => (
            <DataTable
              data={rows}
              columns={columns}
              getRowId={getRowId}
              onRowPress={setSelected}
              initialSorting={INITIAL_SORTING}
              searchPlaceholder="Search teams..."
              emptyTitle="No teams found."
            />
          )}
        </AsyncView>
      </Container>

      <DetailModal
        visible={selected != null}
        title={selected?.team_name ?? ''}
        subtitle={selected ? `${selected.checklist.passedCount}/${selected.checklist.totalCount} checks · ${tierFor(selected.checklist.passedCount).label}` : undefined}
        onClose={() => setSelected(null)}
        openLabel="Open team on the website"
        onOpen={() => {
          if (!selected) return;
          setSelected(null);
          openTeam('nba', selected.team_slug);
        }}
      >
        {selected ? <ChecklistDetail items={selected.checklist.items} /> : null}
      </DetailModal>
    </View>
  );
}
