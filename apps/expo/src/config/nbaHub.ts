import { BookOpen, Gauge, ScatterChart, Trophy, Users } from '@/src/components/ui/icons';

import { webTarget as web, withoutHiddenTools, type HubConfig } from '@/src/config/hubTypes';
import type { LinkTarget } from '@/src/lib/links';

/**
 * Content for the NBA Home screen. Copy is taken from NBA_CONFIG in
 * web/src/app/nba/page.tsx. Links differ: only Rankings exists in the app so
 * far, so every other tool, and every team, opens its page on the website.
 */

// The Rankings tab opens on the view in its `view` param.
const RANKINGS: LinkTarget = { kind: 'app', href: { pathname: '/ratings', params: { view: 'teams' } } };
const PLAYER_RANKINGS: LinkTarget = { kind: 'app', href: { pathname: '/ratings', params: { view: 'players' } } };

const NBA_HUB_ALL: HubConfig = {
  label: 'NBA',
  title: 'NBA',
  teamCount: 30,
  lede: "Adjusted efficiency, roster value, and development curves applied to all 30 NBA franchises — built to show what teams actually project to, not just what they've done so far.",
  rankingsTarget: RANKINGS,
  secondaryCta: 'Visualizations',
  secondaryCtaTarget: web('/nba/viz'),
  allVizTarget: web('/nba/viz'),
  teamTarget: (teamId) => web(`/nba/team/${teamId}`),
  showMyTeams: false,
  tools: [
    { icon: Trophy, title: 'Team Ratings', body: 'Net-rating table for all 30 teams with offense and defense splits, sortable by any column.', target: RANKINGS },
    { icon: Users, title: 'Player Ratings', body: 'Player leaderboards across MPR impact and traditional production, by season and season type.', target: PLAYER_RANKINGS },
    { icon: ScatterChart, title: 'Visualizations', body: 'Efficiency Landscape and team-trend charts built on the NBA model.', target: web('/nba/viz') },
    { icon: Gauge, title: 'Model Health', body: 'Calibration and accuracy for the NBA model this season.', target: web('/nba/model-health') },
    // Web marks this one "Soon"; it is a hidden route, so it is dropped below.
    { icon: Users, title: 'Player Compare', body: 'Side-by-side player comparison across impact metrics.', target: web('/nba/compare') },
    { icon: BookOpen, title: 'Glossary', body: 'Definitions for every NBA metric — impact, efficiency, and pace.', target: web('/ncaa/glossary') },
  ],
  viz: [
    { art: 'landscape', kick: 'Big picture', title: 'Efficiency Landscape', body: 'All 30 teams on one offense-vs-defense plane — contenders separate from the pack.', target: { kind: 'app', href: '/viz/landscape' } },
    { art: 'crystal', kick: 'Forecast', title: 'Crystal Ball', body: "Win-probability curves for tonight's slate.", target: { kind: 'app', href: '/viz/crystal-ball' } },
    { art: 'trapezoid', kick: 'Efficiency', title: 'Team Trends', body: "Rolling net-rating over the season — who's heating up and who's sliding.", target: web('/nba/viz') },
  ],
};

export const NBA_HUB: HubConfig = {
  ...NBA_HUB_ALL,
  tools: withoutHiddenTools(NBA_HUB_ALL.tools),
};
