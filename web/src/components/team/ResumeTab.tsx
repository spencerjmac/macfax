'use client';

import { useState, useEffect, useMemo } from 'react';
import { TeamSeason } from '@macfax/core/types';
import { TeamRanks } from '@macfax/core/lib/rankings';
import { fetchTeamGameLog } from '@/lib/api';
import { MetricTooltip } from '../glossary/MetricTooltip';
import { formatGameDate } from '@/lib/dates';
import { seasonYearFromDisplay } from './format';

// Resume Tab
export default function ResumeTab({ team, ranks }: { team: TeamSeason; ranks: TeamRanks }) {
  const [gameLog, setGameLog] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function fetchGameLog() {
      try {
        const response = await fetchTeamGameLog(team.teamId, seasonYearFromDisplay(team.season));
        if (response.ok) {
          const data = await response.json();
          setGameLog(data.game_log || []);
        }
      } catch (error) {
        console.error('Failed to fetch game log:', error);
      } finally {
        setLoading(false);
      }
    }
    fetchGameLog();
  }, [team.teamId, team.season]);

  // Compute quadrant records
  const quadrantRecords = useMemo(() => {
    const records: Record<string, { w: number; l: number }> = {
      Q1: { w: 0, l: 0 },
      Q2: { w: 0, l: 0 },
      Q3: { w: 0, l: 0 },
      Q4: { w: 0, l: 0 },
    };
    
    gameLog.forEach(game => {
      if (game.quadrant && game.result) {
        const quad = game.quadrant;
        if (game.result === 'W') {
          records[quad].w++;
        } else {
          records[quad].l++;
        }
      }
    });
    
    return records;
  }, [gameLog]);

  // Best wins: Wins sorted by opponent rank (lower = better), then by game_value
  const bestWins = useMemo(() => {
    return gameLog
      .filter(g => g.result === 'W' && g.opponent_rank != null)
      .sort((a, b) => {
        // Primary: opponent rank (lower is better)
        if (a.opponent_rank !== b.opponent_rank) {
          return a.opponent_rank - b.opponent_rank;
        }
        // Secondary: location priority (A > N > H)
        const locOrder: Record<string, number> = { A: 0, N: 1, H: 2 };
        if (locOrder[a.home_away] !== locOrder[b.home_away]) {
          return locOrder[a.home_away] - locOrder[b.home_away];
        }
        // Tertiary: game value (higher is better)
        return (b.game_value || 0) - (a.game_value || 0);
      })
      .slice(0, 5);
  }, [gameLog]);

  // Worst losses: Losses sorted by opponent rank (higher = worse), then by game_value
  const worstLosses = useMemo(() => {
    return gameLog
      .filter(g => g.result === 'L' && g.opponent_rank != null)
      .sort((a, b) => {
        // Primary: opponent rank (higher is worse for losses)
        if (a.opponent_rank !== b.opponent_rank) {
          return b.opponent_rank - a.opponent_rank;
        }
        // Secondary: location priority (H > N > A for losses)
        const locOrder: Record<string, number> = { H: 0, N: 1, A: 2 };
        if (locOrder[a.home_away] !== locOrder[b.home_away]) {
          return locOrder[a.home_away] - locOrder[b.home_away];
        }
        // Tertiary: game value (lower/more negative is worse)
        return (a.game_value || 0) - (b.game_value || 0);
      })
      .slice(0, 5);
  }, [gameLog]);

  return (
    <div className="space-y-8">
      <h2 className="text-2xl font-bold mb-4">Team Resume</h2>
      
      <div className="grid md:grid-cols-2 gap-6">
        {/* WAB */}
        <div className="p-6 bg-ui-surface border border-ui-border rounded-lg">
          <div className="flex items-start justify-between gap-2 mb-2">
            <div className="text-text-muted text-sm"><MetricTooltip termId="wab">Wins Above Bubble</MetricTooltip></div>
            {team.wab !== null && ranks.wab && (
              <div className="text-xs font-mono px-2 py-0.5 rounded bg-brand/20 text-brand font-semibold">
                #{ranks.wab}
              </div>
            )}
          </div>
          <div className="text-4xl font-bold font-mono text-brand">
            {team.wab !== null ? (
              <>{team.wab > 0 ? '+' : ''}{team.wab.toFixed(2)}</>
            ) : (
              <span className="text-text-muted">N/A</span>
            )}
          </div>
          <p className="text-text-muted text-sm mt-2">
            Wins above what a bubble team would expect against the same schedule
          </p>
        </div>
        
        {/* NET Ranking */}
        <div className="p-6 bg-ui-surface border border-ui-border rounded-lg">
          <div className="flex items-start justify-between gap-2 mb-2">
            <div className="text-text-muted text-sm">NET Ranking</div>
            {team.net_rank && (
              <div className="text-xs font-mono px-2 py-0.5 rounded bg-brand/20 text-brand font-semibold">
                #{team.net_rank}
              </div>
            )}
          </div>
          <div className="text-4xl font-bold font-mono text-brand">
            {team.net_rank ? (
              `#${team.net_rank}`
            ) : (
              <span className="text-text-muted">N/A</span>
            )}
          </div>
          <p className="text-text-muted text-sm mt-2">
            NCAA Evaluation Tool ranking
          </p>
        </div>
        
        {/* SOR */}
        <div className="p-6 bg-ui-surface border border-ui-border rounded-lg">
          <div className="flex items-start justify-between gap-2 mb-2">
            <div className="text-text-muted text-sm"><MetricTooltip termId="sor">Strength of Record</MetricTooltip></div>
            {team.sor_rank && (
              <div className="text-xs font-mono px-2 py-0.5 rounded bg-brand/20 text-brand font-semibold">
                #{team.sor_rank}
              </div>
            )}
          </div>
          <div className="text-4xl font-bold font-mono text-brand">
            {team.sor_rank ? (
              `#${team.sor_rank}`
            ) : (
              <span className="text-text-muted">N/A</span>
            )}
          </div>
          <p className="text-text-muted text-sm mt-2">
            Probability a reference team achieves this record against the same schedule
          </p>
        </div>
        
        {/* SOS - Strength of Schedule */}
        <div className="p-6 bg-ui-surface border border-ui-border rounded-lg">
          <div className="flex items-start justify-between gap-2 mb-2">
            <div className="text-text-muted text-sm"><MetricTooltip termId="sos">Strength of Schedule</MetricTooltip></div>
            {team.sos_rank && (
              <div className="text-xs font-mono px-2 py-0.5 rounded bg-brand/20 text-brand font-semibold">
                #{team.sos_rank}
              </div>
            )}
          </div>
          <div className="text-4xl font-bold font-mono text-brand">
            {team.sos_win_pct !== null ? (
              `${(team.sos_win_pct * 100).toFixed(1)}%`
            ) : (
              <span className="text-text-muted">N/A</span>
            )}
          </div>
          <p className="text-text-muted text-sm mt-2">
            Expected win% for an average D1 team vs this schedule (lower = harder)
          </p>
        </div>
      </div>

      {/* Quadrant Records */}
      <div>
        <h3 className="text-xl font-bold mb-4">Quadrant Records</h3>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          {(['Q1', 'Q2', 'Q3', 'Q4'] as const).map(quad => {
            const record = quadrantRecords[quad];
            const total = record.w + record.l;
            const hasGames = total > 0;
            
            return (
              <div key={quad} className="p-4 bg-ui-surface border border-ui-border rounded-lg text-center">
                <div className="text-text-muted text-sm mb-1">{quad}</div>
                <div className={`text-2xl font-bold font-mono ${hasGames ? 'text-brand' : 'text-text-muted'}`}>
                  {hasGames ? `${record.w}-${record.l}` : '-'}
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Best Wins */}
      <div>
        <h3 className="text-xl font-bold mb-4">Best Wins</h3>
        {bestWins.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead>
                <tr className="border-b border-ui-border">
                  <th className="text-left py-2 px-3 text-sm font-semibold text-text-muted">Date</th>
                  <th className="text-left py-2 px-3 text-sm font-semibold text-text-muted">Opponent</th>
                  <th className="text-center py-2 px-3 text-sm font-semibold text-text-muted">Rank</th>
                  <th className="text-center py-2 px-3 text-sm font-semibold text-text-muted">Loc</th>
                  <th className="text-center py-2 px-3 text-sm font-semibold text-text-muted">Quad</th>
                  <th className="text-center py-2 px-3 text-sm font-semibold text-text-muted">Game Value</th>
                </tr>
              </thead>
              <tbody>
                {bestWins.map((game, idx) => {
                  const isQ1orQ2 = game.quadrant === 'Q1' || game.quadrant === 'Q2';
                  return (
                    <tr key={idx} className="border-b border-ui-border hover:bg-ui-surface/50">
                      <td className="py-2 px-3 text-sm">{formatGameDate(game.game_date)}</td>
                      <td className="py-2 px-3 text-sm font-semibold">{game.opponent_name}</td>
                      <td className="py-2 px-3 text-sm text-center font-mono">#{game.opponent_rank}</td>
                      <td className="py-2 px-3 text-sm text-center font-mono">{game.home_away}</td>
                      <td className="py-2 px-3 text-center">
                        <span className={`inline-block px-2 py-0.5 rounded text-xs font-semibold ${
                          isQ1orQ2 ? 'bg-green-500/20 text-green-400' : 'bg-ui-border text-text-muted'
                        }`}>
                          {game.quadrant}
                        </span>
                      </td>
                      <td className="py-2 px-3 text-sm text-center font-mono">
                        {game.game_value !== null && game.game_value !== undefined ? 
                          (game.game_value > 0 ? '+' : '') + game.game_value.toFixed(3) : 
                          'N/A'
                        }
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="p-6 bg-ui-surface border border-ui-border rounded-lg text-center text-text-muted">
            {loading ? 'Loading...' : 'No wins recorded'}
          </div>
        )}
      </div>

      {/* Worst Losses */}
      <div>
        <h3 className="text-xl font-bold mb-4">Worst Losses</h3>
        {worstLosses.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead>
                <tr className="border-b border-ui-border">
                  <th className="text-left py-2 px-3 text-sm font-semibold text-text-muted">Date</th>
                  <th className="text-left py-2 px-3 text-sm font-semibold text-text-muted">Opponent</th>
                  <th className="text-center py-2 px-3 text-sm font-semibold text-text-muted">Rank</th>
                  <th className="text-center py-2 px-3 text-sm font-semibold text-text-muted">Loc</th>
                  <th className="text-center py-2 px-3 text-sm font-semibold text-text-muted">Quad</th>
                  <th className="text-center py-2 px-3 text-sm font-semibold text-text-muted">Game Value</th>
                </tr>
              </thead>
              <tbody>
                {worstLosses.map((game, idx) => {
                  const isQ3orQ4 = game.quadrant === 'Q3' || game.quadrant === 'Q4';
                  return (
                    <tr key={idx} className="border-b border-ui-border hover:bg-ui-surface/50">
                      <td className="py-2 px-3 text-sm">{formatGameDate(game.game_date)}</td>
                      <td className="py-2 px-3 text-sm font-semibold">{game.opponent_name}</td>
                      <td className="py-2 px-3 text-sm text-center font-mono">#{game.opponent_rank}</td>
                      <td className="py-2 px-3 text-sm text-center font-mono">{game.home_away}</td>
                      <td className="py-2 px-3 text-center">
                        <span className={`inline-block px-2 py-0.5 rounded text-xs font-semibold ${
                          isQ3orQ4 ? 'bg-red-500/20 text-red-400' : 'bg-ui-border text-text-muted'
                        }`}>
                          {game.quadrant}
                        </span>
                      </td>
                      <td className="py-2 px-3 text-sm text-center font-mono">
                        {game.game_value !== null && game.game_value !== undefined ? 
                          (game.game_value > 0 ? '+' : '') + game.game_value.toFixed(3) : 
                          'N/A'
                        }
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="p-6 bg-ui-surface border border-ui-border rounded-lg text-center text-text-muted">
            {loading ? 'Loading...' : 'No losses recorded'}
          </div>
        )}
      </div>

      {!team.wab && !team.sos_adjEM && !team.sor_rank && !team.net_rank && (
        <div className="p-6 bg-ui-surface border border-ui-border rounded-lg text-center text-text-muted">
          Resume metrics not available for this team.
        </div>
      )}
    </div>
  );
}
