import type { Conference, TrapezoidData } from '@macfax/core/types';
import { useCallback, useMemo, useState } from 'react';
import { Text, View } from 'react-native';

import { TrapezoidChart } from '@/src/charts/TrapezoidChart';
import type { TrapezoidPoint, TrapezoidShape } from '@/src/charts/trapezoidOption';
import { OptionPicker } from '@/src/components/OptionPicker';
import { SeasonSelect } from '@/src/components/SeasonSelect';
import { Container, ScrollScreen } from '@/src/components/ui/Screen';
import { AsyncView } from '@/src/components/ui/StateViews';
import { fetchConferences, fetchSeasons, fetchTrapezoid, resolveLogoUrl } from '@/src/lib/api';
import { openTeam } from '@/src/lib/openTeam';
import { useAsync } from '@/src/lib/useAsync';
import { useLastDefined } from '@/src/lib/useLastDefined';

const ALL = 'ALL';
/** Same filter ids as the website's trapezoid page. */
const TOURNAMENT_OPTIONS = [
  { id: 'NCAA_TOURNAMENT', label: 'NCAA Tournament' },
  { id: 'SOUTH', label: 'South Region' },
  { id: 'EAST', label: 'East Region' },
  { id: 'WEST', label: 'West Region' },
  { id: 'MIDWEST', label: 'Midwest Region' },
];
const TOURNAMENT_IDS = new Set(TOURNAMENT_OPTIONS.map((o) => o.id));
/** Teams drawn as logos even outside the trapezoid: the top of the rankings. The other ~300 are dots. */
const LOGO_RANK_CUTOFF = 25;

/** The Trapezoid of Excellence for a season, with web's conference filter. NCAA only. */
export default function TrapezoidScreen() {
  // undefined = the API's current season, same as web without ?season=.
  const [season, setSeason] = useState<number | undefined>(undefined);
  const [filter, setFilter] = useState(ALL);

  const seasons = useAsync(() => fetchSeasons(), []);
  const conferences = useAsync<Conference[]>(() => fetchConferences(season), [season]);
  const trapezoid = useAsync<TrapezoidData>(
    () => fetchTrapezoid(season, filter === ALL ? undefined : filter),
    [season, filter],
  );

  const changeSeason = (year: number) => {
    setSeason(year);
    // Conferences differ by season (realignment), and a bracket may not exist yet.
    setFilter(ALL);
  };

  const onTeamPress = useCallback(async (slug: string) => openTeam('ncaa', slug, season), [season]);

  const hasTournament = useLastDefined(trapezoid.status === 'ready' ? trapezoid.data.meta.has_tournament : undefined, false);
  const options = useMemo(
    () => [
      { id: ALL, label: 'All Conferences' },
      ...(hasTournament || TOURNAMENT_IDS.has(filter) ? TOURNAMENT_OPTIONS : []),
      ...(conferences.status === 'ready' ? conferences.data.map((c) => ({ id: c.code, label: `${c.name} (${c.code})` })) : []),
    ],
    [conferences, hasTournament, filter],
  );

  return (
    <ScrollScreen>
      <Container className="gap-4 py-6">
        <View className="flex-row flex-wrap items-center gap-3">
          {seasons.status === 'ready' ? <SeasonSelect seasons={seasons.data} value={season} onChange={changeSeason} /> : null}
          <OptionPicker label="Conference" options={options} value={filter} onChange={setFilter} />
        </View>
        <Text className="font-sans text-[15px] text-ink-fg2">
          Adj Tempo against Adj EM. The shaded trapezoid is the season&apos;s contender zone, computed from every D-I team. The conference
          filter changes which teams are shown, not the trapezoid.
        </Text>
        <AsyncView
          state={trapezoid}
          loadingLabel="Loading the trapezoid…"
          errorTitle="Could not load the trapezoid"
          isEmpty={(data) => data.teams.length === 0}
          emptyTitle="No teams for this filter"
        >
          {(data) => <TrapezoidBody data={data} onTeamPress={onTeamPress} />}
        </AsyncView>
      </Container>
    </ScrollScreen>
  );
}

function TrapezoidBody({ data, onTeamPress }: { data: TrapezoidData; onTeamPress: (slug: string) => Promise<void> }) {
  const teams: TrapezoidPoint[] = useMemo(
    () =>
      data.teams.map((t) => {
        const logoUrl = resolveLogoUrl(t.logo_url);
        const bigLogo = t.inside_trapezoid || (t.rank != null && t.rank <= LOGO_RANK_CUTOFF) || data.teams.length <= 60;
        return {
          slug: t.team_slug,
          name: t.team_name,
          conference: t.conference,
          conferenceName: t.conference_name,
          record: t.record,
          rank: t.rank,
          tempo: t.adj_tempo,
          em: t.adj_em,
          logoUrl,
          inside: t.inside_trapezoid,
          finish: t.tournament_finish ?? null,
          display: bigLogo && logoUrl ? 'logo' : 'dot',
        };
      }),
    [data],
  );
  const shape: TrapezoidShape = useMemo(
    () => ({
      xLeftTop: data.trapezoid.x_left_top,
      xRightTop: data.trapezoid.x_right_top,
      xLeftBot: data.trapezoid.x_left_bot,
      xRightBot: data.trapezoid.x_right_bot,
      yTop: data.trapezoid.y_top,
      yBot: data.trapezoid.y_bot,
    }),
    [data],
  );
  const averages = useMemo(() => ({ tempo: data.averages.avg_tempo, em: data.averages.avg_em }), [data]);
  const inside = teams.filter((t) => t.inside).length;

  return (
    <View className="gap-4">
      <TrapezoidChart teams={teams} shape={shape} averages={averages} onTeamPress={onTeamPress} />
      <View className="gap-1">
        <Text className="font-mono text-xs text-ink-fg2">
          Showing {data.meta.total_teams} teams · {inside} inside the trapezoid · {data.meta.season_display}
        </Text>
        <Text className="font-sans text-xs leading-5 text-ink-fg2">
          Teams inside the trapezoid and the top {LOGO_RANK_CUTOFF} are drawn as logos; the rest are dots.
        </Text>
        <Text className="font-sans text-xs leading-5 text-ink-fg2">Trapezoid of Excellence concept by Ryan Hammer.</Text>
      </View>
    </View>
  );
}
