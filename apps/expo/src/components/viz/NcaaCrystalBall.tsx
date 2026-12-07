import { checklistBasisLabel, inactiveChecksLine } from '@macfax/core/lib/rankings';
import { computeRanks, type RankData } from '@macfax/core/lib/rankingUtils';
import type { CrystalBallData, CrystalBallTeam } from '@macfax/core/types';
import type { ColumnDef } from '@tanstack/react-table';
import { useMemo, useState } from 'react';
import { Text, View } from 'react-native';

import { DataTable } from '@/src/components/DataTable';
import { MetricCell } from '@/src/components/MetricCell';
import { SeasonSelect } from '@/src/components/SeasonSelect';
import { Container } from '@/src/components/ui/Screen';
import { SegmentedControl } from '@/src/components/ui/SegmentedControl';
import { AsyncView } from '@/src/components/ui/StateViews';
import { ChecklistDetail, CheckDots, ScoreBadge } from '@/src/components/viz/ChecklistDetail';
import { DetailModal } from '@/src/components/viz/DetailModal';
import { TeamCell } from '@/src/components/viz/TeamCell';
import { fetchCrystalBall, fetchSeasons, resolveLogoUrl } from '@/src/lib/api';
import { openTeam } from '@/src/lib/openTeam';
import { useAsync } from '@/src/lib/useAsync';
import { useLastDefined } from '@/src/lib/useLastDefined';
import { gold } from '@/src/theme/tokens';

/** A table row: the API team, its place in the API's order (web's Rk), and its absolute logo URL. */
type Row = CrystalBallTeam & { order: number; logoUrl: string | null };

type Filter = 'all' | 'tournament';
const FILTERS: { id: Filter; label: string }[] = [
  { id: 'all', label: 'All Teams' },
  { id: 'tournament', label: 'Tournament Teams' },
];

const signedEm = (v: number) => `${v > 0 ? '+' : ''}${v.toFixed(1)}`;

/** Web's default columns: Rk, Team, Record, AdjEM, Score, and the 15-check Profile. */
function buildColumns(emRanks: Map<string, RankData>): ColumnDef<Row, any>[] {
  return [
    {
      id: 'order',
      accessorFn: (row) => row.order,
      header: 'Rk',
      enableGlobalFilter: false,
      meta: { width: 52, align: 'right', custom: true },
      // A Title Profile row gets a gold left edge, as on the website.
      cell: (info) => (
        <View
          style={{ borderLeftWidth: 3, borderLeftColor: info.row.original.checklist.titleProfile ? gold.DEFAULT : 'transparent' }}
          className="-ml-2 pl-1.5"
        >
          <Text className="text-right font-mono text-sm text-text-onDark">{info.getValue() as number}</Text>
        </View>
      ),
    },
    {
      id: 'team',
      // Search matches the name, conference and region, as web's search box does.
      accessorFn: (row) => `${row.team_name} ${row.conference} ${row.tournament_region ?? ''}`,
      header: 'Team',
      meta: { width: 220, grow: true, custom: true },
      cell: (info) => {
        const team = info.row.original;
        return (
          <TeamCell
            logoUrl={team.logoUrl}
            name={team.team_name}
            seed={team.tournament_seed}
            finish={team.tournament_finish}
            subtitle={team.tournament_region ? `${team.conference} · ${team.tournament_region}` : team.conference}
          />
        );
      },
    },
    { accessorKey: 'record', header: 'Record', enableGlobalFilter: false, meta: { width: 76, align: 'right' } },
    {
      id: 'adj_em',
      accessorFn: (row) => row.adj_em,
      header: 'AdjEM',
      sortDescFirst: true,
      enableGlobalFilter: false,
      meta: { width: 92, custom: true },
      cell: (info) => (
        <MetricCell
          value={info.getValue() as number}
          formatValue={signedEm}
          better="higher"
          heatmap
          rankData={emRanks.get(info.row.original.team_slug)}
        />
      ),
    },
    {
      id: 'score',
      accessorFn: (row) => row.checklist.passedCount,
      header: 'Score',
      sortDescFirst: true,
      enableGlobalFilter: false,
      meta: { width: 84, custom: true },
      cell: (info) => {
        const { checklist } = info.row.original;
        return <ScoreBadge passed={checklist.passedCount} total={checklist.totalCount} titleProfile={checklist.titleProfile ?? false} />;
      },
    },
    {
      id: 'profile',
      header: 'Profile (15 checks)',
      enableSorting: false,
      enableGlobalFilter: false,
      meta: { width: 180, custom: true },
      cell: (info) => <CheckDots items={info.row.original.checklist.items} />,
    },
  ];
}

const getRowId = (row: Row) => row.team_slug;
const INITIAL_SORTING = [{ id: 'order', desc: false }];

/** NCAA Crystal Ball: every D-I team scored against the 15 championship benchmarks. Same endpoint as web's page. */
export function NcaaCrystalBall() {
  // undefined = the API's current season, same as web without ?season=.
  const [season, setSeason] = useState<number | undefined>(undefined);
  const [filter, setFilter] = useState<Filter>('all');
  const [selected, setSelected] = useState<Row | null>(null);

  const seasons = useAsync(() => fetchSeasons(), []);
  const ball = useAsync<CrystalBallData>(() => fetchCrystalBall(season, filter), [season, filter]);

  const ready = ball.status === 'ready' ? ball.data : null;
  const rows: Row[] = useMemo(
    () => (ready?.teams ?? []).map((team, i) => ({ ...team, order: i + 1, logoUrl: resolveLogoUrl(team.team_logo) })),
    [ready],
  );
  const columns = useMemo(
    () => buildColumns(computeRanks(rows.map((t) => ({ id: t.team_slug, value: t.adj_em })), 'higher')),
    [rows],
  );

  // The toggle only means something once there is a bracket (or while filtering to it).
  const hasBracket = useLastDefined(ready ? rows.some((t) => t.tournament_seed != null) : undefined, false);
  const showToggle = filter === 'tournament' || hasBracket;
  const inactiveLine = inactiveChecksLine(ready?.inactive_checks);
  const activeChecks = 15 - (ready?.inactive_checks?.length ?? 0);

  return (
    <View className="flex-1 bg-bg">
      <Container className="flex-1 pt-4">
        <View className="gap-3 pb-3">
          <View className="flex-row flex-wrap items-center gap-3">
            {seasons.status === 'ready' ? (
              <SeasonSelect
                seasons={seasons.data}
                value={season}
                onChange={(year) => {
                  setSeason(year);
                  setFilter('all');
                }}
              />
            ) : null}
            {showToggle ? <SegmentedControl value={filter} options={FILTERS} onChange={setFilter} /> : null}
            {ready?.basis ? (
              <Text className="font-sans-semibold text-xs uppercase tracking-wide text-ink-fg">{checklistBasisLabel(ready.basis)}</Text>
            ) : null}
          </View>
          <Text className="font-sans text-xs leading-5 text-ink-fg2">
            Every D-I team against 15 historical championship benchmarks. Tap a row for all 15 checks. On average 2–3 teams a season pass all
            15; every champion since 2005 did except two UConn teams (2011, 2014).
          </Text>
          {inactiveLine ? (
            <Text className="border-l-2 border-ink-line pl-3 font-sans text-xs leading-5 text-ink-fg2">
              {inactiveLine}. Scores count the {activeChecks} active checks.
            </Text>
          ) : null}
        </View>
        <AsyncView
          state={ball}
          loadingLabel="Loading championship profiles…"
          errorTitle="Could not load Crystal Ball"
          isEmpty={(data) => data.teams.length === 0}
          emptyTitle="No teams found"
        >
          {() => (
            <DataTable
              data={rows}
              columns={columns}
              getRowId={getRowId}
              onRowPress={setSelected}
              initialSorting={INITIAL_SORTING}
              searchPlaceholder="Search team or conference..."
              emptyTitle="No teams found."
            />
          )}
        </AsyncView>
      </Container>

      <DetailModal
        visible={selected != null}
        title={selected?.team_name ?? ''}
        subtitle={
          selected
            ? `${selected.checklist.passedCount}/${selected.checklist.totalCount} checks${selected.checklist.titleProfile ? ' · Title Profile' : ''}`
            : undefined
        }
        onClose={() => setSelected(null)}
        openLabel="Open team"
        onOpen={() => {
          if (!selected) return;
          setSelected(null);
          openTeam('ncaa', selected.team_slug, ready?.season);
        }}
      >
        {selected ? <ChecklistDetail items={selected.checklist.items} /> : null}
      </DetailModal>
    </View>
  );
}
