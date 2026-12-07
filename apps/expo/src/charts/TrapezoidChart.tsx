import { memo } from 'react';
import { View } from 'react-native';

import { ChartFrame, type ChartStatus } from '@/src/charts/ChartFrame';
import TrapezoidChartDom from '@/src/charts/TrapezoidChartDom';
import type { TrapezoidPoint, TrapezoidShape } from '@/src/charts/trapezoidOption';
import { palette } from '@/src/theme/tokens';
import { useDomTrace } from '@/src/lib/domTrace';

const CHART_HEIGHT = 460;
// One object for the life of the app: a new `dom` object each render makes Expo re-send every prop to the WebView.
const DOM_PROPS = { style: { height: CHART_HEIGHT }, scrollEnabled: false } as const;

interface TrapezoidChartProps {
  teams: TrapezoidPoint[];
  shape: TrapezoidShape;
  averages: { tempo: number; em: number };
  highlightSlug: string | null;
  status: ChartStatus;
  /** Called with the team slug when a team is tapped. Must be stable (useCallback). */
  onTeamPress: (slug: string) => Promise<void>;
}

/** The Trapezoid of Excellence: a fixed-height chart (the legend is under it, in ChartScreen). Memoized; the WebView mounts once per screen. */
export const TrapezoidChart = memo(function TrapezoidChart({ teams, shape, averages, highlightSlug, status, onTeamPress }: TrapezoidChartProps) {
  useDomTrace('trapezoid', { teams, shape, averages, highlightSlug, status, onTeamPress });
  return (
    <View>
      <ChartFrame height={CHART_HEIGHT} status={status}>
        <TrapezoidChartDom
          teams={teams}
          shape={shape}
          averages={averages}
          ringColor={palette.brand}
          highlightSlug={highlightSlug}
          height={CHART_HEIGHT}
          onTeamPress={onTeamPress}
          dom={DOM_PROPS}
        />
      </ChartFrame>
    </View>
  );
});
