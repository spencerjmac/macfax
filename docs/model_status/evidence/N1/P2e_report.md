# N1 P2e report: game weighting in the solver, against V+d2 (r 0.25, possession-weighted)

**Result: neither candidate passes the pre-registered bar, and neither moves the forecast.** Possession weighting stays.

| Candidate | Pooled Δ MAE vs B ± SE | Seasons better | Line 1 gain | Line 2 (revised) | Line 3 totals | Result |
|---|---|---|---|---|---|---|
| G-sqrt, weight ∝ √possessions | +0.0001 ± 0.0003 (8.8425 vs 8.8424) | 4/12 | FAIL | FAIL (games 1–3 +0.0036 ± 0.0014, 2.6 SE; November +0.0020 ± 0.0011 over 1 SE) | FAIL (|bias| 1.003 vs 0.942) | **FAIL** |
| G-equal, every game equal | +0.0007 ± 0.0007 (8.8431) | 2/12 | FAIL | FAIL (games 1–3 +0.0077 ± 0.0027, 2.9 SE; November +0.0044 ± 0.0022 over 1 SE) | FAIL (|bias| 1.064 vs 0.942) | **FAIL** |

- Size of the change: possession weights have a coefficient of variation of only 0.082 (√ 0.041, equal 0), so the weighting is a small lever. On the last forecast day of 2026 the AdjEM correlation with B is 0.99998 (sqrt) and 0.99991 (equal), mean |ΔAdjEM| 0.07 and 0.14, max 0.25 and 0.51.
- Early games are where it shows: both candidates are worse in November and in the games-played 1–3 bucket (the early-season games where one long overtime or a fast game is a large share of a team's total weight), and slightly better in February and March (G-sqrt Feb+Mar −0.0009 ± 0.0005), which is not enough for line 1(b) because November is worse by more than 1 SE.
- Totals bias gets worse (−1.003 and −1.064 against −0.942): the weights shift the league-level efficiency used in the neutral totals.
- Tails (favourite-side bias at own predicted ≥ 25, counted seasons): B −2.628 (n 1130), G-sqrt −2.625 (n 1127), G-equal −2.725 (n 1122). No change.
- Checks: B against the P2b run exact (0.0 max |diff|); start check 0.000050; e = 1 reproduces the live solve, constant possessions make every e equal, and the weight base is 0 where possessions ≤ 0 (unit tests).
- No config or code default is changed: `SolveInputs.weight_exp` is off unless asked.

Written by `p2e_weights` (`backend/backtesting/management/commands/p2e_weights.py`) on the local database, read-only session. The report below is the command's output unmodified.

---


Pre-registration `docs/model_status/prereg/N1_P2e_weights.md`. Code 2d7c84b + uncommitted changes. Run 2026-12-19T02:46:24+00:00 to 2026-12-19T02:47:29+00:00 (65.0 s, 10 workers), local DB, read-only session.

Start check (numpy vs `compute_adjusted_ratings --as-of`, stop above 0.001): 2015 2015-01-15 0.000050; 2020 2020-02-15 0.000050; 2025 2025-03-01 0.000050.

B = V+d2 at r 0.25, possession-weighted = `('VL', 'd2', 0.25, 3, 0.5, 6.0, 90.0, 0.0)`. Candidates: game weight base avg_pace·(poss/avg_pace)^e with e = 0.5 (G-sqrt) and e = 0 (G-equal); nothing tuned. Paired differences candidate − B; SE = larger of paired game SE and season-block SE. Line 2 is the revised line (no bucket worse by more than 2 SE, at most one by more than 1 SE).

Checks: B against the P2b run, max |diff| of the day arrays 0.0e+00.

Size of the change on the last forecast day of 2026 (2026-04-05): weights' coefficient of variation: possessions 0.082, √possessions 0.041, equal 0. AdjEM against B: G-sqrt correlation 0.99998, mean |Δ| 0.071, max |Δ| 0.254; G-equal correlation 0.99991, mean |Δ| 0.141, max |Δ| 0.511.

## Bar summary

| Candidate | Pooled Δ MAE vs B ± SE | Seasons better | Line 1 gain | Line 2 buckets | Line 3 totals | Result |
|---|---|---|---|---|---|---|
| G-sqrt (weight ∝ √possessions) | +0.0001 ± 0.0003 | 4/12 | FAIL | FAIL | FAIL | **FAIL** |
| G-equal (every game weighted equally) | +0.0007 ± 0.0007 | 2/12 | FAIL | FAIL | FAIL | **FAIL** |

# G-sqrt (weight ∝ √possessions)

## Bar

1. Gain. (a) pooled Δ MAE +0.0001 vs −2 SE = -0.0007: **FAIL**. (b) Feb+Mar Δ MAE -0.0009 vs −2 SE = -0.0011, November Δ +0.0020 vs +1 SE = 0.0011: **FAIL**. Line 1: **FAIL**.
2. Buckets worse than B by more than 2 SE: [{'bucket': 'games 1-3', 'd_mae': 0.0036157556596670254, 'se': 0.001359425313291732}]; worse by more than 1 SE: [{'bucket': 'month Nov', 'd_mae': 0.0019984162423435786, 'se': 0.0011415533758993579}, {'bucket': 'games 1-3', 'd_mae': 0.0036157556596670254, 'se': 0.001359425313291732}] (limit one): **FAIL**. (Old line 2, any bucket over 1 SE: FAIL.)
3. |totals bias| G-sqrt 1.003 (signed -1.003) vs B 0.942 (-0.942): **FAIL**.
**G-sqrt against the bar: FAIL.**

## Pooled, 12 counted seasons

Games 66970. MAE G-sqrt 8.8425, B 8.8424, last 9.8688. Δ MAE G-sqrt − B +0.0001 ± 0.0003 (game SE 0.0003, block SE 0.0003), seasons G-sqrt better 4/12. Brier G-sqrt 0.1775, B 0.1775; Δ -0.00001 ± 0.00001. Totals bias G-sqrt -1.003, B -0.942; totals MAE 13.735 vs 13.734.

Feb+Mar: Δ MAE -0.0009 ± 0.0005 on 24142 games.

## Per season (2012, 2013, 2021 apart)

| Season | Games | MAE G-sqrt | MAE B | MAE last | Δ MAE G-sqrt − B ± SE | Δ MAE G-sqrt − last ± SE | Brier G-sqrt | Brier B | Δ Brier G-sqrt − B |
|---|---|---|---|---|---|---|---|---|---|
| 2012 | 5290 | 8.519 | 8.518 | 9.668 | +0.001 ± 0.001 | -1.158 ± 0.063 | 0.1673 | 0.1673 | -0.0000 ± 0.0000 |
| 2013 | 5384 | 8.660 | 8.661 | 9.626 | -0.000 ± 0.001 | -0.970 ± 0.062 | 0.1734 | 0.1734 | +0.0000 ± 0.0000 |
| 2014 | 5508 | 8.439 | 8.437 | 9.300 | +0.002 ± 0.001 | -0.868 ± 0.059 | 0.1734 | 0.1733 | +0.0000 ± 0.0000 |
| 2015 | 5499 | 8.481 | 8.481 | 9.411 | -0.000 ± 0.001 | -0.930 ± 0.058 | 0.1747 | 0.1747 | -0.0001 ± 0.0000 |
| 2016 | 5516 | 8.679 | 8.679 | 9.738 | +0.001 ± 0.001 | -1.059 ± 0.063 | 0.1745 | 0.1744 | +0.0001 ± 0.0000 |
| 2017 | 5527 | 8.721 | 8.723 | 9.739 | -0.002 ± 0.001 | -1.018 ± 0.062 | 0.1759 | 0.1760 | -0.0001 ± 0.0000 |
| 2018 | 5540 | 8.884 | 8.884 | 9.991 | +0.000 ± 0.001 | -1.106 ± 0.064 | 0.1739 | 0.1739 | -0.0001 ± 0.0000 |
| 2019 | 5603 | 8.923 | 8.923 | 9.757 | +0.000 ± 0.001 | -0.841 ± 0.060 | 0.1776 | 0.1776 | -0.0000 ± 0.0000 |
| 2020 | 5329 | 8.876 | 8.878 | 9.849 | -0.002 ± 0.001 | -0.975 ± 0.063 | 0.1777 | 0.1778 | -0.0001 ± 0.0000 |
| 2021 | 3949 | 9.295 | 9.297 | 9.928 | -0.002 ± 0.001 | -0.642 ± 0.069 | 0.1870 | 0.1871 | -0.0000 ± 0.0000 |
| 2022 | 5486 | 8.784 | 8.784 | 9.803 | +0.000 ± 0.001 | -1.027 ± 0.064 | 0.1791 | 0.1791 | -0.0000 ± 0.0000 |
| 2023 | 5721 | 9.002 | 9.001 | 9.940 | +0.001 ± 0.001 | -0.908 ± 0.063 | 0.1847 | 0.1847 | +0.0001 ± 0.0000 |
| 2024 | 5726 | 9.047 | 9.047 | 10.176 | -0.000 ± 0.001 | -1.141 ± 0.064 | 0.1826 | 0.1826 | -0.0000 ± 0.0000 |
| 2025 | 5764 | 9.046 | 9.045 | 10.191 | +0.000 ± 0.001 | -1.141 ± 0.063 | 0.1770 | 0.1770 | +0.0000 ± 0.0000 |
| 2026 | 5751 | 9.189 | 9.188 | 10.472 | +0.000 ± 0.001 | -1.289 ± 0.068 | 0.1788 | 0.1788 | +0.0000 ± 0.0000 |

## By games played

| Bin | Games | MAE G-sqrt | MAE B | MAE last | Δ MAE G-sqrt − B ± SE | Δ MAE G-sqrt − last ± SE | Brier G-sqrt | Brier B | Δ Brier G-sqrt − B |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 2192 | 10.158 | 10.158 | 10.236 | -0.000 ± 0.001 | -0.128 ± 0.085 | 0.1251 | 0.1251 | +0.0000 ± 0.0000 |
| 1-3 | 6646 | 9.555 | 9.552 | 10.106 | +0.004 ± 0.001 | -0.559 ± 0.043 | 0.1546 | 0.1546 | +0.0000 ± 0.0000 |
| 4-6 | 6487 | 9.090 | 9.090 | 9.923 | +0.000 ± 0.001 | -0.831 ± 0.052 | 0.1689 | 0.1689 | +0.0000 ± 0.0000 |
| 7-10 | 8381 | 8.931 | 8.930 | 10.028 | +0.001 ± 0.002 | -1.091 ± 0.066 | 0.1597 | 0.1597 | +0.0000 ± 0.0000 |
| 11-15 | 10451 | 8.748 | 8.749 | 9.832 | -0.001 ± 0.001 | -1.083 ± 0.047 | 0.1849 | 0.1849 | -0.0000 ± 0.0000 |
| 16-20 | 10635 | 8.578 | 8.579 | 9.712 | -0.001 ± 0.001 | -1.138 ± 0.054 | 0.1896 | 0.1896 | -0.0000 ± 0.0000 |
| 21+ | 22178 | 8.564 | 8.565 | 9.779 | -0.001 ± 0.001 | -1.208 ± 0.066 | 0.1895 | 0.1896 | -0.0000 ± 0.0000 |

## By month

| Month | Games | MAE G-sqrt | MAE B | MAE last | Δ MAE G-sqrt − B ± SE | Δ MAE G-sqrt − last ± SE | Brier G-sqrt | Brier B | Δ Brier G-sqrt − B |
|---|---|---|---|---|---|---|---|---|---|
| Nov | 13196 | 9.538 | 9.536 | 10.100 | +0.002 ± 0.001 | -0.574 ± 0.033 | 0.1558 | 0.1558 | +0.0000 ± 0.0000 |
| Dec | 12279 | 8.969 | 8.968 | 10.036 | +0.001 ± 0.001 | -1.064 ± 0.069 | 0.1578 | 0.1578 | +0.0000 ± 0.0000 |
| Jan | 17273 | 8.607 | 8.608 | 9.693 | -0.001 ± 0.001 | -1.088 ± 0.039 | 0.1917 | 0.1917 | -0.0000 ± 0.0000 |
| Feb | 16366 | 8.569 | 8.570 | 9.796 | -0.001 ± 0.001 | -1.223 ± 0.065 | 0.1890 | 0.1891 | -0.0000 ± 0.0000 |
| Mar | 7776 | 8.567 | 8.568 | 9.759 | -0.001 ± 0.001 | -1.185 ± 0.072 | 0.1893 | 0.1894 | -0.0000 ± 0.0000 |
| Apr | 80 | 8.280 | 8.283 | 9.678 | -0.003 ± 0.012 | -1.398 ± 0.601 | 0.2049 | 0.2052 | -0.0004 ± 0.0003 |

## By predicted margin (B's prediction selects the games)

| V-predicted |margin| | Games | MAE G-sqrt | MAE V | Δ MAE G-sqrt − V ± SE |
|---|---|---|---|---|
| 0–5 | 28382 | 8.847 | 8.848 | -0.001 ± 0.001 |
| 5–10 | 20068 | 8.600 | 8.600 | +0.000 ± 0.001 |
| 10–15 | 10626 | 8.732 | 8.732 | +0.000 ± 0.001 |
| 15–20 | 4730 | 9.221 | 9.221 | -0.000 ± 0.001 |
| 20–25 | 2034 | 10.044 | 10.042 | +0.003 ± 0.002 |
| ≥25 | 1130 | 10.327 | 10.318 | +0.008 ± 0.003 |

## Tail bias (candidate against B)

| Predicted |margin| ≥ | Run | Games | MAE | Favourite-side bias (m − actual, in favourite's direction) | Mean predicted | Mean actual (favourite side) |
|---|---|---|---|---|---|---|
| 20 | V | 3164 | 10.141 | -2.429 | 24.55 | 26.97 |
| 20 | G-sqrt | 3162 | 10.130 | -2.453 | 24.53 | 26.99 |
| 25 | V | 1130 | 10.318 | -2.628 | 28.88 | 31.51 |
| 25 | G-sqrt | 1127 | 10.341 | -2.625 | 28.87 | 31.50 |
| 30 | V | 333 | 10.029 | -2.174 | 33.20 | 35.37 |
| 30 | G-sqrt | 332 | 10.028 | -2.101 | 33.17 | 35.27 |

On the games V predicts at ≥ threshold (same games for both runs):

| ≥ | Games | MAE V | MAE G-sqrt | Bias V | Bias G-sqrt (G-sqrt margin, same games) |
|---|---|---|---|---|---|
| 20 | 3164 | 10.141 | 10.145 | -2.429 | -2.444 |
| 25 | 1130 | 10.318 | 10.327 | -2.628 | -2.652 |
| 30 | 333 | 10.029 | 10.043 | -2.174 | -2.208 |


# G-equal (every game weighted equally)

## Bar

1. Gain. (a) pooled Δ MAE +0.0007 vs −2 SE = -0.0014: **FAIL**. (b) Feb+Mar Δ MAE -0.0012 vs −2 SE = -0.0021, November Δ +0.0044 vs +1 SE = 0.0022: **FAIL**. Line 1: **FAIL**.
2. Buckets worse than B by more than 2 SE: [{'bucket': 'games 1-3', 'd_mae': 0.007692256602188332, 'se': 0.0027118800620798225}]; worse by more than 1 SE: [{'bucket': 'month Nov', 'd_mae': 0.0043989325122639955, 'se': 0.002228354502607531}, {'bucket': 'games 1-3', 'd_mae': 0.007692256602188332, 'se': 0.0027118800620798225}] (limit one): **FAIL**. (Old line 2, any bucket over 1 SE: FAIL.)
3. |totals bias| G-equal 1.064 (signed -1.064) vs B 0.942 (-0.942): **FAIL**.
**G-equal against the bar: FAIL.**

## Pooled, 12 counted seasons

Games 66970. MAE G-equal 8.8431, B 8.8424, last 9.8689. Δ MAE G-equal − B +0.0007 ± 0.0007 (game SE 0.0007, block SE 0.0007), seasons G-equal better 2/12. Brier G-equal 0.1775, B 0.1775; Δ -0.00001 ± 0.00003. Totals bias G-equal -1.064, B -0.942; totals MAE 13.738 vs 13.734.

Feb+Mar: Δ MAE -0.0012 ± 0.0011 on 24142 games.

## Per season (2012, 2013, 2021 apart)

| Season | Games | MAE G-equal | MAE B | MAE last | Δ MAE G-equal − B ± SE | Δ MAE G-equal − last ± SE | Brier G-equal | Brier B | Δ Brier G-equal − B |
|---|---|---|---|---|---|---|---|---|---|
| 2012 | 5290 | 8.520 | 8.518 | 9.668 | +0.002 ± 0.003 | -1.157 ± 0.063 | 0.1673 | 0.1673 | -0.0000 ± 0.0001 |
| 2013 | 5384 | 8.661 | 8.661 | 9.626 | +0.001 ± 0.003 | -0.969 ± 0.062 | 0.1735 | 0.1734 | +0.0001 ± 0.0001 |
| 2014 | 5508 | 8.442 | 8.437 | 9.300 | +0.005 ± 0.002 | -0.865 ± 0.059 | 0.1734 | 0.1733 | +0.0001 ± 0.0001 |
| 2015 | 5499 | 8.482 | 8.481 | 9.411 | +0.000 ± 0.003 | -0.930 ± 0.058 | 0.1746 | 0.1747 | -0.0001 ± 0.0001 |
| 2016 | 5516 | 8.681 | 8.679 | 9.738 | +0.002 ± 0.003 | -1.058 ± 0.063 | 0.1746 | 0.1744 | +0.0001 ± 0.0001 |
| 2017 | 5527 | 8.719 | 8.723 | 9.739 | -0.004 ± 0.002 | -1.020 ± 0.062 | 0.1758 | 0.1760 | -0.0001 ± 0.0001 |
| 2018 | 5540 | 8.885 | 8.884 | 9.991 | +0.001 ± 0.002 | -1.105 ± 0.064 | 0.1738 | 0.1739 | -0.0001 ± 0.0001 |
| 2019 | 5603 | 8.924 | 8.923 | 9.757 | +0.001 ± 0.002 | -0.840 ± 0.060 | 0.1775 | 0.1776 | -0.0001 ± 0.0001 |
| 2020 | 5329 | 8.875 | 8.878 | 9.849 | -0.003 ± 0.003 | -0.976 ± 0.063 | 0.1777 | 0.1778 | -0.0001 ± 0.0001 |
| 2021 | 3949 | 9.294 | 9.297 | 9.928 | -0.003 ± 0.003 | -0.644 ± 0.069 | 0.1870 | 0.1871 | -0.0000 ± 0.0001 |
| 2022 | 5486 | 8.784 | 8.784 | 9.803 | +0.001 ± 0.002 | -1.027 ± 0.064 | 0.1791 | 0.1791 | +0.0000 ± 0.0001 |
| 2023 | 5721 | 9.003 | 9.001 | 9.940 | +0.002 ± 0.002 | -0.907 ± 0.063 | 0.1848 | 0.1847 | +0.0001 ± 0.0001 |
| 2024 | 5726 | 9.047 | 9.047 | 10.176 | +0.000 ± 0.002 | -1.140 ± 0.064 | 0.1826 | 0.1826 | -0.0000 ± 0.0001 |
| 2025 | 5764 | 9.046 | 9.045 | 10.191 | +0.001 ± 0.002 | -1.141 ± 0.063 | 0.1770 | 0.1770 | +0.0000 ± 0.0001 |
| 2026 | 5751 | 9.190 | 9.188 | 10.472 | +0.001 ± 0.002 | -1.288 ± 0.068 | 0.1788 | 0.1788 | +0.0000 ± 0.0001 |

## By games played

| Bin | Games | MAE G-equal | MAE B | MAE last | Δ MAE G-equal − B ± SE | Δ MAE G-equal − last ± SE | Brier G-equal | Brier B | Δ Brier G-equal − B |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 2192 | 10.158 | 10.158 | 10.236 | -0.001 ± 0.001 | -0.128 ± 0.085 | 0.1251 | 0.1251 | +0.0000 ± 0.0000 |
| 1-3 | 6646 | 9.559 | 9.552 | 10.106 | +0.008 ± 0.003 | -0.555 ± 0.043 | 0.1547 | 0.1546 | +0.0001 ± 0.0001 |
| 4-6 | 6487 | 9.091 | 9.090 | 9.923 | +0.001 ± 0.003 | -0.830 ± 0.052 | 0.1689 | 0.1689 | +0.0000 ± 0.0001 |
| 7-10 | 8381 | 8.933 | 8.930 | 10.028 | +0.003 ± 0.003 | -1.090 ± 0.066 | 0.1598 | 0.1597 | +0.0000 ± 0.0001 |
| 11-15 | 10451 | 8.747 | 8.749 | 9.832 | -0.001 ± 0.002 | -1.083 ± 0.047 | 0.1849 | 0.1849 | -0.0000 ± 0.0000 |
| 16-20 | 10635 | 8.578 | 8.579 | 9.712 | -0.000 ± 0.002 | -1.138 ± 0.055 | 0.1895 | 0.1896 | -0.0000 ± 0.0000 |
| 21+ | 22178 | 8.564 | 8.565 | 9.779 | -0.001 ± 0.001 | -1.208 ± 0.066 | 0.1895 | 0.1896 | -0.0001 ± 0.0000 |

## By month

| Month | Games | MAE G-equal | MAE B | MAE last | Δ MAE G-equal − B ± SE | Δ MAE G-equal − last ± SE | Brier G-equal | Brier B | Δ Brier G-equal − B |
|---|---|---|---|---|---|---|---|---|---|
| Nov | 13196 | 9.540 | 9.536 | 10.100 | +0.004 ± 0.002 | -0.571 ± 0.033 | 0.1558 | 0.1558 | +0.0001 ± 0.0001 |
| Dec | 12279 | 8.970 | 8.968 | 10.036 | +0.002 ± 0.002 | -1.062 ± 0.069 | 0.1578 | 0.1578 | +0.0000 ± 0.0001 |
| Jan | 17273 | 8.607 | 8.608 | 9.693 | -0.001 ± 0.001 | -1.088 ± 0.040 | 0.1917 | 0.1917 | -0.0000 ± 0.0000 |
| Feb | 16366 | 8.569 | 8.570 | 9.796 | -0.001 ± 0.001 | -1.223 ± 0.065 | 0.1890 | 0.1891 | -0.0001 ± 0.0000 |
| Mar | 7776 | 8.566 | 8.568 | 9.759 | -0.002 ± 0.002 | -1.186 ± 0.072 | 0.1893 | 0.1894 | -0.0000 ± 0.0000 |
| Apr | 80 | 8.277 | 8.283 | 9.678 | -0.006 ± 0.024 | -1.401 ± 0.599 | 0.2046 | 0.2052 | -0.0007 ± 0.0007 |

## By predicted margin (B's prediction selects the games)

| V-predicted |margin| | Games | MAE G-equal | MAE V | Δ MAE G-equal − V ± SE |
|---|---|---|---|---|
| 0–5 | 28382 | 8.847 | 8.848 | -0.001 ± 0.001 |
| 5–10 | 20068 | 8.601 | 8.600 | +0.001 ± 0.001 |
| 10–15 | 10626 | 8.733 | 8.732 | +0.001 ± 0.002 |
| 15–20 | 4730 | 9.221 | 9.221 | -0.001 ± 0.003 |
| 20–25 | 2034 | 10.048 | 10.042 | +0.006 ± 0.004 |
| ≥25 | 1130 | 10.336 | 10.318 | +0.017 ± 0.006 |

## Tail bias (candidate against B)

| Predicted |margin| ≥ | Run | Games | MAE | Favourite-side bias (m − actual, in favourite's direction) | Mean predicted | Mean actual (favourite side) |
|---|---|---|---|---|---|---|
| 20 | V | 3164 | 10.141 | -2.429 | 24.55 | 26.97 |
| 20 | G-equal | 3165 | 10.142 | -2.432 | 24.52 | 26.95 |
| 25 | V | 1130 | 10.318 | -2.628 | 28.88 | 31.51 |
| 25 | G-equal | 1122 | 10.378 | -2.725 | 28.87 | 31.59 |
| 30 | V | 333 | 10.029 | -2.174 | 33.20 | 35.37 |
| 30 | G-equal | 325 | 10.109 | -2.132 | 33.21 | 35.34 |

On the games V predicts at ≥ threshold (same games for both runs):

| ≥ | Games | MAE V | MAE G-equal | Bias V | Bias G-equal (G-equal margin, same games) |
|---|---|---|---|---|---|
| 20 | 3164 | 10.141 | 10.150 | -2.429 | -2.457 |
| 25 | 1130 | 10.318 | 10.336 | -2.628 | -2.675 |
| 30 | 333 | 10.029 | 10.057 | -2.174 | -2.240 |

