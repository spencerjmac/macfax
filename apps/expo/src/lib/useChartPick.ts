import { useCallback, useState } from 'react';

type Pick = { slug: string; via: 'tap' | 'search' };

/**
 * The team picked on a chart, by tapping it or by search. A searched team is
 * the one exception to the strict filter: it is drawn even if the filter hides
 * it. A tapped team is always one that was drawn, so if a filter change then
 * hides it, the pick is dropped (computed on read, no extra render).
 *
 * `fromTap` is stable for the screen's life: the memoized chart must not see a
 * new callback each render (each render of the DOM wrapper is a bridge call).
 */
export function useChartPick(isInFilter: (slug: string) => boolean) {
  const [pick, setPick] = useState<Pick | null>(null);
  const fromTap = useCallback(async (slug: string) => setPick({ slug, via: 'tap' }), []);
  const fromSearch = useCallback((slug: string) => setPick({ slug, via: 'search' }), []);
  const clear = useCallback(() => setPick(null), []);
  const slug = pick && (pick.via === 'search' || isInFilter(pick.slug)) ? pick.slug : null;
  return { slug, fromTap, fromSearch, clear };
}
