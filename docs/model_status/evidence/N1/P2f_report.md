# N1 P2f evidence: forecast-side efficiency weights a and d

Summary (written by the session, above the unmodified command output).

- Baseline B = V+d2 (r 0.25). Ratings and as-of HCA unchanged; only the neutral forecast changes: efficiency of A's offence against B's defence = avg + a(AdjO_A − avg) + d(AdjD_B − avg), (a, d) fitted by exact LAD on strictly earlier seasons (nested), σ refit in-fold.
- Per-fold fits sit at a ≈ 1.045–1.062 and d ≈ 0.98–1.03 from 2014 on (no bound hits). Offence weight is consistently above 1, defence about 1.
- Bar: line 1 PASS by a thin margin (pooled Δ MAE −0.0050 vs −2 SE = −0.0046; Nov −0.0223; Feb+Mar −0.0017), line 2 PASS under the revised line (only Jan, +0.0058 ± 0.0036, over 1 SE; the old line would fail), line 3 PASS (totals bias −0.726 vs −0.942). 8/12 seasons better.
- Tail at ≥25: favourite-side bias −2.000 (own margin, n 1350) vs −2.628 (B, n 1130); same-games −1.737. Better than V's −1.826 on the same-games view.
- Reference ADD (a = d = 1, unfitted): pooled Δ MAE −0.0008 ± 0.0013, not judged. Most of the gain is the fitted scale.

---

# N1 P2f: forecast-side efficiency weights a and d (ratings unchanged)

Pre-registration `docs/model_status/prereg/N1_P2f_effweights.md`. Code 20c6d3c + uncommitted changes. Run 2026-12-19T02:49:56+00:00 to 2026-12-19T02:51:00+00:00 (64.2 s, 10 workers), local DB, read-only session.

Start check (numpy vs `compute_adjusted_ratings --as-of`, stop above 0.001): 2015 2015-01-15 0.000050; 2020 2020-02-15 0.000050; 2025 2025-03-01 0.000050.

B = V+d2 at r 0.25 = `('VL', 'd2', 0.25, 3, 0.5, 6.0, 90.0, 0.0)`. P2F: efficiency of A's offence against B's defence = avg + a(AdjO_A − avg) + d(AdjD_B − avg), (a, d) fitted by LAD on strictly earlier seasons (2012, 2013 and counted seasons before h; 2021 never trains; 2012 uses a = d = 1), ratings and HCA unchanged, σ refit in-fold. ADD = a = d = 1, unfitted (reference, not judged). Paired differences vs B; SE = larger of paired game SE and season-block SE. Line 2 is the revised line.

Checks: B against the P2e run max |diff| 0.0e+00; per-game rating arrays reproduce B's stored multiplicative forecast to 0.0e+00; B's margin minus HCA equals it to 7.1e-15. Mean |additive − multiplicative| neutral margin (a = d = 1) 0.209 points.

## Bar

1. Gain. (a) pooled Δ MAE -0.0050 vs −2 SE = -0.0046: **PASS**. (b) Feb+Mar Δ MAE -0.0017 vs −2 SE = -0.0089, November Δ -0.0223 vs +1 SE = 0.0048: **FAIL**. Line 1: **PASS**.
2. Buckets worse than B by more than 2 SE: none; worse by more than 1 SE: [{'bucket': 'month Jan', 'd_mae': 0.005788063943081801, 'se': 0.0036065823223125986}] (limit one): **PASS**. (Old line 2, any bucket over 1 SE: FAIL.)
3. |totals bias| P2F 0.726 (signed -0.726) vs B 0.942 (-0.942): **PASS**.
**P2F against the bar: PASS.**

## Per-fold a and d (fit on strictly earlier seasons)

| Held-out season | Training seasons | Training games | a (offence) | d (opponent defence) | Train MAE B | Train MAE P2F | σ B | σ P2F | σ ADD |
|---|---|---|---|---|---|---|---|---|---|
| 2012 | 0 | 0 | 1.0000 | 1.0000 | — | — | 11.235 | 11.235 | 11.235 |
| 2013 | 1 | 5290 | 1.0519 | 0.9828 | 8.5184 | 8.5157 | 11.235 | 11.229 | 11.235 |
| 2014 | 2 | 10674 | 1.0454 | 0.9963 | 8.5901 | 8.5882 | 11.282 | 11.274 | 11.282 |
| 2015 | 3 | 16182 | 1.0336 | 1.0330 | 8.5380 | 8.5337 | 11.276 | 11.266 | 11.276 |
| 2016 | 4 | 21681 | 1.0452 | 1.0095 | 8.5237 | 8.5182 | 11.255 | 11.247 | 11.256 |
| 2017 | 5 | 27197 | 1.0520 | 1.0095 | 8.5551 | 8.5483 | 11.240 | 11.231 | 11.240 |
| 2018 | 6 | 32724 | 1.0622 | 1.0178 | 8.5834 | 8.5759 | 11.229 | 11.217 | 11.229 |
| 2019 | 7 | 38264 | 1.0547 | 1.0209 | 8.6270 | 8.6199 | 11.225 | 11.212 | 11.224 |
| 2020 | 8 | 43867 | 1.0566 | 1.0157 | 8.6648 | 8.6592 | 11.227 | 11.215 | 11.226 |
| 2021 | 9 | 49196 | 1.0508 | 1.0135 | 8.6878 | 8.6835 | 11.235 | 11.224 | 11.235 |
| 2022 | 9 | 49196 | 1.0508 | 1.0135 | 8.6878 | 8.6835 | 11.240 | 11.229 | 11.240 |
| 2023 | 10 | 54682 | 1.0453 | 1.0161 | 8.6974 | 8.6941 | 11.225 | 11.215 | 11.226 |
| 2024 | 11 | 60403 | 1.0483 | 1.0138 | 8.7262 | 8.7224 | 11.218 | 11.208 | 11.218 |
| 2025 | 12 | 66129 | 1.0517 | 1.0207 | 8.7539 | 8.7493 | 11.205 | 11.195 | 11.205 |
| 2026 | 13 | 71893 | 1.0552 | 1.0260 | 8.7773 | 8.7716 | 11.193 | 11.182 | 11.192 |

Descriptive (in-sample, not a result): LAD fit on all 12 counted seasons: a = 1.0583, d = 1.0353.

## Pooled, 12 counted seasons

Games 66970. MAE P2F 8.8374, B 8.8424. Δ MAE P2F − B -0.0050 ± 0.0023 (game SE 0.0017, block SE 0.0023), seasons P2F better 8/12. Brier P2F 0.1774, B 0.1775; Δ -0.00014 ± 0.00004. Totals bias P2F -0.726, B -0.942; totals MAE 13.756 vs 13.734.

Feb+Mar: Δ MAE -0.0017 ± 0.0045 on 24142 games.

Reference ADD (a = d = 1, unfitted, not judged): pooled Δ MAE -0.0008 ± 0.0013, Δ Brier -0.00002 ± 0.00004, totals bias -0.741; seasons better 7/12.

## Tails (counted seasons, each run's own predicted margin)

| Predicted |margin| ≥ | Run | Games | MAE | Favourite-side bias | Mean predicted |
|---|---|---|---|---|---|
| 20 | V+d2 (B) | 3164 | 10.141 | -2.429 | 24.55 |
| 20 | P2F | 3556 | 10.019 | -1.671 | 24.75 |
| 20 | ADD (a = d = 1) | 3183 | 10.162 | -2.456 | 24.53 |
| 25 | V+d2 (B) | 1130 | 10.318 | -2.628 | 28.88 |
| 25 | P2F | 1350 | 10.344 | -2.000 | 29.08 |
| 25 | ADD (a = d = 1) | 1147 | 10.473 | -3.030 | 28.83 |
| 30 | V+d2 (B) | 333 | 10.029 | -2.174 | 33.20 |
| 30 | P2F | 423 | 10.004 | -1.604 | 33.48 |
| 30 | ADD (a = d = 1) | 339 | 10.139 | -2.302 | 33.18 |

## Per season (2012, 2013, 2021 apart)

| Season | Games | MAE P2F | MAE B | MAE last | Δ MAE P2F − B ± SE | Δ MAE P2F − last ± SE | Brier P2F | Brier B | Δ Brier P2F − B |
|---|---|---|---|---|---|---|---|---|---|
| 2012 | 5290 | 8.518 | 8.518 | 9.668 | -0.000 ± 0.004 | -1.159 ± 0.063 | 0.1673 | 0.1673 | -0.0000 ± 0.0001 |
| 2013 | 5384 | 8.660 | 8.661 | 9.626 | -0.001 ± 0.006 | -0.970 ± 0.063 | 0.1733 | 0.1734 | -0.0001 ± 0.0001 |
| 2014 | 5508 | 8.431 | 8.437 | 9.300 | -0.006 ± 0.005 | -0.877 ± 0.059 | 0.1733 | 0.1733 | -0.0000 ± 0.0001 |
| 2015 | 5499 | 8.474 | 8.481 | 9.411 | -0.007 ± 0.006 | -0.937 ± 0.059 | 0.1744 | 0.1747 | -0.0003 ± 0.0001 |
| 2016 | 5516 | 8.667 | 8.679 | 9.738 | -0.012 ± 0.006 | -1.071 ± 0.064 | 0.1743 | 0.1744 | -0.0002 ± 0.0001 |
| 2017 | 5527 | 8.713 | 8.723 | 9.739 | -0.010 ± 0.006 | -1.026 ± 0.063 | 0.1757 | 0.1760 | -0.0003 ± 0.0001 |
| 2018 | 5540 | 8.881 | 8.884 | 9.991 | -0.004 ± 0.007 | -1.110 ± 0.065 | 0.1739 | 0.1739 | -0.0001 ± 0.0001 |
| 2019 | 5603 | 8.927 | 8.923 | 9.757 | +0.004 ± 0.006 | -0.836 ± 0.061 | 0.1775 | 0.1776 | -0.0001 ± 0.0001 |
| 2020 | 5329 | 8.884 | 8.878 | 9.849 | +0.006 ± 0.006 | -0.967 ± 0.064 | 0.1775 | 0.1778 | -0.0002 ± 0.0001 |
| 2021 | 3949 | 9.278 | 9.297 | 9.928 | -0.018 ± 0.007 | -0.658 ± 0.071 | 0.1868 | 0.1871 | -0.0002 ± 0.0001 |
| 2022 | 5486 | 8.790 | 8.784 | 9.803 | +0.006 ± 0.006 | -1.022 ± 0.065 | 0.1789 | 0.1791 | -0.0001 ± 0.0001 |
| 2023 | 5721 | 8.993 | 9.001 | 9.940 | -0.008 ± 0.005 | -0.917 ± 0.063 | 0.1844 | 0.1847 | -0.0003 ± 0.0001 |
| 2024 | 5726 | 9.034 | 9.047 | 10.176 | -0.013 ± 0.005 | -1.153 ± 0.065 | 0.1826 | 0.1826 | +0.0000 ± 0.0001 |
| 2025 | 5764 | 9.028 | 9.045 | 10.191 | -0.017 ± 0.006 | -1.158 ± 0.064 | 0.1768 | 0.1770 | -0.0002 ± 0.0001 |
| 2026 | 5751 | 9.190 | 9.188 | 10.472 | +0.002 ± 0.007 | -1.287 ± 0.069 | 0.1789 | 0.1788 | +0.0001 ± 0.0001 |

## By games played

| Bin | Games | MAE P2F | MAE B | MAE last | Δ MAE P2F − B ± SE | Δ MAE P2F − last ± SE | Brier P2F | Brier B | Δ Brier P2F − B |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 2192 | 10.118 | 10.158 | 10.236 | -0.041 ± 0.010 | -0.168 ± 0.082 | 0.1249 | 0.1251 | -0.0002 ± 0.0001 |
| 1-3 | 6646 | 9.524 | 9.552 | 10.106 | -0.028 ± 0.007 | -0.590 ± 0.044 | 0.1546 | 0.1546 | -0.0000 ± 0.0001 |
| 4-6 | 6487 | 9.090 | 9.090 | 9.923 | +0.001 ± 0.008 | -0.831 ± 0.055 | 0.1688 | 0.1689 | -0.0001 ± 0.0001 |
| 7-10 | 8381 | 8.921 | 8.930 | 10.029 | -0.009 ± 0.006 | -1.102 ± 0.067 | 0.1596 | 0.1597 | -0.0001 ± 0.0001 |
| 11-15 | 10451 | 8.748 | 8.749 | 9.832 | -0.001 ± 0.004 | -1.083 ± 0.048 | 0.1847 | 0.1849 | -0.0002 ± 0.0001 |
| 16-20 | 10635 | 8.583 | 8.579 | 9.711 | +0.005 ± 0.005 | -1.132 ± 0.054 | 0.1895 | 0.1896 | -0.0001 ± 0.0001 |
| 21+ | 22178 | 8.564 | 8.565 | 9.779 | -0.001 ± 0.005 | -1.209 ± 0.065 | 0.1894 | 0.1896 | -0.0002 ± 0.0001 |

## By month

| Month | Games | MAE P2F | MAE B | MAE last | Δ MAE P2F − B ± SE | Δ MAE P2F − last ± SE | Brier P2F | Brier B | Δ Brier P2F − B |
|---|---|---|---|---|---|---|---|---|---|
| Nov | 13196 | 9.514 | 9.536 | 10.101 | -0.022 ± 0.005 | -0.598 ± 0.034 | 0.1557 | 0.1558 | -0.0001 ± 0.0001 |
| Dec | 12279 | 8.960 | 8.968 | 10.036 | -0.008 ± 0.005 | -1.073 ± 0.071 | 0.1577 | 0.1578 | -0.0001 ± 0.0001 |
| Jan | 17273 | 8.614 | 8.608 | 9.693 | +0.006 ± 0.004 | -1.081 ± 0.039 | 0.1916 | 0.1917 | -0.0001 ± 0.0001 |
| Feb | 16366 | 8.571 | 8.570 | 9.796 | +0.001 ± 0.004 | -1.221 ± 0.065 | 0.1889 | 0.1891 | -0.0002 ± 0.0001 |
| Mar | 7776 | 8.561 | 8.568 | 9.759 | -0.007 ± 0.007 | -1.191 ± 0.070 | 0.1892 | 0.1894 | -0.0002 ± 0.0002 |
| Apr | 80 | 8.279 | 8.283 | 9.678 | -0.004 ± 0.069 | -1.399 ± 0.601 | 0.2045 | 0.2052 | -0.0007 ± 0.0022 |

## By predicted margin (B's prediction selects the games)

| V-predicted |margin| | Games | MAE P2F | MAE V | Δ MAE P2F − V ± SE |
|---|---|---|---|---|
| 0–5 | 28382 | 8.842 | 8.848 | -0.006 ± 0.002 |
| 5–10 | 20068 | 8.601 | 8.600 | +0.001 ± 0.004 |
| 10–15 | 10626 | 8.744 | 8.732 | +0.012 ± 0.006 |
| 15–20 | 4730 | 9.210 | 9.221 | -0.011 ± 0.009 |
| 20–25 | 2034 | 9.966 | 10.042 | -0.076 ± 0.018 |
| ≥25 | 1130 | 10.204 | 10.318 | -0.114 ± 0.031 |

## Tail bias (P2F against B)

| Predicted |margin| ≥ | Run | Games | MAE | Favourite-side bias (m − actual, in favourite's direction) | Mean predicted | Mean actual (favourite side) |
|---|---|---|---|---|---|---|
| 20 | V | 3164 | 10.141 | -2.429 | 24.55 | 26.97 |
| 20 | P2F | 3556 | 10.019 | -1.671 | 24.75 | 26.42 |
| 25 | V | 1130 | 10.318 | -2.628 | 28.88 | 31.51 |
| 25 | P2F | 1350 | 10.344 | -2.000 | 29.08 | 31.08 |
| 30 | V | 333 | 10.029 | -2.174 | 33.20 | 35.37 |
| 30 | P2F | 423 | 10.004 | -1.604 | 33.48 | 35.08 |

On the games V predicts at ≥ threshold (same games for both runs):

| ≥ | Games | MAE V | MAE P2F | Bias V | Bias P2F (P2F margin, same games) |
|---|---|---|---|---|---|
| 20 | 3164 | 10.141 | 10.051 | -2.429 | -1.691 |
| 25 | 1130 | 10.318 | 10.204 | -2.628 | -1.737 |
| 30 | 333 | 10.029 | 9.955 | -2.174 | -1.123 |

