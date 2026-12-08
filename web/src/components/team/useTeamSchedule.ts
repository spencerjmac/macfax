'use client';

import { useEffect, useState } from 'react';
import { fetchTeamSchedule } from '@/lib/api';
import type { TeamScheduleData } from './upcoming';

/** The team's schedule API answer for a season. `data` is null while loading and after a failure. */
export function useTeamSchedule(teamId: string, season: number | undefined) {
  // The result carries the team and season it answers, so a change of either reads as loading.
  const key = `${teamId}|${season}`;
  const [fetched, setFetched] = useState<{ key: string; data: TeamScheduleData | null } | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      let data: TeamScheduleData | null = null;
      try {
        const response = await fetchTeamSchedule(teamId, season);
        if (!response.ok) throw new Error(response.statusText);
        data = (await response.json()) as TeamScheduleData;
      } catch (error) {
        console.error('Failed to fetch the schedule:', error);
      }
      if (!cancelled) setFetched({ key, data });
    })();
    return () => { cancelled = true; };
  }, [key, teamId, season]);

  const ready = fetched?.key === key;
  return { data: ready ? fetched.data : null, loading: !ready, failed: ready && fetched.data === null };
}
