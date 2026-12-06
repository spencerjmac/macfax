'use dom';

import { LineChart, ScatterChart } from 'echarts/charts';
import { DataZoomComponent, GridComponent, MarkLineComponent, TooltipComponent } from 'echarts/components';
import * as echarts from 'echarts/core';
import { CanvasRenderer } from 'echarts/renderers';
import { useMemo } from 'react';

import { ChartHost } from '@/src/charts/ChartHost';
import { buildTrapezoidOption, type TrapezoidPoint, type TrapezoidShape } from '@/src/charts/trapezoidOption';

echarts.use([ScatterChart, LineChart, GridComponent, TooltipComponent, DataZoomComponent, MarkLineComponent, CanvasRenderer]);

interface TrapezoidChartDomProps {
  teams: TrapezoidPoint[];
  shape: TrapezoidShape;
  averages: { tempo: number; em: number };
  height: number;
  /** Called with the team slug when a tooltip's "Open team" link is tapped. Runs on the native side. */
  onTeamPress: (slug: string) => Promise<void>;
  dom?: import('expo/dom').DOMProps;
}

/** The DOM half of the Trapezoid of Excellence: no network requests; data and the tap callback arrive as props. */
export default function TrapezoidChartDom({ teams, shape, averages, height, onTeamPress }: TrapezoidChartDomProps) {
  const option = useMemo(() => buildTrapezoidOption(teams, shape, averages), [teams, shape, averages]);
  return <ChartHost option={option} height={height} onTeamPress={onTeamPress} />;
}
