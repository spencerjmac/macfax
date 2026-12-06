import { Text, View } from 'react-native';

import type { LandscapeTeam, LandscapeTier } from '@/src/charts/landscapeTypes';
import LandscapeChartDom from '@/src/charts/LandscapeChartDom';
import { palette } from '@/src/theme/tokens';

const CHART_HEIGHT = 460;

interface LandscapeChartProps {
  teams: LandscapeTeam[];
  tiers: LandscapeTier[];
  /** Opens a team: called with its slug when a tooltip's "Open team" link is tapped. */
  onTeamPress: (slug: string) => Promise<void>;
}

/**
 * The efficiency landscape: a fixed-height chart plus the tier legend. The
 * screen builds the data and passes it in; the chart itself is a DOM component.
 */
export function LandscapeChart({ teams, tiers, onTeamPress }: LandscapeChartProps) {
  return (
    <View>
      <View style={{ height: CHART_HEIGHT }} className="overflow-hidden rounded-lg border border-ink-line bg-ink-2">
        <LandscapeChartDom
          teams={teams}
          tiers={tiers}
          dotColor="#ED713A"
          ringColor={palette.brand}
          height={CHART_HEIGHT}
          onTeamPress={onTeamPress}
          dom={{ style: { height: CHART_HEIGHT }, scrollEnabled: false }}
        />
      </View>
      <Text className="mt-2 font-sans text-xs text-ink-fg2">Tap a team, then Open team. Pinch to zoom; Reset returns to the full view.</Text>
      <View className="mt-3 flex-row flex-wrap gap-x-5 gap-y-2">
        {tiers.map((tier) => (
          <View key={tier.label} className="flex-row items-center gap-2">
            <View
              style={{
                width: 24,
                borderTopWidth: tier.width,
                borderTopColor: tier.color,
                borderStyle: tier.dashed ? 'dashed' : 'solid',
              }}
            />
            <Text className="font-sans text-xs text-ink-fg">{tier.label}</Text>
          </View>
        ))}
      </View>
    </View>
  );
}
