import type { Better, MetricFormat } from '@macfax/core/lib/metricMetadata';
import { heatStyleFromPercentile, type RankData } from '@macfax/core/lib/rankingUtils';
import { Text, View } from 'react-native';

import { formatMetricValue } from '@/src/lib/format';

/** How the value is written: a team-table format name, or a function (the player tables have their own formats). */
type FormatProps = { format: MetricFormat; formatValue?: never } | { format?: never; formatValue: (value: number) => string };

type MetricCellProps = FormatProps & {
  value: number | null | undefined;
  better: Better;
  /** Color the cell by the value's percentile (core's teal/slate heat scale). */
  heatmap?: boolean;
  /** Show the small rank beside the value. */
  showRank?: boolean;
  /** Show the rank only up to this number; heat still covers every value. */
  maxRank?: number;
  /** This value's rank and percentile among all teams (or players). */
  rankData?: RankData;
  /** Small element after the rank, such as a † footnote mark. */
  marker?: React.ReactNode;
};

/** A ratings-table metric cell: the value, its small rank, and the heat background. Shared by the team and player tables. */
export function MetricCell({ value, format, formatValue, better, heatmap, showRank, maxRank, rankData, marker }: MetricCellProps) {
  if (value == null) return <Text className="px-2 font-mono text-sm text-ink-fg2">-</Text>;
  const heat = heatmap ? heatStyleFromPercentile(rankData?.percentile ?? null, better, 'dark').background : undefined;
  const rank = rankData?.rank;
  const rankShown = showRank && rank && (maxRank == null || rank <= maxRank);
  return (
    <View style={heat ? { backgroundColor: heat } : undefined} className="flex-row items-start rounded px-2 py-1">
      <Text className="font-mono text-sm text-text-onDark">{formatValue ? formatValue(value) : formatMetricValue(value, format)}</Text>
      {rankShown ? <Text className={`ml-0.5 font-sans-medium text-[9px] ${heat ? 'text-ink-fg' : 'text-ink-fg2'}`}>{rank}</Text> : null}
      {marker}
    </View>
  );
}
