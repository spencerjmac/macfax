import type { ReactNode } from 'react';
import { formatDateOnly, formatGameDate } from '@/lib/dates';
import QuadBadge from './QuadBadge';
import { projectedScoreText } from './projectedScore';
import { NEXT_GAMES, UPCOMING_SITE, sitePrefix, tipText, winPctText, type UpcomingGame } from './upcoming';

function Figure({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="min-w-0">
      <div className="text-xs text-text-muted mb-0.5">{label}</div>
      <div className="text-xl font-bold font-mono text-text-primary whitespace-nowrap">{children}</div>
    </div>
  );
}

function Rank({ rank }: { rank: number | null }) {
  return rank != null ? <span className="font-mono font-normal text-text-muted mr-1">#{rank}</span> : null;
}

/** The next game in full, then the next few as compact rows. Render only when there are upcoming games. */
export default function UpcomingCard({ games }: { games: UpcomingGame[] }) {
  const [next, ...rest] = games;
  return (
    <div className="bg-ui-card border border-ui-border rounded-lg p-4">
      <div className="text-xs text-text-muted">
        {formatDateOnly(next.date, { weekday: 'short', month: 'short', day: 'numeric' })}
        {' · '}{tipText(next.tip_time_utc)}{' · '}{UPCOMING_SITE[next.site]}
      </div>
      <div className="text-lg font-semibold mt-0.5">
        <span className="text-text-muted font-normal">{sitePrefix(next.site)}</span>
        <Rank rank={next.opponent.rank} />
        {next.opponent.name}
        {!next.opponent.is_d1 && <span className="ml-1.5 text-[11px] font-normal text-amber-600">Non-D1</span>}
      </div>
      <div className="grid grid-cols-3 gap-3 mt-3">
        <Figure label="Win %">{winPctText(next.win_prob)}</Figure>
        <Figure label="Projected score">{projectedScoreText(next)}</Figure>
        <Figure label="Quad"><QuadBadge quad={next.quadrant} /></Figure>
      </div>
      {rest.length > 0 && (
        <ul className="list-none p-0 mt-4 mb-0 border-t border-ui-border">
          {rest.slice(0, NEXT_GAMES).map((g) => (
            <li key={g.game_id} className="flex items-center gap-2 py-1.5 border-b border-ui-border last:border-b-0 text-xs">
              <span className="w-12 shrink-0 text-text-muted">{formatGameDate(g.date)}</span>
              <span className="min-w-0 flex-1 truncate" title={`${sitePrefix(g.site)}${g.opponent.name}`}>
                <span className="text-text-muted">{sitePrefix(g.site)}</span>
                <Rank rank={g.opponent.rank} />
                <span className="font-semibold">{g.opponent.name}</span>
                {g.site === 'neutral' && <span className="text-text-muted"> (N)</span>}
              </span>
              <span className="w-8 shrink-0 text-center"><QuadBadge quad={g.quadrant} /></span>
              <span className="w-10 shrink-0 text-right font-mono">{winPctText(g.win_prob)}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
