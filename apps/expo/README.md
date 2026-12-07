# Macfax (Expo)

The Macfax mobile and web client, built with Expo SDK 58 and Expo Router. It is a
separate app from `web/` (the Next.js site) and shares pure TypeScript code with
it through `packages/core`, imported as `@macfax/core/*`.

There are no npm workspaces: this folder has its own `package.json` and lockfile.
Run every command below from `apps/expo`.

## Running

```bash
npm install

# Web, against local Django on port 8000
EXPO_PUBLIC_API_BASE_URL=http://localhost:8000 npx expo start --web

# Phones on the same LAN (scan the QR code with Expo Go)
npx expo start

# Phones on another network
npx expo start --tunnel
```

`--tunnel` needs `@expo/ngrok`, which is not a dependency of this app. Expo's
docs install it with `npm i -g @expo/ngrok`.

## Expo Go and SDK 58

This app is on SDK 58. Expo Go only opens projects whose SDK matches the Expo Go
build on the phone, so check that the installed Expo Go supports SDK 58 before a
phone test. SDK 54 was dropped because the Expo Go build in use no longer
supported it.

## API base URL

- `EXPO_PUBLIC_API_BASE_URL` sets the API host. When it is unset, the app falls
  back to `https://macfax.usu.edu`.
- Do not create a `.env.local` pointing at `localhost`. It would apply to every
  platform, and on a phone `localhost` is the phone itself. Pass the variable
  inline for web development, as shown above.
- `EXPO_PUBLIC_` values are embedded in the JavaScript bundle. Never put secrets
  in them.
- `.env.example` documents the variable. Expo does not load it.
- After changing an `EXPO_PUBLIC_` value, add `--clear` to the next
  `expo export` (and to `expo start` if the old value seems to stick). Metro's
  cache otherwise keeps the value from the previous build.
- The production website sends no CORS headers for other origins, so the web
  build can only load data from a host that allows its origin (local Django
  with `http://localhost:8081` allowed). Phones are not affected.

## Checks

```bash
npx expo customize tsconfig.json    # regenerates route types in .expo/types after adding a screen
npx tsc --noEmit
npx expo lint
npx expo-doctor
npx expo install --check
npx expo export --clear --platform web      # also ios, android
```

`expo export` writes to `dist/`, which is gitignored.

## Screens

| Route | File | What it is |
| --- | --- | --- |
| `/` | `app/(tabs)/index.tsx` | Home: the selected sport's hub (NCAA, NBA) |
| `/ratings` | `app/(tabs)/ratings.tsx` | Rankings tab: Teams \| Players switch (`?view=teams\|players`) for the selected sport |
| `/viz` | `app/(tabs)/viz.tsx` | Viz tab: cards for the selected sport (the website's viz lists, hidden pages dropped) |
| `/viz/landscape` | `app/viz/landscape.tsx` | Efficiency Landscape for the selected sport, with a season picker |
| `/viz/trapezoid` | `app/viz/trapezoid.tsx` | NCAA Trapezoid of Excellence: season, Top 25 / Top 68 / Conference / All, team search and card |
| `/viz/luck-chart` | `app/viz/luck-chart.tsx` | NBA Luck chart: season picker, All / East / West |
| `/viz/crystal-ball` | `app/viz/crystal-ball.tsx` | Crystal Ball for the selected sport (a DataTable; row tap shows the checklist) |
| `/viz/cinderella` | `app/viz/cinderella.tsx` | NCAA Cinderella Index (a DataTable; seed filter; row tap shows the five pillars) |
| `/matchup` | `app/(tabs)/matchup.tsx` | Matchup tab: placeholder |
| `/more` | `app/(tabs)/more.tsx` | More tab: link to Methodology |
| `/methodology` | `app/methodology/index.tsx` | Methodology index |
| `/team/[slug]?season=2025` | `app/team/[slug].tsx` | Team: Overview and Game log tabs |
| `/methodology/[slug]` | `app/methodology/[slug].tsx` | Methodology article |
| `/gate` | `app/gate.tsx` | Developer test bench |

`/gate` exists only in development, or in a build made with
`EXPO_PUBLIC_ENABLE_GATE=1`. Otherwise it redirects to Home.

## Known issues

- **Win-probability data for game 123501.** The curve from
  `/api/games/123501/detail/` (Michigan 69–63 Connecticut) keeps going after
  the final score and ends at 90–87. The website shows the same curve, so it
  is backend data, not the chart. Do not draw a curve whose last point
  disagrees with the game's final score; hide the chart or flag the game.
- **Native behaviour is unverified.** The app has been tested in a web browser
  and bundle-compiled for iOS and Android, but not run on a phone. Unknowns:
  tab bar and safe areas, the season picker modal, keyboard handling, scroll
  smoothness, logo loading, external links, and the chart's WebView.
  `src/charts/experimental/` has never run on a device.
- **Stale `EXPO_PUBLIC_` values.** Metro's cache can keep the value from the
  previous build. Add `--clear` to `expo export` (and to `expo start` if a
  value sticks) after changing one.
- **Not ported yet.** Team page tabs other than Overview and Game log (four
  factors, offense/defense, résumé, charts, players); game pages; the
  rankings four-factor views, conference/tournament filter, pre-tournament
  toggle and player rankings; matchup, outlook, visualizations, glossary and
  model health (these open the website); typeset formulas (shown as LaTeX
  source); Viz charts other than the landscape, Trapezoid, Luck chart, Crystal Ball and Cinderella (they open the website); NBA beyond Home and Rankings (team pages, player pages, Four Factors and
  Traditional tabs, conference filter); player table tabs (Traditional, Advanced,
  Four Factors), conference, position and minutes filters.

## Layout

- `app/` holds the Expo Router screens. `app/(tabs)/` are the bottom tabs;
  everything else pushes on top of them with a back button.
- `src/lib/api.ts` is the only place that talks to the network.
- `src/components/` holds shared components; `src/components/ui/` has the
  header, logo, and loading / error / empty states.
- `src/store/` holds the Redux store (Redux Toolkit). `favoritesSlice.ts` is
  "My Teams": `toggleFavorite`, `removeFavorite` and `clearFavorites` actions
  over a list of starred team ids. `FavoriteButton` on the team screen
  dispatches; Home's My Teams section and the rankings star read it. Use the
  typed `useAppDispatch` / `useAppSelector` from `src/store/hooks.ts`.
  Starred teams are kept on the backend, keyed by an anonymous per-install id
  (`src/lib/deviceId.ts`, not an account): `loadFavorites` fetches them at
  launch (GET `/api/favorites/`), and a listener in `src/store/index.ts` runs
  `saveFavorites` 400 ms after each change (PUT, which replaces the whole
  list). Nothing is saved until a load has succeeded: taps made before then
  (load still running, or failed offline) are recorded in `pendingChanges`
  and replayed on top of the server's list, which is then saved. My Teams
  shows the sync status, with Retry when a request fails.
- **Sports.** `packages/core/src/config/sports.ts` is the sport registry (id,
  label, `apiPrefix`, and a `screens` flag per screen: hub, teamRankings,
  playerRankings, viz, matchup). `sportSlice.ts` holds the selected sport id
  (default `ncaa`), saved to AsyncStorage (`macfax.selectedSport`) and loaded at
  launch; the splash stays up until it is read. The header's sport chip
  (`SportChip`) opens a bottom sheet over the registry. Each tab screen wraps
  its content in `SportGate`, which shows `ComingSoon` when the selected
  sport's flag is false. To port a screen for a sport, build it, then set its
  flag to true in `sports.ts`. NBA has Home and Rankings: its hub reuses `SportHub`
  with `src/config/nbaHub.ts` (copy from web's `NBA_CONFIG`; tools, viz and
  team links open the website), and `NbaRankings` shows the Overview columns of
  web's `NBARankingsTable` with a season picker and a Regular season / Playoffs
  toggle. NBA rows do not open a team page yet, and My Teams stays NCAA-only.
  The Rankings tab also has a Players view for both sports (`PlayerRankings`):
  the default view of web's `NCAAPlayerRankingsTable` / `NBAPlayerRankingsTable`
  (MPR impact with Poss and W.Add, and the box stats where web opens on
  Traditional: a season with no MPR yet, and NBA playoffs), with the "Auto"
  playing-time filter, search, season, and for NBA a regular / playoffs toggle.
  Player rows do not open a page yet.
  The Viz tab lists the sport's visualization cards from `src/config/vizCards.ts`
  (copy from the web viz hubs). Cards for the Efficiency Landscape, Trapezoid, Luck
  chart, Crystal Ball and Cinderella Index open app screens; the others open the
  website. Crystal Ball and Cinderella are `DataTable` + `MetricCell` with web's
  default columns, on the same `/api/viz/` endpoints as the web pages.

  The charts (Landscape, Trapezoid, Luck, and WP on the gate screen) are
  `'use dom'` components with ECharts. The web `TrapezoidChart.tsx` is an unused
  placeholder and `NBALuckChart.tsx` is Recharts, so those two are ported from the
  web pages, not copied. Rules that keep the WebView from remounting (which caused
  `DomWebView.injectJavaScript … unable to find view with tag` on device):
  - Render the chart on every path of the screen, never inside `AsyncView` or any
    loading switch. `src/charts/useChartData.ts` keeps the last loaded data and gives
    a status for `ChartFrame`, which lays a spinner or message over the mounted chart.
  - The native wrapper (`LandscapeChart`, `TrapezoidChart`, `LuckChart`, `WPChart`) is
    `memo`, its `dom` prop is a module constant, callbacks are `useCallback` with no
    changing deps, and data props are memoized. Expo re-sends every prop through
    `injectJavaScript` whenever the wrapper renders, so a needless render is a bridge call.
  - Inside the DOM component, `ChartHost` (and `WPChartDom`) makes one ECharts instance
    and only calls `setOption` when data changes.

  No zoom and no in-chart tooltips, and no `tooltip` key in any chart option (ECharts
  logs "tooltip is used but not imported" for one, because the DOM components do not
  register `TooltipComponent`; only `WPChartDom` does). Landscape, Trapezoid and Luck share
  one layout, `ChartScreen`: season, filter, search, takeaway, legend chips, chart, card
  and a one-line how-to-read caption. The pieces are `ChartFilter`, `TeamSearch`,
  `ChartTeamCard` (the one team card), `ChartLegend` and `ChartFrame`.
  - Filters are strict (`src/lib/chartFilter.ts`): only teams in the filter's set are
    drawn, and a starred team gets a logo and ring only if it is in the set. A searched
    team is the one exception and is drawn even if hidden (`useChartPick`); a tapped team
    is dropped if a filter change hides it. NCAA filters: Landscape Top 25 · Top 100
    (default) · Conference · All; Trapezoid Top 25 · Top 68 (default) · Conference · All.
    Every drawn team is a logo, except in All, where the top 25 and starred teams are
    logos and the rest faint dots. A filter with no teams shows an empty state on the chart.
  - The takeaway above the chart and the counts in the legend come from the teams in the
    filter (`src/lib/vizSummary.ts`): the leader plus tier counts (Landscape), teams inside
    the trapezoid (Trapezoid), or the quadrant counts (Luck).
  - Logos (`logoLayers` in `src/charts/chartTheme.ts`): every logo sits on a light disc, so
    dark logos show on the navy background (the social slides' fix, `e4b4911`, swaps to
    light-background logo files on a white chart, which does not fit a dark chart). Each logo is lifted just
    above a small dot at the team's exact data point. Logo size shrinks with the number
    drawn: full size at 25 or fewer, about 70% from 68 up. Reference-line labels sit inside
    the plot, and Luck has no gridline at 0 beside the league-average line.
  - A tap on a team calls `onTeamPress(slug)` back to native; the screen rings the team
    and shows the card (logo, rank, AdjEM, AdjO, AdjD, Open team). Axes fit the drawn
    teams with padding, and edge axis labels are hidden. Landscape: Adj Off on the y-axis
    and Adj Def on the x-axis (inverted, so up-right is best).
  - The Trapezoid loads every team once per season and filters on the device, and takes
    AdjO/AdjD for its card from the rankings. NBA tiers come from full-precision
    `o_rate - d_rate` midpoints, so the playoff line holds 15 teams. Open team goes to
    the in-app `/team/[slug]` for NCAA and to the website for NBA.
  - To trace the `DomWebView.injectJavaScript … unable to find view with tag` error, run a
    development build with `EXPO_PUBLIC_DOM_TRACE=1` (`src/lib/domTrace.ts`): it logs each
    chart wrapper render (one inject each), what changed, mounts/unmounts and the screen's
    navigation events, with timestamps, to line up with the error.
  The data is fetched in
  `src/lib/api.ts` and mapped by `src/lib/landscape.ts`. The NBA landscape
  endpoint lives under `/api/viz/`, not `/api/nba/`. The NCAA player list is about 11 MB per
  season, so it is cached after the first load and trimmed to the fields the
  table uses.
- `src/charts/` holds chart components, which take data as props.
  `src/charts/experimental/` is unverified on devices.
- `src/theme/tokens.ts` holds the design tokens, copied by hand from
  `web/src/app/globals.css` and `web/tailwind.config.js`.
- `tailwind.config.js`, `global.css`, `babel.config.js` and `metro.config.js`
  hold the NativeWind setup. `metro.config.js` also makes `packages/core`
  resolvable.
