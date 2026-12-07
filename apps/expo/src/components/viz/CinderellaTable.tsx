import type { CinderellaData, CinderellaTeam } from '@macfax/core/types';
import { computeRanks, type RankData } from '@macfax/core/lib/rankingUtils';
import type { ColumnDef } from '@tanstack/react-table';
import { useMemo, useState } from 'react';
import { Text, View } from 'react-native';

import { DataTable } from '@/src/components/DataTable';
import { MetricCell } from '@/src/components/MetricCell';
import { SeasonSelect } from '@/src/components/SeasonSelect';
import { Container } from '@/src/components/ui/Screen';
import { SegmentedControl } from '@/src/components/ui/SegmentedControl';
import { AsyncView } from '@/src/components/ui/StateViews';
import { DetailModal } from '@/src/components/viz/DetailModal';
import { TeamCell } from '@/src/components/viz/TeamCell';
import { fetchCinderella, fetchSeasons, resolveLogoUrl } from '@/src/lib/api';
import { openTeam } from '@/src/lib/openTeam';
import { useAsync } from '@/src/lib/useAsync';
import { useLastDefined } from '@/src/lib/useLastDefined';

type Row = CinderellaTeam & { order: number; logoUrl: string | null };

interface Tier {
  label: string;
  color: string;
}
/** Same cut-offs and names as web's Cinderella page: 65 / 50 / 35. */
const TIERS: Tier[] = [
  { label: 'Elite Threat', color: '#f87171' },
  { label: 'Notable Threat', color: '#fbbf24' },
  { label: 'Moderate Risk', color: '#60a5fa' },
  { label: 'Low Threat', color: '#94a3b8' },
];
function tierIndex(score: number): number {
  if (score >= 65) return 0;
  if (score >= 50) return 1;
  if (score >= 35) return 2;
  return 3;
}

/** The four sub-score colours web uses (defense, possession, variance, resume). */
const SUB = { defense: '#60a5fa', possession: '#4ade80', variance: '#c084fc', resume: '#fbbf24' };

/** Seed filters, as web's pills. "All" is min 1: the API is then asked for show_all. */
const SEED_FILTERS = [
  { id: 'all', label: 'All', min: 1, max: 16 },
  { id: '9', label: '9–16', min: 9, max: 16 },
  { id: '10', label: '10–16', min: 10, max: 16 },
  { id: '12', label: '12–16', min: 12, max: 16 },
  { id: '13', label: '13–16', min: 13, max: 16 },
];

function ScoreCell({ score }: { score: number }) {
  const tier = TIERS[tierIndex(score)];
  return (
    <View className="flex-row items-center gap-2">
      <View className="h-2 flex-1 overflow-hidden rounded-full bg-ink-3">
        <View style={{ width: `${Math.min(100, score)}%`, backgroundColor: tier.color }} className="h-full rounded-full" />
      </View>
      <Text style={{ color: tier.color }} className="w-7 text-right font-mono text-xs font-bold">
        {score.toFixed(0)}
      </Text>
    </View>
  );
}

function subScoreColumn(id: string, header: string, color: string, pick: (t: CinderellaTeam) => number): ColumnDef<Row, any> {
  return {
    id,
    accessorFn: (row) => pick(row),
    header,
    sortDescFirst: true,
    enableGlobalFilter: false,
    meta: { width: 60, custom: true },
    cell: (info) => (
      <Text style={{ color }} className="text-center font-mono text-xs">
        {(info.getValue() as number).toFixed(0)}
      </Text>
    ),
  };
}

function buildColumns(emRanks: Map<string, RankData>, hasSeedResiduals: boolean): ColumnDef<Row, any>[] {
  return [
    { id: 'order', accessorFn: (row) => row.order, header: '#', enableGlobalFilter: false, meta: { width: 44, align: 'right' } },
    {
      id: 'team',
      // Search matches the name, conference and region, as web's search box does.
      accessorFn: (row) => `${row.team_name} ${row.conference} ${row.tournament_region ?? ''}`,
      header: 'Team',
      meta: { width: 210, grow: true, custom: true },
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
          formatValue={(v) => `${v > 0 ? '+' : ''}${v.toFixed(1)}`}
          better="higher"
          heatmap
          rankData={emRanks.get(info.row.original.team_slug)}
        />
      ),
    },
    {
      id: 'score',
      accessorFn: (row) => row.cinderella.profile_score,
      header: 'Score',
      sortDescFirst: true,
      enableGlobalFilter: false,
      meta: { width: 140, custom: true },
      cell: (info) => <ScoreCell score={info.getValue() as number} />,
    },
    subScoreColumn('def', 'DEF', SUB.defense, (t) => t.cinderella.defense_score),
    subScoreColumn('pos', 'POS', SUB.possession, (t) => t.cinderella.possession_score),
    subScoreColumn('var', 'VAR', SUB.variance, (t) => t.cinderella.variance_score),
    subScoreColumn('res', 'RES', SUB.resume, (t) => t.cinderella.resume_score),
    {
      id: 'tier',
      accessorFn: (row) => row.cinderella.profile_score,
      header: 'Tier',
      sortDescFirst: true,
      enableGlobalFilter: false,
      meta: { width: 120, custom: true },
      cell: (info) => {
        const tier = TIERS[tierIndex(info.getValue() as number)];
        return (
          <Text numberOfLines={1} style={{ color: tier.color }} className="font-sans-medium text-xs">
            {tier.label}
          </Text>
        );
      },
    },
    ...(hasSeedResiduals
      ? ([
          {
            id: 'seed_residual',
            accessorFn: (row) => row.cinderella.seed_residual ?? undefined,
            header: 'Δ Seed',
            sortDescFirst: true,
            sortUndefined: 'last',
            enableGlobalFilter: false,
            meta: { width: 72, custom: true },
            cell: (info) => {
              const v = info.getValue() as number | undefined;
              if (v == null) return <Text className="text-center font-mono text-xs text-ink-fg2">-</Text>;
              return (
                <Text style={{ color: v > 0 ? '#f87171' : '#64748b' }} className="text-center font-mono text-xs font-bold">
                  {v > 0 ? '+' : ''}
                  {v}
                </Text>
              );
            },
          },
          {
            id: 'p_sweet16',
            accessorFn: (row) => row.cinderella.p_sweet16 ?? undefined,
            header: 'P(S16)',
            sortDescFirst: true,
            sortUndefined: 'last',
            enableGlobalFilter: false,
            meta: { width: 72, custom: true },
            cell: (info) => {
              const v = info.getValue() as number | undefined;
              if (v == null) return <Text className="text-center font-mono text-xs text-ink-fg2">—</Text>;
              const color = v >= 0.2 ? '#34d399' : v >= 0.1 ? '#60a5fa' : '#8d9bb5';
              return (
                <Text style={{ color }} className="text-center font-mono text-xs font-bold">
                  {(v * 100).toFixed(0)}%
                </Text>
              );
            },
          },
        ] as ColumnDef<Row, any>[])
      : []),
  ];
}

const getRowId = (row: Row) => row.team_slug;
const INITIAL_SORTING = [{ id: 'order', desc: false }];

function Bar({ label, value, color }: { label: string; value: number; color: string }) {
  return (
    <View className="gap-1">
      <View className="flex-row justify-between">
        <Text className="font-sans text-xs text-ink-fg2">{label}</Text>
        <Text className="font-mono text-xs font-semibold text-text-onDark">{value.toFixed(1)}</Text>
      </View>
      <View className="h-1.5 overflow-hidden rounded-full bg-ink-3">
        <View style={{ width: `${Math.min(100, value)}%`, backgroundColor: color }} className="h-full rounded-full" />
      </View>
    </View>
  );
}

function Pillar({ title, score, color, children }: { title: string; score: number; color: string; children: React.ReactNode }) {
  return (
    <View className="gap-2 rounded-md border border-ink-line bg-ink p-3">
      <Text style={{ color }} className="font-sans-bold text-xs uppercase tracking-wide">
        {title} ({score.toFixed(0)})
      </Text>
      {children}
    </View>
  );
}

/** The five pillars and their percentile components, as web shows when a row is expanded. */
function CinderellaDetail({ team }: { team: CinderellaTeam }) {
  const cin = team.cinderella;
  const c = cin.components;
  return (
    <View className="gap-3">
      <Pillar title="Underseeded" score={cin.underseeded_strength} color="#c2cde0">
        <Bar label="AdjEM pctile" value={c.adj_em_pct} color="#70c070" />
        {cin.seed_residual != null ? (
          <Text className="font-sans text-xs text-ink-fg2">
            Seed residual: {cin.seed_residual > 0 ? '+' : ''}
            {cin.seed_residual} (actual − expected seed)
          </Text>
        ) : null}
      </Pillar>
      <Pillar title="Defense" score={cin.defense_score} color={SUB.defense}>
        <Bar label="AdjD pctile" value={c.adj_d_pct} color={SUB.defense} />
        <Bar label="Opp eFG% pctile" value={c.opp_efg_pct} color={SUB.defense} />
        <Bar label="Forced TOV% pctile" value={c.opp_tov_pct} color={SUB.defense} />
      </Pillar>
      <Pillar title="Possession" score={cin.possession_score} color={SUB.possession}>
        <Bar label="TOV avoid pctile" value={c.tov_avoid_pct} color={SUB.possession} />
        <Bar label="Forced TOV% pctile" value={c.opp_tov_pct} color={SUB.possession} />
        <Bar label="ORB% pctile" value={c.orb_pct} color={SUB.possession} />
      </Pillar>
      <Pillar title="Variance" score={cin.variance_score} color={SUB.variance}>
        <Bar label="3PA rate pctile" value={c.fg3_rate_pct} color={SUB.variance} />
        <Bar label="3P% pctile" value={c.fg3_pct_pct} color={SUB.variance} />
        <Bar label="Slow tempo pctile" value={c.slow_tempo_pct} color={SUB.variance} />
      </Pillar>
      <Pillar title="Resume" score={cin.resume_score} color={SUB.resume}>
        <Bar label="WAB pctile" value={c.wab_pct} color={SUB.resume} />
        <Bar label="SOS pctile" value={c.sos_pct} color={SUB.resume} />
      </Pillar>
      <Text className="font-sans text-xs text-ink-fg2">All percentiles are against the full D-I field. Higher is better.</Text>
      {cin.seed_residual != null && cin.seed_residual > 0 ? (
        <Text className="font-sans-semibold text-xs text-red-400">
          ⚠ Seeded {cin.seed_residual} spots worse than AdjEM suggests: Cinderella alert!
        </Text>
      ) : null}
    </View>
  );
}

/** NCAA Cinderella Index: upset threats by five pillars. Same endpoint and default columns as web's page. */
export function CinderellaTable() {
  // undefined = the API's current season, same as web without ?season=.
  const [season, setSeason] = useState<number | undefined>(undefined);
  const [seedId, setSeedId] = useState('9');
  const [selected, setSelected] = useState<Row | null>(null);

  const seedFilter = SEED_FILTERS.find((f) => f.id === seedId) ?? SEED_FILTERS[1];
  const seasons = useAsync(() => fetchSeasons(), []);
  // Web asks for show_all until it has seen a bracket; the API ignores the seed range for a season without one, so one request does both.
  const cinderella = useAsync<CinderellaData>(
    () => fetchCinderella(season, { minSeed: seedFilter.min, maxSeed: seedFilter.max, showAll: seedFilter.min === 1 }),
    [season, seedFilter.min, seedFilter.max],
  );

  const ready = cinderella.status === 'ready' ? cinderella.data : null;
  const rows: Row[] = useMemo(
    () => (ready?.teams ?? []).map((team, i) => ({ ...team, order: i + 1, logoUrl: resolveLogoUrl(team.team_logo) })),
    [ready],
  );
  const hasSeedResiduals = rows.some((t) => t.cinderella.seed_residual != null);
  const columns = useMemo(
    () => buildColumns(computeRanks(rows.map((t) => ({ id: t.team_slug, value: t.adj_em })), 'higher'), hasSeedResiduals),
    [rows, hasSeedResiduals],
  );
  const counts = useMemo(() => {
    const result = [0, 0, 0, 0];
    for (const team of rows) result[tierIndex(team.cinderella.profile_score)] += 1;
    return result;
  }, [rows]);
  const hasTournament = useLastDefined(ready?.has_tournament, false);

  return (
    <View className="flex-1 bg-bg">
      <Container className="flex-1 pt-4">
        <View className="gap-3 pb-3">
          <View className="flex-row flex-wrap items-center gap-3">
            {seasons.status === 'ready' ? <SeasonSelect seasons={seasons.data} value={season} onChange={setSeason} /> : null}
            {hasTournament ? <SegmentedControl value={seedId} options={SEED_FILTERS} onChange={setSeedId} /> : null}
          </View>
          <Text className="font-sans text-xs leading-5 text-ink-fg2">
            Which teams are primed for a tournament upset? Five pillars (underseeded strength, defense, possession, variance and resume)
            combine into one profile score. Higher is more dangerous. Tap a row for the breakdown.
          </Text>
          <View className="flex-row flex-wrap gap-2">
            {TIERS.map((tier, i) => (
              <View key={tier.label} className="flex-row items-center gap-1.5 rounded-full border border-ink-line bg-ink-2 px-2.5 py-1">
                <Text style={{ color: tier.color }} className="font-mono text-xs font-bold">
                  {counts[i]}
                </Text>
                <Text className="font-sans text-xs text-ink-fg">{tier.label}</Text>
              </View>
            ))}
          </View>
          {ready && !ready.has_tournament ? (
            <Text className="rounded-lg border border-amber-700/50 bg-amber-900/20 p-3 font-sans text-xs leading-5 text-amber-200">
              Seeds not yet assigned. Showing all D-I teams by Cinderella profile; seed-residual scores switch on once the bracket is set on
              Selection Sunday.
            </Text>
          ) : null}
        </View>
        <AsyncView
          state={cinderella}
          loadingLabel="Loading Cinderella scores…"
          errorTitle="Could not load the Cinderella Index"
          isEmpty={(data) => data.teams.length === 0}
          emptyTitle="No teams match your filters."
        >
          {() => (
            <DataTable
              data={rows}
              columns={columns}
              getRowId={getRowId}
              onRowPress={setSelected}
              initialSorting={INITIAL_SORTING}
              searchPlaceholder="Search teams..."
              emptyTitle="No teams match your filters."
            />
          )}
        </AsyncView>
      </Container>

      <DetailModal
        visible={selected != null}
        title={selected?.team_name ?? ''}
        subtitle={selected ? `${TIERS[tierIndex(selected.cinderella.profile_score)].label} · score ${selected.cinderella.profile_score.toFixed(0)}` : undefined}
        onClose={() => setSelected(null)}
        openLabel="Open team"
        onOpen={() => {
          if (!selected) return;
          setSelected(null);
          openTeam('ncaa', selected.team_slug, ready?.season);
        }}
      >
        {selected ? <CinderellaDetail team={selected} /> : null}
      </DetailModal>
    </View>
  );
}
