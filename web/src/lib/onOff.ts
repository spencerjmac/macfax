// Formatting and sorting for the team On/Off view (/api/team/<slug>/on-off/).

import type { TeamOnOffRow } from '@macfax/core/types';

export type OnOffSortKey = 'player_name' | 'minutes' | 'on_poss' | 'on_net' | 'off_net' | 'on_off_net';

const DASH = '—';

/** A rating or difference with one decimal and its sign; "—" for none. */
export function signed1(v: number | null): string {
  if (v == null) return DASH;
  const r = Math.round(v * 10) / 10;
  return `${r > 0 ? '+' : ''}${r === 0 ? '0.0' : r.toFixed(1)}`;
}

/** The text of each numeric cell. */
export function onOffCells(row: TeamOnOffRow) {
  return {
    minutes: String(Math.round(row.minutes)),
    onPoss: String(row.on.poss),
    onNet: signed1(row.on.net),
    offNet: signed1(row.off.net),
    onOff: signed1(row.on_off_net),
  };
}

function value(row: TeamOnOffRow, key: OnOffSortKey): number | string | null {
  switch (key) {
    case 'player_name': return row.player_name;
    case 'minutes': return row.minutes;
    case 'on_poss': return row.on.poss;
    case 'on_net': return row.on.net;
    case 'off_net': return row.off.net;
    case 'on_off_net': return row.on_off_net;
  }
}

/** Sorted copy; missing values come last in both directions. */
export function sortOnOffRows(rows: TeamOnOffRow[], key: OnOffSortKey, desc: boolean): TeamOnOffRow[] {
  return [...rows].sort((a, b) => {
    const x = value(a, key);
    const y = value(b, key);
    if (x == null || y == null) return x == null && y == null ? 0 : x == null ? 1 : -1;
    const cmp = typeof x === 'string' ? x.localeCompare(y as string) : x - (y as number);
    return desc ? -cmp : cmp;
  });
}
