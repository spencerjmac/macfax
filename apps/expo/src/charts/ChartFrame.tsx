import { ActivityIndicator, Text, View } from 'react-native';

import { palette } from '@/src/theme/tokens';

/** What to show over the chart: nothing, a spinner, or a message. */
export type ChartStatus = { kind: 'ready' } | { kind: 'loading' } | { kind: 'message'; text: string };

export const CHART_READY: ChartStatus = { kind: 'ready' };
export const CHART_LOADING: ChartStatus = { kind: 'loading' };
/** A filter that keeps no teams. */
export const CHART_NO_TEAMS: ChartStatus = { kind: 'message', text: 'No teams match this filter.' };

/** The status to show: a loaded chart whose filter keeps no teams (and no searched team) shows the empty state. */
export function withEmptyFilter(status: ChartStatus, drawnCount: number): ChartStatus {
  return status.kind === 'ready' && drawnCount === 0 ? CHART_NO_TEAMS : status;
}

/**
 * The bordered box a DOM chart sits in, with a status layer on top. The chart
 * stays mounted under the layer, so loading a new season or filter never
 * unmounts the WebView; the layer only covers it.
 */
export function ChartFrame({ height, status, children }: { height: number; status: ChartStatus; children: React.ReactNode }) {
  return (
    <View style={{ height }} className="overflow-hidden rounded-lg border border-ink-line bg-ink-2">
      {children}
      {status.kind !== 'ready' ? (
        <View pointerEvents="none" className="absolute inset-0 items-center justify-center bg-ink-2/70">
          {status.kind === 'loading' ? (
            <ActivityIndicator color={palette.brand2} />
          ) : (
            <Text className="px-6 text-center font-sans text-sm text-ink-fg">{status.text}</Text>
          )}
        </View>
      ) : null}
    </View>
  );
}
