'use dom';

import { LineChart, ScatterChart } from 'echarts/charts';
import { GridComponent, MarkLineComponent } from 'echarts/components';
import * as echarts from 'echarts/core';
import { CanvasRenderer } from 'echarts/renderers';
import { useMemo } from 'react';

import { ChartHost } from '@/src/charts/ChartHost';
import { buildTrapezoidOption, type TrapezoidPoint, type TrapezoidShape } from '@/src/charts/trapezoidOption';

echarts.use([ScatterChart, LineChart, GridComponent, MarkLineComponent, CanvasRenderer]);

interface TrapezoidChartDomProps {
  teams: TrapezoidPoint[];
  shape: TrapezoidShape;
  averages: { tempo: number; em: number };
  ringColor: string;
  highlightSlug: string | null;
  height: number;
  /** Called with the team slug when a team is tapped. Runs on the native side. */
  onTeamPress: (slug: string) => Promise<void>;
  dom?: import('expo/dom').DOMProps;
}

/** The DOM half of the Trapezoid of Excellence: no network requests; new props only redraw. */
export default function TrapezoidChartDom({ teams, shape, averages, ringColor, highlightSlug, height, onTeamPress }: TrapezoidChartDomProps) {
  const option = useMemo(
    () => buildTrapezoidOption(teams, shape, averages, { ring: ringColor }, highlightSlug),
    [teams, shape, averages, ringColor, highlightSlug],
  );
  return <ChartHost option={option} height={height} onTeamPress={onTeamPress} />;
}
