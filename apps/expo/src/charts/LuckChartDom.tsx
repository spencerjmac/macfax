'use dom';

import { LineChart, ScatterChart } from 'echarts/charts';
import { GraphicComponent, GridComponent, MarkLineComponent } from 'echarts/components';
import * as echarts from 'echarts/core';
import { CanvasRenderer } from 'echarts/renderers';
import { useMemo } from 'react';

import { ChartHost } from '@/src/charts/ChartHost';
import { buildLuckOption, type LuckPoint } from '@/src/charts/luckOption';

echarts.use([ScatterChart, LineChart, GridComponent, MarkLineComponent, GraphicComponent, CanvasRenderer]);

interface LuckChartDomProps {
  teams: LuckPoint[];
  leagueAvgNet: number;
  highlightSlug: string | null;
  height: number;
  /** Called with the team slug when a team is tapped. Runs on the native side. */
  onTeamPress: (slug: string) => Promise<void>;
  dom?: import('expo/dom').DOMProps;
}

/** The DOM half of the NBA Luck chart: no network requests; new props only redraw. */
export default function LuckChartDom({ teams, leagueAvgNet, highlightSlug, height, onTeamPress }: LuckChartDomProps) {
  const option = useMemo(() => buildLuckOption(teams, leagueAvgNet, highlightSlug), [teams, leagueAvgNet, highlightSlug]);
  return <ChartHost option={option} height={height} onTeamPress={onTeamPress} />;
}
