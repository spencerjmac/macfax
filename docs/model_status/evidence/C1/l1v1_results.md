# C1 L1-V1: checkpoint at the end of the score-side track

Pre-registration: `docs/model_status/prereg/C1_L1V1_checkpoint.md` (committed `cf19612` before any result). Branch `audit/cfb-rating-l1v1` (from main `499fcf4`); local DB read-only, CFBD cache only (**0 CFBD requests**), no deploy, no constant or model changed. Harness `evidence/C1/l1v1/l1v1_run.py` (CR-2a harness, then the re-tune and the scoring), this file from `l1v1_render.py`; every number in `l1v1/l1v1_report.json`, predictions in `l1v1/l1v1_preds.npz`. Every FBS-v-FBS completed game, each predicted from games dated before its Eastern date (as-of, every week); pooled = the 11 counted seasons 2014-2019 and 2021-2025 (8,551 games); **2020 apart**; **2026 apart and partial** (775 FBS-v-FBS games to 2026-12-12; no bowls or playoff). ± is one paired game SE (SD of the per-game difference of absolute errors / √n); differences are model − comparator in MAE points (negative = the model is better). The C3 bar clauses 1, 2, 4 are a **progress check**; the bar is for the final published rating.

**What is scored.** *v0* = the committed v0 (cap 100, λ 3, κ 0.7, λ_fcs 2; free HFA and FCS level), as CR-1 scored it. *L1 v1* = v0 + HFA (a) + FCS (b-held) + MC (weights [0.7, 0, 0.1, 0.2], new-coach 0.9) + R (γ 1.5 on the 4-class recruiting z), uncapped, at the constants CR-2a/2b-3 fit (k 4, f 0, κ 1.0, λ_fcs 2). *L1 v1 re-tuned* = the same structure with k, f, κ and λ_fcs re-tuned jointly in nested LOSO. Replication checks: v1 equals CR-3b's `pred_base` (max difference 3.6e-06); the rebuilt v0, Last+HFA and CFBD Elo equal CR-1's predictions for 2014-2025 (max 2.2e-06, 1.9e-06, 1.9e-06), so the 2026 columns for those use the same code.

## Answer

**L1 v1 clears clauses 1 and 4 and fails clause 2 on one cell; re-tuned, it clears all three.** (Progress check only.)

- **Re-tune: nothing to change.** The nested search is interior on its first grid (k 2-12, f 0-0.3, κ 0.7-1.3, λ_fcs 0.5-8; no widening needed): the full-sample pick is k 4, f 0, κ 0.9, λ_fcs 2. Only κ moves from v1's constants (1.0 → 0.9); f is flat from 0 to 0.2 (the fade never exceeds k within a 15-game season). In-sample gain 0.0211 MAE; **held out -0.0060 ± 0.0095** (better in 7 of 11 seasons; 2026 -0.011 ± 0.026). By phase it trades weeks 0-2 (+0.061 ± 0.044) for bowls (-0.043 ± 0.027). The surface around v1 is flat: one-at-a-time changes of one grid step cost 0.002-0.054 MAE (κ to 1.0, v1's value: 0.021).
- **Clause 1 (pooled MAE better than v0 by > 2 SE and in ≥ 9 of 11 seasons): met by both.** MAE v0 13.056, v1 12.782, re-tuned 12.776; v1 − v0 -0.274 ± 0.039 (7.0 SE), re-tuned -0.280 ± 0.035 (8.0 SE); better in 11 of 11 seasons both ways.
- **Clause 2 (no phase worse than v0 by > 1 SE; beats last season's rating and CFBD Elo in weeks 0-2): v1 fails by one cell, re-tuned meets it.** Bowls: v1 − v0 +0.099 ± 0.097 (1.02 SE, n 405), re-tuned +0.055 ± 0.080 (0.7 SE). Weeks 0-2 (n 1,015): v1 − Last+HFA -1.257 ± 0.191, v1 − CFBD Elo -1.366 ± 0.200 (v0 was +0.29 and +0.18 behind them; the gain is 1.5 points of MAE in the phase). Re-tuned: -1.196 ± 0.170, -1.305 ± 0.175. The bowl cell is a hair over the line and the re-tune moves it under by noise, so this clause is borderline for bowls either way.
- **Clause 4 (constants interior): met.** Re-tuned: every fold and the full-sample pick interior on the first grid. v1's own constants are the CR-2a / CR-2b-3 full-sample picks (interior in those reports).
- **Gap to the closing line (reported, target ≤ 0.25 pooled):** v0 +0.761 ± 0.049, **v1 +0.487 ± 0.041**, re-tuned +0.481 ± 0.040; CFBD Elo +0.894. Weeks 0-2 closed from +2.24 to +0.69, weeks 3-5 from +0.94 to +0.55; weeks 10+ unchanged (+0.33 to +0.35), bowls slightly wider (+0.67 to +0.77). The pooled gap is still about twice the target; it is a late-season and bowl gap now.
- **2026 (partial):** v1 − v0 -0.460 ± 0.123 (3.7 SE), re-tuned -0.471 ± 0.113; weeks 0-2 (n 100) v1 − Last+HFA -1.196 ± 0.673, v1 − CFBD Elo -1.495 ± 0.727. 2020 apart: v1 − v0 +0.043 ± 0.196, re-tuned -0.031 ± 0.181: the one season with no gain.
- **Reference (not assessed):** Brier v0 0.1814, v1 0.1781, CFBD Elo 0.1836, line 0.1721; v1 beats CFBD Elo on Brier pooled (-5.49 ± 0.81 ×1000) and in 10 of 11 seasons. Calibration deciles: §3.

## 1. Re-tune (nested LOSO)

Constants searched jointly: k (the FBS prior pseudo-games; v0's λ), f (the prior fade: penalty = max(k, f·g/(1−f)), g = games so far), κ (the prior-mean scale; MC's κ), λ_fcs. Fixed: MC weights and new-coach shrink, γ = 1.5, the HFA rule, the FCS rules (level held; FCS team prior scale 0.7). Objective: pooled FBS-v-FBS all-weeks MAE over the fit seasons. Lags, HFA prior and FCS priors come from the CR-2a baseline chain (v0 constants), not re-run per grid point.

Grid rounds: 1 (initial grid interior: edge picks none). Final grid: k [2.0, 3.0, 4.0, 6.0, 8.0, 12.0], f [0.0, 0.05, 0.1, 0.15, 0.2, 0.3], κ [0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.3], λ_fcs [0.5, 1.0, 2.0, 4.0, 8.0]; 180 (k, f, λ_fcs) configurations × 7 κ values. f = 0 counts as interior (the no-fade case; the grid cannot extend below it).

| fold (held-out season) | k | f | κ | λ_fcs | fit-seasons MAE |
|---|---|---|---|---|---|
| 2014 | 3 | 0.2 | 0.9 | 1 | 12.7663 |
| 2015 | 4 | 0 | 0.9 | 2 | 12.7495 |
| 2016 | 4 | 0 | 0.9 | 2 | 12.6929 |
| 2017 | 4 | 0 | 0.9 | 2 | 12.7655 |
| 2018 | 3 | 0.2 | 0.9 | 1 | 12.7465 |
| 2019 | 4 | 0 | 0.9 | 2 | 12.7744 |
| 2021 | 4 | 0 | 0.9 | 4 | 12.7093 |
| 2022 | 3 | 0.2 | 0.9 | 1 | 12.7864 |
| 2023 | 3 | 0.2 | 0.9 | 1 | 12.7655 |
| 2024 | 4 | 0 | 0.9 | 2 | 12.7819 |
| 2025 | 4 | 0 | 0.9 | 2 | 12.8201 |
| 2020 | 4 | 0 | 0.9 | 2 | 12.7605 |
| 2026 | 4 | 0 | 0.9 | 2 | 12.7605 |
| full | 4 | 0 | 0.9 | 2 | 12.7605 |

Six of the 11 LOSO folds pick the full-sample point (k 4, f 0, κ 0.9, λ_fcs 2); four pick the near-tied (k 3, f 0.2, κ 0.9, λ_fcs 1) (full-sample MAE 12.7619 vs 12.7605) and one (2021) λ_fcs 4. κ = 0.9 in every fold; 2020, 2026 and full use the full-sample fit. v1's current constants score 12.7816 on the same objective (full sample), the pick 12.7605.

Profile of the full-sample objective, one constant at a time (others at the pick):

| k | 2.0 | 3.0 | 4.0 | 6.0 | 8.0 | 12.0 |
|---|---|---|---|---|---|---|
| MAE | 12.8259 | 12.7644 | 12.7605 | 12.8148 | 12.8956 | 13.0567 |

| κ | 0.7 | 0.8 | 0.9 | 1.0 | 1.1 | 1.2 | 1.3 |
|---|---|---|---|---|---|---|---|
| MAE | 12.8010 | 12.7673 | 12.7605 | 12.7816 | 12.8309 | 12.9099 | 13.0150 |

| λ_fcs | 0.5 | 1.0 | 2.0 | 4.0 | 8.0 |
|---|---|---|---|---|---|
| MAE | 12.7729 | 12.7632 | 12.7605 | 12.7629 | 12.7667 |

| f | 0.0 | 0.05 | 0.1 | 0.15 | 0.2 | 0.3 |
|---|---|---|---|---|---|---|
| MAE | 12.7605 | 12.7605 | 12.7605 | 12.7605 | 12.7605 | 12.7660 |

Held-out comparison of the re-tuned constants against v1's: -0.0060 ± 0.0095 pooled (block -0.0058 ± 0.0095, better in 7/11), by phase wk0-2 +0.061 ± 0.044, wk3-5 -0.007 ± 0.026, wk6-9 -0.019 ± 0.016, wk10+ -0.013 ± 0.012, ccg +0.009 ± 0.045, bowl -0.043 ± 0.027, cfp -0.008 ± 0.057. The re-tune is within noise of v1 everywhere, so the two are treated as one model with a 0.006 MAE band.

## 2. Progress check against the C3 bar (clauses 1, 2, 4)

Against v0, every week, 2014-2025 (2020 apart), FBS-v-FBS, held-out predictions (v1: constants fixed, nothing fit on these games beyond CR-2a/2b-3's own full-sample picks; re-tuned: nested LOSO).

| model | clause 1: pooled v − v0 (SE) | seasons better | clause 1 | clause 2: phases worse > 1 SE | wk0-2 − Last+HFA | wk0-2 − CFBD Elo | clause 2 | constants | clause 4 |
|---|---|---|---|---|---|---|---|---|---|
| L1 v1 | -0.274 ± 0.039 (7.0 SE) | 11/11 | **met** | bowl +0.099 ± 0.097 | -1.257 ± 0.191 | -1.366 ± 0.200 | **not met** | interior | **met** |
| L1 v1 re-tuned | -0.280 ± 0.035 (8.0 SE) | 11/11 | **met** | none | -1.196 ± 0.170 | -1.305 ± 0.175 | **met** | interior | **met** |

### 2.1 Pooled MAE, bias and seasons won (FBS-v-FBS)

| model | MAE | bias | Δ vs v0 ± game SE | seasons better than v0 | block mean ± SE |
|---|---|---|---|---|---|
| v0 (committed) | 13.056 | +0.441 | – | – | – |
| L1 v1 | 12.782 | -0.045 | -0.274 ± 0.039 | 11/11 | -0.275 ± 0.045 |
| L1 v1 re-tuned | 12.776 | -0.149 | -0.280 ± 0.035 | 11/11 | -0.281 ± 0.043 |
| Last-season rating + HFA | 14.322 | -0.051 | – | – | – |
| CFBD Elo | 13.188 | -0.082 | – | – | – |
| Closing line (median) | 12.294 | +0.119 | – | – | – |

Last+HFA and CFBD Elo are CR-1's LOSO-mapped baselines (CFBD Elo on the games where the stored Elo exists). Bias = mean(prediction − margin), home side positive.

### 2.2 By season (FBS-v-FBS): MAE, then Δ vs v0

| season | n | v0 | v1 | v1 re-tuned | Last+HFA | CFBD Elo | line | v1 − v0 | re-tuned − v0 |
|---|---|---|---|---|---|---|---|---|---|
| 2014 | 760 | 13.238 | 12.740 | 12.717 | 14.482 | 13.301 | 12.478 | -0.498 ± 0.150 | -0.521 ± 0.134 |
| 2015 | 765 | 13.388 | 12.880 | 12.873 | 14.434 | 13.201 | 12.441 | -0.508 ± 0.133 | -0.515 ± 0.116 |
| 2016 | 760 | 13.641 | 13.497 | 13.453 | 14.535 | 13.670 | 12.847 | -0.145 ± 0.135 | -0.188 ± 0.119 |
| 2017 | 776 | 12.945 | 12.737 | 12.711 | 14.912 | 13.339 | 12.182 | -0.208 ± 0.134 | -0.234 ± 0.119 |
| 2018 | 772 | 13.281 | 12.853 | 12.917 | 14.335 | 13.358 | 12.621 | -0.428 ± 0.134 | -0.364 ± 0.118 |
| 2019 | 774 | 12.937 | 12.612 | 12.621 | 14.570 | 12.983 | 12.158 | -0.324 ± 0.119 | -0.316 ± 0.107 |
| 2020 (COVID; apart) | 534 | 13.351 | 13.394 | 13.320 | 14.644 | 13.452 | 12.884 | +0.043 ± 0.196 | -0.031 ± 0.181 |
| 2021 | 770 | 13.384 | 13.280 | 13.304 | 14.512 | 13.391 | 12.538 | -0.104 ± 0.142 | -0.079 ± 0.132 |
| 2022 | 776 | 12.809 | 12.510 | 12.517 | 13.864 | 12.946 | 12.019 | -0.299 ± 0.127 | -0.292 ± 0.112 |
| 2023 | 792 | 12.857 | 12.728 | 12.727 | 13.813 | 12.927 | 12.122 | -0.129 ± 0.120 | -0.130 ± 0.102 |
| 2024 | 798 | 12.839 | 12.587 | 12.553 | 14.320 | 13.238 | 12.068 | -0.252 ± 0.120 | -0.287 ± 0.104 |
| 2025 | 808 | 12.356 | 12.223 | 12.189 | 13.807 | 12.748 | 11.814 | -0.133 ± 0.116 | -0.166 ± 0.106 |
| 2026 (partial; apart) | 775 | 12.652 | 12.192 | 12.181 | 13.461 | 12.614 | 11.603 | -0.460 ± 0.123 | -0.471 ± 0.113 |

### 2.3 By phase (FBS-v-FBS, 11 counted seasons): MAE, then Δ vs v0

| phase | n | v0 | v1 | v1 re-tuned | Last+HFA | CFBD Elo | line | v1 − v0 | re-tuned − v0 | bias v0 / v1 / re-tuned |
|---|---|---|---|---|---|---|---|---|---|---|
| wk0-2 | 1015 | 14.320 | 12.771 | 12.832 | 14.028 | 14.137 | 12.076 | -1.549 ± 0.210 | -1.488 ± 0.191 | -1.31 / -1.35 / -1.80 |
| wk3-5 | 1761 | 13.020 | 12.628 | 12.621 | 13.772 | 13.105 | 12.082 | -0.392 ± 0.104 | -0.399 ± 0.092 | +1.44 / +0.31 / +0.14 |
| wk6-9 | 2362 | 12.881 | 12.804 | 12.784 | 14.183 | 13.049 | 12.305 | -0.077 ± 0.056 | -0.096 ± 0.049 | +0.37 / -0.13 / -0.15 |
| wk10+ | 2859 | 12.726 | 12.751 | 12.738 | 14.795 | 12.961 | 12.397 | +0.025 ± 0.038 | +0.012 ± 0.033 | +0.73 / +0.39 / +0.37 |
| ccg | 100 | 12.616 | 12.516 | 12.524 | 14.923 | 12.612 | 12.630 | -0.101 ± 0.138 | -0.092 ± 0.114 | -1.82 / -1.77 / -1.81 |
| bowl | 405 | 13.414 | 13.513 | 13.469 | 14.591 | 13.629 | 12.741 | +0.099 ± 0.097 | +0.055 ± 0.080 | -0.24 / -0.14 / -0.20 |
| cfp | 49 | 13.734 | 13.775 | 13.767 | 15.859 | 13.979 | 13.571 | +0.041 ± 0.263 | +0.033 ± 0.221 | -2.61 / -2.72 / -2.74 |

Phase cells under 150 games (ccg 100, cfp 49) are read for sign only.

### 2.4 Weeks 0-2 against last season's rating and CFBD Elo

| model | wk0-2 MAE (pooled) | − Last+HFA | − CFBD Elo | 2026: − Last+HFA (n 100) | 2026: − CFBD Elo (n 100) |
|---|---|---|---|---|---|
| v0 (committed) | 14.320 | +0.292 ± 0.165 | +0.182 ± 0.175 | +0.414 ± 0.631 | +0.115 ± 0.671 |
| L1 v1 | 12.771 | -1.257 ± 0.191 | -1.366 ± 0.200 | -1.196 ± 0.673 | -1.495 ± 0.727 |
| L1 v1 re-tuned | 12.832 | -1.196 ± 0.170 | -1.305 ± 0.175 | -1.171 ± 0.585 | -1.470 ± 0.627 |

Last+HFA wk0-2 MAE 14.028, CFBD Elo 14.137. By season (v1 − Last+HFA / v1 − CFBD Elo, wk0-2): 2014 -2.65 / -2.56; 2015 -1.76 / -2.20; 2016 -0.67 / -0.42; 2017 -1.49 / -1.52; 2018 -2.22 / -1.99; 2019 -0.52 / -0.43; 2020 -0.45 / +0.10; 2021 -0.88 / -1.18; 2022 -1.00 / -1.11; 2023 -1.27 / -1.02; 2024 -0.93 / -1.34; 2025 -0.60 / -1.37; 2026 -1.20 / -1.49.

### 2.5 Gap to the closing line (model MAE − line MAE, same games, median-of-providers line)

| phase | n | v0 | v1 | v1 re-tuned |
|---|---|---|---|---|
| wk0-2 | 1015 | +2.244 ± 0.240 | +0.695 ± 0.158 | +0.756 ± 0.159 |
| wk3-5 | 1761 | +0.937 ± 0.120 | +0.545 ± 0.095 | +0.538 ± 0.094 |
| wk6-9 | 2362 | +0.576 ± 0.078 | +0.499 ± 0.075 | +0.480 ± 0.072 |
| wk10+ | 2859 | +0.329 ± 0.059 | +0.354 ± 0.060 | +0.341 ± 0.058 |
| ccg | 100 | -0.014 ± 0.319 | -0.114 ± 0.310 | -0.106 ± 0.309 |
| bowl | 405 | +0.673 ± 0.211 | +0.772 ± 0.223 | +0.729 ± 0.216 |
| cfp | 49 | +0.163 ± 0.516 | +0.203 ± 0.458 | +0.195 ± 0.452 |
| pooled | 8551 | +0.761 ± 0.049 | +0.487 ± 0.041 | +0.481 ± 0.040 |

| season | v0 − line | v1 − line | re-tuned − line |
|---|---|---|---|
| 2014 | +0.761 ± 0.166 | +0.263 ± 0.127 | +0.240 ± 0.120 |
| 2015 | +0.947 ± 0.162 | +0.439 ± 0.140 | +0.432 ± 0.135 |
| 2016 | +0.795 ± 0.166 | +0.650 ± 0.130 | +0.607 ± 0.129 |
| 2017 | +0.763 ± 0.149 | +0.554 ± 0.131 | +0.528 ± 0.126 |
| 2018 | +0.659 ± 0.162 | +0.232 ± 0.120 | +0.296 ± 0.119 |
| 2019 | +0.779 ± 0.160 | +0.455 ± 0.132 | +0.463 ± 0.131 |
| 2020 | +0.467 ± 0.237 | +0.510 ± 0.208 | +0.437 ± 0.204 |
| 2021 | +0.845 ± 0.169 | +0.742 ± 0.150 | +0.766 ± 0.151 |
| 2022 | +0.789 ± 0.168 | +0.491 ± 0.141 | +0.498 ± 0.136 |
| 2023 | +0.735 ± 0.165 | +0.606 ± 0.149 | +0.606 ± 0.144 |
| 2024 | +0.772 ± 0.168 | +0.520 ± 0.146 | +0.485 ± 0.142 |
| 2025 | +0.542 ± 0.166 | +0.409 ± 0.135 | +0.375 ± 0.134 |
| 2026 | +1.049 ± 0.176 | +0.589 ± 0.142 | +0.578 ± 0.140 |

Pooled line MAE 12.294. Target ≤ 0.25 (reported, not a bar); v1's pooled gap 0.487.

### 2.6 By week (FBS-v-FBS, 11 counted seasons): MAE

| week | n | v0 | v1 | v1 re-tuned | line | v1 − v0 |
|---|---|---|---|---|---|---|
| 1 | 494 | 14.97 | 13.08 | 13.17 | 12.31 | -1.89 |
| 2 | 521 | 13.70 | 12.48 | 12.51 | 11.86 | -1.23 |
| 3 | 561 | 13.94 | 13.27 | 13.30 | 12.66 | -0.67 |
| 4 | 595 | 12.64 | 12.40 | 12.37 | 11.83 | -0.23 |
| 5 | 605 | 12.55 | 12.25 | 12.23 | 11.79 | -0.29 |
| 6 | 583 | 12.68 | 12.59 | 12.54 | 11.95 | -0.09 |
| 7 | 589 | 12.99 | 12.87 | 12.86 | 12.39 | -0.13 |
| 8 | 609 | 13.15 | 12.99 | 13.00 | 12.42 | -0.17 |
| 9 | 581 | 12.69 | 12.77 | 12.72 | 12.46 | +0.08 |
| 10 | 623 | 12.75 | 12.80 | 12.75 | 12.42 | +0.04 |
| 11 | 621 | 12.44 | 12.41 | 12.42 | 12.02 | -0.03 |
| 12 | 635 | 13.04 | 13.07 | 13.03 | 12.64 | +0.04 |
| 13 | 675 | 12.95 | 12.94 | 12.95 | 12.66 | -0.01 |
| 14 | 352 | 11.97 | 12.10 | 12.10 | 11.94 | +0.13 |

### 2.7 FBS-v-FCS apart (constants unchanged by this task; FCS rules fixed)

| model | n | MAE | bias | Brier | Δ vs v0 ± SE |
|---|---|---|---|---|---|
| v0 (committed) | 1252 | 15.556 | -2.77 | 0.0701 | – |
| L1 v1 | 1252 | 14.132 | -0.93 | 0.0556 | -1.424 ± 0.223 |
| L1 v1 re-tuned | 1252 | 14.034 | -0.87 | 0.0549 | -1.522 ± 0.219 |
| Closing line (median) | 1159 | 12.473 | -0.30 | 0.0485 | – |

| phase | n | v0 | v1 | re-tuned | line | v1 − v0 | re-tuned − v0 |
|---|---|---|---|---|---|---|---|
| wk0-2 | 836 | 16.51 | 14.65 | 14.56 | 12.97 | -1.856 ± 0.311 | -1.954 ± 0.304 |
| wk3-5 | 299 | 14.13 | 13.40 | 13.35 | 11.88 | -0.725 ± 0.303 | -0.783 ± 0.298 |
| wk6-9 | 33 | 11.85 | 12.11 | 11.92 | 10.22 | +0.263 ± 0.712 | +0.073 ± 0.651 |
| wk10+ | 84 | 12.60 | 12.33 | 12.12 | 10.73 | -0.271 ± 0.449 | -0.481 ± 0.456 |

## 3. Brier and calibration deciles (reference only; WP is rebuilt in CR-7)

Brier = Φ(pred / σ), σ per held-out season = SD of the predictor's own residuals on the other 10 counted seasons (CR-1's rule; re-tuned: the fold's constants).

| model | Brier (pooled) | − CFBD Elo, ×1000 ± SE | seasons better than CFBD Elo |
|---|---|---|---|
| v0 (committed) | 0.1814 | -2.16 ± 0.81 | 8/11 |
| L1 v1 | 0.1781 | -5.49 ± 0.81 | 10/11 |
| L1 v1 re-tuned | 0.1780 | -5.55 ± 0.80 | 10/11 |
| CFBD Elo | 0.1836 | – | – |
| Closing line (median) | 0.1721 | – | 11/11 |
| Last-season rating + HFA | 0.2053 | – | – |

Equal-count deciles of the predicted win probability, pooled FBS-v-FBS (n per decile ≈ 855): observed − predicted, in percentage points.

| model | d1 | d2 | d3 | d4 | d5 | d6 | d7 | d8 | d9 | d10 | within ±3 pts |
|---|---|---|---|---|---|---|---|---|---|---|---|
| v0 (committed) | -3.4 | -2.9 | +0.7 | -2.4 | +1.0 | -1.7 | +1.1 | -1.5 | +1.4 | +1.7 | 9/10 |
| L1 v1 | -0.4 | -0.8 | +2.7 | +1.8 | +2.4 | -1.2 | +0.3 | +0.1 | +0.7 | +1.3 | 10/10 |
| L1 v1 re-tuned | -1.8 | -1.4 | +3.6 | +1.0 | +2.6 | -1.3 | +0.8 | +0.5 | +1.5 | +1.7 | 9/10 |
| CFBD Elo | -1.1 | -2.2 | +1.5 | +0.4 | +0.2 | +1.7 | +0.6 | -0.6 | +2.3 | +1.2 | 10/10 |
| Closing line (median) | -1.0 | -3.3 | +0.4 | -0.3 | -2.3 | +3.1 | +1.0 | +2.6 | +1.6 | +0.9 | 8/10 |

| mean predicted | d1 | d2 | d3 | d4 | d5 | d6 | d7 | d8 | d9 | d10 |
|---|---|---|---|---|---|---|---|---|---|---|
| L1 v1 | 0.130 | 0.272 | 0.371 | 0.461 | 0.547 | 0.627 | 0.706 | 0.786 | 0.869 | 0.957 |
| CFBD Elo | 0.152 | 0.297 | 0.396 | 0.481 | 0.554 | 0.627 | 0.697 | 0.769 | 0.845 | 0.936 |

Clause 3 as a count (not assessed): v1 beats CFBD Elo on Brier pooled and in 10/11 seasons; deciles within ±3 points: v1 10/10, re-tuned 9/10 (decile 3 of the re-tuned model is +3.6), v0 9/10. Every decile has ≈ 855 games, so the ≥ 200 rule applies to all ten.

## 4. Caveats

- **Not an independent test.** v1's MC constants, γ and the HFA/FCS rules were chosen on these same 2014-2025 seasons (CR-2a nested LOSO for MC; CR-2b-3's γ is post-hoc, CR-3a/3c-2 chose the HFA and FCS rules by their own bars). The progress check measures how far the accumulated choices carry together, not a fresh held-out test; 2026 is the only season no step used, and it is partial.
- **Re-tune scope.** Lags, HFA prior and FCS priors are those of the v0-constants baseline chain; a chain whose own finals feed forward (ERA-1) with re-tuned constants is a different object, not tuned. The re-tune searched four constants on 2-12 / 0-0.3 / 0.7-1.3 / 0.5-8 grids and found a flat surface; f is unidentified between 0 and 0.2.
- **2020 and 2026.** 2020 (COVID) is apart and the only season v1 does not beat v0; 2026 has no bowls or playoff, so the bowl cell the progress check turns on is 2014-2025 only.
- **Bowl cell.** 405 games; v1's +0.099 ± 0.097 is 1.02 SE, so clause 2 turns on a hair. CR-3b found bowls improve with a prediction shrink and CR-3d found bowl predictions want m ≈ 0.65; neither is applied here.
- **Paired game SE** treats games as independent; season-block SE (11 seasons) is beside it for clause 1.
- Nothing in `L1_V0`, `cfb_rate_l1`, the stored ratings or the site changed.
