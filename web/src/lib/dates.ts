// Date-only values ("2025-11-07": game dates, week starts) shown as calendar dates in every time zone.
// No imports, so `node --test` can load it directly.
//
// `new Date("2025-11-07")` is UTC midnight, which is the previous evening west of UTC: formatting it in
// local time showed games a day early in the US. Full timestamps ("2026-11-29T10:02:37Z") are real
// instants and should still be shown in local time; these helpers are only for date-only values.

const DATE_ONLY = /^(\d{4})-(\d{2})-(\d{2})(?![\d:])/;

/** The UTC-midnight Date of a YYYY-MM-DD value (a leading date with no time part), or null. */
export function parseDateOnly(value: string | null | undefined): Date | null {
  if (!value) return null;
  const m = DATE_ONLY.exec(value);
  if (!m) return null;
  const [y, mo, d] = [Number(m[1]), Number(m[2]), Number(m[3])];
  const date = new Date(Date.UTC(y, mo - 1, d));
  // reject impossible dates (2026-02-30 would roll into March)
  if (date.getUTCFullYear() !== y || date.getUTCMonth() !== mo - 1 || date.getUTCDate() !== d) return null;
  return date;
}

/**
 * Format a date-only value with en-US options, reading it as the calendar date it names.
 * Anything that is not a YYYY-MM-DD date is returned unchanged ('' for null/undefined).
 */
export function formatDateOnly(
  value: string | null | undefined,
  options: Intl.DateTimeFormatOptions = { month: 'short', day: 'numeric' },
): string {
  const date = parseDateOnly(value);
  if (!date) return value ?? '';
  return date.toLocaleDateString('en-US', { ...options, timeZone: 'UTC' });
}

/** A game date ("2025-11-07") as "Nov 7". */
export function formatGameDate(value: string | null | undefined): string {
  return formatDateOnly(value, { month: 'short', day: 'numeric' });
}
