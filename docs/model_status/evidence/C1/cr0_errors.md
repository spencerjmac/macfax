# CR-0: CFB L1 v0 as-of errors, every week 2014-2025

Branch `audit/cfb-rating`. Local DB read-only; CFBD cache only (0 network requests). v0 constants unchanged: `L1_V0` = cap 100 (uncapped), λ 3, κ 0.7, λ_fcs 2, applied to every season (no tuning). Script: `evidence/C1/cr0/cr0_errors.py`; per-game output `cr0_preds.npz`, `cr0_season_week.csv`, `cr0_report.json`.

## Protocol

- **Games:** every completed game of 2014-2025 with an FBS team: 10,373 (9,085 FBS-v-FBS, 1,288 FBS-v-FCS). V0-2 scored only the 3,717 FBS-v-FBS games of week ≥ 10, conference title games and postseason. This run scores all of them.
- **As-of:** each game is predicted from the games dated (US Eastern) strictly before its Eastern date, plus the previous season's final rating as prior (`cfb/l1.py`, same code as V0-2; the V0-2 reproduction is exact: max |Δ| 0.0 against the stored predictions, see `cr0_runs.md`). Same-day games never inform each other.
- **Pooled** = the 11 seasons 2014-2019 and 2021-2025. **2020 is reported apart** and is in no pooled figure.
- **Bias** = mean(predicted home margin − actual home margin); positive = the model gave the home side too much. **Favourite bias** (buckets) = mean(sign(pred) · (actual − pred)); positive = favourites beat the prediction.
- **Win probability** = Φ(pred / σ); σ = SD of the training seasons' residuals for that predictor (leave-one-season-out, 2020 never in training). Brier and log loss use it.
- **Baselines**, each mapped to points on the training seasons' FBS-v-FBS games of all weeks (OLS, leave-one-season-out): CFBD pregame Elo (`margin = a·Δelo + h·home`), **last-season rating** (the model's own prior, `margin = a·Δprior + h·home`; a team with no prior counts 0), **HFA only** (`margin = h·home`). **Closing line** = −spread (CFBD `consensus`, else the median of providers; benchmark only), unmapped. Elo exists on every FBS-v-FBS game; it is missing on almost every FBS-v-FCS game (21 of 1,252 pooled), so FCS games have no Elo comparison.
- Week = CFBD week (0-15). Phases: wk 0-2, 3-5, 6-9, 10+ (regular season, not a title game); CCG = conference title game; bowls = postseason non-playoff; CFP = playoff games.

## Findings (diagnosis; observed patterns, no model change tested)

1. **All weeks, pooled:** L1 v0 MAE 13.06, Elo 13.19 (L1 minus Elo -0.132 ± 0.043), closing line 12.35 (L1 minus line +0.707 ± 0.050). L1 has lower MAE than Elo in 10 of 11 seasons and than the line in 0. The 12.82 (committed constants applied to all 11 seasons) and 12.87 (held-out constants) of the V0-2 reports are the same model on 3,413 late-season games only (see `cr0_runs.md`).
2. **The gap to the line is largest early:** L1 minus line by phase: wk0-2 +2.17, wk3-5 +0.89, wk6-9 +0.51, wk10+ +0.29, ccg -0.22, bowl +0.67, cfp +0.20.
3. **Weeks 0-2 are the weak spot.** L1 14.32 vs Elo 14.14 vs last-season rating 14.03 (two fitted numbers on L1's own prior) vs line 12.15. L1 is worse than Elo in wk 0-2 in 7 of 11 seasons. With neither team having played, L1 14.94, Elo 14.56, last-season 14.29. From week 3 on L1 is at or below Elo in every phase except the conference title games (+0.01).
4. **Home field is fitted from whatever games exist, unshrunk.** The HFA the solver used on campus games averaged 4.9 in wk 0-2 and 4.3 in wk 3-5 against 3.0 in wk 10+ (week 2 alone 6.3); it is exactly 0 on the first day of a season. Campus-game bias: wk 0-2 -0.95, wk 3-5 +1.47, wk 10+ +0.78; all weeks +0.57. Predicting the same games with the previous season's final HFA (ratings not refit) gives bias -0.37 and MAE 12.99 vs 13.06; in wk 0-2 14.00 vs 14.39. This is an approximation, not a tested fix.
5. **FBS-v-FCS is the worst-served slice.** 1252 pooled games: L1 MAE 15.56 vs closing line 12.47, bias -2.77 (L1 under-predicts FBS margins; week 1 -5.0), straight-up 91.7% vs 94.0%. 1021 of 1252 are in weeks 1-3, when the shared FCS level is fitted from few or no FCS games (it is 0 = an average FBS team on the first day). Plausible mechanism; not isolated here.
6. **Probabilities:** L1's Brier edge over Elo (-0.0022) is resolution (RES +0.0025); reliability is marginally worse (REL +0.0002). One σ for every game: early-season (wk 0-5) deciles are off by up to 0.07 (both tails less extreme than the outcomes), late-season by up to 0.05.
7. **Constants were tuned on late-season games only.** V0-2's objective is MAE on wk ≥ 10, title and postseason games (3,413 games in the pooled set); the 5,138 earlier-week games here were not in any tuning objective. The grid is flat at the top: the 8 best grid points span 12.819-12.824 (`cr0_runs.md`).

## 1. Headline: FBS-v-FBS, all weeks, 11 seasons

| Predictor | n | MAE | RMSE | Bias (pred − actual) | Straight-up | Brier | Log loss |
|---|---|---|---|---|---|---|---|
| L1 v0 | 8551 | 13.06 | 16.51 | +0.44 | 72.3% | 0.1814 | 0.5367 |
| CFBD Elo | 8551 | 13.19 | 16.69 | -0.08 | 72.0% | 0.1836 | 0.5429 |
| Last-season rating | 8551 | 14.32 | 18.18 | -0.05 | 67.1% | 0.2053 | 0.5953 |
| HFA only | 8551 | 16.36 | 20.86 | -0.07 | 57.8% | 0.2434 | 0.6798 |
| Closing line | 8551 | 12.35 | 15.70 | +0.11 | 73.6% | 0.1733 | 0.5160 |

Paired per-game differences (same 8,551 games; ± is 1 SE per game; negative MAE/Brier = L1 better):

| L1 v0 minus | MAE | Brier |
|---|---|---|
| CFBD Elo | -0.132 ± 0.043 | -0.0022 ± 0.0008 |
| Last-season rating | -1.266 ± 0.078 | -0.0238 ± 0.0015 |
| HFA only | -3.302 ± 0.111 | -0.0619 ± 0.0019 |
| Closing line | +0.707 ± 0.050 | +0.0082 ± 0.0009 |

Seasons (of 11) where L1 v0 has lower MAE than: Elo 10 (2014, 2016, 2017, 2018, 2019, 2021, 2022, 2023, 2024, 2025); last-season rating 11; HFA only 11; closing line 0.

**2020 alone** (FBS-v-FBS, not pooled):

| Predictor | n | MAE | RMSE | Bias (pred − actual) | Straight-up | Brier | Log loss |
|---|---|---|---|---|---|---|---|
| L1 v0 | 534 | 13.35 | 16.77 | -0.82 | 70.4% | 0.1890 | 0.5553 |
| CFBD Elo | 534 | 13.45 | 16.73 | +1.73 | 71.3% | 0.1879 | 0.5531 |
| Last-season rating | 534 | 14.64 | 18.20 | +1.40 | 65.5% | 0.2083 | 0.5996 |
| HFA only | 534 | 16.42 | 20.90 | +2.01 | 56.1% | 0.2463 | 0.6858 |
| Closing line | 534 | 12.89 | 16.08 | +0.77 | 73.4% | 0.1772 | 0.5285 |

With 2020 added to the pool: L1 v0 MAE 13.07, Elo 13.20, closing line 12.38.

## 2. By season (FBS-v-FBS, all weeks)

| Season | n | MAE L1 | MAE Elo | MAE last-season | MAE HFA-only | MAE line | RMSE L1 | Bias L1 | SU L1 | SU line | Brier L1 | Brier Elo | Brier line |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2014 | 760 | 13.24 | 13.30 | 14.48 | 16.43 | 12.72 | 16.78 | +0.83 | 72.1% | 72.2% | 0.1817 | 0.1784 | 0.1746 |
| 2015 | 765 | 13.39 | 13.20 | 14.43 | 17.00 | 12.61 | 16.88 | +0.62 | 76.1% | 78.0% | 0.1704 | 0.1681 | 0.1601 |
| 2016 | 760 | 13.64 | 13.67 | 14.53 | 16.79 | 13.05 | 17.56 | -0.23 | 72.0% | 73.0% | 0.1887 | 0.1883 | 0.1833 |
| 2017 | 776 | 12.94 | 13.34 | 14.91 | 16.84 | 12.14 | 16.42 | -0.69 | 73.3% | 74.9% | 0.1751 | 0.1830 | 0.1647 |
| 2018 | 772 | 13.28 | 13.36 | 14.34 | 16.88 | 12.66 | 16.81 | +0.29 | 73.6% | 73.6% | 0.1737 | 0.1754 | 0.1683 |
| 2019 | 774 | 12.94 | 12.98 | 14.57 | 17.10 | 12.15 | 16.36 | +0.43 | 73.4% | 74.7% | 0.1711 | 0.1744 | 0.1632 |
| 2020 (apart) | 534 | 13.35 | 13.45 | 14.64 | 16.42 | 12.89 | 16.77 | -0.82 | 70.4% | 73.4% | 0.1890 | 0.1879 | 0.1772 |
| 2021 | 770 | 13.38 | 13.39 | 14.51 | 16.32 | 12.56 | 16.58 | +1.33 | 70.1% | 72.7% | 0.1873 | 0.1878 | 0.1762 |
| 2022 | 776 | 12.81 | 12.95 | 13.86 | 15.27 | 12.03 | 16.25 | +1.26 | 69.3% | 72.4% | 0.1969 | 0.1998 | 0.1863 |
| 2023 | 792 | 12.86 | 12.93 | 13.81 | 15.81 | 12.11 | 16.23 | +0.75 | 73.1% | 73.2% | 0.1817 | 0.1858 | 0.1715 |
| 2024 | 798 | 12.84 | 13.24 | 14.32 | 15.64 | 12.07 | 16.11 | -0.56 | 70.2% | 70.8% | 0.1900 | 0.1942 | 0.1822 |
| 2025 | 808 | 12.36 | 12.75 | 13.81 | 15.92 | 11.81 | 15.69 | +0.83 | 72.5% | 73.6% | 0.1791 | 0.1839 | 0.1752 |
| **Pooled (11)** | 8551 | 13.06 | 13.19 | 14.32 | 16.36 | 12.35 | 16.51 | +0.44 | 72.3% | 73.6% | 0.1814 | 0.1836 | 0.1733 |

## 3. By phase (FBS-v-FBS)

Pooled 11 seasons. MAE per predictor; bias, SU and Brier for L1 v0.

| Phase | n | MAE L1 | MAE Elo | MAE last-season | MAE HFA-only | MAE line | RMSE L1 | Bias L1 | SU L1 | SU Elo | SU line | Brier L1 | Brier Elo | Brier line |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| wk0-2 | 1015 | 14.32 | 14.14 | 14.03 | 18.48 | 12.15 | 18.08 | -1.31 | 73.4% | 74.4% | 76.6% | 0.1761 | 0.1718 | 0.1511 |
| wk3-5 | 1761 | 13.02 | 13.10 | 13.77 | 16.83 | 12.13 | 16.46 | +1.44 | 75.1% | 74.3% | 77.2% | 0.1687 | 0.1735 | 0.1580 |
| wk6-9 | 2362 | 12.88 | 13.05 | 14.18 | 15.44 | 12.37 | 16.17 | +0.37 | 71.4% | 70.6% | 71.8% | 0.1891 | 0.1927 | 0.1835 |
| wk10+ | 2859 | 12.73 | 12.96 | 14.79 | 16.44 | 12.44 | 16.13 | +0.73 | 73.0% | 72.8% | 73.4% | 0.1770 | 0.1787 | 0.1740 |
| ccg | 100 | 12.62 | 12.61 | 14.92 | 15.97 | 12.84 | 16.62 | -1.82 | 69.0% | 70.0% | 70.0% | 0.1752 | 0.1743 | 0.1769 |
| bowl | 405 | 13.41 | 13.63 | 14.59 | 13.78 | 12.75 | 17.17 | -0.24 | 59.5% | 58.5% | 62.2% | 0.2377 | 0.2399 | 0.2283 |
| cfp | 49 | 13.73 | 13.98 | 15.86 | 16.73 | 13.54 | 17.38 | -2.61 | 69.4% | 75.5% | 71.4% | 0.1880 | 0.1908 | 0.1870 |

2020 alone:

| Phase | n | MAE L1 | MAE Elo | MAE last-season | MAE HFA-only | MAE line | Bias L1 | SU L1 |
|---|---|---|---|---|---|---|---|---|
| wk0-2 | 19 | 19.04 | 15.63 | 16.18 | 19.44 | 14.66 | -5.19 | 63.2% |
| wk3-5 | 70 | 13.31 | 13.08 | 13.22 | 15.75 | 14.21 | -1.58 | 64.3% |
| wk6-9 | 141 | 14.34 | 14.38 | 15.13 | 17.21 | 13.07 | -1.23 | 68.1% |
| wk10+ | 269 | 12.52 | 12.96 | 14.67 | 16.26 | 12.38 | -0.20 | 74.3% |
| ccg | 9 | 11.97 | 13.28 | 10.97 | 10.91 | 11.67 | +5.15 | 55.6% |
| bowl | 23 | 12.70 | 12.65 | 15.16 | 14.43 | 12.43 | -2.03 | 69.6% |
| cfp | 3 | 15.66 | 15.58 | 20.30 | 22.00 | 16.00 | -0.08 | 66.7% |

Model MAE by season and phase (n in brackets); Elo MAE in the second table. Per-season-by-week figures: `cr0_season_week.csv`.

| Season | wk0-2 | wk3-5 | wk6-9 | wk10+ | ccg | bowl | cfp |
|---|---|---|---|---|---|---|---|
| 2014 | 16.10 (83) | 12.71 (149) | 12.62 (208) | 13.00 (274) | 20.56 (7) | 12.10 (36) | 21.09 (3) |
| 2015 | 14.52 (90) | 13.62 (162) | 13.50 (218) | 12.89 (246) | 6.58 (8) | 13.37 (38) | 18.45 (3) |
| 2016 | 14.09 (87) | 12.93 (166) | 13.00 (213) | 14.56 (245) | 12.77 (8) | 13.08 (38) | 19.74 (3) |
| 2017 | 14.60 (90) | 12.89 (160) | 13.39 (227) | 12.05 (250) | 10.91 (9) | 13.36 (37) | 8.37 (3) |
| 2018 | 16.23 (94) | 12.30 (159) | 13.13 (219) | 12.66 (251) | 4.73 (10) | 17.33 (36) | 15.91 (3) |
| 2019 | 12.47 (91) | 14.12 (148) | 12.88 (216) | 12.55 (269) | 11.97 (10) | 12.22 (37) | 19.50 (3) |
| 2020 (apart) | 19.04 (19) | 13.31 (70) | 14.34 (141) | 12.52 (269) | 11.97 (9) | 12.70 (23) | 15.66 (3) |
| 2021 | 14.61 (95) | 13.95 (171) | 12.52 (208) | 12.86 (248) | 19.28 (10) | 14.45 (35) | 13.58 (3) |
| 2022 | 13.75 (100) | 13.26 (167) | 12.50 (207) | 12.65 (250) | 11.70 (10) | 10.80 (39) | 20.77 (3) |
| 2023 | 12.69 (99) | 11.82 (173) | 13.64 (212) | 12.40 (256) | 9.78 (10) | 17.79 (39) | 7.83 (3) |
| 2024 | 15.73 (88) | 13.41 (158) | 12.22 (216) | 12.21 (281) | 20.72 (9) | 11.07 (35) | 8.96 (11) |
| 2025 | 13.15 (98) | 12.24 (148) | 12.24 (218) | 12.32 (289) | 11.54 (9) | 11.81 (35) | 12.60 (11) |

Model MAE minus Elo MAE (negative = L1 better):

| Season | wk0-2 | wk3-5 | wk6-9 | wk10+ | ccg | bowl | cfp |
|---|---|---|---|---|---|---|---|
| 2014 | +0.58 | -0.21 | -0.21 | -0.08 | -0.74 | +0.06 | +1.67 |
| 2015 | +0.67 | +0.30 | +0.38 | -0.19 | -0.38 | +0.23 | -1.85 |
| 2016 | +0.90 | -0.03 | -0.07 | -0.37 | +0.52 | +0.24 | -0.75 |
| 2017 | +0.42 | -0.57 | -0.68 | -0.23 | -0.33 | -0.89 | -0.80 |
| 2018 | +0.72 | -0.04 | -0.06 | -0.37 | -0.30 | -0.44 | +1.48 |
| 2019 | -0.05 | +0.44 | -0.37 | -0.08 | -0.40 | +0.09 | +2.00 |
| 2020 (apart) | +3.41 | +0.23 | -0.03 | -0.44 | -1.31 | +0.05 | +0.08 |
| 2021 | +0.17 | +0.43 | -0.23 | -0.21 | +0.45 | +0.22 | -2.62 |
| 2022 | -0.25 | -0.38 | +0.02 | -0.09 | +0.92 | -0.10 | -1.19 |
| 2023 | -0.59 | +0.35 | +0.25 | -0.32 | +0.20 | -0.79 | -0.10 |
| 2024 | +0.31 | -0.62 | -0.59 | -0.31 | +0.68 | -1.37 | +0.70 |
| 2025 | -0.64 | -0.66 | -0.26 | -0.32 | -0.80 | +0.38 | -1.20 |

## 4. By week (regular season; 99 = postseason), pooled 11 seasons, FBS-v-FBS

| Week | n | MAE L1 | MAE Elo | MAE last-season | MAE HFA-only | MAE line | Bias L1 | SU L1 | Mean HFA the fit used on campus games |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 494 | 14.97 | 14.55 | 14.26 | 18.75 | 12.41 | -4.31 | 74.9% | 3.24 |
| 2 | 521 | 13.70 | 13.75 | 13.80 | 18.23 | 11.91 | +1.53 | 72.0% | 6.33 |
| 3 | 561 | 13.94 | 14.05 | 14.66 | 18.44 | 12.66 | +1.62 | 77.4% | 5.20 |
| 4 | 595 | 12.64 | 12.88 | 13.51 | 16.51 | 11.97 | +1.59 | 74.3% | 4.29 |
| 5 | 605 | 12.55 | 12.45 | 13.21 | 15.64 | 11.81 | +1.12 | 73.7% | 3.69 |
| 6 | 583 | 12.68 | 12.99 | 14.00 | 15.66 | 12.06 | +1.31 | 71.7% | 3.33 |
| 7 | 589 | 12.99 | 13.03 | 14.05 | 15.05 | 12.39 | +0.68 | 70.5% | 3.19 |
| 8 | 609 | 13.15 | 13.23 | 14.08 | 15.32 | 12.55 | +0.56 | 72.1% | 3.06 |
| 9 | 581 | 12.69 | 12.93 | 14.60 | 15.75 | 12.47 | -1.08 | 71.4% | 3.00 |
| 10 | 623 | 12.75 | 13.07 | 14.77 | 16.13 | 12.48 | +1.05 | 71.6% | 3.05 |
| 11 | 621 | 12.44 | 12.58 | 14.38 | 16.34 | 12.04 | +0.44 | 73.1% | 2.97 |
| 12 | 635 | 13.04 | 13.22 | 14.94 | 16.77 | 12.67 | -0.75 | 74.8% | 2.94 |
| 13 | 675 | 12.95 | 13.21 | 15.09 | 16.61 | 12.72 | +1.33 | 72.1% | 2.98 |
| 14 | 352 | 11.97 | 12.18 | 14.51 | 16.29 | 11.98 | +1.90 | 74.1% | 3.20 |
| 15 | 50 | 14.16 | 14.51 | 16.94 | 15.63 | 14.07 | -2.43 | 62.0% | 3.00 |
| 16 | 3 | 11.78 | 12.43 | 8.74 | 8.67 | 12.50 | +5.22 | 66.7% | – |
| 99 | 454 | 13.45 | 13.67 | 14.73 | 14.10 | 12.83 | -0.50 | 60.6% | 3.13 |

Final-season HFA of each season's fit (what `CFBTeamRating.hfa` stores): 2014 2.68, 2015 2.40, 2016 2.73, 2017 2.85, 2018 2.54, 2019 3.13, 2020 1.07, 2021 2.12, 2022 2.35, 2023 2.74, 2024 3.38, 2025 3.53.

### By number of games the two teams had played (min of the two; FBS-v-FBS, pooled)

| Games played before | n | MAE L1 | MAE Elo | MAE last-season | MAE line |
|---|---|---|---|---|---|
| 0-0 | 505 | 14.94 | 14.56 | 14.29 | 12.40 |
| 1-2 | 1232 | 13.83 | 13.97 | 14.38 | 12.42 |
| 3-5 | 2143 | 12.62 | 12.74 | 13.61 | 11.98 |
| 6-8 | 2100 | 12.76 | 12.94 | 14.31 | 12.41 |
| 9-98 | 2571 | 12.92 | 13.11 | 14.91 | 12.57 |

## 5. By |predicted margin| bucket (pooled, FBS-v-FBS)

Favourite bias = mean(sign(pred)·(actual − pred)); positive = favourites did better than the model said.

| |pred| | n | MAE L1 | MAE line (same games with a line) | Favourite bias | Favourite wins | Mean |actual| |
|---|---|---|---|---|---|---|
| 0-3 | 1591 | 12.71 | 11.98 | +0.53 | 55.9% | 12.87 |
| 3-7 | 1958 | 13.00 | 12.34 | -0.70 | 60.1% | 13.41 |
| 7-14 | 2550 | 13.10 | 12.50 | +0.19 | 74.7% | 15.61 |
| 14-21 | 1470 | 13.26 | 12.43 | +0.05 | 86.6% | 19.55 |
| 21-28 | 655 | 13.73 | 12.83 | +0.75 | 94.4% | 25.86 |
| 28-100 | 327 | 12.45 | 11.61 | +0.10 | 98.2% | 33.35 |

## 6. FBS-v-FCS, apart

1252 pooled games (home side is FBS in all but 3 of all 1,415 FBS-v-FCS rows). No Elo mapping (Elo present on 21). Win probabilities here are not comparable to the FBS-v-FBS ones (almost every game is a ~97% favourite).

| Predictor | n | MAE | RMSE | Bias (pred − actual) | Straight-up | Brier | Log loss |
|---|---|---|---|---|---|---|---|
| L1 v0 | 1252 | 15.56 | 19.40 | -2.77 | 91.7% | 0.0694 | 0.2446 |
| Last-season rating | 1252 | 17.51 | 22.09 | -10.20 | 88.3% | 0.0886 | 0.2971 |
| HFA only | 1252 | 27.41 | 32.40 | -25.46 | 92.7% | 0.1858 | 0.5635 |
| Closing line | 1159 | 12.47 | 15.67 | -0.30 | 94.0% | 0.0485 | 0.1731 |

By phase:

| Phase | n | MAE L1 | MAE last-season | MAE line | Bias L1 | SU L1 |
|---|---|---|---|---|---|---|
| wk0-2 | 836 | 16.51 | 17.60 | 12.97 | -3.92 | 90.7% |
| wk3-5 | 299 | 14.13 | 17.78 | 11.88 | -1.07 | 92.6% |
| wk6-9 | 33 | 11.85 | 16.14 | 10.23 | +3.60 | 97.0% |
| wk10+ | 84 | 12.60 | 16.27 | 10.72 | +0.16 | 96.4% |

By week:

| Week | n | Mean predicted FBS margin | Mean actual | Bias | MAE L1 | MAE line (n) |
|---|---|---|---|---|---|---|
| 1 | 499 | 23.2 | 28.3 | -5.0 | 17.2 | 12.43 (437) |
| 2 | 337 | 29.2 | 31.4 | -2.3 | 15.5 | 13.71 (323) |
| 3 | 185 | 28.5 | 30.2 | -1.6 | 13.6 | 11.20 (179) |
| 4 | 85 | 28.0 | 27.5 | +0.4 | 16.1 | 13.63 (83) |
| 5 | 29 | 26.2 | 28.1 | -1.9 | 12.0 | 10.94 (27) |
| 6 | 5 | 24.4 | 6.2 | +18.2 | 20.7 | 17.10 (5) |
| 7 | 11 | 22.8 | 19.5 | +3.2 | 12.3 | 12.05 (11) |
| 8 | 10 | 28.9 | 29.6 | -0.7 | 8.5 | 7.28 (9) |
| 9 | 7 | 30.9 | 31.0 | -0.1 | 9.6 | 6.25 (7) |
| 10 | 10 | 26.4 | 28.4 | -2.0 | 10.2 | 8.39 (9) |
| 11 | 12 | 32.6 | 24.8 | +7.8 | 16.0 | 10.17 (12) |
| 12 | 40 | 39.0 | 38.8 | +0.2 | 12.7 | 11.05 (36) |
| 13 | 19 | 40.4 | 42.6 | -2.2 | 8.1 | 9.35 (18) |
| 14 | 3 | 24.7 | 33.3 | -8.6 | 34.1 | 24.33 (3) |

By |predicted margin| bucket:

| |pred| | n | MAE L1 | MAE line | Favourite bias | Favourite wins | Mean |actual| |
|---|---|---|---|---|---|---|
| 0-3 | 27 | 25.13 | 14.24 | +7.77 | 59.3% | 25.37 |
| 3-7 | 32 | 17.54 | 13.18 | -0.12 | 65.6% | 18.41 |
| 7-14 | 101 | 17.57 | 12.32 | +4.28 | 79.2% | 21.30 |
| 14-21 | 192 | 15.93 | 13.60 | +4.67 | 88.0% | 24.77 |
| 21-28 | 268 | 16.34 | 12.82 | +2.40 | 89.9% | 28.70 |
| 28-100 | 632 | 14.28 | 11.90 | -0.01 | 98.3% | 36.27 |

Per season (FBS-v-FCS): 2014: n 108, MAE 16.08 (line 13.61), bias -2.6; 2015: n 105, MAE 17.03 (line 14.62), bias -3.7; 2016: n 113, MAE 16.42 (line 11.79), bias -3.0; 2017: n 98, MAE 16.04 (line 14.19), bias -2.2; 2018: n 112, MAE 14.96 (line 11.61), bias +1.2; 2019: n 114, MAE 13.44 (line 10.85), bias -3.7; 2020: n 36, MAE 13.64 (line 10.65), bias +0.0; 2021: n 117, MAE 16.10 (line 12.78), bias -1.1; 2022: n 120, MAE 16.44 (line 13.30), bias -2.9; 2023: n 118, MAE 14.79 (line 11.75), bias -4.4; 2024: n 121, MAE 15.86 (line 11.18), bias -1.7; 2025: n 126, MAE 14.26 (line 12.38), bias -5.9.

## 7. Calibration (Φ(pred/σ), equal-count deciles of P(home win), pooled FBS-v-FBS)

| Decile | L1 pred | L1 obs | L1 gap | Elo pred | Elo obs | Elo gap | Line pred | Line obs | Line gap |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 0.162 | 0.127 | -0.034 | 0.152 | 0.141 | -0.011 | 0.130 | 0.119 | -0.011 |
| 2 | 0.308 | 0.280 | -0.029 | 0.297 | 0.275 | -0.022 | 0.279 | 0.247 | -0.033 |
| 3 | 0.406 | 0.413 | +0.007 | 0.396 | 0.411 | +0.015 | 0.379 | 0.384 | +0.005 |
| 4 | 0.490 | 0.467 | -0.024 | 0.481 | 0.485 | +0.004 | 0.460 | 0.474 | +0.014 |
| 5 | 0.565 | 0.574 | +0.010 | 0.554 | 0.556 | +0.002 | 0.566 | 0.533 | -0.033 |
| 6 | 0.636 | 0.619 | -0.017 | 0.627 | 0.644 | +0.017 | 0.627 | 0.647 | +0.020 |
| 7 | 0.708 | 0.719 | +0.011 | 0.697 | 0.703 | +0.005 | 0.698 | 0.723 | +0.025 |
| 8 | 0.781 | 0.766 | -0.015 | 0.770 | 0.764 | -0.006 | 0.789 | 0.812 | +0.023 |
| 9 | 0.857 | 0.871 | +0.014 | 0.845 | 0.868 | +0.023 | 0.877 | 0.885 | +0.009 |
| 10 | 0.942 | 0.959 | +0.017 | 0.936 | 0.949 | +0.012 | 0.962 | 0.972 | +0.010 |

L1 v0 by period (deciles within each group, same σ): early = wk 0-5, late = wk 10+, CCG, bowls, CFP.

| Decile | Early pred | Early obs | Early gap | Late pred | Late obs | Late gap |
|---|---|---|---|---|---|---|
| 1 | 0.193 | 0.144 | -0.049 | 0.155 | 0.105 | -0.049 |
| 2 | 0.357 | 0.288 | -0.069 | 0.293 | 0.246 | -0.047 |
| 3 | 0.462 | 0.406 | -0.056 | 0.384 | 0.409 | +0.026 |
| 4 | 0.549 | 0.532 | -0.016 | 0.463 | 0.475 | +0.012 |
| 5 | 0.629 | 0.590 | -0.039 | 0.536 | 0.554 | +0.018 |
| 6 | 0.701 | 0.687 | -0.014 | 0.602 | 0.575 | -0.027 |
| 7 | 0.764 | 0.780 | +0.016 | 0.671 | 0.683 | +0.012 |
| 8 | 0.829 | 0.809 | -0.021 | 0.748 | 0.733 | -0.015 |
| 9 | 0.891 | 0.906 | +0.015 | 0.829 | 0.868 | +0.039 |
| 10 | 0.958 | 0.971 | +0.013 | 0.931 | 0.944 | +0.014 |

## 8. Brier: reliability and resolution (pooled 8,551 FBS-v-FBS games with Elo and a line)

Murphy decomposition on 10 equal-count bins of the forecast: **Brier = REL − RES + UNC + WITHIN**, where REL (reliability, lower is better) is the squared gap between forecast and observed frequency, RES (resolution, higher is better) is how far the bins' observed frequencies spread from the base rate, UNC is the base-rate variance (same for every predictor), WITHIN is the forecast variance inside bins (the binning remainder). The identity holds exactly for the binned forecast; the column `Brier` is the unbinned score.

| Predictor | Brier | REL | RES | UNC | WITHIN | REL − RES |
|---|---|---|---|---|---|---|
| L1 v0 | 0.1814 | 0.0004 | 0.0620 | 0.2437 | 0.0009 | -0.0616 |
| CFBD Elo | 0.1836 | 0.0002 | 0.0596 | 0.2437 | 0.0009 | -0.0594 |
| Elo, own logistic (unmapped) | 0.1898 | 0.0063 | 0.0594 | 0.2437 | 0.0008 | -0.0531 |
| Closing line | 0.1733 | 0.0004 | 0.0701 | 0.2437 | 0.0010 | -0.0697 |
| Last-season rating | 0.2053 | 0.0002 | 0.0377 | 0.2437 | 0.0008 | -0.0375 |
| HFA only | 0.2434 | 0.0004 | 0.0006 | 0.2437 | 0.0001 | -0.0002 |

L1 v0 minus Elo: Brier -0.0022; REL +0.0002 (L1 slightly less reliable); RES +0.0025 (L1 more resolving). L1 v0 minus closing line: Brier +0.0082; REL -0.0000; RES -0.0081.

## 9. Home field, early-season fit, prior and OT diagnostics

**HFA the solver used on campus games vs the outcome, by phase** (pooled, FBS-v-FBS campus games). The solver fits HFA by least squares, unpenalised, on the games before the cutoff; with no games it is exactly 0. 'Swap' replaces it by the previous season's final fitted HFA in the prediction only (ratings not refit, so approximate).

| Phase | campus n | mean HFA used | bias, fitted HFA | bias, prev-season HFA | MAE, fitted HFA | MAE, prev-season HFA |
|---|---|---|---|---|---|---|
| wk0-2 | 939 | 4.93 | -0.95 | -3.27 | 14.39 | 14.00 |
| wk3-5 | 1728 | 4.34 | +1.47 | -0.27 | 13.09 | 12.99 |
| wk6-9 | 2330 | 3.15 | +0.31 | -0.20 | 12.88 | 12.89 |
| wk10+ | 2810 | 3.01 | +0.78 | +0.42 | 12.74 | 12.73 |
| ccg | 39 | 2.78 | -1.19 | -1.41 | 11.44 | 11.65 |
| bowl | 11 | 2.93 | -1.36 | -1.60 | 19.70 | 19.72 |
| cfp | 8 | 3.41 | -4.79 | -5.15 | 9.16 | 9.36 |
| all | 7865 | – | +0.57 | -0.37 | 13.06 | 12.99 |

Site: campus games bias +0.57 (n 7865, MAE 13.06); neutral-site games bias -1.03 (n 686, MAE 13.02; the 'home' label is arbitrary there). Overtime games (FBS-v-FBS, pooled): 383 of 8551, L1 MAE 8.19 (OT margins are the final score).

**Prior coverage** (FBS-v-FBS games where a team has no previous-season rating row; its prior is 0 = an average FBS team):

| Season | games | both teams had a prior | games with a no-prior team | FBS teams promoted from FCS | FBS teams absent last season | promoted teams: mean (actual − pred) from their side, games vs FBS (n) |
|---|---|---|---|---|---|---|
| 2014 | 760 | 760 | 0 | 3 | 0 | +2.7 (32) |
| 2015 | 765 | 754 | 11 | 0 | 1 | – (0) |
| 2016 | 760 | 760 | 0 | 0 | 0 | – (0) |
| 2017 | 776 | 754 | 22 | 0 | 2 | – (0) |
| 2018 | 772 | 772 | 0 | 1 | 0 | -3.1 (10) |
| 2019 | 774 | 774 | 0 | 0 | 0 | – (0) |
| 2020 | 534 | 534 | 0 | 0 | 0 | – (0) |
| 2021 | 770 | 748 | 22 | 0 | 2 | – (0) |
| 2022 | 776 | 766 | 10 | 0 | 1 | – (0) |
| 2023 | 792 | 792 | 0 | 2 | 0 | +7.2 (23) |
| 2024 | 798 | 798 | 0 | 1 | 0 | -1.1 (11) |
| 2025 | 808 | 796 | 12 | 1 | 1 | +2.9 (12) |

Baseline mappings (in-fold OLS coefficients, e.g. held-out 2023) are in `cr0_baseline_coefs.json`.

