# CR-3c: FCS handling for L1, as-of, every week 2014-2025

Branch `audit/cfb-rating-cr3c` (main `0a4acbe`, CR-3a merged). Pre-registration: `prereg/C1_CR3c_fcs.md` (committed before any result here). Read-only DB, CFBD cache only (0 network requests), committed v0 constants unchanged, no benchmark table loaded. Run: `evidence/C1/cr3c/cr3c_run.py`; outputs `cr3c_report.json`, `cr3c_preds.npz`. Baseline = v0 + HFA prior (a) of CR-3a (`hfa_mode='last'`, k = infinity); every variant includes it. FBS-v-FCS = eval games with one FBS and one FCS team, 11 counted seasons (1,252 games, of which about 835 are in weeks 0-2); FBS-v-FBS = the CR-3a pooled set (8,551 games). 2020 apart. Cells are MAE / bias (pred - actual home margin) / Brier unless stated. Paired SE = game SE; negative difference = first-named better.

## Summary

- **Replication:** v0 reproduces CR-1 (2.2e-06); the baseline reproduces CR-3a (a) (1.9e-06). The new `l1.py` FCS options are off by default.
- **Week-1 FBS-v-FCS bias reproduces CR-0's -5.0** (499 games, -5.04). Decomposed against a hindsight full-season fit (§2): the shared FCS level term is **-6.73** of the -4.99; HFA +0.43, home FBS rating +0.55, the opponent's deviation +0.06, hindsight residual +0.70. On the first day of a season (n = 20, level 0 = an average FBS team) the bias is -24.6; for the games with 1-30 earlier games (n = 381, a level fitted from a handful of games) it is -5.14.
- **Baseline vs v0 on FBS-v-FCS:** 15.48 vs 15.56 (HFA prior alone does nothing here); bias -2.85; gap to the line +3.024 ± 0.289.
- **(a) level from last season, k tuned:** FBS-v-FCS 14.72 vs 15.48 (-0.758 ± 0.165, -4.6 SE; better in 11 of 11 seasons); FBS-v-FBS 12.978 vs 12.979 (-0.001 ± 0.001). **FAIL** (constant not interior).
- **(b) (a) + FCS team priors:** FBS-v-FCS 13.95 vs 15.48 (-1.532 ± 0.208, -7.4 SE; better in 11 of 11 seasons); FBS-v-FBS 12.957 vs 12.979 (-0.022 ± 0.006). **FAIL** (constant not interior).
- **(c) one pooled FCS team:** FBS-v-FCS 14.97 vs 15.48 (-0.510 ± 0.180, -2.8 SE; better in 9 of 11 seasons); FBS-v-FBS 13.039 vs 12.979 (+0.060 ± 0.011). **FAIL** (FBS-v-FBS pooled worse by > 1 SE (+5.7 SE); FBS-v-FBS phases worse by > 1 SE: wk0-2, wk3-5, wk6-9).
- **(d) best of a-c, FCS weight:** FBS-v-FCS 13.95 vs 15.48 (-1.532 ± 0.208, -7.4 SE; better in 11 of 11 seasons); FBS-v-FBS 12.957 vs 12.979 (-0.022 ± 0.006). **FAIL** (constant not interior).
- **Verdict (pre-registered): no variant passes; there is no candidate.** The cause for (a), (b) and (d) is the interior clause only: the FBS-v-FCS-optimal k is the largest value at every widening (800, 1600, ... 102,400: MAE falls monotonically with k, §3), i.e. holding the level at last season's value all season beats any in-season shrinkage, and the 'tuned constant' sits at the limit of its range. (c) fails the FBS-v-FBS clauses: a single pooled FCS team without individual deviations distorts the FBS ratings. (d): the best FCS-game weight is w = 1 (no down-weighting), every fold; its base is (b), chosen by the fallback rule (none of a-c passed), so (d) = (b).
- **What the data say (not a pass):** (b) is the large effect: FBS-v-FCS MAE 13.95 vs 15.48 (-1.532 ± 0.208, better in every season), bias -0.67 vs -2.85, and FBS-v-FBS slightly better too (-0.022 ± 0.006, no phase worse). Gap to the line on FBS-v-FCS: +3.024 ± 0.289 to +1.500 ± 0.220. A restatement without the tuned k (level held all season, individual FCS priors) is the k = infinity limit of (b) and would satisfy the interior clause trivially; it was not modified or re-run here (pre-registration: a failing variant is not re-run in this task). It needs a new pre-registration.
- **Weeks 0-2 bias, FBS-v-FCS:** v0 -3.92, baseline -4.07, (a) -0.72, (b) -0.55, (c) -0.74; FBS-v-FBS weeks 0-2 bias is unchanged by (a) and (b) (-3.56 baseline, -3.47 (b)).
- **2014 flag:** the 2014 prior comes from 2013 (level -23.5). Without 2014, (b) FBS-v-FCS -1.544 ± 0.224, FBS-v-FBS -0.023 ± 0.007.

## 1. As-is: how v0 sets the FCS level and FCS ratings

File:line is `backend/cfb/l1.py` at main `0a4acbe` (the lines have moved on this branch by the added options).

| Piece | What it does | Where |
|---|---|---|
| Who is FCS | A team's level is the level of its first game row in the season; anything other than `fbs` is FCS. The games table holds no FCS-v-FCS games. | `build_season` 103-104, 110 |
| Design | Column 0 = non-neutral (HFA); column 1 = is_fcs(home) - is_fcs(away) (the shared FCS level: +1 FCS home, -1 FCS away, 0 for FBS-v-FBS); columns 2+ = team ratings (+1 home, -1 away). | `Season.design` 75-83, line 80 |
| Penalties | FBS team rating: `lam * (r - kappa * last season's final rating)^2`. FCS team: `lam_fcs * d^2` on its deviation from the shared level, **no prior**. HFA and the shared level: `TINY = 1e-6` ridge, i.e. unpenalised. | `solve_season` 134-139; `TINY` line 28 |
| Solve | One ridge solve per cutoff over games dated before it: `(X'X + diag(L)) beta = X'y + L mu`. | `solve_season` 145 (normal matrices `prepare` 94) |
| FCS rating | `level + d_t`, applied the same way in the prediction (home and away) and in the centred ratings. | `predict_eval` 169-170; `effective` 160 |
| No FCS game yet | With no FBS-v-FCS game before the cutoff the level column has no data and the ridge gives 0: an unseen FCS team is predicted equal to an average FBS team, about 27 points too strong. With a few games the unpenalised level is fitted from them alone. | same solve; `TINY` 28 |
| Carried forward | Only FBS ratings (and promoted teams' last rating) carry as the next season's prior; the FCS level and the FCS deviations are discarded each season. The final level is reported (`final_ratings` 175-180) but never used. | `final_ratings` 179-180; `run_chain` 203 |
| Weights | Every row weighs 1: FCS games inform the FBS ratings, the HFA and the level like any game, with no cap (cap 100 never binds). | `prepare` 94; `L1_V0` line 42 |

Season-final free level vs the FBS mean: 2013: -23.5, 2014: -25.8, 2015: -29.1, 2016: -26.7, 2017: -26.0, 2018: -29.2, 2019: -26.9, 2020: -25.0, 2021: -26.5, 2022: -28.9, 2023: -27.8, 2024: -28.7, 2025: -30.4. The year-to-year change has SD about 2.1 points, against a first-week error of 6-7 from fitting it afresh.

## 2. The week-1 FBS-v-FCS bias, decomposed

Week 1, FBS home v FCS away, 11 counted seasons (matches CR-0's week-1 row: 499 games, predicted FBS margin 23.2 vs actual 28.3). Each term is the mean of (value used at the cutoff minus the hindsight value) in the prediction `r_home - (level + d_away) + HFA*home`; the hindsight values are v0's final-cutoff fit of the same season (a diagnostic reference that includes these games, **not a model input**). The terms add up to the bias exactly (checked in the run). 'FBS-FCS gap' = home + level + deviation terms (the part that does not depend on the rating frame).

| predictor | games | n | actual | predicted | bias | HFA | home FBS rating | FCS level | FCS deviation | FBS-FCS gap | hindsight resid. |
|---|---|---|---|---|---|---|---|---|---|---|---|
| v0 (free HFA) | week 1, all | 499 | 28.27 | 23.28 | -4.99 | +0.43 | +0.55 | -6.73 | +0.06 | -6.12 | +0.70 |
|  | first day (no game before) | 20 | 21.05 | -3.50 | -24.55 | -2.45 | +3.21 | -28.67 | +1.67 | -23.80 | +1.69 |
|  | 1-30 games before | 381 | 27.92 | 22.78 | -5.14 | +0.84 | +0.55 | -6.90 | -0.17 | -6.52 | +0.55 |
|  | 31-100 | 98 | 31.08 | 30.68 | -0.40 | -0.57 | -0.00 | -1.59 | +0.65 | -0.94 | +1.12 |
| baseline (v0 + HFA prior a) | week 1, all | 499 | 28.27 | 23.18 | -5.09 | -0.14 | +0.54 | -6.25 | +0.06 | -5.65 | +0.70 |
|  | first day (no game before) | 20 | 21.05 | -1.07 | -22.12 | -0.04 | +3.23 | -28.67 | +1.67 | -23.77 | +1.69 |
|  | 1-30 games before | 381 | 27.92 | 22.49 | -5.44 | -0.09 | +0.53 | -6.26 | -0.17 | -5.89 | +0.55 |
|  | 31-100 | 98 | 31.08 | 30.84 | -0.25 | -0.36 | +0.00 | -1.66 | +0.65 | -1.01 | +1.12 |

| predictor | games | n | actual | predicted | bias | HFA | home FBS rating | FCS level | FCS deviation | FBS-FCS gap | hindsight resid. |
|---|---|---|---|---|---|---|---|---|---|---|---|
| v0 (free HFA) | wk0-2 FBS-v-FCS | 836 | 29.54 | 25.66 | -3.89 | +1.68 | +0.37 | -5.93 | -0.16 | -5.73 | +0.16 |
|  | all FBS-v-FCS | 1252 | 29.74 | 27.08 | -2.66 | +1.65 | +0.20 | -4.52 | -0.15 | -4.47 | +0.15 |
| baseline (v0 + HFA prior a) | wk0-2 FBS-v-FCS | 836 | 29.54 | 25.54 | -4.01 | -0.16 | +0.30 | -4.15 | -0.16 | -4.01 | +0.16 |
|  | all FBS-v-FCS | 1252 | 29.74 | 27.03 | -2.71 | -0.16 | +0.15 | -2.71 | -0.15 | -2.71 | +0.15 |

Reading: the level used is -20.8 on average in week 1 (week 2: -23.2, week 4: -26.5; hindsight about -27), so the FCS side is rated about 6.7 points too strong in week 1: that is the -6.73 term, larger than the whole bias (-4.99); the other terms net to +1.74 (HFA +0.43, home rating +0.55, deviation +0.06, hindsight +0.70). The bias is not the level at 0 on the first day (only 20 of 499 games): most week-1 games follow a few earlier games, and an unpenalised level from that few games is still far from -27. The HFA prior does not touch this (baseline row). With the level from last season the term shrinks to about 0 (variants, §8).

## 3. Tuning (nested LOSO on pooled FBS-v-FCS all-weeks MAE)

| k (FBS-v-FCS games) | 0 | 5 | 10 | 25 | 50 | 100 | 200 | 400 | 800 | 1600 | 6400 | 25600 | 102400 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| (a) in-sample FBS-v-FCS MAE, 11 seasons | 15.482 | 15.253 | 15.109 | 14.948 | 14.858 | 14.801 | 14.766 | 14.747 | 14.736 | 14.730 | 14.725 | 14.724 | 14.724 |

Initial grid 0, 5, 10, 25, 50, 100, 200, 400, 800; the pick was the largest k in the grid at every round (full-sample and every fold), so the grid was widened by doubling 7 times to the stop (k = 102,400, where it is the held-level limit). Final picks: full sample 102400; folds [102400.0]. MAE falls monotonically in k (the last doublings change it by < 0.001): the in-season FBS-v-FCS games add nothing to the level once last season's level is known. **Not interior** by the pre-registered rule.

| w (FCS-game weight, on base b) | 1 | 0.75 | 0.5 | 0.35 | 0.25 | 0.15 | 0.1 |
|---|---|---|---|---|---|---|---|
| in-sample FBS-v-FCS MAE | 13.950 | 14.007 | 14.119 | 14.236 | 14.360 | 14.541 | 14.659 |

MAE rises as the weight falls; every fold picks w = 1 (no down-weighting), the 'no change' end: (d) fails and equals its base. Down-weighting the FCS games also does not help the FBS-v-FBS fit ((d) minus base on FBS-v-FBS is 0 by construction at w = 1).

## 4. Pre-registered verdict (against the baseline)

| variant | FBS-v-FCS minus base (SE units) | > 2 SE better | FBS-v-FBS pooled minus base | not worse by > 1 SE | FBS-v-FBS phases worse by > 1 SE (n >= 30) | interior | verdict |
|---|---|---|---|---|---|---|---|
| (a) level from last season, k tuned | -0.758 ± 0.165 (-4.6) | yes | -0.001 ± 0.001 (-0.5) | yes | none | no | FAIL |
| (b) (a) + FCS team priors | -1.532 ± 0.208 (-7.4) | yes | -0.022 ± 0.006 (-3.4) | yes | none | no | FAIL |
| (c) one pooled FCS team | -0.510 ± 0.180 (-2.8) | yes | +0.060 ± 0.011 (+5.7) | no | wk0-2, wk3-5, wk6-9 | yes | FAIL |
| (d) best of a-c, FCS weight | -1.532 ± 0.208 (-7.4) | yes | -0.022 ± 0.006 (-3.4) | yes | none | no | FAIL |

Tie rule and candidate: no variant passed, so the tie rule has nothing to apply to. (d)'s base was chosen by the fallback in the pre-registration (none of a-c passed: lowest FBS-v-FCS MAE = (b)).

## 5. FBS-v-FCS (pooled, 11 seasons): MAE / bias / Brier

| phase | n | v0 (free HFA) | baseline (v0 + HFA prior a) | (a) level from last season, k tuned | (b) (a) + FCS team priors | (c) one pooled FCS team | (d) best of a-c, FCS weight | closing line |
|---|---|---|---|---|---|---|---|---|
| all | 1252 | 15.56 / -2.77 / 0.0701 | 15.48 / -2.85 / 0.0697 | 14.72 / -0.86 / 0.0562 | 13.95 / -0.67 / 0.0538 | 14.97 / -0.97 / 0.0564 | 13.95 / -0.67 / 0.0538 | 12.47 / -0.30 |
| wk0-2 | 836 | 16.51 / -3.92 / 0.0765 | 16.42 / -4.07 / 0.0759 | 15.33 / -0.72 / 0.0559 | 14.52 / -0.55 / 0.0535 | 15.40 / -0.74 / 0.0558 | 14.52 / -0.55 / 0.0535 | 12.97 / -0.11 |
| wk3-5 | 299 | 14.13 / -1.07 / 0.0678 | 14.07 / -1.00 / 0.0678 | 14.03 / -1.81 / 0.0678 | 13.11 / -1.57 / 0.0651 | 14.58 / -2.11 / 0.0677 | 13.11 / -1.57 / 0.0651 | 11.88 / -1.12 |
| wk6-9 | 33 | 11.85 / +3.60 / 0.0388 | 11.82 / +3.63 / 0.0389 | 11.83 / +2.94 / 0.0373 | 11.67 / +3.62 / 0.0329 | 12.86 / +3.04 / 0.0480 | 11.67 / +3.62 / 0.0329 | 10.22 / +3.53 |
| wk10+ | 84 | 12.60 / +0.16 / 0.0273 | 12.59 / +0.23 / 0.0273 | 12.29 / -0.36 / 0.0257 | 12.13 / -0.35 / 0.0246 | 12.92 / -0.82 / 0.0263 | 12.13 / -0.35 / 0.0246 | 10.73 / -0.66 |

Paired MAE difference vs baseline (± game SE; SE units); phases after week 9 have too few FBS-v-FCS games to read:

| cut | (a) level from last season, k tuned | (b) (a) + FCS team priors | (c) one pooled FCS team | (d) best of a-c, FCS weight |
|---|---|---|---|---|
| pooled | -0.758 ± 0.165 (-4.6) | -1.532 ± 0.208 (-7.4) | -0.510 ± 0.180 (-2.8) | -1.532 ± 0.208 (-7.4) |
| wk0-2 (n 836) | -1.090 ± 0.242 (-4.5) | -1.898 ± 0.294 (-6.5) | -1.019 ± 0.248 (-4.1) | -1.898 ± 0.294 (-6.5) |
| wk3-5 (n 299) | -0.047 ± 0.120 (-0.4) | -0.967 ± 0.258 (-3.7) | +0.505 ± 0.236 (+2.1) | -0.967 ± 0.258 (-3.7) |
| wk6-9 (n 33) | +0.013 ± 0.287 (+0.0) | -0.147 ± 0.497 (-0.3) | +1.037 ± 0.773 (+1.3) | -0.147 ± 0.497 (-0.3) |
| wk10+ (n 84) | -0.292 ± 0.180 (-1.6) | -0.452 ± 0.396 (-1.1) | +0.337 ± 0.502 (+0.7) | -0.452 ± 0.396 (-1.1) |
| season-block (better in 11) | -0.744 ± 0.126 (11) | -1.529 ± 0.191 (11) | -0.495 ± 0.146 (9) | -1.529 ± 0.191 (11) |

By season (MAE / bias):

| season | n | v0 | baseline | (a) | (b) | (c) | line |
|---|---|---|---|---|---|---|---|
| 2014 (flag) | 108 | 16.08 / -2.62 | 16.01 / -2.24 | 15.64 / -1.59 | 14.61 / -1.43 | 15.88 / -1.86 | 13.61 / -2.66 |
| 2015 | 105 | 17.03 / -3.70 | 16.82 / -3.74 | 16.02 / -2.56 | 15.17 / -2.06 | 16.35 / -3.12 | 14.62 / -1.08 |
| 2016 | 113 | 16.42 / -2.95 | 16.21 / -2.73 | 15.16 / +1.83 | 13.68 / +2.32 | 15.39 / +1.54 | 11.79 / +2.16 |
| 2017 | 98 | 16.04 / -2.25 | 16.02 / -2.36 | 15.66 / +0.97 | 14.61 / +0.45 | 15.87 / +1.02 | 14.19 / +3.69 |
| 2018 | 112 | 14.96 / +1.19 | 15.06 / +1.07 | 14.82 / -2.60 | 13.54 / -2.59 | 15.16 / -2.85 | 11.62 / +0.51 |
| 2019 | 114 | 13.44 / -3.73 | 13.80 / -4.64 | 12.92 / +1.52 | 12.48 / +2.03 | 13.01 / +1.99 | 10.85 / -0.21 |
| 2020 (apart) | 36 | 13.64 / +0.05 | 13.53 / -0.03 | 12.18 / +1.91 | 11.74 / +1.27 | 11.77 / +2.19 | 10.66 / +2.81 |
| 2021 | 117 | 16.10 / -1.06 | 15.75 / -1.89 | 15.42 / -1.68 | 15.51 / -1.67 | 15.74 / -2.09 | 12.82 / +1.87 |
| 2022 | 120 | 16.44 / -2.91 | 16.31 / -2.79 | 15.91 / -2.41 | 15.52 / -1.70 | 16.31 / -2.49 | 13.27 / -1.50 |
| 2023 | 118 | 14.79 / -4.40 | 14.81 / -4.51 | 13.56 / +0.69 | 12.97 / +1.00 | 13.84 / +0.84 | 11.75 / +0.16 |
| 2024 | 121 | 15.86 / -1.71 | 15.58 / -1.29 | 14.38 / -1.46 | 13.71 / -2.03 | 14.67 / -1.65 | 11.18 / -2.70 |
| 2025 | 126 | 14.26 / -5.93 | 14.23 / -5.86 | 12.93 / -1.91 | 11.99 / -1.51 | 12.94 / -1.80 | 12.38 / -3.06 |

Paired MAE difference vs baseline by season:

| season | (a) level from last season, k tuned | (b) (a) + FCS team priors | (c) one pooled FCS team |
|---|---|---|---|
| 2014 | -0.37 ± 0.24 | -1.41 ± 0.45 | -0.13 ± 0.38 |
| 2015 | -0.80 ± 0.58 | -1.65 ± 0.73 | -0.47 ± 0.65 |
| 2016 | -1.06 ± 0.64 | -2.53 ± 0.81 | -0.82 ± 0.68 |
| 2017 | -0.36 ± 0.57 | -1.41 ± 0.76 | -0.15 ± 0.61 |
| 2018 | -0.24 ± 0.48 | -1.51 ± 0.63 | +0.10 ± 0.54 |
| 2019 | -0.89 ± 0.78 | -1.32 ± 0.90 | -0.79 ± 0.81 |
| 2020 | -1.35 ± 0.74 | -1.80 ± 0.80 | -1.76 ± 0.91 |
| 2021 | -0.33 ± 0.31 | -0.24 ± 0.34 | -0.01 ± 0.38 |
| 2022 | -0.40 ± 0.43 | -0.79 ± 0.57 | +0.00 ± 0.48 |
| 2023 | -1.25 ± 0.64 | -1.84 ± 0.81 | -0.97 ± 0.68 |
| 2024 | -1.20 ± 0.54 | -1.87 ± 0.68 | -0.92 ± 0.59 |
| 2025 | -1.31 ± 0.60 | -2.25 ± 0.73 | -1.30 ± 0.63 |

FBS-v-FCS win probability (equal-count quintiles of the model's FBS win probability; obs - pred): base: +0.203, +0.008, +0.025, +0.012, +0.012; a: +0.047, +0.005, +0.015, +0.012, +0.009; b: +0.005, +0.034, +0.003, +0.020, -0.000; c: +0.044, +0.012, +0.010, +0.019, +0.011. Almost every game is a favourite, so this is a check on the top end only.

Gap to the closing line, FBS-v-FCS (MAE minus line MAE, same 1,159 games): v0 (free HFA) +3.079 ± 0.289, baseline (v0 + HFA prior a) +3.024 ± 0.289, (a) level from last season, k tuned +2.299 ± 0.254, (b) (a) + FCS team priors +1.500 ± 0.220, (c) one pooled FCS team +2.565 ± 0.262. By phase for the baseline and (b): wk0-2 +3.50 ± 0.39 / +1.61 ± 0.28; wk3-5 +2.17 ± 0.46 / +1.17 ± 0.41; wk6-9 +1.93 ± 1.07 / +1.81 ± 1.04; wk10+ +2.00 ± 0.82 / +1.55 ± 0.77.

## 6. FBS-v-FBS (pooled, 11 seasons): MAE / bias / Brier

| phase | n | v0 (free HFA) | baseline (v0 + HFA prior a) | (a) level from last season, k tuned | (b) (a) + FCS team priors | (c) one pooled FCS team | (d) best of a-c, FCS weight | closing line |
|---|---|---|---|---|---|---|---|---|
| all | 8551 | 13.06 / +0.44 / 0.1814 | 12.98 / -0.49 / 0.1802 | 12.98 / -0.50 / 0.1802 | 12.96 / -0.48 / 0.1800 | 13.04 / -0.51 / 0.1810 | 12.96 / -0.48 / 0.1800 | 12.29 / +0.12 |
| wk0-2 | 1015 | 14.32 / -1.31 / 0.1761 | 13.92 / -3.56 / 0.1673 | 13.91 / -3.55 / 0.1672 | 13.90 / -3.47 / 0.1665 | 13.99 / -3.58 / 0.1690 | 13.90 / -3.47 / 0.1665 | 12.08 / -0.50 |
| wk3-5 | 1761 | 13.02 / +1.44 / 0.1687 | 12.88 / -0.42 / 0.1672 | 12.88 / -0.43 / 0.1672 | 12.85 / -0.39 / 0.1673 | 13.01 / -0.47 / 0.1684 | 12.85 / -0.39 / 0.1673 | 12.08 / +0.56 |
| wk6-9 | 2362 | 12.88 / +0.37 / 0.1891 | 12.89 / -0.19 / 0.1894 | 12.89 / -0.19 / 0.1894 | 12.85 / -0.21 / 0.1891 | 12.96 / -0.20 / 0.1899 | 12.85 / -0.21 / 0.1891 | 12.30 / -0.12 |
| wk10+ | 2859 | 12.73 / +0.73 / 0.1770 | 12.72 / +0.35 / 0.1770 | 12.72 / +0.35 / 0.1771 | 12.71 / +0.34 / 0.1769 | 12.73 / +0.35 / 0.1776 | 12.71 / +0.34 / 0.1769 | 12.40 / +0.45 |
| ccg | 100 | 12.62 / -1.82 / 0.1752 | 12.70 / -1.91 / 0.1757 | 12.70 / -1.91 / 0.1757 | 12.68 / -1.88 / 0.1758 | 12.74 / -2.00 / 0.1757 | 12.68 / -1.88 / 0.1758 | 12.63 / -1.90 |
| bowl | 405 | 13.41 / -0.24 / 0.2377 | 13.42 / -0.24 / 0.2379 | 13.42 / -0.24 / 0.2380 | 13.41 / -0.24 / 0.2382 | 13.43 / -0.29 / 0.2376 | 13.41 / -0.24 / 0.2382 | 12.74 / -0.42 |
| cfp | 49 | 13.73 / -2.61 / 0.1880 | 13.75 / -2.67 / 0.1882 | 13.75 / -2.65 / 0.1881 | 13.77 / -2.70 / 0.1885 | 13.76 / -2.74 / 0.1880 | 13.77 / -2.70 / 0.1885 | 13.57 / -2.27 |

Paired MAE difference vs baseline (± game SE; SE units):

| cut | (a) level from last season, k tuned | (b) (a) + FCS team priors | (c) one pooled FCS team | (d) best of a-c, FCS weight |
|---|---|---|---|---|
| pooled | -0.001 ± 0.001 (-0.5) | -0.022 ± 0.006 (-3.4) | +0.060 ± 0.011 (+5.7) | -0.022 ± 0.006 (-3.4) |
| wk0-2 | -0.009 ± 0.007 (-1.4) | -0.018 ± 0.024 (-0.7) | +0.073 ± 0.033 (+2.2) | -0.018 ± 0.024 (-0.7) |
| wk3-5 | +0.000 ± 0.004 (+0.1) | -0.032 ± 0.019 (-1.6) | +0.126 ± 0.032 (+4.0) | -0.032 ± 0.019 (-1.6) |
| wk6-9 | +0.000 ± 0.002 (+0.0) | -0.035 ± 0.012 (-3.0) | +0.074 ± 0.021 (+3.5) | -0.035 ± 0.012 (-3.0) |
| wk10+ | +0.001 ± 0.001 (+0.5) | -0.009 ± 0.007 (-1.3) | +0.013 ± 0.014 (+0.9) | -0.009 ± 0.007 (-1.3) |
| ccg | -0.000 ± 0.004 (-0.1) | -0.025 ± 0.024 (-1.0) | +0.034 ± 0.050 (+0.7) | -0.025 ± 0.024 (-1.0) |
| bowl | +0.001 ± 0.003 (+0.5) | -0.008 ± 0.017 (-0.5) | +0.014 ± 0.033 (+0.4) | -0.008 ± 0.017 (-0.5) |
| cfp | +0.006 ± 0.009 (+0.7) | +0.026 ± 0.038 (+0.7) | +0.016 ± 0.060 (+0.3) | +0.026 ± 0.038 (+0.7) |
| season-block (better in 11) | -0.001 ± 0.001 (7) | -0.022 ± 0.005 (11) | +0.061 ± 0.014 (0) | -0.022 ± 0.005 (11) |

By season (MAE / bias):

| season | n | v0 | baseline | (a) | (b) | (c) | line |
|---|---|---|---|---|---|---|---|
| 2014 (flag) | 760 | 13.24 / +0.83 | 13.20 / +1.15 | 13.20 / +1.15 | 13.20 / +1.18 | 13.21 / +1.11 | 12.48 / +1.14 |
| 2015 | 765 | 13.39 / +0.62 | 13.23 / -0.22 | 13.24 / -0.24 | 13.19 / -0.24 | 13.38 / -0.28 | 12.44 / +0.64 |
| 2016 | 760 | 13.64 / -0.23 | 13.57 / -1.01 | 13.57 / -1.01 | 13.53 / -0.98 | 13.69 / -1.06 | 12.85 / +0.17 |
| 2017 | 776 | 12.94 / -0.69 | 12.87 / -0.32 | 12.87 / -0.32 | 12.85 / -0.30 | 12.89 / -0.33 | 12.18 / +0.19 |
| 2018 | 772 | 13.28 / +0.29 | 13.10 / -0.04 | 13.10 / -0.04 | 13.08 / -0.02 | 13.13 / -0.03 | 12.62 / +0.31 |
| 2019 | 774 | 12.94 / +0.43 | 12.87 / -1.35 | 12.87 / -1.34 | 12.83 / -1.34 | 12.94 / -1.33 | 12.16 / -0.81 |
| 2020 (apart) | 534 | 13.35 / -0.82 | 13.25 / +2.05 | 13.26 / +2.05 | 13.27 / +2.03 | 13.25 / +2.07 | 12.88 / +0.77 |
| 2021 | 770 | 13.38 / +1.33 | 13.40 / -1.31 | 13.40 / -1.31 | 13.40 / -1.31 | 13.52 / -1.34 | 12.54 / +0.48 |
| 2022 | 776 | 12.81 / +1.26 | 12.74 / -0.42 | 12.74 / -0.43 | 12.73 / -0.41 | 12.78 / -0.49 | 12.02 / +0.74 |
| 2023 | 792 | 12.86 / +0.75 | 12.85 / -0.57 | 12.85 / -0.57 | 12.82 / -0.57 | 12.88 / -0.60 | 12.12 / +0.05 |
| 2024 | 798 | 12.84 / -0.56 | 12.71 / -0.67 | 12.71 / -0.67 | 12.68 / -0.66 | 12.74 / -0.68 | 12.07 / -0.71 |
| 2025 | 808 | 12.36 / +0.83 | 12.28 / -0.64 | 12.28 / -0.63 | 12.28 / -0.64 | 12.34 / -0.59 | 11.81 / -0.78 |

Paired MAE difference vs baseline by season:

| season | (a) level from last season, k tuned | (b) (a) + FCS team priors | (c) one pooled FCS team |
|---|---|---|---|
| 2014 | -0.001 ± 0.003 | -0.006 ± 0.019 | +0.011 ± 0.035 |
| 2015 | +0.003 ± 0.007 | -0.041 ± 0.020 | +0.142 ± 0.040 |
| 2016 | -0.003 ± 0.004 | -0.044 ± 0.024 | +0.123 ± 0.036 |
| 2017 | -0.003 ± 0.002 | -0.016 ± 0.023 | +0.015 ± 0.034 |
| 2018 | +0.001 ± 0.007 | -0.022 ± 0.026 | +0.031 ± 0.040 |
| 2019 | +0.001 ± 0.006 | -0.035 ± 0.023 | +0.074 ± 0.031 |
| 2020 | +0.008 ± 0.005 | +0.012 ± 0.012 | -0.006 ± 0.020 |
| 2021 | +0.003 ± 0.005 | -0.003 ± 0.008 | +0.119 ± 0.035 |
| 2022 | -0.000 ± 0.003 | -0.010 ± 0.017 | +0.043 ± 0.034 |
| 2023 | -0.004 ± 0.004 | -0.034 ± 0.023 | +0.029 ± 0.035 |
| 2024 | -0.003 ± 0.003 | -0.030 ± 0.020 | +0.029 ± 0.037 |
| 2025 | -0.002 ± 0.003 | -0.001 ± 0.023 | +0.052 ± 0.032 |

Baseline vs v0 on FBS-v-FBS (the CR-3a result, for reference): -0.077 ± 0.023; on FBS-v-FCS -0.074 ± 0.047.

## 7. Weeks 0-2 bias

| class | n | v0 (free HFA) | baseline (v0 + HFA prior a) | (a) level from last season, k tuned | (b) (a) + FCS team priors | (c) one pooled FCS team | (d) best of a-c, FCS weight | closing line |
|---|---|---|---|---|---|---|---|---|
| FBS-v-FCS | 836 | 16.51 / -3.92 | 16.42 / -4.07 | 15.33 / -0.72 | 14.52 / -0.55 | 15.40 / -0.74 | 14.52 / -0.55 | 12.97 / -0.11 |
| FBS-v-FBS | 1015 | 14.32 / -1.31 | 13.92 / -3.56 | 13.91 / -3.55 | 13.90 / -3.47 | 13.99 / -3.58 | 13.90 / -3.47 | 12.08 / -0.50 |

Bias is pred - actual home margin, so a negative number means the home (FBS) side wins by more than predicted. The FCS-side fix removes most of the FBS-v-FCS bias; FBS-v-FBS weeks 0-2 bias (about -3.6, the CR-3a finding) is not moved by any FCS variant, so its cause is not the FCS side.

## 8. The FCS level path by week

Mean level in the solve that predicts a game in that week (relative to the FBS mean of that solve; counted seasons; all eval games of the week; weeks 1-3 are most of the FBS-v-FCS games). Final free level in hindsight is about -27.

| week | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | 14 | 15 | 16 | post |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| v0 (free HFA) | -20.8 | -23.2 | -25.4 | -26.5 | -26.9 | -27.3 | -27.4 | -27.6 | -27.6 | -27.5 | -27.6 | -27.6 | -27.6 | -27.8 | -27.7 | -28.3 | -27.9 |
| baseline (v0 + HFA prior a) | -21.4 | -26.9 | -28.1 | -28.2 | -28.1 | -28.1 | -28.0 | -28.0 | -28.0 | -28.0 | -28.1 | -28.0 | -27.9 | -28.0 | -27.6 | -28.1 | -28.0 |
| (a) level from last season, k tuned | -27.0 | -27.0 | -27.2 | -27.2 | -27.2 | -27.1 | -27.2 | -27.2 | -27.2 | -27.1 | -27.1 | -27.2 | -27.2 | -27.3 | -27.0 | -26.9 | -27.2 |
| (c) one pooled FCS team | -27.0 | -27.0 | -27.2 | -27.3 | -27.3 | -27.2 | -27.3 | -27.3 | -27.3 | -27.2 | -27.3 | -27.3 | -27.3 | -27.4 | -27.1 | -27.0 | -27.3 |
| (d) best of a-c, FCS weight | -26.6 | -26.6 | -26.8 | -26.8 | -26.8 | -26.7 | -26.8 | -26.8 | -26.8 | -26.7 | -26.7 | -26.8 | -26.8 | -26.9 | -26.7 | -26.5 | -26.8 |

v0's level by week and season, with the season's final free level, the prior the variants start from (last season's final) and variant (a)'s week-1 level:

| season | wk1 | wk2 | wk3 | wk5 | wk8 | wk12 | final free | prior (variants) | (a) wk1 |
|---|---|---|---|---|---|---|---|---|---|
| 2014 | -25.3 | -17.8 | -23.4 | -25.2 | -26.0 | -25.9 | -25.8 | -23.5 | -23.5 |
| 2015 | -22.0 | -24.2 | -26.8 | -29.5 | -29.0 | -29.1 | -29.1 | -25.8 | -25.8 |
| 2016 | -24.6 | -27.3 | -24.6 | -24.6 | -26.6 | -27.2 | -26.7 | -29.1 | -29.0 |
| 2017 | -16.5 | -22.6 | -26.2 | -27.4 | -26.6 | -25.7 | -26.0 | -26.7 | -26.7 |
| 2018 | -36.3 | -26.3 | -28.5 | -28.4 | -29.7 | -29.5 | -29.2 | -26.0 | -26.1 |
| 2019 | -15.2 | -21.0 | -22.4 | -26.0 | -25.9 | -25.6 | -26.9 | -29.2 | -29.1 |
| 2020 | -25.9 | -38.7 | -31.4 | -32.2 | -25.8 | -26.0 | -25.0 | -26.9 | -26.9 |
| 2021 | -14.7 | -17.2 | -23.0 | -25.4 | -25.9 | -26.0 | -26.5 | -25.0 | -25.0 |
| 2022 | -21.2 | -21.2 | -25.7 | -26.2 | -27.0 | -28.0 | -28.9 | -26.5 | -26.5 |
| 2023 | -11.1 | -24.0 | -23.5 | -27.3 | -28.0 | -27.5 | -27.8 | -28.9 | -28.8 |
| 2024 | -27.7 | -30.5 | -29.1 | -28.6 | -29.1 | -28.8 | -28.7 | -27.8 | -27.9 |
| 2025 | -15.0 | -23.5 | -26.5 | -28.1 | -29.4 | -30.1 | -30.4 | -28.7 | -28.6 |

The level used by the variants is flat at last season's value (the k limit); the 'used' level in the refit differs from the target by the small shift of the FBS mean that the refit makes. v0's level climbs from about -21 in week 1 to -27.5 by week 6.

## 9. 2020, without 2014, other cuts

| cut | n | v0 | baseline | (a) | (b) | (c) | (b) minus base |
|---|---|---|---|---|---|---|---|
| FBS-v-FCS 2020 (apart) | 36 | 13.64 / +0.05 | 13.53 / -0.03 | 12.18 / +1.91 | 11.74 / +1.27 | 11.77 / +2.19 | -1.80 ± 0.80 |
| FBS-v-FBS 2020 (apart) | 534 | 13.35 / -0.82 | 13.25 / +2.05 | 13.26 / +2.05 | 13.27 / +2.03 | 13.25 / +2.07 | +0.01 ± 0.01 |

Without 2014 (counted seasons): (a) FBS-v-FCS -0.795 ± 0.179, FBS-v-FBS -0.001 ± 0.002; (b) FBS-v-FCS -1.544 ± 0.224, FBS-v-FBS -0.023 ± 0.007; (c) FBS-v-FCS -0.546 ± 0.194, FBS-v-FBS +0.065 ± 0.011.

## 10. What this does and does not show

- Strictly, by the pre-registered rule, nothing passes. The failure of (a), (b), (d) is the interior clause, and the reason is informative: the data prefer the level held at last season's value, not shrunk toward in-season estimates. That is a statement about the sample (11 seasons, 1,252 games), not about the clause.
- (b)'s gain is mostly the individual FCS priors, not the level: (a) -> (b) is -1.532 ± 0.208 vs -0.758 ± 0.165 against the baseline; (c), which keeps the level and drops individual FCS ratings, helps FBS-v-FCS (-0.510 ± 0.180) but worsens FBS-v-FBS (+0.060 ± 0.011), because the FCS-game residuals then land on the FBS ratings.
- The pooled bias hides season swings: with the level held, FBS-v-FCS bias by season runs from -2.6 to +2.3 under (b) (baseline: -5.9 to +1.1), because the true level moves by about 2 points between seasons and the prior cannot know it. In-season shrinkage could correct that in principle; the MAE objective did not choose it.
- (b) uses the committed kappa 0.7 on the FCS deviations (not tuned) and lam_fcs 2 (committed); neither was re-tuned. With the level held, the committed lam_fcs may be too high or low; untested.
- The level frame: the level is fixed relative to the free fit's FBS mean at each cutoff; the refit's own FBS mean moves a little (the `used` level differs from the target by a few tenths). Not a model input beyond the solve.
- Not tested: promoted or demoted teams (a team FCS this season and FBS last season gets no FCS prior), the reverse (an FBS team that was FCS last season keeps its FCS-derived rating as the existing prior chain does), and FCS opponents with no earlier season.
- Straight-up and win probability for FBS-v-FCS are dominated by near-certain favourites; the MAE is the quantity the rule uses.
- Local DB, not prod. Nothing deployed, no committed constant changed (`L1_V0`, `cfb_rate_l1` untouched).
- **Next step needs a ruling and a new pre-registration:** (b) with the level held all season (no k) and individual FCS priors; the rule above would then evaluate it with no constant to tune. It is not run here.
