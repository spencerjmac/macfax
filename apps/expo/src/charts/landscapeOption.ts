import type { LandscapeTeam, LandscapeTier } from '@/src/charts/landscapeTypes';

/**
 * The ECharts option for the efficiency landscape.
 *
 * Both sports use the same layout: Adj Off on the y-axis, and Adj Def on the
 * x-axis, inverted, so the best teams (high offense, low defense) sit at the
 * top right. A tier line is a diagonal of constant net rating (off - def).
 *
 * Tooltips open on tap (triggerOn 'click'), not hover, so they work on phones.
 * The tooltip has an "Open team" link; the DOM component handles that click.
 */

const AXIS_TEXT = '#8d9bb5';
const GRID_LINE = '#1f2b43';
const AXIS_LINE = '#3a4760';
const PAD = 0.1;
const LOGO_SIZE = 24;
const DOT_LOGO_SIZE = 10;
const RING_EXTRA = 8;
const FAINT_DOT = 5;

/** Attribute the DOM component reads to find the team of a clicked tooltip link. */
export const TEAM_LINK_ATTR = 'data-team-slug';

function escapeHtml(text: string): string {
  return text.replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c] ?? c);
}

/** Two end points of the line off - def = net, clipped to the box [oLo, oHi] x [dLo, dHi]. */
export function diagonalEndpoints(
  net: number,
  oLo: number, oHi: number,
  dLo: number, dHi: number,
): [number, number][] {
  const points: [number, number][] = [];
  // off = def + net, so on each horizontal edge of the box (def fixed) and on each vertical edge (off fixed).
  const oAtDLo = dLo + net;
  if (oAtDLo >= oLo && oAtDLo <= oHi) points.push([oAtDLo, dLo]);
  const oAtDHi = dHi + net;
  if (oAtDHi >= oLo && oAtDHi <= oHi) points.push([oAtDHi, dHi]);
  const dAtOLo = oLo - net;
  if (dAtOLo >= dLo && dAtOLo <= dHi) points.push([oLo, dAtOLo]);
  const dAtOHi = oHi - net;
  if (dAtOHi >= dLo && dAtOHi <= dHi) points.push([oHi, dAtOHi]);
  // Corners can be hit twice; keep the first two distinct points.
  const unique = points.filter((p, i, arr) => i === 0 || p[0] !== arr[i - 1][0] || p[1] !== arr[i - 1][1]);
  return unique.slice(0, 2);
}

/** Padded axis bounds, as on the website's charts: 10% of each range on both sides. */
function padded(values: number[]): [number, number] {
  const lo = Math.min(...values);
  const hi = Math.max(...values);
  const pad = (hi - lo) * PAD;
  return [lo - pad, hi + pad];
}

function tooltipHtml(team: LandscapeTeam): string {
  const sign = (v: number) => `${v >= 0 ? '+' : ''}${v.toFixed(1)}`;
  const rank = team.rank == null ? '' : ` · #${team.rank}`;
  const finish = team.finish ? `<div style="color:#8d9bb5;margin-top:4px">${escapeHtml(team.finish)}</div>` : '';
  return `<div style="line-height:1.5;min-width:150px">
      <div style="font-weight:700;font-size:14px">${escapeHtml(team.name)}</div>
      <div style="color:#8d9bb5;font-size:11px">${escapeHtml(team.conference)} · ${escapeHtml(team.record)}${rank}</div>
      <div style="display:grid;grid-template-columns:auto auto;gap:0 14px;margin-top:6px;font-family:monospace;font-size:12px">
        <span style="color:#8d9bb5">Adj Off</span><span>${team.off.toFixed(1)}</span>
        <span style="color:#8d9bb5">Adj Def</span><span>${team.def.toFixed(1)}</span>
        <span style="color:#8d9bb5">Adj Net</span><span>${sign(team.net)}</span>
      </div>${finish}
      <a href="#" ${TEAM_LINK_ATTR}="${escapeHtml(team.slug)}" style="display:inline-block;margin-top:8px;color:#70c070;font-weight:700;text-decoration:none">Open team →</a>
    </div>`;
}

/** Symbol and size for one drawn team. A team without a logo gets a dot. */
function symbolFor(team: LandscapeTeam): { symbol: string; size: number } {
  if (team.logoUrl) return { symbol: `image://${team.logoUrl}`, size: LOGO_SIZE };
  return { symbol: 'circle', size: DOT_LOGO_SIZE };
}

export function buildLandscapeOption(
  teams: LandscapeTeam[],
  tiers: LandscapeTier[],
  colors: { dot: string; ring: string },
) {
  const [oLo, oHi] = padded(teams.map((t) => t.off));
  const [dLo, dHi] = padded(teams.map((t) => t.def));

  // Plot coordinates: x is Adj Def (inverted on the axis), y is Adj Off.
  const toPlot = (o: number, d: number): [number, number] => [d, o];

  const starred = teams.filter((t) => t.starred);
  const logos = teams.filter((t) => !t.starred && t.display === 'logo');
  const dots = teams.filter((t) => !t.starred && t.display === 'dot');

  const point = (team: LandscapeTeam, symbol: string, size: number, color: string, opacity: number) => ({
    value: toPlot(team.off, team.def),
    symbol,
    symbolSize: size,
    itemStyle: { color, opacity },
    team,
  });

  const tierLines = tiers.map((tier) => ({
    type: 'line',
    data: diagonalEndpoints(tier.net, oLo, oHi, dLo, dHi).map(([o, d]) => toPlot(o, d)),
    symbol: 'none',
    silent: true,
    tooltip: { show: false },
    lineStyle: { color: tier.color, width: tier.width, type: tier.dashed ? 'dashed' : 'solid', opacity: 0.85 },
    z: 2,
  }));

  // A ring behind each starred team's logo (or dot), in the brand colour.
  const rings = starred.map((team) => {
    const { size } = symbolFor(team);
    return point(team, 'circle', size + RING_EXTRA, colors.ring, 1);
  });

  const axisLabel = {
    color: AXIS_TEXT,
    fontSize: 10,
    formatter: (v: number) => v.toFixed(0),
    // The edge labels collide with the regular ones, so only the inner labels show.
    showMinLabel: false,
    showMaxLabel: false,
  };
  const axis = (min: number, max: number, inverse: boolean, name: string) => ({
    type: 'value' as const,
    min,
    max,
    inverse,
    name,
    nameLocation: 'middle' as const,
    nameGap: 30,
    nameTextStyle: { color: AXIS_TEXT, fontSize: 11 },
    axisLabel,
    axisLine: { lineStyle: { color: AXIS_LINE } },
    splitLine: { lineStyle: { color: GRID_LINE } },
  });

  return {
    backgroundColor: 'transparent',
    animation: false,
    grid: { left: 52, right: 16, top: 16, bottom: 48 },
    // Pinch to zoom, and drag to pan, on both axes at once.
    dataZoom: [{ type: 'inside', xAxisIndex: 0, yAxisIndex: 0, filterMode: 'none' }],
    tooltip: {
      trigger: 'item',
      triggerOn: 'click',
      enterable: true,
      confine: true,
      backgroundColor: '#131c2e',
      borderColor: '#243149',
      textStyle: { color: '#f8fafc', fontSize: 12 },
      formatter: (params: { data?: { team?: LandscapeTeam } }) => (params.data?.team ? tooltipHtml(params.data.team) : ''),
    },
    xAxis: axis(dLo, dHi, true, 'Adj Def (lower is better) →'),
    yAxis: axis(oLo, oHi, false, 'Adj Off (higher is better) ↑'),
    series: [
      ...tierLines,
      { type: 'scatter', data: rings, silent: true, z: 3 },
      {
        type: 'scatter',
        data: dots.map((t) => point(t, 'circle', FAINT_DOT, colors.dot, 0.35)),
        z: 3,
        emphasis: { scale: 2 },
      },
      {
        type: 'scatter',
        data: [...logos, ...starred].map((t) => {
          const { symbol, size } = symbolFor(t);
          return point(t, symbol, size, colors.dot, 1);
        }),
        z: 4,
        emphasis: { scale: 1.3 },
      },
    ],
  };
}
