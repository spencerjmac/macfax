# MS-1 findings

Written 2026-12-12 against `main` `59bd738` and the local DB (macfax). Read-only: no DB writes. Two commands were run against the local DB: `backtest_checklist` (its CSV write to `backend/backtest_output/` was discarded with `git checkout`) and `backtest_shrinkage --season 2026 --k-vals 150 0`. Statuses in the cards are the registry v0 values, unchanged.

## 1. Facts that contradict the plan (registry v0)

| # | Row | Plan says | Found |
|---|---|---|---|
| 1 | N1 | "No out-of-sample game backtest ever run" | Weekly train-before / score-after replays exist: `backtesting/rating_replay.py` with `backtest_shrinkage`, `_hca`, `_recency`, `_importance`, `_opponent_adjust`, `_pace_adjust`, `_clutch` (single season each; replay ≠ production; read full-season NationalAverages, so the plan's look-ahead worry is confirmed for them too). MS-1 ran one: 2026, 4,838 games, k=150: margin MAE 9.460, RMSE 11.980, bias +0.046, Brier 0.1890. Outputs are not committed. The plan is right that no clean, baselined, look-ahead-free backtest exists |
| 2 | N3 | "None on record; MS-1 looks for any backtest" | `backtest_roster_outlook` + committed report `backend/backtest_output/backtest_report.md` (2026-04-20): pairs 2021→2026, N = 1,779; prior-year AdjEM MAE 5.630; talent-only models 7.39-7.65; blends 5.589. Also `run_bt1_bt4`, `bt2`, `bt3`, `bt6`, `bt10`, `backtest_early_season_prior` |
| 3 | N4 | "KenPom/EvanMiya head-to-head still outstanding" | EvanMiya head-to-head done: `docs/bpr_audit/14` (contaminated, retracted) and `15` (clean 2025→26: BPR RMSE 12.684 vs EvanMiya 12.549, 3,016 games). Both predate centring and the box-possession change. KenPom: nothing found |
| 4 | N4 | "box beats old box 11/11 on held-out EvanMiya targets"; Wooden ranks | Source not found in the repo or `macfax-runs`. Marked unverified |
| 5 | N7 | "seed-line MAE 0.843 vs NET 1.057 (5/7); top-40 ρ .903 vs .856 (7/7); at-large 92% vs 88%" | Nested pooled held-out (`power30-select/final/select.md`, `f678d9a`): seed-line MAE **0.8286** (0.843 is the 2023 held-out ρ), ρ 0.9028 vs 0.8557, hits 235/255 (92.2%) vs 225/255 (88.2%); MAE beats NET in 5/7 (2019 ties). Those are v1 numbers; **the default since 2026-12-09 is v2**, tested only against the AP poll |
| 6 | N7 | "Validated" requires the pass bar committed to the repo before the run | The bar lives in `~/macfax-notes/ncaa-power-30-ranking-plan.md`; the repo has it only in the `power30_config.py` docstring (`128d8a4`, 2026-12-03, after the 2026-11-29 run) |
| 7 | N10 | Lists Form, Consistency, Opponent/Pace split as live metrics | Not in code. Task 2.3 dropped them (split-half reliability ≈ 0.1 or lower); `methodologyContent.ts` says they are not published |
| 8 | B1 | League-mean net −3.5 to +7.3 | True of the pre-recompute rows. **The local DB is already re-centred** (mean adj_net 0.000, all seasons, recompute 2026-11-28) though `aa10c6f` is not on main. The 23,142-game walk-forward (MAE 9.972, log loss 0.6105, total bias +4.59 → −1.63) is confirmed, but its script is in `macfax-runs`, not the repo |
| 9 | B1 | "Rest constant 0.4 never derived" | The config comment in `nba/ratings_config.py` calls all constants "empirical 11-season averages from nba_eval_model". The 11-28 note (rest ≈ 0.11 from the data) agrees with the plan, not with the comment |
| 10 | B3 | "gate 5.10 status unknown" | `macfax-runs/t510/gate_final.log` (2026-11-19): final (age fix) vs legacy −0.017 (SE 0.174) PASS; vs native-old −0.033 (SE 0.050) PASS; pooled wins MAE 6.91 / 6.92 / 6.94. The nested-LOYO and holdout gains (33.04, 33.64) have no result tables in the repo (only the pre-registration, doc 06) |
| 11 | B5 | "OOS MAE 6.67 → 6.53, r .801 → .809" | Not located. The t510 gate pooled MAE is 6.91 vs 6.92 (different test) |
| 12 | B6 | "6 criteria", "six validated predictors" | The code has **10** criteria (`api/nba_crystal_ball_config.py`). Thresholds are in-sample on 2016-2025. Local `conference_seed` and `playoff_finish` are filled for 2016-2026 (blank 2005-2015, 2027); prod seed data unverified |
| 13 | B7 | 22/22 champions, 81/88, 302/330 | Confirmed from the config docstring. Local `playoff_finish` is empty for 2005-2015 (outcomes come from `NBAGame` series); cutoffs were chosen on the same sample they are scored on |
| 14 | C1 | MAE 12.85 vs Elo 13.01 (−0.16 ± 0.06), 9/11; "recheck the count after the extended-grid refit" | Rechecked. The committed constants come from the widened-grid run: **12.87 vs 13.01, −0.142 ± 0.054, still 9/11** (same seasons). 12.85 / −0.16 is the earlier narrow-grid run |
| 15 | C2 | "Calibration ±3.5; Brier 7/11 vs bar 8" | Confirmed (max decile gap 3.5 points; Brier −0.0010 ± 0.0010 vs Elo; wins 2015, 2017-19, 2021-23) |
| 16 | scale | Status scale has six levels | The registry also uses "Failed (not published)" (C2) and "Not built" (C5) |
| 17 | N8 | 57 teams at 15/15, 19 won, 32 reached the Final Four; 19/19 non-exempt champions | Confirmed by an MS-1 rerun of `backtest_checklist` on the local DB (the committed CSV is the 2026-06-12 version) |
| 18 | N9 | 19/21 champions inside | Confirmed from the 2026-11-27 audit (prod API data). The audit and calibration scripts are outside the repo |

Local-DB limits that explain "unverified" entries: forecast-log tables empty (N2); kill shots only 2026 (N10); NCAA MPR not on the 2026-12-03 recompute; no 2027 player rows; market value 2026 only; no v2 Power 30 runs.

Project notes in `~/macfax-notes` and project memory say run output lives in `~/macfax-runs`; it is split between `~/macfax-runs` (Power 30, CFB, style metrics) and `~/Workspace/macfax-runs` (NBA centring, NBA landscape, trapezoid, landscape lines, t5xx gates, MPR centring).

## 2. Models and derived metrics in the code that the registry misses

Candidates for new rows (or an explicit "out of scope" ruling in MS-2):

| Candidate | Code | Evidence of a test |
|---|---|---|
| **MPS** (NBA draft Prospect Score, shown on /nba/prospects) | `mps/` (scorer, backtest, LOYO scripts; static output `packages/core/src/data/prospects_2026.json`) | Scorer docstring: holdout Spearman ρ = 0.430 on the 2022 class; not rerun |
| NBA **Projection Value** (feeds B5) | `nba/analytics/projection_value.py`, `docs/bpr_audit/09` | Docstring: forward pairs 2022→25, pooled r 0.601 vs BPM 0.596 / BPR 0.583 (not rerun) |
| NBA aging curve, career BPR, rookie priors | `nba/analytics/aging.py`, `career_stats.py`, `derive_rookie_priors` | Partly inside B3/B5 (age-curve gate) |
| NBA legacy LEBRON final BPR (still the path for seasons without native ratings) | `nba_compute_final_bpr.py`, `nba/analytics/lebron_utils.py`, `data/nba/lebron-data-*.csv` | Is the "LEBRON production" baseline of B3; its own status not listed |
| NBA team cap tier, contracts | `compute_nba_team_cap`, `import_nba_contracts` | Descriptive |
| NCAA **player season projection** (preseason MPR prior, returners / transfers / newcomers) | `compute_player_projections`, `player_value/projection/`, `bpr/preseason*.py`, `derive_freshman_priors`, `docs/bpr_audit/13` | Feeds N3 and N4; own test: doc 13 regressions (r 0.585 for returners) |
| NCAA **minutes allocator** | `player_value/minutes/` (engine, constants `8761bb0`) | Named in the NBA outlook note as the dominant error; NCAA allocator untested |
| NCAA **roster fit** (archetypes, offense/defense fit) | `player_value/fit/`, `compute_roster_fit`, `TeamRosterFit` | Fit adjustment set to 0.0 in projections (Phase 9e: no signal) |
| **Four Factor Index** team and player (`on_court_ffi`, `four_factor_impact_index`), adjusted four factors | `compute_four_factor_index`, `compute_adjusted_four_factors`, `compute_player_ffi`, weights `ncaa/constants.py` (hand-tuned, not fitted) | None; N10 mentions FFI only for teams |
| **HCA**, prediction **σ**, four-factor margin regression (`coef_*`) | `compute_hca`, `compute_sigma`, `derive_ncaa_sigma`, `train_four_factor_regression` | Constants feeding N2; HCA backtest `backtest_hca` (no stored output) |
| NCAA **bracket simulation** (p Sweet 16 etc.) | `api/bracket_engine.py`, `bracket_views.py` | None |
| **Watchability / Games to Watch** selection | `ncaa/analytics/watchability.py`, `render_games_to_watch` | Rule-based; no test |
| Power 30 **v2 AP test** and stability QA | `power30_ap.py`, `backtest_power30_ap`, `stability_power30` | AP test: 60.7% vs 58.4%; part of N7's v2 gap |
| Conference records and flags, conference rankings, week-in-review | `ncaa/analytics/conference_record.py`, `conference_flags.py`, `week_review.py` | Descriptive (closure not run) |
| CFB **secondary points model** (projected scores, `adjusted_points`) and ratings-table fit | `cfb/cfp.py`, `cfb/ratings_table.py` | Inside C3; untested |
| **Forecast-log infrastructure** (the N2 tracker) | `validation/` app | Needs its own correctness check once prod rows are read |
| Game insights (LLM text on game pages) | `api/game_insights.py` | Not a model; listed for completeness |

External data in the repo that bears on decision D4/D5: a 642,560-line EvanMiya leaderboard dump (`ncaa/analytics/player_value/bpr/evan_miya_reference.py`) used as MPR box-prior training targets (`pipeline.py`); LEBRON CSVs (`data/nba/lebron-data-*.csv`); NET rankings and AP polls fetched and stored.

## 3. Open items MS-1 could not resolve

- Prod values: forecast-log results, kill shots 2015-2027, NBA seed data, MPR after 2026-12-03, `PipelineConfig` row. (Prod is prepare-only for Claude; nothing was read there.)
- `macfax-runs/kenpom` contents, `playeradds/wadd_calibration_gate.json` (NCAA W.Add gate) and the NBA divisor calibration closure were not read.
- Whether Power 30 as-of reruns inherit N1's look-ahead (needs a code read of `compute_resume` / `power30` against `--as-of`).
