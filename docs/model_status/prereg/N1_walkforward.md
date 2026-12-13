# N1 walk-forward pre-registration (task 1b-2)

Committed and pushed before any walk-forward result exists. The diagnosis and draft are in `notes/1b-1_N1_asof_diagnosis.md`; the rulings of 2026-12-13 are applied below. Code: `backend/backtesting/walkforward/`.

## The bar

> **Window.** D-I v D-I games played to a final in seasons 2014–2026 (2013-14 through 2025-26), every day from each season's first such game through the national championship. Each game is predicted from as-of inputs dated before the game (below). **Counted seasons:** the 12 seasons 2014–2020 and 2022–2026. **2021** is reported apart, not judged. **2012–13** are reported apart, not judged (as-of closure misses, N1 card).
>
> **Run judged.** Constants fitted to data are tuned inside leave-one-season-out folds over the counted seasons, and the bar applies to that run only. Hard-coded constants stay fixed and are listed below as untuned. A run with the constants fixed at their committed values is reported as a labelled comparison and is not judged.
>
> (1) Margin MAE beats last season's rating, pooled, by more than 2 SE (the larger of the paired game SE and the season-block SE), and in at least 9 of the 12 counted seasons. Home court only is reported as a floor and must lose (higher MAE than the model) in every counted season.
> (2) Brier beats last season's rating, pooled, and in at least 9 of the 12 counted seasons.
> (3) On the counted seasons with a frozen projection (2020, 2022–2026): margin MAE and Brier beat the preseason projection pooled, MAE by more than 2 paired SE.
> (4) Calibration, pooled: every fixed 10-point bin of P(home win) holding at least 500 games has an observed home-win rate within ±3 points of the bin's mean forecast.
> (5) Totals, pooled: bias within ±1.0 point; MAE below the constant (league-average total to date) in at least 9 of the 12 counted seasons.
> (6) The closure check passes before the run.
>
> Pass: N1 Validated (as-of ratings, game prediction), and the historical half of N2.

Canceled and postponed games are excluded, and so is any game stored final 0-0: never scored as 0-0. The projection baseline and the prior it feeds are labelled **"rebuilt 2026-04-29"**.

## Rulings applied (Spencer, 2026-12-13)

- 2021 reported apart. The bar is "at least 9 of the 12 other seasons" wherever the draft said 10 of 13.
- Calibration ±3 points (bins with at least 500 games) and totals bias ±1.0 approved.
- Daily cutoffs.
- Constants fitted to data (shrinkage, recency, HCA blend, prior fade) are tuned inside leave-one-season-out folds; the bar applies to that run only. Hard-coded constants stay fixed and are listed as untuned. A fixed-constant run is reported as a labelled comparison.
- Canceled games excluded, never 0-0.
- Projection baseline labelled "rebuilt 2026-04-29".

## Readings (how the bar is applied)

**Games.**
- A game counts when: it is in season S with status final; it is not canceled, postponed or 0-0 (`played_games_q`); both scores are stored; and both teams are D-I members in S.
- Home and away follow `Game.home_team`. A game is neutral when `Game.neutral_site` is set.
- The outcome is `Game.home_score − Game.away_score`.

**Cutoffs.** A game on day D is predicted from ratings solved over games dated D−1 or earlier (no late-game rule). The window runs from the season's first counted game to its last, which is the championship. Days without games are skipped.

**Solve.** The production solve (`compute_adjusted_ratings`) with these differences, re-implemented in numpy (`walkforward/solver.py`):
- **Team set:** D-I membership in S, with no metrics-row condition.
- **Rows:** D-I v D-I team-game rows of played games only.
- **Start values:** raw ratings, as the production `--as-of` path does.

**As-of inputs, per (S, D).** No input is read from after the cutoff.
- **avg_ortg, avg_pace:** `compute_national_averages`' formula over D-I v D-I games through the cutoff where both teams have a box.
  - Until 1,000 such games exist, the value is blended with season S−1's stored value: `(G·current + (1000−G)·S−1)/1000`, where G is the game count.
  - Before any game, the S−1 value is used.
- **HCA:**
  - Estimate: `compute_hca`'s estimate over S's home games through the cutoff (stored 'H', not neutral, both teams with an as-of rating game), against that day's as-of ratings.
  - Blend: `blend_hca(estimate, n, prior_hca(S), PRIOR_GAMES)`, where prior_hca is the mean stored HCA of the three seasons before S.
  - With no home game yet: the prior alone.
  - The same HCA is used by every forecaster that day, so the baselines get the fold's tuned HCA.
- **Prior:** the frozen projection file for S, if there is one (table below), mapped to teams through ESPN ids.
  - The production coverage guard applies: the file's teams must cover at least 95% of the team set, else the prior is flat.
  - Seasons with no file get a flat prior, as production does.
- **σ:** fitted, per forecaster and per fold. It is the sample SD of that forecaster's margin residuals over the fold's training seasons.
  - The training seasons are the other 11 counted seasons, or all 12 for 2021 and 2012–13.
  - For the projection baseline, the training seasons are the fold's other projection seasons.
- **Forecast:** `forecast_game_unrounded`'s formula (pace 2ab/(a+b), efficiency `adj_o·opp_adj_d/avg_ortg`, home ±HCA/2, P = Φ(margin/σ)), vectorised and tested equal to the function.

**Tuned constants.** The grid holds the committed values, so the fixed-constant run is one of its points.

| Constant | Grid | Committed value | Edge rule |
|---|---|---|---|
| Shrinkage scale s (floor 150, ceiling 300 and decay 6.25 all multiplied by s) | 0.25, 0.5, 0.75, 1, 1.5, 2, 3, 4 | 1 | Extend ×½ below / ×2 above, up to 2 steps |
| Recency λ | 0, 0.002, 0.004, 0.006, 0.008, 0.012, 0.016, 0.024 | 0.004 | 0 is a natural limit; extend 0.032, 0.048 above |
| Prior fade (games) | 10, 20, 30, 45, 60, 90 | 30 | Extend 5, 2 below and 135, 200 above |
| HCA PRIOR_GAMES | 0, 450, 900, 1800, 3600, 7200, ∞ | 1800 | Both ends are natural limits (current season only; prior only) |

- **Objective.** In each fold, the grid point with the lowest pooled margin MAE over the training seasons' games is chosen, jointly over all four constants.
  - Prior fade acts only in projection seasons.
  - On an exact tie, the point nearest the committed values wins.
- **Grid edge.**
  - If any fold chooses a non-natural edge value, that constant's grid is extended by the steps listed and every fold is re-tuned.
  - If a fold still chooses the outermost extended value, the run is labelled "grid edge", and criteria 1–5 are not a pass.
- **Held-out seasons.** 2021 and 2012–13 use the constants chosen on all 12 counted seasons.

**Untuned hard-coded constants** (fixed at their values at `86144e5`):
- Importance:
  - IMP_C 40, IMP_FLOOR 0.35, CLOSE_M 12, BOOST_MAX 1.40;
  - adaptive freeze `max(4, min(20, int(avg games / 2)))`;
  - importance rescale clip [0.85, 1.30].
- Recency rescale clip [0.80, 1.25].
- Site factors 0.9862 / 1.0140; elevation 0.001 per 1,000 ft.
- Possessions `FGA − ORB + TOV + 0.44·FTA`; minutes 40 + 5 per overtime.
- Solver: iterations 150; convergence 0.001.
- Prior coverage guard 0.95.
- prior_hca over 3 seasons.
- The national-average blend over 1,000 games (new here).
- The shape of the shrinkage schedule (only its scale is tuned).
- Normal win probability.

**Baselines**, on the same games and with that day's as-of HCA:
1. **Home court only:** margin = HCA (0 when neutral).
2. **Last season's rating:** S−1 stored final adj_o / adj_d / adj_tempo and S−1 stored avg_ortg.
3. **Preseason projection (rebuilt 2026-04-29):** frozen projected adj_o / adj_d, S−1 stored final tempo and S−1 stored avg_ortg.
4. **Flat-prior ablation:** the model with a flat prior and the fold's constants. Reported only.
5. **Constant total:** the mean total of S's counted games before D; before the first game, S−1's mean.

A baseline that has no input for a team (no S−1 rating, no projection row, or no S−1 tempo) does not forecast that team's games. Those games are counted and named, and each comparison with that baseline uses the games both forecasters cover.

**Metrics** are reported per season, per month, pooled over the counted seasons, and for each season reported apart:
- margin: MAE, RMSE, bias;
- straight-up %;
- Brier and log loss (P clipped to [1e−15, 1 − 1e−15]);
- fixed 10-point calibration bins of P(home win);
- totals: MAE and bias.

**Uncertainty**, for a pooled difference Δ (model minus baseline, per-game loss):
- **Paired game SE** = sd(per-game differences)/√N.
- **Season-block SE** = √(G/(G−1)) · √(Σ_s n_s²(Δ_s − Δ)²) / N, the cluster-robust SE with seasons as clusters (G = 12 clusters, n_s games in season s, Δ_s its mean difference).
- **Criterion (1)** requires Δ < −2·max(paired SE, block SE). **Criterion (3)** requires Δ < −2·paired SE.

**Closure (6)** runs before any walk-forward accuracy number and has two parts:
- (a) The numpy solve against the production command's own `--as-of` output: same inputs, at least two cutoffs a season, every team within 0.0001 (CSV rounding).
- (b) The numpy solve with the stored full-season inputs, against stored final ratings, 2014–2026: every team's adj_o, adj_d and adj_tempo within 0.01. The inputs are stored `NationalAverages`, the stored metrics as start values, the production team set and the current `PipelineConfig`. The prior is the stored projection rows by team id, as production reads them.
- If (b) fails for a counted season, the run **stops** and that is reported.
- 2012–13 are checked and reported, not required.

## Frozen inputs

**Projection files**, keyed on ESPN team ids: `backend/backtesting/walkforward/data/projection_<S>.csv`.
- Frozen 2026-12-13 from local `TeamSeasonProjection` rows.
- Written at commit `7a1d637` (branch `audit/n1-asof`).
- Each is a retro-projection of S from S−1 data by the code of 2026-04-29.
- Times in the table are UTC; all rows are from the evening of 2026-04-29, Mountain time.

| S | Rows | Computed (UTC) | sha256 |
|---|---|---|---|
| 2020 | 457 | 2026-04-29 18:47 | `96e2cb37a371e2b3a5515edc774dd0095ebffbb89e2a2f9c4657a23a479454c4` |
| 2022 | 392 | 2026-04-29 19:54 | `2c837df4b74d38e1ed5c6f30aaee4c95d489d2b89a193fa8a784beeb3f33fc9e` |
| 2023 | 477 | 2026-04-30 00:53 | `79023e380086620dd73446b0c593761ae4795420154ee1c506f9b13408eea3ab` |
| 2024 | 484 | 2026-04-30 01:13 | `fc07182d17527d0abded5869a095003638990b8ba245472b596dc218b3b9bf74` |
| 2025 | 498 | 2026-04-30 01:40 | `78df4a5236f07ace9d8966ae7723728370d9466f9aba62b677aefbf97fe3ea97` |
| 2026 | 526 | 2026-04-30 04:07 | `58ec3331772102e892f311f2161e4102d866d8b035548648ecd425a3208dd6d9` |

- No projection exists for 2014–2019 or 2021. Those seasons run on a flat prior, as production would.
- The 2027 file (N2) is not used here.

**Other stored inputs** (read-only from the local DB, all from seasons before S):
- S−1 `NationalAverages` (avg_ortg, avg_pace);
- S−1 final `TeamSeasonRatings`;
- stored HCA of the three seasons before S;
- `TeamSeasonMembership` of S;
- box scores and games of S, filtered by date as above.

**Cost measured before this file** (implementation timing, not a result): a numpy solve takes 6–17 ms, against about 5 s for the production command. It matches the production `--as-of` output to 0.00005 for 2025 at 2025-01-15 and 2025-04-07.

**Outputs** go to `~/Workspace/macfax-runs/n1-walkforward/`. Summaries under 1 MB are copied to `evidence/N1/` with `sources.md` rows (R1). No rating is written to the database.
