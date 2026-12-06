import { TEAM_LINK_ATTR } from '@/src/charts/landscapeOption';

/** Colours and tooltip pieces shared by the Trapezoid and Luck charts (the landscape keeps its own copy). */
export const AXIS_TEXT = '#8d9bb5';
export const GRID_LINE = '#1f2b43';
export const AXIS_LINE = '#3a4760';
export const MUTED_DOT = '#8d9bb5';

export const TOOLTIP_STYLE = {
  trigger: 'item' as const,
  // Tap, not hover, so tooltips work on phones.
  triggerOn: 'click' as const,
  enterable: true,
  confine: true,
  backgroundColor: '#131c2e',
  borderColor: '#243149',
  textStyle: { color: '#f8fafc', fontSize: 12 },
};

export function escapeHtml(text: string): string {
  return text.replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c] ?? c);
}

/** The tooltip's "Open team" link; the chart host turns a click on it into onTeamPress(slug). */
export function openTeamLink(slug: string): string {
  return `<a href="#" ${TEAM_LINK_ATTR}="${escapeHtml(slug)}" style="display:inline-block;margin-top:8px;color:#70c070;font-weight:700;text-decoration:none">Open team →</a>`;
}

export const signed = (v: number, digits = 1) => `${v >= 0 ? '+' : ''}${v.toFixed(digits)}`;

/** Axis shared by both charts: dark theme, padded range, edge labels hidden like the landscape. */
export function valueAxis(name: string, min: number, max: number, options: { gap: number; decimals?: number }) {
  return {
    type: 'value' as const,
    min,
    max,
    name,
    nameLocation: 'middle' as const,
    nameGap: options.gap,
    nameTextStyle: { color: AXIS_TEXT, fontSize: 11 },
    axisLabel: {
      color: AXIS_TEXT,
      fontSize: 10,
      formatter: (v: number) => v.toFixed(options.decimals ?? 0),
      showMinLabel: false,
      showMaxLabel: false,
    },
    axisLine: { lineStyle: { color: AXIS_LINE } },
    splitLine: { lineStyle: { color: GRID_LINE, type: 'dashed' as const } },
  };
}

export function padRange(values: number[], fraction = 0.08): [number, number] {
  const lo = Math.min(...values);
  const hi = Math.max(...values);
  const pad = (hi - lo || 1) * fraction;
  return [lo - pad, hi + pad];
}
