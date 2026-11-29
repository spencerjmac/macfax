// Shared formatting for the NCAA team page tabs. No imports, so `node --test` can load it directly.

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

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

/**
 * A game date ("2025-11-07") as "Nov 7": the calendar date as stored, in every time zone.
 * `new Date("2025-11-07")` is UTC midnight, which is the previous evening west of UTC, so formatting it
 * in local time showed games a day early. Anything that is not YYYY-MM-DD is returned unchanged.
 */
export function formatGameDate(value: string | null | undefined): string {
  if (!value) return '';
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(value);
  if (!m) return value;
  const month = Number(m[2]);
  const day = Number(m[3]);
  if (month < 1 || month > 12 || day < 1 || day > 31) return value;
  return `${MONTHS[month - 1]} ${day}`;
}

/** Season display "2025-26" -> 2026, the ending year the API takes; undefined when unparseable. */
export function seasonYearFromDisplay(season: string | null | undefined): number | undefined {
  if (!season) return undefined;
  const startYear = parseInt(season.split('-')[0], 10);
  return !Number.isNaN(startYear) && startYear > 0 ? startYear + 1 : undefined;
}
