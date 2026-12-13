# 1b-1: N1 as-of look-ahead, diagnosis (no fix yet)

2026-12-13, branch `audit/n1-asof` from `main` `86144e5`. Read-only on the local DB. Nothing on prod was run; the prod checks are prepared in [1b-1_prod_readonly.sql](1b-1_prod_readonly.sql). Line numbers are at `86144e5`.

## 1. What `compute_adjusted_ratings --as-of` reads that is not fixed at the cutoff

With `--as-of D` the game rows are cut correctly: every `TeamGameStats` / `Game` query adds `through_q(cutoff)` (`compute_adjusted_ratings.py:318-319, 366-367, 379-381, 401-402, 432-433`). The recency reference date is `min(last game, cutoff)` (`:376-377`) and the starting values are raw ratings over the loaded games (`:470-476`). The following are not cut.

| # | Input | Where read | What it holds | Leak |
|---|---|---|---|---|
| 1 | `NationalAverages.avg_ortg` | `compute_adjusted_ratings.py:236`; used `:476, 573-577, 623-627` | Possession-weighted average over **all** the season's D-I finals; `compute_national_averages.py:41-46` has no date filter | **Yes.** A past season's row is the full season. Live nightly rows are to-date (step [3] runs before ratings, `update_ncaa_teams.py:174`), but an as-of rerun reads today's row |
| 2 | `NationalAverages.avg_pace` | `:236`; used `:476, 581, 636, 642` | Same, for pace | Yes, as 1 |
| 3 | `NationalAverages.hca_points` | Not read by the solve (site factors are constants, row 8). Read by everything that turns as-of ratings into predictions: `compute_resume.py:74, 86` (Power 30 / résumé as-of), `backtesting/rating_replay.py:248` | Completed season: recomputed from its own full season of home games (`compute_hca.py:59-60, 71-75`) against **current stored final ratings** (`compute_hca.py:111`). In season: blended toward the last 3 completed seasons (`hca.py:25-31`) | **Yes**, for any as-of forecast of a past season: full-season games and final ratings |
| 4 | `NationalAverages.prediction_sigma` | Same consumers as 3 | SD of `forecast_game` residuals of **stored final ratings** over **all** the season's finals (`compute_sigma.py:64-70, 78-86, 134`) | **Yes**: in-sample residuals of end-of-season ratings, smaller than a true forward σ |
| 5 | `PipelineConfig` (singleton row) | `:188-203, 299, 329-336` | iterations 150, convergence 0.001, shrinkage floor/ceiling/decay 150/300/6.25, recency λ 0.004, importance on, `use_bpr_prior` **on** (local row), prior decay 30 games, min coverage 0.95 | **Constants, not data**, but they are today's values, tuned on full seasons up to 2026; an as-of run of 2015 uses them (rule 4) |
| 6 | `TeamSeasonProjection` (the BPR prior) | `:268-282`, coverage guard `:295-310`, blend `:619-627` | Rows `projected_season_year = season`, **whatever is stored now**: no date filter | **Yes, as a version leak.** No games from the projected season go in (section 2), but the rows are whatever the last rerun wrote: local 2020-2026 written 2026-04-29, 2027 written 2026-07-08; prod 2027 written 2026-11-26 (audit 2026-12-07). Seasons with no rows (2005-2019, 2021) fall back to a flat prior, because the coverage guard trips |
| 7 | Team set | `:285` | D-I membership that season **and** a `TeamSeasonMetrics` row for the season | Minor: membership is season-level; the metrics row exists only because the season was later computed. A team with no game by the cutoff still gets a prior-only rating |
| 8 | Hard-coded constants | `:221-225` (importance c 40, floor 0.35, close-m 12, boost 1.40), `:349` (adaptive freeze), `:553-555` (site factors 0.9862 / 1.0140), `:566-570` (elevation 0.001 per 1,000 ft) | Fixed numbers; origin of the site factors and elevation term not documented | Same as 5: fixed, tuned at an unknown date on an unknown sample |
| 9 | `Team.elevation`, `Game.elevation` | `:440-458` | Static | No |
| 10 | `NationalAverages.avg_ortg` **write** (`--set-nat-avg`) | `:856-867` | Overwrites the row with the mean final AdjO | Not on the as-of path (`--as-of` forces no write, `:213`); listed because a past run with this flag would make row 1 itself a function of final ratings |

The existing tuning replays (`backtesting/rating_replay.py`) read the same stored row: `:97, 131-132, 160-164` (avg_ortg / avg_pace), `:241-248` (HCA). They never read the prior.

## 2. The projection engine

**Does it read games or player stats from the season it projects?** No: as of the code at `86144e5`, it reads none.

- **Team projection** (`team_projection/service.py`) reads:
  - `PlayerSeasonProjection` with `from_season = S−1` (`:80-81`);
  - `TeamRosterFit` (`from_season`, `:149`);
  - first-year-coach flags for S−1 (`:162-164`);
  - S−1 final ratings for the D-I averages (`:337`).
  - The one input from season S is **membership** of the projected season, used only to decide which teams get ranks (`:229`). That is season-level, not games.
- **Player projection** (`projection/pipeline.py`) reads:
  - `PlayerSeasonStats` of S−1 and earlier (`:226-291`);
  - recruiting profiles with `class_year = S−1` (`:310-312`).
  - Each player sits on his **S−1 team**: `current_team_id` is the canonical S−1 row (`:47, 67`). Incoming transfers and freshmen are therefore not on their new team, unverified beyond this reading (an N3/N13 issue, not a leak).
- **Caveat (version, not data):** the S−1 inputs are the MPRs **as stored at run time**. Rerunning the 2027 projection after the 2026-11/12 MPR recomputes (centring, box possessions) gives a projection built with methods chosen after the 2026-27 season began. It still uses no 2026-27 game.

**Is it recomputed by a nightly, deploy or pipeline step?**

- **Nightly:** `update_daily` runs `update_ncaa_players --season <season in play>` (`update_daily.py:126-131`). That runs `compute_player_projections` and `compute_team_projections` with the same season (`update_ncaa_players.py:203-233`), which **projects season + 1** (`service.py:77`). In 2026-27 the nightly therefore rewrites **2028** projections, not the 2027 rows the live prior reads.
- **2027 rows are rewritten only when the player chain runs with `--season 2026`.** That can come from:
  - a manual `update_ncaa_players` or `update_ncaa_all --season 2026`;
  - `backfill_player_pipeline` or `backfill_roster_fit`;
  - the job API (`api/job_tasks.py:61`, which takes a season).
  The prod rows dated 2026-11-26 fit one of the 2026 MPR recompute runs of 11-25/11-26. Which one is unverified: check the prod run log.
- **Deploy:** `fab deploy` runs `migrate` only (`fabfile.py:329`). No recompute.
- **Live consequence:** prod's live prior reads 2027 rows computed 2026-11-26 (`compute_adjusted_ratings.py:270-274`) whenever the coverage guard passes. Those are not the rows that existed when the season began.

## 3. Prod read-only commands (prepared, NOT run)

[1b-1_prod_readonly.sql](1b-1_prod_readonly.sql) contains five read-only queries:
1. the `PipelineConfig` row (`use_bpr_prior` and the other solve constants);
2. `TeamSeasonProjection` by projected and source season, with first and last written;
3. the 2027 rows by hour written;
4. `PlayerSeasonProjection` written dates for projected 2027 and later;
5. `NationalAverages` for 2026-2027.

All five ran locally for syntax. Prod needs no lock (no writes); it waits for the go-ahead.

```
ssh -p 42222 macfax@sands.usu.edu 'cd /opt/macfax && docker compose exec -T -e PGOPTIONS="-c default_transaction_read_only=on" db psql -U cbb_user -d cbb_analytics -P pager=off -f -' < docs/model_status/notes/1b-1_prod_readonly.sql
```

Local answers, for comparison:
- `use_bpr_prior` = **true**, decay 30, coverage 0.95, λ 0.004.
- The 2027 projection has 562 rows written 2026-07-08 14:44. Prod's were written 2026-11-26.
- No projected-2028 rows locally (the nightly does not run here). Prod should have some; query 2 shows it.

## 4. Proposed fix and walk-forward

### 4a. As-of fix: what is frozen at the cutoff

One object, built per (season, cutoff D) and passed to the solve and to every forecast made from it. It replaces every read of the stored `NationalAverages` row and the live `PipelineConfig` / `TeamSeasonProjection`.

| Input | As-of value |
|---|---|
| avg_ortg, avg_pace | `compute_national_averages`' formula, factored into a function of (season, D), over D-I v D-I finals `through_q(D)`. This is what the live nightly had that morning. Before 1,000 such games, blend with S−1 by possessions (proposal: the first days of a season are thin) |
| HCA | `compute_hca`'s estimate over home games through D, **against the ratings from the same as-of solve**, blended with `prior_hca` of seasons < S (`hca.py`). Same rule as the live nightly; nothing from after D |
| σ | Leak-free: SD of the **walk-forward** margin residuals of earlier seasons (expanding window; 2014 uses 2012-13's). Production's in-sample σ is also reported, to show the gap |
| Config | A frozen copy of today's `PipelineConfig` plus the hard-coded constants, written into the run's output and hashed. v1 treats them as fixed and labels the result "constants not tuned in-fold" (rule 4). v2 tunes shrinkage floor/ceiling and λ inside leave-one-season-out folds |
| Prior | A frozen projection file per season, keyed on ESPN team ids, like the N2 file. Only seasons with a stored projection: **2020, 2022-2026** (written 2026-04-29, a retro-projection from S−1 data by today's code) and **2027** (2026-07-08). Other seasons get a flat prior, as production would (coverage guard). The run is labelled with which prior each season used |
| Team set | D-I membership for season S only (no `TeamSeasonMetrics` condition); a team with no game by D gets prior-only ratings, as now |

Mechanics:
- Add an `AsOfInputs` dataclass and a builder `as_of_inputs(season, D)`.
- `compute_adjusted_ratings` takes it on the `--as-of` path. Without `--as-of`, the nightly is unchanged.
- `rating_replay`, the Power 30 / résumé as-of code and the walk-forward all go through the builder.

Before any walk-forward, a **closure check**:
- With D = the last game date and the stored full-season inputs, the new path must reproduce stored final ratings to ≤ 0.01. That proves the solve itself didn't change.
- The pre-tournament check runs separately. It still fails for 2012 (0.406) and 2013 (0.287), known misses, which stay outside the bar.

### 4b. Walk-forward design, 2014-2026 (2012-13 reported apart)

- **Cutoffs:** daily, like production. Each day's D-I v D-I games are predicted from ratings as of the day before: games through D−1, no late-game rule. The window runs from each season's first game through the national championship.
  - Cost: an as-of solve takes about 5 s (Power 30 step 1b: 177 solves in 872 s). About 140 days × 13 seasons ≈ 1,800 solves ≈ 2.5 h.
  - Solves are cached by (season, D, inputs hash).
- **Games:** D-I v D-I, played to a final (not canceled, postponed or 0-0), neutral flag as stored. About 5,000 a season.
- **Forecast:** `forecast_game_unrounded` with the as-of O/D/tempo, avg_ortg, HCA and σ: the production formula.
- **Baselines**, on the same games, with the same as-of HCA and σ:
  1. **Home court only:** margin = HCA (0 neutral).
  2. **Last season's rating:** S−1 final O/D/tempo with S−1 avg_ortg.
  3. **Frozen preseason projection:** projected O/D, S−1 tempo and avg_ortg. Only 2020 and 2022-2026 have one; the 2021 projection was never computed.
  4. Ablation, reported but not in the bar: our own as-of ratings with a **flat prior**. Comparing it with the production run measures what the projection prior adds (the N3 question).
  5. A constant total (league-average total to date), for totals.
- **Metrics**, per season, per month and pooled:
  - margin MAE, RMSE and bias; straight-up %; Brier; log loss;
  - fixed 10-point calibration bins; totals MAE and bias.
- **Uncertainty:**
  - paired game-level SE, as in N2;
  - a **season-block** SE (13 season means), since games within a season share rating errors;
  - season win counts.
- **Reported apart:**
  - 2012-13 (as-of closure misses);
  - November games (the prior-dominated stretch), also inside the pooled figure;
  - 2021, flagged (COVID: few non-conference games, HCA 2.88). Whether 2021 counts is listed under rulings below.

### 4c. Draft pass bar (for approval; not committed as a pre-registration)

> Window: D-I v D-I games played 2013-14 through 2025-26 (seasons 2014-2026), every day from each season's first game through the national championship, each predicted from as-of inputs dated before the game (4a). 2012-13 reported apart, not judged. Constants fixed at their committed values and named in the run; the result is labelled "constants not tuned in-fold".
> (1) Margin MAE beats last season's rating pooled by more than 2 SE (the larger of the paired game SE and the season-block SE), and in at least 10 of 13 seasons. Home court only is reported as a floor and must lose in every season.
> (2) Brier beats last season's rating pooled and in at least 10 of 13 seasons.
> (3) On the seasons with a frozen projection (2020, 2022-2026): margin MAE and Brier beat the preseason projection pooled, MAE by more than 2 paired SE.
> (4) Calibration, pooled: every fixed 10-point bin of P(home win) with at least 500 games within ±3 points of the observed rate.
> (5) Totals, pooled: bias within ±1.0 point; MAE below the constant (league-average total to date) in at least 10 of 13 seasons.
> (6) The closure check of 4a passes before the run.
> Pass: N1 Validated (as-of ratings, game prediction), and the historical half of N2.

**Rulings needed:**
- Does 2021 count toward 10 of 13?
- Are criteria (4) at ±3 points and (5) at ±1.0 too tight for ~65,000 games, or too loose?
- Daily cutoffs, or weekly to halve run time? Daily matches production.
- Should v1 run with fixed constants, or must the constants be tuned in-fold first (rule 4)?
