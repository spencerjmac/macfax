import type { LandscapeTeam, LandscapeTier } from '@/src/charts/landscapeTypes';
import type { LuckPoint, LuckQuadrant } from '@/src/charts/luckOption';
import { QUADRANT_COLORS, QUADRANT_LABELS } from '@/src/charts/luckOption';
import type { TrapezoidPoint } from '@/src/charts/trapezoidOption';

/** One legend entry: a line or swatch, its name, and how many visible teams it covers. */
export interface LegendItem {
  id: string;
  label: string;
  color: string;
  shape: 'line' | 'dashed' | 'square';
  /** Line thickness. */
  width?: number;
  /** Teams in the current filter that this entry covers; omitted when a count means nothing (an average line). */
  count?: number;
}

/** The one-line takeaway above a chart, and the legend under it. Both come from the teams in the current filter. */
export interface ChartSummary {
  takeaway: string | null;
  legend: LegendItem[];
}

const signed = (v: number, digits = 1) => `${v >= 0 ? '+' : ''}${v.toFixed(digits)}`;
const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

function leaderBy<T>(items: T[], value: (item: T) => number): T | null {
  let best: T | null = null;
  for (const item of items) if (best == null || value(item) > value(best)) best = item;
  return best;
}

/**
 * Landscape: the leader by Adj Net among visible teams, and how many visible
 * teams are on or above each tier line (tiers are nested, so counts grow
 * from the top tier down).
 */
export function landscapeSummary(teams: LandscapeTeam[], tiers: LandscapeTier[], netLabel: string): ChartSummary {
  const visible = teams.filter((t) => t.display !== 'hidden');
  const legend: LegendItem[] = tiers.map((tier) => ({
    id: tier.short,
    label: tier.short,
    color: tier.color,
    shape: tier.dashed ? 'dashed' : 'line',
    width: tier.width,
    count: visible.filter((t) => t.net >= tier.net).length,
  }));
  const leader = leaderBy(visible, (t) => t.net);
  if (!leader) return { takeaway: null, legend };
  const tierText = tiers.map((tier, i) => `${legend[i].count} ${legend[i].count === 1 ? tier.noun.one : tier.noun.many}`).join(', ');
  return { takeaway: `${leader.name} leads at ${signed(leader.net)} ${netLabel}. On or above the lines: ${tierText}.`, legend };
}

/** Trapezoid: the leader by AdjEM among visible teams, and how many of them are inside the trapezoid. */
export function trapezoidSummary(teams: TrapezoidPoint[]): ChartSummary {
  const visible = teams.filter((t) => t.display !== 'hidden');
  const inside = visible.filter((t) => t.inside).length;
  const legend: LegendItem[] = [
    { id: 'trapezoid', label: 'Inside the trapezoid', color: '#ff6b6b', shape: 'line', width: 3, count: inside },
    { id: 'average', label: 'D-I average', color: '#8d9bb5', shape: 'dashed', width: 1 },
  ];
  const leader = leaderBy(visible, (t) => t.em);
  if (!leader) return { takeaway: null, legend };
  return {
    takeaway: `${leader.name} leads at ${signed(leader.em)} AdjEM. ${inside} of ${plural(visible.length, 'team')} inside the trapezoid.`,
    legend,
  };
}

const QUADRANT_ORDER: LuckQuadrant[] = ['hot', 'overachieving', 'hidden_value', 'struggling'];

/** Luck: the team furthest above its expected wins, and how many visible teams sit in each quadrant. */
export function luckSummary(teams: LuckPoint[]): ChartSummary {
  const legend: LegendItem[] = QUADRANT_ORDER.map((q) => ({
    id: q,
    label: QUADRANT_LABELS[q],
    color: QUADRANT_COLORS[q],
    shape: 'square',
    count: teams.filter((t) => t.quadrant === q).length,
  }));
  const luckiest = leaderBy(teams, (t) => t.winsAboveExpected);
  if (!luckiest) return { takeaway: null, legend };
  const hot = legend[0].count ?? 0;
  return {
    takeaway: `${luckiest.name} is furthest above expectation at ${signed(luckiest.winsAboveExpected)} wins. ${hot} ${hot === 1 ? 'team is' : 'teams are'} running hot.`,
    legend,
  };
}
