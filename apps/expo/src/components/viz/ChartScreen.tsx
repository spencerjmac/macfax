import { Text, View } from 'react-native';

import { Container, ScrollScreen } from '@/src/components/ui/Screen';
import { ChartLegend } from '@/src/components/viz/ChartLegend';
import { ChartTeamCard, type TeamCardData } from '@/src/components/viz/ChartTeamCard';
import type { LegendItem } from '@/src/lib/vizSummary';

interface ChartScreenProps {
  /** Season picker and label. */
  season: React.ReactNode;
  /** The strict team filter, or null for a chart with none. */
  filter?: React.ReactNode;
  search: React.ReactNode;
  /** One line computed from the visible teams, or null when there are none. */
  takeaway: string | null;
  chart: React.ReactNode;
  /** A load error with Retry, shown under the chart. */
  error?: React.ReactNode;
  /** The picked team's card, or null for the hint line. */
  card: { team: TeamCardData; opensWebsite: boolean; onOpen: () => void; onClose: () => void } | null;
  legend: LegendItem[];
  /** One line on how to read the chart. */
  caption: string;
}

/**
 * The one layout of the Landscape, Trapezoid and Luck screens, top to bottom:
 * season, filter, search, takeaway, legend chips, chart, card, caption. The chart
 * slot is always rendered, so its WebView mounts once for the screen.
 */
export function ChartScreen({ season, filter, search, takeaway, chart, error, card, legend, caption }: ChartScreenProps) {
  return (
    <ScrollScreen>
      <Container className="gap-4 py-6">
        <View className="flex-row flex-wrap items-center gap-3">{season}</View>
        {filter}
        {search}
        <View className="gap-2">
          {takeaway ? (
            <Text numberOfLines={3} className="font-sans-medium text-sm leading-5 text-text-onDark">
              {takeaway}
            </Text>
          ) : null}
          {legend.length > 0 ? <ChartLegend items={legend} /> : null}
          {chart}
        </View>
        {error}
        {card ? (
          <ChartTeamCard team={card.team} opensWebsite={card.opensWebsite} onOpen={card.onOpen} onClose={card.onClose} />
        ) : (
          <Text className="font-sans text-xs text-ink-fg2">Tap a team, or search for one, to see its numbers.</Text>
        )}
        <Text className="font-sans text-xs leading-5 text-ink-fg2">{caption}</Text>
      </Container>
    </ScrollScreen>
  );
}
