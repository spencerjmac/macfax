# C1 CR-3d: context adjustments to L1 predictions

Pre-registration: `docs/model_status/prereg/C1_CR3d_context.md` (committed `3d7b114` with the step-0 coverage check, amended `0574232` before any result: interior rule for T). Branch `audit/cfb-rating-cr3d` (from main `684b73b`); local DB read-only, CFBD cache only (**0 CFBD requests**), no deploy, no constant or model changed. Harness: `evidence/C1/cr3d/cr3d_coverage.py` (step 0), `cr3d_features.py` (inputs), `cr3d_run.py` (fits and tables), this file from `cr3d_render.py`; every number in `cr3d/cr3d_report.json` and `cr3d/cr3d_coverage.json`, predictions in `cr3d/cr3d_preds.npz`. ± is one paired game SE (SD of the per-game difference of absolute errors / √n); differences are model − baseline in MAE points (negative = better). FBS-v-FBS held-out (nested LOSO) predictions on the 11 counted seasons (2014-2019, 2021-2025; 8,551 games) unless stated; 2020 and 2026 apart; **2026 is partial** (to 2026-12-12; no bowls or playoff).

## 0. Coverage (step 0, checked before the pre-registration)

| input | FBS-v-FBS (n 9860) | FBS-v-FBS worst season | FBS-v-FCS (n 1415) |
|---|---|---|---|
| venue coordinates | 99.97% | 99.75% | 100.00% |
| venue elevation | 99.77% | 99.22% | 99.93% |
| campus coordinates, both teams | 99.97% | 99.75% | 100.00% |
| campus elevation, both teams | 100.00% | 100.00% | 100.00% |
| kickoff date | 100.00% | 100.00% | 100.00% |
| previous game in the data, both teams | 93.63% | 86.14% | 21.77% |
| all location inputs | 99.76% | 99.22% | 99.93% |

All location and date inputs cover > 99% of FBS games in every season, so the task went ahead. "Previous game in the data" is not a gap for FBS teams (the 6.4% without one are first games of the season); for FCS teams it is (their games against FCS opponents are not in the data), so FBS-v-FCS rest uses 7 days for an unknown FCS side. Campus = the team's current home venue; elevation in metres. 25 FBS-v-FBS non-neutral games are more than 50 miles from the home team's campus venue (alternate home sites), which the home-travel term covers.

## Answer

**The bundle fails.** Pooled FBS-v-FBS -0.0269 ± 0.0145 (1.9 SE; baseline MAE 12.782): short of 2 SE. Neither target slice reaches 2 SE: bowls -0.188 ± 0.137 (1.4 SE), title games (ccg + CFP) -0.079 ± 0.260; weeks 0-2 are worse by > 1 SE (+0.048 ± 0.037). And the constants are **not interior**: the altitude threshold T sits at the lower edge (250 m, after the one widening) in every fold with α ≠ 0. 2026 is fine (-0.048 ± 0.042).

By component (ablation, §3):

- **(a) Scale** is the largest single piece: alone -0.0109 ± 0.0082 (s 0.94-0.96 across folds, 0.95 full-sample, as CR-3b's descriptive check found); dropping it from the bundle costs +0.0183 ± 0.0095. It improves bowls (-0.055 ± 0.019, 2.8 SE) but hurts title games (+0.088 ± 0.040).
- **(b) Game-type multipliers**: bowls want **less** spread (m_bowl 0.55-0.75 on top of s), conference title games and the CFP **more** (m_ccg 1.25-1.30, m_cfp 1.10-1.70, unstable: 49 CFP games). Alone -0.0105 ± 0.0076; bowls -0.189 ± 0.137 (the bowl SE is large: the shrink moves each bowl prediction by several points, for better or worse).
- **(c) Travel** τ = +0.6 points per 1,000 miles of extra visitor travel (folds 0.5-0.6); alone -0.0015 ± 0.0039. The direction is the expected one; the size is too small to measure.
- **(d) Rest** ρ = +0.16 points per day of rest advantage (folds 0.12-0.22; a bye against a normal week, 7 days, ≈ +1.1 points); alone -0.0032 ± 0.0054. The baseline's residual is +1.6 ± 0.6 points for home teams with ≥ 3 more rest days (n 752), but the −1..−2-day cell goes the other way, so the linear term buys little.
- **(e) Altitude** α = +1.25 points per 1,000 m of venue height above both the visitor's campus and T, with **T at its lower edge (250 m)**: the fit wants no threshold, i.e. an elevation-gain effect, not a high-altitude one; one fold jumps to α 7.25 with T 1,250. Alone -0.0008 ± 0.0053. Baseline residual for visitors climbing > 500 m: +1.8 ± 1.1 (n 204).
- **Post-hoc, not a candidate:** the bundle without altitude ("bundle − (e)") has interior constants and reaches -0.0280 ± 0.0138 (2.02 SE), with 2026 -0.030 ± 0.039. It was not pre-registered as a candidate (ablations carry no rule), it was found by looking at the ablation table, and it clears 2 SE by 0.03 SE; it is a lead for a future pre-registered test, not a pass.
- **Sizes are small everywhere**: the best model moves pooled MAE by 0.02-0.03 points (0.2%); Brier moves by < 0.0002. FBS-v-FCS (constants fitted on FBS-v-FBS, applied as is): bundle +0.007 ± 0.048.

## 1. Pass rule (bundle; pre-registered)

| test | value | met |
|---|---|---|
| pooled FBS-v-FBS > 2 paired SE | -0.0269 ± 0.0145 (1.86 SE); block -0.0273 ± 0.0249, better in 7/11 seasons | no |
| target slice bowls > 2 SE | -0.188 ± 0.137 (1.37 SE; n 405) | no |
| target slice title games (ccg + CFP) > 2 SE | -0.079 ± 0.260 (0.30 SE; n 149) | no |
| no phase worse by > 1 SE (cells ≥ 30) | worse: wk0-2 | no |
| constants interior | T at the lower edge 250 m in 13 of 14 fits (after widening T low and m_cfp high once) | no |
| 2026 not worse by > 1 SE | -0.048 ± 0.042 | yes |
| **result** |  | **FAIL** |

## 2. Constants (bundle, nested LOSO)

| fold (held-out season) | s | m_bowl | m_cfp | m_ccg | τ | ρ | α | T | fit MAE | sweeps |
|---|---|---|---|---|---|---|---|---|---|---|
| 2014 | 0.94 | 0.6 | 1.65 | 1.3 | 0.6 | 0.16 | 1.25 | 250 | 12.7421 | 3 |
| 2015 | 0.94 | 0.55 | 1.65 | 1.25 | 0.6 | 0.14 | 1.25 | 250 | 12.7214 | 3 |
| 2016 | 0.94 | 0.7 | 1.65 | 1.3 | 0.5 | 0.14 | 0.75 | 250 | 12.6761 | 3 |
| 2017 | 0.93 | 0.6 | 1.65 | 1.3 | 0.6 | 0.14 | 1.5 | 250 | 12.7293 | 3 |
| 2018 | 0.93 | 0.75 | 1.65 | 1.3 | 0.5 | 0.16 | 1.5 | 250 | 12.7258 | 4 |
| 2019 | 0.93 | 0.6 | 1.65 | 1.3 | 0.6 | 0.22 | 1.25 | 250 | 12.7384 | 3 |
| 2021 | 0.93 | 0.75 | 1.1 | 1.3 | 0.5 | 0.14 | 1 | 250 | 12.6912 | 3 |
| 2022 | 0.94 | 0.6 | 1.6 | 1.25 | 0.5 | 0.14 | 1.5 | 250 | 12.7617 | 4 |
| 2023 | 0.94 | 0.7 | 1.6 | 1.25 | 0.5 | 0.12 | 1 | 250 | 12.7505 | 3 |
| 2024 | 0.94 | 0.7 | 1.7 | 1.3 | 0.6 | 0.14 | 1 | 250 | 12.7582 | 3 |
| 2025 | 0.94 | 0.65 | 1.65 | 1.3 | 0.5 | 0.2 | 7.25 | 1250 | 12.7851 | 3 |
| 2020 | 0.93 | 0.7 | 1.65 | 1.3 | 0.6 | 0.16 | 1.25 | 250 | 12.7355 | 3 |
| 2026 | 0.93 | 0.7 | 1.65 | 1.3 | 0.6 | 0.16 | 1.25 | 250 | 12.7355 | 3 |
| full | 0.93 | 0.7 | 1.65 | 1.3 | 0.6 | 0.16 | 1.25 | 250 | 12.7355 | 3 |

s multiplies every prediction; m_bowl / m_cfp / m_ccg multiply s for their game type; τ points per 1,000 miles of (visitor − home) travel; ρ points per day of (home − visitor) rest, rest clipped to 5-14; α points per 1,000 m of (visitor − home) height gain above max(own campus, T); T in metres. Grids widened once: [['T', 'low'], ['mc', 'high']]. Fold "2020" and "2026" = fit on all 11 counted seasons, as "full".

Ablation fits (full-sample constants; interior):

| model | s | m_bowl | m_cfp | m_ccg | τ | ρ | α | T | interior |
|---|---|---|---|---|---|---|---|---|---|
| (a) scale alone | 0.95 | 1 | 1 | 1 | 0 | 0 | 0 | 1000 | yes |
| (b) game-type alone | 1 | 0.6 | 1.4 | 1.2 | 0 | 0 | 0 | 1000 | yes |
| (c) travel alone | 1 | 1 | 1 | 1 | 0.4 | 0 | 0 | 1000 | yes |
| (d) rest alone | 1 | 1 | 1 | 1 | 0 | 0.18 | 0 | 1000 | yes |
| (e) altitude alone | 1 | 1 | 1 | 1 | 0 | 0 | 1.75 | 250 | no: T |
| bundle − (a) | 1 | 0.65 | 1.5 | 1.2 | 0.2 | 0.16 | 1.25 | 250 | no: T |
| bundle − (b) | 0.93 | 1 | 1 | 1 | 0.6 | 0.16 | 1.25 | 250 | no: T |
| bundle − (c) | 0.95 | 0.7 | 1.55 | 1.25 | 0 | 0.14 | 1.75 | 250 | no: T |
| bundle − (d) | 0.94 | 0.65 | 1.55 | 1.25 | 0.5 | 0 | 1.25 | 250 | no: T |
| bundle − (e) | 0.93 | 0.65 | 1.65 | 1.3 | 0.7 | 0.16 | 0 | 1000 | yes |

## 3. Ablation

| model | pooled Δ MAE ± SE | SE gained | seasons better | bowls | title games | wk0-2 | 2026 | Δ Brier ×1000 | FBS-v-FCS Δ MAE | interior |
|---|---|---|---|---|---|---|---|---|---|---|
| bundle (a-e) | -0.0269 ± 0.0145 | +1.9 | 7/11 | -0.188 ± 0.137 | -0.079 ± 0.260 | +0.048 ± 0.037 | -0.048 ± 0.042 | -0.04 ± 0.23 | +0.007 ± 0.048 | no |
| (a) scale alone | -0.0109 ± 0.0082 | +1.3 | 7/11 | -0.055 ± 0.019 | +0.088 ± 0.040 | +0.063 ± 0.029 | -0.017 ± 0.025 | +0.13 ± 0.08 | +0.025 ± 0.046 | yes |
| (b) game-type alone | -0.0105 ± 0.0076 | +1.4 | 6/11 | -0.189 ± 0.137 | -0.090 ± 0.223 | +0.000 ± 0.000 | +0.011 ± 0.008 | -0.19 ± 0.14 | +0.000 ± 0.000 | yes |
| (c) travel alone | -0.0015 ± 0.0039 | +0.4 | 7/11 | -0.008 ± 0.018 | -0.025 ± 0.024 | -0.019 ± 0.014 | -0.004 ± 0.013 | -0.14 ± 0.07 | -0.012 ± 0.008 | yes |
| (d) rest alone | -0.0032 ± 0.0054 | +0.6 | 8/11 | -0.003 ± 0.004 | -0.007 ± 0.017 | +0.004 ± 0.010 | -0.020 ± 0.016 | +0.02 ± 0.10 | +0.040 ± 0.025 | yes |
| (e) altitude alone | -0.0008 ± 0.0053 | +0.1 | 5/11 | -0.021 ± 0.015 | +0.012 ± 0.025 | +0.014 ± 0.016 | -0.025 ± 0.020 | +0.04 ± 0.10 | -0.028 ± 0.017 | no |
| bundle − (a) | -0.0087 ± 0.0109 | +0.8 | 6/11 | -0.200 ± 0.136 | -0.086 ± 0.251 | +0.008 ± 0.019 | -0.025 ± 0.024 | -0.15 ± 0.20 | +0.014 ± 0.031 | no |
| bundle − (b) | -0.0204 ± 0.0129 | +1.6 | 7/11 | -0.092 ± 0.038 | +0.067 ± 0.059 | +0.042 ± 0.039 | -0.067 ± 0.041 | +0.09 ± 0.20 | +0.007 ± 0.051 | no |
| bundle − (c) | -0.0225 ± 0.0135 | +1.7 | 6/11 | -0.200 ± 0.130 | -0.076 ± 0.242 | +0.077 ± 0.035 | -0.046 ± 0.034 | +0.07 ± 0.21 | +0.017 ± 0.047 | no |
| bundle − (d) | -0.0253 ± 0.0135 | +1.9 | 7/11 | -0.191 ± 0.139 | -0.073 ± 0.246 | +0.039 ± 0.036 | -0.035 ± 0.036 | -0.09 ± 0.21 | -0.008 ± 0.050 | no |
| bundle − (e) | -0.0280 ± 0.0138 | +2.0 | 7/11 | -0.181 ± 0.140 | -0.098 ± 0.261 | +0.033 ± 0.035 | -0.030 ± 0.039 | -0.15 ± 0.22 | +0.022 ± 0.047 | yes |

Drop-one against the full bundle (positive = the component helped the bundle):

| component removed | pooled | bowls | title games | 2026 |
|---|---|---|---|---|
| (a) | +0.0183 ± 0.0095 | -0.013 ± 0.013 | -0.008 ± 0.022 | +0.023 ± 0.034 |
| (b) | +0.0066 ± 0.0076 | +0.096 ± 0.113 | +0.146 ± 0.292 | -0.019 ± 0.011 |
| (c) | +0.0044 ± 0.0048 | -0.012 ± 0.023 | +0.003 ± 0.038 | +0.003 ± 0.019 |
| (d) | +0.0016 ± 0.0049 | -0.003 ± 0.008 | +0.005 ± 0.026 | +0.013 ± 0.015 |
| (e) | -0.0010 ± 0.0042 | +0.007 ± 0.013 | -0.019 ± 0.021 | +0.019 ± 0.014 |

## 4. MAE, bias and Brier

### 4.1 Pooled (11 counted seasons)

| model | FBS-v-FBS MAE | bias | Brier | calibration slope | FBS-v-FCS MAE | bias | Brier |
|---|---|---|---|---|---|---|---|
| baseline | 12.7816 | -0.045 | 0.17811 | 0.963 | 14.132 | -0.93 | 0.0556 |
| bundle (a-e) | 12.7547 | +0.118 | 0.17807 | 1.030 | 14.139 | -2.10 | 0.0557 |
| (a) scale alone | 12.7708 | -0.257 | 0.17824 | 1.016 | 14.157 | -2.44 | 0.0561 |
| (b) game-type alone | 12.7711 | -0.045 | 0.17792 | 0.965 | 14.132 | -0.93 | 0.0556 |
| (c) travel alone | 12.7801 | +0.205 | 0.17797 | 0.962 | 14.121 | -0.74 | 0.0553 |
| (d) rest alone | 12.7784 | -0.042 | 0.17812 | 0.963 | 14.173 | -0.59 | 0.0556 |
| (e) altitude alone | 12.7809 | +0.103 | 0.17815 | 0.964 | 14.105 | -0.75 | 0.0553 |
| bundle − (a) | 12.7730 | +0.229 | 0.17796 | 0.965 | 14.146 | -0.35 | 0.0552 |
| bundle − (b) | 12.7613 | +0.143 | 0.17819 | 1.034 | 14.140 | -2.18 | 0.0556 |
| bundle − (c) | 12.7591 | -0.101 | 0.17818 | 1.022 | 14.150 | -2.02 | 0.0558 |
| bundle − (d) | 12.7563 | +0.120 | 0.17801 | 1.028 | 14.125 | -2.37 | 0.0557 |
| bundle − (e) | 12.7537 | +0.076 | 0.17795 | 1.027 | 14.155 | -2.14 | 0.0557 |

Bias = mean(prediction − margin), home side. Calibration slope = slope of the margin on the prediction (FBS-v-FBS); 1 = calibrated spread.

### 4.2 By phase, FBS-v-FBS: baseline, then Δ MAE ± SE

| phase | n | MAE | bias | Brier | bundle (a-e) | (a) scale alone | (b) game-type alone | (c) travel alone | (d) rest alone | (e) altitude alone | bundle − (e) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| wk0-2 | 1015 | 12.771 | -1.35 | 0.1572 | +0.048 ± 0.037 | +0.063 ± 0.029 | +0.000 ± 0.000 | -0.019 ± 0.014 | +0.004 ± 0.010 | +0.014 ± 0.016 | +0.033 ± 0.035 |
| wk3-5 | 1761 | 12.628 | +0.31 | 0.1637 | -0.028 ± 0.029 | -0.030 ± 0.020 | +0.000 ± 0.000 | +0.007 ± 0.009 | -0.011 ± 0.012 | +0.012 ± 0.012 | -0.039 ± 0.026 |
| wk6-9 | 2362 | 12.804 | -0.13 | 0.1882 | -0.075 ± 0.024 | -0.040 ± 0.014 | +0.000 ± 0.000 | -0.001 ± 0.007 | -0.008 ± 0.012 | -0.014 ± 0.011 | -0.063 ± 0.022 |
| wk10+ | 2859 | 12.751 | +0.39 | 0.1771 | +0.012 ± 0.021 | -0.001 ± 0.014 | +0.000 ± 0.000 | +0.001 ± 0.006 | +0.003 ± 0.009 | -0.000 ± 0.009 | +0.011 ± 0.020 |
| ccg | 100 | 12.516 | -1.77 | 0.1719 | -0.237 ± 0.210 | +0.107 ± 0.052 | -0.226 ± 0.194 | -0.044 ± 0.025 | -0.028 ± 0.021 | +0.017 ± 0.037 | -0.269 ± 0.202 |
| bowl | 405 | 13.513 | -0.14 | 0.2417 | -0.188 ± 0.137 | -0.055 ± 0.019 | -0.189 ± 0.137 | -0.008 ± 0.018 | -0.003 ± 0.004 | -0.021 ± 0.015 | -0.181 ± 0.140 |
| cfp | 49 | 13.775 | -2.72 | 0.1907 | +0.246 ± 0.669 | +0.048 ± 0.063 | +0.188 ± 0.554 | +0.013 ± 0.053 | +0.036 ± 0.029 | +0.002 ± 0.006 | +0.252 ± 0.681 |

Bias by phase (bundle vs baseline): wk0-2 -1.35 → -1.39; wk3-5 +0.31 → +0.43; wk6-9 -0.13 → +0.14; wk10+ +0.39 → +0.57; ccg -1.77 → -0.98; bowl -0.14 → -0.35; cfp -2.72 → -1.32. Brier by phase (bundle − baseline, ×1000): wk0-2 +0.21 ± 0.50; wk3-5 +0.41 ± 0.41; wk6-9 -0.48 ± 0.40; wk10+ +0.43 ± 0.32; ccg -5.32 ± 2.11; bowl -2.19 ± 2.80; cfp +0.97 ± 8.66.

### 4.3 Bowl and title-game slices, FBS-v-FBS

| slice | n | MAE | bias | Brier | bundle (a-e) | (a) scale alone | (b) game-type alone | (c) travel alone | (d) rest alone | (e) altitude alone | bundle − (e) | bundle block mean ± SE |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| bowls (non-CFP) | 405 | 13.513 | -0.14 | 0.2417 | -0.188 ± 0.137 | -0.055 ± 0.019 | -0.189 ± 0.137 | -0.008 ± 0.018 | -0.003 ± 0.004 | -0.021 ± 0.015 | -0.181 ± 0.140 | -0.190 ± 0.157 |
| title games (ccg + CFP) | 149 | 12.930 | -2.08 | 0.1781 | -0.079 ± 0.260 | +0.088 ± 0.040 | -0.090 ± 0.223 | -0.025 ± 0.024 | -0.007 ± 0.017 | +0.012 ± 0.025 | -0.098 ± 0.261 | -0.115 ± 0.107 |
| conference title games | 100 | 12.516 | -1.77 | 0.1719 | -0.237 ± 0.210 | +0.107 ± 0.052 | -0.226 ± 0.194 | -0.044 ± 0.025 | -0.028 ± 0.021 | +0.017 ± 0.037 | -0.269 ± 0.202 | -0.219 ± 0.106 |
| CFP | 49 | 13.775 | -2.72 | 0.1907 | +0.246 ± 0.669 | +0.048 ± 0.063 | +0.188 ± 0.554 | +0.013 ± 0.053 | +0.036 ± 0.029 | +0.002 ± 0.006 | +0.252 ± 0.681 | +0.155 ± 0.199 |

Brier in the slices (bundle − baseline ×1000): bowls -2.19 ± 2.80; title -3.25 ± 3.17; ccg -5.32 ± 2.11; cfp +0.97 ± 8.66. CFP (49 games) and ccg (100) are small: read the sign only.

### 4.4 By phase, FBS-v-FCS (constants from FBS-v-FBS)

| phase | n | MAE | bias | Brier | bundle (a-e) | (a) scale alone | (b) game-type alone | (c) travel alone | (d) rest alone | (e) altitude alone | bundle − (e) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| wk0-2 | 836 | 14.654 | -0.82 | 0.0554 | -0.014 ± 0.050 | +0.023 ± 0.056 | +0.000 ± 0.000 | -0.004 ± 0.010 | +0.035 ± 0.032 | -0.027 ± 0.021 | -0.002 ± 0.048 |
| wk3-5 | 299 | 13.404 | -2.18 | 0.0663 | +0.214 ± 0.111 | +0.137 ± 0.091 | +0.000 ± 0.000 | -0.034 ± 0.019 | +0.102 ± 0.039 | -0.017 ± 0.032 | +0.224 ± 0.112 |
| wk6-9 | 33 | 12.114 | +3.02 | 0.0338 | -0.443 ± 0.374 | -0.275 ± 0.260 | +0.000 ± 0.000 | +0.017 ± 0.061 | -0.104 ± 0.177 | -0.041 ± 0.086 | -0.407 ± 0.393 |
| wk10+ | 84 | 12.329 | +0.99 | 0.0275 | -0.336 ± 0.296 | -0.240 ± 0.223 | +0.000 ± 0.000 | -0.021 ± 0.026 | -0.070 ± 0.094 | -0.065 ± 0.050 | -0.289 ± 0.293 |

### 4.5 By season, FBS-v-FBS: baseline, then Δ MAE ± SE

| season | n | MAE | bias | Brier | bundle (a-e) | (a) scale alone | (b) game-type alone | (c) travel alone | (d) rest alone | (e) altitude alone | bundle − (e) | bundle Δ Brier ×1000 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2014 | 760 | 12.740 | +1.32 | 0.1722 | -0.070 ± 0.047 | -0.061 ± 0.021 | +0.006 ± 0.021 | +0.020 ± 0.017 | -0.010 ± 0.022 | +0.006 ± 0.019 | -0.058 ± 0.042 | +0.13 |
| 2015 | 765 | 12.880 | +0.17 | 0.1607 | +0.007 ± 0.047 | -0.002 ± 0.027 | +0.016 ± 0.026 | +0.003 ± 0.014 | -0.016 ± 0.014 | +0.003 ± 0.018 | +0.001 ± 0.045 | +1.48 |
| 2016 | 760 | 13.497 | -0.53 | 0.1892 | -0.141 ± 0.044 | -0.042 ± 0.026 | -0.033 ± 0.025 | -0.015 ± 0.012 | -0.018 ± 0.015 | -0.039 ± 0.011 | -0.111 ± 0.043 | -1.57 |
| 2017 | 776 | 12.737 | +0.22 | 0.1719 | +0.065 ± 0.051 | +0.021 ± 0.031 | +0.017 ± 0.025 | +0.025 ± 0.017 | -0.018 ± 0.016 | +0.039 ± 0.024 | +0.050 ± 0.050 | +0.51 |
| 2018 | 772 | 12.853 | +0.45 | 0.1699 | -0.016 ± 0.048 | +0.001 ± 0.032 | -0.022 ± 0.023 | -0.009 ± 0.011 | +0.001 ± 0.016 | +0.020 ± 0.019 | -0.032 ± 0.047 | -0.40 |
| 2019 | 774 | 12.612 | -0.89 | 0.1675 | +0.104 ± 0.056 | +0.043 ± 0.032 | +0.011 ± 0.031 | -0.002 ± 0.011 | +0.039 ± 0.024 | -0.010 ± 0.017 | +0.105 ± 0.054 | +1.28 |
| 2020 (COVID; not in fits) | 534 | 13.394 | +2.14 | 0.1860 | -0.022 ± 0.061 | -0.050 ± 0.030 | +0.034 ± 0.036 | +0.012 ± 0.012 | -0.029 ± 0.028 | -0.015 ± 0.021 | -0.012 ± 0.060 | +0.11 |
| 2021 | 770 | 13.280 | -0.72 | 0.1861 | -0.083 ± 0.045 | +0.015 ± 0.030 | -0.044 ± 0.020 | -0.024 ± 0.008 | -0.014 ± 0.015 | -0.021 ± 0.013 | -0.066 ± 0.042 | -1.19 |
| 2022 | 776 | 12.510 | +0.04 | 0.1953 | -0.034 ± 0.043 | -0.016 ± 0.024 | -0.008 ± 0.021 | -0.003 ± 0.011 | -0.006 ± 0.014 | +0.012 ± 0.021 | -0.045 ± 0.040 | -0.24 |
| 2023 | 792 | 12.728 | -0.07 | 0.1800 | -0.135 ± 0.043 | -0.034 ± 0.024 | -0.053 ± 0.027 | -0.011 ± 0.011 | -0.021 ± 0.013 | -0.022 ± 0.013 | -0.120 ± 0.041 | -1.07 |
| 2024 | 798 | 12.587 | -0.26 | 0.1866 | -0.069 ± 0.047 | -0.028 ± 0.024 | -0.021 ± 0.028 | +0.009 ± 0.015 | -0.011 ± 0.018 | -0.017 ± 0.015 | -0.058 ± 0.046 | -0.93 |
| 2025 | 808 | 12.223 | -0.19 | 0.1794 | +0.071 ± 0.054 | -0.017 ± 0.024 | +0.016 ± 0.027 | -0.010 ± 0.013 | +0.039 ± 0.023 | +0.020 ± 0.020 | +0.024 ± 0.050 | +1.54 |
| 2026 (partial) | 775 | 12.192 | +0.38 | 0.1840 | -0.048 ± 0.042 | -0.017 ± 0.025 | +0.011 ± 0.008 | -0.004 ± 0.013 | -0.020 ± 0.016 | -0.025 ± 0.020 | -0.030 ± 0.039 | -0.99 |

2026 by phase (bundle): wk0-2 n 100 -0.010 ± 0.137; wk3-5 n 171 -0.076 ± 0.094; wk6-9 n 229 -0.178 ± 0.073; wk10+ n 265 +0.017 ± 0.064; ccg n 10 +1.293 ± 0.756.

### 4.6 By season, FBS-v-FCS: baseline, then Δ MAE ± SE

| season | n | MAE | bias | Brier | bundle | (a) | (c) | (d) | (e) |
|---|---|---|---|---|---|---|---|---|---|
| 2014 | 108 | 14.63 | -1.82 | 0.0653 | -0.12 ± 0.17 | -0.05 ± 0.12 | -0.03 ± 0.03 | +0.10 ± 0.10 | -0.05 ± 0.05 |
| 2015 | 105 | 15.47 | -2.19 | 0.0667 | +0.04 ± 0.15 | +0.16 ± 0.15 | -0.06 ± 0.03 | -0.03 ± 0.08 | -0.05 ± 0.07 |
| 2016 | 113 | 14.52 | +1.96 | 0.0841 | -0.20 ± 0.16 | -0.18 ± 0.15 | +0.01 ± 0.02 | +0.06 ± 0.08 | -0.02 ± 0.03 |
| 2017 | 98 | 14.51 | +0.02 | 0.0724 | -0.19 ± 0.17 | -0.10 ± 0.18 | -0.01 ± 0.04 | -0.01 ± 0.08 | -0.05 ± 0.08 |
| 2018 | 112 | 13.81 | -2.75 | 0.0544 | +0.21 ± 0.18 | +0.25 ± 0.17 | -0.03 ± 0.03 | +0.06 ± 0.09 | -0.10 ± 0.08 |
| 2019 | 114 | 12.28 | +1.82 | 0.0304 | -0.13 ± 0.19 | -0.24 ± 0.18 | -0.00 ± 0.02 | +0.14 ± 0.10 | +0.04 ± 0.05 |
| 2020 | 36 | 11.69 | +0.40 | 0.0554 | -0.00 ± 0.32 | +0.14 ± 0.24 | -0.06 ± 0.04 | -0.03 ± 0.17 | -0.10 ± 0.10 |
| 2021 | 117 | 15.76 | -2.06 | 0.0859 | +0.23 ± 0.15 | +0.21 ± 0.15 | -0.02 ± 0.02 | -0.01 ± 0.06 | +0.03 ± 0.04 |
| 2022 | 120 | 16.02 | -1.85 | 0.0594 | -0.06 ± 0.15 | -0.04 ± 0.14 | +0.03 ± 0.02 | +0.02 ± 0.07 | -0.06 ± 0.06 |
| 2023 | 118 | 13.34 | +0.81 | 0.0327 | -0.17 ± 0.15 | -0.22 ± 0.15 | +0.04 ± 0.03 | +0.04 ± 0.06 | +0.01 ± 0.04 |
| 2024 | 121 | 13.45 | -2.21 | 0.0330 | +0.15 ± 0.13 | +0.19 ± 0.14 | -0.03 ± 0.03 | -0.04 ± 0.08 | +0.05 ± 0.04 |
| 2025 | 126 | 12.01 | -1.76 | 0.0345 | +0.26 ± 0.16 | +0.25 ± 0.15 | -0.04 ± 0.02 | +0.10 ± 0.10 | -0.10 ± 0.05 |
| 2026 | 127 | 14.45 | -3.93 | 0.0377 | +0.18 ± 0.18 | +0.19 ± 0.15 | -0.03 ± 0.02 | -0.04 ± 0.08 | -0.03 ± 0.04 |

## 5. Descriptive: the inputs and the baseline's residuals

FBS-v-FBS counted games: 686 neutral-site; bowls 405, CFP 49, ccg 100. Visitor travel to campus games: median 457 miles; (visitor − home) travel in thousands of miles has SD 0.58 (10th / 90th percentile 0.10 / 1.19). Rest difference (home − visitor, days, after clipping to 5-14): -8: 7, -7: 556, -6: 43, -5: 39, -4: 23, -3: 37, -2: 241, -1: 370, 0: 5946, 1: 354, 2: 183, 3: 44, 4: 21, 5: 30, 6: 48, 7: 602, 8: 5, 9: 2. Games with a non-zero altitude term by threshold T: T 500 m: 879 (mean |gain| 0.62 km), T 750 m: 752 (mean |gain| 0.52 km), T 1000 m: 543 (mean |gain| 0.47 km), T 1250 m: 450 (mean |gain| 0.34 km), T 1500 m: 268 (mean |gain| 0.28 km), T 1750 m: 107 (mean |gain| 0.36 km).

Baseline residual (margin − prediction; positive = the home side did better than predicted), FBS-v-FBS counted:

| feature | band | n | mean residual ± SE |
|---|---|---|---|
| visitor − home travel (1,000 mi) | <-0.5 | 105 | -1.84 ± 1.68 |
| visitor − home travel (1,000 mi) | -0.5..0.5 | 4702 | -0.15 ± 0.24 |
| visitor − home travel (1,000 mi) | 0.5..1.5 | 3188 | +0.30 ± 0.29 |
| visitor − home travel (1,000 mi) | >1.5 | 556 | +0.61 ± 0.66 |
| home − visitor rest (days) | <=-3 | 705 | -0.62 ± 0.61 |
| home − visitor rest (days) | -2..-1 | 611 | +1.18 ± 0.68 |
| home − visitor rest (days) | 0 | 5946 | -0.19 ± 0.21 |
| home − visitor rest (days) | 1..2 | 537 | +0.08 ± 0.65 |
| home − visitor rest (days) | >=3 | 752 | +1.62 ± 0.58 |
| height gain above max(campus, 1,000 m) | visitor gain > 0.5 km | 204 | +1.79 ± 1.13 |
| height gain above max(campus, 1,000 m) | visitor gain 0-0.5 km | 327 | +0.59 ± 0.85 |
| height gain above max(campus, 1,000 m) | none | 8008 | -0.02 ± 0.18 |
| height gain above max(campus, 1,000 m) | home gain > 0 | 12 | -3.35 ± 5.16 |

## 6. Caveats

- **(a) is post-hoc** (motivated by CR-3b's calibration slope), and the bundle's 8 constants are fit by coordinate descent on grids; the descent can stop at a local optimum (every fit converged in ≤ 4 sweeps).
- **Multiplier and slice samples are small**: 405 bowls, 100 conference title games, 49 CFP games over 11 seasons; m_cfp moves between 1.1 and 1.7 across folds.
- **Campus = current home venue**, so a team that moved stadium (same city in every case checked) is placed at its current one; altitude uses the game venue's own elevation, so venue moves are handled there.
- **FBS-v-FCS rest** is mostly unknown on the FCS side (7 days assumed), and the constants were fit on FBS-v-FBS only.
- **Paired game SE** treats games as independent; the season-block view is shown beside it.
- Prediction-level adjustments only: ratings, priors and the HFA fit are unchanged. Nothing in `L1_V0`, `cfb_rate_l1`, the stored ratings or the site changed.
