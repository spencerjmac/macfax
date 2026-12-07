import { memo } from 'react';

import { ChartFrame, type ChartStatus } from '@/src/charts/ChartFrame';
import LuckChartDom from '@/src/charts/LuckChartDom';
import type { LuckPoint } from '@/src/charts/luckOption';
import { useDomTrace } from '@/src/lib/domTrace';

const CHART_HEIGHT = 460;
// One object for the life of the app: a new `dom` object each render makes Expo re-send every prop to the WebView.
const DOM_PROPS = { style: { height: CHART_HEIGHT }, scrollEnabled: false } as const;

interface LuckChartProps {
  teams: LuckPoint[];
  leagueAvgNet: number;
  highlightSlug: string | null;
  status: ChartStatus;
  /** Called with the team slug when a team is tapped. Must be stable (useCallback). */
  onTeamPress: (slug: string) => Promise<void>;
}

/** The NBA Luck chart in its frame. Memoized; the WebView mounts once per screen. */
export const LuckChart = memo(function LuckChart({ teams, leagueAvgNet, highlightSlug, status, onTeamPress }: LuckChartProps) {
  useDomTrace('luck', { teams, leagueAvgNet, highlightSlug, status, onTeamPress });
  return (
    <ChartFrame height={CHART_HEIGHT} status={status}>
      <LuckChartDom
        teams={teams}
        leagueAvgNet={leagueAvgNet}
        highlightSlug={highlightSlug}
        height={CHART_HEIGHT}
        onTeamPress={onTeamPress}
        dom={DOM_PROPS}
      />
    </ChartFrame>
  );
});
