// Tabs of the NCAA player table (/ncaa/players and a team's Players tab).
//
// Four Factors is the Four Factor Impact view (FFII and the impact components): every number in it is RAPM,
// built on lineups. 2020-2024 have no substitutions, so the API serves those fields as null
// (backend/api/pre_lineup_mpr.py) and the tab is not offered there.

export type PlayerTabId = 'traditional' | 'impact' | 'advanced' | 'fourfactors';

const TAB_LABELS: Record<PlayerTabId, string> = {
  impact: 'Impact',
  traditional: 'Traditional',
  advanced: 'Advanced',
  fourfactors: 'Four Factors',
};

export interface PlayerTabState {
  /** Advanced rates exist for this season */
  hasAdvanced: boolean;
  /** 2020-2024: lineup-based numbers (Four Factor Impact) are not available */
  boxMpr: boolean;
}

/** The tabs offered, in order. */
export function playerTableTabs({ hasAdvanced, boxMpr }: PlayerTabState): Array<{ id: PlayerTabId; label: string }> {
  const ids: PlayerTabId[] = ['impact', 'traditional'];
  if (hasAdvanced) ids.push('advanced');
  if (!boxMpr) ids.push('fourfactors');
  return ids.map((id) => ({ id, label: TAB_LABELS[id] }));
}

/** The tab to show after a season change: the current one while it is still offered, else Impact (or Traditional with no MPR). */
export function tabAfterSeasonChange(tab: PlayerTabId, state: PlayerTabState & { hasBpr: boolean }): PlayerTabId {
  if (playerTableTabs(state).some((t) => t.id === tab)) return tab;
  return state.hasBpr ? 'impact' : 'traditional';
}
