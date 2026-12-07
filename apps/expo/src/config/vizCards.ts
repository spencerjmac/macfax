import { webTarget as web, withoutHiddenTargets } from '@/src/config/hubTypes';
import type { LinkTarget } from '@/src/lib/links';

/**
 * The Viz tab's cards, per sport. Copy is taken from the web viz hubs
 * (web/src/app/ncaa/viz/page.tsx and web/src/app/nba/viz/page.tsx). The app
 * has the Efficiency Landscape, Trapezoid, Crystal Ball, Cinderella Index and
 * Luck Chart; the other charts open the website. Cards whose
 * page is hidden are dropped, as on the website.
 */

export type VizArtKind = 'trapezoid' | 'landscape' | 'crystal' | 'generic';

export interface VizCard {
  kicker: string;
  title: string;
  body: string;
  art: VizArtKind;
  /** The chart's page: a screen in the app, or the website. */
  target: LinkTarget;
  /** Shown on the card's date line. */
  date: string;
}

const LANDSCAPE: LinkTarget = { kind: 'app', href: '/viz/landscape' };
const TRAPEZOID: LinkTarget = { kind: 'app', href: '/viz/trapezoid' };
const CRYSTAL_BALL: LinkTarget = { kind: 'app', href: '/viz/crystal-ball' };
const CINDERELLA: LinkTarget = { kind: 'app', href: '/viz/cinderella' };
const LUCK_CHART: LinkTarget = { kind: 'app', href: '/viz/luck-chart' };

export const NCAA_VIZ_CARDS: VizCard[] = withoutHiddenTargets<VizCard>([
  // The website's featured chart, above its grid; first here.
  {
    kicker: 'Efficiency',
    title: 'Trapezoid of Excellence',
    body: 'Plots every D-I team by adjusted tempo and AdjEM against a season-calibrated contender zone, showing which efficiency-tempo profiles resemble deep-run teams.',
    art: 'trapezoid',
    target: TRAPEZOID,
    date: 'Updated daily',
  },
  {
    kicker: 'Efficiency',
    title: 'Efficiency Landscape',
    body: 'Maps every D-I team by adjusted offense and defense with championship tier lines, separating balanced contenders from offense-first, defense-first, and lower-tier profiles.',
    art: 'landscape',
    target: LANDSCAPE,
    date: 'Updated daily',
  },
  {
    kicker: 'Forecast',
    title: 'Crystal Ball',
    body: 'Scores every D-I team against 15 historical championship benchmarks across efficiency, four factors, resume, shooting, and poll signals to rank contender profiles.',
    art: 'crystal',
    target: CRYSTAL_BALL,
    date: 'Updated daily',
  },
  {
    kicker: 'Bracket',
    title: 'Cinderella Index',
    body: 'Identifies underseeded upset threats using five pillars: team strength, defense, possession control, variance, and resume legitimacy.',
    art: 'generic',
    target: CINDERELLA,
    date: 'Updated daily',
  },
  // Hidden on the website, so dropped here too.
  {
    kicker: 'Bracket',
    title: 'Bracket Simulator',
    body: "Monte Carlo tournament simulations for all 68 bracket teams, showing each team's path odds from Sweet 16 through national champion.",
    art: 'generic',
    target: web('/ncaa/viz/bracket'),
    date: 'Updated daily',
  },
  {
    kicker: 'Custom',
    title: 'Viz Builder',
    body: 'Build custom team scatterplots from any two MacFax stats, with regression, zooming, and conference coloring.',
    art: 'generic',
    target: web('/ncaa/viz/builder'),
    date: 'Updated daily',
  },
]);

export const NBA_VIZ_CARDS: VizCard[] = withoutHiddenTargets<VizCard>([
  {
    kicker: 'Efficiency',
    title: 'Efficiency Landscape',
    body: 'All 30 teams plotted by Adj Off vs Adj Def, with three tier lines — Champion (top 7), Contender (top 10) and Playoff (top 15) — set from where champions, conference finalists and playoff teams ranked since 2005.',
    art: 'landscape',
    target: LANDSCAPE,
    date: 'Updated daily',
  },
  {
    kicker: 'Forecast',
    title: 'Crystal Ball',
    body: 'Every team scored against backtested championship benchmarks drawn from 10 seasons of NBA history.',
    art: 'crystal',
    target: CRYSTAL_BALL,
    date: 'Updated daily',
  },
  {
    kicker: 'Efficiency',
    title: 'Luck Chart',
    body: 'Net rating vs. wins above expected — which teams are over- or under-performing their point differential.',
    art: 'generic',
    target: LUCK_CHART,
    date: 'Updated daily',
  },
]);
