import {
  AXIS_TEXT,
  TOOLTIP_STYLE,
  escapeHtml,
  openTeamLink,
  padRange,
  signed,
  valueAxis,
} from '@/src/charts/chartTheme';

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

export const QUADRANT_LABELS: Record<LuckQuadrant, string> = {
  hot: 'Running Hot',
  overachieving: 'Overachieving',
  hidden_value: 'Hidden Value',
  struggling: 'Struggling',
};

const BRAND = '#70c070';
const LOGO_SIZE = 26;
const GOOD = '#4ade80';
const BAD = '#fb7185';

function tooltipHtml(team: LuckPoint): string {
  const wae = team.winsAboveExpected;
  const waeColor = wae > 1 ? GOOD : wae < -1 ? BAD : '#f8fafc';
  return `<div style="line-height:1.5;min-width:170px">
      <div style="font-weight:700;font-size:14px">${escapeHtml(team.name)}</div>
      <div style="color:${AXIS_TEXT};font-size:11px">${team.wins}–${team.losses} · ${escapeHtml(team.conference)}</div>
      <div style="display:grid;grid-template-columns:auto auto;gap:0 14px;margin-top:6px;font-family:monospace;font-size:12px">
        <span style="color:${AXIS_TEXT}">Net Rtg</span><span style="color:${team.netRating >= 0 ? BRAND : BAD}">${signed(team.netRating)}</span>
        <span style="color:${AXIS_TEXT}">Exp W</span><span>${team.expectedWins.toFixed(1)}</span>
        <span style="color:${AXIS_TEXT}">Wins +/-</span><span style="color:${waeColor}">${signed(wae)}</span>
        <span style="color:${AXIS_TEXT}">Quadrant</span><span>${QUADRANT_LABELS[team.quadrant]}</span>
      </div>
      ${openTeamLink(team.slug)}
    </div>`;
}

/**
 * The NBA Luck chart: Net Rating (x) against Wins Above Expected (y), with a
 * vertical line at the league's average net rating (not 0) and a horizontal
 * line at 0 wins above expected. Same axes, lines and tooltip fields as the
 * website's chart; every team is a logo.
 */
export function buildLuckOption(teams: LuckPoint[], leagueAvgNet: number) {
  const [xLo, xHi] = padRange([...teams.map((t) => t.netRating), leagueAvgNet]);
  const [yLo, yHi] = padRange([...teams.map((t) => t.winsAboveExpected), 0]);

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
    label: label ? { show: true, formatter: label, position: 'insideEndTop' as const, color: AXIS_TEXT, fontSize: 10 } : { show: false },
    lineStyle: { color: AXIS_TEXT, width: 1.5, type: 'dashed' as const },
    data: [data],
  });

  return {
    backgroundColor: 'transparent',
    animation: false,
    grid: { left: 52, right: 16, top: 16, bottom: 48 },
    dataZoom: [{ type: 'inside', xAxisIndex: 0, yAxisIndex: 0, filterMode: 'none' }],
    // Quadrant names in the corners of the plot area (grid is fixed, so these are offsets from the chart's edges).
    graphic: [
      corner('OVERACHIEVING', { left: 60, top: 22 }, AXIS_TEXT),
      corner('RUNNING HOT', { right: 24, top: 22 }, BRAND),
      corner('STRUGGLING', { left: 60, bottom: 56 }, AXIS_TEXT),
      corner('HIDDEN VALUE', { right: 24, bottom: 56 }, '#30A2DA'),
    ],
    tooltip: {
      ...TOOLTIP_STYLE,
      formatter: (params: { data?: { team?: LuckPoint } }) => (params.data?.team ? tooltipHtml(params.data.team) : ''),
    },
    xAxis: valueAxis('Net Rating (Adj Off − Adj Def)', xLo, xHi, { gap: 30 }),
    yAxis: valueAxis('Wins Above Expected', yLo, yHi, { gap: 36 }),
    series: [
      {
        type: 'line',
        data: [],
        markLine: refLine({ xAxis: leagueAvgNet }, 'League Avg'),
      },
      { type: 'line', data: [], markLine: refLine({ yAxis: 0 }) },
      {
        type: 'scatter',
        z: 4,
        emphasis: { scale: 1.3 },
        data: teams.map((team) => ({
          value: [team.netRating, team.winsAboveExpected],
          symbol: team.logoUrl ? `image://${team.logoUrl}` : 'circle',
          symbolSize: team.logoUrl ? LOGO_SIZE : 10,
          itemStyle: { color: BRAND, opacity: 0.92 },
          team,
        })),
      },
    ],
  };
}
