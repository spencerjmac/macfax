'use client';

import { useState, useEffect } from 'react';
import Link from 'next/link';
import clsx from 'clsx';
import { TeamSeason } from '@macfax/core/types';
import { fetchTeamGameLog } from '@/lib/api';
import { formatGameDate } from '@/lib/dates';
import { formatPercent, seasonYearFromDisplay } from './format';

// Game Log Tab
export default function GameLogTab({ team }: { team: TeamSeason }) {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [gameLog, setGameLog] = useState<any[]>([]);

  useEffect(() => {
    const fetchGameLog = async () => {
      try {
        setLoading(true);
        setError(null);

        const response = await fetchTeamGameLog(team.teamId, seasonYearFromDisplay(team.season));
        
        if (!response.ok) {
          throw new Error(`Failed to fetch game log: ${response.statusText}`);
        }
        
        const data = await response.json();
        setGameLog(data.game_log || []);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Failed to load game log');
        console.error('Error fetching game log:', err);
      } finally {
        setLoading(false);
      }
    };

    fetchGameLog();
  }, [team.teamId, team.season]);

  if (loading) {
    return (
      <div className="p-12 text-center text-text-muted">
        Loading game log...
      </div>
    );
  }

  if (error) {
    return (
      <div className="p-6 bg-ui-surface border border-ui-border rounded-lg text-center">
        <p className="text-red-500 mb-2">Error loading game log</p>
        <p className="text-text-muted text-sm">{error}</p>
      </div>
    );
  }

  if (gameLog.length === 0) {
    return (
      <div className="p-6 bg-ui-surface border border-ui-border rounded-lg text-center text-text-muted">
        No games found for this team.
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <h2 className="text-2xl font-bold mb-4">{team.season} Game Log</h2>
      
      <div className="overflow-x-auto">
        <table className="w-full border border-ui-border rounded-lg">
          <thead className="bg-ui-surface-dark">
            <tr>
              <th className="px-4 py-3 text-left text-sm font-semibold">Date</th>
              <th className="px-4 py-3 text-left text-sm font-semibold">Opponent</th>
              <th className="px-4 py-3 text-center text-sm font-semibold">Location</th>
              <th className="px-4 py-3 text-center text-sm font-semibold">Result</th>
              <th className="px-4 py-3 text-right text-sm font-semibold">Score</th>
              <th className="px-4 py-3 text-right text-sm font-semibold">ORtg</th>
              <th className="px-4 py-3 text-right text-sm font-semibold">DRtg</th>
              <th className="px-4 py-3 text-right text-sm font-semibold">eFG%</th>
              <th className="px-4 py-3 text-right text-sm font-semibold">TOV%</th>
              <th className="px-4 py-3 text-right text-sm font-semibold">ORB%</th>
              <th className="px-4 py-3 text-right text-sm font-semibold">FTR</th>
            </tr>
          </thead>
          <tbody>
            {gameLog.map((game, index) => {
              const isNonD1 = game.opponent_is_d1 === false;
              const oppPts = game.margin != null ? game.pts - game.margin : null;
              const scoreStr = oppPts != null ? `${game.pts}-${oppPts}` : `${game.pts}`;
              return (
              <tr
                key={game.id || index}
                className={clsx(
                  'border-t border-ui-border transition-colors',
                  isNonD1 ? 'bg-ui-surface/50' : 'hover:bg-ui-surface-dark/50',
                  game.game_id && 'cursor-pointer'
                )}
              >
                <td className="px-4 py-3 text-sm">
                  {game.game_id ? (
                    <Link
                      href={`/ncaa/games/${game.game_id}`}
                      className="hover:text-brand transition-colors"
                    >
                      {formatGameDate(game.game_date)}
                    </Link>
                  ) : (
                    formatGameDate(game.game_date)
                  )}
                </td>
                <td className="px-4 py-3 text-sm font-medium">
                  {game.opponent_name}
                  {isNonD1 && (
                    <span className="ml-2 text-xs text-amber-500/90 font-normal">
                      (Non-D1)
                    </span>
                  )}
                </td>
                <td className="px-4 py-3 text-center text-sm">
                  <span
                    className={clsx(
                      'px-2 py-1 rounded text-xs font-medium',
                      game.home_away === 'H' && 'bg-green-500/20 text-green-400',
                      game.home_away === 'A' && 'bg-red-500/20 text-red-400',
                      game.home_away === 'N' && 'bg-blue-500/20 text-blue-400'
                    )}
                  >
                    {game.home_away === 'H' ? 'Home' : game.home_away === 'A' ? 'Away' : 'Neutral'}
                  </span>
                </td>
                <td className="px-4 py-3 text-center text-sm">
                  <span
                    className={clsx(
                      'font-bold',
                      game.result === 'W' ? 'text-green-400' : 'text-red-400'
                    )}
                  >
                    {game.result}
                  </span>
                </td>
                <td className="px-4 py-3 text-right text-sm font-mono">
                  {scoreStr}
                </td>
                {isNonD1 ? (
                  <td colSpan={6} className="px-4 py-3 text-sm text-text-muted italic">
                    Non-D1 opponent — advanced stats not computed
                  </td>
                ) : (
                  <>
                    <td className="px-4 py-3 text-right text-sm font-mono">
                      {game.ortg?.toFixed(1) ?? '—'}
                    </td>
                    <td className="px-4 py-3 text-right text-sm font-mono">
                      {game.drtg?.toFixed(1) ?? '—'}
                    </td>
                    <td className="px-4 py-3 text-right text-sm font-mono">
                      {game.efg_pct != null ? formatPercent(game.efg_pct) : '—'}
                    </td>
                    <td className="px-4 py-3 text-right text-sm font-mono">
                      {game.tov_pct != null ? formatPercent(game.tov_pct) : '—'}
                    </td>
                    <td className="px-4 py-3 text-right text-sm font-mono">
                      {game.orb_pct != null ? formatPercent(game.orb_pct) : '—'}
                    </td>
                    <td className="px-4 py-3 text-right text-sm font-mono">
                      {game.ftr != null ? formatPercent(game.ftr) : '—'}
                    </td>
                  </>
                )}
              </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      
      <div className="text-sm text-text-muted mt-4">
        Total Games: {gameLog.length}
      </div>
    </div>
  );
}
