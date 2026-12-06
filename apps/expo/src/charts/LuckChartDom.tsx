'use dom';

import { LineChart, ScatterChart } from 'echarts/charts';
import { DataZoomComponent, GraphicComponent, GridComponent, MarkLineComponent, TooltipComponent } from 'echarts/components';
import * as echarts from 'echarts/core';
import { CanvasRenderer } from 'echarts/renderers';
import { useMemo } from 'react';

import { ChartHost } from '@/src/charts/ChartHost';
import { buildLuckOption, type LuckPoint } from '@/src/charts/luckOption';

echarts.use([
  ScatterChart,
  LineChart,
  GridComponent,
  TooltipComponent,
  DataZoomComponent,
  MarkLineComponent,
  GraphicComponent,
  CanvasRenderer,
]);

interface LuckChartDomProps {
  teams: LuckPoint[];
  leagueAvgNet: number;
  height: number;
  /** Called with the team slug when a tooltip's "Open team" link is tapped. Runs on the native side. */
  onTeamPress: (slug: string) => Promise<void>;
  dom?: import('expo/dom').DOMProps;
}

/** The DOM half of the NBA Luck chart: no network requests; data and the tap callback arrive as props. */
export default function LuckChartDom({ teams, leagueAvgNet, height, onTeamPress }: LuckChartDomProps) {
  const option = useMemo(() => buildLuckOption(teams, leagueAvgNet), [teams, leagueAvgNet]);
  return <ChartHost option={option} height={height} onTeamPress={onTeamPress} />;
}
