import { router } from 'expo-router';
import { useCallback, useMemo, useState } from 'react';
import { Text, View } from 'react-native';

import { LandscapeChart } from '@/src/charts/LandscapeChart';
import { OptionPicker } from '@/src/components/OptionPicker';
import { SeasonSelect } from '@/src/components/SeasonSelect';
import { SegmentedControl } from '@/src/components/ui/SegmentedControl';
import { ScrollScreen, Container } from '@/src/components/ui/Screen';
import { AsyncView } from '@/src/components/ui/StateViews';
import {
  fetchConferences,
  fetchNbaLandscape,
  fetchNbaSeasons,
  fetchNcaaLandscape,
  fetchSeasons,
} from '@/src/lib/api';
import type { Conference, EfficiencyLandscapeData } from '@macfax/core/types';
import type { NBALandscapeData } from '@macfax/core/types/nba';
import { openLink } from '@/src/lib/links';
import { nbaLandscapeView, ncaaLandscapeView, type LandscapeView, type NcaaMode } from '@/src/lib/landscape';
import { useAsync } from '@/src/lib/useAsync';
import { selectFavoriteIds } from '@/src/store/favoritesSlice';
import { useAppSelector, useSelectedSport } from '@/src/store/hooks';

const NCAA_MODES: { id: NcaaMode; label: string }[] = [
  { id: 'top100', label: 'Top 100' },
  { id: 'conference', label: 'Conference' },
  { id: 'all', label: 'All' },
];

/** The data the screen loads, tagged with its sport. */
type Loaded = { sport: 'nba'; data: NBALandscapeData } | { sport: 'ncaa'; data: EfficiencyLandscapeData };

/** Pushed from the Viz tab: the efficiency landscape for the selected sport. */
export default function EfficiencyLandscapeScreen() {
  const sport = useSelectedSport();
  return <Landscape key={sport.id} nba={sport.id === 'nba'} />;
}

function Landscape({ nba }: { nba: boolean }) {
  // undefined = the API's current season, same as web without ?season=.
  const [season, setSeason] = useState<number | undefined>(undefined);
  const [mode, setMode] = useState<NcaaMode>('top100');
  const [conferenceCode, setConferenceCode] = useState<string | undefined>(undefined);
  const favoriteIds = useAppSelector(selectFavoriteIds);
  const starred = useMemo(() => new Set(favoriteIds), [favoriteIds]);

  const seasons = useAsync(async () => (nba ? fetchNbaSeasons() : fetchSeasons()), [nba]);
  const loaded = useAsync<Loaded>(
    async () => (nba ? { sport: 'nba', data: await fetchNbaLandscape(season) } : { sport: 'ncaa', data: await fetchNcaaLandscape(season) }),
    [nba, season],
  );
  const conferences = useAsync<Conference[]>(async () => (nba ? [] : fetchConferences(season)), [nba, season]);

  const onTeamPress = useCallback(async (slug: string) => {
    if (nba) {
      openLink({ kind: 'web', path: `/nba/team/${slug}` });
      return;
    }
    router.push({ pathname: '/team/[slug]', params: season ? { slug, season: String(season) } : { slug } });
  }, [nba, season]);

  const changeSeason = (year: number) => {
    setSeason(year);
    // Conferences differ by season, so the chosen one may not exist any more.
    setConferenceCode(undefined);
  };

  const seasonLabel = loaded.status === 'ready' ? loaded.data.data.season_display : '';

  return (
    <ScrollScreen>
      <Container className="gap-4 py-6">
        <View className="flex-row flex-wrap items-center gap-3">
          {seasons.status === 'ready' ? (
            <SeasonSelect seasons={seasons.data} value={season} onChange={changeSeason} />
          ) : null}
          {seasonLabel ? <Text className="font-mono text-xs text-ink-fg2">{seasonLabel}</Text> : null}
        </View>
        <Text className="font-sans text-[15px] text-ink-fg2">
          {nba
            ? 'Adj Off against Adj Def for all 30 teams, with tier lines.'
            : 'Adj Off against Adj Def for every Division I team, with tier lines.'}
        </Text>
        <AsyncView
          state={loaded}
          loadingLabel="Loading landscape…"
          errorTitle="Could not load the landscape"
          isEmpty={(l) => l.data.teams.length === 0}
          emptyTitle="No ratings for this season"
          emptyMessage="Ratings have not been computed for the selected season."
        >
          {(l) => (
            <LandscapeBody
              loaded={l}
              mode={mode}
              onMode={setMode}
              conferenceCode={conferenceCode}
              onConference={setConferenceCode}
              conferences={conferences.status === 'ready' ? conferences.data : []}
              starredCount={starred.size}
              starred={starred}
              onTeamPress={onTeamPress}
            />
          )}
        </AsyncView>
      </Container>
    </ScrollScreen>
  );
}

interface LandscapeBodyProps {
  loaded: Loaded;
  mode: NcaaMode;
  onMode: (mode: NcaaMode) => void;
  conferenceCode: string | undefined;
  onConference: (code: string) => void;
  conferences: Conference[];
  starredCount: number;
  starred: ReadonlySet<string>;
  onTeamPress: (slug: string) => Promise<void>;
}

/** The controls above the chart, the chart, and the notes under it. */
function LandscapeBody({ loaded, mode, onMode, conferenceCode, onConference, conferences, starredCount, starred, onTeamPress }: LandscapeBodyProps) {
  const view: LandscapeView = useMemo(
    () =>
      loaded.sport === 'nba'
        ? nbaLandscapeView(loaded.data)
        : ncaaLandscapeView(loaded.data, { mode, conferenceCode, starred }),
    [loaded, mode, conferenceCode, starred],
  );

  const shownCode = conferenceCode ?? view.defaultConferenceCode ?? '';
  const conferenceOptions = useMemo(
    () => [...conferences].sort((a, b) => a.name.localeCompare(b.name)).map((c) => ({ id: c.code, label: c.name })),
    [conferences],
  );
  const drawnCount = view.teams.filter((t) => t.display !== 'hidden' || t.starred).length;

  return (
    <View className="gap-6">
      {loaded.sport === 'ncaa' ? (
        <View className="gap-3">
          <SegmentedControl fill value={mode} options={NCAA_MODES} onChange={onMode} />
          {mode === 'conference' && conferenceOptions.length > 0 ? (
            <View className="flex-row">
              <OptionPicker label="Conference" options={conferenceOptions} value={shownCode} onChange={onConference} />
            </View>
          ) : null}
        </View>
      ) : null}

      <LandscapeChart teams={view.teams} tiers={view.tiers} onTeamPress={onTeamPress} />

      <View className="gap-1">
        <Text className="font-mono text-xs text-ink-fg2">
          Showing {drawnCount} of {view.teams.length} teams · Max Adj Net {view.maxNet >= 0 ? '+' : ''}
          {view.maxNet.toFixed(1)}
          {view.referenceNet != null ? ` · Top-3 average Adj EM ${view.referenceNet.toFixed(1)}` : ''}
        </Text>
        {loaded.sport === 'ncaa' && starredCount > 0 ? (
          <Text className="font-sans text-xs leading-5 text-ink-fg2">Starred teams are always drawn as logos, with a ring.</Text>
        ) : null}
        {view.captions.map((caption) => (
          <Text key={caption} className="font-sans text-xs leading-5 text-ink-fg2">
            {caption}
          </Text>
        ))}
        {view.note ? <Text className="font-sans text-xs leading-5 text-ink-fg2">{view.note}</Text> : null}
      </View>
    </View>
  );
}
