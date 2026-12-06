import { Text, View } from 'react-native';

import TrapezoidChartDom from '@/src/charts/TrapezoidChartDom';
import type { TrapezoidPoint, TrapezoidShape } from '@/src/charts/trapezoidOption';

const CHART_HEIGHT = 460;

interface TrapezoidChartProps {
  teams: TrapezoidPoint[];
  shape: TrapezoidShape;
  averages: { tempo: number; em: number };
  onTeamPress: (slug: string) => Promise<void>;
}

/** The Trapezoid of Excellence: a fixed-height chart plus a short key. The screen builds the data. */
export function TrapezoidChart({ teams, shape, averages, onTeamPress }: TrapezoidChartProps) {
  return (
    <View>
      <View style={{ height: CHART_HEIGHT }} className="overflow-hidden rounded-lg border border-ink-line bg-ink-2">
        <TrapezoidChartDom
          teams={teams}
          shape={shape}
          averages={averages}
          height={CHART_HEIGHT}
          onTeamPress={onTeamPress}
          dom={{ style: { height: CHART_HEIGHT }, scrollEnabled: false }}
        />
      </View>
      <Text className="mt-2 font-sans text-xs text-ink-fg2">Tap a team, then Open team. Pinch to zoom; Reset returns to the full view.</Text>
      <View className="mt-3 flex-row flex-wrap gap-x-5 gap-y-2">
        <View className="flex-row items-center gap-2">
          <View style={{ width: 24, borderTopWidth: 3, borderTopColor: '#ff6b6b' }} />
          <Text className="font-sans text-xs text-ink-fg">Trapezoid (contender zone)</Text>
        </View>
        <View className="flex-row items-center gap-2">
          <View style={{ width: 24, borderTopWidth: 1, borderTopColor: '#8d9bb5', borderStyle: 'dashed' }} />
          <Text className="font-sans text-xs text-ink-fg">D-I average</Text>
        </View>
      </View>
    </View>
  );
}
