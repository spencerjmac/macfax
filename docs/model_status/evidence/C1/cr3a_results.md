# CR-3a: home-field prior for L1, as-of, every week 2014-2025

Branch `audit/cfb-rating-cr3a` (main `452d753`). Pre-registration: `prereg/C1_CR3a_hfa.md` (committed before any result here). Read-only DB, CFBD cache only (0 network requests), committed v0 constants unchanged, no benchmark table loaded (`load_games(with_benchmarks=False)`). Run: `evidence/C1/cr3a/cr3a_run.py`; outputs `cr3a_report.json`, `cr3a_preds.npz`. Games, phases, closing line (median of providers), bias sign (predicted - actual home margin), per-fold sigma for Brier and 2020 handling are those of CR-1. Pooled = FBS-v-FBS, 11 seasons 2014-2019 + 2021-2025 (8,551 games); 2020 and FBS-v-FCS apart. Paired SE = game SE (SD of the per-game difference of absolute errors / sqrt(n)); season-block SE beside it where shown. Negative difference = first-named is better.

## Summary

- **Replication:** the chains reproduce CR-1's v0 and re-tune predictions (max |diff| 2.2e-06 and 2.8e-06, float32 storage). The new `l1.py` options are off by default; v0 output is unchanged.
- **Step 1, re-tune vs v0:** pooled -0.077 ± 0.021 (-3.7 SE), but worse than v0 in wk10+ by +0.023 ± 0.021 (+1.1 SE; the rule allows 1.0). By the pre-registered rule the **working baseline is v0 committed** (a marginal call: wk10+ is 1.06 SE; §2). A sensitivity on the re-tune constants is in §10.
- **(a) vs v0:** pooled MAE 12.979 vs 13.056 (-0.077 ± 0.023, -3.4 SE; better in 10 of 11 seasons, block SE 0.018); weeks 0-2 -0.400 ± 0.146 (-2.7 SE). Brier 0.1802 vs 0.1814 (-0.0012 ± 0.0004). Pre-registered pass: **PASS** via pooled; k = infinity.
- **(b) vs v0:** pooled MAE 12.977 vs 13.056 (-0.079 ± 0.020, -3.9 SE; better in 11 of 11 seasons, block SE 0.015); weeks 0-2 -0.409 ± 0.140 (-2.9 SE). Brier 0.1801 vs 0.1814 (-0.0013 ± 0.0004). Pre-registered pass: **PASS** via pooled; k 800 (fold picks [800.0, 1600.0]).
- **(c) vs v0:** pooled MAE 12.976 vs 13.056 (-0.079 ± 0.020, -4.0 SE; better in 10 of 11 seasons, block SE 0.015); weeks 0-2 -0.416 ± 0.138 (-3.0 SE). Brier 0.1801 vs 0.1814 (-0.0013 ± 0.0004). Pre-registered pass: **PASS** via pooled; k 800 (fold picks [800.0, 1600.0]).
- **Where the gain is:** weeks 0-2 and 3-5; weeks 6-9 and wk10+ are flat. The variants are worse than v0 in the conference title games (a: +0.087 ± 0.034, +2.6 SE; b: +0.052 ± 0.020; c: +0.031 ± 0.023) and, for (a) and (b), the bowls by about 1 SE (a: +0.006 ± 0.006). The pooled pass route in the pre-registered rule has no per-phase clause, so these do not change the verdict; they are stated here. Brier in weeks 0-2 improves by -0.0086 ± 0.0026 (b). Phases worse than v0 by > 1 SE, other than weeks 0-2: a ['ccg', 'bowl'], b ['ccg', 'bowl'], c ['ccg'].
- **Candidate by the pre-registered tie rule:** (a) (all three pooled MAEs within 0.005: a 12.979, b 12.977, c 12.976; the simpler is taken). The three are indistinguishable on this evidence; k is flat over 400-1600 (MAE moves < 0.002; §3).
- **Bias:** v0 +0.44, (a) -0.49, (b) -0.29, (c) -0.25. In weeks 0-2 the variants' bias is -3.56 / -3.39 / -3.32 against v0's -1.31: home teams beat the prediction by more than before even as MAE falls (§5, §8).
- **Gap to the closing line (pooled):** v0 +0.761 ± 0.049, (a) +0.685 ± 0.047, (b) +0.683 ± 0.047, (c) +0.682 ± 0.047; weeks 0-2: v0 +2.244 ± 0.240, (b) +1.835 ± 0.223. The 0.25 target is not near.
- **2014 flag:** prior from 2013 (HFA 4.03, one season, fitted with no rating prior). Pooled without 2014: (a) -0.081 ± 0.024, (b) -0.080 ± 0.021, (c) -0.081 ± 0.021.

## 1. Method as run

`cfb.l1.solve_season(..., hfa_prior, hfa_k)` and `run_chain(..., hfa_mode, hfa_k)` (default off). In each as-of solve `n` = non-neutral games before the cutoff, `h_season` = the free fit's HFA, `h = (n*h_season + k*h_prior)/(n+k)` (k = infinity: `h = h_prior`); the team ratings are then refit with the HFA fixed at `h` (exact elimination of the HFA column; tests in `cfb/tests/test_l1.py`: k = 0 is the free fit, the formula holds, the prior comes only from earlier seasons). `h_prior` = previous season's final **free** HFA (variants a, b) or the mean of the last up to 3 seasons' final free HFAs (c); the free value is stored at every cutoff, so shrinkage does not compound across seasons. The season rating prior (kappa) is unchanged. At a cutoff with no games before it (first day of a season) the free fit gives HFA 0 (tiny ridge); the variants give `h_prior`.

## 2. Step 1: v0 re-tune vs v0 committed, by phase

| cut | n | v0 MAE | re-tune MAE | re-tune - v0 (± paired SE) | SE units | bias change |
|---|---|---|---|---|---|---|
| pooled | 8551 | 13.056 | 12.978 | -0.077 ± 0.021 | -3.7 | -0.25 |
| wk0-2 | 1015 | 14.320 | 13.859 | -0.461 ± 0.099 | -4.7 | +0.30 |
| wk3-5 | 1761 | 13.020 | 12.856 | -0.164 ± 0.060 | -2.7 | -0.55 |
| wk6-9 | 2362 | 12.881 | 12.891 | +0.011 ± 0.032 | +0.3 | -0.41 |
| wk10+ | 2859 | 12.726 | 12.749 | +0.023 ± 0.021 | +1.1 | -0.21 |
| ccg | 100 | 12.616 | 12.600 | -0.016 ± 0.090 | -0.2 | +0.12 |
| bowl | 405 | 13.414 | 13.442 | +0.028 ± 0.052 | +0.5 | +0.10 |
| cfp | 49 | 13.734 | 13.698 | -0.036 ± 0.158 | -0.2 | +0.24 |

Block (season) view, pooled: -0.077 ± 0.029, better in 8 of 11 seasons. Rule (pre-registered): the re-tune becomes the working baseline only if pooled < -2 SE **and** no phase is worse by more than 1 SE. Pooled passes (-3.7); phases worse than v0 by more than 1 SE: ['wk10+'] (wk10+ +1.1 SE). **Working baseline: v0 committed.** The re-tune's gain is entirely weeks 0-5; from week 6 on it is neutral to slightly worse than v0.

## 3. k tuning (nested LOSO, all-weeks pooled FBS-v-FBS MAE on the other counted seasons)

| k (games) | 0 | 10 | 25 | 50 | 100 | 200 | 400 | 800 | 1600 | 3200 |
|---|---|---|---|---|---|---|---|---|---|---|
| (b) in-sample MAE, all 11 seasons | 13.056 | 13.026 | 13.012 | 13.001 | 12.990 | 12.981 | 12.976 | 12.974 | 12.975 | 12.976 |
| (c) in-sample MAE, all 11 seasons | 13.056 | 13.027 | 13.012 | 13.001 | 12.990 | 12.981 | 12.976 | 12.974 | 12.975 | 12.976 |

Grid 0, 10, 25, 50, 100, 200, 400, 800, 1600, 3200 (k = 0 is no prior = the baseline; the initial grid was interior, no widening needed). Full-sample pick: (b) k 800, (c) k 800. Edge rule: a pick at k = 0 or at the largest finite k (3200) fails 'interior'; none does (b / c). Fold picks:

| held-out | 2014 | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| (b) k | 1600 | 800 | 800 | 800 | 800 | 800 | 800 | 1600 | 800 | 800 | 800 | 800 |
| (c) k | 1600 | 800 | 800 | 800 | 800 | 800 | 800 | 800 | 800 | 1600 | 800 | 1600 |

k = 800 is about the number of non-neutral games in a whole season (roughly 800 of 870), so the in-season fit reaches about half the weight only at season's end: the HFA stays close to the prior all year. The MAE curve is flat from k 400 to 3200 (differences < 0.003, well inside any SE); the data do not separate (a), (b) and (c).

## 4. Pooled FBS-v-FBS, all weeks, 11 seasons (8,551 games)

| predictor | MAE | bias | Brier | straight-up | minus v0 (± SE) | gap to line (± SE) |
|---|---|---|---|---|---|---|
| v0 (committed) | 13.056 | +0.44 | 0.1814 | 72.3% |  | +0.761 ± 0.049 |
| v0 re-tune (CR-1) | 12.978 | +0.19 | 0.1808 | 72.2% | -0.077 ± 0.021 (vs v0) | +0.684 ± 0.046 |
| (a) last season, held | 12.979 | -0.49 | 0.1802 | 72.8% | -0.077 ± 0.023 | +0.685 ± 0.047 |
| (b) shrunk to last season | 12.977 | -0.29 | 0.1801 | 72.8% | -0.079 ± 0.020 | +0.683 ± 0.047 |
| (c) shrunk to 3-season mean | 12.976 | -0.25 | 0.1801 | 72.7% | -0.079 ± 0.020 | +0.682 ± 0.047 |
| Closing line (median) | 12.294 | +0.12 |  | 73.8% |  |  |

Closing line Brier is not scored here (the line has no sigma in this run). Pre-registered verdict against the working baseline:

| variant | pooled (SE units) | > 2 SE | wk0-2 (SE units) | > 2 SE | other phases worse by > 1 SE | k interior | verdict |
|---|---|---|---|---|---|---|---|
| (a) last season, held | -0.077 ± 0.023 (-3.4) | yes | -0.400 ± 0.146 (-2.7) | yes | ccg, bowl | yes | **PASS** |
| (b) shrunk to last season | -0.079 ± 0.020 (-3.9) | yes | -0.409 ± 0.140 (-2.9) | yes | ccg, bowl | yes | **PASS** |
| (c) shrunk to 3-season mean | -0.079 ± 0.020 (-4.0) | yes | -0.416 ± 0.138 (-3.0) | yes | ccg | yes | **PASS** |

## 5. By phase (FBS-v-FBS, pooled)

MAE / bias (pred - actual) / Brier:

| phase | n | v0 | re-tune | (a) | (b) | (c) | line |
|---|---|---|---|---|---|---|---|
| wk0-2 | 1015 | 14.32 / -1.31 / 0.1761 | 13.86 / -1.01 / 0.1700 | 13.92 / -3.56 / 0.1673 | 13.91 / -3.39 / 0.1675 | 13.90 / -3.32 / 0.1676 | 12.08 / -0.50 |
| wk3-5 | 1761 | 13.02 / +1.44 / 0.1687 | 12.86 / +0.89 / 0.1672 | 12.88 / -0.42 / 0.1672 | 12.89 / -0.07 / 0.1672 | 12.89 / -0.02 / 0.1670 | 12.08 / +0.56 |
| wk6-9 | 2362 | 12.88 / +0.37 / 0.1891 | 12.89 / -0.04 / 0.1902 | 12.89 / -0.19 / 0.1894 | 12.88 / -0.01 / 0.1892 | 12.88 / +0.04 / 0.1893 | 12.30 / -0.12 |
| wk10+ | 2859 | 12.73 / +0.73 / 0.1770 | 12.75 / +0.52 / 0.1769 | 12.72 / +0.35 / 0.1770 | 12.72 / +0.52 / 0.1770 | 12.72 / +0.55 / 0.1769 | 12.40 / +0.45 |
| ccg | 100 | 12.62 / -1.82 / 0.1752 | 12.60 / -1.70 / 0.1752 | 12.70 / -1.91 / 0.1757 | 12.67 / -1.87 / 0.1754 | 12.65 / -1.86 / 0.1751 | 12.63 / -1.90 |
| bowl | 405 | 13.41 / -0.24 / 0.2377 | 13.44 / -0.14 / 0.2392 | 13.42 / -0.24 / 0.2379 | 13.42 / -0.24 / 0.2379 | 13.41 / -0.24 / 0.2378 | 12.74 / -0.42 |
| cfp | 49 | 13.73 / -2.61 / 0.1880 | 13.70 / -2.37 / 0.1900 | 13.75 / -2.67 / 0.1882 | 13.74 / -2.64 / 0.1880 | 13.74 / -2.69 / 0.1878 | 13.57 / -2.27 |

Paired differences vs v0 (± game SE; SE units):

| phase | (a) | (b) | (c) | Brier (b) | Brier (c) |
|---|---|---|---|---|---|
| wk0-2 | -0.400 ± 0.146 (-2.7) | -0.409 ± 0.140 (-2.9) | -0.416 ± 0.138 (-3.0) | -0.0086 ± 0.0026 | -0.0085 ± 0.0025 |
| wk3-5 | -0.138 ± 0.057 (-2.4) | -0.133 ± 0.047 (-2.8) | -0.132 ± 0.046 (-2.9) | -0.0015 ± 0.0008 | -0.0016 ± 0.0008 |
| wk6-9 | +0.006 ± 0.025 (+0.2) | -0.003 ± 0.018 (-0.2) | -0.004 ± 0.016 (-0.2) | +0.0001 ± 0.0003 | +0.0002 ± 0.0003 |
| wk10+ | -0.011 ± 0.016 (-0.7) | -0.008 ± 0.010 (-0.8) | -0.006 ± 0.011 (-0.6) | -0.0000 ± 0.0002 | -0.0001 ± 0.0002 |
| ccg | +0.087 ± 0.034 (+2.6) | +0.052 ± 0.020 (+2.5) | +0.031 ± 0.023 (+1.4) | +0.0002 ± 0.0004 | -0.0000 ± 0.0004 |
| bowl | +0.006 ± 0.006 (+1.1) | +0.004 ± 0.003 (+1.2) | -0.000 ± 0.004 (-0.0) | +0.0002 ± 0.0001 | +0.0001 ± 0.0001 |
| cfp | +0.014 ± 0.025 (+0.6) | +0.004 ± 0.013 (+0.3) | +0.006 ± 0.024 (+0.3) | -0.0000 ± 0.0002 | -0.0002 ± 0.0004 |

Gap to the closing line by phase (MAE minus line MAE, same games, ± SE):

| phase | v0 | (a) | (b) | (c) |
|---|---|---|---|---|
| wk0-2 | +2.244 ± 0.240 | +1.844 ± 0.224 | +1.835 ± 0.223 | +1.828 ± 0.222 |
| wk3-5 | +0.937 ± 0.120 | +0.799 ± 0.118 | +0.805 ± 0.117 | +0.806 ± 0.117 |
| wk6-9 | +0.576 ± 0.078 | +0.582 ± 0.075 | +0.573 ± 0.075 | +0.572 ± 0.074 |
| wk10+ | +0.329 ± 0.059 | +0.319 ± 0.058 | +0.321 ± 0.058 | +0.324 ± 0.058 |
| ccg | -0.014 ± 0.319 | +0.074 ± 0.316 | +0.038 ± 0.317 | +0.017 ± 0.318 |
| bowl | +0.673 ± 0.211 | +0.680 ± 0.211 | +0.677 ± 0.211 | +0.673 ± 0.211 |
| cfp | +0.163 ± 0.516 | +0.177 ± 0.513 | +0.166 ± 0.514 | +0.169 ± 0.516 |

## 6. By season (FBS-v-FBS, all weeks)

MAE / bias:

| season | n | v0 | re-tune | (a) | (b) | (c) | line |
|---|---|---|---|---|---|---|---|
| 2014 (flag) | 760 | 13.24 / +0.83 | 13.26 / +0.55 | 13.20 / +1.15 | 13.18 / +1.00 | 13.18 / +1.00 | 12.48 / +1.14 |
| 2015 | 765 | 13.39 / +0.62 | 13.24 / +0.67 | 13.23 / -0.22 | 13.24 / -0.02 | 13.24 / +0.44 | 12.44 / +0.64 |
| 2016 | 760 | 13.64 / -0.23 | 13.48 / -0.55 | 13.57 / -1.01 | 13.56 / -0.74 | 13.56 / -0.31 | 12.85 / +0.17 |
| 2017 | 776 | 12.94 / -0.69 | 13.07 / -1.29 | 12.87 / -0.32 | 12.87 / -0.53 | 12.87 / -0.63 | 12.18 / +0.19 |
| 2018 | 772 | 13.28 / +0.29 | 13.17 / +0.19 | 13.10 / -0.04 | 13.11 / +0.08 | 13.11 / -0.05 | 12.62 / +0.31 |
| 2019 | 774 | 12.94 / +0.43 | 12.77 / +0.12 | 12.87 / -1.35 | 12.87 / -0.91 | 12.87 / -0.80 | 12.16 / -0.81 |
| 2020 (apart) | 534 | 13.35 / -0.82 | 13.42 / -0.90 | 13.25 / +2.05 | 13.21 / +1.51 | 13.19 / +1.28 | 12.88 / +0.77 |
| 2021 | 770 | 13.38 / +1.33 | 13.25 / +1.12 | 13.40 / -1.31 | 13.37 / -0.93 | 13.32 / +0.11 | 12.54 / +0.48 |
| 2022 | 776 | 12.81 / +1.26 | 12.66 / +0.95 | 12.74 / -0.42 | 12.75 / -0.00 | 12.76 / -0.02 | 12.02 / +0.74 |
| 2023 | 792 | 12.86 / +0.75 | 12.85 / +0.48 | 12.85 / -0.57 | 12.85 / -0.30 | 12.87 / -0.81 | 12.12 / +0.05 |
| 2024 | 798 | 12.84 / -0.56 | 12.85 / -0.57 | 12.71 / -0.67 | 12.72 / -0.55 | 12.72 / -0.77 | 12.07 / -0.71 |
| 2025 | 808 | 12.36 / +0.83 | 12.23 / +0.42 | 12.28 / -0.64 | 12.28 / -0.27 | 12.30 / -0.85 | 11.81 / -0.78 |

Paired MAE difference vs v0 (± game SE), and Brier difference:

| season | (a) | (b) | (c) | Brier (b) |
|---|---|---|---|---|
| 2014 | -0.035 ± 0.077 | -0.062 ± 0.071 | -0.062 ± 0.071 | -0.0017 |
| 2015 | -0.153 ± 0.068 | -0.152 ± 0.061 | -0.144 ± 0.055 | -0.0029 |
| 2016 | -0.071 ± 0.063 | -0.079 ± 0.055 | -0.079 ± 0.051 | -0.0006 |
| 2017 | -0.075 ± 0.061 | -0.072 ± 0.052 | -0.071 ± 0.052 | -0.0014 |
| 2018 | -0.180 ± 0.072 | -0.166 ± 0.069 | -0.170 ± 0.070 | -0.0016 |
| 2019 | -0.070 ± 0.080 | -0.062 ± 0.067 | -0.063 ± 0.064 | -0.0003 |
| 2020 | -0.096 ± 0.149 | -0.143 ± 0.132 | -0.159 ± 0.124 | -0.0034 |
| 2021 | +0.017 ± 0.118 | -0.010 ± 0.108 | -0.067 ± 0.081 | -0.0006 |
| 2022 | -0.067 ± 0.083 | -0.057 ± 0.070 | -0.051 ± 0.070 | -0.0017 |
| 2023 | -0.006 ± 0.073 | -0.011 ± 0.065 | +0.012 ± 0.079 | -0.0008 |
| 2024 | -0.130 ± 0.046 | -0.119 ± 0.044 | -0.123 ± 0.044 | -0.0015 |
| 2025 | -0.072 ± 0.070 | -0.077 ± 0.060 | -0.054 ± 0.076 | -0.0011 |

Seasons better than v0 (11 counted): a 10, b 11, c 10. Worse: a ['2021'], b none, c ['2023'], each inside 0.2 SE (2021's prior is 2020's HFA, 1.07, under (a) and (b)). In 2020 itself the variants gain -0.143 ± 0.132 (b) on a prior of 3.13 against a season HFA of 1.07 (bias moves from -0.82 to +1.51: the prior overstates a no-crowd season, and MAE still falls; v0's 2020 week-1 HFA averages -12.1).

Weeks 0-2 only, per season (paired MAE difference vs v0, ± game SE):

| season | (a) | (b) | (c) |
|---|---|---|---|
| 2014 | -0.865 ± 0.567 | -0.878 ± 0.552 | -0.878 ± 0.552 |
| 2015 | -0.664 ± 0.464 | -0.716 ± 0.432 | -0.817 ± 0.407 |
| 2016 | -0.408 ± 0.353 | -0.407 ± 0.345 | -0.470 ± 0.378 |
| 2017 | -0.691 ± 0.401 | -0.648 ± 0.372 | -0.639 ± 0.385 |
| 2018 | -1.047 ± 0.532 | -1.027 ± 0.521 | -1.015 ± 0.520 |
| 2019 | +0.175 ± 0.451 | +0.142 ± 0.432 | +0.109 ± 0.419 |
| 2020 | -3.809 ± 2.200 | -3.812 ± 2.187 | -3.852 ± 2.145 |
| 2021 | -0.096 ± 0.725 | -0.111 ± 0.703 | -0.319 ± 0.594 |
| 2022 | -0.191 ± 0.481 | -0.167 ± 0.443 | -0.135 ± 0.445 |
| 2023 | +0.267 ± 0.451 | +0.211 ± 0.425 | +0.351 ± 0.477 |
| 2024 | -0.839 ± 0.386 | -0.824 ± 0.378 | -0.830 ± 0.364 |
| 2025 | -0.190 ± 0.394 | -0.220 ± 0.376 | -0.097 ± 0.421 |

Season-by-phase MAE and bias for baseline and variants are in `cr3a_report.json` (`season_phase`).

## 7. HFA path by week

Mean HFA used when predicting a game in that week (counted seasons, all FBS-v-FBS and FCS games; neutral games carry no HFA but the coefficient is the same). v0's HFA is the free as-of fit; week 1 includes games with no earlier game (HFA exactly 0).

| week | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | 14 | 15 | 16 | post |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| v0 (committed) | 3.21 | 6.32 | 5.20 | 4.28 | 3.70 | 3.33 | 3.20 | 3.06 | 3.00 | 3.05 | 2.97 | 2.94 | 2.98 | 3.13 | 3.03 | 3.18 | 2.79 |
| (a) last season, held | 2.62 | 2.61 | 2.59 | 2.60 | 2.60 | 2.64 | 2.64 | 2.63 | 2.62 | 2.60 | 2.58 | 2.59 | 2.62 | 2.95 | 3.11 | 3.38 | 2.64 |
| (b) shrunk to last season | 2.64 | 2.92 | 2.99 | 2.94 | 2.87 | 2.84 | 2.81 | 2.79 | 2.77 | 2.78 | 2.75 | 2.74 | 2.79 | 3.07 | 3.13 | 3.36 | 2.72 |
| (c) shrunk to 3-season mean | 2.71 | 2.98 | 3.04 | 2.98 | 2.93 | 2.89 | 2.85 | 2.83 | 2.81 | 2.83 | 2.80 | 2.78 | 2.82 | 3.00 | 3.07 | 3.17 | 2.75 |

v0 predicts 92 counted-season games (all of them first-day games of a season, no earlier game) with HFA = 0; per season: 2014: 15, 2015: 17, 2016: 17, 2017: 5, 2018: 4, 2019: 2, 2020: 2, 2021: 5, 2022: 11, 2023: 7, 2024: 4, 2025: 5. The variants use the prior there.

v0's week-by-season HFA (weeks 1, 2, 3, 5, 8, 12):

| season | wk1 | wk2 | wk3 | wk5 | wk8 | wk12 | final free HFA | prior (a, b) | prior (c) |
|---|---|---|---|---|---|---|---|---|---|
| 2014 | -0.48 | 9.76 | 6.08 | 4.64 | 2.89 | 2.70 | 2.68 | 4.03 | 4.03 |
| 2015 | -0.76 | 7.16 | 5.94 | 3.49 | 3.07 | 2.74 | 2.40 | 2.68 | 3.35 |
| 2016 | -2.80 | 2.41 | 5.27 | 4.16 | 3.02 | 2.74 | 2.73 | 2.41 | 3.04 |
| 2017 | 5.74 | 7.34 | 2.66 | 0.68 | 1.75 | 2.52 | 2.85 | 2.74 | 2.61 |
| 2018 | -3.09 | 5.24 | 4.86 | 4.11 | 2.98 | 2.82 | 2.54 | 2.85 | 2.67 |
| 2019 | 7.33 | 5.99 | 6.21 | 3.93 | 3.62 | 3.71 | 3.13 | 2.54 | 2.71 |
| 2020 | -12.14 | -3.93 | -0.08 | -1.06 | 0.56 | 0.89 | 1.07 | 3.13 | 2.84 |
| 2021 | 9.92 | 7.46 | 5.53 | 3.30 | 2.78 | 2.47 | 2.12 | 1.07 | 2.25 |
| 2022 | 3.24 | 7.91 | 4.83 | 3.90 | 3.35 | 2.59 | 2.35 | 2.13 | 2.11 |
| 2023 | 6.55 | 7.06 | 6.11 | 3.47 | 2.70 | 3.03 | 2.74 | 2.35 | 1.85 |
| 2024 | 2.61 | 2.05 | 3.02 | 3.47 | 2.89 | 3.31 | 3.38 | 2.74 | 2.41 |
| 2025 | 6.26 | 7.04 | 6.37 | 5.52 | 4.48 | 3.93 | 3.53 | 3.37 | 2.82 |

Why the early free HFA swings (6.3 on average at week 2, from -12.1 to 9.9 at week 1 across seasons): at the first cutoff of week 2 the non-neutral games so far are 53% FBS-v-FCS (week 3: 46%, week 6: 28%), so the HFA, the shared FCS level and the home-team selection (stronger teams host) are barely separable, and the unpenalised HFA absorbs their misfit. This is the mechanism the prior removes; it is read off the design, not separately tested.

## 8. Bias note (weeks 0-2)

Weeks 0-2 bias (pred - actual, FBS-v-FBS): v0 -1.31, re-tune -1.01, (a) -3.56, (b) -3.39, (c) -3.32, line -0.50. With the HFA near 2.6-3.0 early, home margins in these games come out about 3.3-3.6 points too low; v0's higher and noisier early HFA (weeks 2-4: 6.3, 5.2, 4.3 on average) offset part of that. MAE still improves (14.32 to 13.91), so the free fit's early variance costs more than the added bias (read from the MAE and bias pair; not decomposed). The early home-team bias is not removed by the prior. Candidate causes, not tested here: the rating prior's compression (kappa < 1) and home-team selection in non-conference scheduling.

## 9. 2020 and FBS-v-FCS (apart)

| cut | n | v0 MAE / bias | (a) | (b) | (c) | (b) - v0 (± SE) |
|---|---|---|---|---|---|---|
| 2020 FBS-v-FBS | 534 | 13.35 / -0.82 | 13.25 / +2.05 | 13.21 / +1.51 | 13.19 / +1.28 | -0.143 ± 0.132 |
| FBS-v-FCS, 11 seasons | 1252 | 15.56 / -2.77 | 15.48 / -2.85 | 15.48 / -2.85 | 15.48 / -2.84 | -0.071 ± 0.046 |
| FBS-v-FCS, 2020 | 36 | 13.64 / +0.05 | 13.53 / -0.03 | 13.52 / +0.04 | 13.53 / +0.04 |  |

FBS-v-FCS by phase (MAE / bias, pooled):

| phase | n | v0 | (a) | (b) | (c) | line |
|---|---|---|---|---|---|---|
| wk0-2 | 836 | 16.51 / -3.92 | 16.42 / -4.07 | 16.42 / -4.07 | 16.41 / -4.05 | 12.97 / -0.11 |
| wk3-5 | 299 | 14.13 / -1.07 | 14.07 / -1.00 | 14.08 / -1.01 | 14.09 / -1.02 | 11.88 / -1.12 |
| wk6-9 | 33 | 11.85 / +3.60 | 11.82 / +3.63 | 11.83 / +3.61 | 11.83 / +3.63 | 10.22 / +3.53 |
| wk10+ | 84 | 12.60 / +0.16 | 12.59 / +0.23 | 12.59 / +0.20 | 12.59 / +0.19 | 10.73 / -0.66 |

## 10. Sensitivity (not pre-registered, not part of the verdict): the same variants on the re-tune constants

| variant | pooled MAE | minus re-tune (± SE) | minus v0 (± SE) | wk0-2 minus re-tune | ccg minus re-tune |
|---|---|---|---|---|---|
| (a) on re-tune | 12.917 | -0.062 ± 0.020 | -0.139 ± 0.029 | -0.438 ± 0.134 | +0.079 ± 0.033 |
| (b) on re-tune | 12.914 | -0.065 ± 0.017 | -0.142 ± 0.026 | -0.443 ± 0.125 | +0.033 ± 0.014 |
| (c) on re-tune | 12.911 | -0.068 ± 0.016 | -0.145 ± 0.026 | -0.459 ± 0.124 | +0.019 ± 0.016 |

k picked in the same nested LOSO: (b) 400, (c) 400 (fold picks [400.0, 800.0]). The HFA prior stacks on the re-tune: a further gain of the order of 0.06-0.07 MAE pooled, most of it in weeks 0-2. The re-tune alone moved weeks 0-2 by -0.46; adding the prior moves them a further -0.44. Whether the working baseline should be re-tune + prior is the next ruling; it is not decided here.

## 11. Calibration (Brier deciles, pooled FBS-v-FBS; per-fold sigma)

| decile | n | v0 (obs - pred) | (a) | (b) | (c) |
|---|---|---|---|---|---|
| 1 | 856 | -0.034 | -0.017 | -0.022 | -0.020 |
| 2 | 855 | -0.029 | -0.026 | -0.030 | -0.031 |
| 3 | 855 | +0.007 | +0.022 | +0.021 | +0.017 |
| 4 | 855 | -0.024 | -0.013 | -0.020 | -0.021 |
| 5 | 855 | +0.010 | +0.039 | +0.029 | +0.035 |
| 6 | 855 | -0.017 | +0.012 | +0.010 | +0.001 |
| 7 | 855 | +0.011 | +0.029 | +0.028 | +0.024 |
| 8 | 855 | -0.015 | +0.016 | +0.010 | +0.017 |
| 9 | 855 | +0.014 | +0.023 | +0.022 | +0.021 |
| 10 | 855 | +0.017 | +0.028 | +0.025 | +0.025 |

Deciles outside +-0.03 (each about 855 games): v0 1, (a) 1, (b) 0, (c) 2. Mean (obs - pred) over deciles: v0 -0.006, (a) +0.011, (b) +0.007, (c) +0.007: the variants' win probability for the home team runs low in most deciles, the same sign as their negative margin bias. Brier still improves; the count outside +-0.03 is not clearly better or worse than v0's.

## 12. What this does and does not show

- The pass rule was met by all three variants through the pooled route; the sizes are the same as the re-tune's (-0.077 pooled) but the profile differs: the prior helps weeks 0-5 and is neutral later, and is worse in the conference title games ((a) +2.6 SE, (b) +2.5 SE, (c) +1.4 SE) and slightly worse in bowls ((a) +1.1 SE, (b) +1.2 SE, (c) -0.0 SE).
- (a), (b), (c) are not separable: pooled MAE within 0.003, season-block SE 0.015-0.018. The three tests were not corrected for multiplicity; with a common mechanism that matters less.
- k is tuned on pooled all-weeks MAE; no k was tuned for weeks 0-2 specifically.
- 2014's prior is a single season (2013), fitted with no rating prior and a higher HFA (4.03) than any later season; 2014 under (b): -0.062 ± 0.071 (in line with the other seasons), and pooled results without 2014 are unchanged (summary).
- 2021's prior under (a) and (b) is the 2020 value (1.07); (c) dilutes it. 2020's HFA is a no-crowd season and enters later priors as it is.
- Local DB, not prod. Nothing deployed, no committed constant changed; `L1_V0` and `cfb_rate_l1` behaviour are untouched.
