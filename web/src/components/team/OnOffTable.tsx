'use client';

import { useEffect, useMemo, useState } from 'react';
import clsx from 'clsx';
import type { TeamOnOffResponse, TeamOnOffRow } from '@macfax/core/types';
import { computeRanks, heatStyleFromPercentile } from '@macfax/core/lib/rankingUtils';
import { api } from '@/lib/api';
import { onOffCells, sortOnOffRows, type OnOffSortKey } from '@/lib/onOff';

const FOOTNOTE = "Team per 100 possessions with the player on vs. off the floor; includes teammates' and opponents' effects.";

const COLUMNS: Array<{ key: OnOffSortKey; label: string; width: string }> = [
  { key: 'player_name', label: 'Player', width: 'w-auto' },
  { key: 'minutes', label: 'Min', width: 'w-[44px] sm:w-[90px]' },
  { key: 'on_poss', label: 'On Poss', width: 'w-[50px] sm:w-[110px]' },
  { key: 'on_net', label: 'On Net', width: 'w-[52px] sm:w-[110px]' },
  { key: 'off_net', label: 'Off Net', width: 'w-[52px] sm:w-[110px]' },
  { key: 'on_off_net', label: 'On/Off', width: 'w-[58px] sm:w-[110px]' },
];

/** The team Players tab's On/Off view (2024-25 on): one row per player who was on the floor. */
export default function OnOffTable({ teamSlug, season }: { teamSlug: string; season: number }) {
  const [result, setResult] = useState<{ key: string; data: TeamOnOffResponse | null } | null>(null);
  const [sort, setSort] = useState<{ key: OnOffSortKey; desc: boolean }>({ key: 'minutes', desc: true });
  const key = `${teamSlug}:${season}`;

  useEffect(() => {
    let live = true;
    api.getTeamOnOff(teamSlug, season)
      .then((data) => { if (live) setResult({ key, data }); })
      .catch(() => { if (live) setResult({ key, data: null }); });
    return () => { live = false; };
  }, [teamSlug, season, key]);

  const rows: TeamOnOffRow[] = useMemo(
    () => sortOnOffRows(result?.data?.rows ?? [], sort.key, sort.desc),
    [result, sort],
  );
  // Shade by percentile among this roster's shown differences (higher is better)
  const heat = useMemo(
    () => computeRanks(
      (result?.data?.rows ?? []).map((r) => ({ id: r.player_id, value: r.on_off_net })),
      'higher',
    ),
    [result],
  );

  if (!result || result.key !== key) return <div className="text-text-muted py-8 text-center">Loading on/off...</div>;
  if (!result.data) return <div className="text-center py-12 text-red-500">Could not load the on/off data.</div>;
  if (rows.length === 0) {
    return <div className="text-center py-12 text-text-muted">No play-by-play data for this team in this season yet.</div>;
  }

  return (
    <div className="space-y-2">
      <div className="border border-ui-border rounded-lg overflow-x-auto">
        <table className="w-full table-fixed">
          <thead>
            <tr>
              {COLUMNS.map((c) => (
                <th
                  key={c.key}
                  onClick={() => setSort((s) => ({ key: c.key, desc: s.key === c.key ? !s.desc : c.key !== 'player_name' }))}
                  aria-sort={sort.key === c.key ? (sort.desc ? 'descending' : 'ascending') : undefined}
                  className={clsx(
                    'bg-ink border-b border-ink-line px-1 sm:px-2 py-[13px] align-bottom text-[11px] sm:text-xs font-display font-semibold text-white uppercase tracking-[0.04em] sm:tracking-[0.06em] cursor-pointer select-none hover:text-brand2',
                    c.key === 'player_name' ? 'text-left pl-2' : 'text-center',
                    c.width,
                  )}
                >
                  {c.label}
                  {sort.key === c.key && <span className="text-brand2 ml-0.5">{sort.desc ? '▾' : '▴'}</span>}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => {
              const cells = onOffCells(r);
              const style = r.on_off_net != null
                ? heatStyleFromPercentile(heat.get(r.player_id)?.percentile ?? null, 'higher')
                : {};
              return (
                <tr key={r.player_id} className="border-b border-ui-border hover:bg-ui-hover transition-colors">
                  <td className="py-2 pl-2 pr-1 text-xs sm:text-sm">
                    <div className="flex items-center gap-2 min-w-0">
                      {r.headshot_url && (
                        /* eslint-disable-next-line @next/next/no-img-element */
                        <img
                          src={r.headshot_url}
                          alt=""
                          className="hidden sm:block w-6 h-6 rounded-full object-cover shrink-0 bg-ui-surface"
                          onError={(e) => { (e.target as HTMLImageElement).style.display = 'none'; }}
                        />
                      )}
                      <span className="font-medium truncate" title={r.player_name}>{r.player_name}</span>
                    </div>
                  </td>
                  <td className="py-2 px-1 text-center font-mono text-xs sm:text-sm">{cells.minutes}</td>
                  <td className="py-2 px-1 text-center font-mono text-xs sm:text-sm">{cells.onPoss}</td>
                  <td className="py-2 px-1 text-center font-mono text-xs sm:text-sm">{cells.onNet}</td>
                  <td className="py-2 px-1 text-center font-mono text-xs sm:text-sm">{cells.offNet}</td>
                  <td className="py-2 px-1 text-center text-xs sm:text-sm">
                    {cells.onOff === '—'
                      ? <span className="text-text-muted">—</span>
                      : <div style={style} className="rounded py-0.5 font-mono font-semibold">{cells.onOff}</div>}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="text-xs text-text-muted m-0">{FOOTNOTE}</p>
    </div>
  );
}
