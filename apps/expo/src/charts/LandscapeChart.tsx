import { memo } from 'react';
import { View } from 'react-native';

import { ChartFrame, type ChartStatus } from '@/src/charts/ChartFrame';
import LandscapeChartDom from '@/src/charts/LandscapeChartDom';
import type { LandscapeTeam, LandscapeTier } from '@/src/charts/landscapeTypes';
import { palette } from '@/src/theme/tokens';
import { useDomTrace } from '@/src/lib/domTrace';

const CHART_HEIGHT = 460;
// One object for the life of the app: a new `dom` object each render makes Expo re-send every prop to the WebView.
const DOM_PROPS = { style: { height: CHART_HEIGHT }, scrollEnabled: false } as const;
const DOT_COLOR = '#ED713A';

interface LandscapeChartProps {
  teams: LandscapeTeam[];
  tiers: LandscapeTier[];
  highlightSlug: string | null;
  status: ChartStatus;
  /** Called with the team slug when a team is tapped. Must be stable (useCallback). */
  onTeamPress: (slug: string) => Promise<void>;
}

/**
 * The efficiency landscape: a fixed-height chart (the legend is under it, in ChartScreen).
 * Memoized, and the DOM component is rendered on every path, so the WebView
 * mounts once per screen and only receives new data.
 */
export const LandscapeChart = memo(function LandscapeChart({ teams, tiers, highlightSlug, status, onTeamPress }: LandscapeChartProps) {
  useDomTrace('landscape', { teams, tiers, highlightSlug, status, onTeamPress });
  return (
    <View>
      <ChartFrame height={CHART_HEIGHT} status={status}>
        <LandscapeChartDom
          teams={teams}
          tiers={tiers}
          dotColor={DOT_COLOR}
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
