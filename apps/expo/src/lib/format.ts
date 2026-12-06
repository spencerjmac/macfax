import type { MetricFormat } from '@macfax/core/lib/metricMetadata';

/** A metric value as the ratings tables show it. Formats the tables do not use fall back to plain text. */
export function formatMetricValue(value: number, format: MetricFormat): string {
  switch (format) {
    case 'number1':
      return value.toFixed(1);
    case 'number2':
      return value.toFixed(2);
    case 'percent1':
      return `${(value * 100).toFixed(1)}%`;
    case 'number1pct':
      return `${value.toFixed(1)}%`;
    case 'int':
      return Math.round(value).toString();
    default:
      return value.toString();
  }
}

/** "Mar 3, 2026" for an ISO timestamp; null when it is missing or not a date. */
export function formatUpdated(iso: string | null): string | null {
  if (!iso) return null;
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return null;
  return date.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
}
