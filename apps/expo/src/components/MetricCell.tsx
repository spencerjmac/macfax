import type { Better, MetricFormat } from '@macfax/core/lib/metricMetadata';
import { heatStyleFromPercentile, type RankData } from '@macfax/core/lib/rankingUtils';
import { Text, View } from 'react-native';

import { formatMetricValue } from '@/src/lib/format';

interface MetricCellProps {
  value: number | null | undefined;
  format: MetricFormat;
  better: Better;
  /** Color the cell by the value's percentile (core's teal/slate heat scale). */
  heatmap?: boolean;
  /** Show the small rank beside the value. */
  showRank?: boolean;
  /** This value's rank and percentile among all teams. */
  rankData?: RankData;
}

/** A ratings-table metric cell: the value, its small rank, and the heat background. Shared by the NCAA and NBA tables. */
export function MetricCell({ value, format, better, heatmap, showRank, rankData }: MetricCellProps) {
  if (value == null) return <Text className="px-2 font-mono text-sm text-ink-fg2">-</Text>;
  const heat = heatmap ? heatStyleFromPercentile(rankData?.percentile ?? null, better, 'dark').background : undefined;
  return (
    <View style={heat ? { backgroundColor: heat } : undefined} className="flex-row items-start rounded px-2 py-1">
      <Text className="font-mono text-sm text-text-onDark">{formatMetricValue(value, format)}</Text>
      {showRank && rankData?.rank ? (
        <Text className={`ml-0.5 font-sans-medium text-[9px] ${heat ? 'text-ink-fg' : 'text-ink-fg2'}`}>{rankData.rank}</Text>
      ) : null}
    </View>
  );
}
