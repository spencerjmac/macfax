# NBA centring follow-up: out-of-sample test, constants, NCAA (read-only)

2026-11-28. No code or data changed. Code at main f21ae7d; local DB (2005–2026 NBA regular ratings equal prod).
Scripts in this folder, run from `backend/` with `uv run python manage.py shell < <script>`:
`derive_constants.py` → `constants.json/.txt`; `walkforward.py` → `games.csv` (every predicted game, every
variant), `summary_by_season.csv`, `walkforward.log`; `ncaa_check.py` → `ncaa_check.txt`.

## 1. Out-of-sample test

**Setup.**
- Walk-forward by week, 2005–2026. At each weekly snapshot d (the first one 21 days after opening
  night), ratings are built only from counted regular-season games dated before d. They predict
  every game in the following 7 days: 23,142 games.
- The first three weeks of each season aren't predicted, for any variant.
- Prediction is the production matchup path, `api.matchup_engine.forecast_game`, using each
  variant's Adj O/D and net, `nat_avg_ortg` = the variant's mean Adj O, and pace = each team's mean
  possessions so far. The same parameters go to every variant: HCA = previous season's mean home
  margin, σ = `NBA_SIGMA_DEFAULT` 12, no OLS scale. (The stored `NBAModelCalibration` rows cover only
  2016–2026, mostly lack σ, and were fit on earlier ratings.)
- Win-probability log loss is also shown from `nba_eval_model`'s own formula,
  sigmoid((net_h − net_a + 2.1)/10).

Variants:
- **current:** production `iterative_adjust`.
- **A:** current, then O and D shifted so their means equal the training games' points per 100.
- **C:** symmetric context, one weight per game, converged from the league average.
- **C2/C3:** C with the step 2 constants.

Overall (23,142 games):

| Variant | Margin MAE | Log loss (forecast_game, σ 12) | Log loss (nba_eval_model logistic) | Total bias | Total MAE |
|---|---|---|---|---|---|
| Current engine | 9.972 | 0.6105 | 0.6165 | +4.59 | 15.438 |
| A: re-centre + re-anchor | 9.972 | 0.6105 | 0.6165 | -1.63 | 14.773 |
| C: symmetric, per-game weight, converged | 9.973 | 0.6106 | 0.6166 | -1.55 | 14.773 |
| C with re-derived HCA/B2B (rest 0.4) | 9.973 | 0.6106 | 0.6166 | -1.55 | 14.773 |
| C with re-derived HCA/B2B + rest 0.108 | 9.972 | 0.6105 | 0.6165 | -1.55 | 14.773 |

- **Margin and win probability:** the five variants are the same to the third decimal: margin MAE
  9.97 and log loss 0.6105–0.6106 for all. Centring cancels in the net difference a prediction uses,
  and C's non-uniform moves (SD ≈ 0.1 net) are too small to show up.
- **Totals:** the current engine over-predicts by +4.6 on average. Its bias grows with games played
  (November +0.8, December +2.2, January +4.6, March +7.1, April +6.7), as expected from the level
  inflation compounding as a team's game weight grows.
- A and C remove that and cut total MAE from 15.44 to 14.77 (−0.67 per game). They share a small
  under-prediction instead: −1.6 overall, −0.3 in November to −2.4 in April. Since both
  re-anchored variants show it, it comes from the forecast's pace/total path or in-season scoring
  drift, not from the rating level. Not investigated further.

By season (current / A / C):

| Season | Games | Margin MAE cur / A / C | Log loss cur / A / C | Total bias cur / A / C | Total MAE cur / A / C |
|---|---|---|---|---|---|
| 2005 | 1081 | 8.869 / 8.879 / 8.897 | 0.6029 / 0.6034 / 0.6046 | +4.51 / -2.32 / -2.25 | 15.397 / 14.589 / 14.587 |
| 2006 | 1081 | 9.154 / 9.155 / 9.152 | 0.6232 / 0.6232 / 0.6231 | +5.45 / -1.87 / -1.80 | 15.393 / 14.425 / 14.425 |
| 2007 | 1080 | 9.71 / 9.714 / 9.711 | 0.6319 / 0.6318 / 0.6319 | +5.42 / -0.65 / -0.65 | 15.925 / 15.096 / 15.103 |
| 2008 | 1082 | 9.461 / 9.457 / 9.446 | 0.5867 / 0.5868 / 0.5854 | +3.72 / -2.37 / -2.33 | 15.747 / 15.484 / 15.493 |
| 2009 | 1082 | 9.195 / 9.195 / 9.204 | 0.5681 / 0.568 / 0.5683 | +2.65 / -3.02 / -2.92 | 15.449 / 15.151 / 15.153 |
| 2010 | 1081 | 9.527 / 9.526 / 9.522 | 0.5922 / 0.5921 / 0.5926 | +4.31 / -1.87 / -1.84 | 14.34 / 13.562 / 13.559 |
| 2011 | 1081 | 8.869 / 8.868 / 8.867 | 0.5806 / 0.5804 / 0.5799 | +5.99 / +0.14 / +0.14 | 15.292 / 14.335 / 14.339 |
| 2012 | 810 | 9.597 / 9.6 / 9.611 | 0.6244 / 0.6247 / 0.6249 | -0.04 / -2.71 / -2.60 | 13.597 / 13.749 / 13.746 |
| 2013 | 1078 | 9.411 / 9.415 / 9.427 | 0.5878 / 0.5878 / 0.5885 | +5.87 / -1.29 / -1.23 | 15.374 / 14.194 / 14.195 |
| 2014 | 1075 | 9.51 / 9.509 / 9.508 | 0.6107 / 0.6107 / 0.6107 | +4.93 / -2.30 / -2.19 | 15.093 / 14.329 / 14.325 |
| 2015 | 1076 | 9.614 / 9.615 / 9.606 | 0.5982 / 0.5983 / 0.5977 | +6.89 / -0.18 / -0.04 | 16.077 / 14.422 / 14.434 |
| 2016 | 1073 | 9.269 / 9.269 / 9.283 | 0.5801 / 0.58 / 0.5813 | +5.34 / -2.92 / -2.81 | 14.966 / 14.312 / 14.304 |
| 2017 | 1078 | 10.108 / 10.107 / 10.112 | 0.6359 / 0.6359 / 0.6365 | +4.69 / -2.16 / -2.05 | 15.3 / 14.611 / 14.606 |
| 2018 | 1082 | 9.855 / 9.854 / 9.851 | 0.6194 / 0.6194 / 0.6193 | +6.77 / -1.61 / -1.53 | 16.339 / 15.08 / 15.078 |
| 2019 | 1082 | 10.312 / 10.309 / 10.298 | 0.6213 / 0.6212 / 0.6214 | +7.35 / -1.07 / -1.01 | 16.62 / 15.087 / 15.09 |
| 2020 | 914 | 10.269 / 10.262 / 10.262 | 0.6246 / 0.6243 / 0.6241 | +5.70 / -2.49 / -2.40 | 16.066 / 15.35 / 15.343 |
| 2021 | 927 | 11.023 / 11.022 / 11.026 | 0.6336 / 0.6336 / 0.6346 | +3.23 / -0.87 / -0.77 | 15.218 / 14.969 / 14.965 |
| 2022 | 1076 | 11.338 / 11.335 / 11.332 | 0.6405 / 0.6403 / 0.6398 | +1.92 / -5.16 / -5.05 | 14.693 / 15.33 / 15.308 |
| 2023 | 1072 | 10.321 / 10.32 / 10.318 | 0.6529 / 0.6527 / 0.6524 | +2.18 / -2.51 / -2.37 | 15.018 / 14.818 / 14.807 |
| 2024 | 1083 | 11.331 / 11.328 / 11.326 | 0.6169 / 0.6169 / 0.6164 | +4.98 / +1.19 / +1.25 | 15.982 / 15.235 / 15.241 |
| 2025 | 1074 | 11.22 / 11.219 / 11.229 | 0.6114 / 0.6114 / 0.6116 | +3.15 / -1.39 / -1.26 | 15.042 / 14.981 / 14.972 |
| 2026 | 1074 | 11.538 / 11.538 / 11.529 | 0.5975 / 0.5975 / 0.5973 | +4.73 / +1.17 / +1.32 | 16.308 / 15.765 / 15.782 |
| all | 23142 | 9.972 / 9.972 / 9.973 | 0.6105 / 0.6105 / 0.6106 | +4.59 / -1.63 / -1.55 | 15.438 / 14.773 / 14.773 |

## 2. HCA, B2B and rest re-derived under Option C

How they were derived originally (`ratings_config.py` comments; `nba_eval_model` analysis 2): per season,
OLS of home margin on (home net − away net), home B2B and away B2B, using season-end ratings.
- **HCA:** mean intercept over 2016–2026, excluding 2021.
- **B2B:** midpoint of the 11-season means of |home B2B| and away B2B.
- **Rest:** never derived. The 0.4 per extra day is the provisional value from the first commit
  (1fd3d89), and `nba_eval_model` has no rest term. Here the same OLS gets home/away extra-rest
  days (capped at 3, as the engine does), and the midpoint rule is applied to them.

| Constant | Configured | Original method on stored ratings (check) | Option C, pass 1 | Option C, pass 2 |
|---|---|---|---|---|
| HCA (mean b0, 2016–26 excl. 2021) | 2.1 | 2.073 | 2.071 | 2.071 |
| Home B2B b2 (11-season mean) | — | -1.831 | -1.848 | -1.848 |
| Away B2B b3 (11-season mean) | — | +2.333 | +2.355 | +2.355 |
| B2B (midpoint of \|b2\| and b3) | 2.1 | 2.082 | 2.102 | 2.102 |
| Rest per extra day (OLS extension; never derived originally) | 0.4 | 0.100 | 0.108 | 0.108 |

- The check row reproduces the configured 2.1 / 2.1 with today's ratings (2.07 / 2.08), so the method
  is the one used.
- Under C the constants barely move: HCA −0.002, B2B +0.02, and pass 2 equals pass 1. The OLS
  measures raw home and B2B effects given each team's strength, and C changes team strength very
  little.
- Rest is the one that moves: the data say about 0.11 per extra day, not 0.4.
- Rerunning the step 1 test for C with these constants (C2: HCA 2.071, B2B 2.102, rest 0.4; C3: also
  rest 0.108) gives the same numbers as C to the third decimal (table above).

Observation, not measured: b0 and the B2B coefficients are full-game margin effects, but the engine
applies a context value to both the offence and the defence row of a team (`ortg − ctx`,
`drtg + ctx`), so one unit of context moves that team's observed net by two. Mapping b0 = 2.07 to
`home_court_adj` = 2.1 therefore assumes a ~4.2-point home edge in the ratings. For HCA this largely
cancels over a balanced home/away schedule; for B2B and rest it doesn't.

## 3. NCAA

**The NCAA ratings don't use `services/ratings_engine.py` or the same logic.**
`ncaa/management/commands/compute_adjusted_ratings.py` has its own solver:
- **Multiplicative opponent adjustment.** Each game's AdjO = raw pts/100 × (national avg ÷
  opponent AdjD) × site factor. AdjD is the same with the opponent's AdjO.
- **Site and elevation factors** (home 0.9862 / 1.0140, away the reverse, neutral 1.0; altitude)
  are applied consistently to both teams' views of the same points. There's no B2B or rest term.
- **Anchor:** shrinkage of k possessions toward `NationalAverages.avg_ortg`, which is computed from
  the season's games.
- **Weights:** own possessions × recency × importance per team row.
- **Convergence:** iterates until the max AdjEM change is below `adj_ratings_convergence`, rather
  than a fixed 8 iterations from 115.

So none of the NBA's three effects applies directly. As a quick check of the symptom (full-season D1
rows, D1-vs-D1 games), NCAA is centred: league-mean AdjEM is within ±0.10 every season, and mean
AdjO/AdjD are within 0.15 of actual points per 100. The NCAA matchup totals bias wasn't measured,
since the ratings level it depends on is on target.

| Season | D1 teams | Mean AdjEM | Mean AdjO | Mean AdjD | NationalAverages.avg_ortg | Actual D1-v-D1 pts/100 | AdjO − actual | AdjD − actual |
|---|---|---|---|---|---|---|---|---|
| 2005 | 332 | +0.07 | 102.12 | 102.05 | 102.06 | 102.06 | +0.06 | -0.01 |
| 2006 | 334 | -0.01 | 102.35 | 102.35 | 102.29 | 102.29 | +0.06 | +0.07 |
| 2007 | 336 | +0.01 | 102.84 | 102.83 | 102.75 | 102.75 | +0.09 | +0.09 |
| 2008 | 341 | +0.06 | 102.64 | 102.58 | 102.51 | 102.51 | +0.13 | +0.06 |
| 2009 | 347 | +0.10 | 102.18 | 102.08 | 102.10 | 102.10 | +0.08 | -0.02 |
| 2010 | 347 | +0.08 | 102.46 | 102.37 | 102.37 | 102.37 | +0.08 | -0.00 |
| 2011 | 346 | +0.06 | 102.88 | 102.82 | 102.79 | 102.79 | +0.09 | +0.03 |
| 2012 | 346 | +0.07 | 102.20 | 102.13 | 102.11 | 102.11 | +0.09 | +0.02 |
| 2013 | 347 | -0.01 | 101.73 | 101.75 | 101.65 | 101.65 | +0.08 | +0.09 |
| 2014 | 351 | -0.03 | 105.76 | 105.79 | 105.77 | 105.72 | +0.04 | +0.07 |
| 2015 | 351 | +0.04 | 103.34 | 103.29 | 103.24 | 103.19 | +0.14 | +0.10 |
| 2016 | 351 | -0.03 | 104.89 | 104.92 | 104.86 | 104.84 | +0.05 | +0.08 |
| 2017 | 351 | +0.08 | 104.87 | 104.79 | 104.80 | 104.75 | +0.12 | +0.04 |
| 2018 | 351 | -0.07 | 105.28 | 105.35 | 105.29 | 105.24 | +0.04 | +0.11 |
| 2019 | 353 | +0.02 | 104.25 | 104.23 | 104.21 | 104.16 | +0.10 | +0.08 |
| 2021 | 347 | -0.04 | 102.33 | 102.37 | 102.36 | 102.36 | -0.03 | +0.01 |
| 2022 | 358 | -0.01 | 102.92 | 102.93 | 102.88 | 102.88 | +0.05 | +0.06 |
| 2023 | 363 | -0.04 | 104.22 | 104.27 | 104.15 | 104.15 | +0.07 | +0.11 |
| 2024 | 362 | +0.04 | 106.24 | 106.20 | 106.17 | 106.17 | +0.07 | +0.03 |
| 2025 | 364 | +0.06 | 107.36 | 107.30 | 107.27 | 107.27 | +0.09 | +0.03 |
| 2026 | 365 | +0.05 | 109.68 | 109.63 | 109.61 | 109.61 | +0.07 | +0.02 |
