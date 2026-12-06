'use dom';

import { LineChart, ScatterChart } from 'echarts/charts';
import { DataZoomComponent, GridComponent, TooltipComponent } from 'echarts/components';
import * as echarts from 'echarts/core';
import { CanvasRenderer } from 'echarts/renderers';
import { useEffect, useRef } from 'react';

import type { LandscapeTeam, LandscapeTier } from '@/src/charts/landscapeTypes';
import { buildLandscapeOption, TEAM_LINK_ATTR } from '@/src/charts/landscapeOption';

echarts.use([ScatterChart, LineChart, GridComponent, TooltipComponent, DataZoomComponent, CanvasRenderer]);

interface LandscapeChartDomProps {
  teams: LandscapeTeam[];
  tiers: LandscapeTier[];
  /** Colour for dots and for logo-less teams. */
  dotColor: string;
  /** Ring colour for starred teams. */
  ringColor: string;
  height: number;
  /** Called with the team slug when a tooltip's "Open team" link is tapped. Runs on the native side. */
  onTeamPress: (slug: string) => Promise<void>;
  dom?: import('expo/dom').DOMProps;
}

/**
 * The DOM half of the efficiency landscape: runs in a WebView on native and as
 * plain DOM on web. It makes no network requests. Data and the team-press
 * callback arrive as props; the ECharts option holds functions, so it is built here.
 */
export default function LandscapeChartDom({ teams, tiers, dotColor, ringColor, height, onTeamPress }: LandscapeChartDomProps) {
  const wrapRef = useRef<HTMLDivElement>(null);
  const chartEl = useRef<HTMLDivElement>(null);
  const chartRef = useRef<echarts.ECharts | null>(null);
  // Keep the latest callback for the click handler, which is attached once.
  const pressRef = useRef(onTeamPress);
  useEffect(() => {
    pressRef.current = onTeamPress;
  }, [onTeamPress]);

  // Create the chart once, and dispose of it on unmount.
  useEffect(() => {
    if (!chartEl.current) return;
    const chart = echarts.init(chartEl.current);
    chartRef.current = chart;
    const onResize = () => chart.resize();
    window.addEventListener('resize', onResize);

    // Tooltip links are created by ECharts, so listen on the wrapper.
    const wrap = wrapRef.current;
    const onClick = (event: MouseEvent) => {
      const link = (event.target as HTMLElement | null)?.closest?.(`[${TEAM_LINK_ATTR}]`);
      if (!link) return;
      event.preventDefault();
      const slug = link.getAttribute(TEAM_LINK_ATTR);
      if (slug) void pressRef.current(slug);
    };
    wrap?.addEventListener('click', onClick);

    return () => {
      window.removeEventListener('resize', onResize);
      wrap?.removeEventListener('click', onClick);
      chart.dispose();
      chartRef.current = null;
    };
  }, []);

  // Redraw when the data changes. notMerge resets any zoom from the previous view.
  useEffect(() => {
    chartRef.current?.setOption(buildLandscapeOption(teams, tiers, { dot: dotColor, ring: ringColor }), true);
  }, [teams, tiers, dotColor, ringColor]);

  return (
    <div ref={wrapRef} style={{ position: 'relative', width: '100%', height }}>
      <div ref={chartEl} style={{ width: '100%', height: '100%' }} />
      <button
        type="button"
        onClick={() => chartRef.current?.dispatchAction({ type: 'restore' })}
        style={{
          position: 'absolute',
          top: 8,
          right: 8,
          padding: '4px 10px',
          fontSize: 12,
          fontWeight: 600,
          color: '#f8fafc',
          background: '#1b2740',
          border: '1px solid #243149',
          borderRadius: 6,
          cursor: 'pointer',
        }}
      >
        Reset
      </button>
    </div>
  );
}
