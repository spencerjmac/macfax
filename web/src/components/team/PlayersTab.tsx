import { NCAAPlayerSeasonStats } from '@macfax/core/types';

// Players Tab
export default function PlayersTab({
  players,
  loading,
  seasonDisplay,
}: {
  players: NCAAPlayerSeasonStats[];
  loading: boolean;
  seasonDisplay?: string;
}) {
  if (loading) {
    return <div className="text-text-muted py-8 text-center">Loading roster...</div>;
  }

  if (players.length === 0) {
    return (
      <div className="text-center py-12 text-text-muted">
        No player data for {seasonDisplay || 'this season'} yet.
      </div>
    );
  }

  function fmtPct(v: number | null | undefined): string {
    if (v == null) return '—';
    return `${(v * 100).toFixed(1)}%`;
  }

  function fmtStat(v: number | null | undefined, digits = 1): string {
    if (v == null) return '—';
    return v.toFixed(digits);
  }

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="text-text-muted border-b border-ui-border">
            <th className="text-left px-3 py-2 font-medium">Player</th>
            <th className="text-center px-3 py-2 font-medium w-8">Pos</th>
            <th className="text-right px-3 py-2 font-medium">GP</th>
            <th className="text-right px-3 py-2 font-medium">MPG</th>
            <th className="text-right px-3 py-2 font-medium text-brand">PTS</th>
            <th className="text-right px-3 py-2 font-medium">REB</th>
            <th className="text-right px-3 py-2 font-medium">AST</th>
            <th className="text-right px-3 py-2 font-medium">STL</th>
            <th className="text-right px-3 py-2 font-medium">BLK</th>
            <th className="text-right px-3 py-2 font-medium">TOV</th>
            <th className="text-right px-3 py-2 font-medium">FG%</th>
            <th className="text-right px-3 py-2 font-medium">3P%</th>
            <th className="text-right px-3 py-2 font-medium">FT%</th>
          </tr>
        </thead>
        <tbody>
          {players.map((p) => (
            <tr
              key={p.player_id}
              className="border-b border-ui-border/50 hover:bg-ui-surface/50 transition-colors"
            >
              <td className="px-3 py-2">
                <div className="flex items-center gap-2">
                  {p.jersey && (
                    <span className="text-xs text-text-muted w-5 text-right shrink-0">
                      #{p.jersey}
                    </span>
                  )}
                  <span className="font-medium text-text-primary">{p.player_name}</span>
                </div>
              </td>
              <td className="px-3 py-2 text-center text-text-muted">{p.position || '—'}</td>
              <td className="px-3 py-2 text-right font-mono">{p.gp}</td>
              <td className="px-3 py-2 text-right font-mono">{fmtStat(p.mpg)}</td>
              <td className="px-3 py-2 text-right font-mono font-semibold text-brand">{fmtStat(p.pts)}</td>
              <td className="px-3 py-2 text-right font-mono">{fmtStat(p.reb)}</td>
              <td className="px-3 py-2 text-right font-mono">{fmtStat(p.ast)}</td>
              <td className="px-3 py-2 text-right font-mono">{fmtStat(p.stl)}</td>
              <td className="px-3 py-2 text-right font-mono">{fmtStat(p.blk)}</td>
              <td className="px-3 py-2 text-right font-mono">{fmtStat(p.tov)}</td>
              <td className="px-3 py-2 text-right font-mono">{fmtPct(p.fg_pct)}</td>
              <td className="px-3 py-2 text-right font-mono">{fmtPct(p.fg3_pct)}</td>
              <td className="px-3 py-2 text-right font-mono">{fmtPct(p.ft_pct)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
