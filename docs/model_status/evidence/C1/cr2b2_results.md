# C1 CR-2b-2: does roster information improve the MC preseason prior?

Pre-registration: `docs/model_status/prereg/C1_CR2b2_roster.md` (commit `8f6d4e5`, before any result). Harness `evidence/C1/cr2b2/cr2b2_run.py` (runs the CR-2a harness unchanged, then fits the variants; read-only DB, CFBD cache only: **0 CFBD requests**); this file from `cr2b2_render.py`. Baseline = MC (CR-2a), reproduced to 2.6e-6; each variant at a = 1, other coefficients 0, reproduces MC. Features: CR-2b-1 `roster_features.csv`. Rule sample: FBS-v-FBS, as-of every game, 2017-2019 + 2021-2025 (8 seasons); D / D-s on 2021-2025 only (transfers). ± = paired game SE.

## Verdict

- **A, A-s, B, B-s, C, C-s: none passes.** Returning shares and the returning QB add nothing measurable on top of MC (A–B-s: −0.007 to −0.012 ± 0.010-0.012; weeks 0-2 slightly worse). Adding talent + recruiting (C-s) gives **-0.050 ± 0.025** pooled (1.99 SE: short of > 2 SE), weeks 0-2 -0.212 ± 0.128; 2026 -0.086 ± 0.075.
- **D-s passes on 2021-2025** (-0.079 ± 0.038, 2.09 SE; interior; 2026 -0.115 ± 0.075); D just misses (-0.069 ± 0.035). By the pre-registered rule the **candidate is D-s** (passes and beats MC on 2021-2025 by > 1 SE).
- **But the transfers do not carry it.** On the same 2021-2025 games, D-s − C-s = **-0.009 ± 0.021** and D − C = -0.007 ± 0.018; C-s alone, fit on 2017-2025, is -0.069 ± 0.032 vs MC on 2021-2025. The leave-one-out refits put the gain on **recruiting** (the 4-class mean), then the returning offense share; transfer terms are each ≤ 0.006 of in-sample MAE. What passes is 'talent/recruiting in the portal era', measured on 5 seasons.
- Without 2021 (stale rosters; excluded from fit and test): C-s -0.053 ± 0.028 (still short), D-s -0.111 ± 0.045 and D -0.111 ± 0.044 (both pass). The D pass does not rest on 2021.
- **Era check: the effects are not stable.** Talent and recruiting swap roles between 2017-2019 and 2021-2025 (talent +6.3 → −1.6, recruiting −2.3 → +6.5 points per SD, z = 2.6 / −2.7; within a season talent and the recruiting mean correlate 0.91-0.97, so their split is not identified), and the scale intercept a falls 1.31 → 0.64. A 2017-2019 fit applied to 2021-2025 is **worse than MC** there (12.715 vs 12.681). In the portal era the scale coefficients shift too (D-s, 2021-2023 vs 2024-2025: returning offense 0.96 → −0.02).
- Share of the CR-2a oracle gap closed (2017-2025): MC 10.5%, C-s 15.5% (+5.0 over MC). 2021-2025: MC 9.3%, C-s 16.6%, D-s 17.6% (+8.3).

## Rule by variant

| variant | window | Δ MAE vs MC | block (seasons better) | wk0-2 | phases worse >1 SE | interior | 2026 | result | without 2021 | result |
|---|---|---|---|---|---|---|---|---|---|---|
| A | 2017-25 | -0.012 ± 0.010 | -0.012 ± 0.007 (5/8) | +0.035 ± 0.026 | wk0-2 | yes | +0.036 ± 0.031 | fail | -0.012 ± 0.010 | fail |
| A-s | 2017-25 | -0.010 ± 0.012 | -0.010 ± 0.014 (6/8) | +0.018 ± 0.043 | none | yes | +0.045 ± 0.033 | fail | -0.009 ± 0.011 | fail |
| B | 2017-25 | -0.007 ± 0.010 | -0.007 ± 0.007 (4/8) | +0.058 ± 0.027 | wk0-2 | yes | +0.042 ± 0.030 | fail | -0.007 ± 0.010 | fail |
| B-s | 2017-25 | -0.007 ± 0.012 | -0.007 ± 0.013 (6/8) | +0.039 ± 0.044 | none | yes | +0.032 ± 0.034 | fail | -0.007 ± 0.011 | fail |
| C | 2017-25 | -0.046 ± 0.024 | -0.045 ± 0.027 (5/8) | -0.194 ± 0.124 | none | yes | -0.083 ± 0.071 | fail | -0.054 ± 0.028 | fail |
| C-s | 2017-25 | -0.050 ± 0.025 | -0.050 ± 0.024 (5/8) | -0.212 ± 0.128 | none | yes | -0.086 ± 0.075 | fail | -0.053 ± 0.028 | fail |
| D | 2021-25 | -0.069 ± 0.035 | -0.069 ± 0.043 (3/5) | -0.220 ± 0.180 | none | yes | -0.107 ± 0.071 | fail | -0.111 ± 0.044 | PASS |
| D-s | 2021-25 | -0.079 ± 0.038 | -0.079 ± 0.040 (4/5) | -0.127 ± 0.191 | none | yes | -0.115 ± 0.075 | **PASS** | -0.111 ± 0.045 | PASS |

D vs the A–C reference (MC, no A–C variant passed) on 2021-2025: D -0.069 ± 0.035, D-s -0.079 ± 0.038. Same games, transfers' own increment: D-s − C-s -0.009 ± 0.021, D − C -0.007 ± 0.018; 2026: D-s − C-s -0.029 ± 0.041.

## Fitted coefficients

Scale terms multiply the MC deviation D_t = μ_MC − mean (a = intercept); level terms (`d:`) are points per within-season SD. k = fade. Full-sample fit (2017-2025; D: 2021-2025); every fold and widening in `cr2b2_report.json`. No grid widened, no bound hit.

**A** (k 3; fold k: [3])

|  | a | b:ret_all |
|---|---|---|
| full sample | +0.871 | +0.248 |
| fold min | +0.794 | +0.111 |
| fold max | +0.963 | +0.367 |

**A-s** (k 3; fold k: [3])

|  | a | b:ret_off | b:ret_def |
|---|---|---|---|
| full sample | +1.053 | +0.291 | -0.327 |
| fold min | +0.944 | +0.218 | -0.549 |
| fold max | +1.125 | +0.432 | -0.087 |

**B** (k 3; fold k: [3])

|  | a | b:ret_all | b:qb |
|---|---|---|---|
| full sample | +0.924 | +0.113 | +0.039 |
| fold min | +0.811 | -0.074 | -0.063 |
| fold max | +1.015 | +0.342 | +0.094 |

**B-s** (k 3; fold k: [3])

|  | a | b:ret_off | b:ret_def | b:qb |
|---|---|---|---|---|
| full sample | +1.007 | +0.453 | -0.323 | -0.092 |
| fold min | +0.914 | +0.237 | -0.555 | -0.187 |
| fold max | +1.100 | +0.616 | -0.184 | -0.010 |

**C** (k 3; fold k: [3, 4])

|  | a | b:ret_all | b:qb | d:tal | d:rec |
|---|---|---|---|---|---|
| full sample | +0.739 | -0.141 | +0.105 | -0.383 | +4.633 |
| fold min | +0.572 | -0.410 | +0.035 | -1.043 | +2.410 |
| fold max | +0.837 | +0.134 | +0.184 | +2.383 | +5.419 |

**C-s** (k 3; fold k: [3, 4])

|  | a | b:ret_off | b:ret_def | b:qb | d:tal | d:rec |
|---|---|---|---|---|---|---|
| full sample | +0.744 | +0.467 | -0.434 | -0.064 | -0.463 | +4.837 |
| fold min | +0.632 | +0.151 | -0.468 | -0.105 | -1.139 | +2.770 |
| fold max | +0.817 | +0.513 | -0.236 | +0.053 | +2.129 | +5.652 |

**D** (k 4; fold k: [3, 4])

|  | a | b:ret_all | b:qb | b:tin_all | b:tout_all | d:tal | d:rec |
|---|---|---|---|---|---|---|---|
| full sample | +0.390 | +0.302 | +0.057 | -0.314 | +0.663 | -1.145 | +5.789 |
| fold min | +0.137 | -0.227 | +0.007 | -0.410 | +0.402 | -1.528 | +4.739 |
| fold max | +0.634 | +0.756 | +0.163 | -0.240 | +0.773 | +0.171 | +6.653 |

**D-s** (k 4; fold k: [4])

|  | a | b:ret_off | b:ret_def | b:qb | b:tin_off | b:tin_def | b:tout_off | b:tout_def | d:tal | d:rec |
|---|---|---|---|---|---|---|---|---|---|---|
| full sample | +0.509 | +0.629 | -0.358 | -0.109 | -0.156 | -0.252 | +0.410 | +0.209 | -1.225 | +5.958 |
| fold min | +0.209 | +0.066 | -0.558 | -0.198 | -0.181 | -0.323 | +0.340 | -0.172 | -1.854 | +5.590 |
| fold max | +0.709 | +0.868 | -0.010 | +0.131 | +0.034 | -0.134 | +0.521 | +0.227 | -0.546 | +6.989 |

## Which features carry the gain

Leave-one-feature-out refits at the full-sample k (in-sample, labelled): increase in training MAE when the feature is dropped.

**C-s** (in-sample MAE 12.630; MC on the same games 12.723)

| dropped | ret_off | ret_def | qb | tal | rec |
|---|---|---|---|---|---|
| Δ MAE | +0.0044 | +0.0057 | +0.0004 | +0.0001 | +0.0203 |

**D-s** (in-sample MAE 12.554; MC on the same games 12.687)

| dropped | ret_off | ret_def | qb | tal | rec | tin_off | tin_def | tout_off | tout_def |
|---|---|---|---|---|---|---|---|---|---|
| Δ MAE | +0.0114 | +0.0052 | +0.0018 | +0.0041 | +0.0516 | +0.0012 | +0.0037 | +0.0061 | +0.0005 |

Ladder (held-out, vs MC, 2017-2025): A -0.012 ± 0.010 → B -0.007 ± 0.010 → C -0.046 ± 0.024; split forms: A-s -0.010 ± 0.012, B-s -0.007 ± 0.012, C-s -0.050 ± 0.025. Talent/recruiting is the step that moves; splitting offense/defense adds ≤ 0.005. The returning-defense coefficient is negative in every full-sample split fit (full sample −0.43 ± 0.19 bootstrap): with offense in the model, more returning defensive production shrinks the prior slightly. Not interpreted further here.

## Era check (step 2)

**C-s** at k 3; θ ± game-bootstrap SE (200 resamples); z = (first − second) / combined SE.

| era | n | in-sample MAE | a | b:ret_off | b:ret_def | b:qb | d:tal | d:rec |
|---|---|---|---|---|---|---|---|---|
| 2017-2019 | 2322 | 12.656 | +1.31 ± 0.33 | -0.11 ± 0.42 | -0.85 ± 0.39 | +0.10 ± 0.16 | +6.32 ± 2.54 | -2.34 ± 2.94 |
| 2021-2025 | 3944 | 12.579 | +0.64 ± 0.18 | +0.52 ± 0.32 | -0.38 ± 0.29 | -0.10 ± 0.16 | -1.61 ± 1.60 | +6.51 ± 1.48 |
| 2017-2025 | 6266 | 12.630 | +0.74 ± 0.14 | +0.47 ± 0.22 | -0.43 ± 0.19 | -0.06 ± 0.10 | -0.46 ± 1.28 | +4.84 ± 1.28 |
| z (first two) |  |  | +1.79 | -1.19 | -0.98 | +0.87 | +2.64 | -2.69 |

Cross-era MAE (in-sample where a fit is applied to its own era; 'MC' = θ = (1, 0, …) at this k): 2017-2019->2021-2025 12.715; 2021-2025->2021-2025 12.579; MC on 2021-2025 12.681; 2021-2025->2017-2019 12.732; 2017-2019->2017-2019 12.656; MC on 2017-2019 12.755.

**D-s** at k 4; θ ± game-bootstrap SE (200 resamples); z = (first − second) / combined SE.

| era | n | in-sample MAE | a | b:ret_off | b:ret_def | b:qb | b:tin_off | b:tin_def | b:tout_off | b:tout_def | d:tal | d:rec |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2021-2023 | 2338 | 12.717 | +0.25 ± 0.39 | +0.96 ± 0.47 | -0.11 ± 0.35 | -0.20 ± 0.19 | -0.13 ± 0.25 | -0.35 ± 0.28 | +0.37 ± 0.50 | -0.07 ± 0.75 | +0.58 ± 2.12 | +4.28 ± 2.07 |
| 2024-2025 | 1606 | 12.273 | +0.92 ± 0.46 | -0.02 ± 0.63 | -0.58 ± 0.60 | +0.07 ± 0.24 | -0.33 ± 0.32 | +0.18 ± 0.40 | +0.41 ± 0.32 | -0.01 ± 0.90 | -3.08 ± 1.85 | +6.89 ± 1.76 |
| z (first two) |  |  | -1.11 | +1.25 | +0.67 | -0.87 | +0.51 | -1.10 | -0.07 | -0.05 | +1.30 | -0.96 |

Cross-era MAE (in-sample where a fit is applied to its own era; 'MC' = θ = (1, 0, …) at this k): 2021-2023->2024-2025 12.380; 2024-2025->2024-2025 12.273; MC on 2024-2025 12.403; 2024-2025->2021-2023 12.795; 2021-2023->2021-2023 12.717; MC on 2021-2023 12.879.

Feature means by season (FBS teams, after mean fill):

| feature | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|---|---|---|---|
| ret_off | 0.614 | 0.617 | 0.608 | 0.622 | 0.699 | 0.567 | 0.552 | 0.476 | 0.393 | 0.391 |
| ret_def | 0.602 | 0.601 | 0.599 | 0.639 | 0.765 | 0.587 | 0.546 | 0.516 | 0.408 | 0.396 |
| ret_all | 0.608 | 0.609 | 0.603 | 0.630 | 0.732 | 0.577 | 0.549 | 0.496 | 0.401 | 0.393 |
| qb | 0.633 | 0.585 | 0.608 | 0.586 | 0.630 | 0.562 | 0.526 | 0.373 | 0.430 | 0.380 |
| tin_all | – | – | – | – | 0.101 | 0.109 | 0.152 | 0.197 | 0.227 | 0.242 |
| tout_all | – | – | – | – | 0.104 | 0.131 | 0.151 | 0.213 | 0.244 | 0.260 |
| talent (raw) | 525 | 546 | 565 | 548 | 567 | 570 | 589 | 638 | 652 | 672 |
| recruiting (raw) | 0.8267 | 0.8310 | 0.8339 | 0.8384 | 0.8431 | 0.8468 | 0.8502 | 0.8532 | 0.8554 | 0.8586 |

Returning shares drop to about 0.4 from 2024 while the fitted scale coefficients move: a single pooled fit spans two regimes.

## MAE, bias, Brier (FBS-v-FBS)

| 2017-2025 | n | MAE | bias | Brier | wk0-2 MAE | wk0-2 bias | wk0-2 Brier |
|---|---|---|---|---|---|---|---|
| base | 6266 | 12.829 | -0.66 | 0.1806 | 13.794 | -3.33 | 0.1654 |
| oracle | 6266 | 11.815 | -0.29 | 0.1656 | 10.726 | -1.58 | 0.1303 |
| MC | 6266 | 12.723 | -0.36 | 0.1798 | 13.092 | -2.05 | 0.1612 |
| A | 6266 | 12.711 | -0.35 | 0.1795 | 13.127 | -1.99 | 0.1615 |
| A-s | 6266 | 12.713 | -0.32 | 0.1794 | 13.111 | -1.87 | 0.1610 |
| B | 6266 | 12.716 | -0.35 | 0.1795 | 13.151 | -2.00 | 0.1614 |
| B-s | 6266 | 12.716 | -0.33 | 0.1795 | 13.131 | -1.88 | 0.1616 |
| C | 6266 | 12.677 | -0.16 | 0.1793 | 12.898 | -1.10 | 0.1586 |
| C-s | 6266 | 12.672 | -0.14 | 0.1793 | 12.880 | -1.02 | 0.1589 |
| line | 6266 | 12.187 | -0.07 | – | 12.080 | -0.32 | – |

| 2021-2025 | n | MAE | bias | Brier | wk0-2 MAE | wk0-2 bias | wk0-2 Brier |
|---|---|---|---|---|---|---|---|
| base | 3944 | 12.776 | -0.72 | 0.1856 | 13.713 | -3.66 | 0.1693 |
| oracle | 3944 | 11.822 | -0.38 | 0.1705 | 10.664 | -2.24 | 0.1302 |
| MC | 3944 | 12.687 | -0.43 | 0.1853 | 13.145 | -2.33 | 0.1668 |
| C | 3944 | 12.625 | -0.22 | 0.1850 | 12.931 | -1.40 | 0.1637 |
| C-s | 3944 | 12.618 | -0.21 | 0.1849 | 12.938 | -1.37 | 0.1638 |
| D | 3944 | 12.618 | -0.27 | 0.1851 | 12.925 | -1.59 | 0.1631 |
| D-s | 3944 | 12.608 | -0.27 | 0.1851 | 13.018 | -1.66 | 0.1648 |
| line | 3944 | 12.109 | -0.06 | – | 11.857 | -0.23 | – |

Bias by week, weeks 0-5 (predicted − actual; 2017-2025, D / D-s on 2021-2025):

| predictor | wk 1 | wk 2 | wk 3 | wk 4 | wk 5 |
|---|---|---|---|---|---|
| base | -4.56 | -2.12 | -1.31 | -0.07 | -0.29 |
| oracle | -1.97 | -1.19 | -0.45 | +0.53 | +0.22 |
| MC | -2.97 | -1.13 | -0.55 | +0.40 | -0.27 |
| A | -2.93 | -1.06 | -0.53 | +0.46 | -0.20 |
| A-s | -2.86 | -0.89 | -0.49 | +0.47 | -0.19 |
| B | -2.95 | -1.06 | -0.55 | +0.45 | -0.20 |
| B-s | -2.89 | -0.88 | -0.47 | +0.47 | -0.21 |
| C | -1.81 | -0.40 | -0.15 | +0.77 | -0.20 |
| C-s | -1.77 | -0.27 | -0.06 | +0.79 | -0.20 |
| D | -2.38 | -0.78 | -0.24 | -0.17 | -0.06 |
| D-s | -2.48 | -0.82 | -0.24 | -0.09 | -0.16 |
| MC (2021-25) | -3.23 | -1.41 | -0.90 | -0.25 | -0.12 |

**Phase, Δ MAE vs MC**

| variant | wk0-2 | wk3-5 | wk6-9 | wk10+ | ccg | bowl | cfp |
|---|---|---|---|---|---|---|---|
| A | +0.035 ± 0.026 | -0.015 ± 0.026 | -0.008 ± 0.019 | -0.025 ± 0.014 | -0.021 ± 0.054 | -0.030 ± 0.027 | -0.051 ± 0.093 |
| A-s | +0.018 ± 0.043 | -0.011 ± 0.031 | +0.000 ± 0.022 | -0.027 ± 0.015 | -0.040 ± 0.064 | -0.020 ± 0.030 | +0.029 ± 0.109 |
| B | +0.058 ± 0.027 | -0.015 ± 0.026 | -0.006 ± 0.020 | -0.021 ± 0.014 | -0.031 ± 0.055 | -0.034 ± 0.027 | -0.006 ± 0.097 |
| B-s | +0.039 ± 0.044 | -0.014 ± 0.032 | +0.003 ± 0.022 | -0.026 ± 0.015 | -0.039 ± 0.066 | -0.015 ± 0.030 | +0.001 ± 0.107 |
| C | -0.194 ± 0.124 | -0.051 ± 0.065 | -0.015 ± 0.038 | -0.025 ± 0.025 | -0.064 ± 0.102 | +0.038 ± 0.073 | -0.088 ± 0.164 |
| C-s | -0.212 ± 0.128 | -0.057 ± 0.068 | -0.014 ± 0.039 | -0.032 ± 0.026 | -0.074 ± 0.110 | +0.059 ± 0.075 | -0.078 ± 0.185 |
| D (21-25) | -0.220 ± 0.180 | -0.160 ± 0.091 | -0.030 ± 0.054 | -0.014 ± 0.036 | +0.004 ± 0.149 | +0.087 ± 0.106 | -0.097 ± 0.276 |
| D-s (21-25) | -0.127 ± 0.191 | -0.197 ± 0.099 | -0.048 ± 0.060 | -0.041 ± 0.039 | +0.010 ± 0.166 | +0.084 ± 0.111 | +0.026 ± 0.287 |

**Phase MAE / Brier (2017-2025)**

| predictor | wk0-2 MAE | wk3-5 MAE | wk6-9 MAE | wk10+ MAE | ccg MAE | bowl MAE | cfp MAE |
|---|---|---|---|---|---|---|---|
| MC | 13.092 | 12.717 | 12.754 | 12.440 | 12.488 | 13.738 | 12.411 |
| C | 12.898 | 12.667 | 12.739 | 12.415 | 12.423 | 13.777 | 12.323 |
| C-s | 12.880 | 12.660 | 12.739 | 12.408 | 12.413 | 13.797 | 12.333 |

| predictor | wk0-2 Brier | wk3-5 Brier | wk6-9 Brier | wk10+ Brier | ccg Brier | bowl Brier | cfp Brier |
|---|---|---|---|---|---|---|---|
| MC | 0.1612 | 0.1668 | 0.1915 | 0.1751 | 0.1899 | 0.2470 | 0.1728 |
| C | 0.1586 | 0.1659 | 0.1911 | 0.1752 | 0.1889 | 0.2499 | 0.1699 |
| C-s | 0.1589 | 0.1656 | 0.1910 | 0.1753 | 0.1891 | 0.2501 | 0.1703 |

**By season** (Δ MAE vs MC; 2020 and 2026 apart)

| season | n | MC MAE | MC bias | MC Brier | A-s | B-s | C-s | D | D-s |
|---|---|---|---|---|---|---|---|---|---|
| 2017 | 776 | 12.772 | +0.04 | 0.1723 | -0.064 ± 0.036 | -0.065 ± 0.036 | -0.112 ± 0.068 | – | – |
| 2018 | 772 | 12.921 | +0.26 | 0.1707 | +0.028 ± 0.028 | +0.031 ± 0.032 | +0.050 ± 0.067 | – | – |
| 2019 | 774 | 12.657 | -1.07 | 0.1678 | -0.054 ± 0.032 | -0.030 ± 0.033 | +0.008 ± 0.074 | – | – |
| 2020 | 534 | 13.330 | +2.07 | 0.1863 | +0.034 ± 0.047 | +0.022 ± 0.047 | +0.052 ± 0.092 | – | – |
| 2021 | 770 | 13.297 | -0.90 | 0.1854 | -0.017 ± 0.034 | -0.018 ± 0.034 | -0.018 ± 0.080 | +0.043 ± 0.089 | +0.034 ± 0.097 |
| 2022 | 776 | 12.560 | -0.13 | 0.1959 | -0.009 ± 0.034 | -0.011 ± 0.033 | -0.107 ± 0.074 | -0.117 ± 0.076 | -0.131 ± 0.078 |
| 2023 | 792 | 12.796 | -0.26 | 0.1797 | +0.058 ± 0.028 | +0.060 ± 0.030 | -0.115 ± 0.059 | -0.184 ± 0.066 | -0.190 ± 0.082 |
| 2024 | 798 | 12.591 | -0.45 | 0.1867 | -0.017 ± 0.036 | -0.012 ± 0.035 | -0.114 ± 0.073 | -0.107 ± 0.075 | -0.095 ± 0.079 |
| 2025 | 808 | 12.216 | -0.40 | 0.1792 | -0.009 ± 0.032 | -0.013 ± 0.032 | +0.007 ± 0.074 | +0.021 ± 0.085 | -0.011 ± 0.085 |
| 2026 | 775 | 12.247 | +0.18 | 0.1849 | +0.045 ± 0.033 | +0.032 ± 0.034 | -0.086 ± 0.075 | -0.107 ± 0.071 | -0.115 ± 0.075 |

## 2026 confirmation and FBS-v-FCS

775 FBS-v-FBS games, last 2026-12-12. Constants from all rule-sample seasons (D: 2021-2025).

| predictor | FBS-v-FBS MAE | bias | Brier | Δ vs MC | FBS-v-FCS MAE |
|---|---|---|---|---|---|
| base | 12.416 | -0.15 | 0.1872 |  | 14.149 |
| oracle | 11.416 | +0.09 | 0.1746 |  | 13.772 |
| MC | 12.247 | +0.18 | 0.1849 |  | 14.322 |
| A | 12.283 | +0.15 | 0.1857 | +0.036 ± 0.031 | 14.221 |
| A-s | 12.292 | +0.25 | 0.1853 | +0.045 ± 0.033 | 14.306 |
| B | 12.289 | +0.17 | 0.1857 | +0.042 ± 0.030 | 14.232 |
| B-s | 12.279 | +0.22 | 0.1852 | +0.032 ± 0.034 | 14.314 |
| C | 12.164 | +0.36 | 0.1851 | -0.083 ± 0.071 | 14.224 |
| C-s | 12.161 | +0.38 | 0.1846 | -0.086 ± 0.075 | 14.252 |
| D | 12.140 | +0.28 | 0.1845 | -0.107 ± 0.071 | 14.179 |
| D-s | 12.132 | +0.30 | 0.1838 | -0.115 ± 0.075 | 14.248 |
| line | 11.603 | -0.43 | – |  | 12.400 |

FBS-v-FCS held-out Δ vs MC (not in the rule): A +0.038 ± 0.017; A-s +0.044 ± 0.025; B +0.033 ± 0.017; B-s +0.053 ± 0.026; C -0.092 ± 0.077; C-s -0.062 ± 0.080; D -0.088 ± 0.109; D-s -0.082 ± 0.117.

## Checks and data

- MC reproduced from CR-2a's constants: max 2.6e-06 (CR-2a stored float32). θ = (1, 0, …) reproduces MC: max 2.6e-06. CFBD requests: 0.
- Missing features filled with the season FBS mean (teams up from FCS; 2025 talent for Air Force and Navy): 2017: 2 ret, 0 talent; 2021: 3 ret, 0 talent; 2022: 1 ret, 0 talent; 2025: 1 ret, 2 talent; 2026: 1 ret, 0 talent. Every FBS team is in the CSV.
- Fitting: least absolute deviations (HiGHS LP) of the as-of predictions, affine in θ; k from CR-2a's grid. Bounds a ∈ [−2, 4], scale slopes ∈ [−4, 4], levels ∈ [−20, 20]; none hit.

## Not decided here

Nothing in `L1_V0`, `cfb_rate_l1` or the site changed. The rule names D-s; the evidence says its gain is recruiting/talent in 2021-2025, not transfers, and the coefficients are not stable across eras. A ruling is needed.
