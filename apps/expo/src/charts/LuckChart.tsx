import { Text, View } from 'react-native';

import LuckChartDom from '@/src/charts/LuckChartDom';
import type { LuckPoint } from '@/src/charts/luckOption';

const CHART_HEIGHT = 460;

interface LuckChartProps {
  teams: LuckPoint[];
  leagueAvgNet: number;
  onTeamPress: (slug: string) => Promise<void>;
}

/** The NBA Luck chart: a fixed-height chart plus a note. The screen builds the data. */
export function LuckChart({ teams, leagueAvgNet, onTeamPress }: LuckChartProps) {
  return (
    <View>
      <View style={{ height: CHART_HEIGHT }} className="overflow-hidden rounded-lg border border-ink-line bg-ink-2">
        <LuckChartDom
          teams={teams}
          leagueAvgNet={leagueAvgNet}
          height={CHART_HEIGHT}
          onTeamPress={onTeamPress}
          dom={{ style: { height: CHART_HEIGHT }, scrollEnabled: false }}
        />
      </View>
      <Text className="mt-2 font-sans text-xs text-ink-fg2">Tap a team, then Open team. Pinch to zoom; Reset returns to the full view.</Text>
    </View>
  );
}
