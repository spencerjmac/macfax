import { AXIS_TEXT, GRID, MUTED_DOT, fitRange, highlightSeries, logoLayers, logoSize, refLineLabel, valueAxis } from '@/src/charts/chartTheme';

/** One team on the Trapezoid chart: plain fields, so it can cross into the DOM component. */
export interface TrapezoidPoint {
  slug: string;
  name: string;
  rank: number | null;
  tempo: number;
  em: number;
  /** Absolute logo URL, or null. */
  logoUrl: string | null;
  inside: boolean;
  /** The filter's verdict: a logo, a faint dot (the long tail in All), or hidden (not in the set). */
  display: 'logo' | 'dot' | 'hidden';
  /** Starred. Gets a ring and a logo only when it is in the filter's set. */
  starred: boolean;
}

export interface TrapezoidShape {
  xLeftTop: number;
  xRightTop: number;
  xLeftBot: number;
  xRightBot: number;
  yTop: number;
  yBot: number;
}

const INSIDE = '#4CAF50';
const TRAPEZOID = '#ff6b6b';

/** Strict filter; the picked team (from search) is the one exception. A starred team is a logo only if it is in the set. */
function drawnAs(team: TrapezoidPoint, highlightSlug: string | null): TrapezoidPoint['display'] {
  if (team.slug === highlightSlug) return 'logo';
  if (team.display === 'hidden') return 'hidden';
  return team.starred ? 'logo' : team.display;
}

/**
 * The Trapezoid of Excellence: Adj Tempo (x) against Adj EM (y), the season's
 * contender zone as a shaded polygon, and dashed lines at the D-I averages.
 * Same polygon and averages as the website's trapezoid page. The axes fit the
 * drawn teams (the polygon is clipped to them). No tooltip or zoom components: a tap
 * reports the team's slug and the screen shows a native card.
 */
export function buildTrapezoidOption(
  teams: TrapezoidPoint[],
  shape: TrapezoidShape,
  averages: { tempo: number; em: number },
  colors: { ring: string },
  highlightSlug: string | null,
) {
  const logos = teams.filter((t) => drawnAs(t, highlightSlug) === 'logo');
  const dots = teams.filter((t) => drawnAs(t, highlightSlug) === 'dot');
  const visible = [...logos, ...dots];
  const [xLo, xHi] = fitRange(visible.map((t) => t.tempo), [60, 78]);
  const [yLo, yHi] = fitRange(visible.map((t) => t.em), [-20, 40]);

  const polygon: [number, number][] = [
    [shape.xLeftTop, shape.yTop],
    [shape.xRightTop, shape.yTop],
    [shape.xRightBot, shape.yBot],
    [shape.xLeftBot, shape.yBot],
    [shape.xLeftTop, shape.yTop],
  ];

  const averageLine = (data: { xAxis: number } | { yAxis: number }, label: string) => ({
    symbol: 'none',
    silent: true,
    animation: false,
    label: refLineLabel(label),
    lineStyle: { color: AXIS_TEXT, width: 1, type: 'dashed' as const },
    data: [data],
  });

  const size = logoSize(logos.length);
  const highlighted = teams.find((t) => t.slug === highlightSlug) ?? null;

  return {
    backgroundColor: 'transparent',
    animation: false,
    grid: GRID,
    xAxis: valueAxis('Adj Tempo (pace)', xLo, xHi, { gap: 30 }),
    yAxis: valueAxis('Adj EM (net rating)', yLo, yHi, { gap: 30 }),
    series: [
      {
        type: 'line',
        data: polygon,
        symbol: 'none',
        silent: true,
        clip: true,
        lineStyle: { color: TRAPEZOID, width: 2 },
        areaStyle: { color: 'rgba(255, 107, 107, 0.12)' },
        markLine: averageLine({ xAxis: averages.tempo }, 'Avg Tempo'),
        z: 1,
      },
      { type: 'line', data: [], markLine: averageLine({ yAxis: averages.em }, 'Avg EM') },
      {
        type: 'scatter',
        z: 3,
        data: dots.map((t) => ({
          value: [t.tempo, t.em],
          slug: t.slug,
          symbol: 'circle',
          symbolSize: 6,
          itemStyle: { color: t.inside ? INSIDE : MUTED_DOT, opacity: t.inside ? 0.8 : 0.35 },
        })),
      },
      ...logoLayers(
        logos.map((t) => ({
          value: [t.tempo, t.em] as [number, number],
          slug: t.slug,
          logoUrl: t.logoUrl,
          // A ring only for a starred team that is in the filter's set.
          starred: t.starred && t.display !== 'hidden',
          fallbackColor: t.inside ? INSIDE : MUTED_DOT,
        })),
        colors.ring,
        size,
      ),
      highlightSeries(highlighted ? [highlighted.tempo, highlighted.em] : null, highlighted?.name ?? '', size, !!highlighted?.logoUrl),
    ],
  };
}
