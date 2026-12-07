import { useMemo } from 'react';

import type { PickerOption } from '@/src/components/OptionPicker';
import { fetchConferences } from '@/src/lib/api';
import { useAsync } from '@/src/lib/useAsync';

/** NCAA conferences for a season as picker options, sorted by name. Empty until loaded (or when `enabled` is false). */
export function useConferenceOptions(season: number | undefined, enabled = true): PickerOption[] {
  const conferences = useAsync(() => (enabled ? fetchConferences(season) : Promise.resolve([])), [season, enabled]);
  const list = conferences.status === 'ready' ? conferences.data : null;
  return useMemo(
    () => (list ? [...list].sort((a, b) => a.name.localeCompare(b.name)).map((c) => ({ id: c.code, label: c.name })) : []),
    [list],
  );
}
