// Shared formatting for the NCAA team page tabs (game dates: lib/dates.ts). No imports, so `node --test` can load it.

/** Fractions (|v| <= 1) become percentage points; values already in points pass through. */
export function asPercentPoint(value: number | null | undefined): number | null {
  if (value == null || Number.isNaN(value)) return null;
  return Math.abs(value) <= 1 ? value * 100 : value;
}

export function formatPercent(value: number | null | undefined, digits = 1): string {
  const pct = asPercentPoint(value);
  if (pct == null) return 'N/A';
  return `${pct.toFixed(digits)}%`;
}

/** Season display "2025-26" -> 2026, the ending year the API takes; undefined when unparseable. */
export function seasonYearFromDisplay(season: string | null | undefined): number | undefined {
  if (!season) return undefined;
  const startYear = parseInt(season.split('-')[0], 10);
  return !Number.isNaN(startYear) && startYear > 0 ? startYear + 1 : undefined;
}

/** A four-factor margin (a fraction: 0.104) in percentage points with a sign: "+10.4", "-0.4", "0.0". */
export function formatMarginPoints(value: number | null | undefined, digits = 1): string {
  if (value == null || Number.isNaN(value)) return '—';
  const pts = Number((value * 100).toFixed(digits));
  if (pts === 0) return (0).toFixed(digits);
  return `${pts > 0 ? '+' : ''}${pts.toFixed(digits)}`;
}

/** The header's record with the conference record behind it: "9-1 (2-0)", "31-5 (—)" when there is none. */
export function recordWithConference(record: string, conferenceRecord: string | null | undefined): string {
  return `${record} (${conferenceRecord || '—'})`;
}
