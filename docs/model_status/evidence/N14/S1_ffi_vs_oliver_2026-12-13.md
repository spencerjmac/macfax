# S1 (2): Team Four Factor Index weights vs Dean Oliver's

Run 2026-12-13T22:14:19+00:00 at f4becd3. Same games as the N1 walk-forward (1b-3), restricted to games where both teams have a both-box game before the game day.

Index = w · z, where z holds the as-of raw margins through D−1 (eFG margin, TOV edge, REB edge, FTR margin, as `compute_team_metrics`), z-scored across D-I that day (population SD, as `compute_four_factor_index`). This is the formula of `ffi_raw`; the adjusted margins behind `ffi_adj` were not rebuilt as-of. Forecast margin = β·(index_home − index_away) + H·home; β, H and σ fitted per fold (leave one season out over the 12 counted seasons; 2012, 2013, 2021 use all 12).

- **Ours:** 0.47 / 0.24 / 0.21 / 0.08 (`ncaa.constants.FOUR_FACTOR_WEIGHTS`).
- **Oliver:** 0.40 / 0.25 / 0.20 / 0.15.
- **Fitted (reference):** the four z-differences as free coefficients, per fold.
- **AdjEM (reference):** the walk-forward model's neutral margin + fitted H, same games.

Pooled, 64395 games:

| Forecaster | MAE | RMSE | SU % | Brier | Log loss |
|---|---|---|---|---|---|
| FFI, our weights | 9.312 | 11.835 | 70.6 | 0.1896 | 0.5575 |
| FFI, Oliver weights | 9.327 | 11.857 | 70.5 | 0.1901 | 0.5587 |
| Four factors, fitted | 9.294 | 11.811 | 70.7 | 0.1892 | 0.5564 |
| AdjEM (as-of) | 9.080 | 11.555 | 71.8 | 0.1839 | 0.5447 |

**Ours minus Oliver:** MAE -0.015 (game SE 0.004, block SE 0.006); lower in 10/12 seasons; Brier -0.0005 (game SE 0.0001, block SE 0.0002); lower in 10/12 seasons.

- Ours minus fitted: MAE 0.019 (game SE 0.003, block SE 0.005); lower in 2/12 seasons; Brier 0.0004 (game SE 0.0001, block SE 0.0001); lower in 2/12 seasons.
- Oliver minus fitted: MAE 0.034 (game SE 0.004, block SE 0.005); lower in 0/12 seasons; Brier 0.0009 (game SE 0.0001, block SE 0.0001); lower in 0/12 seasons.
- Ours minus AdjEM: MAE 0.232 (game SE 0.012, block SE 0.047); lower in 1/12 seasons; Brier 0.0057 (game SE 0.0003, block SE 0.0007); lower in 1/12 seasons.

| Season | Counted | Games covered / all | Ours MAE | Oliver MAE | Δ MAE (SE) | Ours Brier | Oliver Brier | Δ Brier (SE) | Fitted MAE | AdjEM MAE |
|---|---|---|---|---|---|---|---|---|---|---|
| 2012 | apart | 4983 / 5290 | 8.956 | 8.940 | 0.016 (0.013) | 0.1799 | 0.1795 | 0.0004 (0.0003) | 8.917 | 8.678 |
| 2013 | apart | 5048 / 5384 | 9.208 | 9.203 | 0.005 (0.013) | 0.1891 | 0.1888 | 0.0004 (0.0003) | 9.194 | 8.868 |
| 2014 | yes | 5295 / 5508 | 8.960 | 8.948 | 0.011 (0.013) | 0.1866 | 0.1861 | 0.0006 (0.0003) | 8.928 | 8.695 |
| 2015 | yes | 5290 / 5499 | 8.863 | 8.873 | -0.010 (0.013) | 0.1860 | 0.1861 | -0.0002 (0.0003) | 8.842 | 8.637 |
| 2016 | yes | 5309 / 5516 | 9.157 | 9.169 | -0.012 (0.013) | 0.1857 | 0.1864 | -0.0007 (0.0003) | 9.131 | 8.858 |
| 2017 | yes | 5316 / 5527 | 9.260 | 9.272 | -0.012 (0.013) | 0.1896 | 0.1901 | -0.0005 (0.0003) | 9.254 | 8.942 |
| 2018 | yes | 5332 / 5540 | 9.332 | 9.364 | -0.032 (0.013) | 0.1847 | 0.1860 | -0.0013 (0.0003) | 9.338 | 9.111 |
| 2019 | yes | 5385 / 5603 | 9.397 | 9.416 | -0.019 (0.013) | 0.1898 | 0.1906 | -0.0008 (0.0003) | 9.357 | 9.123 |
| 2020 | yes | 5113 / 5329 | 9.411 | 9.457 | -0.045 (0.014) | 0.1893 | 0.1905 | -0.0012 (0.0004) | 9.415 | 9.707 |
| 2021 | apart | 3708 / 3949 | 9.931 | 9.940 | -0.010 (0.017) | 0.2056 | 0.2059 | -0.0004 (0.0005) | 9.888 | 9.605 |
| 2022 | yes | 5268 / 5486 | 9.270 | 9.270 | -0.001 (0.013) | 0.1915 | 0.1913 | 0.0002 (0.0003) | 9.254 | 8.998 |
| 2023 | yes | 5505 / 5721 | 9.364 | 9.376 | -0.012 (0.013) | 0.1953 | 0.1960 | -0.0006 (0.0004) | 9.360 | 9.132 |
| 2024 | yes | 5508 / 5726 | 9.491 | 9.541 | -0.051 (0.013) | 0.1949 | 0.1957 | -0.0008 (0.0003) | 9.468 | 9.209 |
| 2025 | yes | 5544 / 5764 | 9.542 | 9.556 | -0.014 (0.013) | 0.1909 | 0.1916 | -0.0007 (0.0003) | 9.516 | 9.189 |
| 2026 | yes | 5530 / 5751 | 9.668 | 9.654 | 0.014 (0.013) | 0.1908 | 0.1908 | -0.0000 (0.0004) | 9.627 | 9.355 |

By month (pooled counted seasons):

| Month | Games | Ours MAE | Oliver MAE | Δ (game SE, block SE) |
|---|---|---|---|---|
| Nov | 10621 | 10.424 | 10.416 | 0.008 (0.010, 0.009) |
| Dec | 12279 | 9.684 | 9.686 | -0.002 (0.008, 0.008) |
| Jan | 17273 | 9.015 | 9.035 | -0.019 (0.007, 0.007) |
| Feb | 16366 | 8.808 | 8.843 | -0.035 (0.008, 0.009) |
| Mar | 7776 | 8.930 | 8.947 | -0.017 (0.011, 0.011) |
| Apr | 80 | 9.117 | 9.117 | 0.000 (0.100, 0.096) |

Fitted coefficients as shares of their sum (eFG / TOV / REB / FTR), by held-out season:

| Season | eFG | TOV | REB | FTR |
|---|---|---|---|---|
| 2012 | 0.405 | 0.264 | 0.251 | 0.081 |
| 2013 | 0.405 | 0.264 | 0.251 | 0.081 |
| 2014 | 0.407 | 0.262 | 0.252 | 0.079 |
| 2015 | 0.404 | 0.265 | 0.251 | 0.080 |
| 2016 | 0.405 | 0.265 | 0.249 | 0.081 |
| 2017 | 0.403 | 0.266 | 0.252 | 0.080 |
| 2018 | 0.401 | 0.264 | 0.253 | 0.082 |
| 2019 | 0.405 | 0.263 | 0.251 | 0.081 |
| 2020 | 0.403 | 0.264 | 0.250 | 0.083 |
| 2021 | 0.405 | 0.264 | 0.251 | 0.081 |
| 2022 | 0.406 | 0.263 | 0.251 | 0.080 |
| 2023 | 0.404 | 0.264 | 0.253 | 0.080 |
| 2024 | 0.404 | 0.265 | 0.247 | 0.083 |
| 2025 | 0.405 | 0.263 | 0.251 | 0.081 |
| 2026 | 0.408 | 0.265 | 0.247 | 0.080 |
