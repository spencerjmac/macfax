# NBA team ratings: why they aren't centred (read-only diagnosis)

2026-11-28. No code or data changed; every re-solve ran in memory against the local DB, whose
2005–2026 regular-season ratings match prod on all 660 team-seasons (5a). Code read at main f21ae7d.
`claude/efficiency-landscape-plan.md` does not exist on disk or in git history, so the background
came from `macfax-runs/nba-landscape/notes.md` (5a) only.

Scripts: `centering_diag.py` (the whole analysis, read-only, `uv run python manage.py shell <` from
`backend/`). Outputs: `seasons.csv`, `variants.csv`, `team_shifts.csv` (every team, every variant),
`matchup.csv`, `luck.csv`, `landscape_cutoffs_fullfix.txt`, `run.log`.

## Summary

- **Reproduced exactly.** Today's engine and config (HCA 2.1, B2B 2.1, rest 0.4, 8 iterations,
  prior 5 games at 115) rebuild every stored 2005–2026 row to within 1e-13. 5a guessed that the May
  2026 rows came from different code or config. They don't; that guess was wrong.
- **Three separate effects, all in `services/ratings_engine.iterative_adjust`:**
  1. **B2B and rest are one-sided (main cause).** Each team's context is removed from its own
     offence and defence rows but not from the opponent's matching rows. So over a season the
     league-average offence and defence (`lg_avg_off`, `lg_avg_def`) differ by Δ = −2 × (mean
     context). The solver never re-centres, so every iteration adds about (1+s)·Δ to the league-mean
     net (s ≈ 0.943, the games' share of each team's weight). After the fixed 8 iterations:
     mean net ≈ 12.8 × Δ. The sign matches in all 23 seasons.
  2. **Possession weights (small).** A game's points carry the scoring team's possession weight in
     its offence row but the opponent's weight in the matching defence row. The leftover is −0.25
     to −0.4 net at 8 iterations, and −0.5 to −1.0 if run to convergence. One shared weight per game
     removes it exactly.
  3. **Level inflation (O and D, not net).** Every team starts at 115 and the league level
     oscillates and decays by s⁸ ≈ 0.63 over 8 iterations, so both mean Adj O and mean Adj D end
     about 0.63 × (115 − league pts/100) too high on average. The O/D average is +5.8 to +7.4 per 100
     in 2005–2016 and +1.4 to +5.5 since 2017. The net offset splits it unevenly: O alone is up to
     +10.8 (2012), D up to +6.5. This is a separate defect from the net offset.
- **The shift is almost uniform.** Re-centring the stored rows changes no rank by construction.
  Fixing the mechanism itself (symmetric context + one weight per game + convergence) moves teams
  non-uniformly by SD 0.08–0.17 net (largest single team 0.42) inside a season. That changes
  151 of 660 ranks, by at most 3 places. It would move 2 Landscape counts by one each: Contender
  81 → 80/88, Playoff 302 → 300/330 (91.5% → 90.9%).
- **Consumers hit hardest:** the Luck chart (league-wide "luck" of −13.6 to +6.7 wins per team
  per season, which should be 0), matchup projected scores (totals +4 to +13 points too high in
  every season), and every displayed Adj O / Adj D / Adj Net value. Spreads, win probabilities,
  Crystal Ball, the Landscape lines and Wins Added are essentially shift-proof.

## 1. Mechanism

Code (main): context per team-game at
[ratings_engine.py:116–123](../../macfax/backend/services/ratings_engine.py): +HCA home / −HCA away,
−B2B penalty, or +0.4 per extra rest day (up to 3). It is removed from that team's rows only (:126–127):

    ctx_ortg = raw_ortg − ctx      (the team's own points)
    ctx_drtg = raw_drtg + ctx      (the opponent's points)

League averages are taken from those rows (:134–135) and every team starts at the 115 prior (:105). Each
of 8 iterations (:138, config `iterations: 8`) sets offence = weighted mean of
`ortg + (lg_avg_off − opp adj_def)` and defence = weighted mean of `drtg + (lg_avg_def − opp adj_off)`,
with weight max(poss/100, 0.5) per row (:156–162) plus 5 prior games. Nothing re-centres.

**Why home/away cancels and B2B/rest don't.** Points scored by team A in a game appear twice: in A's
offence row (adjusted by −ctx_A) and in B's defence row (adjusted by +ctx_B). Those agree only when
ctx_A = −ctx_B. Home/away always satisfies that (+h, −h). A back-to-back (−2.1) or rest bonus (+0.4/day)
applies to one team only, so the two rows of the same points get different adjustments. Summed over a
season, mean(ctx_ortg) − mean(ctx_drtg) = −2 × mean(ctx), which is non-zero whenever B2B and rest
bonuses don't balance (`ctx_mean` in `seasons.csv`):

- B2B-heavy seasons (2005–2017, 2021, 2012 lockout) have a negative mean context, so Δ > 0 and the
  league looks too good.
- Since 2018 (fewer B2Bs, more rest days) the mean context is positive, so Δ < 0.

**Why a small Δ becomes a large offset.** Averaged over teams, one iteration does
`net' = (1+s)·Δ + s·net` (s = games' share of a team's total weight ≈ 82/87). Starting from net 0,
8 iterations give `(1+s)(1−s⁸)/(1−s)·Δ ≈ 12.8·Δ`. The convergence check (:179) never stops it early
because the mean keeps moving. Run to convergence it would be about 34·Δ (`current (asymmetric),
converged`: −8.2 to +15.9).

**Confirmation.**
- With one shared weight per game, the current engine gives 2005 +2.86, 2012 +7.58, 2020 −3.16 and
  2026 −1.09, against 12.8·Δ = +2.90, +8.13, −3.12 and −1.07.
- The stored offsets (+2.47, +7.33, −3.47, −1.35) are those values plus the possession-weight
  effect (2).
- With symmetric context, one weight per game and convergence, the league-mean net is 0.000 in
  every season.

The level problem (3) follows from the same recurrence on O + D:
`(O+D)' = (1+s)(lgO+lgD) − s(O+D)`. The start error (230 − league O+D) shrinks by s⁸ ≈ 0.63 in 8 iterations
and keeps alternating sign; it doesn't reach zero.

## 2. Per season: league averages vs actual points per 100

Actual = total points ÷ total possessions × 100 over the counted regular-season games. 12.8·Δ is the
predicted offset from effect (1) alone. The last column is the current engine rerun with one weight per
game (effect 2 removed), done for four seasons.

| Season | Actual pts/100 | Mean Adj O | Mean Adj D | Mean Adj Net | O − actual | D − actual | lgO − lgD (Δ) | 12.8·Δ | Equal-weight engine |
|---|---|---|---|---|---|---|---|---|---|
| 2005 | 103.08 | 111.54 | 109.07 | +2.47 | +8.46 | +5.99 | +0.227 | +2.90 | +2.86 |
| 2006 | 103.42 | 111.24 | 109.59 | +1.64 | +7.82 | +6.17 | +0.163 | +2.09 |  |
| 2007 | 103.73 | 111.86 | 109.30 | +2.55 | +8.13 | +5.57 | +0.224 | +2.86 |  |
| 2008 | 104.75 | 112.11 | 109.85 | +2.26 | +7.36 | +5.10 | +0.202 | +2.58 |  |
| 2009 | 105.44 | 112.14 | 110.33 | +1.80 | +6.70 | +4.89 | +0.168 | +2.15 |  |
| 2010 | 104.89 | 112.21 | 109.92 | +2.29 | +7.32 | +5.03 | +0.210 | +2.68 |  |
| 2011 | 104.48 | 112.02 | 109.74 | +2.29 | +7.54 | +5.26 | +0.206 | +2.63 |  |
| 2012 | 101.85 | 112.61 | 105.29 | +7.33 | +10.76 | +3.44 | +0.636 | +8.13 | +7.58 |
| 2013 | 103.12 | 111.22 | 109.47 | +1.75 | +8.10 | +6.35 | +0.168 | +2.14 |  |
| 2014 | 104.01 | 111.50 | 110.06 | +1.44 | +7.49 | +6.05 | +0.144 | +1.84 |  |
| 2015 | 103.02 | 111.47 | 109.34 | +2.12 | +8.45 | +6.32 | +0.197 | +2.51 |  |
| 2016 | 103.90 | 111.34 | 110.25 | +1.10 | +7.44 | +6.35 | +0.111 | +1.42 |  |
| 2017 | 106.23 | 111.73 | 111.65 | +0.08 | +5.50 | +5.42 | +0.036 | +0.46 |  |
| 2018 | 106.18 | 110.72 | 112.66 | -1.94 | +4.54 | +6.48 | -0.126 | -1.61 |  |
| 2019 | 107.87 | 111.00 | 113.77 | -2.77 | +3.13 | +5.90 | -0.189 | -2.42 |  |
| 2020 | 108.07 | 110.43 | 113.89 | -3.47 | +2.36 | +5.82 | -0.244 | -3.12 | −3.16 |
| 2021 | 109.87 | 113.63 | 112.20 | +1.43 | +3.76 | +2.33 | +0.135 | +1.72 |  |
| 2022 | 109.36 | 112.02 | 113.80 | -1.78 | +2.66 | +4.44 | -0.117 | -1.50 |  |
| 2023 | 112.09 | 112.78 | 115.11 | -2.33 | +0.69 | +3.02 | -0.159 | -2.03 |  |
| 2024 | 112.51 | 113.13 | 115.02 | -1.89 | +0.62 | +2.51 | -0.124 | -1.58 |  |
| 2025 | 111.64 | 113.16 | 114.38 | -1.22 | +1.52 | +2.74 | -0.067 | -0.86 |  |
| 2026 | 112.73 | 113.50 | 114.85 | -1.35 | +0.77 | +2.12 | -0.084 | -1.07 | −1.09 |

(2012 had 66 games per team, so s ≈ 0.93 and the multiplier is ≈ 12.1, which gives +7.7.)

The two columns of the level problem (3) are "O − actual" and "D − actual": both sides are too high in every
season, by more in the early years when real scoring (~103) was furthest from the 115 start.

## 3. Is the shift uniform? Re-solves in memory

Each variant is compared with the stored rows team by team. "Shift" = new net − stored net; the
non-uniform part is the shift minus that season's mean shift. 2027 is left out because the local 2027
ratings predate the local 2027 games (it doesn't reproduce).

| Variant (all solved in memory, 2005–2026) | League mean net | Shift spread within season: SD median (max) | Largest non-uniform part | Team-seasons with a rank change | Largest rank move | Min Spearman |
|---|---|---|---|---|---|---|
| recentre_after (stored, O and D re-anchored to actual pts/100) | +0.00 to +0.00 | 0.000 (0.000) | 0.00 | 0/660 (0 seasons) | 0 | 1.0000 |
| symmetric (8 iters, start 115) | -0.42 to -0.21 | 0.138 (0.164) | 0.43 | 160/660 (22 seasons) | 2 | 0.9942 |
| symmetric, converged, start at league avg | -0.97 to -0.54 | 0.137 (0.164) | 0.43 | 160/660 (22 seasons) | 2 | 0.9942 |
| HCA only (no B2B/rest), converged | -0.98 to -0.54 | 0.087 (0.134) | 0.27 | 98/660 (17 seasons) | 3 | 0.9960 |
| current (asymmetric), converged | -8.18 to +15.93 | 0.004 (0.017) | 0.04 | 2/660 (1 seasons) | 1 | 0.9996 |
| full fix: symmetric + per-game weight, converged, start at league avg | -0.00 to -0.00 | 0.133 (0.167) | 0.42 | 151/660 (22 seasons) | 3 | 0.9942 |

Reading it:
- **Re-centring the stored rows** (subtract each season's offset; re-anchor O and D to actual pts/100)
  is uniform by construction: no rank changes anywhere.
- **The current engine run to convergence** barely reorders anyone (2 rank swaps in 660): the drift
  itself is almost perfectly uniform across teams. That's why ranks, gaps and z-scores were safe all along.
- **Fixing the mechanism** (symmetric context, with or without the per-game weight) is not a pure
  shift. B2B and rest adjustments now also move the opponent, so teams that faced many tired or
  rested opponents move relative to the rest: SD 0.08–0.17 net per season, the largest single team
  0.42. 151–160 of 660 team-seasons change rank, almost all by one place, at most 3.
  Dropping B2B/rest entirely ("HCA only") moves 98, at most 3 places.

Full fix (symmetric context + one weight per game + converged + start at league average), per season:

| Season | Shift (mean) | Shift SD | Largest non-uniform part | Teams changing rank | Largest move |
|---|---|---|---|---|---|
| 2005 | -2.47 | 0.157 | 0.34 | 4 | 2 |
| 2006 | -1.64 | 0.167 | 0.34 | 14 | 2 |
| 2007 | -2.55 | 0.114 | 0.30 | 8 | 3 |
| 2008 | -2.26 | 0.164 | 0.37 | 7 | 2 |
| 2009 | -1.80 | 0.141 | 0.30 | 7 | 2 |
| 2010 | -2.29 | 0.147 | 0.39 | 6 | 2 |
| 2011 | -2.29 | 0.151 | 0.42 | 2 | 1 |
| 2012 | -7.33 | 0.149 | 0.34 | 9 | 2 |
| 2013 | -1.75 | 0.138 | 0.29 | 10 | 1 |
| 2014 | -1.44 | 0.133 | 0.28 | 8 | 1 |
| 2015 | -2.12 | 0.143 | 0.33 | 8 | 2 |
| 2016 | -1.09 | 0.115 | 0.28 | 12 | 2 |
| 2017 | -0.08 | 0.115 | 0.26 | 8 | 1 |
| 2018 | +1.94 | 0.091 | 0.20 | 4 | 1 |
| 2019 | +2.77 | 0.078 | 0.19 | 6 | 1 |
| 2020 | +3.47 | 0.103 | 0.29 | 8 | 1 |
| 2021 | -1.43 | 0.144 | 0.30 | 8 | 1 |
| 2022 | +1.78 | 0.110 | 0.25 | 5 | 2 |
| 2023 | +2.33 | 0.093 | 0.18 | 9 | 2 |
| 2024 | +1.89 | 0.082 | 0.15 | 2 | 1 |
| 2025 | +1.22 | 0.089 | 0.20 | 4 | 1 |
| 2026 | +1.35 | 0.081 | 0.18 | 2 | 1 |

**Landscape rank lines under the full fix** (`landscape_cutoffs_fullfix.txt`): 26 team-seasons cross the
top-7/10/15 cutoffs, every one by swapping with its neighbour:

| Line | Stored ranks | Full-fix ranks |
|---|---|---|
| Champion (top 7) | 22/22 champions | 22/22 |
| Contender (top 10) | 81/88 conference finalists | 80/88 (2020 MIA 10th → 11th) |
| Playoff (top 15) | 302/330 made playoffs (91.5%) | 300/330 (90.9%) |

The captions (81, 92%) would need updating. Re-centring alone changes none of them.

## 4. Consumers of absolute NBA Adj Net / O / D

"Shift" means re-centring each season (uniform). "Full fix" means re-solving with symmetric context,
which is slightly non-uniform. Numbers come from the tables below or are stated as estimates.

| # | Consumer | What it uses | Effect of a per-season shift | Effect of the full fix |
|---|---|---|---|---|
| 1 | Rankings API + `NBARankingsTable`, NBA hub, team page tiles (`nba/views.py` `NBARankingsViewSet`, `NBATeamDetailView`, serializer fields `adj_off/adj_def/adj_net/rank_adj_net`) | displays values; ranks by net | every value moves by the season's offset (net −7.3 to +3.5; O down 0.6–10.8, D down 2.1–6.5 when re-anchored to actual pts/100); ranks unchanged | values as shift; 151/660 ranks move ≤3 |
| 2 | Efficiency Landscape (`api/nba_landscape_views.py`) | dots at full-precision O/D; lines = rank midpoints; `max_net` label | dots and lines move together, so the picture and counts are unchanged; axis numbers and Max Net label move | 26 cutoff swaps; Contender 80/88, Playoff 300/330 |
| 3 | Matchup projection (`NBAMatchupView` → `api.matchup_engine.forecast_game`: O_A·D_B / nat_avg, nat_avg = league mean Adj O) | spread, win prob, projected points, total | **Total and projected points**: driven by the inflated O/D level, +4.3 to +12.6 total points per game in every season (table below). **Spread/win prob**: nearly shift-proof; mean change 0.004–0.20 pts, max 0.9 (2012) | totals correct to ±0.1; margin change mean 0.11–0.26, max 1.3; margin MAE vs actual equal or 0.01–0.02 better |
| 3b | Playoff blend in the matchup (`_get_blended_ratings`, weight up to 0.7) | playoff-type rows | those rows are worse: mean net −4.8 to −6.3, mean O 99–107 (5 seasons checked), so blended totals drop during the playoffs; margins mostly cancel (both teams blended) | playoff rows need the same fix |
| 4 | Model calibration (`nba_eval_model` → `NBAModelCalibration`: HCA, sigma, OLS scale) | net differences + intercept | shift-proof | small refit change |
| 5 | **Luck chart** (`api/nba_luck_chart_views.py`, `/api/viz/nba-luck-chart/`) | Pythagorean O¹⁴/(O¹⁴+D¹⁴) × games | **League-wide bias**: average "wins above expected" per team −13.6 (2012), −6.1 (2007), +6.7 (2020), +3.0 (2026); should be 0. Per-team change up to 16 wins. The league-average line moves with the offset | bias gone (±0.4) |
| 6 | NBA Crystal Ball (`api/nba_crystal_ball_views.py`) | net rank ≤ 7, net z ≥ 1.0, off rank ≤ 15, def rank ≤ 18, weakness rank ≤ 25, FFI/eFG/TOV z | shift-proof (ranks and z-scores); only the displayed "Adj Net +x" strings move | a few rank checks can flip at those cutoffs (not counted per check) |
| 7 | Outlook win projection (`compute_nba_team_outlooks`: wins = 41 − WINS_PER_EM·league_mean + EM·WINS_PER_EM; WINS_PER_EM 2.46) | projected EM (PV path, centred) | wins shift-proof; WINS_PER_EM is a slope, shift-proof | small |
| 7b | Outlook projected Adj O / Adj D (`_league_rating_averages`) and tiers (`nba-outlook-helpers.ts`: net ≥ 6 / 3.5 / 1.5) | league mean stored O and D; tier falls back to seeded `adj_net_rating` | projected O and D carry the level inflation, and projected O − D differs from projected net by the source season's offset (2026: −1.35). The fallback tier uses uncentred seeded 2026 values (`seed_team_outlooks.py`), about 1.35 low | as shift |
| 7c | Outlook calibrations: `diagnose_nba_projection_variance` D1 (persistence slope through the origin on raw `adj_net`), `backtest_outlook_pipeline` (projected vs actual `adj_net`), `derive_nba_slope` (centred) | uncentred targets | D1: the offsets enter a through-origin slope (2018–2026 all negative, so consecutive seasons share sign); outlook net error includes the target season's offset (2026: −1.35). `derive_nba_slope` is centred, so shift-proof | same; needs a rerun |
| 8 | Box BPR → native BPR / MPR / Wins Added (`nba/analytics/box_bpr.py` `opp_quality`; `nba_fit_box_pooled`, ridge, pooled 2006–2026) | mean opponent `adj_net` as a feature | coefficients (2027 model) −0.011 off, −0.042 def per point, so each player's box value moves +0.18 to −0.39 uniformly in a season. Native-1 ratings are stored centred per season (`rating_scale.py`), which removes the uniform part. The pooled fit sees the season offsets (range 10.8 points vs feature SD 2.5) as feature noise; size unknown without a refit, expected small. `on_off_delta` also uses team `adj_net` but the `box_only` recipe drops it. Wins Added divisor was fit with season fixed effects, so shift-proof | refit needed |
| 8b | Box model cache (`box_model_inputs_fingerprint`) | hashes team `adj_net` | any ratings recompute invalidates every cached model: retrain ~17–31 min on the next nightly | same |
| 9 | Injury engine | O/D deltas | shift-proof | none |
| 10 | Expo app | — | no NBA endpoints (`apps/expo/src/lib/api.ts` maps NCAA rows only) | none |
| 11 | Content exports | — | `tools/export_powerbi_blueprint.py`, `tools/export_slides.py`, `ncaa/.../export_season_csv.py` are NCAA; `export_offseason_moves` doesn't read ratings | none |
| 12 | Per-game `NBATeamGameStats.adj_ortg/adj_drtg` | — | never populated (0 of 57,276 rows) | none |

Matchup totals and Luck chart by season (stored vs full fix; matchup uses each season's own
`NBAModelCalibration` HCA/sigma/OLS scale, every counted regular-season game):

| Season | Actual avg total | Predicted total, stored | Predicted total, full fix | Margin change mean / max | Margin MAE stored → full fix | Luck: avg wins above expected, stored → full fix |
|---|---|---|---|---|---|---|
| 2005 | 194.4 | 205.7 (+11.3) | 194.4 | 0.21 / 0.7 | 8.63 → 8.63 | -6.0 → +0.0 |
| 2006 | 194.0 | 205.6 (+11.6) | 194.0 | 0.19 / 0.7 | 8.93 → 8.93 | -4.1 → -0.1 |
| 2007 | 197.5 | 208.0 (+10.5) | 197.5 | 0.15 / 0.6 | 9.27 → 9.26 | -6.1 → +0.1 |
| 2008 | 199.8 | 209.5 (+9.7) | 199.8 | 0.20 / 0.7 | 9.14 → 9.14 | -5.2 → +0.0 |
| 2009 | 199.9 | 209.2 (+9.3) | 199.8 | 0.16 / 0.7 | 8.82 → 8.82 | -4.3 → -0.0 |
| 2010 | 200.9 | 210.5 (+9.6) | 200.9 | 0.18 / 0.8 | 9.13 → 9.13 | -5.5 → -0.1 |
| 2011 | 199.1 | 209.1 (+10.0) | 199.1 | 0.19 / 0.9 | 8.62 → 8.61 | -5.5 → -0.1 |
| 2012 | 192.5 | 199.1 (+6.5) | 192.6 | 0.26 / 1.3 | 9.18 → 9.17 | -13.6 → -0.2 |
| 2013 | 196.1 | 208.2 (+12.1) | 196.1 | 0.19 / 0.6 | 9.00 → 9.01 | -4.2 → +0.1 |
| 2014 | 202.0 | 213.7 (+11.7) | 202.1 | 0.16 / 0.6 | 8.98 → 8.98 | -3.5 → -0.1 |
| 2015 | 200.0 | 212.2 (+12.2) | 200.1 | 0.19 / 0.6 | 9.20 → 9.19 | -5.1 → -0.0 |
| 2016 | 205.3 | 217.9 (+12.6) | 205.4 | 0.14 / 0.5 | 9.00 → 9.00 | -2.5 → +0.1 |
| 2017 | 211.2 | 222.0 (+10.8) | 211.2 | 0.13 / 0.5 | 9.78 → 9.78 | -0.1 → +0.2 |
| 2018 | 212.7 | 225.7 (+13.0) | 212.7 | 0.20 / 0.8 | 10.57 → 10.56 | +4.6 → -0.0 |
| 2019 | 222.4 | 234.5 (+12.1) | 222.5 | 0.15 / 0.5 | 9.97 → 9.96 | +6.5 → -0.1 |
| 2020 | 223.6 | 235.7 (+12.1) | 223.7 | 0.14 / 0.5 | 9.74 → 9.74 | +6.7 → -0.4 |
| 2021 | 224.2 | 229.0 (+4.8) | 224.2 | 0.19 / 0.7 | 10.68 → 10.68 | -3.0 → -0.0 |
| 2022 | 221.2 | 230.2 (+9.0) | 221.3 | 0.18 / 0.6 | 11.03 → 11.02 | +4.1 → -0.1 |
| 2023 | 229.4 | 235.5 (+6.1) | 229.5 | 0.19 / 0.8 | 10.13 → 10.12 | +5.4 → -0.1 |
| 2024 | 228.4 | 233.6 (+5.2) | 228.5 | 0.15 / 0.5 | 10.79 → 10.78 | +4.3 → -0.1 |
| 2025 | 227.7 | 233.1 (+5.5) | 227.7 | 0.15 / 0.5 | 10.85 → 10.84 | +2.8 → -0.0 |
| 2026 | 231.2 | 235.5 (+4.3) | 231.3 | 0.11 / 0.4 | 11.09 → 11.09 | +3.0 → -0.1 |

## 5. Fix options

All options need the same base recompute: NBA regular and playoff team ratings, all seasons. The
differences are in what else moves and what has to be re-validated.

| Option | What changes | Net centred? | O/D level right? | Ranks | Tables to recompute | Backtests to rerun before approval |
|---|---|---|---|---|---|---|
| **A. Re-centre after the solve**: at the end of `nba_compute_ratings` (or the engine), shift O and D so their league means equal actual pts/100 (net mean 0) | values only | yes, exactly | yes | **none change** | `NBATeamSeasonRatings` regular + playoffs, 2005–2027 (`nba_compute_ratings --season Y`, both season types). `NBAModelCalibration` (`nba_eval_model`). Box chain: the `opp_quality` feature changes per season, so cache miss → `nba_fit_box_pooled` / `nba_compute_box_bpr` → `nba_compute_native_bpr` → MPR; Wins Added (`nba_recompute_wins_added --all`). `TeamSeasonOutlook` (`compute_nba_team_outlooks`); seeded outlook values (`seed_team_outlooks.py`) are hard-coded stored numbers | Box/native recipe check (`nba_fit_box_pooled` LOSO CV, T.1 holdout as in Phase 4); WA_DIVISOR slope check; outlook (`backtest_outlook_pipeline`, `diagnose_nba_projection_variance`, `derive_nba_slope`); `nba_eval_model`. A matchup totals check (this run's `matchup.csv` is the only one; there is no NBA totals backtest). Landscape and Crystal Ball need none: ranks and z-scores don't move |
| **B. Symmetric context**: per game, Δ = (ctx_A − ctx_B)/2 on A's offence and B's defence (and the reverse). Keeps 8 iterations and the 115 start | removes the cause; home/away unchanged; B2B/rest now also adjust the opponent (pairwise effect kept) | mostly: −0.21 to −0.42 left (possession weights) | no, still inflated by 0.63 × (115 − league) | 160/660 move, ≤ 2 | as A | as A, plus `backtest_nba_checklist` (Crystal Ball ranks), Landscape `compare_methods.py` / `check_api_lines.py` with a caption review, and re-derivation of the B2B/HCA/rest constants (`nba_eval_model`), since their meaning changes |
| **C. Full fix**: B + one possession weight per game (mean of both teams') + iterate to convergence (~180–240 iterations, tol 1e-7) starting at league average | removes all three effects | yes, 0.000 | yes (within 0.07) | 151/660 move, ≤ 3; Landscape Contender 80/88, Playoff 300/330 | as A | as B. Margin MAE vs actual was the same or 0.01–0.02 better in this run. Nightly compute cost goes from 8 to ~200 iterations (still seconds) |
| **D. Drop B2B/rest (HCA only)** | context reduced to home/away | no: −0.54 to −0.98 left (weights) unless the per-game weight is added too | only if converged from league average | 98/660 move, ≤ 3 | as A | as B; also loses the B2B information that `nba_eval_model` measured |
| **E. Compensate at read time** (APIs subtract the season mean; matchup/luck use actual league level) | no stored change | per consumer | per consumer | none | none | every consumer in section 4 must be changed and checked one by one; stored values, the box feature and the outlook inputs stay wrong |

Notes that apply to any option:
- The box model cache key includes team `adj_net`, so the first nightly after the recompute retrains
  (~17–31 min, inside the 120-minute NBA timeout).
- Playoff-type rating rows are off-centre by much more (mean net −4.8 to −6.3, 5 seasons checked).
  They come from the same engine with fewer games and should be recomputed in the same pass.
- Option A is uniform, so the Landscape and Crystal Ball calibrations (rank and z-based) stay valid
  as written. B, C and D change ranks, so those captions and thresholds need the rerun listed.
