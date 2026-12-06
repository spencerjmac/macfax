'use dom';

import { LineChart, ScatterChart } from 'echarts/charts';
import { GridComponent } from 'echarts/components';
import * as echarts from 'echarts/core';
import { CanvasRenderer } from 'echarts/renderers';
import { useMemo } from 'react';

import { ChartHost } from '@/src/charts/ChartHost';
import { buildLandscapeOption } from '@/src/charts/landscapeOption';
import type { LandscapeTeam, LandscapeTier } from '@/src/charts/landscapeTypes';

echarts.use([ScatterChart, LineChart, GridComponent, CanvasRenderer]);

interface LandscapeChartDomProps {
  teams: LandscapeTeam[];
  tiers: LandscapeTier[];
  /** Colour for dots and for logo-less teams. */
  dotColor: string;
  /** Ring colour for starred teams. */
  ringColor: string;
  /** The team picked by tap or search: drawn as a logo with a ring and its name. */
  highlightSlug: string | null;
  height: number;
  /** Called with the team slug when a team is tapped. Runs on the native side. */
  onTeamPress: (slug: string) => Promise<void>;
  dom?: import('expo/dom').DOMProps;
}

/**
 * The DOM half of the efficiency landscape: runs in a WebView on native and as
 * plain DOM on web. No network requests; data and the tap callback arrive as
 * props, and new props only redraw the chart (ChartHost keeps one instance).
 */
export default function LandscapeChartDom({ teams, tiers, dotColor, ringColor, highlightSlug, height, onTeamPress }: LandscapeChartDomProps) {
  const option = useMemo(
    () => buildLandscapeOption(teams, tiers, { dot: dotColor, ring: ringColor }, highlightSlug),
    [teams, tiers, dotColor, ringColor, highlightSlug],
  );
  return <ChartHost option={option} height={height} onTeamPress={onTeamPress} />;
}
