'use client';

import { useEffect, useMemo, useState, type MouseEvent, type ReactNode } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import clsx from 'clsx';
import { TeamSeason } from '@macfax/core/types';
import { heatStyleFromPercentile } from '@macfax/core/lib/rankingUtils';
import { fetchTeamGameLog } from '@/lib/api';
import { formatGameDate } from '@/lib/dates';
import TableTabs from '../table/TableTabs';
import HeatLegend from '../HeatLegend';
import QuadBadge from './QuadBadge';
import { projectedScoreText } from './projectedScore';
import { UPCOMING_SITE, winPctText } from './upcoming';
import { useTeamSchedule } from './useTeamSchedule';
import { seasonYearFromDisplay } from './format';
import {
  FACTOR_BETTER, SITE_LABEL, factorPercentile, factorStats, factorValue, gameHref, isNonD1, isPlayed,
  pts1, resultText, shotLine, signed1, signed2, gameScorePercentile, GAME_SCORE_CUTOFF,
  type FactorKey, type FactorStats, type GameLogEntry,
} from './schedule';

type View = 'results' | 'four-factors' | 'shooting';
const VIEWS: { id: View; label: string }[] = [
  { id: 'results', label: 'Results' },
  { id: 'four-factors', label: 'Four Factors' },
  { id: 'shooting', label: 'Shooting' },
];

const FACTOR_PAIRS: { label: string; cols: [FactorKey, string][] }[] = [
  { label: 'eFG%', cols: [['efg_pct', 'eFG'], ['opp_efg_pct', 'Opp']] },
  { label: 'TOV%', cols: [['tov_pct', 'TOV'], ['opp_tov_pct', 'Forced']] },
  { label: 'Rebounding', cols: [['orb_pct', 'ORB'], ['drb_pct', 'DRB']] },
  { label: 'FTR', cols: [['ftr', 'FTR'], ['opp_ftr', 'Opp']] },
];

const TH = 'px-3 py-2 text-xs font-semibold uppercase tracking-wide text-text-muted whitespace-nowrap';
const TD = 'px-3 py-2 text-sm whitespace-nowrap';
const NUM = `${TD} text-right font-mono`;
// Date and Opponent stay pinned while a phone scrolls the table sideways: Opponent starts where the
// fixed-width Date column ends (w-[4.5rem] = left-[4.5rem]).
const PIN_DATE = 'sticky left-0 z-10 w-[4.5rem] min-w-[4.5rem] px-2 sm:px-3';
const PIN_OPP = 'sticky left-[4.5rem] z-10 border-r border-ui-border px-2 sm:px-3';

function ResultCell({ g }: { g: GameLogEntry }) {
  return (
    <td className={`${TD} font-mono`}>
      <span className={clsx('font-bold', g.result === 'W' ? 'text-green-600' : g.result === 'L' ? 'text-red-500' : '')}>
        {resultText(g)}
      </span>
    </td>
  );
}

export default function ScheduleTab({ team }: { team: TeamSeason }) {
  const router = useRouter();
  const [view, setView] = useState<View>('results');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [games, setGames] = useState<GameLogEntry[]>([]);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const response = await fetchTeamGameLog(team.teamId, seasonYearFromDisplay(team.season));
        if (!response.ok) throw new Error(`Failed to fetch game log: ${response.statusText}`);
        const data = await response.json();
        const rows: GameLogEntry[] = (data.game_log || []).filter(isPlayed);
        // date order (the API sends it so; sort anyway so the table never depends on that)
        rows.sort((a, b) => (a.game_date < b.game_date ? -1 : a.game_date > b.game_date ? 1 : 0));
        if (!cancelled) setGames(rows);
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : 'Failed to load the schedule');
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => { cancelled = true; };
  }, [team.teamId, team.season]);

  const schedule = useTeamSchedule(team.teamId, seasonYearFromDisplay(team.season));
  // Upcoming games are listed in the Results view only
  const upcoming = view === 'results' ? schedule.data?.games ?? [] : [];

  const stats = useMemo(() => {
    const out = {} as Record<FactorKey, FactorStats | null>;
    for (const key of Object.keys(FACTOR_BETTER) as FactorKey[]) out[key] = factorStats(games, key);
    return out;
  }, [games]);

  if (loading || (games.length === 0 && schedule.loading)) {
    return <div className="p-12 text-center text-text-muted">Loading schedule...</div>;
  }
  if (error) {
    return (
      <div className="p-6 bg-ui-surface border border-ui-border rounded-lg text-center">
        <p className="text-red-500 mb-2">Error loading the schedule</p>
        <p className="text-text-muted text-sm">{error}</p>
      </div>
    );
  }
  if (games.length === 0 && !schedule.data?.games.length) {
    return (
      <div className="p-6 bg-ui-surface border border-ui-border rounded-lg text-center text-text-muted">
        No games played yet.
      </div>
    );
  }

  // The whole row opens the game. The date is also a real link (keyboard, middle-click).
  const openGame = (e: MouseEvent, href: string | null) => {
    if (!href || (e.target as HTMLElement).closest('a')) return;
    if (e.metaKey || e.ctrlKey) window.open(href, '_blank', 'noopener');
    else router.push(href);
  };

  const lead = (g: GameLogEntry, href: string | null, muted: boolean): ReactNode => (
    <>
      <td className={clsx('py-2 text-sm whitespace-nowrap text-text-muted', PIN_DATE,
        muted ? 'bg-ui-surface' : 'bg-ui-card group-hover:bg-ui-surface')}>
        {href ? <Link href={href} className="hover:text-brand">{formatGameDate(g.game_date)}</Link> : formatGameDate(g.game_date)}
      </td>
      <td className={clsx('py-2 text-sm font-semibold', PIN_OPP,
        muted ? 'bg-ui-surface' : 'bg-ui-card group-hover:bg-ui-surface')}>
        {/* narrow on phones (long names wrap), so the scrolling columns keep room */}
        <div className="w-28 whitespace-normal sm:w-auto sm:whitespace-nowrap">
          {g.opponent_rank != null && <span className="mr-1.5 font-mono text-[11px] font-normal text-text-muted">#{g.opponent_rank}</span>}
          {g.opponent_name}
          {muted && <span className="ml-1.5 text-[11px] font-normal text-amber-600">Non-D1</span>}
        </div>
      </td>
    </>
  );

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-2xl font-bold m-0">{team.season} Schedule</h2>
        <TableTabs tabs={VIEWS} active={view} onChange={setView} />
      </div>
      {view === 'four-factors' && (
        <HeatLegend basis="this team's D-I games" note="shaded by distance from its own average; lower TOV% and opponent rates are better" />
      )}

      <div className="overflow-x-auto border border-ui-border rounded-lg">
        <table className="w-full border-collapse">
          <thead className="bg-ui-surface">
            {view === 'four-factors' ? (
              <>
                <tr className="border-b border-ui-border">
                  <th className={clsx(TH, 'text-left bg-ui-surface', PIN_DATE)} rowSpan={2}>Date</th>
                  <th className={clsx(TH, 'text-left bg-ui-surface', PIN_OPP)} rowSpan={2}>Opponent</th>
                  <th className={`${TH} text-left`} rowSpan={2}>Result</th>
                  {FACTOR_PAIRS.map((p) => (
                    <th key={p.label} className={`${TH} text-center border-l border-ui-border`} colSpan={2}>{p.label}</th>
                  ))}
                </tr>
                <tr className="border-b border-ui-border">
                  {FACTOR_PAIRS.flatMap((p) => p.cols.map(([k, label], i) => (
                    <th key={k} className={clsx(TH, 'text-right', i === 0 && 'border-l border-ui-border')}>{label}</th>
                  )))}
                </tr>
              </>
            ) : (
              <tr className="border-b border-ui-border">
                <th className={clsx(TH, 'text-left bg-ui-surface', PIN_DATE)}>Date</th>
                <th className={clsx(TH, 'text-left bg-ui-surface', PIN_OPP)}>Opponent</th>
                {view === 'results' ? (
                  <>
                    <th className={`${TH} text-left`}>Site</th>
                    <th className={`${TH} text-left`}>Quad</th>
                    <th className={`${TH} text-left`}>Result</th>
                    <th className={`${TH} text-right`}>Off Eff</th>
                    <th className={`${TH} text-right`}>Def Eff</th>
                    <th className={`${TH} text-right`}>Pace</th>
                    <th className={`${TH} text-right`}>Game Value</th>
                    <th className={`${TH} text-right`}>Game Score</th>
                  </>
                ) : (
                  <>
                    <th className={`${TH} text-left`}>Result</th>
                    <th className={`${TH} text-right`}>2P%</th>
                    <th className={`${TH} text-right`}>3PM-A (3P%)</th>
                    <th className={`${TH} text-right`}>FTM-A (FT%)</th>
                    <th className={`${TH} text-right`}>3PA Rate</th>
                    <th className={`${TH} text-right`}>AST%</th>
                    <th className={`${TH} text-right`}>STL%</th>
                    <th className={`${TH} text-right`}>BLK%</th>
                  </>
                )}
              </tr>
            )}
          </thead>
          <tbody>
            {view === 'results' && games.length === 0 && (
              <tr className="border-t border-ui-border">
                <td className={`${TD} text-text-muted`} colSpan={10}>No games played yet.</td>
              </tr>
            )}
            {games.map((g, idx) => {
              const href = gameHref(g);
              const muted = isNonD1(g);
              return (
                <tr
                  key={g.id ?? idx}
                  onClick={(e) => openGame(e, href)}
                  className={clsx(
                    'group border-t border-ui-border transition-colors',
                    muted ? 'bg-ui-surface text-text-muted' : 'hover:bg-ui-surface',
                    href && 'cursor-pointer',
                  )}
                >
                  {lead(g, href, muted)}
                  {view === 'results' && (
                    <>
                      <td className={TD}>{SITE_LABEL[g.home_away] ?? g.home_away}</td>
                      <td className={TD}><QuadBadge quad={g.quadrant} /></td>
                      <ResultCell g={g} />
                      <td className={NUM}>{pts1(g.ortg)}</td>
                      <td className={NUM}>{pts1(g.drtg)}</td>
                      <td className={NUM}>{pts1(g.pace)}</td>
                      <td className={NUM}>{signed2(g.game_value)}</td>
                      <td className={NUM} style={heatStyleFromPercentile(gameScorePercentile(g.game_score))}>
                        {signed1(g.game_score)}
                      </td>
                    </>
                  )}
                  {view === 'four-factors' && (
                    <>
                      <ResultCell g={g} />
                      {FACTOR_PAIRS.flatMap((p) => p.cols.map(([k], i) => {
                        const pct = factorPercentile(g, k, stats[k]);
                        return (
                          <td
                            key={k}
                            className={clsx(NUM, i === 0 && 'border-l border-ui-border')}
                            style={pct != null ? heatStyleFromPercentile(pct, FACTOR_BETTER[k]) : undefined}
                          >
                            {pts1(factorValue(g, k))}
                          </td>
                        );
                      }))}
                    </>
                  )}
                  {view === 'shooting' && (
                    <>
                      <ResultCell g={g} />
                      <td className={NUM}>{pts1(g.fg2_pct)}</td>
                      <td className={NUM}>{shotLine(g.fg3m, g.fg3a, g.fg3_pct)}</td>
                      <td className={NUM}>{shotLine(g.ftm, g.fta, g.ft_pct)}</td>
                      <td className={NUM}>{pts1(g.fg3_rate)}</td>
                      <td className={NUM}>{pts1(g.ast_pct)}</td>
                      <td className={NUM}>{pts1(g.stl_pct)}</td>
                      <td className={NUM}>{pts1(g.blk_pct)}</td>
                    </>
                  )}
                </tr>
              );
            })}
            {upcoming.length > 0 && (
              <tr className="border-t-2 border-ui-border bg-ui-surface">
                {/* smaller on phones: the pinned Date column is 4.5rem wide */}
                <th className={clsx(TH, 'text-left bg-ui-surface', PIN_DATE, '!px-1 !tracking-normal !text-[11px] sm:!px-3 sm:!text-xs')}>Upcoming</th>
                <th className={clsx(TH, 'text-left bg-ui-surface', PIN_OPP)}>Opponent</th>
                <th className={`${TH} text-left`}>Site</th>
                <th className={`${TH} text-left`}>Proj. Quad</th>
                <th className={`${TH} text-left`}>Win %</th>
                <th className={`${TH} text-left`} colSpan={4}>Proj. Score</th>
                <th aria-label="Game Score" />
              </tr>
            )}
            {upcoming.map((g) => (
              <tr key={`upcoming-${g.game_id}`} className="border-t border-ui-border text-text-muted">
                <td className={clsx('py-2 text-sm whitespace-nowrap bg-ui-card', PIN_DATE)}>{formatGameDate(g.date)}</td>
                <td className={clsx('py-2 text-sm bg-ui-card', PIN_OPP)}>
                  <div className="w-28 whitespace-normal sm:w-auto sm:whitespace-nowrap">
                    {g.opponent.rank != null && <span className="mr-1.5 font-mono text-[11px]">#{g.opponent.rank}</span>}
                    {g.opponent.name}
                    {!g.opponent.is_d1 && <span className="ml-1.5 text-[11px] text-amber-600">Non-D1</span>}
                  </div>
                </td>
                <td className={TD}>{UPCOMING_SITE[g.site]}</td>
                <td className={TD}><QuadBadge quad={g.quadrant} /></td>
                <td className={`${TD} font-mono`}>{winPctText(g.win_prob)}</td>
                <td className={`${TD} font-mono`} colSpan={4}>{projectedScoreText(g)}</td>
                <td />
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <p className="text-sm text-text-muted">
        {`${games.length} games · rank is the opponent's current Macfax rank · Off/Def Eff per 100 possessions · click a row for the game`}
        {view === 'results' && ` · Game Score is shaded teal above 0 and coral below, strongest at ±${GAME_SCORE_CUTOFF}`}
        {upcoming.length > 0 && ` · ${upcoming.length} upcoming: win %, score and quad are projections`}
      </p>
      {view === 'results' && schedule.failed && <p className="text-sm text-red-500">Could not load the upcoming games.</p>}
    </div>
  );
}
