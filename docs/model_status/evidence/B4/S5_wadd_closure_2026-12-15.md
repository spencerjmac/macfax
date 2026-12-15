# S5 (2): NBA Wins Added closure (and RAPTOR WAR)

Run 2026-12-15T02:39:30+00:00 at cf73427, local DB, read-only session.

- **x (W.Add):** team-season Σ stored `wins_added` (local native-1, divisor 27.97, replacement −1.918). Each player's value is split over his teams by regular-season seconds in our box scores. Per 82 games.
- **Targets:** actual regular-season wins per 82, and schedule-adjusted wins.
  - Schedule-adjusted = (wins − an average team's expected wins on the same schedule) per 82.
  - Expected wins = Σ Φ((−opponent full-season Adjusted Net × league pace / 100 + HCA × site) / 12), with HCA = the season's mean home margin.
  - NBA schedules are close to balanced, so the two targets differ little.
- **Fit:** OLS of target on x per season (r, slope, intercept, RMSE). Slope 1 means one W.Add is one win; the intercept is the wins of a zero-W.Add team. Pooled rows remove season means first (season fixed effects). Reference: the same fit on team Adjusted Net (full season, local re-centred).
- **RAPTOR WAR:** Σ `war_reg_season` from `historical_RAPTOR_by_team.csv`, per 82 games.
  - Regular-season rows only, with team codes mapped to franchises, 2006–2022.
  - W.Add on the same team-seasons is shown beside it.
- **Scope:** this is a closure test and in-sample for every metric: end-of-season ratings against the same season's wins.

## Pooled within-season, full seasons

| x | Target | Team-seasons | r | Slope | RMSE |
|---|---|---|---|---|---|
| W.Add 2006–2026 | wins | 630 | 0.918 | 0.74 | 4.91 |
| W.Add 2006–2026 | schedule-adjusted | 630 | 0.915 | 0.71 | 4.86 |
| Adjusted Net 2006–2026 (reference) | wins | 630 | 0.966 | 2.59 | 3.20 |
| Adjusted Net 2006–2026 (reference) | schedule-adjusted | 630 | 0.965 | 2.51 | 3.16 |
| W.Add 2006–2022 | wins | 510 | 0.914 | 0.74 | 5.03 |
| W.Add 2006–2022 | schedule-adjusted | 510 | 0.910 | 0.72 | 5.00 |
| RAPTOR WAR 2006–2022 | wins | 510 | 0.965 | 1.00 | 3.26 |
| RAPTOR WAR 2006–2022 | schedule-adjusted | 510 | 0.964 | 0.98 | 3.20 |

RAPTOR WAR vs W.Add on the same team-seasons, target wins: RAPTOR r higher in 17/17 seasons, RMSE lower in 17/17.

RAPTOR WAR vs W.Add on the same team-seasons, target schedule-adjusted: RAPTOR r higher in 17/17 seasons, RMSE lower in 17/17.

## Per season

| Season | Teams | League Σ W.Add | Mean W.Add | Mean wins | vs wins: r | slope | intercept | RMSE | vs sched-adj: r | slope | intercept | RMSE | Adj Net r (wins) | RAPTOR WAR vs wins: r | slope | intercept | RMSE |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2006 | 30 | 851 | 28.4 | 41.0 | 0.878 | 0.72 | +20.5 | 5.26 | 0.869 | 0.69 | -19.7 | 5.28 | 0.943 | 0.949 | 1.04 | +12.2 | 3.47 |
| 2007 | 30 | 851 | 28.4 | 41.0 | 0.925 | 0.73 | +20.2 | 4.06 | 0.916 | 0.71 | -20.2 | 4.19 | 0.951 | 0.951 | 1.01 | +12.9 | 3.30 |
| 2008 | 30 | 849 | 28.3 | 41.0 | 0.965 | 0.76 | +19.5 | 3.56 | 0.961 | 0.73 | -20.8 | 3.62 | 0.978 | 0.979 | 0.95 | +14.8 | 2.75 |
| 2009 | 30 | 850 | 28.3 | 41.0 | 0.947 | 0.77 | +19.2 | 4.46 | 0.946 | 0.74 | -20.9 | 4.35 | 0.989 | 0.988 | 1.12 | +9.9 | 2.12 |
| 2010 | 30 | 849 | 28.3 | 41.0 | 0.950 | 0.80 | +18.4 | 4.11 | 0.946 | 0.77 | -21.8 | 4.13 | 0.975 | 0.974 | 1.07 | +11.4 | 2.99 |
| 2011 | 30 | 850 | 28.3 | 41.0 | 0.941 | 0.77 | +19.1 | 4.38 | 0.939 | 0.75 | -21.2 | 4.31 | 0.976 | 0.972 | 1.05 | +12.0 | 3.05 |
| 2012 | 30 | 684 | 28.3 | 41.0 | 0.940 | 0.77 | +19.2 | 4.30 | 0.931 | 0.76 | -21.2 | 4.58 | 0.954 | 0.965 | 0.96 | +14.4 | 3.31 |
| 2013 | 30 | 849 | 28.3 | 41.0 | 0.953 | 0.77 | +19.2 | 3.80 | 0.952 | 0.75 | -21.2 | 3.72 | 0.969 | 0.968 | 1.02 | +12.7 | 3.15 |
| 2014 | 30 | 850 | 28.3 | 41.0 | 0.890 | 0.69 | +21.4 | 5.79 | 0.882 | 0.69 | -19.5 | 6.01 | 0.968 | 0.960 | 1.00 | +12.9 | 3.55 |
| 2015 | 30 | 850 | 28.3 | 41.0 | 0.876 | 0.73 | +20.4 | 6.37 | 0.877 | 0.72 | -20.3 | 6.25 | 0.975 | 0.976 | 1.03 | +12.1 | 2.89 |
| 2016 | 30 | 850 | 28.3 | 41.0 | 0.927 | 0.75 | +19.8 | 5.11 | 0.925 | 0.71 | -20.3 | 4.98 | 0.974 | 0.976 | 1.07 | +11.2 | 2.95 |
| 2017 | 30 | 849 | 28.3 | 41.0 | 0.894 | 0.73 | +20.4 | 4.92 | 0.894 | 0.71 | -20.1 | 4.77 | 0.951 | 0.955 | 1.00 | +13.0 | 3.27 |
| 2018 | 30 | 848 | 28.3 | 41.0 | 0.911 | 0.70 | +21.2 | 4.94 | 0.913 | 0.68 | -19.1 | 4.72 | 0.952 | 0.952 | 1.05 | +11.8 | 3.68 |
| 2019 | 30 | 849 | 28.3 | 41.0 | 0.907 | 0.68 | +21.7 | 4.97 | 0.909 | 0.66 | -18.5 | 4.74 | 0.975 | 0.979 | 0.98 | +13.5 | 2.41 |
| 2020 | 30 | 732 | 27.9 | 40.6 | 0.877 | 0.97 | +13.5 | 5.98 | 0.877 | 0.97 | -27.1 | 6.02 | 0.962 | 0.959 | 0.99 | +13.1 | 3.51 |
| 2021 | 30 | 745 | 28.3 | 41.0 | 0.873 | 0.68 | +21.9 | 5.46 | 0.870 | 0.65 | -18.2 | 5.31 | 0.951 | 0.950 | 0.89 | +16.2 | 3.49 |
| 2022 | 30 | 848 | 28.3 | 41.0 | 0.872 | 0.63 | +23.1 | 5.56 | 0.870 | 0.60 | -17.0 | 5.37 | 0.950 | 0.945 | 0.90 | +15.8 | 3.71 |
| 2023 | 30 | 850 | 28.3 | 41.0 | 0.943 | 0.70 | +21.2 | 3.27 | 0.945 | 0.67 | -19.0 | 3.10 | 0.943 | — | — | — | — |
| 2024 | 30 | 848 | 28.3 | 41.0 | 0.936 | 0.77 | +19.2 | 4.63 | 0.937 | 0.75 | -21.0 | 4.47 | 0.977 | — | — | — | — |
| 2025 | 30 | 848 | 28.3 | 41.0 | 0.931 | 0.72 | +20.5 | 4.78 | 0.933 | 0.70 | -19.6 | 4.52 | 0.984 | — | — | — | — |
| 2026 | 30 | 848 | 28.3 | 41.0 | 0.945 | 0.71 | +20.9 | 4.47 | 0.942 | 0.68 | -19.2 | 4.41 | 0.975 | — | — | — | — |
| 2027 (partial) | 30 | 163 | 26.0 | 40.8 | 0.746 | 0.92 | +17.0 | 11.50 | 0.720 | 0.81 | -21.0 | 10.95 | 0.890 | — | — | — | — |

All figures are per 82 games. 2012 (66 games) and the shortened 2020 and 2021 seasons are scaled to 82. The 2027 row is the partial season so far; it is outside the pooled rows.

