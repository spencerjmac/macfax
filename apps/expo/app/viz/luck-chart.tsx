import type { NBALuckChartData } from '@macfax/core/types/nba';
import { useMemo, useState } from 'react';
import { Text } from 'react-native';

import { withEmptyFilter } from '@/src/charts/ChartFrame';
import { LuckChart } from '@/src/charts/LuckChart';
import { QUADRANT_LABELS, type LuckPoint } from '@/src/charts/luckOption';
import { useChartData } from '@/src/charts/useChartData';
import { SeasonSelect } from '@/src/components/SeasonSelect';
import { SegmentedControl } from '@/src/components/ui/SegmentedControl';
import { ErrorState } from '@/src/components/ui/StateViews';
import { ChartScreen } from '@/src/components/viz/ChartScreen';
import type { TeamCardData } from '@/src/components/viz/ChartTeamCard';
import { TeamSearch, type SearchableTeam } from '@/src/components/viz/TeamSearch';
import { fetchNbaLuckChart, fetchNbaSeasons } from '@/src/lib/api';
import { openTeam } from '@/src/lib/openTeam';
import { useAsync } from '@/src/lib/useAsync';
import { useChartPick } from '@/src/lib/useChartPick';
import { luckSummary } from '@/src/lib/vizSummary';

type Conf = 'All' | 'East' | 'West';
const CONFS: { id: Conf; label: string }[] = [
  { id: 'All', label: 'All' },
  { id: 'East', label: 'East' },
  { id: 'West', label: 'West' },
];
const EMPTY_TEAMS: LuckPoint[] = [];
const STATUS_TEXTS = { error: 'Could not load the luck chart.', empty: 'Ratings have not been computed for this season.' };
const isEmptyLoad = (d: NBALuckChartData) => d.teams.length === 0;
const signed = (v: number) => `${v >= 0 ? '+' : ''}${v.toFixed(1)}`;

/**
 * The NBA Luck chart: Net Rating against Wins Above Expected, with web's
 * conference filter. The chart is rendered on every path, so its WebView
 * mounts once for the screen; seasons and filters only send new data.
 */
export default function LuckChartScreen() {
  // undefined = the API's current season, same as web without ?season=.
  const [season, setSeason] = useState<number | undefined>(undefined);
  const [conf, setConf] = useState<Conf>('All');

  const seasons = useAsync(() => fetchNbaSeasons(), []);
  const luck = useAsync<NBALuckChartData>(() => fetchNbaLuckChart(season), [season]);
  const { data, status } = useChartData(luck, isEmptyLoad, STATUS_TEXTS);

  // Strict: only the chosen conference is in the set. A searched team outside it is added below, as the one exception.
  const inFilterTeams = useMemo(() => (data ? data.teams.filter((t) => conf === 'All' || t.conference === conf) : []), [data, conf]);
  const inFilter = useMemo(() => new Set(inFilterTeams.map((t) => t.team_slug)), [inFilterTeams]);
  const pick = useChartPick((slug) => inFilter.has(slug));

  const points: LuckPoint[] = useMemo(() => {
    if (!data) return EMPTY_TEAMS;
    return data.teams
      .filter((t) => inFilter.has(t.team_slug) || t.team_slug === pick.slug)
      .map((t) => ({
        slug: t.team_slug,
        name: t.team_name,
        conference: t.conference,
        logoUrl: t.logo_url,
        netRating: t.net_rating,
        expectedWins: t.expected_wins,
        winsAboveExpected: t.wins_above_expected,
        wins: t.actual_wins,
        losses: t.actual_losses,
        quadrant: t.quadrant,
      }));
  }, [data, inFilter, pick.slug]);

  // The takeaway and legend describe the filter's set, not the searched exception.
  const summary = useMemo(() => luckSummary(points.filter((p) => inFilter.has(p.slug))), [points, inFilter]);
  const searchable: SearchableTeam[] = useMemo(
    () => (data?.teams ?? []).map((t) => ({ slug: t.team_slug, name: t.team_name, subtitle: t.conference, logoUrl: t.logo_url })),
    [data],
  );

  const picked = data?.teams.find((t) => t.team_slug === pick.slug) ?? null;
  const card: TeamCardData | null = picked
    ? {
        slug: picked.team_slug,
        name: picked.team_name,
        logoUrl: picked.logo_url,
        subtitle: `${picked.actual_wins}–${picked.actual_losses} · ${picked.conference} · ${QUADRANT_LABELS[picked.quadrant]}`,
        stats: [
          { label: 'Net Rtg', value: signed(picked.net_rating) },
          { label: 'ORtg', value: picked.ortg.toFixed(1) },
          { label: 'DRtg', value: picked.drtg.toFixed(1) },
          { label: 'Wins +/-', value: signed(picked.wins_above_expected) },
        ],
      }
    : null;

  return (
    <ChartScreen
      season={
        <>
          {seasons.status === 'ready' ? (
            <SeasonSelect
              seasons={seasons.data}
              value={season}
              onChange={(year) => {
                setSeason(year);
                pick.clear();
              }}
            />
          ) : null}
          {data ? <Text className="font-mono text-xs text-ink-fg2">{data.season_display}</Text> : null}
        </>
      }
      filter={<SegmentedControl fill value={conf} options={CONFS} onChange={setConf} />}
      search={<TeamSearch teams={searchable} onSelect={pick.fromSearch} />}
      takeaway={summary.takeaway}
      chart={
        <LuckChart
          teams={points}
          leagueAvgNet={data?.league_avg_net_rating ?? 0}
          highlightSlug={pick.slug}
          status={withEmptyFilter(status, points.length)}
          onTeamPress={pick.fromTap}
        />
      }
      error={luck.status === 'error' ? <ErrorState title="Could not load the luck chart" message={luck.message} onRetry={luck.retry} /> : null}
      card={card ? { team: card, opensWebsite: true, onOpen: () => openTeam('nba', card.slug), onClose: pick.clear } : null}
      legend={summary.legend}
      caption="Above the dashed line a team wins more than its net rating predicts; right of the vertical line it is better than the league average."
    />
  );
}
