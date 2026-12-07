import type { LucideIcon } from '@/src/components/ui/icons';
import { isHiddenRoute } from '@macfax/core/lib/hiddenRoutes';

import type { LinkTarget } from '@/src/lib/links';

/** What a sport's Home screen shows. One config per sport (ncaaHub.ts, nbaHub.ts), rendered by SportHub. */

export interface HubTool {
  icon: LucideIcon;
  title: string;
  body: string;
  target: LinkTarget;
}

export interface HubViz {
  art: 'trapezoid' | 'landscape' | 'crystal';
  kick: string;
  title: string;
  body: string;
  target: LinkTarget;
}

export interface HubConfig {
  label: string;
  /** Small line above the title; left out when the website's hub has none. */
  eyebrow?: string;
  title: string;
  teamCount: number;
  lede: string;
  rankingsTarget: LinkTarget;
  secondaryCta: string;
  secondaryCtaTarget: LinkTarget;
  allVizTarget: LinkTarget;
  /** Where tapping a team goes: the app's team screen if the sport has one, otherwise the website. */
  teamTarget: (teamId: string) => LinkTarget;
  /** Show the My Teams section. Starred teams are NCAA-only for now. */
  showMyTeams: boolean;
  tools: HubTool[];
  viz: HubViz[];
}

export const webTarget = (path: string): LinkTarget => ({ kind: 'web', path });

/** Drop items whose website target is a hidden page (packages/core/src/config/hidden-routes.json). */
export function withoutHiddenTargets<T extends { target: LinkTarget }>(items: T[]): T[] {
  return items.filter((item) => item.target.kind !== 'web' || !isHiddenRoute(item.target.path));
}

/** Web-only tools whose page is hidden are dropped. */
export function withoutHiddenTools(tools: HubTool[]): HubTool[] {
  return withoutHiddenTargets(tools);
}
