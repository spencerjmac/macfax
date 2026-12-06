import {
  AXIS_TEXT,
  MUTED_DOT,
  TOOLTIP_STYLE,
  escapeHtml,
  openTeamLink,
  padRange,
  signed,
  valueAxis,
} from '@/src/charts/chartTheme';

/** One team on the Trapezoid chart: plain fields, so it can cross into the DOM component. */
export interface TrapezoidPoint {
  slug: string;
  name: string;
  conference: string;
  conferenceName: string;
  record: string;
  rank: number | null;
  tempo: number;
  em: number;
  /** Absolute logo URL, or null. */
  logoUrl: string | null;
  inside: boolean;
  finish: string | null;
  /** Drawn as a logo, or as a small dot (the long tail of a 365-team chart). */
  display: 'logo' | 'dot';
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
const LOGO_SIZE = 26;

const TROPHY: Record<string, string> = { Champ: ' 🏆', 'Runner-Up': ' 🥈', 'Final Four': ' 🥉' };

function tooltipHtml(team: TrapezoidPoint): string {
  const rank = team.rank == null ? 'N/A' : `#${team.rank}`;
  return `<div style="line-height:1.5;min-width:160px">
      <div style="font-weight:700;font-size:14px">${escapeHtml(team.name)}${TROPHY[team.finish ?? ''] ?? ''}</div>
      <div style="color:${AXIS_TEXT};font-size:11px">${escapeHtml(team.conferenceName)} (${escapeHtml(team.conference)})</div>
      <div style="display:grid;grid-template-columns:auto auto;gap:0 14px;margin-top:6px;font-family:monospace;font-size:12px">
        <span style="color:${AXIS_TEXT}">Adj Tempo</span><span>${team.tempo.toFixed(1)}</span>
        <span style="color:${AXIS_TEXT}">Adj EM</span><span>${signed(team.em)}</span>
        <span style="color:${AXIS_TEXT}">Rank</span><span>${rank}</span>
        <span style="color:${AXIS_TEXT}">Record</span><span>${escapeHtml(team.record)}</span>
        <span style="color:${AXIS_TEXT}">Inside</span><span style="color:${team.inside ? INSIDE : AXIS_TEXT}">${team.inside ? '✓ Yes' : 'No'}</span>
      </div>
      ${openTeamLink(team.slug)}
    </div>`;
}

/**
 * The Trapezoid of Excellence: Adj Tempo (x) against Adj EM (y), the season's
 * contender zone as a shaded polygon, and dashed lines at the D-I averages.
 * Same polygon, averages and tooltip fields as the website's trapezoid page.
 */
export function buildTrapezoidOption(
  teams: TrapezoidPoint[],
  shape: TrapezoidShape,
  averages: { tempo: number; em: number },
) {
  const polygon: [number, number][] = [
    [shape.xLeftTop, shape.yTop],
    [shape.xRightTop, shape.yTop],
    [shape.xRightBot, shape.yBot],
    [shape.xLeftBot, shape.yBot],
    [shape.xLeftTop, shape.yTop],
  ];
  const xs = [...teams.map((t) => t.tempo), shape.xLeftTop, shape.xRightTop, shape.xLeftBot, shape.xRightBot];
  const ys = [...teams.map((t) => t.em), shape.yTop, shape.yBot];
  const [xLo, xHi] = padRange(xs);
  const [yLo, yHi] = padRange(ys);

  const point = (team: TrapezoidPoint) => {
    const logo = team.display === 'logo' && team.logoUrl;
    return {
      value: [team.tempo, team.em],
      symbol: logo ? `image://${team.logoUrl}` : 'circle',
      symbolSize: logo ? LOGO_SIZE : 6,
      itemStyle: logo ? { opacity: 1 } : { color: team.inside ? INSIDE : MUTED_DOT, opacity: team.inside ? 0.9 : 0.4 },
      team,
    };
  };
  const dots = teams.filter((t) => t.display === 'dot');
  const logos = teams.filter((t) => t.display === 'logo');

  const averageLine = (data: { xAxis: number } | { yAxis: number }, label: string) => ({
    symbol: 'none',
    silent: true,
    animation: false,
    label: { show: true, formatter: label, position: 'end' as const, color: AXIS_TEXT, fontSize: 10 },
    lineStyle: { color: AXIS_TEXT, width: 1, type: 'dashed' as const },
    data: [data],
  });

  return {
    backgroundColor: 'transparent',
    animation: false,
    grid: { left: 52, right: 16, top: 16, bottom: 48 },
    dataZoom: [{ type: 'inside', xAxisIndex: 0, yAxisIndex: 0, filterMode: 'none' }],
    tooltip: {
      ...TOOLTIP_STYLE,
      formatter: (params: { data?: { team?: TrapezoidPoint } }) => (params.data?.team ? tooltipHtml(params.data.team) : ''),
    },
    xAxis: valueAxis('Adj Tempo (pace)', xLo, xHi, { gap: 30 }),
    yAxis: valueAxis('Adj EM (net rating)', yLo, yHi, { gap: 36 }),
    series: [
      {
        type: 'line',
        name: 'Trapezoid',
        data: polygon,
        symbol: 'none',
        silent: true,
        animation: false,
        tooltip: { show: false },
        lineStyle: { color: TRAPEZOID, width: 2 },
        areaStyle: { color: 'rgba(255, 107, 107, 0.12)' },
        markLine: averageLine({ xAxis: averages.tempo }, 'Avg Tempo'),
        z: 1,
      },
      {
        type: 'line',
        name: 'Avg EM',
        data: [],
        markLine: averageLine({ yAxis: averages.em }, 'Avg EM'),
      },
      { type: 'scatter', data: dots.map(point), z: 3, emphasis: { scale: 2 } },
      { type: 'scatter', data: logos.map(point), z: 4, emphasis: { scale: 1.3 } },
    ],
  };
}
