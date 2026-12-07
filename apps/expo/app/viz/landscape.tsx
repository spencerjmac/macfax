import type { EfficiencyLandscapeData } from '@macfax/core/types';
import type { NBALandscapeData } from '@macfax/core/types/nba';
import { useMemo, useState } from 'react';
import { Text } from 'react-native';

import { withEmptyFilter } from '@/src/charts/ChartFrame';
import { LandscapeChart } from '@/src/charts/LandscapeChart';
import { useChartData } from '@/src/charts/useChartData';
import { SeasonSelect } from '@/src/components/SeasonSelect';
import { ErrorState } from '@/src/components/ui/StateViews';
import { ChartFilter, filterOptions } from '@/src/components/viz/ChartFilter';
import { ChartScreen } from '@/src/components/viz/ChartScreen';
import type { TeamCardData } from '@/src/components/viz/ChartTeamCard';
import { TeamSearch, type SearchableTeam } from '@/src/components/viz/TeamSearch';
import { fetchNbaLandscape, fetchNbaSeasons, fetchNcaaLandscape, fetchSeasons } from '@/src/lib/api';
import { LANDSCAPE_FILTERS, filterById } from '@/src/lib/chartFilter';
import { nbaLandscapeView, ncaaLandscapeView, type LandscapeView } from '@/src/lib/landscape';
import { openTeam } from '@/src/lib/openTeam';
import { useAsync } from '@/src/lib/useAsync';
import { useChartPick } from '@/src/lib/useChartPick';
import { useConferenceOptions } from '@/src/lib/useConferenceOptions';
import { landscapeSummary } from '@/src/lib/vizSummary';
import { selectFavoriteIds } from '@/src/store/favoritesSlice';
import { useAppSelector, useSelectedSport } from '@/src/store/hooks';

/** The data the screen loads, tagged with its sport. */
type Loaded = { sport: 'nba'; data: NBALandscapeData } | { sport: 'ncaa'; data: EfficiencyLandscapeData };

const EMPTY_VIEW: LandscapeView = { seasonLabel: '', maxNet: 0, teams: [], tiers: [], referenceNet: null, defaultConferenceCode: null };
const STATUS_TEXTS = { error: 'Could not load the landscape.', empty: 'Ratings have not been computed for this season.' };
const isEmptyLoad = (l: Loaded) => l.data.teams.length === 0;
const signed = (v: number) => `${v >= 0 ? '+' : ''}${v.toFixed(1)}`;
const FILTER_OPTIONS = filterOptions(LANDSCAPE_FILTERS);

/** Pushed from the Viz tab: the efficiency landscape for the selected sport. */
export default function EfficiencyLandscapeScreen() {
  const sport = useSelectedSport();
  return <Landscape key={sport.id} nba={sport.id === 'nba'} />;
}

/**
 * The chart is rendered on every path (never inside a loading switch), so its
 * WebView mounts once for the screen; seasons and filters only send new data.
 */
function Landscape({ nba }: { nba: boolean }) {
  // undefined = the API's current season, same as web without ?season=.
  const [season, setSeason] = useState<number | undefined>(undefined);
  const [filterId, setFilterId] = useState('top100');
  const [conferenceCode, setConferenceCode] = useState<string | undefined>(undefined);
  const favoriteIds = useAppSelector(selectFavoriteIds);
  // Starred teams are NCAA-only.
  const starred = useMemo(() => new Set(nba ? [] : favoriteIds), [nba, favoriteIds]);

  const seasons = useAsync(async () => (nba ? fetchNbaSeasons() : fetchSeasons()), [nba]);
  const loaded = useAsync<Loaded>(
    async () => (nba ? { sport: 'nba', data: await fetchNbaLandscape(season) } : { sport: 'ncaa', data: await fetchNcaaLandscape(season) }),
    [nba, season],
  );
  const conferenceOptions = useConferenceOptions(season, !nba);
  const { data, status } = useChartData(loaded, isEmptyLoad, STATUS_TEXTS);

  const filter = filterById(LANDSCAPE_FILTERS, filterId);
  const view = useMemo(() => {
    if (!data) return EMPTY_VIEW;
    return data.sport === 'nba' ? nbaLandscapeView(data.data) : ncaaLandscapeView(data.data, { filter, conferenceCode, starred });
  }, [data, filter, conferenceCode, starred]);

  const inFilter = useMemo(() => new Set(view.teams.filter((t) => t.display !== 'hidden').map((t) => t.slug)), [view.teams]);
  const pick = useChartPick((slug) => inFilter.has(slug));
  const summary = useMemo(() => landscapeSummary(view.teams, view.tiers, nba ? 'Adj Net' : 'AdjEM'), [view.teams, view.tiers, nba]);
  const searchable: SearchableTeam[] = useMemo(
    () => view.teams.map((t) => ({ slug: t.slug, name: t.name, subtitle: t.conferenceCode, logoUrl: t.logoUrl })),
    [view.teams],
  );

  const changeSeason = (year: number) => {
    setSeason(year);
    // Conferences differ by season, so the chosen one may not exist any more.
    setConferenceCode(undefined);
    pick.clear();
  };

  const picked = view.teams.find((t) => t.slug === pick.slug) ?? null;
  const card: TeamCardData | null = picked
    ? {
        slug: picked.slug,
        name: picked.name,
        logoUrl: picked.logoUrl,
        subtitle: [picked.conference, picked.record, picked.finish].filter(Boolean).join(' · '),
        stats: [
          { label: 'Rank', value: picked.rank != null ? `#${picked.rank}` : '-' },
          { label: nba ? 'Adj Net' : 'AdjEM', value: signed(picked.net) },
          { label: nba ? 'Adj Off' : 'AdjO', value: picked.off.toFixed(1) },
          { label: nba ? 'Adj Def' : 'AdjD', value: picked.def.toFixed(1) },
        ],
      }
    : null;

  return (
    <ChartScreen
      season={
        <>
          {seasons.status === 'ready' ? <SeasonSelect seasons={seasons.data} value={season} onChange={changeSeason} /> : null}
          {view.seasonLabel ? <Text className="font-mono text-xs text-ink-fg2">{view.seasonLabel}</Text> : null}
        </>
      }
      filter={
        nba ? null : (
          <ChartFilter
            value={filterId}
            options={FILTER_OPTIONS}
            onChange={setFilterId}
            conference={{
              options: conferenceOptions,
              value: conferenceCode ?? view.defaultConferenceCode ?? '',
              onChange: setConferenceCode,
              whenFilter: 'conference',
            }}
          />
        )
      }
      search={<TeamSearch teams={searchable} onSelect={pick.fromSearch} />}
      takeaway={summary.takeaway}
      chart={
        <LandscapeChart
          teams={view.teams}
          tiers={view.tiers}
          highlightSlug={pick.slug}
          status={withEmptyFilter(status, inFilter.size + (pick.slug ? 1 : 0))}
          onTeamPress={pick.fromTap}
        />
      }
      error={loaded.status === 'error' ? <ErrorState title="Could not load the landscape" message={loaded.message} onRetry={loaded.retry} /> : null}
      card={card ? { team: card, opensWebsite: nba, onOpen: () => openTeam(nba ? 'nba' : 'ncaa', card.slug, season), onClose: pick.clear } : null}
      legend={summary.legend}
      caption="Up and to the right is better: high Adj Off, low Adj Def. Lines are tiers of net rating; teams above one belong to that tier."
    />
  );
}
