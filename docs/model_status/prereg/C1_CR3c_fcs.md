# C1 CR-3c: FCS handling for L1 (pre-registration)

Committed on branch `audit/cfb-rating-cr3c` (from main `0a4acbe`, which contains CR-3a) at the start of task CR-3c, before any CR-3c result exists. Local DB read-only, CFBD cache only (no network), v0 constants (`L1_V0`) unchanged, `OMP_NUM_THREADS=1`. Harness: the CR-3a harness (`evidence/C1/cr3a/cr3a_run.py`, itself the CR-1 harness); CR-3c adds `evidence/C1/cr3c/`.

## Pass rule (from the task, verbatim)

**FBS-v-FCS MAE better than baseline by > 2 paired SE; FBS-v-FBS pooled not worse by > 1 SE and no FBS-v-FBS phase worse by > 1 SE; constants interior; ties go to the simplest variant.**

## Definitions fixed here

- **Baseline:** v0 committed constants + the HFA prior of CR-3a variant (a) (last season's final free HFA held all season; `hfa_mode="last"`, `hfa_k=inf`). Every variant below includes it, so each comparison isolates the FCS change.
- **Samples.** As-of (a game is predicted from games dated strictly before its Eastern date). *FBS-v-FCS*: eval games with one FBS and one FCS team, 11 counted seasons 2014-2019 and 2021-2025 pooled (about 1,250 games). *FBS-v-FBS*: the CR-3a pooled set (8,551 games). 2020 reported apart for both. Phases are the CR-0/CR-1 phases (FBS-v-FCS has almost no games after week 9; those cells are reported with their n and carry no weight in the rule).
- **Paired SE.** Game SE: SD of the per-game difference of absolute errors divided by sqrt(n); season-block SE beside it. "Better by > 2 SE" and "worse by > 1 SE" use the game SE. Phase cells with fewer than 30 games are reported but cannot trigger the "no phase worse" clause (an SE from fewer than 30 games is not usable); the pooled FBS-v-FBS clause and the other phases still apply.
- **Bias** = predicted - actual home margin; **Brier** uses a per-fold sigma, the SD of the training seasons' residuals of the same predictor on the same game class (FBS-v-FBS or FBS-v-FCS separately).

## Variants (step 2), from earlier seasons only

How the FCS side enters L1 today (to be documented from the code in the report): the shared FCS level is the unpenalised coefficient of the design column `is_fcs(home) - is_fcs(away)`, each FCS team has a deviation `d_t` penalised toward 0 by `lam_fcs`, and the FCS rating is `level + d_t`.

- **(a) shared level from last season, shrunk in-season.** Level at each cutoff `= (m*l_season + k*l_prior)/(m + k)`, `m` = FBS-v-FCS games before the cutoff in the season, `l_season` = the free fit's level at the cutoff (relative to the FBS mean), `l_prior` = last season's final free level (relative to the FBS mean). Ratings, `d_t` and the rest are refit with the level fixed. `k` in games, tuned in nested LOSO.
- **(b) (a) plus each FCS team's last-season deviation as its prior.** The penalty becomes `lam_fcs*(d_t - kappa*d_prior_t)^2` with `d_prior_t` the team's final deviation from last season's level (0 if it had none) and `kappa` = the committed 0.7 (not tuned). `k` is the value picked for (a) in the same fold (not retuned).
- **(c) one pooled FCS team at last season's level (D4).** All FCS opponents are one team: level held at `l_prior` all season, every `d_t` = 0. No tuned constant.
- **(d) the best of (a)-(c) with FCS games down-weighted.** Rows with an FCS team get weight `w` in the least squares (their influence on the FBS ratings, the HFA, the level and `d_t` falls), `w` in {1, 0.75, 0.5, 0.35, 0.25, 0.15, 0.1}, tuned in nested LOSO on top of the chosen base (its own `k`, if any, re-tuned jointly is not done: the fold's base `k` is kept). The base is the passing variant among (a)-(c) with the lowest FBS-v-FCS MAE (ties as below); if none of (a)-(c) passes, the one with the lowest FBS-v-FCS MAE.

"Last season" = the previous season's solve at its final cutoff, all its games. The level prior carried is the **free** level from that solve (before any fixing), expressed relative to that solve's FBS mean, so shrinkage does not compound across seasons. 2014's priors come from the cached 2013 CFBD games (848 games, full season); 2014 is flagged, as in CR-3a. A team's `d_prior` exists only if it was FCS last season and played an FBS team.

## Tuning

`k` and `w` are tuned in nested LOSO: the held-out season's value = argmin of the pooled **FBS-v-FCS all-weeks MAE** over the other counted seasons (2020 is never in training; for 2020 all 11 counted seasons are used). Other constants are the baseline's. Initial grids: `k` in {0, 5, 10, 25, 50, 100, 200, 400, 800} games (0 = no prior = the free level); `w` as above (1 = no down-weighting). **Interior** = the full-sample pick and every fold's pick are neither at k = 0 / w = 1 (no effect), nor at the largest finite `k` / smallest `w`. A pick at the large end is widened (`k` doubling to 102,400, where it is the held-level limit; `w` halving to 0.01) until interior or the limit; if still at the limit the variant fails "interior". A pick of k = 0 or w = 1 means the change does not help and fails.

## Ties and the candidate

All variants are reported in full, with no multiplicity adjustment. Among passing variants the lowest FBS-v-FCS MAE is the best; a passing variant whose pooled FBS-v-FCS MAE is within 1 paired SE of the best (paired against it) is tied with it; the candidate is the **simplest of the tied set**, in the order (c) < (a) < (b) < (d) (number of tuned or fitted FCS quantities). A failing variant is not modified and re-run in this task.

## Step 1 (as-is) and the week-1 decomposition

The report quotes the FCS code with file:line. The week-1 FBS-v-FCS bias (CR-0: week 1, 499 games, predicted 23.2 vs actual 28.3, bias -5.0) is decomposed, for baseline and for v0, by the size of the cutoff (games before the game's day) and, against a hindsight full-season fit of the same season (the final-cutoff solve, which includes the games being predicted: a diagnostic reference, not a model input), into: the HFA term, the home FBS team's rating, the shared FCS level, the opponent's deviation `d_t`, and the hindsight residual. The decomposition is arithmetic on the fitted values; it does not show a cause beyond what the terms show.

## Reported

MAE, bias and Brier for FBS-v-FCS and FBS-v-FBS by phase and by season; weeks 0-2 bias; the FCS level path by week (mean level used, relative to the FBS mean, by week and season) and the chosen `k` and `w` per fold; paired differences with game and block SE; 2020 apart; sensitivity on the CR-1 re-tune constants only if stated as such.
