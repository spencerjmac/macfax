import type { EChartsCoreOption } from 'echarts/core';
import * as echarts from 'echarts/core';
import { useEffect, useRef } from 'react';

import { TEAM_LINK_ATTR } from '@/src/charts/landscapeOption';

interface ChartHostProps {
  option: EChartsCoreOption;
  height: number;
  /** Called with the slug of a tooltip's "Open team" link (a TEAM_LINK_ATTR element). Runs on the native side. */
  onTeamPress: (slug: string) => Promise<void>;
}

/**
 * The part every DOM chart shares: an ECharts instance made once, redrawn when
 * the option changes, with tap-to-open tooltip links and a Reset (zoom) button.
 * Not a 'use dom' file: the chart's own DOM component imports it, registers the
 * ECharts pieces it needs, and builds the option (which holds functions).
 */
export function ChartHost({ option, height, onTeamPress }: ChartHostProps) {
  const wrapRef = useRef<HTMLDivElement>(null);
  const chartEl = useRef<HTMLDivElement>(null);
  const chartRef = useRef<echarts.ECharts | null>(null);
  const pressRef = useRef(onTeamPress);
  useEffect(() => {
    pressRef.current = onTeamPress;
  }, [onTeamPress]);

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

  // notMerge resets any zoom from the previous view.
  useEffect(() => {
    chartRef.current?.setOption(option, true);
  }, [option]);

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
