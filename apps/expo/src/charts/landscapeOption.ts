import { GRID, fitRange, highlightSeries, logoLayers, logoSize, valueAxis } from '@/src/charts/chartTheme';
import type { LandscapeTeam, LandscapeTier } from '@/src/charts/landscapeTypes';

/**
 * The ECharts option for the efficiency landscape.
 *
 * Both sports use the same layout: Adj Off on the y-axis, and Adj Def on the
 * x-axis, inverted, so the best teams (high offense, low defense) sit at the
 * top right. A tier line is a diagonal of constant net rating (off - def).
 *
 * The axes fit the drawn teams. No tooltip or zoom components: a tap on a team
 * reports its slug (ChartHost), and the screen shows a native card.
 */

const FAINT_DOT = 6;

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

/**
 * How a team is actually drawn. The filter is strict: a team outside it is
 * hidden, and a starred team is a logo only if it is in the set. The one
 * exception is the picked team (from search), which is always a logo.
 */
export function drawnAs(team: LandscapeTeam, highlightSlug: string | null): 'logo' | 'dot' | 'hidden' {
  if (team.slug === highlightSlug) return 'logo';
  if (team.display === 'hidden') return 'hidden';
  return team.starred ? 'logo' : team.display;
}

export function buildLandscapeOption(
  teams: LandscapeTeam[],
  tiers: LandscapeTier[],
  colors: { dot: string; ring: string },
  highlightSlug: string | null,
) {
  const logos = teams.filter((t) => drawnAs(t, highlightSlug) === 'logo');
  const dots = teams.filter((t) => drawnAs(t, highlightSlug) === 'dot');
  const visible = [...logos, ...dots];

  const [oLo, oHi] = fitRange(visible.map((t) => t.off), [95, 125]);
  const [dLo, dHi] = fitRange(visible.map((t) => t.def), [95, 125]);

  // Plot coordinates: x is Adj Def (inverted on the axis), y is Adj Off.
  const toPlot = (o: number, d: number): [number, number] => [d, o];

  const tierLines = tiers.map((tier) => ({
    type: 'line',
    data: diagonalEndpoints(tier.net, oLo, oHi, dLo, dHi).map(([o, d]) => toPlot(o, d)),
    symbol: 'none',
    silent: true,
    lineStyle: { color: tier.color, width: tier.width, type: tier.dashed ? 'dashed' : 'solid', opacity: 0.85 },
    z: 2,
  }));

  const size = logoSize(logos.length);
  const highlighted = teams.find((t) => t.slug === highlightSlug) ?? null;

  return {
    backgroundColor: 'transparent',
    animation: false,
    grid: GRID,
    xAxis: valueAxis('Adj Def (lower is better) →', dLo, dHi, { gap: 30, inverse: true }),
    yAxis: valueAxis('Adj Off (higher is better) ↑', oLo, oHi, { gap: 30 }),
    series: [
      ...tierLines,
      {
        type: 'scatter',
        z: 3,
        data: dots.map((t) => ({
          value: toPlot(t.off, t.def),
          slug: t.slug,
          symbol: 'circle',
          symbolSize: FAINT_DOT,
          itemStyle: { color: colors.dot, opacity: 0.35 },
        })),
      },
      ...logoLayers(
        logos.map((t) => ({
          value: toPlot(t.off, t.def),
          slug: t.slug,
          logoUrl: t.logoUrl,
          // A ring only for a starred team that is in the filter's set.
          starred: t.starred && t.display !== 'hidden',
          fallbackColor: colors.dot,
        })),
        colors.ring,
        size,
      ),
      highlightSeries(highlighted ? toPlot(highlighted.off, highlighted.def) : null, highlighted?.name ?? '', size, !!highlighted?.logoUrl),
    ],
  };
}
