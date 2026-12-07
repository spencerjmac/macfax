import { AXIS_TEXT, GRID, fitRange, highlightSeries, logoLayers, logoSize, refLineLabel, valueAxis } from '@/src/charts/chartTheme';

export type LuckQuadrant = 'hot' | 'overachieving' | 'hidden_value' | 'struggling';

/** One NBA team on the Luck chart: plain fields, so it can cross into the DOM component. */
export interface LuckPoint {
  slug: string;
  name: string;
  conference: string;
  logoUrl: string | null;
  netRating: number;
  expectedWins: number;
  winsAboveExpected: number;
  wins: number;
  losses: number;
  quadrant: LuckQuadrant;
}

/** Corner-label and legend colours, one per quadrant. */
export const QUADRANT_COLORS: Record<LuckQuadrant, string> = {
  hot: '#70c070',
  overachieving: '#fbbf24',
  hidden_value: '#30A2DA',
  struggling: '#fb7185',
};

export const QUADRANT_LABELS: Record<LuckQuadrant, string> = {
  hot: 'Running Hot',
  overachieving: 'Overachieving',
  hidden_value: 'Hidden Value',
  struggling: 'Struggling',
};

const BRAND = '#70c070';

/**
 * The NBA Luck chart: Net Rating (x) against Wins Above Expected (y), with a
 * vertical line at the league's average net rating (not 0) and a horizontal
 * line at 0 wins above expected. Same axes and lines as the
 * website's chart; every team is a logo. No tooltip or zoom components: a tap
 * reports the team's slug and the screen shows a native card.
 */
export function buildLuckOption(teams: LuckPoint[], leagueAvgNet: number, highlightSlug: string | null, ringColor = BRAND) {
  // Fit the teams, and keep both reference lines in view.
  const [xLo, xHi] = fitRange([...teams.map((t) => t.netRating), leagueAvgNet], [-10, 10]);
  const [yLo, yHi] = fitRange([...teams.map((t) => t.winsAboveExpected), 0], [-5, 5]);
  const size = logoSize(teams.length);
  const highlighted = teams.find((t) => t.slug === highlightSlug) ?? null;

  const corner = (text: string, position: { left?: number; right?: number; top?: number; bottom?: number }, color: string) => ({
    type: 'text' as const,
    ...position,
    silent: true,
    style: { text, fill: color, font: '600 9px monospace' },
  });

  const refLine = (data: { xAxis: number } | { yAxis: number }, label?: string) => ({
    symbol: 'none',
    silent: true,
    animation: false,
    label: label ? refLineLabel(label) : { show: false },
    lineStyle: { color: AXIS_TEXT, width: 1.5, type: 'dashed' as const },
    data: [data],
  });

  return {
    backgroundColor: 'transparent',
    animation: false,
    grid: GRID,
    // Quadrant names in the corners of the plot area (grid is fixed, so these are offsets from the chart's edges).
    graphic: [
      corner('OVERACHIEVING', { left: 60, top: 36 }, QUADRANT_COLORS.overachieving),
      corner('RUNNING HOT', { right: 24, top: 36 }, QUADRANT_COLORS.hot),
      corner('STRUGGLING', { left: 60, bottom: 56 }, QUADRANT_COLORS.struggling),
      corner('HIDDEN VALUE', { right: 24, bottom: 56 }, QUADRANT_COLORS.hidden_value),
    ],
    // No gridline at 0: it would sit right next to the league-average line.
    xAxis: valueAxis('Net Rating (Adj Off − Adj Def)', xLo, xHi, { gap: 30, hideZeroGridline: true }),
    yAxis: valueAxis('Wins Above Expected', yLo, yHi, { gap: 36 }),
    series: [
      {
        type: 'line',
        data: [],
        markLine: refLine({ xAxis: leagueAvgNet }, 'League Avg'),
      },
      { type: 'line', data: [], markLine: refLine({ yAxis: 0 }) },
      ...logoLayers(
        teams.map((t) => ({
          value: [t.netRating, t.winsAboveExpected] as [number, number],
          slug: t.slug,
          logoUrl: t.logoUrl,
          // No starred teams on the NBA charts.
          starred: false,
          fallbackColor: BRAND,
        })),
        ringColor,
        size,
      ),
      highlightSeries(
        highlighted ? [highlighted.netRating, highlighted.winsAboveExpected] : null,
        highlighted?.name ?? '',
        size,
        !!highlighted?.logoUrl,
      ),
    ],
  };
}
