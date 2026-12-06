import { useMemo } from 'react';

import { CHART_LOADING, CHART_READY, type ChartStatus } from '@/src/charts/ChartFrame';
import type { AsyncResult } from '@/src/lib/useAsync';
import { useLastDefined } from '@/src/lib/useLastDefined';

/**
 * For a screen with a DOM chart: the latest loaded data (kept while the next
 * request loads, so the chart is never emptied or unmounted), and a stable
 * status for the layer over the chart. Status objects are reused, so the
 * memoized chart wrapper only re-renders when something changed.
 */
export function useChartData<T>(
  state: AsyncResult<T>,
  isEmpty: (data: T) => boolean,
  texts: { error: string; empty: string },
): { data: T | null; status: ChartStatus } {
  const data = useLastDefined<T | null>(state.status === 'ready' ? state.data : undefined, null);
  const kind =
    state.status === 'loading' ? 'loading' : state.status === 'error' ? 'error' : isEmpty(state.data) ? 'empty' : 'ready';
  const status = useMemo<ChartStatus>(() => {
    if (kind === 'loading') return CHART_LOADING;
    if (kind === 'ready') return CHART_READY;
    return { kind: 'message', text: kind === 'error' ? texts.error : texts.empty };
  }, [kind, texts.error, texts.empty]);
  return { data, status };
}
