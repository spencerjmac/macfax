'use client';

import { useEffect, useMemo, useState, type ReactNode } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import clsx from 'clsx';
import { TeamSeason } from '@macfax/core/types';
import { TeamRanks } from '@macfax/core/lib/rankings';
import { fetchTeamGameLog } from '@/lib/api';
import { formatGameDate } from '@/lib/dates';
import { MetricTooltip } from '../glossary/MetricTooltip';
import { seasonYearFromDisplay } from './format';
import { gameHref } from './schedule';
import {
  FOOTNOTE, QUADS, SITES, buildSheet, netReference, recordText, scoreText, valueText, type ResumeGame,
} from './resume';

const SITE_WORD: Record<string, string> = { H: 'Home', A: 'Away', N: 'Neutral' };

function RankPill({ rank }: { rank: number | null | undefined }) {
  if (rank == null) return null;
  return <span className="text-xs font-mono px-2 py-0.5 rounded bg-brand/20 text-brand font-semibold">#{rank}</span>;
}

/** Top-row tile: a label, the number, and the rank when the number is not itself the rank. */
function Tile({ label, value, rank, note }: { label: ReactNode; value: ReactNode; rank?: number | null; note: string }) {
  return (
    <div className="p-4 sm:p-5 bg-ui-surface border border-ui-border rounded-lg min-w-0">
      <div className="flex items-start justify-between gap-2 mb-1">
        <div className="text-text-muted text-sm">{label}</div>
        <RankPill rank={rank} />
      </div>
      <div className="text-3xl font-bold font-mono text-brand">{value}</div>
      <p className="text-text-muted text-xs mt-2 mb-0">{note}</p>
    </div>
  );
}

const NA = <span className="text-text-muted">N/A</span>;

function GameRow({ g }: { g: ResumeGame }) {
  const href = gameHref(g);
  const body = (
    <>
      <span className={clsx('w-4 shrink-0 font-bold font-mono', g.result === 'W' ? 'text-green-600' : 'text-red-500')}>{g.result}</span>
      <span className="min-w-0 flex-1 truncate">
        {g.opponent_rank != null && <span className="mr-1 font-mono text-[11px] text-text-muted">#{g.opponent_rank}</span>}
        <span className="font-semibold">{g.opponent_name}</span>
      </span>
      <span className="shrink-0 font-mono text-xs text-text-muted">{g.home_away} {scoreText(g)}</span>
    </>
  );
  const cls = 'flex items-baseline gap-2 px-3 py-1.5 text-sm';
  return href ? (
    <Link href={href} className={clsx(cls, 'hover:bg-ui-surface')} title={`${formatGameDate(g.game_date)} · ${SITE_WORD[g.home_away] ?? ''}`}>
      {body}
    </Link>
  ) : (
    <div className={cls}>{body}</div>
  );
}

function ValueTable({ title, empty, games, tone }: { title: string; empty: string; games: ResumeGame[]; tone: 'win' | 'loss' }) {
  const router = useRouter();
  return (
    <section className="min-w-0">
      <h3 className="text-xl font-bold mb-3">{title}</h3>
      {games.length === 0 ? (
        <div className="p-6 bg-ui-surface border border-ui-border rounded-lg text-center text-text-muted">{empty}</div>
      ) : (
        <div className="overflow-x-auto border border-ui-border rounded-lg">
          <table className="w-full border-collapse">
            <thead className="bg-ui-surface">
              <tr className="border-b border-ui-border text-xs font-semibold uppercase tracking-wide text-text-muted">
                <th className="px-3 py-2 text-left whitespace-nowrap">Date</th>
                <th className="px-3 py-2 text-left whitespace-nowrap">Opponent</th>
                <th className="px-3 py-2 text-left whitespace-nowrap">Site</th>
                <th className="px-3 py-2 text-left whitespace-nowrap">Score</th>
                <th className="px-3 py-2 text-center whitespace-nowrap">Quad</th>
                <th className="px-3 py-2 text-right whitespace-nowrap">Value</th>
              </tr>
            </thead>
            <tbody>
              {games.map((g) => {
                const href = gameHref(g);
                return (
                  <tr
                    key={`${g.game_id}-${g.game_date}`}
                    className={clsx('border-b border-ui-border last:border-b-0 hover:bg-ui-surface', href && 'cursor-pointer')}
                    onClick={(e) => { if (href && !(e.target as HTMLElement).closest('a')) router.push(href); }}
                  >
                    <td className="px-3 py-2 text-sm text-text-muted whitespace-nowrap">
                      {href ? <Link href={href} className="hover:text-brand">{formatGameDate(g.game_date)}</Link> : formatGameDate(g.game_date)}
                    </td>
                    <td className="px-3 py-2 text-sm font-semibold whitespace-nowrap">
                      {g.opponent_rank != null && <span className="mr-1.5 font-mono text-[11px] font-normal text-text-muted">#{g.opponent_rank}</span>}
                      {g.opponent_name}
                    </td>
                    <td className="px-3 py-2 text-sm whitespace-nowrap">{SITE_WORD[g.home_away] ?? g.home_away}</td>
                    <td className="px-3 py-2 text-sm font-mono whitespace-nowrap">
                      <span className={clsx('font-bold', tone === 'win' ? 'text-green-600' : 'text-red-500')}>{g.result}</span> {scoreText(g)}
                    </td>
                    <td className="px-3 py-2 text-center text-xs font-semibold text-text-muted">{g.quadrant}</td>
                    <td className="px-3 py-2 text-sm text-right font-mono whitespace-nowrap">{valueText(g.game_value)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

export default function ResumeTab({ team, ranks }: { team: TeamSeason; ranks: TeamRanks }) {
  // The fetch result carries the team and season it answers, so a change of either shows "loading"
  // until the new answer lands, without resetting state inside the effect.
  const key = `${team.teamId}|${team.season}`;
  const [fetched, setFetched] = useState<{ key: string; games: ResumeGame[]; failed: boolean } | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const response = await fetchTeamGameLog(team.teamId, seasonYearFromDisplay(team.season));
        if (!response.ok) throw new Error(response.statusText);
        const data = await response.json();
        if (!cancelled) setFetched({ key, games: data.game_log || [], failed: false });
      } catch (error) {
        console.error('Failed to fetch game log:', error);
        if (!cancelled) setFetched({ key, games: [], failed: true });
      }
    })();
    return () => { cancelled = true; };
  }, [key, team.teamId, team.season]);

  const loading = fetched?.key !== key;
  const failed = !loading && fetched.failed;

  const sheet = useMemo(() => buildSheet(fetched?.key === key ? fetched.games : []), [fetched, key]);
  const net = netReference(team.net_rank);
  const hasMetrics = team.wab != null || team.sor_rank != null || team.sos_rank != null || team.nc_sos_rank != null;

  return (
    <div className="space-y-8">
      <h2 className="text-2xl font-bold m-0">{team.season} Résumé</h2>

      {/* WAB, SOR, SOS, NC SOS: rank on each */}
      <div>
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          <Tile
            label={<MetricTooltip termId="wab">WAB</MetricTooltip>}
            value={team.wab != null ? `${team.wab > 0 ? '+' : ''}${team.wab.toFixed(2)}` : NA}
            rank={team.wab != null ? ranks.wab : null}
            note="Wins above a bubble team against this schedule"
          />
          <Tile
            label={<MetricTooltip termId="sor">SOR</MetricTooltip>}
            value={team.sor_rank != null ? `#${team.sor_rank}` : NA}
            note="How hard this record is to match against this schedule"
          />
          <Tile
            label={<MetricTooltip termId="sos">SOS</MetricTooltip>}
            value={team.sos_win_pct != null ? `${(team.sos_win_pct * 100).toFixed(1)}%` : NA}
            rank={team.sos_win_pct != null ? team.sos_rank : null}
            note="An average D-I team's expected win% here (lower = harder)"
          />
          <Tile
            label="NC SOS"
            value={team.nc_sos_rank != null ? `#${team.nc_sos_rank}` : NA}
            note="Strength of the non-conference schedule"
          />
        </div>
        {net != null && (
          <p className="text-sm text-text-muted mt-3 mb-0">
            For reference, the NCAA&rsquo;s NET: <span className="font-mono font-semibold text-text-primary">#{net}</span>
          </p>
        )}
      </div>

      {!hasMetrics && (
        <div className="p-6 bg-ui-surface border border-ui-border rounded-lg text-center text-text-muted">
          Résumé metrics not available for this team.
        </div>
      )}

      {loading ? (
        <div className="p-12 text-center text-text-muted">Loading games...</div>
      ) : failed ? (
        <div className="p-6 bg-ui-surface border border-ui-border rounded-lg text-center text-red-500">Could not load the games.</div>
      ) : (
        <>
          {/* Team sheet */}
          <section>
            <h3 className="text-xl font-bold mb-3">Team Sheet</h3>
            <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3">
              {QUADS.map((q) => (
                <div key={q} className="min-w-0 border border-ui-border rounded-lg overflow-hidden bg-ui-card">
                  <div className="px-3 py-2 bg-ui-surface border-b border-ui-border font-bold">
                    {q} <span className="text-text-muted">·</span>{' '}
                    <span className="font-mono">{recordText(sheet.quads[q].record)}</span>
                  </div>
                  {sheet.quads[q].games.length === 0 ? (
                    <div className="px-3 py-3 text-sm text-text-muted">No games</div>
                  ) : (
                    <div className="divide-y divide-ui-border">
                      {sheet.quads[q].games.map((g) => <GameRow key={`${g.game_id}-${g.game_date}`} g={g} />)}
                    </div>
                  )}
                </div>
              ))}
            </div>
            {sheet.unplaced.length > 0 && (
              <p className="text-xs text-text-muted mt-3 mb-0">
                Not in a quad (opponent not ranked among D-I teams that season):{' '}
                {sheet.unplaced.map((g, i) => (
                  <span key={`${g.game_id}-${g.game_date}`}>
                    {i > 0 && '; '}
                    {formatGameDate(g.game_date)} {g.result} {g.home_away === 'A' ? 'at ' : g.home_away === 'N' ? 'vs ' : ''}{g.opponent_name}
                  </span>
                ))}
              </p>
            )}
            <p className="text-xs text-text-muted mt-3 mb-0">{FOOTNOTE}</p>
          </section>

          {/* Record splits */}
          <section>
            <h3 className="text-xl font-bold mb-3">Record Splits</h3>
            <div className="grid grid-cols-3 gap-3 max-w-xl">
              {SITES.map((s) => (
                <div key={s.id} className="p-3 sm:p-4 bg-ui-surface border border-ui-border rounded-lg text-center">
                  <div className="text-text-muted text-sm mb-1">{s.label}</div>
                  <div className="text-xl sm:text-2xl font-bold font-mono text-brand">{recordText(sheet.splits[s.id])}</div>
                </div>
              ))}
            </div>
          </section>

          <div className="grid xl:grid-cols-2 gap-8">
            <ValueTable title="Best Wins" tone="win" games={sheet.bestWins} empty="No wins recorded" />
            <ValueTable title="Worst Losses" tone="loss" games={sheet.worstLosses} empty="No losses recorded" />
          </div>
        </>
      )}
    </div>
  );
}
