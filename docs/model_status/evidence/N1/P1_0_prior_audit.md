# P1-0: the solver's prior, audited before P1

2026-12-15, `main` e4e35ef. Local `macfax` database, read-only; nothing written, nothing deployed, config unchanged. Script: `P1_0_prior_audit.py` (same folder). Run directories: `~/Workspace/macfax-runs/n1-walkforward/run1` (1b-3 run1), `~/Workspace/macfax-runs/adj0/amendA` (ADJ-0 provisional rerun, 2020 projection out), `~/Workspace/macfax-runs/p1-0`.

## Findings

1. **The live solver already shrinks toward a projection.** Local config: `use_bpr_prior` on, fade 30 games, coverage guard 95%. Every stored projection season (2020, 2022-27) clears the guard (96.1-99.2%), so the production as-of solve used the projection in all of them. There is no projection row for 2014-19 or 2021, so those seven seasons are flat, whatever the config says.
2. **The walk-forward "current" is not the live config.** Run1's tuned fade is 2 games in every fold but 2020's, i.e. effectively no projection from game 3 on in 2022-26; 2020 ran the broken projection at fade 200. Only the committed-constants comparison (fade 30) matches the live config. The provisional rerun used fade 200 in every fold (2020 flat).
3. **Prior weight at the live setting** (item 3, pooled 2014-2027): the prior term carries 100% of AdjO with no games, 57% at 3 games, 39% at 6, 26% at 10, 17% at 15. In seasons and for teams that have a projection, the projection part is 52% / 31% / 17% / 8% at 3 / 6 / 10 / 15 games (fade 30 takes it to 0 at 30 games; the league-average part is the rest).
4. **Split by prior (item 2).** In the seven no-projection seasons ours trails Torvik by +4.45 (0 games), +1.54 (1-3), +0.54 (4-6), +1.98 in November; run1 and rerun agree (both flat). In 2022-26 the gap is smaller in run1 (+2.85 / +1.14 / +0.46, Nov +1.14) and the projection at fade 200 narrows it a little (+2.75 / +0.85 / +0.38, Nov +0.96). So the existing projection prior is worth about 0.1-0.3 MAE in the first six games and 0.18 in November; most of the early-season gap to Torvik remains, and the seasons with no projection are where it is largest. The two groups are different eras, so the run1 difference between them is not an effect of the prior. 2020's broken projection costs +4.07 in November (run1) against +1.25 flat (rerun).
5. **For P1:** "current" must be named (live fade 30, tuned fade 2, or fade 200); a last-season-regressed prior is the only prior that exists for the seven no-projection seasons; projections exist only for 2020 and 2022-27 (2020 unusable).

## What the prior is, in one place

`use_bpr_prior` switches the shrinkage *target* of AdjO and AdjD from the league average to a blend of the team's stored `TeamSeasonProjection` and the league average: `α = max(0, 1 − n_valid_games / bpr_prior_decay_games)`, `target = α·projection + (1−α)·avg_ortg` (`compute_adjusted_ratings.py:619-627`). The amount of shrinkage `k` is unchanged. It is on only if the projection covers at least `bpr_prior_min_coverage` of the D-I team set (`:293-310`); tempo is never projected. The walk-forward's "prior fade" is the same `bpr_prior_decay_games` (`walkforward/run.py:211`, `solver.py:181-193`).

Local `PipelineConfig` (read from the local row; production not read): `use_bpr_prior=True`, `bpr_prior_decay_games=30`, `bpr_prior_min_coverage=0.95`, k floor/ceiling/decay 150/300/6.25, recency λ 0.004, importance True.

## 1. Coverage, and what each run used

**(a)** Stored `TeamSeasonProjection` rows with projected AdjO and AdjD, against the solve's team set (D-I that season with a metrics row). All rows are retro-projections computed 2026-04-29 (2020, 2022-26) or 2026-07-08 (2027); there are none for 2014-19 or 2021.

| Season | D-I teams | Projection rows | Rows on D-I teams | Coverage | Guard 95% | As-of solve (production command) used projection | Walk-forward frozen file: teams mapped | Walk-forward prior |
|---|---|---|---|---|---|---|---|---|
| 2014 | 351 | 0 | 0 | 0.0% | below | no | 0 (0.0%) | flat |
| 2015 | 351 | 0 | 0 | 0.0% | below | no | 0 (0.0%) | flat |
| 2016 | 351 | 0 | 0 | 0.0% | below | no | 0 (0.0%) | flat |
| 2017 | 351 | 0 | 0 | 0.0% | below | no | 0 (0.0%) | flat |
| 2018 | 351 | 0 | 0 | 0.0% | below | no | 0 (0.0%) | flat |
| 2019 | 353 | 0 | 0 | 0.0% | below | no | 0 (0.0%) | flat |
| 2020 | 353 | 457 | 349 | 98.9% | ≥95% | yes | 349 (98.9%) | projection |
| 2021 | 347 | 0 | 0 | 0.0% | below | no | 0 (0.0%) | flat |
| 2022 | 358 | 392 | 344 | 96.1% | ≥95% | yes | 344 (96.1%) | projection |
| 2023 | 363 | 477 | 356 | 98.1% | ≥95% | yes | 356 (98.1%) | projection |
| 2024 | 362 | 484 | 359 | 99.2% | ≥95% | yes | 359 (99.2%) | projection |
| 2025 | 364 | 498 | 360 | 98.9% | ≥95% | yes | 360 (98.9%) | projection |
| 2026 | 365 | 526 | 362 | 99.2% | ≥95% | yes | 362 (99.2%) | projection |
| 2027 | 365 | 562 | 360 | 98.6% | ≥95% | yes | — | — |

The production-command column is `compute_adjusted_ratings --as-of` at the four cutoffs of item 3, with the local config; it is `no` wherever there is no stored projection for the season. The walk-forward reads frozen CSV copies of the same rows through ESPN ids, so its coverage differs by a few teams from the database's.

**(b)** What the 2014-2026 walk-forward "current" actually used. The prior only exists in seasons with a projection file (2020, 2022-26); in the other seven the solve is flat whatever the fade. Fade is one of four tuned constants, picked per held-out fold (leave-one-season-out over the 12 counted seasons).

| Season | Prior in the walk-forward | Tuned run1: fade | run1 projection weight in target at 3 games (α) | Fixed comparison (committed): fade | α at 3 games | Provisional rerun: fade | α at 3 games | run1 s / λ |
|---|---|---|---|---|---|---|---|---|
| 2014 | flat | 2 | — | 30 | — | 200 | — | 0.5 / 0.004 |
| 2015 | flat | 2 | — | 30 | — | 200 | — | 0.5 / 0.004 |
| 2016 | flat | 2 | — | 30 | — | 200 | — | 0.5 / 0.004 |
| 2017 | flat | 2 | — | 30 | — | 200 | — | 0.5 / 0.004 |
| 2018 | flat | 2 | — | 30 | — | 200 | — | 0.5 / 0.004 |
| 2019 | flat | 2 | — | 30 | — | 200 | — | 0.5 / 0.004 |
| 2020 | projection | 200 | 0.98 | 30 | 0.90 | flat (dropped) | — | 0.5 / 0.004 |
| 2021† | flat | 2 | — | 30 | — | 200 | — | 0.5 / 0.004 |
| 2022 | projection | 2 | 0.00 | 30 | 0.90 | 200 | 0.98 | 0.5 / 0.002 |
| 2023 | projection | 2 | 0.00 | 30 | 0.90 | 200 | 0.98 | 0.5 / 0.004 |
| 2024 | projection | 2 | 0.00 | 30 | 0.90 | 200 | 0.98 | 0.5 / 0.004 |
| 2025 | projection | 2 | 0.00 | 30 | 0.90 | 200 | 0.98 | 0.5 / 0.004 |
| 2026 | projection | 2 | 0.00 | 30 | 0.90 | 200 | 0.98 | 0.5 / 0.004 |

† 2021 is not a tuned fold (it is excluded from the counted seasons); its row shows the all-seasons pick, which is not used for any forecast of it.

α is the projection's weight inside the prior target at 3 games; the share of the *rating* that the target carries is in item 3. Run1's tuned fade is 2 games in every fold but 2020's, so for 2022-26 the tuned run's prior is flat after the second game; 2020's own season ran the broken 2020 projection (adj_em SD 25.7) at fade 200. The committed-constants comparison (fade 30) is the closest thing to the live setting. The provisional rerun (ADJ-0) used fade 200 for every fold and left 2020 flat.

2027 (the season in progress) has 562 projection rows (computed 2026-07-08) on 360 of 365 D-I teams (98.6%); the as-of solve at its cutoffs used the projection: 3 games: yes, 6 games: yes, 10 games: no such day, 15 games: no such day.

## 2. ADJ-0 tables split by prior

Same games, forecasters and fitting as ADJ-0 (`adj0_buckets`; HCA and σ fitted per forecaster per leave-one-season-out fold; games all three cover). "ours (run1)" is the 1b-3 tuned run, whose prior is flat after 2 games in 2022-26. "ours (rerun)" is the ADJ-0 provisional rerun, whose prior is the projection at fade 200 (2020 flat). Torvik and last season are the same in both. The first rows are by games played (the smaller of the two teams' counts), then November and December over all games. Δ is ours minus Torvik, ± the larger of paired game SE and season-block SE; 2014's Torvik coverage starts late.

**Seasons with no projection (flat prior whatever the fade)** (seasons 2014, 2015, 2016, 2017, 2018, 2019, 2021)

|  | Games | MAE ours (run1) | MAE ours (rerun) | MAE Torvik | MAE last | Δ MAE run1 − Torvik | Δ MAE rerun − Torvik | Brier ours (run1) | Brier ours (rerun) | Brier Torvik | Brier last |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | 1156 | 14.137 | 14.147 | 9.684 | 10.322 | +4.453 ± 0.273 | +4.464 ± 0.273 | 0.1867 | 0.1861 | 0.1239 | 0.1351 |
| 1-3 | 3380 | 10.689 | 10.739 | 9.149 | 10.070 | +1.540 ± 0.149 | +1.590 ± 0.143 | 0.1769 | 0.1769 | 0.1503 | 0.1688 |
| 4-6 | 3174 | 9.336 | 9.355 | 8.798 | 9.554 | +0.539 ± 0.072 | +0.557 ± 0.073 | 0.1750 | 0.1750 | 0.1636 | 0.1815 |
| 7-10 | 4195 | 9.219 | 9.235 | 9.000 | 9.959 | +0.219 ± 0.050 | +0.235 ± 0.056 | 0.1625 | 0.1628 | 0.1581 | 0.1785 |
| 11-15 | 5142 | 8.912 | 8.916 | 8.806 | 9.756 | +0.106 ± 0.032 | +0.110 ± 0.031 | 0.1895 | 0.1897 | 0.1881 | 0.2107 |
| 16-20 | 5318 | 8.516 | 8.517 | 8.523 | 9.571 | -0.007 ± 0.021 | -0.006 ± 0.021 | 0.1890 | 0.1891 | 0.1894 | 0.2164 |
| 21+ | 11220 | 8.547 | 8.551 | 8.545 | 9.600 | +0.003 ± 0.011 | +0.006 ± 0.011 | 0.1896 | 0.1897 | 0.1900 | 0.2167 |
| Nov (all games) | 5310 | 11.066 | 11.100 | 9.086 | 9.922 | +1.980 ± 0.123 | +2.014 ± 0.116 | 0.1778 | 0.1775 | 0.1468 | 0.1635 |
| Dec (all games) | 6317 | 9.377 | 9.400 | 9.000 | 9.949 | +0.378 ± 0.090 | +0.400 ± 0.092 | 0.1611 | 0.1614 | 0.1531 | 0.1723 |

**Seasons with a projection file** (seasons 2020, 2022, 2023, 2024, 2025, 2026)

|  | Games | MAE ours (run1) | MAE ours (rerun) | MAE Torvik | MAE last | Δ MAE run1 − Torvik | Δ MAE rerun − Torvik | Brier ours (run1) | Brier ours (rerun) | Brier Torvik | Brier last |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | 1038 | 13.924 | 12.941 | 10.055 | 10.549 | +3.869 ± 1.113 | +2.886 ± 0.483 | 0.1579 | 0.1451 | 0.1136 | 0.1204 |
| 1-3 | 3230 | 11.172 | 10.393 | 9.507 | 10.282 | +1.664 ± 0.536 | +0.886 ± 0.099 | 0.1756 | 0.1644 | 0.1488 | 0.1647 |
| 4-6 | 3204 | 10.001 | 9.720 | 9.345 | 10.312 | +0.656 ± 0.199 | +0.375 ± 0.072 | 0.1829 | 0.1807 | 0.1750 | 0.1972 |
| 7-10 | 4126 | 9.410 | 9.282 | 9.048 | 10.196 | +0.361 ± 0.104 | +0.234 ± 0.047 | 0.1708 | 0.1689 | 0.1639 | 0.1880 |
| 11-15 | 5181 | 9.139 | 9.088 | 8.979 | 10.013 | +0.160 ± 0.031 | +0.110 ± 0.025 | 0.1900 | 0.1888 | 0.1872 | 0.2117 |
| 16-20 | 5312 | 8.934 | 8.922 | 8.888 | 9.938 | +0.045 ± 0.021 | +0.034 ± 0.027 | 0.1940 | 0.1937 | 0.1936 | 0.2226 |
| 21+ | 11162 | 8.757 | 8.754 | 8.716 | 9.975 | +0.041 ± 0.014 | +0.038 ± 0.012 | 0.1918 | 0.1916 | 0.1911 | 0.2249 |
| Nov (all games) | 6899 | 11.200 | 10.579 | 9.575 | 10.365 | +1.625 ± 0.489 | +1.005 ± 0.068 | 0.1771 | 0.1691 | 0.1543 | 0.1706 |
| Dec (all games) | 5740 | 9.468 | 9.339 | 9.116 | 10.299 | +0.352 ± 0.104 | +0.223 ± 0.038 | 0.1674 | 0.1659 | 0.1618 | 0.1853 |

**…of those, 2022-26 (usable projections)** (seasons 2022, 2023, 2024, 2025, 2026)

|  | Games | MAE ours (run1) | MAE ours (rerun) | MAE Torvik | MAE last | Δ MAE run1 − Torvik | Δ MAE rerun − Torvik | Brier ours (run1) | Brier ours (rerun) | Brier Torvik | Brier last |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | 851 | 12.991 | 12.895 | 10.140 | 10.684 | +2.850 ± 0.575 | +2.754 ± 0.576 | 0.1372 | 0.1349 | 0.1082 | 0.1148 |
| 1-3 | 2689 | 10.535 | 10.247 | 9.398 | 10.249 | +1.137 ± 0.117 | +0.850 ± 0.103 | 0.1682 | 0.1646 | 0.1495 | 0.1669 |
| 4-6 | 2668 | 9.872 | 9.792 | 9.409 | 10.429 | +0.463 ± 0.082 | +0.383 ± 0.088 | 0.1827 | 0.1817 | 0.1765 | 0.1980 |
| 7-10 | 3439 | 9.308 | 9.263 | 9.045 | 10.177 | +0.263 ± 0.051 | +0.218 ± 0.051 | 0.1710 | 0.1704 | 0.1654 | 0.1893 |
| 11-15 | 4327 | 9.089 | 9.072 | 8.957 | 9.985 | +0.133 ± 0.027 | +0.116 ± 0.028 | 0.1886 | 0.1881 | 0.1865 | 0.2105 |
| 16-20 | 4436 | 8.931 | 8.927 | 8.874 | 10.026 | +0.057 ± 0.021 | +0.054 ± 0.021 | 0.1936 | 0.1932 | 0.1929 | 0.2239 |
| 21+ | 9544 | 8.801 | 8.800 | 8.765 | 10.049 | +0.036 ± 0.015 | +0.035 ± 0.014 | 0.1922 | 0.1921 | 0.1916 | 0.2261 |
| Nov (all games) | 5757 | 10.701 | 10.518 | 9.561 | 10.411 | +1.140 ± 0.074 | +0.957 ± 0.071 | 0.1705 | 0.1681 | 0.1546 | 0.1713 |
| Dec (all games) | 4802 | 9.388 | 9.346 | 9.132 | 10.331 | +0.256 ± 0.045 | +0.214 ± 0.042 | 0.1676 | 0.1669 | 0.1630 | 0.1864 |

**…and 2020 alone (the broken projection)** (seasons 2020)

|  | Games | MAE ours (run1) | MAE ours (rerun) | MAE Torvik | MAE last | Δ MAE run1 − Torvik | Δ MAE rerun − Torvik | Brier ours (run1) | Brier ours (rerun) | Brier Torvik | Brier last |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | 187 | 18.170 | 13.151 | 9.668 | 9.932 | +8.502 ± 1.068 | +3.483 ± 0.677 | 0.2518 | 0.1917 | 0.1381 | 0.1459 |
| 1-3 | 541 | 14.338 | 11.118 | 10.053 | 10.446 | +4.285 ± 0.501 | +1.065 ± 0.295 | 0.2122 | 0.1633 | 0.1454 | 0.1541 |
| 4-6 | 536 | 10.640 | 9.360 | 9.027 | 9.728 | +1.612 ± 0.292 | +0.333 ± 0.183 | 0.1834 | 0.1758 | 0.1672 | 0.1936 |
| 7-10 | 687 | 9.917 | 9.380 | 9.064 | 10.292 | +0.853 ± 0.172 | +0.316 ± 0.114 | 0.1696 | 0.1615 | 0.1563 | 0.1814 |
| 11-15 | 854 | 9.391 | 9.170 | 9.090 | 10.151 | +0.300 ± 0.102 | +0.079 ± 0.059 | 0.1967 | 0.1929 | 0.1907 | 0.2176 |
| 16-20 | 876 | 8.948 | 8.894 | 8.963 | 9.492 | -0.015 ± 0.068 | -0.069 ± 0.045 | 0.1965 | 0.1965 | 0.1974 | 0.2163 |
| 21+ | 1618 | 8.498 | 8.481 | 8.428 | 9.538 | +0.071 ± 0.039 | +0.053 ± 0.030 | 0.1889 | 0.1890 | 0.1885 | 0.2175 |
| Nov (all games) | 1142 | 13.715 | 10.890 | 9.643 | 10.133 | +4.071 ± 0.327 | +1.246 ± 0.198 | 0.2099 | 0.1741 | 0.1526 | 0.1674 |
| Dec (all games) | 938 | 9.877 | 9.302 | 9.031 | 10.137 | +0.846 ± 0.149 | +0.271 ± 0.093 | 0.1665 | 0.1605 | 0.1553 | 0.1798 |

## 3. How much of a team's rating the prior carries, live config

From the production solve itself (`compute_adjusted_ratings --as-of`, final iteration's `team_terms`): the prior term's weight in `AdjO = (Σw·AdjO_g + k·prior_off) / (Σw + k)` is `k / (Σw + k)`, with Σw the team's total game weight (possessions × recency × importance). `k` is the league-wide dynamic constant at that day. For n = 3, 6, 10, 15 the cutoff is the first game day on which the league's team-games per team reaches n, and teams with exactly n valid games on that day are pooled over seasons 2014-2027; for n = 0, teams that had played no valid game on the n = 3 day. The prior term is the same weight whether the target is the league average or a projection; the last column is the part of it that is projection (`α = max(0, 1 − n/30)` times the weight, in seasons whose solve used the projection and for teams that have one; 0 otherwise), averaged over all pooled teams.

| Valid games n | Team-days pooled | k | Σw (mean) | Prior-term weight in AdjO | range over teams | of which projection (all pooled teams) |
|---|---|---|---|---|---|---|
| 0 | 55 | 281.0 | 0 | 100.0% | 100.0-100.0% | 3.6% |
| 3 | 2093 | 280.7 | 211 | 57.1% | 50.4-70.7% | 27.6% |
| 6 | 1639 | 262.0 | 418 | 38.6% | 33.8-45.7% | 16.6% |
| 10 | 1195 | 236.7 | 693 | 25.5% | 21.5-29.4% | 8.7% |
| 15 | 1112 | 205.6 | 1033 | 16.6% | 14.3-19.0% | 4.1% |

Projection weight in the rating, only for teams that have a projection in a season whose solve used it:

| Valid games n | Teams | Projection weight in AdjO |
|---|---|---|
| 0 | 2 | 100.0% |
| 3 | 1120 | 51.5% |
| 6 | 882 | 30.9% |
| 10 | 612 | 17.0% |
| 15 | 549 | 8.3% |

The n = 0 row is small (55 team-days: teams with no valid D-I-v-D-I game by the day the league average reached 3 games), and only 2 of them have a projection, so its projection column is not representative; its prior weight is exactly 100% by construction.

Reading the first table: the prior term is large for the first handful of games whatever it points at (it is the league average in the seven seasons without a projection), and halves around 10 games; the projection's own part is smaller because α decays to zero at 30 games. A rating built from n games with no prior would carry weight 0 on the prior; this is the weight the data are being asked to overcome.

