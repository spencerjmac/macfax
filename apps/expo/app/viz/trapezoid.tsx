import type { TrapezoidData } from '@macfax/core/types';
import { useMemo, useState } from 'react';
import { Text } from 'react-native';

import { withEmptyFilter } from '@/src/charts/ChartFrame';
import { TrapezoidChart } from '@/src/charts/TrapezoidChart';
import type { TrapezoidPoint, TrapezoidShape } from '@/src/charts/trapezoidOption';
import { useChartData } from '@/src/charts/useChartData';
import { SeasonSelect } from '@/src/components/SeasonSelect';
import { ErrorState } from '@/src/components/ui/StateViews';
import { ChartFilter, filterOptions } from '@/src/components/viz/ChartFilter';
import { ChartScreen } from '@/src/components/viz/ChartScreen';
import type { TeamCardData } from '@/src/components/viz/ChartTeamCard';
import { TeamSearch, type SearchableTeam } from '@/src/components/viz/TeamSearch';
import { fetchRankings, fetchSeasons, fetchTrapezoid, resolveLogoUrl } from '@/src/lib/api';
import { TRAPEZOID_FILTERS, displayFor, filterById, topConference } from '@/src/lib/chartFilter';
import { openTeam } from '@/src/lib/openTeam';
import { useAsync } from '@/src/lib/useAsync';
import { useChartPick } from '@/src/lib/useChartPick';
import { useConferenceOptions } from '@/src/lib/useConferenceOptions';
import { trapezoidSummary } from '@/src/lib/vizSummary';
import { selectFavoriteIds } from '@/src/store/favoritesSlice';
import { useAppSelector } from '@/src/store/hooks';

const EMPTY_TEAMS: TrapezoidPoint[] = [];
const EMPTY_SHAPE: TrapezoidShape = { xLeftTop: 0, xRightTop: 0, xLeftBot: 0, xRightBot: 0, yTop: 0, yBot: 0 };
const EMPTY_AVERAGES = { tempo: 0, em: 0 };
const STATUS_TEXTS = { error: 'Could not load the trapezoid.', empty: 'No ratings for this season yet.' };
const isEmptyLoad = (d: TrapezoidData) => d.teams.length === 0;
const signed = (v: number) => `${v >= 0 ? '+' : ''}${v.toFixed(1)}`;
const FILTER_OPTIONS = filterOptions(TRAPEZOID_FILTERS);

/**
 * The Trapezoid of Excellence for a season. All teams are loaded once per
 * season and filtered here, so a filter change never reloads; the chart is
 * rendered on every path, so its WebView mounts once for the screen.
 */
export default function TrapezoidScreen() {
  // undefined = the API's current season, same as web without ?season=.
  const [season, setSeason] = useState<number | undefined>(undefined);
  const [filterId, setFilterId] = useState('top68');
  const [conferenceCode, setConferenceCode] = useState<string | undefined>(undefined);
  const favoriteIds = useAppSelector(selectFavoriteIds);
  const starred = useMemo(() => new Set(favoriteIds), [favoriteIds]);

  const seasons = useAsync(() => fetchSeasons(), []);
  const trapezoid = useAsync<TrapezoidData>(() => fetchTrapezoid(season), [season]);
  // AdjO and AdjD for the team card (the trapezoid endpoint has tempo and AdjEM only). Cached with the Rankings tab.
  const rankings = useAsync(() => fetchRankings(season), [season]);
  const conferenceOptions = useConferenceOptions(season);
  const { data, status } = useChartData(trapezoid, isEmptyLoad, STATUS_TEXTS);

  const filter = filterById(TRAPEZOID_FILTERS, filterId);
  const defaultConference = useMemo(
    () => (data ? topConference(data.teams.map((t) => ({ rank: t.rank, conference: t.conference }))) : null),
    [data],
  );
  const shownConference = conferenceCode ?? defaultConference ?? undefined;

  const teams: TrapezoidPoint[] = useMemo(() => {
    if (!data) return EMPTY_TEAMS;
    return data.teams.map((t) => ({
      slug: t.team_slug,
      name: t.team_name,
      rank: t.rank,
      tempo: t.adj_tempo,
      em: t.adj_em,
      logoUrl: resolveLogoUrl(t.logo_url),
      inside: t.inside_trapezoid,
      display: displayFor(filter, { rank: t.rank, conference: t.conference }, shownConference),
      starred: starred.has(t.team_slug),
    }));
  }, [data, filter, shownConference, starred]);
  const shape: TrapezoidShape = useMemo(
    () =>
      data
        ? {
            xLeftTop: data.trapezoid.x_left_top,
            xRightTop: data.trapezoid.x_right_top,
            xLeftBot: data.trapezoid.x_left_bot,
            xRightBot: data.trapezoid.x_right_bot,
            yTop: data.trapezoid.y_top,
            yBot: data.trapezoid.y_bot,
          }
        : EMPTY_SHAPE,
    [data],
  );
  const averages = useMemo(() => (data ? { tempo: data.averages.avg_tempo, em: data.averages.avg_em } : EMPTY_AVERAGES), [data]);

  const inFilter = useMemo(() => new Set(teams.filter((t) => t.display !== 'hidden').map((t) => t.slug)), [teams]);
  const pick = useChartPick((slug) => inFilter.has(slug));
  const summary = useMemo(() => trapezoidSummary(teams), [teams]);
  const searchable: SearchableTeam[] = useMemo(
    () => (data?.teams ?? []).map((t) => ({ slug: t.team_slug, name: t.team_name, subtitle: t.conference, logoUrl: resolveLogoUrl(t.logo_url) })),
    [data],
  );

  const changeSeason = (year: number) => {
    setSeason(year);
    // Conferences differ by season (realignment).
    setConferenceCode(undefined);
    pick.clear();
  };

  const picked = data?.teams.find((t) => t.team_slug === pick.slug) ?? null;
  const ratings = picked && rankings.status === 'ready' ? rankings.data.teams.find((r) => r.teamId === picked.team_slug) : undefined;
  const card: TeamCardData | null = picked
    ? {
        slug: picked.team_slug,
        name: picked.team_name,
        logoUrl: resolveLogoUrl(picked.logo_url),
        subtitle: [picked.conference_name, picked.record, picked.inside_trapezoid ? 'Inside the trapezoid' : 'Outside the trapezoid'].join(' · '),
        stats: [
          { label: 'Rank', value: picked.rank != null ? `#${picked.rank}` : '-' },
          { label: 'AdjEM', value: signed(picked.adj_em) },
          { label: 'AdjO', value: ratings ? ratings.adjO.toFixed(1) : '-' },
          { label: 'AdjD', value: ratings ? ratings.adjD.toFixed(1) : '-' },
        ],
      }
    : null;

  return (
    <ChartScreen
      season={
        <>
          {seasons.status === 'ready' ? <SeasonSelect seasons={seasons.data} value={season} onChange={changeSeason} /> : null}
          {data ? <Text className="font-mono text-xs text-ink-fg2">{data.meta.season_display}</Text> : null}
        </>
      }
      filter={
        <ChartFilter
          value={filterId}
          options={FILTER_OPTIONS}
          onChange={setFilterId}
          conference={{ options: conferenceOptions, value: shownConference ?? '', onChange: setConferenceCode, whenFilter: 'conference' }}
        />
      }
      search={<TeamSearch teams={searchable} onSelect={pick.fromSearch} />}
      takeaway={summary.takeaway}
      chart={
        <TrapezoidChart
          teams={teams}
          shape={shape}
          averages={averages}
          highlightSlug={pick.slug}
          status={withEmptyFilter(status, inFilter.size + (pick.slug ? 1 : 0))}
          onTeamPress={pick.fromTap}
        />
      }
      error={trapezoid.status === 'error' ? <ErrorState title="Could not load the trapezoid" message={trapezoid.message} onRetry={trapezoid.retry} /> : null}
      card={card ? { team: card, opensWebsite: false, onOpen: () => openTeam('ncaa', card.slug, season), onClose: pick.clear } : null}
      legend={summary.legend}
      caption="Teams inside the trapezoid pair contender-level efficiency with a tempo that has won. Concept by Ryan Hammer."
    />
  );
}
