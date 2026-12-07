import type { EChartsCoreOption } from 'echarts/core';
import * as echarts from 'echarts/core';
import { useEffect, useRef } from 'react';

interface ChartHostProps {
  option: EChartsCoreOption;
  height: number;
  /** Called with a team's slug when its point is tapped. Runs on the native side. */
  onTeamPress?: (slug: string) => Promise<void>;
}

/**
 * The part every DOM chart shares: one ECharts instance, made when the DOM
 * component mounts and kept for its life. New data only calls setOption.
 * A tap on a point whose data item has a `slug` calls onTeamPress; there are
 * no in-chart tooltips. Not a 'use dom' file: the chart's own DOM component
 * imports it, registers the ECharts pieces it needs, and builds the option.
 */
export function ChartHost({ option, height, onTeamPress }: ChartHostProps) {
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
    chart.on('click', (params) => {
      const slug = (params.data as { slug?: unknown } | undefined)?.slug;
      if (typeof slug === 'string') void pressRef.current?.(slug);
    });
    return () => {
      window.removeEventListener('resize', onResize);
      chart.dispose();
      chartRef.current = null;
    };
  }, []);

  // notMerge: series come and go between filters, so replace rather than merge.
  useEffect(() => {
    chartRef.current?.setOption(option, true);
  }, [option]);

  return <div ref={chartEl} style={{ width: '100%', height }} />;
}
