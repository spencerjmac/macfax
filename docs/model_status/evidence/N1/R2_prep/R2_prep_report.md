# R2-prep: model 2.1 prepared for production

Branch `rollout/ncaa-2-1` from main ecd6af9. Local database only; nothing ran on prod, nothing was deployed.
**The local database is back in its pre-dry-run state** (fingerprints equal; config `projection`, `model_21` off).
Migration 0089 stays applied locally (one column, as 0086–0088 did after the V rehearsal).

Model 2.1 = V (live 2.0 prior) + luck-neutral game efficiencies d2 at r = 0.25 (P2d, ruling 2026-12-19) in
`compute_adjusted_ratings` + the P2f additive forecast at a = 1.058, d = 1.035 (ruling 2026-12-19, the all-season
fit) with σ by P2f's rule, all behind `PipelineConfig.model_21` (off) and the season guard (2027+).

## Summary

- **Code.** One switch, off by default: `set_ratings_prior --model21 on` (refused unless the mode is
  `last_seasons`; leaving V turns it off). Version tag 2.1. Seasons before 2027 solve and forecast exactly as now
  whatever the switch says.
- **Closure: PASS, max 8.5e-14** (bar 1e-9). Production as-of solves at 11 cutoffs (2015, 2020, 2025 with the guards
  moved back in memory; 2027 ×3) and two full seasons equal the walk-forward solver with V targets + `luck`; the
  production forecast equals `p2f.forecast` on 11 days of games (margin, total, win probability ≤ 5.7e-14); the
  empirical-Bayes k's equal the harness's (≤ 3.4e-13 on ~900).
- **Off path byte-identical to main.** With `model_21` off, no-write solves (2027 V, 2027 projection, 2026) and
  forecasts from this branch and from main ecd6af9 hash the same (`out/off_path_sha256.txt`). Prod stays 2.0 after
  Stage 1.
- **Dry run (2027 only), against a fresh 2.0 state on the same games:** chain 10 steps rc 0, 76 s each state;
  mean |ΔAdjEM| 0.95, max 3.85; top-25 overlap 23/25, #1–#3 unchanged; mean AdjEM +0.075 (2.0 +0.105); forecasts of
  243 scheduled games move 1.0 points on average, win probabilities 0.022; 7 favourite flips; the matchup API and
  team schedule show exactly the engine's 2.1 numbers. Restore 4 s, fingerprints equal.
- **Guard: OK.** With the config at 2.1, 2025 and 2026 no-write solves equal both the 2.0 and the projection solve
  (max |diff| 0), carry no rescoring, and forecast with no weights; 2027 runs 2.1.
- **Tests:** suite 2182, exit 0 (14 new in `ncaa/tests/test_model_21.py`; two existing mocks given `eff_weights`).
- **Go-sheet:** `GO_SHEET_2_1.md`, two stages like Option A (Stage 1 deploy, STOP; Stage 2 backup, switch, chain,
  verify, guard; R1–R5). Deploy SHA is filled in after the merge.

## Decisions to confirm

1. **σ = 11.22196 for 2027 (P2f's rule), not compute_sigma's in-sample SD.** Read literally, "σ refit as in P2f" is
   the walk-forward SD over the 12 counted seasons with a, d applied (the value P2f's held-out Brier used, frozen in
   the C2 addendum as σ of V+d2+P2f). 2.0's live σ for 2027 is the in-sample SD (10.63 in the dry run, prod similar),
   so 2.1's probabilities are also less extreme for that reason, not only the margins. compute_sigma stores the
   constant for 2.1 seasons and prints the in-sample SD. The alternative (in-sample SD of the 2.1 forecast) is one
   line in compute_sigma.
2. **Every NCAA forecast caller takes 2.1 for 2027**: matchup API, recent-games variance, team schedule, forecast log,
   Games to Watch, compute_sigma, SOR, WAB, game value, Power 30 résumé, bracket and Cinderella. Not changed: the
   Luck metric (its own unshrunk solve and ML σ), the SOS logistic, NBA (no weights passed).
3. **Weights as ruled, 1.058 / 1.035** (the fit is 1.0583 / 1.0353). The C2 addendum used the same values.
4. **Version-tag gap (as with 2.0):** the tag follows the config, not the season, so do not run
   `snapshot_predictions` or `compute_validation_summaries` for a past season while 2.1 is on.

## 1. What changed in code

| File | Change |
|---|---|
| `ncaa/models/base.py`, migration `0089_pipelineconfig_model_21` | `model_21` (bool, default off); constants `MODEL_21_FIRST_SEASON` 2027, `LUCK_R` 0.25, `FORECAST_EFF_WEIGHTS` (1.058, 1.035), `FORECAST_SIGMA_21` 11.22196038753653; `model_21_applies(season)`, `eff_weights(season)`, `forecast_weights(season)`; `ratings_model_version` 2.1 |
| `ncaa/analytics/luck_neutral.py` (new) | Port of the harness's `box_ok`, `eb_k`, `as_of_rates`, `luck_deltas` and `p2d.prepare` (k's from season S−1) |
| `compute_adjusted_ratings` | Loads `ftm`, `fg3m`, `fg3a`; with 2.1 for the season (V on, not `--no-bpr-prior`) rescores every row's points before the solve; `self.luck`; guard message for earlier seasons |
| `api/matchup_engine.py` | `eff_weights` on `compute_expected_efficiency`, `forecast_game(_unrounded)`, `compute_wab_for_team`; None = multiplicative as before |
| `api/bracket_engine.py` | `eff_weights` through `_raw_win_prob`, `_precompute_probs`, `simulate_tournament`, `compute_p_sweet16` |
| Callers | `api/views.py` (matchup, variance), `bracket_views`, `cinderella_views`, `team_schedule`, `snapshot_predictions`, `render_games_to_watch`, `compute_sigma` (+ σ rule), `compute_game_value`, `compute_sor`, `compute_wab`, `compute_resume` / `resume.build_resume` pass `PipelineConfig.forecast_weights(season)` |
| `set_ratings_prior` | `--model21 on|off`; prints `model_21=` |
| Tests | `ncaa/tests/test_model_21.py` (14); mocks in `test_game_value_non_d1`, `test_canceled_games` |

## 2. Closure (`closure_21.py`, `out/closure_21.json`)

Config switched to 2.1 in memory only (never saved); production `--no-write` solves; harness = `solve` with the
production inputs (stored national averages, V targets and k, `luck = ("d2", 0.25, k_FT, k_3)` with the harness's
own k's).

| Check | n | Max \|diff\| |
|---|---|---|
| k_FT, k_3 (production vs `p2d.prepare`), 2015 / 2020 / 2025 / 2027 | 4 | 3.4e-13 (on 723–892) |
| As-of solves, AdjO / AdjD / tempo: 2015 ×3, 2020 ×2, 2025 ×3, 2027 (11-15, 11-30, 12-07) | 11 | 8.5e-14 |
| Full-season solves (stored metrics start), 2025, 2027 | 2 | 8.5e-14 |
| Forecast, next game day after each cutoff (margin, total, win prob at σ 2.1) | 11 days, 474 games | 5.7e-14 |

The 2027 12-07 forecast check uses the 43 scheduled games of 12-08 (no later finals locally).
Inputs the harness's walk-forward used and production does not (as for 2.0): the as-of national average and the
blended as-of HCA; production uses the stored season values, as it always has.

## 3. Dry run (local; games through 2026-12-07)

Order (`dry_run.sh`, `out/dry_run.txt`): restore kit + fingerprints of the local state (1.0, stale 2027) →
`set_ratings_prior --mode last_seasons` + `v_chain.sh 2027 2027` (= prod's 2.0) → capture → `--model21 on` + chain
→ capture → `guard_21.py` → restore → fingerprints. Chains: 10 steps rc 0, 76 s each (`out/chain_2*_summary.txt`).

| | 2.0 | 2.1 |
|---|---|---|
| Mean AdjEM (365 teams) | +0.105 | +0.075 |
| SD of AdjEM | 13.53 | 12.94 |
| Max \|AdjEM − (AdjO − AdjD)\| | 0.0001 | 0.0001 |
| HCA (compute_hca) | 3.640 | 3.803 |
| σ stored | 10.631 (in-sample) | 11.222 (P2f rule) |
| Mean \|forecast margin\|, 243 scheduled games | 10.93 | 11.10 |

ΔAdjEM 2.1 − 2.0: mean |Δ| 0.954, max 3.847 (Florida A&M); top-100 mean |rank move| 4.4, max 18. WAB mean |Δ| 0.055.
Forecasts: mean Δmargin +0.21, mean |Δ| 1.00, max 3.30; mean |Δ win prob| 0.022, max 0.096; 7 favourite flips;
totals +0.08. The rescoring takes some luck out of the top teams' ratings (spread shrinks), and a, d > 1 widen
the forecast again, as P2f found.

Top 25 under 2.1:

| 2.1 rank | Team | 2.0 rank | AdjEM 2.0 | AdjEM 2.1 | WAB 2.0 | WAB 2.1 |
|---|---|---|---|---|---|---|
| 1 | illinois | 1 | 41.55 | 39.23 | 1.83 | 1.75 |
| 2 | houston | 2 | 39.85 | 37.86 | 2.80 | 2.69 |
| 3 | duke | 3 | 33.25 | 32.14 | 1.45 | 1.39 |
| 4 | florida | 5 | 31.11 | 30.66 | 2.23 | 2.10 |
| 5 | kansas | 4 | 31.48 | 29.60 | 2.23 | 2.12 |
| 6 | vanderbilt | 6 | 30.95 | 29.55 | 2.60 | 2.52 |
| 7 | arizona | 7 | 30.81 | 28.96 | 2.41 | 2.26 |
| 8 | connecticut | 10 | 27.49 | 28.09 | 0.73 | 0.68 |
| 9 | st-johns | 8 | 29.84 | 28.02 | 1.95 | 1.92 |
| 10 | iowa-st | 12 | 26.90 | 27.15 | -0.18 | -0.29 |
| 11 | utah-st | 9 | 28.61 | 26.90 | 0.70 | 0.68 |
| 12 | miami-fl | 11 | 27.11 | 25.69 | 1.01 | 1.01 |
| 13 | gonzaga | 15 | 25.88 | 25.66 | 0.17 | 0.09 |
| 14 | auburn | 16 | 25.43 | 25.57 | -0.40 | -0.51 |
| 15 | ucla | 14 | 26.46 | 25.34 | 1.80 | 1.76 |
| 16 | texas | 18 | 25.22 | 24.62 | 2.24 | 2.25 |
| 17 | iowa | 19 | 25.00 | 24.46 | 0.17 | 0.17 |
| 18 | texas-tech | 13 | 26.69 | 24.38 | 1.50 | 1.48 |
| 19 | byu | 20 | 24.80 | 23.95 | 1.22 | 1.06 |
| 20 | virginia | 22 | 24.06 | 23.72 | 1.50 | 1.53 |
| 21 | michigan | 30 | 21.99 | 23.68 | -0.08 | -0.15 |
| 22 | nebraska | 23 | 23.67 | 23.32 | 1.18 | 1.19 |
| 23 | tennessee | 21 | 24.15 | 23.26 | 1.29 | 1.25 |
| 24 | michigan-st | 17 | 25.37 | 23.14 | 1.70 | 1.59 |
| 25 | louisville | 27 | 22.49 | 22.78 | 1.53 | 1.41 |

Out of the top 25: texas-am 24→26, mississippi 25→28. Largest |ΔAdjEM|: florida-am +3.85, oakland +3.81
(285→234), penn-st −3.12, minnesota −3.11 (48→64), vermont +2.93, dartmouth +2.85, tcu −2.74 (39→45).

API through the Django test client (cache off): matchup margin / win prob / total and the team schedule's win prob
equal the capture's engine numbers to display rounding in both states (`out/diff_21.json`, `api`).

**Restore:** `restore_21.sql` (18.6 MB) applied in 4 s; all five fingerprints equal the pre state (`out/fingerprints.txt`).
History (≤ 2026) was not fingerprinted separately during the dry run; the chain ran `--season 2027` only.

## 4. Guard (`guard_21.py`, dry run in the 2.1 state)

```
2026: luck None; prior projection; 365 teams; vs 2.0 max|diff| 0.00e+00; vs projection 0.00e+00; forecast weights None; IDENTICAL (within tolerance)
2025: luck None; prior projection; 364 teams; vs 2.0 max|diff| 0.00e+00; vs projection 0.00e+00; forecast weights None; IDENTICAL (within tolerance)
2027: luck (0.25, 236.85786261704848, 892.3165162693987); prior last_seasons; 365 teams; vs 2.0 max|diff| 36.422; forecast weights (1.058, 1.035); 2.1 APPLIES
GUARD 2.1 OK
```

The σ line (2027 `prediction_sigma` = 11.22196…) was added to the script after this run; the dry run's stored σ was
11.22196038753653 (`out/diff_21.json`, `natavg`).

## 5. Notes

- Local disk was 7.4 GB free when the dry run started (other sessions' files), under the 10 GB floor for bulk
  writes; the dry run updated rows only (no dump, 19 MB of files). The go-sheet scripts were therefore syntax-checked,
  not rehearsed.
- The deploy from prod's a1b0990 also ships the solver's ORDER BY (P2a0 merge): 2.0 values move by float noise only.
- The 2.0 → 2.1 switch empties the Validation page's 2027 numbers again until 2.1 forecasts are scored.

## Files

| File | What |
|---|---|
| `closure_21.py`, `out/closure_21.json`, `out/closure_run.txt` | Closure above |
| `off_path.py`, `out/off_path_sha256.txt` | Branch vs main with `model_21` off |
| `capture_21.py`, `diff_21.py`, `dry_run.sh`, `out/dry_run.txt`, `out/diff_21.json`, `out/chain_2*_summary.txt`, `out/fingerprints.txt` | Dry run |
| `guard_21.py` | Guard + σ check (go-sheet 2.4b) |
| `make_restore_21.sh`, `fingerprint_21.sql` | Restore kit and fingerprints (R_prep's plus `model_21`) |
| `GO_SHEET_2_1.md`, `gosheet/` | Prod runbook and its Stage 2 scripts |
| `out/fulltests_tail.txt` | Suite result |
