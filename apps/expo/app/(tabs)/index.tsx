import { Link } from 'expo-router';

import { SportHub } from '@/src/components/hub/SportHub';
import { SportGate } from '@/src/components/ui/ComingSoon';
import { Container, ScrollScreen } from '@/src/components/ui/Screen';
import { NBA_HUB } from '@/src/config/nbaHub';
import { NCAA_HUB } from '@/src/config/ncaaHub';
import { fetchNbaHubRankings, fetchRankings } from '@/src/lib/api';
import { GATE_ENABLED } from '@/src/lib/devFlags';
import { useAsync } from '@/src/lib/useAsync';
import { useSelectedSport } from '@/src/store/hooks';

/** Home tab: the selected sport's hub (web's /ncaa or /nba page). A sport without a hub shows ComingSoon. */
export default function HomeScreen() {
  const sport = useSelectedSport();
  return (
    <SportGate screen="hub" label="Home">
      {sport.id === 'nba' ? <NbaHome /> : <NcaaHome />}
    </SportGate>
  );
}

/** NBA hub: current regular-season ratings, like web's /nba page. Team and tool links open the website. */
function NbaHome() {
  const rankings = useAsync(({ force }) => fetchNbaHubRankings({ force }), []);
  return (
    <ScrollScreen>
      <SportHub config={NBA_HUB} rankings={rankings} />
    </ScrollScreen>
  );
}

function NcaaHome() {
  // Same data as web's /ncaa page: current-season rankings, sorted by rank.
  const rankings = useAsync(
    async ({ force }) => {
      const { teams } = await fetchRankings(undefined, { force });
      return [...teams].sort((a, b) => a.rank - b.rank);
    },
    [],
  );

  return (
    <ScrollScreen>
      <SportHub config={NCAA_HUB} rankings={rankings} />
      {GATE_ENABLED ? (
        <Container>
          <Link href="/gate" className="font-mono text-xs text-ink-fg2 underline">
            Dev: open gate screen
          </Link>
        </Container>
      ) : null}
    </ScrollScreen>
  );
}
