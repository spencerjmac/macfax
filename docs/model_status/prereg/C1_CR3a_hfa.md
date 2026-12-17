# C1 CR-3a: home-field prior for L1 (pre-registration)

Committed on branch `audit/cfb-rating-cr3a` (from main `452d753`) at the start of task CR-3a, before any CR-3a result exists. Local DB read-only, CFBD cache only (no network), v0 constants (`L1_V0`) unchanged, `OMP_NUM_THREADS=1`. Harness: the CR-1 every-week as-of harness (`evidence/C1/cr1/cr1_run.py`); CR-3a adds `evidence/C1/cr3a/`.

## Pass rule (from the task, verbatim)

A variant passes if it **beats the baseline by > 2 paired SE pooled, or by > 2 SE in weeks 0–2 with no other phase worse by > 1 SE; chosen constants interior to the grid.**

## Definitions fixed here

- **Sample.** FBS-v-FBS games, as-of (a game is predicted from games dated strictly before its Eastern date), 11 counted seasons 2014–2019 and 2021–2025 pooled; 2020 and FBS-v-FCS games reported apart. Phases are the CR-0/CR-1 phases (wk0-2, wk3-5, wk6-9, wk10+, ccg, bowl, cfp).
- **Paired SE.** For a difference in mean absolute error between two predictors on the same games: SD of the per-game difference of absolute errors divided by √n (game SE). The season-block SE is reported beside it. "Beats by > 2 SE" uses the game SE; "worse by > 1 SE" likewise, per phase. 2020 and FBS-v-FCS do not enter the rule.
- **Bias** = predicted − actual home margin. **Brier** uses a per-fold σ (SD of the training seasons' residuals for that predictor), as in CR-1.

## Baselines (step 1)

1. **v0 committed**: `L1_V0` (cap 100, λ 3, κ 0.7, λ_fcs 2), HFA fitted free in each as-of solve (current behaviour).
2. **v0 re-tune**: the CR-1 nested-LOSO constants (per held-out season, picked on the other counted seasons, all weeks).

The re-tune is reported against v0 by phase. **Decision rule for the working baseline:** the re-tune becomes the working baseline if it beats v0 pooled by > 2 paired SE **and** is worse than v0 by ≤ 1 paired SE in every phase; otherwise v0 committed stays the working baseline. (Written knowing the CR-1 pooled result, −0.077 ± 0.021; the by-phase result is the open part.) The variants below are run on the working baseline only, with that baseline's per-fold constants.

## Variants (step 2), HFA from earlier games only

HFA enters the L1 solve as the unpenalised coefficient of `not neutral`. In each as-of solve (cutoff c): `n` = number of non-neutral games before c in the season; `h_season` = the free fit's HFA at c; `h_prior` below. Variants replace the HFA with `h`, and the team ratings are refit with HFA fixed at `h` (the rest of the solve is unchanged).

- **(a) last season held all season:** `h = h_prior(1)`, the prior fixed for every cutoff (the k → ∞ limit of (b)).
- **(b) shrunk toward last season's:** `h = (n·h_season + k·h_prior(1)) / (n + k)`, `k` in games.
- **(c) three-season prior:** `h = (n·h_season + k·h_prior(3)) / (n + k)`.

`h_prior(1)` = last season's final HFA; `h_prior(3)` = mean of the last three seasons' final HFA (fewer where fewer exist). A season's "final HFA" is the **free** (unshrunk) HFA from that season's solve at the final cutoff, all its games including postseason, so shrinkage does not compound across seasons. 2020's HFA is used as it is (the 2021 prior is the 2020 value). **2014's prior** comes from the cached 2013 CFBD games response (848 games, full season, usable); 2014 is flagged (its prior is a single season fitted with no rating prior). Under (c), 2014 uses one season, 2015 two, 2016 on three.

**k** (for (b) and (c) separately): tuned in nested LOSO, the held-out season's k = argmin of pooled FBS-v-FBS all-weeks MAE over the other counted seasons (2020 held out: all 11 counted seasons; 2020 is never in training), other constants being the working baseline's. Initial grid k ∈ {0, 10, 25, 50, 100, 200, 400, 800, 1600, 3200}, k = 0 meaning no prior (the baseline). **Interior** = the full-sample pick and every fold's pick are neither k = 0 nor the largest finite k. If a pick is the largest finite k, the grid is widened (doubling) until interior or until k ≥ 102,400, where (b) is equivalent to (a): then (b)/(c) is reported as failing the interior criterion. A pick of k = 0 means the prior does not help and fails the criterion.

## Selection among variants

All three are reported in full, with no multiplicity adjustment. If more than one variant passes, the one with the lowest pooled MAE is the candidate (ties within 0.005: the simpler, in the order a, b, c). A variant that fails is not modified and re-run in this task.

## Reported

MAE, bias and Brier by phase and by season for baseline and variants, paired differences with game and block SE, gap to the closing line (provider median), the HFA path by week (mean HFA used, by week and season), each season's final HFA and the prior given to the next, and the chosen k per fold.
