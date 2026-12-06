import type { NBALuckChartData } from '@macfax/core/types/nba';
import { useCallback, useMemo, useState } from 'react';
import { Text, View } from 'react-native';

import { LuckChart } from '@/src/charts/LuckChart';
import type { LuckPoint } from '@/src/charts/luckOption';
import { SeasonSelect } from '@/src/components/SeasonSelect';
import { Container, ScrollScreen } from '@/src/components/ui/Screen';
import { SegmentedControl } from '@/src/components/ui/SegmentedControl';
import { AsyncView } from '@/src/components/ui/StateViews';
import { fetchNbaLuckChart, fetchNbaSeasons } from '@/src/lib/api';
import { openTeam } from '@/src/lib/openTeam';
import { useAsync } from '@/src/lib/useAsync';

type Conf = 'All' | 'East' | 'West';
const CONFS: { id: Conf; label: string }[] = [
  { id: 'All', label: 'All' },
  { id: 'East', label: 'East' },
  { id: 'West', label: 'West' },
];

/** The NBA Luck chart: Net Rating against Wins Above Expected, with web's conference filter. */
export default function LuckChartScreen() {
  // undefined = the API's current season, same as web without ?season=.
  const [season, setSeason] = useState<number | undefined>(undefined);
  const [conf, setConf] = useState<Conf>('All');

  const seasons = useAsync(() => fetchNbaSeasons(), []);
  const luck = useAsync<NBALuckChartData>(() => fetchNbaLuckChart(season), [season]);
  const onTeamPress = useCallback(async (slug: string) => openTeam('nba', slug), []);

  return (
    <ScrollScreen>
      <Container className="gap-4 py-6">
        <View className="flex-row flex-wrap items-center gap-3">
          {seasons.status === 'ready' ? <SeasonSelect seasons={seasons.data} value={season} onChange={setSeason} /> : null}
          <SegmentedControl value={conf} options={CONFS} onChange={setConf} />
        </View>
        <Text className="font-sans text-[15px] text-ink-fg2">Net Rating vs. Wins Above Expected: who is playing above or below their true quality.</Text>
        <AsyncView
          state={luck}
          loadingLabel="Loading the luck chart…"
          errorTitle="Could not load the luck chart"
          isEmpty={(data) => data.teams.length === 0}
          emptyTitle="No ratings for this season"
          emptyMessage="Ratings have not been computed for the selected season."
        >
          {(data) => <LuckBody data={data} conf={conf} onTeamPress={onTeamPress} />}
        </AsyncView>
      </Container>
    </ScrollScreen>
  );
}

function LuckBody({ data, conf, onTeamPress }: { data: NBALuckChartData; conf: Conf; onTeamPress: (slug: string) => Promise<void> }) {
  const teams: LuckPoint[] = useMemo(
    () =>
      data.teams
        .filter((t) => conf === 'All' || t.conference === conf)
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
        })),
    [data, conf],
  );
  const avg = data.league_avg_net_rating;

  return (
    <View className="gap-4">
      <LuckChart teams={teams} leagueAvgNet={avg} onTeamPress={onTeamPress} />
      <View className="gap-1">
        <Text className="font-mono text-xs text-ink-fg2">
          {teams.length} teams · {data.season_display}
        </Text>
        <Text className="font-sans text-xs leading-5 text-ink-fg2">
          Pythagorean expected wins (exponent 14). The vertical line is the league average net rating ({avg >= 0 ? '+' : ''}
          {avg}); the horizontal line is zero wins above expected.
        </Text>
      </View>
    </View>
  );
}
