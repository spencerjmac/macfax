# C1 CR-2b-3: a recruiting level term on the MC prior, walk-forward (post-hoc)

Pre-registration: `docs/model_status/prereg/C1_CR2b3_recruiting.md` (commit `1b5caa6`, before any result). **Post-hoc**: the term was chosen after CR-2b-2 showed that recruiting carried D-s's gain; the 2014-2025 walk-forward is not an independent test, 2026 is. Harness `evidence/C1/cr2b3/cr2b3_run.py` (runs the CR-2a harness unchanged; read-only DB, CFBD cache only: **0 CFBD requests**); this file from `cr2b3_render.py`. Baseline = MC (CR-2a). γ = 0 reproduces CR-2a's `pred_MC` (max 2.6e-06); the recomputed recruiting feature matches CR-2b-1's CSV (max 5e-06, the CSV's rounding). Rule sample: FBS-v-FBS, as-of every game, walk-forward tests 2017-2019 + 2021-2025 (γ fit on earlier counted seasons only, first fit 2014-2016); 2020 apart; 2026 confirmation. ± = paired game SE.

## Verdict

- **R passes the pre-registered rule, narrowly, on the pooled clause.** Prior = MC + γ·z (z = within-season z-score of the 4-class recruiting mean), γ ≈ **1.50** rating points per SD. Walk-forward pooled ΔMAE vs MC **-0.027 ± 0.012** (2.15 SE; block -0.027 ± 0.008, better in 7/8 seasons). MAE 12.723 → 12.696; Brier 0.1798 → 0.1796 (-0.00023 ± 0.00016).
- γ is **interior** in every fit (full sample 1.5, walk-forward folds 1.25-1.75, LOSO folds 1.5-1.75; grid -4.0 to 12.0, not widened).
- **2026 confirmed**: -0.055 ± 0.034 vs MC (rule: ≤ +1 SE), 775 FBS-v-FBS games through 2026-12-12.
- The weeks 0-2 clause fails (weeks 0-2 -0.206 ± 0.071 is a 2.9 SE gain, but **wk6-9, bowl** are worse by > 1 SE); the pass rests on the pooled clause.
- **Where it works:** weeks 0-2 MAE 13.092 → 12.887, week-1 bias -2.97 → -2.02 (oracle -1.97), week 2 -1.13 → -0.42.
- **Where it does not:** bowl +0.069 ± 0.035 (2.0 SE worse), weeks 6-9 +0.018 ± 0.014; 2020 +0.064 ± 0.036 (worse); FBS-v-FCS +0.044 ± 0.041; and the gain fades: by season 2017 -0.033, 2018 -0.029, 2019 -0.045, 2021 -0.017, 2022 -0.050, 2023 -0.053, 2024 -0.002, 2025 +0.011. Each season's own best γ (descriptive) falls to 0.75 (2024) and 0.5 (2025) from about 2 earlier; the walk-forward γ drifts up to 1.75 in 2024-2025 on older data.
- **Oracle gap closed** (2017-2025 walk-forward, FBS-v-FBS): MC 10.5% → R 13.1% (+2.6); weeks 0-2 22.9% → 29.6% (+6.7); 2026 16.9% → 22.4% (+5.5). Small beside the oracle's -0.83 on 2026.
- **Talent instead of recruiting** (sensitivity, no choosing): same shape, slightly weaker: on 2018-2025 T -0.020 ± 0.017 vs R -0.026 ± 0.014 on the same games (T − R +0.006 ± 0.007); 2026 T -0.041 ± 0.034. Within a season the two z-scores correlate 0.91-0.98, so they are one signal here.

## Rule

| clause | result |
|---|---|
| pooled walk-forward ΔMAE vs MC (> 2 SE better) | -0.027 ± 0.012 → yes (2.15 SE) |
| weeks 0-2 > 2 SE better, no phase worse > 1 SE | -0.206 ± 0.071; worse: wk6-9, bowl → no |
| γ interior (full, walk-forward, LOSO) | yes |
| 2026 R − MC ≤ +1 SE | -0.055 ± 0.034 → yes |
| **pass** | **yes** |

Paired ΔMAE vs MC by phase (walk-forward tests): wk0-2 -0.206 ± 0.071; wk3-5 -0.053 ± 0.034; wk6-9 +0.018 ± 0.014; wk10+ +0.005 ± 0.011; ccg -0.059 ± 0.038; bowl +0.069 ± 0.035; cfp -0.077 ± 0.105.

## γ (rating points per SD of recruiting)

| season | walk-forward γ | fit seasons | LOSO γ | own best γ (in-sample) | R_wf − MC | R_loso − MC |
|---|---|---|---|---|---|---|
| 2014 | – | – | 1.5 | 1.0 | – | -0.014 ± 0.033 |
| 2015 | – | – | 1.5 | 2.25 | – | -0.044 ± 0.035 |
| 2016 | – | – | 1.75 | 0.75 | – | +0.009 ± 0.038 |
| 2017 | 1.25 | 14+15+16 | 1.5 | 1.75 | -0.033 ± 0.029 | -0.035 ± 0.035 |
| 2018 | 1.5 | 14+15+16+17 | 1.5 | 2.5 | -0.029 ± 0.033 | -0.029 ± 0.033 |
| 2019 | 1.5 | 14+15+16+17+18 | 1.5 | 2.0 | -0.045 ± 0.036 | -0.045 ± 0.036 |
| 2020 | 1.5 | 14+15+16+17+18+19 | 1.5 | – | +0.064 ± 0.036 | +0.064 ± 0.036 |
| 2021 | 1.5 | 14+15+16+17+18+19 | 1.5 | 1.5 | -0.017 ± 0.035 | -0.017 ± 0.035 |
| 2022 | 1.5 | 14+15+16+17+18+19+21 | 1.5 | 1.75 | -0.050 ± 0.035 | -0.050 ± 0.035 |
| 2023 | 1.5 | 14+15+16+17+18+19+21+22 | 1.5 | 2.5 | -0.053 ± 0.033 | -0.053 ± 0.033 |
| 2024 | 1.75 | 14+15+16+17+18+19+21+22+23 | 1.5 | 0.75 | -0.002 ± 0.040 | -0.004 ± 0.035 |
| 2025 | 1.75 | 14+15+16+17+18+19+21+22+23+24 | 1.75 | 0.5 | +0.011 ± 0.039 | +0.011 ± 0.039 |
| 2026 | 1.5 | 14+15+16+17+18+19+21+22+23+24+25 | 1.5 | – | -0.055 ± 0.034 | -0.055 ± 0.034 |

Full sample (11 counted seasons): γ = 1.5. 2020 and 2026 are fit on all counted seasons before them (2026: all 11). Own best γ is that single season's optimum, descriptive only.

Nested LOSO (comparison): 8 test seasons -0.027 ± 0.012; all 11 counted seasons -0.025 ± 0.011 (block -0.025 ± 0.007, 9/11 better). LOSO vs walk-forward on the 8 tests: -0.0006 ± 0.0010: using future seasons in the fit buys nothing, because γ is nearly constant across folds.

## MAE, bias, Brier (FBS-v-FBS)

| 2017-2025 tests | n | MAE | bias | Brier | wk0-2 MAE | wk0-2 bias | wk0-2 Brier |
|---|---|---|---|---|---|---|---|
| baseline (CR-2a) | 6266 | 12.829 | -0.66 | – | 13.794 | -3.33 | – |
| oracle (leaky) | 6266 | 11.815 | -0.29 | – | 10.726 | -1.58 | – |
| MC | 6266 | 12.723 | -0.36 | 0.1798 | 13.092 | -2.05 | 0.1612 |
| R walk-forward | 6266 | 12.696 | -0.18 | 0.1796 | 12.887 | -1.22 | 0.1595 |
| R nested LOSO | 6266 | 12.695 | -0.18 | 0.1796 | 12.880 | -1.22 | 0.1595 |
| T talent (sens.) | 5490 | 12.696 | -0.20 | 0.1809 | 12.881 | -1.40 | 0.1606 |
| closing line | 6266 | 12.187 | -0.07 | – | 12.080 | -0.32 | – |

T's rows cover 2018-2025 only (2017 has no talent walk-forward), so its pooled numbers are on fewer games than the others; the like-for-like comparison is in the sensitivity section.

**By phase: MAE**

| predictor | wk0-2 | wk3-5 | wk6-9 | wk10+ | ccg | bowl | cfp |
|---|---|---|---|---|---|---|---|
| baseline (CR-2a) | 13.794 | 12.831 | 12.794 | 12.417 | 12.591 | 13.610 | 12.421 |
| oracle (leaky) | 10.726 | 11.411 | 12.022 | 12.055 | 12.157 | 13.332 | 12.026 |
| MC | 13.092 | 12.717 | 12.754 | 12.440 | 12.488 | 13.738 | 12.411 |
| R walk-forward | 12.887 | 12.665 | 12.771 | 12.445 | 12.429 | 13.808 | 12.334 |
| R nested LOSO | 12.880 | 12.667 | 12.772 | 12.444 | 12.425 | 13.808 | 12.335 |
| closing line | 12.080 | 12.167 | 12.255 | 12.080 | 12.747 | 12.759 | 12.262 |

**By phase: bias**

| predictor | wk0-2 | wk3-5 | wk6-9 | wk10+ | ccg | bowl | cfp |
|---|---|---|---|---|---|---|---|
| baseline (CR-2a) | -3.33 | -0.53 | -0.48 | +0.11 | -1.71 | -0.52 | -0.98 |
| oracle (leaky) | -1.58 | +0.12 | -0.48 | +0.18 | -1.68 | -0.58 | -0.63 |
| MC | -2.05 | -0.12 | -0.42 | +0.20 | -1.58 | -0.40 | -0.93 |
| R walk-forward | -1.22 | +0.16 | -0.39 | +0.26 | -1.57 | -0.36 | -0.93 |
| R nested LOSO | -1.22 | +0.16 | -0.39 | +0.26 | -1.56 | -0.36 | -0.93 |
| closing line | -0.32 | +0.39 | -0.47 | +0.20 | -1.67 | -0.60 | -0.46 |

**By phase: Brier**

| predictor | wk0-2 | wk3-5 | wk6-9 | wk10+ | ccg | bowl | cfp |
|---|---|---|---|---|---|---|---|
| MC | 0.1612 | 0.1670 | 0.1914 | 0.1753 | 0.1904 | 0.2465 | 0.1734 |
| R walk-forward | 0.1595 | 0.1660 | 0.1914 | 0.1754 | 0.1898 | 0.2491 | 0.1726 |
| R nested LOSO | 0.1595 | 0.1659 | 0.1915 | 0.1753 | 0.1894 | 0.2494 | 0.1723 |

**By season (MAE | bias | Brier; 2014-2016 are fit-only, no walk-forward R; 2020 and 2026 apart)**

| season | n | MC MAE | R MAE | oracle MAE | MC bias | R bias | MC Brier | R Brier | R − MC |
|---|---|---|---|---|---|---|---|---|---|
| 2014 | 760 | 12.771 | – | 12.016 | +1.17 | – | nan | – | – |
| 2015 | 765 | 12.961 | – | 12.206 | -0.01 | – | nan | – | – |
| 2016 | 760 | 13.507 | – | 12.745 | -0.72 | – | nan | – | – |
| 2017 | 776 | 12.772 | 12.739 | 11.751 | +0.04 | +0.19 | 0.1725 | 0.1720 | -0.033 ± 0.029 |
| 2018 | 772 | 12.921 | 12.892 | 12.101 | +0.26 | +0.44 | 0.1708 | 0.1700 | -0.029 ± 0.033 |
| 2019 | 774 | 12.657 | 12.612 | 11.554 | -1.07 | -0.89 | 0.1680 | 0.1677 | -0.045 ± 0.036 |
| 2021 | 770 | 13.297 | 13.280 | 12.374 | -0.90 | -0.72 | 0.1854 | 0.1860 | -0.017 ± 0.035 |
| 2022 | 776 | 12.560 | 12.510 | 11.739 | -0.13 | +0.04 | 0.1958 | 0.1952 | -0.050 ± 0.035 |
| 2023 | 792 | 12.796 | 12.743 | 11.982 | -0.26 | -0.08 | 0.1797 | 0.1794 | -0.053 ± 0.033 |
| 2024 | 798 | 12.591 | 12.590 | 11.712 | -0.45 | -0.23 | 0.1867 | 0.1866 | -0.002 ± 0.040 |
| 2025 | 808 | 12.216 | 12.227 | 11.328 | -0.40 | -0.15 | 0.1793 | 0.1795 | +0.011 ± 0.039 |
| 2020 | 534 | 13.330 | 13.394 | 11.910 | +2.07 | +2.14 | 0.1863 | 0.1860 | +0.064 ± 0.036 |
| 2026 | 775 | 12.247 | 12.192 | 11.416 | +0.18 | +0.38 | 0.1849 | 0.1840 | -0.055 ± 0.034 |

**Bias by week, weeks 0-5 (predicted − actual; 2017-2025 tests)**

| predictor | wk 1 | wk 2 | wk 3 | wk 4 | wk 5 |
|---|---|---|---|---|---|
| baseline (CR-2a) | -4.56 | -2.12 | -1.31 | -0.07 | -0.29 |
| oracle (leaky) | -1.97 | -1.19 | -0.45 | +0.53 | +0.22 |
| MC | -2.97 | -1.13 | -0.55 | +0.40 | -0.27 |
| R walk-forward | -2.02 | -0.42 | -0.11 | +0.76 | -0.20 |
| R nested LOSO | -2.02 | -0.43 | -0.11 | +0.75 | -0.21 |

**By phase, R − MC:**

| phase | n | ΔMAE ± SE | ΔBrier ± SE |
|---|---|---|---|
| wk0-2 | 755 | -0.206 ± 0.071 | -0.00173 ± 0.00078 |
| wk3-5 | 1284 | -0.053 ± 0.034 | -0.00094 ± 0.00043 |
| wk6-9 | 1723 | +0.018 ± 0.014 | +0.00006 ± 0.00023 |
| wk10+ | 2094 | +0.005 ± 0.011 | +0.00014 ± 0.00015 |
| ccg | 77 | -0.059 ± 0.038 | -0.00062 ± 0.00080 |
| bowl | 293 | +0.069 ± 0.035 | +0.00260 ± 0.00082 |
| cfp | 40 | -0.077 ± 0.105 | -0.00085 ± 0.00147 |

## 2026 confirmation and FBS-v-FCS

| 2026 | FBS-v-FBS MAE | bias | Brier | R/T − MC | FBS-v-FCS MAE |
|---|---|---|---|---|---|
| baseline (CR-2a) | 12.416 | -0.15 | – |  | 14.149 |
| oracle (leaky) | 11.416 | +0.09 | – | -0.832 ± 0.163 | 13.772 |
| MC | 12.247 | +0.18 | 0.1849 |  | 14.322 |
| R walk-forward | 12.192 | +0.38 | 0.1840 | -0.055 ± 0.034 | 14.449 |
| T talent (sens.) | 12.206 | +0.36 | 0.1840 | -0.041 ± 0.034 | 14.440 |
| closing line | 11.603 | -0.43 | – |  | 12.400 |

2026 by phase, R − MC: wk0-2 -0.499 ± 0.199; wk3-5 -0.045 ± 0.078; wk6-9 +0.071 ± 0.032; wk10+ -0.008 ± 0.022; ccg +0.111 ± 0.088. 2026 weeks 0-5 bias: MC -5.25/-1.31/+0.53/+2.95/-1.39; R -3.69/-0.81/+1.10/+3.21/-1.41; oracle -5.45/-0.85/+0.19/+1.28/-0.19.

FBS-v-FCS walk-forward, R − MC: +0.044 ± 0.041 (not in the rule). 2020 FBS-v-FBS MAE: MC 13.330, R 13.394. Gap to the closing line (positive = worse than the line): MC +0.536 ± 0.050 → R +0.509 ± 0.049; weeks 0-2 +1.013 ± 0.209 → +0.807 ± 0.190; 2026 +0.644 ± 0.148 → +0.589 ± 0.142.

## Sensitivity: talent composite instead of recruiting (not a candidate)

| 2018-2025 tests (same games) | n | MAE | bias | ΔMAE vs MC | oracle gap closed | + over MC |
|---|---|---|---|---|---|---|
| baseline (CR-2a) | 5490 | 12.826 | -0.71 |  |  |  |
| oracle (leaky) | 5490 | 11.824 | -0.35 |  |  |  |
| MC | 5490 | 12.716 | -0.42 |  | 11.0% | 0.0% |
| R walk-forward | 5490 | 12.690 | -0.23 | -0.026 ± 0.014 | 13.6% | 2.6% |
| T talent (sens.) | 5490 | 12.696 | -0.20 | -0.020 ± 0.017 | 13.0% | 2.0% |

T walk-forward γ_T: full 1.5, folds 2018: 1.5, 2019: 2.0, 2021: 2.0, 2022: 2.0, 2023: 2.0, 2024: 2.0, 2025: 2.0, 2020: 2.0, 2026: 1.5 (interior: True). Talent has no 2014 rows, so its first fit is 2015-2017 and its first test 2018. T by phase vs MC: wk0-2 -0.214 ± 0.093; wk3-5 -0.015 ± 0.045; wk6-9 +0.007 ± 0.021; wk10+ +0.010 ± 0.016; ccg -0.034 ± 0.056; bowl +0.109 ± 0.049; cfp -0.062 ± 0.116.

## Checks and coverage

- FBS teams without any rated recruit in the 4 classes (z set to 0): none, every FBS team-season 2014-2026 has recruits. Talent missing: 2014: 128, 2025: 2 (2014: no talent data at all; 2025: Air Force, Navy).
- Brier σ per test season = SD of that predictor's residuals on its fit seasons (same game class), so no test-season information enters it; MC uses the same fit seasons.
- MC's per-fold constants come from CR-2a's nested LOSO (they used later seasons); they are nearly constant across folds and held fixed for both MC and R, so the comparison isolates γ.
- CFBD requests: 0.

## Not decided here

Nothing in `L1_V0`, `cfb_rate_l1` or the site changed. R passes a pre-registered rule at 2.15 SE on a post-hoc, partly in-sample question, with a gain that is largest early in the window and near zero in 2024-2025. A ruling is needed.
