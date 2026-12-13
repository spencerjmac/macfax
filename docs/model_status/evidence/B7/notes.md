# NBA Efficiency Landscape lines: audit (read-only)

2026-11-27. No code or data changed. Prod data was pulled from the public API
(`https://macfax.usu.edu/api/viz/nba-landscape/?season=Y`, 2005–2027, ~16:45 MST). Playoff outcomes
come from the playoff games themselves (`NBAGame`, `season_type='playoffs'`), read from the local DB.
Local and prod agree on all 660 team-season ratings for 2005–2026 (net/off/def/rank, 0 differences).

## Short version

- **Champion and Contender are rank cutoffs**: the net rating of the 6th and 10th best team. By
  construction 6 and 10 teams sit on or above them every season (7 and 12 only when teams tie). So they
  say "top 6" and "top 10"; they are not a rating level that history picked.
- **Playoff is a fixed net of 0.0, but our NBA ratings are not centred on 0.** The league-mean adj net
  runs from −3.5 (2020) to +7.3 (2012). In 2018–2020 and 2022–2026 the mean is −1.2 to −3.5, so the 6th
  best team sits close to 0 and the three lines bunch together. That is why Champion and Playoff look the
  same: in 2020 and 2023 they are 0.7 apart; in 2019, 2020 and 2023 Contender is at or below Playoff
  (2019: drawn on top of it). Code-wise the lines have different values and styles and are drawn once each.
- **The centring drift comes from the team-ratings engine**, not from the chart (details in section 7).
  It moves every team in a season by about the same amount, so ranks and gaps hold, but absolute net does
  not. The Playoff line depends on absolute net; the rank lines do not.
- Checked against 22 seasons (2005–2026): Champion line is above 20/22 champions (misses 2011 DAL, 2023
  DEN, both #7). Contender: 22/22 champions, 40/44 Finals teams. Playoff: 306/352 playoff teams but also
  67/308 non-playoff teams, and it behaves very differently by era (section 4).
- **Origin**: `backtest_nba_landscape.py` (commit 49ce0f9, 2026-06-17), a grid search on 2016–2025 only,
  in-sample, with the final picks made by hand. It predates the Phase H re-sync and native BPR, but those
  did not touch these rows: rerunning its claims on today's prod rows gives the same numbers.
- **2026-27 today**: 6 / 10 / 14 teams above Champion / Contender / Playoff (+5.0 / +2.0 / 0.0).

## 1. Definitions

| Line | Defined | Computed | Fixed or per season | Drawn |
|---|---|---|---|---|
| Champion | `CHAMPION_RANK = 6`, [backend/api/nba_landscape_config.py:21](../../macfax/backend/api/nba_landscape_config.py) | adj_net of the 6th-ranked team, [nba_landscape_views.py:88](../../macfax/backend/api/nba_landscape_views.py), rounded to 0.1 at :118 | per season; in the current season it moves every day | teal `var(--brand)` (#409080), solid, 3 px, [NBAEfficiencyLandscapeChart.tsx:164](../../macfax/web/src/components/NBAEfficiencyLandscapeChart.tsx) |
| Contender | `CONTENDER_RANK = 10`, config :27 | adj_net of the 10th-ranked team, views :89, rounded at :119 | per season; moves daily | blue #30A2DA, dashed 5,5, 2 px, tsx :165 |
| Playoff | `PLAYOFF_NET = 0.0`, config :31 | constant, views :120 | fixed at 0.0 for every season | grey #999, dashed 5,5, 2 px, tsx :166 |

- Ranking pool: all regular-season rows for the season with non-null adj_net, ordered by adj_net (views
  :71–79). The page has no filters, so the pool is always all 30 teams.
- Each line is the diagonal `adj_off = adj_def + net`, clipped to the plot area padded 10% each side
  (`computeDiagonal`, tsx :34–57; drawn by `TierLinesBase`, tsx :74–106, opacity 0.8). The legend
  (tsx :273–295) prints each value. Nothing orders the lines: if Contender comes out below 0 it is drawn
  under Playoff.
- Values per season: `seasons.csv` and the table in section 4.

**Why Champion and Playoff look the same.** They are not the same value or style, and nothing is drawn
twice. The values converge in some seasons:

| Season | Champion | Contender | Playoff | League mean net |
|---|---|---|---|---|
| 2018 | +1.2 | +0.2 | 0.0 | −1.93 |
| 2019 | +1.5 | −0.0 (on top of Playoff) | 0.0 | −2.77 |
| 2020 | +0.7 | −0.9 (below Playoff) | 0.0 | −3.46 |
| 2022 | +2.7 | +0.5 | 0.0 | −1.78 |
| 2023 | +0.7 | −0.2 (below Playoff) | 0.0 | −2.33 |
| 2024 | +1.9 | +0.6 | 0.0 | −1.88 |

On a 10–16 point axis, 0.7 is a few pixels; in 2023 three lines sit in one band (screenshot
`shots/prod_2023.png`; `shots/prod_2019.png` shows one visible dashed line where two are drawn). 2026-27
today is well separated (`shots/prod_2027.png`). I can't tell which season the IDEAS.md note was written
about.

## 2. Origin: the backtest

- Command: [backend/backtesting/management/commands/backtest_nba_landscape.py](../../macfax/backend/backtesting/management/commands/backtest_nba_landscape.py).
  Added with the config and view in 49ce0f9 (2026-06-17, "feat: add NBA Luck Chart and related
  components"); none of the three files has changed since (except the chart's tooltip animation).
  Output `backend/backtest_output/nba_landscape_backtest.csv`, dated 2026-06-30.
- Data: `NBATeamSeasonRatings`, `season_type='regular'`, seasons 2016–2025 (10 seasons, 300
  team-seasons). Outcomes: `playoff_finish`, from a hand-typed table in `nba_sync_playoff_results.py`
  that only covers 2016–2026.
- What it searched:
  - gap lines (max net − Δ): Champion Δ ∈ {3,4,5,6,8}, Contender Δ ∈ {8,10,12,14};
  - rank lines (net of the Nth team): Champion N ∈ {3,4,5,6}, Contender N ∈ {6,8,10};
  - metrics: share of champions at or above Champion, share of Finals teams (champion + runner-up) at or
    above Contender, average teams above each.
  - Playoff: not searched. Only 0.0 was tested, with two descriptive counts.
- There is no objective function and no holdout. The picks are hand choices written into config comments:
  rank 6 "captures 9/10 champions" (miss: 2023 DEN), rank 10 "captures 16/20" Finals teams. Rank won over
  gap "so the line stays stable", "mirroring NCAA's Title Favorite line, which moved from gap-based to
  rank-based". That reason is out of date: the NCAA lines are now top-3-average minus a gap (4bbd5f2).
- In the same output, gap 6 / 10 caught 10/10 champions and 20/20 Finals teams with about 8 teams above
  the Champion line. Rank 6 / 10 caught 9/10 and 16/20.
- **Before or after the native rebuild?** Before. The Phase H re-sync ran 2026-11-08 to 11-14 and native
  BPR went live in Go 2 on 2026-11-22. But team adj ratings come from `nba_compute_ratings` on team box
  stats, not from BPR. Local `updated_at` (auto_now) shows the 2016–2020 and 2022–2024 rows were last
  written 2026-05-08, 2025 on 05-13 and 2026 on 06-09, all before the backtest. 2021 was rewritten
  2026-11-08 and 2005–2015 on 2026-11-14. Replaying the backtest's claims on today's prod rows
  (`original_backtest_replay.txt`) gives the same numbers: rank 6 → 9/10 champions, rank 10 → 16/20
  Finals teams, net<0 → 95% missed or out in round 1, net≥0 → 91% made the playoffs. The rebuild did not
  change what the lines were fit on. The 2005–2015 rows are new since then and were never part of the fit.

## 3. Rows read

- The view reads only `season_type='regular'` rows ([nba_landscape_views.py:71–79](../../macfax/backend/api/nba_landscape_views.py)).
- Those rows are built by `nba_compute_ratings` from team-game stats where
  `game__counts_toward_regular_season=True` ([nba_compute_ratings.py:59](../../macfax/backend/nba/management/commands/nba_compute_ratings.py)).
  In the DB that flag is True only on regular-season games (26,757). All 1,844 playoff games and all 37
  play-in games are False. Completed seasons hold 1,230 counted games (990 in 2012, 1,229 in 2013, 1,059
  in 2020, 1,080 in 2021), so the NBA Cup final is not among them. This check ran on the local DB; prod's
  NBA tables were copied from local in Go 2, and all 660 rated rows match.
- `playoff_finish` on those rows is display-only (table and tooltip badges). It does not feed the lines.
- **Current season:** with no `?season`, the view takes `NBASeason.is_current=True`, which is 2027 (same
  payload as `?season=2027`). It reads 2027 regular rows (~19 games per team at pull time) and recomputes
  the lines on every request, so Champion and Contender move with the nightly ratings.

## 4. Check against every season (2005–2026, prod regular-season final ratings)

Outcomes are derived from the playoff series in the games table: 15 series per season, 16 playoff teams,
no play-in. For 2016–2026 they match prod's `playoff_finish` exactly (0 mismatches). "Above" means net ≥
line, using the 0.1-rounded values the chart draws. Finals = champion + runner-up; CF = all 4 conference
finalists.

| Line | Era | Champions | Finals teams | CF teams | Playoff teams | Non-playoff teams above | Teams above per season, median (min–max) |
|---|---|---|---|---|---|---|---|
| Champion | 2005–2026 | 20/22 | 33/44 | 60/88 | 133/352 | 0/308 | 6 (6–7) |
| Contender | 2005–2026 | 22/22 | 40/44 | 81/88 | 220/352 | 6/308 | 10 (10–12) |
| Playoff | 2005–2026 | 22/22 | 41/44 | 83/88 | 306/352 | 67/308 | 18 (6–28) |
| Champion | 2005–2015 | 10/11 | 18/22 | 33/44 | 67/176 | 0/154 | 6 (6–7) |
| Contender | 2005–2015 | 11/11 | 22/22 | 44/44 | 112/176 | 2/154 | 10 (10–12) |
| Playoff | 2005–2015 | 11/11 | 22/22 | 44/44 | 175/176 | 52/154 | 20 (18–28) |
| Champion | 2016–2026 | 10/11 | 15/22 | 27/44 | 66/176 | 0/154 | 6 (6–6) |
| Contender | 2016–2026 | 11/11 | 18/22 | 37/44 | 108/176 | 4/154 | 10 (10–11) |
| Playoff | 2016–2026 | 11/11 | 19/22 | 39/44 | 131/176 | 15/154 | 14 (6–21) |

**Champions below a line** (Contender and Playoff have none):

| Line | Season | Champion | Net | Rank | Gap to #1 | Line | League mean |
|---|---|---|---|---|---|---|---|
| Champion | 2011 | DAL | +7.3 | 7 | 2.2 | +7.5 | +2.29 |
| Champion | 2023 | DEN | +0.4 | 7 | 3.7 | +0.7 | −2.33 |

Reading the table:
- Champion and Contender counts above are fixed by construction, so "teams above" says nothing for them.
  The useful fact is that champions finished 1st–7th, so a top-6 line misses only the two #7s.
- The Playoff line changes meaning with the era. In 2005–2015 (league mean +1.4 to +7.3) almost every
  playoff team clears 0 (175/176), but so do a third of non-playoff teams; 28 of 30 teams were above 0 in
  2012. In 2016–2026 (mean −3.5 to +1.4) it misses 45 playoff teams, including 3 Finals teams and 5
  conference finalists; in 2020 only 6 teams were above 0.

Per season (`seasons.csv`):

| Season | League mean net | Max | Champion | Contender | Playoff | Above C / Ct / P | Champion (net, rank) |
|---|---|---|---|---|---|---|---|
| 2005 | +2.48 | +11.0 | +6.4 | +4.6 | +0.0 | 6 / 10 / 23 | SAS +11.0 (#1) |
| 2006 | +1.64 | +9.1 | +5.2 | +3.2 | +0.0 | 6 / 11 / 21 | MIA +5.7 (#5) |
| 2007 | +2.55 | +11.0 | +7.1 | +3.9 | +0.0 | 6 / 10 / 19 | SAS +11.0 (#1) |
| 2008 | +2.27 | +12.1 | +8.1 | +7.1 | +0.0 | 6 / 10 / 20 | BOS +12.1 (#1) |
| 2009 | +1.80 | +11.2 | +5.4 | +3.9 | +0.0 | 6 / 12 / 20 | LAL +8.6 (#4) |
| 2010 | +2.29 | +10.5 | +6.8 | +6.0 | +0.0 | 6 / 10 / 19 | LAL +6.8 (#5) |
| 2011 | +2.29 | +9.5 | +7.5 | +4.3 | +0.0 | 6 / 10 / 21 | DAL +7.3 (#7) |
| 2012 | +7.32 | +15.1 | +10.3 | +9.6 | +0.0 | 7 / 11 / 28 | MIA +13.8 (#4) |
| 2013 | +1.76 | +11.8 | +6.2 | +3.9 | +0.0 | 6 / 10 / 18 | MIA +10.1 (#2) |
| 2014 | +1.44 | +9.3 | +6.5 | +4.6 | +0.0 | 6 / 10 / 18 | SAS +9.3 (#1) |
| 2015 | +2.13 | +12.8 | +6.0 | +4.9 | +0.0 | 6 / 10 / 20 | GSW +12.8 (#1) |
| 2016 | +1.10 | +11.8 | +5.0 | +3.4 | +0.0 | 6 / 10 / 17 | CLE +6.2 (#5) |
| 2017 | +0.08 | +11.2 | +4.3 | +0.7 | +0.0 | 6 / 11 / 15 | GSW +11.2 (#1) |
| 2018 | -1.93 | +5.8 | +1.2 | +0.2 | +0.0 | 6 / 10 / 11 | GSW +5.4 (#2) |
| 2019 | -2.77 | +4.6 | +1.5 | +0.0 | +0.0 | 6 / 10 / 10 | TOR +2.9 (#3) |
| 2020 | -3.46 | +5.6 | +0.7 | -0.9 | +0.0 | 6 / 11 / 6 | LAL +2.5 (#3) |
| 2021 | +1.43 | +9.9 | +6.3 | +3.6 | +0.0 | 6 / 10 / 21 | MIL +6.3 (#6) |
| 2022 | -1.78 | +5.7 | +2.7 | +0.5 | +0.0 | 6 / 10 / 13 | GSW +4.3 (#3) |
| 2023 | -2.33 | +4.1 | +0.7 | -0.2 | +0.0 | 6 / 10 / 9 | DEN +0.4 (#7) |
| 2024 | -1.88 | +8.1 | +1.9 | +0.6 | +0.0 | 6 / 10 / 14 | BOS +8.1 (#1) |
| 2025 | -1.22 | +10.4 | +2.9 | +1.4 | +0.0 | 6 / 10 / 14 | OKC +10.4 (#1) |
| 2026 | -1.35 | +9.3 | +3.2 | +1.2 | +0.0 | 6 / 10 / 16 | NYK +4.6 (#5) |
| 2027 | -0.64 | +6.8 | +5.0 | +2.0 | +0.0 | 6 / 10 / 14 | — |

## 5. Champions, Finals teams, conference finalists

All 88 rows are in `finalists.csv` and the appendix. Gap to top-3 avg = (mean of the top 3 nets) − net,
so it is negative for a team above that mean. Centred net = net − league mean that season.

| Group | n | Rank median (max) | Gap to #1 median (max) | Gap to top-3 avg median (max) | Lowest absolute net | Lowest centred net |
|---|---|---|---|---|---|---|
| Champion | 22 | 3 (7) | 1.5 (5.6) | 0.81 (4.07) | +0.4 (2023 DEN) | +2.73 (2023 DEN) |
| Runner-up | 22 | 4 (20) | 3.3 (9.5) | 2.02 (7.43) | −2.3 (2023 MIA) | +0.03 (2023 MIA) |
| Conf finals loser | 44 | 5.5 (18) | 4.0 (9.0) | 2.90 (6.93) | −2.2 (2023 LAL) | +0.13 (2023 LAL) |

Champions:

| Season | Team | Net | Rank | Gap to #1 | Gap to top-3 avg | Centred net | Above C/Ct/P |
|---|---|---|---|---|---|---|---|
| 2005 | SAS | +11.0 | 1 | 0.0 | -0.8 | +8.52 | YYY |
| 2006 | MIA | +5.7 | 5 | 3.4 | 2.8 | +4.06 | YYY |
| 2007 | SAS | +11.0 | 1 | 0.0 | -0.7 | +8.45 | YYY |
| 2008 | BOS | +12.1 | 1 | 0.0 | -2.0 | +9.83 | YYY |
| 2009 | LAL | +8.6 | 4 | 2.6 | 1.4 | +6.80 | YYY |
| 2010 | LAL | +6.8 | 5 | 3.7 | 2.13 | +4.51 | YYY |
| 2011 | DAL | +7.3 | 7 | 2.2 | 1.83 | +5.01 | ·YY |
| 2012 | MIA | +13.8 | 4 | 1.3 | 0.93 | +6.48 | YYY |
| 2013 | MIA | +10.1 | 2 | 1.7 | -0.07 | +8.34 | YYY |
| 2014 | SAS | +9.3 | 1 | 0.0 | -0.6 | +7.86 | YYY |
| 2015 | GSW | +12.8 | 1 | 0.0 | -2.77 | +10.67 | YYY |
| 2016 | CLE | +6.2 | 5 | 5.6 | 4.07 | +5.10 | YYY |
| 2017 | GSW | +11.2 | 1 | 0.0 | -3.3 | +11.12 | YYY |
| 2018 | GSW | +5.4 | 2 | 0.4 | -0.1 | +7.33 | YYY |
| 2019 | TOR | +2.9 | 3 | 1.7 | 0.93 | +5.67 | YYY |
| 2020 | LAL | +2.5 | 3 | 3.1 | 1.2 | +5.96 | YYY |
| 2021 | MIL | +6.3 | 6 | 3.6 | 1.77 | +4.87 | YYY |
| 2022 | GSW | +4.3 | 3 | 1.4 | 0.7 | +6.08 | YYY |
| 2023 | DEN | +0.4 | 7 | 3.7 | 2.9 | +2.73 | ·YY |
| 2024 | BOS | +8.1 | 1 | 0.0 | -2.13 | +9.98 | YYY |
| 2025 | OKC | +10.4 | 1 | 0.0 | -2.07 | +11.62 | YYY |
| 2026 | NYK | +4.6 | 5 | 4.7 | 2.4 | +5.95 | YYY |

Every champion was within 5.6 of #1 and 4.1 of the top-3 average, and every champion's centred net was
at least +2.7. Absolute net ranges from +0.4 to +13.8, mostly because of the centring drift: 2012 MIA's
+13.8 is +6.5 centred, and 2023 DEN's +0.4 is +2.7 centred.

## 6. 2026-27 today (prod, 2026-11-27 ~16:45 MST, ~19 games in)

Lines: Champion +5.0 (6th, DET), Contender +2.0 (10th, OKC), Playoff 0.0. League mean −0.64.

| Line | Teams above | Teams |
|---|---|---|
| Champion | 6 | MIN +6.8, HOU +6.7, SAS +6.3, POR +5.6, BOS +5.4, DET +5.0 |
| Contender | 10 | the 6 above + MEM +3.8, LAL +3.5, NYK +3.4, OKC +2.0 |
| Playoff | 14 | the 10 above + DAL +1.2, GSW +1.0, DEN +0.2, PHI +0.1 |

Full table: `today_2027.csv`.

## 7. Why the ratings aren't centred (found along the way; not fixed)

Each season's league-mean adj net follows the off/def league-average gap that the context adjustment
leaves in `services/ratings_engine.iterative_adjust`. Home/away cancels within a game, but the B2B
penalty (−2.1) and the rest bonus (+0.4/day) do not, so `lg_avg_off ≠ lg_avg_def`
([ratings_engine.py:134–135](../../macfax/backend/services/ratings_engine.py)). The solver anchors offense
on `lg_avg_off` and defense on `lg_avg_def` and never re-centres, so the gap carries into every one of its 8 iterations and grows the mean net
each time. `centering.csv`:

- The sign matches in all 23 seasons. The B2B-heavy years (2005–2017, 2021, and the 2012 lockout at
  +0.64) are positive; the load-management years (2018–2020, 2022–2026) are negative.
- The mean net is about 10–11× the gap for the seasons recomputed in November and 14–18× for the rows
  written in May/June 2026. That suggests those rows came from a slightly different code or config; not
  checked.

The drift term is the same for every team in a season, so ranks, gaps to #1 and top-3 gaps should not be
affected. Absolute adj net is, and it shows everywhere on the site, not only on this chart. The same
engine is used only by `nba_compute_ratings` and `diagnose_nba_projection_variance` (NCAA has its own).
This is a pointer, not a full diagnosis: I didn't trace the iteration algebra past the sign and the ratio.

Smaller things:
- The config comment's NCAA rationale is stale (section 2).
- The NBA viz hub copy says the lines were "derived from a backtest of 10 seasons of NBA history"
  (`web/src/app/nba/viz/page.tsx`). That is accurate for the fit, but the Playoff line was never fit.
- Team logos (cdn.nba.com) did not render in my headless screenshots. The URL returns 200 by curl, so I
  treated it as a headless issue and did not look further.

## Files

| File | What |
|---|---|
| `prodapi/<Y>.json`, `prodapi/default.json` | prod API pulls, 2005–2027 (2004 and earlier: 404) |
| `playoff_series.json` | playoff series per season from games (`dump_playoff_series.py`) |
| `team_seasons.csv` | every team-season: net/off/def/rank, derived finish, gaps, centred net, above flags |
| `seasons.csv` | per season: league mean, max, top-3 avg, three lines, teams above, champion |
| `line_check.csv` | section 4 counts by era |
| `finalists.csv` | section 5, 88 rows |
| `today_2027.csv` | section 6 |
| `centering.csv` | section 7 (`centering_check.py`) |
| `original_backtest_replay.txt` | the backtest's claims rerun on today's rows (`replay_original_backtest.py`) |
| `summary.txt` | script output (`nba_landscape_audit.py`) |
| `shots/prod_{2027,2026,2023,2019,2012}.png` | headless screenshots of the prod page |

Rerun: `python3 nba_landscape_audit.py && python3 replay_original_backtest.py` (prod pulls);
`dump_playoff_series.py` and `centering_check.py` run through `uv run python manage.py shell <` in
`backend/` (read-only).

## Appendix: all champions, Finals teams and conference finalists

| Season | Team | Finish | Net | Rank | Gap to #1 | Gap to top-3 avg | Centred net | Above C/Ct/P |
|---|---|---|---|---|---|---|---|---|
| 2005 | SAS | Champion | +11.0 | 1 | 0.0 | -0.8 | +8.52 | YYY |
| 2005 | DET | Runner-Up | +6.6 | 5 | 4.4 | 3.6 | +4.12 | YYY |
| 2005 | PHX | Conf Finals | +10.1 | 2 | 0.9 | 0.1 | +7.62 | YYY |
| 2005 | MIA | Conf Finals | +9.5 | 3 | 1.5 | 0.7 | +7.02 | YYY |
| 2006 | MIA | Champion | +5.7 | 5 | 3.4 | 2.8 | +4.06 | YYY |
| 2006 | DAL | Runner-Up | +7.9 | 3 | 1.2 | 0.6 | +6.26 | YYY |
| 2006 | DET | Conf Finals | +8.5 | 2 | 0.6 | 0.0 | +6.86 | YYY |
| 2006 | PHX | Conf Finals | +7.5 | 4 | 1.6 | 1.0 | +5.86 | YYY |
| 2007 | SAS | Champion | +11.0 | 1 | 0.0 | -0.7 | +8.45 | YYY |
| 2007 | CLE | Runner-Up | +5.7 | 7 | 5.3 | 4.6 | +3.15 | ·YY |
| 2007 | DET | Conf Finals | +7.1 | 6 | 3.9 | 3.2 | +4.55 | YYY |
| 2007 | UTA | Conf Finals | +4.5 | 9 | 6.5 | 5.8 | +1.95 | ·YY |
| 2008 | BOS | Champion | +12.1 | 1 | 0.0 | -2.0 | +9.83 | YYY |
| 2008 | LAL | Runner-Up | +9.2 | 2 | 2.9 | 0.9 | +6.93 | YYY |
| 2008 | DET | Conf Finals | +9.0 | 3 | 3.1 | 1.1 | +6.73 | YYY |
| 2008 | SAS | Conf Finals | +7.4 | 8 | 4.7 | 2.7 | +5.13 | ·YY |
| 2009 | LAL | Champion | +8.6 | 4 | 2.6 | 1.4 | +6.80 | YYY |
| 2009 | ORL | Runner-Up | +9.1 | 3 | 2.1 | 0.9 | +7.30 | YYY |
| 2009 | CLE | Conf Finals | +11.2 | 1 | 0.0 | -1.2 | +9.40 | YYY |
| 2009 | DEN | Conf Finals | +5.1 | 8 | 6.1 | 4.9 | +3.30 | ·YY |
| 2010 | LAL | Champion | +6.8 | 5 | 3.7 | 2.13 | +4.51 | YYY |
| 2010 | BOS | Runner-Up | +6.0 | 10 | 4.5 | 2.93 | +3.71 | ·YY |
| 2010 | ORL | Conf Finals | +10.5 | 1 | 0.0 | -1.57 | +8.21 | YYY |
| 2010 | PHX | Conf Finals | +7.5 | 3 | 3.0 | 1.43 | +5.21 | YYY |
| 2011 | DAL | Champion | +7.3 | 7 | 2.2 | 1.83 | +5.01 | ·YY |
| 2011 | MIA | Runner-Up | +9.5 | 1 | 0.0 | -0.37 | +7.21 | YYY |
| 2011 | CHI | Conf Finals | +9.4 | 2 | 0.1 | -0.27 | +7.11 | YYY |
| 2011 | OKC | Conf Finals | +6.3 | 9 | 3.2 | 2.83 | +4.01 | ·YY |
| 2012 | MIA | Champion | +13.8 | 4 | 1.3 | 0.93 | +6.48 | YYY |
| 2012 | OKC | Runner-Up | +14.2 | 3 | 0.9 | 0.53 | +6.88 | YYY |
| 2012 | SAS | Conf Finals | +14.9 | 2 | 0.2 | -0.17 | +7.58 | YYY |
| 2012 | BOS | Conf Finals | +10.3 | 7 | 4.8 | 4.43 | +2.98 | YYY |
| 2013 | MIA | Champion | +10.1 | 2 | 1.7 | -0.07 | +8.34 | YYY |
| 2013 | SAS | Runner-Up | +8.2 | 3 | 3.6 | 1.83 | +6.44 | YYY |
| 2013 | IND | Conf Finals | +5.9 | 7 | 5.9 | 4.13 | +4.14 | ·YY |
| 2013 | MEM | Conf Finals | +5.7 | 8 | 6.1 | 4.33 | +3.94 | ·YY |
| 2014 | SAS | Champion | +9.3 | 1 | 0.0 | -0.6 | +7.86 | YYY |
| 2014 | MIA | Runner-Up | +6.5 | 6 | 2.8 | 2.2 | +5.06 | YYY |
| 2014 | OKC | Conf Finals | +8.3 | 3 | 1.0 | 0.4 | +6.86 | YYY |
| 2014 | IND | Conf Finals | +5.3 | 7 | 4.0 | 3.4 | +3.86 | ·YY |
| 2015 | GSW | Champion | +12.8 | 1 | 0.0 | -2.77 | +10.67 | YYY |
| 2015 | CLE | Runner-Up | +5.3 | 9 | 7.5 | 4.73 | +3.17 | ·YY |
| 2015 | ATL | Conf Finals | +6.9 | 4 | 5.9 | 3.13 | +4.77 | YYY |
| 2015 | HOU | Conf Finals | +6.0 | 6 | 6.8 | 4.03 | +3.87 | YYY |
| 2016 | CLE | Champion | +6.2 | 5 | 5.6 | 4.07 | +5.10 | YYY |
| 2016 | GSW | Runner-Up | +11.7 | 2 | 0.1 | -1.43 | +10.60 | YYY |
| 2016 | OKC | Conf Finals | +7.3 | 3 | 4.5 | 2.97 | +6.20 | YYY |
| 2016 | TOR | Conf Finals | +4.8 | 7 | 7.0 | 5.47 | +3.70 | ·YY |
| 2017 | GSW | Champion | +11.2 | 1 | 0.0 | -3.3 | +11.12 | YYY |
| 2017 | CLE | Runner-Up | +2.7 | 7 | 8.5 | 5.2 | +2.62 | ·YY |
| 2017 | SAS | Conf Finals | +7.3 | 2 | 3.9 | 0.6 | +7.22 | YYY |
| 2017 | BOS | Conf Finals | +2.6 | 8 | 8.6 | 5.3 | +2.52 | ·YY |
| 2018 | GSW | Champion | +5.4 | 2 | 0.4 | -0.1 | +7.33 | YYY |
| 2018 | CLE | Runner-Up | -1.3 | 15 | 7.1 | 6.6 | +0.63 | ··· |
| 2018 | HOU | Conf Finals | +5.8 | 1 | 0.0 | -0.5 | +7.73 | YYY |
| 2018 | BOS | Conf Finals | +1.2 | 6 | 4.6 | 4.1 | +3.13 | YYY |
| 2019 | TOR | Champion | +2.9 | 3 | 1.7 | 0.93 | +5.67 | YYY |
| 2019 | GSW | Runner-Up | +4.0 | 2 | 0.6 | -0.17 | +6.77 | YYY |
| 2019 | MIL | Conf Finals | +4.6 | 1 | 0.0 | -0.77 | +7.37 | YYY |
| 2019 | POR | Conf Finals | +0.6 | 7 | 4.0 | 3.23 | +3.37 | ·YY |
| 2020 | LAL | Champion | +2.5 | 3 | 3.1 | 1.2 | +5.96 | YYY |
| 2020 | MIA | Runner-Up | -0.9 | 10 | 6.5 | 4.6 | +2.56 | ·Y· |
| 2020 | BOS | Conf Finals | +1.8 | 5 | 3.8 | 1.9 | +5.26 | YYY |
| 2020 | DEN | Conf Finals | -1.6 | 13 | 7.2 | 5.3 | +1.86 | ··· |
| 2021 | MIL | Champion | +6.3 | 6 | 3.6 | 1.77 | +4.87 | YYY |
| 2021 | PHX | Runner-Up | +7.1 | 3 | 2.8 | 0.97 | +5.67 | YYY |
| 2021 | LAC | Conf Finals | +7.2 | 2 | 2.7 | 0.87 | +5.77 | YYY |
| 2021 | ATL | Conf Finals | +3.6 | 10 | 6.3 | 4.47 | +2.17 | ·YY |
| 2022 | GSW | Champion | +4.3 | 3 | 1.4 | 0.7 | +6.08 | YYY |
| 2022 | BOS | Runner-Up | +5.7 | 1 | 0.0 | -0.7 | +7.48 | YYY |
| 2022 | MIA | Conf Finals | +2.7 | 6 | 3.0 | 2.3 | +4.48 | YYY |
| 2022 | DAL | Conf Finals | +1.4 | 7 | 4.3 | 3.6 | +3.18 | ·YY |
| 2023 | DEN | Champion | +0.4 | 7 | 3.7 | 2.9 | +2.73 | ·YY |
| 2023 | MIA | Runner-Up | -2.3 | 20 | 6.4 | 5.6 | +0.03 | ··· |
| 2023 | BOS | Conf Finals | +4.1 | 1 | 0.0 | -0.8 | +6.43 | YYY |
| 2023 | LAL | Conf Finals | -2.2 | 18 | 6.3 | 5.5 | +0.13 | ··· |
| 2024 | BOS | Champion | +8.1 | 1 | 0.0 | -2.13 | +9.98 | YYY |
| 2024 | DAL | Runner-Up | +0.5 | 12 | 7.6 | 5.47 | +2.38 | ··Y |
| 2024 | MIN | Conf Finals | +4.4 | 3 | 3.7 | 1.57 | +6.28 | YYY |
| 2024 | IND | Conf Finals | +0.2 | 14 | 7.9 | 5.77 | +2.08 | ··Y |
| 2025 | OKC | Champion | +10.4 | 1 | 0.0 | -2.07 | +11.62 | YYY |
| 2025 | IND | Runner-Up | +0.9 | 12 | 9.5 | 7.43 | +2.12 | ··Y |
| 2025 | MIN | Conf Finals | +3.6 | 4 | 6.8 | 4.73 | +4.82 | YYY |
| 2025 | NYK | Conf Finals | +1.4 | 10 | 9.0 | 6.93 | +2.62 | ·YY |
| 2026 | NYK | Champion | +4.6 | 5 | 4.7 | 2.4 | +5.95 | YYY |
| 2026 | SAS | Runner-Up | +6.3 | 2 | 3.0 | 0.7 | +7.65 | YYY |
| 2026 | OKC | Conf Finals | +9.3 | 1 | 0.0 | -2.3 | +10.65 | YYY |
| 2026 | CLE | Conf Finals | +2.4 | 8 | 6.9 | 4.6 | +3.75 | ·YY |
