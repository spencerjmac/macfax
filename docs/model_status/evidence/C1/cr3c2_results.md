# CR-3c-2: FCS level held + FCS team priors (post-hoc variant), with a 2026 confirmation

Branch `audit/cfb-rating-cr3c2` (main `10be0ff`, CR-3a and CR-3c merged). Pre-registration: `prereg/C1_CR3c2_fcs_held.md` (committed before any result here). Read-only DB, CFBD cache only (0 network requests), committed v0 constants unchanged, no constant tuned in this task, no benchmark table loaded. Run: `evidence/C1/cr3c2/cr3c2_run.py`; outputs `cr3c2_report.json`, `cr3c2_preds.npz`. Baseline = v0 + HFA prior (a). Cells are MAE / bias (pred - actual home margin) / Brier unless stated; paired SE = game SE; negative difference = first-named better. Pooled = 11 counted seasons 2014-2019, 2021-2025; 2020 apart.

**Status of the evidence.** This variant was derived from CR-3c's result after seeing it, so the 2014-2025 numbers are **post-hoc, not independent**. The independent test is the 2026 confirmation (§7).

## Summary

- **Equivalence:** (b-held) reproduces CR-3c's (b) at k = 102,400 (max |diff| 0.0058 points, mean 0.00027); v0 and the baseline reproduce CR-1 and CR-3c (2e-06, 2e-06).
- **2014-2025 bar (post-hoc): PASS.** FBS-v-FCS MAE 13.95 vs baseline 15.48 (-1.532 ± 0.208, -7.4 SE; better in 11 of 11 seasons); FBS-v-FBS 12.957 vs 12.979 (-0.022 ± 0.006, -3.4 SE: not worse); FBS-v-FBS phases worse by > 1 SE: none.
- **2026 confirmation: NOT CONFIRMED by the registered rule, by a margin of 0.0005 points.** FBS-v-FCS: 14.15 vs baseline 16.19 (-2.041 ± 0.778, -2.6 SE, n = 127): better. FBS-v-FBS: 12.416 vs 12.416 (+0.0005 ± 0.0241, n = 775): a point difference of +0.0005 points, 0.02 SE, i.e. no difference. The registered rule is a strict sign check ('a difference > 0 on either class is not confirmed, whatever its size'), so the result is recorded as not confirmed. I have not changed the rule; the size is stated so the reader can weigh it.
- **CR-3a HFA prior (a) vs v0 on 2026 alone: CONFIRMED by its rule.** FBS-v-FBS -0.236 ± 0.088 (-2.7 SE), weeks 0-2 -0.924 ± 0.516 (-1.8 SE). On FBS-v-FCS the prior is worse in 2026: +0.207 ± 0.106 (2014-2025: -0.074 ± 0.047).
- **2026 FCS level:** the free level at the end of 2026 so far is -34.2 against the held prior -29.6, so (b-held) under-predicts FBS margins in 2026 (FBS-v-FCS bias -3.61; baseline +0.29, line -3.11) yet still has the lower MAE. The 'level moves about 2 points a year' caveat of CR-3c is a 4.7-point move here.
- **2026 data are partial:** 902 completed games (775 FBS-v-FBS, 127 FBS-v-FCS) from 2026-08-29 through 2026-12-12: regular season and 10 conference title games; no bowls or playoff. 902 games have a cached closing line.

## 1. The variant

(b-held) = CR-3c's (b) with the level held all season: shared FCS level = last season's final free level (relative to that solve's FBS mean), no in-season fit; each FCS team's deviation penalised toward kappa (0.7) times its last-season deviation, `lam_fcs` 2; HFA = last season's final free HFA (the baseline's); no new constants. It is the `fcs_mode='last', fcs_k=inf, fcs_team=True` setting of `cfb.l1.run_chain` (no code change in `l1.py` for this task; the only code change is `load_games(..., seasons=...)`, default unchanged, so the 2026 games can be read).

FCS-opponent prior coverage (games against an FCS team whose team was also FCS and in the data last season): 2014: 100/108; 2015: 94/105; 2019: 103/114; 2021: 14/117; 2025: 121/126; 2026: 111/127. 2021 has almost no team priors (14 of 117 games): 2020's season was short (36 FBS-v-FCS games), so few FCS teams carry a deviation into 2021, while its level prior is 2020's.

## 2. Bar on 2014-2025 (post-hoc)

| clause | result | met |
|---|---|---|
| FBS-v-FCS MAE better than baseline by > 2 paired SE | -1.532 ± 0.208 (-7.4 SE); season-block -1.529 ± 0.191, better in 11/11 | yes |
| FBS-v-FBS pooled not worse by > 1 SE | -0.022 ± 0.006 (-3.4 SE); season-block -0.022 ± 0.005, better in 11/11 | yes |
| no FBS-v-FBS phase worse by > 1 SE (n >= 30) | wk0-2 -0.018 ± 0.024, wk3-5 -0.032 ± 0.019, wk6-9 -0.035 ± 0.012, wk10+ -0.009 ± 0.007, ccg -0.025 ± 0.024, bowl -0.008 ± 0.017, cfp +0.026 ± 0.038 | yes |

Without 2014 (prior from 2013): FBS-v-FCS -1.544 ± 0.224, FBS-v-FBS -0.023 ± 0.007. 2020 (apart): FBS-v-FCS -1.796 ± 0.800, FBS-v-FBS +0.012 ± 0.012.

## 3. FBS-v-FCS, 2014-2025 pooled: MAE / bias / Brier

| phase | n | v0 (free HFA) | baseline (v0 + HFA prior a) | (b-held) | closing line |
|---|---|---|---|---|---|
| all | 1252 | 15.56 / -2.77 / 0.0701 | 15.48 / -2.85 / 0.0697 | 13.95 / -0.67 / 0.0538 | 12.47 / -0.30 |
| wk0-2 | 836 | 16.51 / -3.92 / 0.0765 | 16.42 / -4.07 / 0.0759 | 14.52 / -0.55 / 0.0535 | 12.97 / -0.11 |
| wk3-5 | 299 | 14.13 / -1.07 / 0.0678 | 14.07 / -1.00 / 0.0678 | 13.11 / -1.57 / 0.0651 | 11.88 / -1.12 |
| wk6-9 | 33 | 11.85 / +3.60 / 0.0388 | 11.82 / +3.63 / 0.0389 | 11.67 / +3.62 / 0.0329 | 10.22 / +3.53 |
| wk10+ | 84 | 12.60 / +0.16 / 0.0273 | 12.59 / +0.23 / 0.0273 | 12.13 / -0.35 / 0.0246 | 10.73 / -0.66 |

| cut | (b-held) minus baseline |
|---|---|
| pooled | -1.532 ± 0.208 (-7.4) |
| wk0-2 (n 836) | -1.898 ± 0.294 (-6.5) |
| wk3-5 (n 299) | -0.967 ± 0.258 (-3.7) |
| wk6-9 (n 33) | -0.147 ± 0.497 (-0.3) |
| wk10+ (n 84) | -0.453 ± 0.396 (-1.1) |

By season (MAE / bias); 2026 is the confirmation season (§7):

| season | n | v0 (free HFA) | baseline (v0 + HFA prior a) | (b-held) | closing line | (b-held) minus base |
|---|---|---|---|---|---|---|
| 2014 (flag) | 108 | 16.08 / -2.62 | 16.01 / -2.24 | 14.61 / -1.43 | 13.61 / -2.66 | -1.41 ± 0.45 |
| 2015 | 105 | 17.03 / -3.70 | 16.82 / -3.74 | 15.17 / -2.06 | 14.62 / -1.08 | -1.65 ± 0.73 |
| 2016 | 113 | 16.42 / -2.95 | 16.21 / -2.73 | 13.68 / +2.32 | 11.79 / +2.16 | -2.53 ± 0.81 |
| 2017 | 98 | 16.04 / -2.25 | 16.02 / -2.36 | 14.61 / +0.45 | 14.19 / +3.69 | -1.41 ± 0.76 |
| 2018 | 112 | 14.96 / +1.19 | 15.06 / +1.07 | 13.54 / -2.59 | 11.62 / +0.51 | -1.51 ± 0.63 |
| 2019 | 114 | 13.44 / -3.73 | 13.80 / -4.64 | 12.48 / +2.03 | 10.85 / -0.21 | -1.32 ± 0.90 |
| 2020 (apart) | 36 | 13.64 / +0.05 | 13.53 / -0.03 | 11.74 / +1.27 | 10.66 / +2.81 | -1.80 ± 0.80 |
| 2021 | 117 | 16.10 / -1.06 | 15.75 / -1.89 | 15.51 / -1.67 | 12.82 / +1.87 | -0.24 ± 0.34 |
| 2022 | 120 | 16.44 / -2.91 | 16.31 / -2.79 | 15.52 / -1.70 | 13.27 / -1.50 | -0.79 ± 0.57 |
| 2023 | 118 | 14.79 / -4.40 | 14.81 / -4.51 | 12.97 / +1.00 | 11.75 / +0.16 | -1.84 ± 0.81 |
| 2024 | 121 | 15.86 / -1.71 | 15.58 / -1.29 | 13.71 / -2.03 | 11.18 / -2.70 | -1.87 ± 0.68 |
| 2025 | 126 | 14.26 / -5.93 | 14.23 / -5.86 | 11.99 / -1.50 | 12.38 / -3.06 | -2.25 ± 0.73 |
| 2026 (confirmation) | 127 | 15.98 / +0.50 | 16.19 / +0.29 | 14.15 / -3.61 | 12.40 / -3.11 | -2.04 ± 0.78 |

Gap to the closing line, FBS-v-FCS, 2014-2025 (same games): v0 (free HFA) +3.079 ± 0.289, baseline (v0 + HFA prior a) +3.024 ± 0.289, (b-held) +1.500 ± 0.220.

## 4. FBS-v-FBS, 2014-2025 pooled: MAE / bias / Brier

| phase | n | v0 (free HFA) | baseline (v0 + HFA prior a) | (b-held) | closing line |
|---|---|---|---|---|---|
| all | 8551 | 13.06 / +0.44 / 0.1814 | 12.98 / -0.49 / 0.1802 | 12.96 / -0.48 / 0.1800 | 12.29 / +0.12 |
| wk0-2 | 1015 | 14.32 / -1.31 / 0.1761 | 13.92 / -3.56 / 0.1673 | 13.90 / -3.47 / 0.1665 | 12.08 / -0.50 |
| wk3-5 | 1761 | 13.02 / +1.44 / 0.1687 | 12.88 / -0.42 / 0.1672 | 12.85 / -0.39 / 0.1673 | 12.08 / +0.56 |
| wk6-9 | 2362 | 12.88 / +0.37 / 0.1891 | 12.89 / -0.19 / 0.1894 | 12.85 / -0.21 / 0.1891 | 12.30 / -0.12 |
| wk10+ | 2859 | 12.73 / +0.73 / 0.1770 | 12.72 / +0.35 / 0.1770 | 12.71 / +0.34 / 0.1769 | 12.40 / +0.45 |
| ccg | 100 | 12.62 / -1.82 / 0.1752 | 12.70 / -1.91 / 0.1757 | 12.68 / -1.88 / 0.1758 | 12.63 / -1.90 |
| bowl | 405 | 13.41 / -0.24 / 0.2377 | 13.42 / -0.24 / 0.2379 | 13.41 / -0.24 / 0.2382 | 12.74 / -0.42 |
| cfp | 49 | 13.73 / -2.61 / 0.1880 | 13.75 / -2.67 / 0.1882 | 13.77 / -2.70 / 0.1885 | 13.57 / -2.27 |

| cut | (b-held) minus baseline |
|---|---|
| pooled | -0.022 ± 0.006 (-3.4) |
| wk0-2 | -0.018 ± 0.024 (-0.7) |
| wk3-5 | -0.032 ± 0.019 (-1.6) |
| wk6-9 | -0.035 ± 0.012 (-3.0) |
| wk10+ | -0.009 ± 0.007 (-1.3) |
| ccg | -0.025 ± 0.024 (-1.0) |
| bowl | -0.008 ± 0.017 (-0.5) |
| cfp | +0.026 ± 0.038 (+0.7) |

By season (MAE / bias):

| season | n | v0 (free HFA) | baseline (v0 + HFA prior a) | (b-held) | closing line | (b-held) minus base |
|---|---|---|---|---|---|---|
| 2014 (flag) | 760 | 13.24 / +0.83 | 13.20 / +1.15 | 13.20 / +1.18 | 12.48 / +1.14 | -0.006 ± 0.019 |
| 2015 | 765 | 13.39 / +0.62 | 13.23 / -0.22 | 13.19 / -0.24 | 12.44 / +0.64 | -0.041 ± 0.020 |
| 2016 | 760 | 13.64 / -0.23 | 13.57 / -1.01 | 13.53 / -0.98 | 12.85 / +0.17 | -0.044 ± 0.024 |
| 2017 | 776 | 12.94 / -0.69 | 12.87 / -0.32 | 12.85 / -0.30 | 12.18 / +0.19 | -0.016 ± 0.023 |
| 2018 | 772 | 13.28 / +0.29 | 13.10 / -0.04 | 13.08 / -0.02 | 12.62 / +0.31 | -0.022 ± 0.026 |
| 2019 | 774 | 12.94 / +0.43 | 12.87 / -1.35 | 12.83 / -1.34 | 12.16 / -0.81 | -0.035 ± 0.023 |
| 2020 (apart) | 534 | 13.35 / -0.82 | 13.25 / +2.05 | 13.27 / +2.03 | 12.88 / +0.77 | +0.012 ± 0.012 |
| 2021 | 770 | 13.38 / +1.33 | 13.40 / -1.31 | 13.40 / -1.31 | 12.54 / +0.48 | -0.003 ± 0.008 |
| 2022 | 776 | 12.81 / +1.26 | 12.74 / -0.42 | 12.73 / -0.41 | 12.02 / +0.74 | -0.010 ± 0.017 |
| 2023 | 792 | 12.86 / +0.75 | 12.85 / -0.57 | 12.82 / -0.57 | 12.12 / +0.05 | -0.034 ± 0.023 |
| 2024 | 798 | 12.84 / -0.56 | 12.71 / -0.67 | 12.68 / -0.66 | 12.07 / -0.71 | -0.030 ± 0.020 |
| 2025 | 808 | 12.36 / +0.83 | 12.28 / -0.64 | 12.28 / -0.64 | 11.81 / -0.78 | -0.001 ± 0.023 |
| 2026 (confirmation) | 775 | 12.65 / +1.42 | 12.42 / -0.13 | 12.42 / -0.15 | 11.60 / -0.43 | +0.000 ± 0.024 |

Gap to the closing line, FBS-v-FBS, 2014-2025: v0 (free HFA) +0.761 ± 0.049, baseline (v0 + HFA prior a) +0.685 ± 0.047, (b-held) +0.663 ± 0.047.

## 5. Weeks 0-2 bias

| class | n | v0 (free HFA) | baseline (v0 + HFA prior a) | (b-held) | closing line |
|---|---|---|---|---|---|
| FBS-v-FCS 2014-2025 | 836 | 16.51 / -3.92 | 16.42 / -4.07 | 14.52 / -0.55 | 12.97 / -0.11 |
| FBS-v-FCS 2026 | 85 | 17.39 / -0.32 | 17.69 / -0.73 | 15.09 / -4.55 | 12.83 / -5.19 |
| FBS-v-FBS 2014-2025 | 1015 | 14.32 / -1.31 | 13.92 / -3.56 | 13.90 / -3.47 | 12.08 / -0.50 |
| FBS-v-FBS 2026 | 100 | 15.14 / -0.83 | 14.21 / -4.62 | 14.27 / -4.79 | 12.16 / -1.55 |

Week-1 FBS-v-FCS bias: 2014-2025 (n 499) v0 -5.04, baseline -5.20, (b-held) +0.43; 2026 (n 48) v0 -1.11, baseline -1.64, (b-held) -4.71. In 2026 week 1 the free-fit v0 happens to be closer to the truth than the held level, because the 2026 FCS level (about -34, FCS teams rated further below FBS) is lower than last season's (about -30), and v0's early free fit lands nearer to it (week-1 level -31 in 2026).

## 6. The FCS level path by week

Mean level in the solve that predicts a game in that week, relative to that solve's FBS mean (2014-2025 counted seasons):

| week | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | 14 | 15 | 16 | post |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| v0 (free HFA) | -20.8 | -23.2 | -25.4 | -26.5 | -26.9 | -27.3 | -27.4 | -27.6 | -27.6 | -27.5 | -27.6 | -27.6 | -27.6 | -27.8 | -27.7 | -28.3 | -27.9 |
| baseline (v0 + HFA prior a) | -21.4 | -26.9 | -28.1 | -28.2 | -28.1 | -28.1 | -28.0 | -28.0 | -28.0 | -28.0 | -28.1 | -28.0 | -27.9 | -28.0 | -27.6 | -28.1 | -28.0 |
| (b-held) | -26.6 | -26.6 | -26.8 | -26.8 | -26.8 | -26.7 | -26.7 | -26.8 | -26.8 | -26.7 | -26.7 | -26.8 | -26.8 | -26.9 | -26.7 | -26.5 | -26.8 |

2026 (partial season):

| week | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | 14 | 15 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| v0 (free HFA) | -31.0 | -28.9 | -31.3 | -32.3 | -33.5 | -33.5 | -33.6 | -33.7 | -33.9 | -33.7 | -34.6 | -34.7 | -34.3 | -34.2 | -34.2 |
| baseline (v0 + HFA prior a) | -31.5 | -36.2 | -35.8 | -35.0 | -34.8 | -34.8 | -34.8 | -34.7 | -34.7 | -34.7 | -34.7 | -34.7 | -34.3 | -34.3 | -34.3 |
| (b-held) | -29.7 | -30.0 | -30.1 | -30.1 | -30.2 | -30.2 | -30.2 | -30.2 | -30.2 | -30.2 | -30.2 | -30.2 | -30.2 | -30.2 | -30.2 |

Season-final free level and the prior (b-held) holds: 2021: -26.5 / -25.0, 2022: -28.9 / -26.6, 2023: -27.8 / -28.3, 2024: -28.7 / -26.8, 2025: -30.4 / -28.4, 2026: -34.2 / -29.6. The held level is flat by construction; the final 2026 value is from games through 2026-12-12.

## 7. 2026 confirmation (the independent test)

Scope: 902 completed 2026 games read from the local DB at the run (2026-08-29 to 2026-12-12): 775 FBS-v-FBS, 127 FBS-v-FCS; by phase wk0-2 185, wk3-5 205, wk6-9 232, wk10+ 270, ccg 10, bowl 0, cfp 0. 2026 was not loaded by any earlier CR step and no constant, grid or rule used it. Priors from 2025 (the same chain). The season is not finished: bowls and the playoff are not in. SEs are game SEs; with 127 FBS-v-FCS games and 775 FBS-v-FBS games one season is a sign check, as registered.

### 7.1 (b-held) vs baseline

| class | n | v0 | baseline | (b-held) | line | (b-held) minus baseline (± SE; SE units) | not worse (point diff <= 0) |
|---|---|---|---|---|---|---|---|
| FBS-v-FCS | 127 | 15.98 / +0.50 / 0.0517 | 16.19 / +0.29 / 0.0547 | 14.15 / -3.61 / 0.0395 | 12.40 / -3.11 | -2.0410 ± 0.7780 (-2.6) | yes |
| FBS-v-FBS | 775 | 12.65 / +1.42 / 0.1898 | 12.42 / -0.13 / 0.1871 | 12.42 / -0.15 / 0.1873 | 11.60 / -0.43 | +0.0005 ± 0.0241 (+0.0) | **no** |

**Registered rule: both classes not worse -> NOT CONFIRMED.** FBS-v-FCS is better by 2.04 (2.6 SE; Brier -0.0152 ± 0.0053); FBS-v-FBS differs by +0.0005 points (Brier +0.0001 ± 0.0004).

By phase, 2026 (descriptive; (b-held) minus baseline, ± SE):

| phase | FCS n | FCS baseline | FCS (b-held) | FCS diff | FBS n | FBS baseline | FBS (b-held) | FBS diff |
|---|---|---|---|---|---|---|---|---|
| wk0-2 | 85 | 17.69 / -0.73 / 0.0723 | 15.09 / -4.55 / 0.0492 | -2.596 ± 1.101 | 100 | 14.21 / -4.62 / 0.1406 | 14.27 / -4.79 / 0.1437 | +0.061 ± 0.106 |
| wk3-5 | 34 | 13.97 / +1.94 / 0.0233 | 12.80 / -1.98 / 0.0239 | -1.172 ± 0.836 | 171 | 12.05 / +0.29 / 0.1568 | 12.09 / +0.26 / 0.1569 | +0.035 ± 0.063 |
| wk6-9 | 3 | 1.91 / +1.28 / 0.0027 | 4.17 / -4.17 / 0.0087 | +2.266 ± 3.259 | 229 | 12.14 / -0.69 / 0.2186 | 12.12 / -0.66 / 0.2182 | -0.027 ± 0.039 |
| wk10+ | 5 | 14.37 / +5.88 / 0.0001 | 13.28 / +1.71 / 0.0001 | -1.099 ± 1.887 | 265 | 12.39 / +1.79 / 0.1972 | 12.38 / +1.77 / 0.1967 | -0.018 ± 0.024 |
| ccg | 0 |  |  | n/a | 10 | 7.53 / -0.43 / 0.1857 | 7.44 / -0.21 / 0.1826 | -0.099 ± 0.115 |

Gap to the closing line, 2026: FBS-v-FCS v0 (free HFA) +3.583 ± 1.026, baseline (v0 + HFA prior a) +3.790 ± 1.051, (b-held) +1.749 ± 0.700; FBS-v-FBS v0 (free HFA) +1.049 ± 0.176, baseline (v0 + HFA prior a) +0.813 ± 0.159, (b-held) +0.813 ± 0.159.

### 7.2 CR-3a HFA prior (a) vs v0 on 2026

| cut | n | v0 | baseline (HFA prior a) | baseline minus v0 (± SE; SE units) |
|---|---|---|---|---|
| FBS-v-FBS all | 775 | 12.65 / +1.42 / 0.1898 | 12.42 / -0.13 / 0.1871 | -0.236 ± 0.088 (-2.7) |
| FBS-v-FBS wk0-2 | 100 | 15.14 / -0.83 / 0.1545 | 14.21 / -4.62 / 0.1406 | -0.924 ± 0.516 (-1.8) |
| FBS-v-FBS wk3-5 | 171 | 12.48 / +3.15 / 0.1591 | 12.05 / +0.29 / 0.1568 | -0.424 ± 0.233 (-1.8) |
| FBS-v-FBS wk6-9 | 229 | 12.10 / +0.46 / 0.2179 | 12.14 / -0.69 / 0.2186 | +0.044 ± 0.078 (+0.6) |
| FBS-v-FBS wk10+ | 265 | 12.50 / +2.06 / 0.1986 | 12.39 / +1.79 / 0.1972 | -0.106 ± 0.030 (-3.6) |
| FBS-v-FBS ccg | 10 | 7.54 / -0.40 / 0.1857 | 7.53 / -0.43 / 0.1857 | -0.005 ± 0.015 (-0.3) |
| FBS-v-FCS all | 127 | 15.98 / +0.50 / 0.0517 | 16.19 / +0.29 / 0.0547 | +0.207 ± 0.106 (+2.0) |
| FBS-v-FCS wk0-2 | 85 | 17.39 / -0.32 / 0.0675 | 17.69 / -0.73 / 0.0723 | +0.301 ± 0.144 (+2.1) |
| FBS-v-FCS wk3-5 | 34 | 13.97 / +1.71 / 0.0240 | 13.97 / +1.94 / 0.0233 | -0.000 ± 0.158 (-0.0) |
| FBS-v-FCS wk6-9 | 3 | 1.69 / +1.02 / 0.0028 | 1.91 / +1.28 / 0.0027 | +0.214 ± 0.158 (+1.4) |
| FBS-v-FCS wk10+ | 5 | 14.37 / +5.82 / 0.0001 | 14.37 / +5.88 / 0.0001 | +0.006 ± 0.037 (+0.1) |

**Registered rule (FBS-v-FBS overall <= 0 and weeks 0-2 <= 0): CONFIRMED.** FBS-v-FBS -0.236 ± 0.088 (-2.7 SE), weeks 0-2 -0.924 ± 0.516 (-1.8 SE); Brier -0.0026 ± 0.0016. 2014-2025 for comparison: FBS-v-FBS -0.077 ± 0.023, weeks 0-2 -0.400 ± 0.146. On FBS-v-FCS the prior is **worse** in 2026 (+0.207 ± 0.106); CR-3c found it neutral there (-0.074 ± 0.047); the FCS side is not what the HFA prior was claimed to fix.

## 8. What this does and does not show

- The 2014-2025 pass is post-hoc: the variant was chosen from CR-3c's 2014-2025 result (the same data). It is not evidence beyond CR-3c's numbers; (b-held) = CR-3c (b) at its limit and gives the same results (equivalence check).
- The registered 2026 confirmation is **not met**, because FBS-v-FBS MAE is +0.0005 points worse than baseline (a zero difference at the precision of the data; 0.02 SE). The FBS-v-FCS part is confirmed with a larger effect than in 2014-2025 (-2.041 ± 0.778 vs -1.532 ± 0.208).
- The FBS-v-FBS effect in 2014-2025 (-0.022 ± 0.006) is small and did not reproduce in 2026 (+0.000 ± 0.024); the FBS-v-FCS gain is the result that held up on 2026; FBS-v-FBS is unchanged there.
- Held level: the 2026 level moved from -29.6 (prior) to -34.2 (so far), and (b-held)'s FBS-v-FCS bias is -3.61; it is a season-level error that the held level cannot correct. MAE is still 2.0 lower than the free-level baseline.
- 2026 is partial (no postseason) and has about 127 FBS-v-FCS games, 119 of them in weeks 0-5; phase cells after week 5 have 3-5 games.
- Not tested here: tuning anything on 2026, a variant that adapts the held level in-season (CR-3c found no gain in the 2014-2025 sample; 2026's 4.7-point shift is one season), and promoted/demoted teams.
- Local DB, not prod. Nothing deployed; `L1_V0`, `cfb_rate_l1` and the site are unchanged; no ruling is made here.
