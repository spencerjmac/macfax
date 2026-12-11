'use client';

import { useEffect, useMemo, useState, type ReactNode } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import clsx from 'clsx';
import { NCAAPlayerSeasonStats, TeamSeason } from '@macfax/core/types';
import { TeamRanks, TeamChecklist, CinderellaIndexResult } from '@macfax/core/lib/rankings';
import type { TeamStatRanks } from '@macfax/core/lib/teamStats';
import { computeRanks, heatStyleFromPercentile } from '@macfax/core/lib/rankingUtils';
import { autoNcaaMinMinutes } from '@macfax/core/lib/playerThresholds';
import { BOX_MPR_NOTE, NCAA_LINEUP_INCOMPLETE_SEASONS, isBoxMprSeason } from '@macfax/core/config/ncaa';
import { fetchTeamGameLog } from '@/lib/api';
import { formatGameDate } from '@/lib/dates';
import { MetricTooltip } from '../glossary/MetricTooltip';
import HeatLegend from '../HeatLegend';
import CinderellaCard from './CinderellaCard';
import CrystalBallCompact from './CrystalBallCompact';
import { FOUR_FACTORS, StatCell } from './TeamStatsTab';
import { seasonYearFromDisplay } from './format';
import { MPR_KEYS, heatBasis, heatBasisLabel, heatFor, type MprKey } from './leagueHeat';
import { gameHref } from './schedule';
import UpcomingCard from './UpcomingCard';
import { scheduleSnapshot, type TeamScheduleData } from './upcoming';
import { useTeamSchedule } from './useTeamSchedule';
import { tabQuery, type TabId } from './tabs';
import {
  impactPool, killShotText, luckText, markerPercent, opponentText, recentGames, scoreDash, topByMpr,
  type OverviewGame,
} from './overview';

const DASH = <span className="text-text-muted">—</span>;

/** A link to another tab: a real href, but the switch is the page's own pushState, not a server round trip. */
function TabLink({ tab, onSelectTab, children }: { tab: TabId; onSelectTab: (tab: TabId) => void; children: ReactNode }) {
  const searchParams = useSearchParams();
  return (
    <a
      href={tabQuery(searchParams.toString(), tab)}
      onClick={(e) => {
        if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return;
        e.preventDefault();
        onSelectTab(tab);
        window.scrollTo({ top: 0 });
      }}
      className="text-sm text-brand hover:underline whitespace-nowrap"
    >
      {children}
    </a>
  );
}

function Heading({ children, action }: { children: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex items-baseline justify-between gap-3 mb-3">
      <h2 className="text-xl font-bold m-0">{children}</h2>
      {action}
    </div>
  );
}

// ── Snapshot strip ───────────────────────────────────────────────────────────
function SnapshotItem({ label, value, rank }: { label: ReactNode; value: ReactNode; rank?: number | null }) {
  return (
    <div className="min-w-0 px-4 py-3">
      <div className="text-xs text-text-muted mb-0.5">{label}</div>
      <div className="flex items-baseline gap-2">
        <span className="text-2xl font-bold font-mono text-text-primary">{value}</span>
        {rank != null && <span className="text-xs font-mono font-semibold text-brand">#{rank}</span>}
      </div>
    </div>
  );
}

function Snapshot({ team, ranks, schedule }: { team: TeamSeason; ranks: TeamRanks; schedule: TeamScheduleData | null }) {
  const projected = scheduleSnapshot(schedule);
  return (
    <div className="grid grid-cols-2 sm:grid-cols-4 xl:grid-cols-8 bg-ui-card border border-ui-border rounded-lg divide-ui-border sm:divide-x">
      <SnapshotItem label="Record" value={team.record || DASH} />
      <SnapshotItem label="Conf" value={team.conference_record || DASH} />
      <SnapshotItem
        label={<MetricTooltip termId="wab">WAB</MetricTooltip>}
        value={team.wab != null ? `${team.wab > 0 ? '+' : ''}${team.wab.toFixed(2)}` : DASH}
        rank={team.wab != null ? ranks.wab : null}
      />
      <SnapshotItem label={<MetricTooltip termId="sor">SOR</MetricTooltip>} value={team.sor_rank != null ? `#${team.sor_rank}` : DASH} />
      <SnapshotItem label={<MetricTooltip termId="sos">SOS</MetricTooltip>} value={team.sos_rank != null ? `#${team.sos_rank}` : DASH} />
      <SnapshotItem label="NC SOS" value={team.nc_sos_rank != null ? `#${team.nc_sos_rank}` : DASH} />
      <SnapshotItem label="Projected record" value={projected.record ?? DASH} />
      <SnapshotItem label="Remaining SOS" value={projected.sos ?? DASH} />
    </div>
  );
}

// ── Team Profile ─────────────────────────────────────────────────────────────
function ProfileRow({ label, value, rank, percentile, ends }: {
  label: ReactNode; value: ReactNode; rank?: number | null; percentile?: number | null; ends?: [string, string];
}) {
  const pos = markerPercent(percentile);
  return (
    <div>
      <div className="flex items-baseline justify-between gap-3">
        <span className="text-sm font-semibold">{label}</span>
        <span className="flex items-baseline gap-2">
          <span className="font-mono font-bold text-text-primary">{value}</span>
          {rank != null && <span className="text-xs font-mono text-text-muted">#{rank}</span>}
        </span>
      </div>
      {pos != null && ends && (
        <div className="mt-1.5">
          <div className="relative h-1.5 bg-ui-border rounded-full">
            <div className="absolute inset-y-0 left-0 bg-brand/30 rounded-full" style={{ width: `${pos}%` }} />
            <div
              className="absolute top-1/2 w-3 h-3 -translate-x-1/2 -translate-y-1/2 rounded-full bg-brand border-2 border-ui-card"
              style={{ left: `${pos}%` }}
            />
          </div>
          <div className="flex justify-between text-[11px] text-text-muted mt-1">
            <span>{ends[0]}</span>
            <span>{ends[1]}</span>
          </div>
        </div>
      )}
    </div>
  );
}

function TeamProfile({ team, statRanks }: { team: TeamSeason; statRanks: TeamStatRanks }) {
  const tempo = statRanks.adjTempo;
  const ffi = statRanks.four_factor_index_100;
  const luck = statRanks.luck_wins;
  const killShot = team.kill_shot_margin_pg;
  const killShotRank = statRanks.kill_shot_margin_pg;
  return (
    <section className="min-w-0">
      <Heading>Team Profile</Heading>
      <div className="bg-ui-card border border-ui-border rounded-lg p-4 space-y-4">
        <ProfileRow
          label={<MetricTooltip termId="tempo">Tempo</MetricTooltip>}
          value={team.adjTempo != null ? team.adjTempo.toFixed(1) : '—'}
          rank={team.adjTempo != null ? tempo?.rank : null}
          percentile={team.adjTempo != null ? tempo?.percentile : null}
          ends={['Slow', 'Fast']}
        />
        <ProfileRow
          label="Four Factor Index"
          value={team.four_factor_index_100 != null ? team.four_factor_index_100.toFixed(1) : '—'}
          rank={team.four_factor_index_100 != null ? ffi?.rank : null}
          percentile={team.four_factor_index_100 != null ? ffi?.percentile : null}
          ends={['Weak', 'Strong']}
        />
        <ProfileRow
          label="Luck"
          value={team.luck_wins != null ? `${luckText(team.luck_wins)} W` : '—'}
          rank={team.luck_wins != null ? luck?.rank : null}
          percentile={team.luck_wins != null ? luck?.percentile : null}
          ends={['Unlucky', 'Lucky']}
        />
        <ProfileRow
          label="Kill Shot Margin"
          value={<span title="Kill shots for minus against, per game">{`${killShotText(killShot)}${killShot != null ? ' / g' : ''}`}</span>}
          rank={killShot != null ? killShotRank?.rank : null}
          percentile={killShot != null ? killShotRank?.percentile : null}
          ends={['Weak', 'Strong']}
        />
      </div>
    </section>
  );
}

// ── Recent Games ─────────────────────────────────────────────────────────────
function RecentGames({ log, loading, failed }: { log: OverviewGame[]; loading: boolean; failed: boolean }) {
  const { last, previous } = useMemo(() => recentGames(log), [log]);
  const resultColor = (r: string | null) => (r === 'W' ? 'text-green-600' : 'text-red-500');

  let body: ReactNode;
  if (loading) body = <p className="text-sm text-text-muted m-0">Loading games...</p>;
  else if (failed) body = <p className="text-sm text-red-500 m-0">Could not load the games.</p>;
  else if (!last) body = <p className="text-sm text-text-muted m-0">No games played yet.</p>;
  else {
    const lastHref = gameHref(last);
    const headline = (
      <>
        <span className={clsx('font-bold', resultColor(last.result))}>{last.result}</span>{' '}
        <span>{scoreDash(last)} {opponentText(last)}</span>
        <span className="text-text-muted"> · {formatGameDate(last.game_date)}</span>
      </>
    );
    body = (
      <>
        <div className="text-lg font-semibold">
          {lastHref ? <Link href={lastHref} className="hover:text-brand">{headline}</Link> : headline}
        </div>
        {previous.length > 0 && (
          <ul className="list-none p-0 mt-3 mb-0 grid grid-cols-1 sm:grid-cols-2 gap-2">
            {previous.map((g) => {
              const href = gameHref(g);
              const chip = (
                <>
                  <span className={clsx('w-3 shrink-0 font-bold font-mono', resultColor(g.result))}>{g.result}</span>
                  <span className="shrink-0 font-mono text-xs">{scoreDash(g)}</span>
                  <span className="min-w-0 flex-1 truncate text-xs" title={opponentText(g)}>
                    {g.opponent_rank != null && <span className="font-mono text-text-muted mr-1">#{g.opponent_rank}</span>}
                    {g.home_away === 'A' && <span className="text-text-muted">at </span>}
                    <span className="font-semibold">{g.opponent_name}</span>
                  </span>
                  <span className="shrink-0 text-[11px] text-text-muted">{formatGameDate(g.game_date)}</span>
                </>
              );
              const cls = 'flex items-baseline gap-2 px-2.5 py-1.5 border border-ui-border rounded-md bg-ui-surface';
              return (
                <li key={`${g.game_id}-${g.game_date}`} className="min-w-0">
                  {href ? <Link href={href} className={clsx(cls, 'hover:border-brand')}>{chip}</Link> : <div className={cls}>{chip}</div>}
                </li>
              );
            })}
          </ul>
        )}
      </>
    );
  }
  return (
    <section className="min-w-0">
      <Heading>Recent Games</Heading>
      <div className="bg-ui-card border border-ui-border rounded-lg p-4">{body}</div>
    </section>
  );
}

// ── Top Players ──────────────────────────────────────────────────────────────
function TopPlayers({ players, loading, failed, season, onSelectTab }: {
  players: NCAAPlayerSeasonStats[]; loading: boolean; failed: boolean; season: number | undefined; onSelectTab: (tab: TabId) => void;
}) {
  // 2020-2024: the API serves box-score MPR, so the columns read "Box ..." and carry the † note
  const boxMpr = isBoxMprSeason(season);
  const { top, rosterHeat, basis } = useMemo(() => {
    const lineupIncomplete = season != null && NCAA_LINEUP_INCOMPLETE_SEASONS.includes(season);
    const pool = impactPool(players, autoNcaaMinMinutes(players), lineupIncomplete, boxMpr);
    // The roster's own ranks are the fallback for a player the league percentiles don't cover.
    const rank = (key: MprKey) =>
      computeRanks(pool.map((p) => ({ id: p.player_id, value: p[key] })), 'higher');
    const rosterHeat = { bpr: rank('bpr'), obpr: rank('obpr'), dbpr: rank('dbpr') };
    const top = topByMpr(pool);
    const sources = top.flatMap((p) => MPR_KEYS.map((k) => heatFor(p, k, rosterHeat[k].get(p.player_id)?.percentile).source));
    return { top, rosterHeat, basis: heatBasis(sources) };
  }, [players, season, boxMpr]);

  const cell = (p: NCAAPlayerSeasonStats, key: MprKey, strong = false) => {
    const v = p[key];
    return (
      <td
        className={clsx('px-3 py-2 text-right font-mono text-sm whitespace-nowrap', strong && 'font-semibold')}
        style={heatStyleFromPercentile(heatFor(p, key, rosterHeat[key].get(p.player_id)?.percentile).percentile, 'higher')}
      >
        {v == null ? '—' : v.toFixed(1)}
      </td>
    );
  };

  return (
    <section className="min-w-0">
      <Heading action={<TabLink tab="players" onSelectTab={onSelectTab}>All players →</TabLink>}>Top Players</Heading>
      {loading ? (
        <div className="bg-ui-card border border-ui-border rounded-lg p-4 text-sm text-text-muted">Loading roster...</div>
      ) : failed ? (
        <div className="bg-ui-card border border-ui-border rounded-lg p-4 text-sm text-red-500">Could not load the roster.</div>
      ) : top.length === 0 ? (
        <div className="bg-ui-card border border-ui-border rounded-lg p-4 text-sm text-text-muted">{players.length === 0 ? 'No player data for this season yet.' : 'No MPR ratings for this roster yet.'}</div>
      ) : (
        <div className="overflow-x-auto border border-ui-border rounded-lg bg-ui-card">
          <table className="w-full border-collapse">
            <thead className="bg-ui-surface">
              <tr className="border-b border-ui-border text-xs font-semibold uppercase tracking-wide text-text-muted">
                <th className="px-3 py-2 text-left">Player</th>
                <th className="px-3 py-2 text-right whitespace-nowrap">{boxMpr ? 'Box O-MPR' : 'O-MPR'}</th>
                <th className="px-3 py-2 text-right whitespace-nowrap">{boxMpr ? 'Box D-MPR' : 'D-MPR'}</th>
                <th className="px-3 py-2 text-right whitespace-nowrap">
                  {boxMpr ? 'Box MPR' : 'MPR'}
                  {boxMpr && <span title={BOX_MPR_NOTE} aria-label={BOX_MPR_NOTE} className="ml-0.5 text-[10px] font-normal normal-case cursor-help">†</span>}
                </th>
              </tr>
            </thead>
            <tbody>
              {top.map((p) => (
                <tr key={p.player_id} className="border-b border-ui-border last:border-b-0">
                  <th scope="row" className="px-3 py-2 text-left text-sm font-semibold">
                    {p.player_name}
                    {p.position && <span className="ml-1.5 text-[11px] font-normal text-text-muted">{p.position}</span>}
                  </th>
                  {cell(p, 'obpr')}
                  {cell(p, 'dbpr')}
                  {cell(p, 'bpr', true)}
                </tr>
              ))}
            </tbody>
          </table>
          <div className="px-3 py-2 border-t border-ui-border">
            <HeatLegend basis={heatBasisLabel(basis)} />
            {boxMpr && <p className="m-0 mt-1 text-xs text-text-muted" role="note">† {BOX_MPR_NOTE}</p>}
          </div>
        </div>
      )}
    </section>
  );
}

// ── Four Factors at a glance ─────────────────────────────────────────────────
function FourFactorsGlance({ team, statRanks, onSelectTab }: { team: TeamSeason; statRanks: TeamStatRanks; onSelectTab: (tab: TabId) => void }) {
  const ffi = team.four_factor_index_100;
  const TH = 'px-3 py-2 text-right text-xs font-semibold uppercase tracking-wide text-text-muted whitespace-nowrap';
  return (
    <section>
      <Heading action={<TabLink tab="team-stats" onSelectTab={onSelectTab}>Team Stats →</TabLink>}>Four Factors</Heading>
      <div className="flex items-baseline gap-3 flex-wrap mb-3">
        <span className="text-sm text-text-muted">Four Factor Index</span>
        <span className="text-3xl font-bold font-mono text-text-primary">{ffi != null ? ffi.toFixed(1) : '—'}</span>
        {ffi != null && statRanks.four_factor_index_100?.rank != null && (
          <span className="text-sm font-mono text-text-muted">#{statRanks.four_factor_index_100.rank}</span>
        )}
      </div>
      <div className="overflow-x-auto border border-ui-border rounded-lg bg-ui-card">
        <table className="w-full border-collapse">
          <thead className="bg-ui-surface">
            <tr className="border-b border-ui-border">
              <th className="px-3 py-2 text-left text-xs font-semibold uppercase tracking-wide text-text-muted">Factor</th>
              <th className={TH}>Offense</th>
              <th className={TH}>Defense</th>
              <th className={TH}>Margin</th>
            </tr>
          </thead>
          <tbody>
            {FOUR_FACTORS.map((f) => (
              <tr key={f.label} className="border-b border-ui-border last:border-b-0">
                <th scope="row" className="px-3 py-2 text-left text-sm font-semibold whitespace-nowrap">{f.label.replace('Rebounding', 'Reb')}</th>
                <StatCell team={team} ranks={statRanks} k={f.off} />
                <StatCell team={team} ranks={statRanks} k={f.def} />
                <StatCell team={team} ranks={statRanks} k={f.margin} fmt="margin" />
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-xs text-text-muted mt-2 mb-0">Adjusted for opponents and site, with D-I rank. Margins in percentage points.</p>
    </section>
  );
}

// ── Tab ──────────────────────────────────────────────────────────────────────
export default function OverviewTab({
  team, ranks, statRanks, checklist, cinderella, players, playersLoading, playersFailed, onSelectTab,
}: {
  team: TeamSeason;
  ranks: TeamRanks;
  statRanks: TeamStatRanks;
  checklist: TeamChecklist | null;
  cinderella: CinderellaIndexResult;
  players: NCAAPlayerSeasonStats[];
  playersLoading: boolean;
  playersFailed: boolean;
  onSelectTab: (tab: TabId) => void;
}) {
  const season = seasonYearFromDisplay(team.season);
  // The fetch result carries the team and season it answers, so a change of either shows "loading"
  // until the new answer lands, without resetting state inside the effect.
  const key = `${team.teamId}|${team.season}`;
  const [fetched, setFetched] = useState<{ key: string; log: OverviewGame[]; logFailed: boolean } | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      let log: OverviewGame[] = [];
      let logFailed = false;
      try {
        const response = await fetchTeamGameLog(team.teamId, season);
        if (!response.ok) throw new Error(response.statusText);
        log = ((await response.json()).game_log ?? []) as OverviewGame[];
      } catch (error) {
        console.error('Failed to fetch game log:', error);
        logFailed = true;
      }
      if (!cancelled) setFetched({ key, log, logFailed });
    })();
    return () => { cancelled = true; };
  }, [key, team.teamId, season]);

  const ready = fetched?.key === key;
  const schedule = useTeamSchedule(team.teamId, season).data;
  const upcoming = schedule?.games ?? [];

  return (
    <div className="space-y-8">
      <Snapshot team={team} ranks={ranks} schedule={schedule} />

      <div className="grid lg:grid-cols-2 gap-8">
        <TeamProfile team={team} statRanks={statRanks} />
        <RecentGames log={ready ? fetched.log : []} loading={!ready} failed={ready && fetched.logFailed} />
      </div>

      <div className="grid lg:grid-cols-2 gap-8">
        <TopPlayers players={players} loading={playersLoading} failed={playersFailed} season={season} onSelectTab={onSelectTab} />
        {upcoming.length > 0 && (
          <section className="min-w-0">
            <Heading action={<TabLink tab="schedule" onSelectTab={onSelectTab}>Full schedule →</TabLink>}>Upcoming</Heading>
            <UpcomingCard games={upcoming} />
          </section>
        )}
      </div>

      <FourFactorsGlance team={team} statRanks={statRanks} onSelectTab={onSelectTab} />

      {checklist && <CrystalBallCompact checklist={checklist} />}

      {/* Cinderella Index: only for seeds 9+ after the bracket is set */}
      {team.tournament_seed != null && team.tournament_seed >= 9 && <CinderellaCard team={team} cin={cinderella} />}
    </div>
  );
}
