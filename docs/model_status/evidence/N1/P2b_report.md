# N1 P2b report: recency weighting of the games, against V+d2 (r 0.25, live λ 0.004)

**Result: none of the three candidates passes the pre-registered bar. The live recency is already at the optimum of the grid; the recency matters a little (removing it costs +0.0024 MAE), and no reshaping beats it.**

| Candidate | Held-out picks | Pooled Δ MAE vs B ± SE | Seasons better | Line 1 gain | Line 2 (revised) | Line 3 totals | Result |
|---|---|---|---|---|---|---|---|
| R-exp, λ re-tuned | λ = 0.004 in all 12 folds and the all-12 pick | 0.0000 (identical to B) | — | FAIL (nothing to gain) | PASS | PASS | **FAIL** |
| R-pw, 1 for D days then linear to F at 2D | D = 20, F = 0.8 in all 12 folds and the all-12 pick | −0.0005 ± 0.0004 | 7/12 | FAIL | FAIL (games 0 bucket, +0.0001 ± 0.00004, 2.6 SE) | PASS | **FAIL** |
| R-none, no recency | — | +0.0024 ± 0.0008 (worse, 3.1 SE) | 2/12 | FAIL | FAIL (Jan +0.0046 ± 0.0015 over 2 SE; also games 0; Mar, games 11–15, 16–20, 21+ over 1 SE) | FAIL (0.943 vs 0.942) | **FAIL** |

- **R-exp.** Every fold picks λ = 0.004 from {0.001, 0.002, 0.003, 0.004, 0.006, 0.008, 0.012}; no fold sits on an end of the grid, so no widening was needed. The live constant is the nested-LOSO optimum, so R-exp is B by construction (the VR exponential path at 0.004 equals B exactly).
- **R-pw.** Every fold picks D = 20, F = 0.8 (full weight for 20 days, down to 0.8 at 40 days, 0.8 beyond), a much flatter and shorter-memory shape than the live exponential (weights at 0, 20, 40, 60, 80, 120, 200 days: 1.00, 1.00, 0.80, 0.80, 0.80, 0.80, 0.80 against 1.00, 0.92, 0.85, 0.79, 0.73, 0.62, 0.45). D = 20 was the low end of the registered grid, so the grid was widened once to D = 10 as pre-registered; D = 10 was not picked by any fold, so the pick is interior and the result is not edge-limited. The all-12 training MAE is 8.84197 against 8.84244 for the live exponential, a difference of 0.0005, about 1.2 SE. The pooled held-out gain (−0.0005 ± 0.0004) does not reach 2 SE; the "games 0" bucket is numerically 0.0001 worse and fails the revised line 2 by the letter only because its SE is tiny (the forecasts there are nearly the same).
- **R-none.** Dropping recency entirely is worse in 10 of 12 counted seasons, worst in January (+0.0046 ± 0.0015) and March (+0.0068 ± 0.0042); November is unchanged (−0.0003 ± 0.0003), which is expected: early in the season there is no age spread.
- The MAE surface is flat except in one corner: all-12 MAE is 8.8420 to 8.8492 for F ≥ 0.6, 8.844 to 8.871 for F = 0.4 and 8.844 to 9.177 for F ≤ 0.2, the bad points being short D with small F (aggressive discounting of old games).
- Tails (favourite-side bias at own predicted |margin| ≥ 25, counted seasons): B −2.628 (n 1130), R-pw −2.655 (n 1129), R-none −2.706 (n 1132). Not a bar line; no change.
- Checks: B against the P2dt run exact (0.0 max |diff|); start check 0.000050; the new `SolveInputs.recency` option with `None` equals the live path, F = 1 equals no recency, and all ages within D equals no recency (unit tests).
- No config or code default is changed (the option is off unless asked). Only the shape of the Torvik-style piecewise rule was used; no Torvik data entered.

Written by `p2b_recency` (`backend/backtesting/management/commands/p2b_recency.py`) on the local database, read-only session. The report below is the command's output unmodified.

---


Pre-registration `docs/model_status/prereg/N1_P2b_recency.md`. Code 3c91379 + uncommitted changes. Run 2026-12-19T02:35:03+00:00 to 2026-12-19T02:35:40+00:00 (37.8 s, 10 workers), local DB, read-only session.

Start check (numpy vs `compute_adjusted_ratings --as-of`, stop above 0.001): 2015 2015-01-15 0.000050; 2020 2020-02-15 0.000050; 2025 2025-03-01 0.000050.

B = V+d2 at r 0.25, live recency (exponential λ 0.004) = `('VL', 'd2', 0.25, 3, 0.5, 6.0, 90.0, 0.0)`. Each candidate is B with only the recency weighting changed; picks by nested LOSO on the other 11 counted seasons (2012, 2013, 2021 use the all-12 pick); held-out. Paired differences candidate − B; SE = larger of paired game SE and season-block SE. Line 2 is the revised line (no bucket worse by more than 2 SE, at most one worse by more than 1 SE).

Checks: B against the P2dt run, max |diff| of the day arrays 0.0e+00; the VR exponential path at λ 0.004 equals B to 0.0e+00.

## Bar summary

| Candidate | Picks (held-out folds) | Pooled Δ MAE vs B ± SE | Seasons better | Line 1 gain | Line 2 buckets | Line 3 totals | Result |
|---|---|---|---|---|---|---|---|
| R-exp (exponential, λ re-tuned) | 0.004 | +0.0000 ± 0.0000 | 0/12 | FAIL | PASS | PASS | **FAIL** |
| R-pw (piecewise: 1 for D days, linear to F at 2D) | (20.0, 0.8) | -0.0005 ± 0.0004 | 7/12 | FAIL | FAIL | PASS | **FAIL** |
| R-none (no recency) | none | +0.0024 ± 0.0008 | 2/12 | FAIL | FAIL | FAIL | **FAIL** |

# R-exp (exponential, λ re-tuned)

## Per-fold picks and training MAE

| Held-out season | Pick | Training MAE (other 11) |
|---|---|---|
| 2014 | 0.004 | 8.87877 |
| 2015 | 0.004 | 8.87473 |
| 2016 | 0.004 | 8.85715 |
| 2017 | 0.004 | 8.85319 |
| 2018 | 0.004 | 8.83867 |
| 2019 | 0.004 | 8.83509 |
| 2020 | 0.004 | 8.83939 |
| 2022 | 0.004 | 8.84769 |
| 2023 | 0.004 | 8.82763 |
| 2024 | 0.004 | 8.82335 |
| 2025 | 0.004 | 8.82332 |
| 2026 | 0.004 | 8.80996 |
| all 12 (2012, 2013, 2021) | 0.004 | 8.84244 |

Grid after widening: λ [0.001, 0.002, 0.003, 0.004, 0.006, 0.008, 0.012]
Grid edge (last round): low end 0.001 picked by no fold; high end 0.012 picked by no fold.

MAE on all 12 counted seasons by grid point: 0.001: 8.84395; 0.002: 8.84326; 0.003: 8.84275; 0.004: 8.84244; 0.006: 8.84271; 0.008: 8.84411; 0.012: 8.84982.

Weights of the all-12 pick against the live λ 0.004 at ages 0, 20, 40, 60, 80, 120, 200 days: 1.000, 0.923, 0.852, 0.787, 0.726, 0.619, 0.449 vs 1.000, 0.923, 0.852, 0.787, 0.726, 0.619, 0.449.

## Bar

1. Gain. (a) pooled Δ MAE +0.0000 vs −2 SE = -0.0000: **FAIL**. (b) Feb+Mar Δ MAE +0.0000 vs −2 SE = -0.0000, November Δ +0.0000 vs +1 SE = 0.0000: **FAIL**. Line 1: **FAIL**.
2. Buckets worse than B by more than 2 SE: none; worse by more than 1 SE: none (limit one): **PASS**. (Old line 2, any bucket over 1 SE: PASS.)
3. |totals bias| R-exp 0.942 (signed -0.942) vs B 0.942 (-0.942): **PASS**.
**R-exp against the bar: FAIL.**

## Pooled, 12 counted seasons (held-out)

Games 66970. MAE R-exp 8.8424, B 8.8424, last 9.8688. Δ MAE R-exp − B +0.0000 ± 0.0000 (game SE 0.0000, block SE 0.0000), seasons R-exp better 0/12. Brier R-exp 0.1775, B 0.1775; Δ +0.00000 ± 0.00000. Totals bias R-exp -0.942, B -0.942; totals MAE 13.734 vs 13.734.

Feb+Mar: Δ MAE +0.0000 ± 0.0000 on 24142 games.

## Per season (2012, 2013, 2021 apart)

| Season | Games | MAE R-exp | MAE B | MAE last | Δ MAE R-exp − B ± SE | Δ MAE R-exp − last ± SE | Brier R-exp | Brier B | Δ Brier R-exp − B |
|---|---|---|---|---|---|---|---|---|---|
| 2012 | 5290 | 8.518 | 8.518 | 9.668 | +0.000 ± 0.000 | -1.159 ± 0.063 | 0.1673 | 0.1673 | +0.0000 ± 0.0000 |
| 2013 | 5384 | 8.661 | 8.661 | 9.626 | +0.000 ± 0.000 | -0.970 ± 0.062 | 0.1734 | 0.1734 | +0.0000 ± 0.0000 |
| 2014 | 5508 | 8.437 | 8.437 | 9.300 | +0.000 ± 0.000 | -0.871 ± 0.059 | 0.1733 | 0.1733 | +0.0000 ± 0.0000 |
| 2015 | 5499 | 8.481 | 8.481 | 9.411 | +0.000 ± 0.000 | -0.930 ± 0.058 | 0.1747 | 0.1747 | +0.0000 ± 0.0000 |
| 2016 | 5516 | 8.679 | 8.679 | 9.738 | +0.000 ± 0.000 | -1.060 ± 0.063 | 0.1744 | 0.1744 | +0.0000 ± 0.0000 |
| 2017 | 5527 | 8.723 | 8.723 | 9.739 | +0.000 ± 0.000 | -1.016 ± 0.062 | 0.1760 | 0.1760 | +0.0000 ± 0.0000 |
| 2018 | 5540 | 8.884 | 8.884 | 9.991 | +0.000 ± 0.000 | -1.106 ± 0.064 | 0.1739 | 0.1739 | +0.0000 ± 0.0000 |
| 2019 | 5603 | 8.923 | 8.923 | 9.757 | +0.000 ± 0.000 | -0.841 ± 0.060 | 0.1776 | 0.1776 | +0.0000 ± 0.0000 |
| 2020 | 5329 | 8.878 | 8.878 | 9.849 | +0.000 ± 0.000 | -0.973 ± 0.063 | 0.1778 | 0.1778 | +0.0000 ± 0.0000 |
| 2021 | 3949 | 9.297 | 9.297 | 9.928 | +0.000 ± 0.000 | -0.641 ± 0.069 | 0.1871 | 0.1871 | +0.0000 ± 0.0000 |
| 2022 | 5486 | 8.784 | 8.784 | 9.803 | +0.000 ± 0.000 | -1.027 ± 0.064 | 0.1791 | 0.1791 | +0.0000 ± 0.0000 |
| 2023 | 5721 | 9.001 | 9.001 | 9.940 | +0.000 ± 0.000 | -0.909 ± 0.063 | 0.1847 | 0.1847 | +0.0000 ± 0.0000 |
| 2024 | 5726 | 9.047 | 9.047 | 10.176 | +0.000 ± 0.000 | -1.141 ± 0.064 | 0.1826 | 0.1826 | +0.0000 ± 0.0000 |
| 2025 | 5764 | 9.045 | 9.045 | 10.191 | +0.000 ± 0.000 | -1.141 ± 0.063 | 0.1770 | 0.1770 | +0.0000 ± 0.0000 |
| 2026 | 5751 | 9.188 | 9.188 | 10.472 | +0.000 ± 0.000 | -1.289 ± 0.068 | 0.1788 | 0.1788 | +0.0000 ± 0.0000 |

## By games played

| Bin | Games | MAE R-exp | MAE B | MAE last | Δ MAE R-exp − B ± SE | Δ MAE R-exp − last ± SE | Brier R-exp | Brier B | Δ Brier R-exp − B |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 2192 | 10.158 | 10.158 | 10.236 | +0.000 ± 0.000 | -0.127 ± 0.085 | 0.1251 | 0.1251 | +0.0000 ± 0.0000 |
| 1-3 | 6646 | 9.552 | 9.552 | 10.106 | +0.000 ± 0.000 | -0.563 ± 0.043 | 0.1546 | 0.1546 | +0.0000 ± 0.0000 |
| 4-6 | 6487 | 9.090 | 9.090 | 9.923 | +0.000 ± 0.000 | -0.832 ± 0.052 | 0.1689 | 0.1689 | +0.0000 ± 0.0000 |
| 7-10 | 8381 | 8.930 | 8.930 | 10.029 | +0.000 ± 0.000 | -1.092 ± 0.065 | 0.1597 | 0.1597 | +0.0000 ± 0.0000 |
| 11-15 | 10451 | 8.749 | 8.749 | 9.832 | +0.000 ± 0.000 | -1.082 ± 0.047 | 0.1849 | 0.1849 | +0.0000 ± 0.0000 |
| 16-20 | 10635 | 8.579 | 8.579 | 9.711 | +0.000 ± 0.000 | -1.137 ± 0.054 | 0.1896 | 0.1896 | +0.0000 ± 0.0000 |
| 21+ | 22178 | 8.565 | 8.565 | 9.779 | +0.000 ± 0.000 | -1.207 ± 0.066 | 0.1896 | 0.1896 | +0.0000 ± 0.0000 |

## By month

| Month | Games | MAE R-exp | MAE B | MAE last | Δ MAE R-exp − B ± SE | Δ MAE R-exp − last ± SE | Brier R-exp | Brier B | Δ Brier R-exp − B |
|---|---|---|---|---|---|---|---|---|---|
| Nov | 13196 | 9.536 | 9.536 | 10.101 | +0.000 ± 0.000 | -0.576 ± 0.033 | 0.1558 | 0.1558 | +0.0000 ± 0.0000 |
| Dec | 12279 | 8.968 | 8.968 | 10.036 | +0.000 ± 0.000 | -1.065 ± 0.069 | 0.1578 | 0.1578 | +0.0000 ± 0.0000 |
| Jan | 17273 | 8.608 | 8.608 | 9.693 | +0.000 ± 0.000 | -1.087 ± 0.039 | 0.1917 | 0.1917 | +0.0000 ± 0.0000 |
| Feb | 16366 | 8.570 | 8.570 | 9.796 | +0.000 ± 0.000 | -1.222 ± 0.065 | 0.1891 | 0.1891 | +0.0000 ± 0.0000 |
| Mar | 7776 | 8.568 | 8.568 | 9.759 | +0.000 ± 0.000 | -1.184 ± 0.072 | 0.1894 | 0.1894 | +0.0000 ± 0.0000 |
| Apr | 80 | 8.283 | 8.283 | 9.678 | +0.000 ± 0.000 | -1.395 ± 0.602 | 0.2052 | 0.2052 | +0.0000 ± 0.0000 |

## By predicted margin (B's prediction selects the games)

| V-predicted |margin| | Games | MAE R-exp | MAE V | Δ MAE R-exp − V ± SE |
|---|---|---|---|---|
| 0–5 | 28382 | 8.848 | 8.848 | +0.000 ± 0.000 |
| 5–10 | 20068 | 8.600 | 8.600 | +0.000 ± 0.000 |
| 10–15 | 10626 | 8.732 | 8.732 | +0.000 ± 0.000 |
| 15–20 | 4730 | 9.221 | 9.221 | +0.000 ± 0.000 |
| 20–25 | 2034 | 10.042 | 10.042 | +0.000 ± 0.000 |
| ≥25 | 1130 | 10.318 | 10.318 | +0.000 ± 0.000 |

## Tail bias (candidate against B)

| Predicted |margin| ≥ | Run | Games | MAE | Favourite-side bias (m − actual, in favourite's direction) | Mean predicted | Mean actual (favourite side) |
|---|---|---|---|---|---|---|
| 20 | V | 3164 | 10.141 | -2.429 | 24.55 | 26.97 |
| 20 | R-exp | 3164 | 10.141 | -2.429 | 24.55 | 26.97 |
| 25 | V | 1130 | 10.318 | -2.628 | 28.88 | 31.51 |
| 25 | R-exp | 1130 | 10.318 | -2.628 | 28.88 | 31.51 |
| 30 | V | 333 | 10.029 | -2.174 | 33.20 | 35.37 |
| 30 | R-exp | 333 | 10.029 | -2.174 | 33.20 | 35.37 |

On the games V predicts at ≥ threshold (same games for both runs):

| ≥ | Games | MAE V | MAE R-exp | Bias V | Bias R-exp (R-exp margin, same games) |
|---|---|---|---|---|---|
| 20 | 3164 | 10.141 | 10.141 | -2.429 | -2.429 |
| 25 | 1130 | 10.318 | 10.318 | -2.628 | -2.628 |
| 30 | 333 | 10.029 | 10.029 | -2.174 | -2.174 |


# R-pw (piecewise: 1 for D days, linear to F at 2D)

## Per-fold picks and training MAE

| Held-out season | Pick | Training MAE (other 11) |
|---|---|---|
| 2014 | (20.0, 0.8) | 8.87825 |
| 2015 | (20.0, 0.8) | 8.87442 |
| 2016 | (20.0, 0.8) | 8.85670 |
| 2017 | (20.0, 0.8) | 8.85272 |
| 2018 | (20.0, 0.8) | 8.83818 |
| 2019 | (20.0, 0.8) | 8.83483 |
| 2020 | (20.0, 0.8) | 8.83905 |
| 2022 | (20.0, 0.8) | 8.84712 |
| 2023 | (20.0, 0.8) | 8.82726 |
| 2024 | (20.0, 0.8) | 8.82271 |
| 2025 | (20.0, 0.8) | 8.82272 |
| 2026 | (20.0, 0.8) | 8.80940 |
| all 12 (2012, 2013, 2021) | (20.0, 0.8) | 8.84197 |

Grid after widening: D [10.0, 20.0, 30.0, 40.0, 60.0, 80.0, 120.0], F [0, 0.2, 0.4, 0.6, 0.8, 1.0]
Grid edge (last round): low end 10.0 picked by no fold; high end 120.0 picked by no fold.

MAE on all 12 counted seasons by grid point: (10.0, 0.0): 9.17694; (10.0, 0.2): 8.93648; (10.0, 0.4): 8.87122; (10.0, 0.6): 8.84924; (10.0, 0.8): 8.84367; (10.0, 1.0): 8.84480; (20.0, 0.0): 8.97578; (20.0, 0.2): 8.88649; (20.0, 0.4): 8.85450; (20.0, 0.6): 8.84325; (20.0, 0.8): 8.84197; (20.0, 1.0): 8.84480; (30.0, 0.0): 8.90397; (30.0, 0.2): 8.86574; (30.0, 0.4): 8.84934; (30.0, 0.6): 8.84301; (30.0, 0.8): 8.84251; (30.0, 1.0): 8.84480; (40.0, 0.0): 8.87427; (40.0, 0.2): 8.85591; (40.0, 0.4): 8.84749; (40.0, 0.6): 8.84397; (40.0, 0.8): 8.84353; (40.0, 1.0): 8.84480; (60.0, 0.0): 8.84882; (60.0, 0.2): 8.84614; (60.0, 0.4): 8.84482; (60.0, 0.6): 8.84433; (60.0, 0.8): 8.84437; (60.0, 1.0): 8.84480; (80.0, 0.0): 8.84451; (80.0, 0.2): 8.84443; (80.0, 0.4): 8.84444; (80.0, 0.6): 8.84451; (80.0, 0.8): 8.84464; (80.0, 1.0): 8.84480; (120.0, 0.0): 8.84477; (120.0, 0.2): 8.84478; (120.0, 0.4): 8.84478; (120.0, 0.6): 8.84479; (120.0, 0.8): 8.84480; (120.0, 1.0): 8.84480.

Weights of the all-12 pick against the live λ 0.004 at ages 0, 20, 40, 60, 80, 120, 200 days: 1.000, 1.000, 0.800, 0.800, 0.800, 0.800, 0.800 vs 1.000, 0.923, 0.852, 0.787, 0.726, 0.619, 0.449.

## Bar

1. Gain. (a) pooled Δ MAE -0.0005 vs −2 SE = -0.0008: **FAIL**. (b) Feb+Mar Δ MAE -0.0003 vs −2 SE = -0.0018, November Δ -0.0002 vs +1 SE = 0.0003: **FAIL**. Line 1: **FAIL**.
2. Buckets worse than B by more than 2 SE: [{'bucket': 'games 0', 'd_mae': 9.548143234824263e-05, 'se': 3.675333394454833e-05}]; worse by more than 1 SE: [{'bucket': 'games 0', 'd_mae': 9.548143234824263e-05, 'se': 3.675333394454833e-05}] (limit one): **FAIL**. (Old line 2, any bucket over 1 SE: FAIL.)
3. |totals bias| R-pw 0.940 (signed -0.940) vs B 0.942 (-0.942): **PASS**.
**R-pw against the bar: FAIL.**

## Pooled, 12 counted seasons (held-out)

Games 66970. MAE R-pw 8.8420, B 8.8424, last 9.8688. Δ MAE R-pw − B -0.0005 ± 0.0004 (game SE 0.0004, block SE 0.0004), seasons R-pw better 7/12. Brier R-pw 0.1775, B 0.1775; Δ -0.00001 ± 0.00001. Totals bias R-pw -0.940, B -0.942; totals MAE 13.735 vs 13.734.

Feb+Mar: Δ MAE -0.0003 ± 0.0009 on 24142 games.

## Per season (2012, 2013, 2021 apart)

| Season | Games | MAE R-pw | MAE B | MAE last | Δ MAE R-pw − B ± SE | Δ MAE R-pw − last ± SE | Brier R-pw | Brier B | Δ Brier R-pw − B |
|---|---|---|---|---|---|---|---|---|---|
| 2012 | 5290 | 8.522 | 8.518 | 9.668 | +0.004 ± 0.001 | -1.155 ± 0.063 | 0.1674 | 0.1673 | +0.0001 ± 0.0000 |
| 2013 | 5384 | 8.661 | 8.661 | 9.626 | +0.000 ± 0.001 | -0.969 ± 0.062 | 0.1734 | 0.1734 | +0.0000 ± 0.0000 |
| 2014 | 5508 | 8.437 | 8.437 | 9.300 | +0.000 ± 0.001 | -0.870 ± 0.059 | 0.1733 | 0.1733 | +0.0000 ± 0.0000 |
| 2015 | 5499 | 8.479 | 8.481 | 9.411 | -0.002 ± 0.001 | -0.932 ± 0.058 | 0.1747 | 0.1747 | -0.0000 ± 0.0000 |
| 2016 | 5516 | 8.678 | 8.679 | 9.738 | -0.001 ± 0.001 | -1.060 ± 0.063 | 0.1744 | 0.1744 | -0.0000 ± 0.0000 |
| 2017 | 5527 | 8.722 | 8.723 | 9.739 | -0.000 ± 0.001 | -1.016 ± 0.062 | 0.1759 | 0.1760 | -0.0000 ± 0.0000 |
| 2018 | 5540 | 8.884 | 8.884 | 9.991 | -0.000 ± 0.001 | -1.106 ± 0.064 | 0.1739 | 0.1739 | -0.0000 ± 0.0000 |
| 2019 | 5603 | 8.920 | 8.923 | 9.757 | -0.003 ± 0.001 | -0.843 ± 0.060 | 0.1775 | 0.1776 | -0.0001 ± 0.0000 |
| 2020 | 5329 | 8.876 | 8.878 | 9.849 | -0.002 ± 0.001 | -0.975 ± 0.063 | 0.1778 | 0.1778 | -0.0000 ± 0.0000 |
| 2021 | 3949 | 9.296 | 9.297 | 9.928 | -0.001 ± 0.001 | -0.642 ± 0.069 | 0.1871 | 0.1871 | +0.0000 ± 0.0000 |
| 2022 | 5486 | 8.784 | 8.784 | 9.803 | +0.001 ± 0.001 | -1.027 ± 0.064 | 0.1791 | 0.1791 | +0.0000 ± 0.0000 |
| 2023 | 5721 | 8.999 | 9.001 | 9.940 | -0.001 ± 0.001 | -0.911 ± 0.063 | 0.1847 | 0.1847 | -0.0000 ± 0.0000 |
| 2024 | 5726 | 9.048 | 9.047 | 10.176 | +0.001 ± 0.001 | -1.139 ± 0.063 | 0.1826 | 0.1826 | +0.0000 ± 0.0000 |
| 2025 | 5764 | 9.046 | 9.045 | 10.191 | +0.001 ± 0.002 | -1.140 ± 0.063 | 0.1770 | 0.1770 | +0.0000 ± 0.0000 |
| 2026 | 5751 | 9.189 | 9.188 | 10.472 | +0.001 ± 0.001 | -1.288 ± 0.068 | 0.1787 | 0.1788 | -0.0000 ± 0.0000 |

## By games played

| Bin | Games | MAE R-pw | MAE B | MAE last | Δ MAE R-pw − B ± SE | Δ MAE R-pw − last ± SE | Brier R-pw | Brier B | Δ Brier R-pw − B |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 2192 | 10.158 | 10.158 | 10.236 | +0.000 ± 0.000 | -0.127 ± 0.085 | 0.1251 | 0.1251 | +0.0000 ± 0.0000 |
| 1-3 | 6646 | 9.551 | 9.552 | 10.106 | -0.001 ± 0.000 | -0.563 ± 0.043 | 0.1546 | 0.1546 | -0.0000 ± 0.0000 |
| 4-6 | 6487 | 9.090 | 9.090 | 9.923 | +0.000 ± 0.001 | -0.832 ± 0.051 | 0.1688 | 0.1689 | -0.0000 ± 0.0000 |
| 7-10 | 8381 | 8.929 | 8.930 | 10.028 | -0.001 ± 0.001 | -1.093 ± 0.065 | 0.1597 | 0.1597 | -0.0000 ± 0.0000 |
| 11-15 | 10451 | 8.748 | 8.749 | 9.832 | -0.001 ± 0.001 | -1.083 ± 0.047 | 0.1849 | 0.1849 | -0.0000 ± 0.0000 |
| 16-20 | 10635 | 8.578 | 8.579 | 9.711 | -0.001 ± 0.001 | -1.138 ± 0.054 | 0.1896 | 0.1896 | -0.0000 ± 0.0000 |
| 21+ | 22178 | 8.565 | 8.565 | 9.779 | -0.000 ± 0.001 | -1.207 ± 0.066 | 0.1896 | 0.1896 | +0.0000 ± 0.0000 |

## By month

| Month | Games | MAE R-pw | MAE B | MAE last | Δ MAE R-pw − B ± SE | Δ MAE R-pw − last ± SE | Brier R-pw | Brier B | Δ Brier R-pw − B |
|---|---|---|---|---|---|---|---|---|---|
| Nov | 13196 | 9.536 | 9.536 | 10.101 | -0.000 ± 0.000 | -0.576 ± 0.033 | 0.1558 | 0.1558 | -0.0000 ± 0.0000 |
| Dec | 12279 | 8.966 | 8.968 | 10.036 | -0.001 ± 0.001 | -1.066 ± 0.068 | 0.1578 | 0.1578 | -0.0000 ± 0.0000 |
| Jan | 17273 | 8.608 | 8.608 | 9.693 | -0.000 ± 0.001 | -1.087 ± 0.039 | 0.1917 | 0.1917 | -0.0000 ± 0.0000 |
| Feb | 16366 | 8.569 | 8.570 | 9.796 | -0.001 ± 0.001 | -1.223 ± 0.065 | 0.1891 | 0.1891 | +0.0000 ± 0.0000 |
| Mar | 7776 | 8.569 | 8.568 | 9.759 | +0.001 ± 0.002 | -1.183 ± 0.071 | 0.1894 | 0.1894 | +0.0000 ± 0.0001 |
| Apr | 80 | 8.290 | 8.283 | 9.678 | +0.007 ± 0.029 | -1.388 ± 0.601 | 0.2049 | 0.2052 | -0.0004 ± 0.0010 |

## By predicted margin (B's prediction selects the games)

| V-predicted |margin| | Games | MAE R-pw | MAE V | Δ MAE R-pw − V ± SE |
|---|---|---|---|---|
| 0–5 | 28382 | 8.847 | 8.848 | -0.001 ± 0.001 |
| 5–10 | 20068 | 8.600 | 8.600 | +0.000 ± 0.001 |
| 10–15 | 10626 | 8.730 | 8.732 | -0.002 ± 0.001 |
| 15–20 | 4730 | 9.222 | 9.221 | +0.001 ± 0.001 |
| 20–25 | 2034 | 10.042 | 10.042 | +0.000 ± 0.002 |
| ≥25 | 1130 | 10.322 | 10.318 | +0.004 ± 0.002 |

## Tail bias (candidate against B)

| Predicted |margin| ≥ | Run | Games | MAE | Favourite-side bias (m − actual, in favourite's direction) | Mean predicted | Mean actual (favourite side) |
|---|---|---|---|---|---|---|
| 20 | V | 3164 | 10.141 | -2.429 | 24.55 | 26.97 |
| 20 | R-pw | 3157 | 10.148 | -2.448 | 24.55 | 27.00 |
| 25 | V | 1130 | 10.318 | -2.628 | 28.88 | 31.51 |
| 25 | R-pw | 1129 | 10.322 | -2.655 | 28.88 | 31.54 |
| 30 | V | 333 | 10.029 | -2.174 | 33.20 | 35.37 |
| 30 | R-pw | 332 | 10.048 | -2.170 | 33.20 | 35.37 |

On the games V predicts at ≥ threshold (same games for both runs):

| ≥ | Games | MAE V | MAE R-pw | Bias V | Bias R-pw (R-pw margin, same games) |
|---|---|---|---|---|---|
| 20 | 3164 | 10.141 | 10.142 | -2.429 | -2.430 |
| 25 | 1130 | 10.318 | 10.322 | -2.628 | -2.631 |
| 30 | 333 | 10.029 | 10.036 | -2.174 | -2.181 |


# R-none (no recency)

## Bar

1. Gain. (a) pooled Δ MAE +0.0024 vs −2 SE = -0.0015: **FAIL**. (b) Feb+Mar Δ MAE +0.0032 vs −2 SE = -0.0041, November Δ -0.0003 vs +1 SE = 0.0003: **FAIL**. Line 1: **FAIL**.
2. Buckets worse than B by more than 2 SE: [{'bucket': 'month Jan', 'd_mae': 0.004591762095060508, 'se': 0.00154466510063564}, {'bucket': 'games 0', 'd_mae': 9.548143234824263e-05, 'se': 3.675333394454833e-05}]; worse by more than 1 SE: [{'bucket': 'month Jan', 'd_mae': 0.004591762095060508, 'se': 0.00154466510063564}, {'bucket': 'month Mar', 'd_mae': 0.006755350076755387, 'se': 0.004226446252661837}, {'bucket': 'games 0', 'd_mae': 9.548143234824263e-05, 'se': 3.675333394454833e-05}, {'bucket': 'games 11-15', 'd_mae': 0.0029169523525376146, 'se': 0.001976761732672921}, {'bucket': 'games 16-20', 'd_mae': 0.0043957431903296, 'se': 0.0024091738793040013}, {'bucket': 'games 21+', 'd_mae': 0.003928205414976261, 'se': 0.0025413984225338836}] (limit one): **FAIL**. (Old line 2, any bucket over 1 SE: FAIL.)
3. |totals bias| R-none 0.943 (signed -0.943) vs B 0.942 (-0.942): **FAIL**.
**R-none against the bar: FAIL.**

## Pooled, 12 counted seasons (held-out)

Games 66970. MAE R-none 8.8448, B 8.8424, last 9.8687. Δ MAE R-none − B +0.0024 ± 0.0008 (game SE 0.0008, block SE 0.0007), seasons R-none better 2/12. Brier R-none 0.1776, B 0.1775; Δ +0.00009 ± 0.00002. Totals bias R-none -0.943, B -0.942; totals MAE 13.744 vs 13.734.

Feb+Mar: Δ MAE +0.0032 ± 0.0021 on 24142 games.

## Per season (2012, 2013, 2021 apart)

| Season | Games | MAE R-none | MAE B | MAE last | Δ MAE R-none − B ± SE | Δ MAE R-none − last ± SE | Brier R-none | Brier B | Δ Brier R-none − B |
|---|---|---|---|---|---|---|---|---|---|
| 2012 | 5290 | 8.523 | 8.518 | 9.668 | +0.005 ± 0.002 | -1.154 ± 0.063 | 0.1675 | 0.1673 | +0.0002 ± 0.0001 |
| 2013 | 5384 | 8.662 | 8.661 | 9.626 | +0.002 ± 0.003 | -0.968 ± 0.062 | 0.1735 | 0.1734 | +0.0001 ± 0.0001 |
| 2014 | 5508 | 8.441 | 8.437 | 9.299 | +0.004 ± 0.003 | -0.866 ± 0.059 | 0.1734 | 0.1733 | +0.0001 ± 0.0001 |
| 2015 | 5499 | 8.482 | 8.481 | 9.411 | +0.001 ± 0.002 | -0.929 ± 0.058 | 0.1747 | 0.1747 | -0.0000 ± 0.0001 |
| 2016 | 5516 | 8.680 | 8.679 | 9.738 | +0.002 ± 0.003 | -1.058 ± 0.063 | 0.1745 | 0.1744 | +0.0001 ± 0.0001 |
| 2017 | 5527 | 8.725 | 8.723 | 9.739 | +0.002 ± 0.003 | -1.014 ± 0.062 | 0.1761 | 0.1760 | +0.0001 ± 0.0001 |
| 2018 | 5540 | 8.884 | 8.884 | 9.990 | -0.000 ± 0.002 | -1.106 ± 0.064 | 0.1740 | 0.1739 | +0.0001 ± 0.0001 |
| 2019 | 5603 | 8.923 | 8.923 | 9.757 | +0.000 ± 0.003 | -0.840 ± 0.060 | 0.1776 | 0.1776 | -0.0000 ± 0.0001 |
| 2020 | 5329 | 8.877 | 8.878 | 9.849 | -0.001 ± 0.003 | -0.973 ± 0.063 | 0.1778 | 0.1778 | +0.0001 ± 0.0001 |
| 2021 | 3949 | 9.296 | 9.297 | 9.927 | -0.001 ± 0.003 | -0.641 ± 0.069 | 0.1871 | 0.1871 | +0.0000 ± 0.0001 |
| 2022 | 5486 | 8.792 | 8.784 | 9.802 | +0.009 ± 0.003 | -1.018 ± 0.064 | 0.1793 | 0.1791 | +0.0003 ± 0.0001 |
| 2023 | 5721 | 9.002 | 9.001 | 9.940 | +0.002 ± 0.003 | -0.908 ± 0.063 | 0.1848 | 0.1847 | +0.0001 ± 0.0001 |
| 2024 | 5726 | 9.049 | 9.047 | 10.176 | +0.002 ± 0.003 | -1.138 ± 0.063 | 0.1827 | 0.1826 | +0.0001 ± 0.0001 |
| 2025 | 5764 | 9.049 | 9.045 | 10.191 | +0.003 ± 0.003 | -1.138 ± 0.063 | 0.1772 | 0.1770 | +0.0002 ± 0.0001 |
| 2026 | 5751 | 9.193 | 9.188 | 10.472 | +0.005 ± 0.003 | -1.284 ± 0.068 | 0.1788 | 0.1788 | +0.0001 ± 0.0001 |

## By games played

| Bin | Games | MAE R-none | MAE B | MAE last | Δ MAE R-none − B ± SE | Δ MAE R-none − last ± SE | Brier R-none | Brier B | Δ Brier R-none − B |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 2192 | 10.158 | 10.158 | 10.236 | +0.000 ± 0.000 | -0.127 ± 0.085 | 0.1251 | 0.1251 | +0.0000 ± 0.0000 |
| 1-3 | 6646 | 9.551 | 9.552 | 10.106 | -0.001 ± 0.000 | -0.563 ± 0.043 | 0.1546 | 0.1546 | -0.0000 ± 0.0000 |
| 4-6 | 6487 | 9.089 | 9.090 | 9.923 | -0.001 ± 0.001 | -0.833 ± 0.052 | 0.1688 | 0.1689 | -0.0000 ± 0.0000 |
| 7-10 | 8381 | 8.930 | 8.930 | 10.029 | +0.000 ± 0.001 | -1.092 ± 0.065 | 0.1598 | 0.1597 | +0.0000 ± 0.0000 |
| 11-15 | 10451 | 8.752 | 8.749 | 9.832 | +0.003 ± 0.002 | -1.079 ± 0.047 | 0.1850 | 0.1849 | +0.0001 ± 0.0000 |
| 16-20 | 10635 | 8.583 | 8.579 | 9.711 | +0.004 ± 0.002 | -1.133 ± 0.054 | 0.1897 | 0.1896 | +0.0002 ± 0.0001 |
| 21+ | 22178 | 8.569 | 8.565 | 9.778 | +0.004 ± 0.003 | -1.203 ± 0.065 | 0.1897 | 0.1896 | +0.0001 ± 0.0001 |

## By month

| Month | Games | MAE R-none | MAE B | MAE last | Δ MAE R-none − B ± SE | Δ MAE R-none − last ± SE | Brier R-none | Brier B | Δ Brier R-none − B |
|---|---|---|---|---|---|---|---|---|---|
| Nov | 13196 | 9.536 | 9.536 | 10.101 | -0.000 ± 0.000 | -0.576 ± 0.033 | 0.1558 | 0.1558 | -0.0000 ± 0.0000 |
| Dec | 12279 | 8.968 | 8.968 | 10.036 | +0.000 ± 0.001 | -1.064 ± 0.069 | 0.1578 | 0.1578 | +0.0000 ± 0.0000 |
| Jan | 17273 | 8.613 | 8.608 | 9.693 | +0.005 ± 0.002 | -1.082 ± 0.039 | 0.1919 | 0.1917 | +0.0002 ± 0.0000 |
| Feb | 16366 | 8.571 | 8.570 | 9.796 | +0.002 ± 0.002 | -1.220 ± 0.065 | 0.1892 | 0.1891 | +0.0001 ± 0.0001 |
| Mar | 7776 | 8.575 | 8.568 | 9.759 | +0.007 ± 0.004 | -1.177 ± 0.071 | 0.1895 | 0.1894 | +0.0001 ± 0.0001 |
| Apr | 80 | 8.283 | 8.283 | 9.678 | +0.000 ± 0.045 | -1.395 ± 0.600 | 0.2048 | 0.2052 | -0.0005 ± 0.0015 |

## By predicted margin (B's prediction selects the games)

| V-predicted |margin| | Games | MAE R-none | MAE V | Δ MAE R-none − V ± SE |
|---|---|---|---|---|
| 0–5 | 28382 | 8.852 | 8.848 | +0.004 ± 0.001 |
| 5–10 | 20068 | 8.601 | 8.600 | +0.001 ± 0.001 |
| 10–15 | 10626 | 8.731 | 8.732 | -0.000 ± 0.002 |
| 15–20 | 4730 | 9.224 | 9.221 | +0.003 ± 0.002 |
| 20–25 | 2034 | 10.040 | 10.042 | -0.002 ± 0.003 |
| ≥25 | 1130 | 10.320 | 10.318 | +0.002 ± 0.004 |

## Tail bias (candidate against B)

| Predicted |margin| ≥ | Run | Games | MAE | Favourite-side bias (m − actual, in favourite's direction) | Mean predicted | Mean actual (favourite side) |
|---|---|---|---|---|---|---|
| 20 | V | 3164 | 10.141 | -2.429 | 24.55 | 26.97 |
| 20 | R-none | 3166 | 10.146 | -2.483 | 24.55 | 27.03 |
| 25 | V | 1130 | 10.318 | -2.628 | 28.88 | 31.51 |
| 25 | R-none | 1132 | 10.306 | -2.706 | 28.89 | 31.59 |
| 30 | V | 333 | 10.029 | -2.174 | 33.20 | 35.37 |
| 30 | R-none | 334 | 10.083 | -2.080 | 33.20 | 35.28 |

On the games V predicts at ≥ threshold (same games for both runs):

| ≥ | Games | MAE V | MAE R-none | Bias V | Bias R-none (R-none margin, same games) |
|---|---|---|---|---|---|
| 20 | 3164 | 10.141 | 10.140 | -2.429 | -2.423 |
| 25 | 1130 | 10.318 | 10.320 | -2.628 | -2.620 |
| 30 | 333 | 10.029 | 10.029 | -2.174 | -2.166 |

