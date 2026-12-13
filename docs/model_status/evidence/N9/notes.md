# NCAA Trapezoid of Excellence: how it works and whether it holds up

Read-only audit, 2026-11-27. Data: prod `/api/viz/trapezoid/?season=Y&top=400` pulled 2026-11-27 for 2005–2027
(no 2020), so these are exactly the rows and shapes the chart shows. Seeds from
`../landscape-lines/seeds_local.json`. Florida Atlantic 2023 counted as a Final Four team (its finish is missing
on prod). Script: `trapezoid_audit.py`; tables: `seasons.csv`, `final_four.csv`, `audit_output.txt`.

## 1. How it works

**What it plots** (`web/src/app/ncaa/viz/trapezoid/page.tsx`, ECharts): x = Adjusted Tempo, y = Adj EM, one logo per
D1 team, dashed lines at the national average tempo and Adj EM, and the trapezoid outline with a light fill.

**The shape** (`backend/api/trapezoid_views.py:30` `compute_trapezoid_boundaries`, constants in
`backend/api/trapezoid_config.py`). Recomputed every season from all D1 teams in that season's rows, before any
conference / tournament / top-N filter:

| Corner | Value | Config |
|---|---|---|
| bottom edge `y_bot` | 97th percentile of national Adj EM (≈ the 10–11th best team) | `Q_BOT_EM = 0.97` |
| top edge `y_top` | best Adj EM + max(0.5, 2% of (best − y_bot)) | `Y_PAD_MIN`, `Y_PAD_RATE` |
| "elite" teams | every team with Adj EM ≥ `y_bot` (10–12 teams) | |
| top-left / top-right x | slowest / fastest elite tempo ∓ 0.75 | `PACE_PAD = 0.75` |
| bottom-left / bottom-right x | 30th / 75th percentile of elite tempos | `Q_X_LEFT_BOT`, `Q_X_RIGHT_BOT` |

Fallbacks: fewer than 10 elite teams, or corners out of order, → the x corners come from all D1 teams instead.
Never triggered 2005–2027, but 2005 had exactly 10 elite teams (one more tie-break and it would have).
`Q_X_LEFT_TOP` / `Q_X_RIGHT_TOP` are unused (still reported in the API's `quantiles_used`).

**Inside test** (`is_inside_trapezoid`, `trapezoid_views.py:90`): tempo within the top corners, Adj EM ≤ `y_top`,
and Adj EM ≥ the bottom boundary at that tempo, which is `y_bot` across the flat bottom and rises linearly up each
slant to `y_top` at the top corner. `trapezoid_margin` (`:140`) is Adj EM minus that boundary (positive = inside).

**Rows:** Selection Sunday snapshot (`is_pre_tournament=True`) when the season has one, else full-season rows
(`viz_snapshot.use_pre_tournament_rows`). 2005–2026 = snapshots, 2027 = full-season rows today.

**In plain terms**
- Bottom edge: "elite" means top ~3% in Adj EM, about the top 10–11 teams. This is the main filter: nobody
  below it is ever inside.
- Top edge: just above the best team. It never excludes anyone; it only closes the shape.
- Flat bottom: the pace band (30th–75th percentile) where most elite teams play. Inside it, top-3% Adj EM is enough.
- Slanted sides: outside that band, the bar rises with distance from it. A team at the extreme of the elite tempo
  range has to be near the very top in Adj EM. It's wide at the top and narrow at the bottom because the best
  teams are allowed any pace, while a borderline-elite team has to play at a typical pace.
- In practice: inside ≈ the top ~11 Adj EM teams minus the 1–5 of them with unusual pace for their margin.

## 2. Where the shape came from

- Concept credited to Ryan Hammer (`trapezoid_config.py` docstring, page footer). No outside source or formula
  is cited in the repo; the quantile mechanics are Macfax's own.
- Backtest: `backend/backtesting/management/commands/backtest_trapezoid.py` (commit 991c48d, 2026-06-10), with
  `--sweep` over 1,050 configs. The same commit changed the live config from the sweep:
  `Q_BOT_EM` 0.965→0.97, `Q_X_LEFT_BOT` 0.25→0.30, `PACE_PAD` 0.25→0.75. Output still in
  `backend/backtest_output/trapezoid_sweep.csv` (local, June).
  - Objective, in rank order: capture 4 *named* champions the old config missed (Michigan 2026, Virginia 2019,
    UNC 2009, UNC 2005), keep UConn 2011/2014 outside, then fewest inside teams, then margin-vs-depth correlation.
    Old config: 0/4 named, 8.95 inside/season. Chosen: 4/4, 7.86 inside/season, depth correlation 0.179.
  - Caveats: tuned toward specific teams (not leave-one-out), on local data before the Nov prod recompute, and
    its D1 filter is `team__is_d1` (today's D1), not the per-season `d1_q` the view uses.

## 3. Check vs 2005–2026 (prod Selection Sunday snapshots)

| | Inside | Outside |
|---|---|---|
| Champions | **19 / 21** | UConn 2011, UConn 2014 |
| Final Four teams (incl. champions) | **45 / 84** (54%) | 39 |
| Teams inside per season | median **8**, range 6–10 | |

Champions outside:

| Season | Team | Tempo | Adj EM | Rank | Margin |
|---|---|---|---|---|---|
| 2011 | Connecticut | 65.35 | 20.40 | 16 | −2.27 |
| 2014 | Connecticut | 64.12 | 18.27 | 25 | −4.36 |

Champions inside only barely (each is the extreme-pace elite team that sets that season's top corner; these are
the sweep's 4 targets):

| Season | Team | Tempo | Corner | Margin |
|---|---|---|---|---|
| 2009 | North Carolina | 73.16 | right top 73.9 | +0.33 |
| 2005 | North Carolina | 74.51 | right top 75.3 | +0.65 |
| 2019 | Virginia | 60.76 | left top 60.0 | +0.69 |
| 2026 | Michigan | 70.91 | right top 71.7 | +1.14 |

Per season (snapshot rows; FF = champion + runner-up + other two semifinalists):

| Season | Teams | Avg tempo | y_bot | Tempo corners (LT / LB / RB / RT) | Elite | Inside | FF inside | Champion |
|---|---|---|---|---|---|---|---|---|
| 2005 | 332 | 66.9 | 22.5 | 65.0 / 66.7 / 69.4 / 75.3 | 10 | 8 | 4/4 | UNC in (+0.65) |
| 2006 | 334 | 66.6 | 20.6 | 62.6 / 66.2 / 70.7 / 73.6 | 10 | 7 | 1/4 | Florida in |
| 2007 | 336 | 66.5 | 22.3 | 59.8 / 64.8 / 69.2 / 73.4 | 11 | 9 | 3/4 | Florida in |
| 2008 | 341 | 66.7 | 21.9 | 61.9 / 65.2 / 70.7 / 74.2 | 11 | 6 | 3/4 | Kansas in |
| 2009 | 347 | 66.1 | 22.7 | 64.0 / 66.2 / 68.0 / 73.9 | 11 | 9 | 2/4 | UNC in (+0.33) |
| 2010 | 347 | 66.5 | 23.0 | 59.6 / 65.4 / 69.0 / 71.6 | 11 | 6 | 1/4 | Duke in |
| 2011 | 346 | 66.0 | 22.7 | 57.1 / 63.7 / 67.5 / 71.1 | 11 | 9 | 1/4 | UConn **out** |
| 2012 | 346 | 65.5 | 20.8 | 63.5 / 65.5 / 67.0 / 71.8 | 11 | 9 | 3/4 | Kentucky in |
| 2013 | 347 | 65.3 | 21.5 | 60.1 / 64.5 / 66.0 / 68.6 | 12 | 8 | 2/4 | Louisville in |
| 2014 | 351 | 65.8 | 22.6 | 59.7 / 63.6 / 66.0 / 69.0 | 11 | 8 | 1/4 | UConn **out** |
| 2015 | 351 | 64.3 | 22.8 | 57.5 / 61.8 / 64.8 / 69.9 | 11 | 8 | 3/4 | Duke in |
| 2016 | 351 | 68.4 | 22.4 | 60.7 / 66.9 / 69.4 / 72.3 | 11 | 8 | 1/4 | Villanova in |
| 2017 | 351 | 68.8 | 24.7 | 63.8 / 68.7 / 71.0 / 73.9 | 11 | 7 | 2/4 | UNC in (+1.03) |
| 2018 | 351 | 68.7 | 21.4 | 59.7 / 67.7 / 69.7 / 72.3 | 11 | 7 | 2/4 | Villanova in |
| 2019 | 353 | 68.4 | 22.9 | 60.0 / 66.3 / 69.5 / 75.8 | 11 | 9 | 3/4 | Virginia in (+0.69) |
| 2021 | 347 | 68.7 | 18.6 | 63.8 / 67.3 / 71.0 / 75.0 | 11 | 8 | 3/4 | Baylor in |
| 2022 | 358 | 67.5 | 22.4 | 62.7 / 67.5 / 70.3 / 73.5 | 11 | 6 | 1/4 | Kansas in |
| 2023 | 363 | 67.4 | 19.6 | 61.5 / 65.2 / 69.4 / 72.9 | 11 | 8 | 1/4 | UConn in |
| 2024 | 362 | 67.8 | 21.5 | 62.9 / 67.3 / 70.6 / 73.4 | 11 | 10 | 2/4 | UConn in |
| 2025 | 364 | 67.3 | 24.4 | 61.2 / 65.8 / 69.6 / 75.0 | 11 | 8 | 3/4 | Florida in |
| 2026 | 365 | 67.5 | 25.0 | 63.5 / 66.0 / 69.0 / 71.7 | 11 | 8 | 3/4 | Michigan in (+1.14) |
| **2027** (full-season) | 365 | 69.0 | 21.7 | 65.8 / 69.2 / 70.9 / 75.4 | 11 | **8** | – | – |

All 39 Final Four teams outside are listed in `audit_output.txt`. Most are simply not top-11 in Adj EM; the pace
cuts that cost a top-10 team its spot include Georgetown 2007 (tempo 60.5), UNC 2008 (73.5), West Virginia
2010 (63.1), UNC 2016 (71.5), Houston 2025 (62.0, runner-up, rank 4).

## 4. Season-by-season behaviour

- Never empty, never crowded: 6–10 inside every season (2027: 8). The bottom edge is a percentile, so the
  count is about the same every year by construction.
- Never off the chart: ECharts autoscales both axes to include the outline. Checked 2005, 2019 and 2026 on prod.
  In 2019 the top-left corner sits right at the axis minimum (60.0), still visible.
- Tempo bounds are not fixed: all corners come from that season's elite tempos. The 30-second shot clock
  (2015–16) moved average tempo from 64.3 to 68.4 and the corners moved with it (bottom-left 61.8 → 66.9), so
  the era change doesn't push teams in or out.
- Narrow flat bottoms (1.5–1.8 tempo points in 2009, 2012, 2013, 2027) mean most elite teams are judged on a
  slant; small tempo changes move them in or out.
- The extreme-pace team that defines a corner is judged by a slant anchored on itself, so its status depends
  on `PACE_PAD` (0.75). The four thin-margin champions above are all corner-setters; a ratings recompute could
  flip any of them.
- 2005 had exactly 10 elite teams, the minimum before the all-teams fallback kicks in.

## 5. 2027 today

Full-season rows (no Selection Sunday snapshot yet): **8 teams inside**. y_bot 21.7, tempo corners
65.8 / 69.2 / 70.9 / 75.4; average tempo 69.0, the fastest season in the sample.

## 6. Copy that disagrees with the chart

- **Page text** (`web/src/app/ncaa/viz/trapezoid/page.tsx:390-395`): says the boundaries are "computed dynamically
  from percentiles of the filtered dataset" and "adjust automatically based on ... your selected filters
  (Conference and Top Teams)". Wrong: the backend uses all D1 teams and ignores filters. "Optimal tempo" (:382)
  oversells it; there is no optimum, just a typical-pace band.
- **Glossary `trapezoid`** (`packages/core/src/lib/glossaryContent.ts:378`): says AdjO on x and AdjD on y,
  colour-coded by seeding, quadrant reading against average lines. Wrong axes (tempo vs Adj EM), no seeding
  colours (logos; dots are green inside / blue outside), and the inside test isn't a quadrant.
- **Methodology `trapezoid-of-excellence`** (`packages/core/src/lib/methodologyContent.ts`): mostly right.
  - "Teams outside appear with reduced emphasis": no; every logo has the same opacity (0.9).
  - Example "AdjEM +22 ... sits comfortably inside": y_bot ranges 18.6–25.0, so +22 is below the bottom edge in 13
    of 21 seasons (e.g. 2026, y_bot 25.0).
  - "Strong teams outside the trapezoid can and do win championships": twice in 21 (both UConn).
  - "The exact percentile is internal to Macfax": it's 97th, and the API returns it.
- **Backend docstring** (`trapezoid_views.py:4`): "boundaries based on the filtered dataset", which contradicts
  the class docstring and the code.
- **README.md:143**: `GET /viz/trapezoid/` described as "Four Factors trapezoid data".
- Crystal Ball reuses `compute_trapezoid_boundaries` / `is_inside_trapezoid` as one of its 15 checks, so any
  change to the shape also changes Crystal Ball scores.
