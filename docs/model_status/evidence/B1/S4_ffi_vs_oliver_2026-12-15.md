# S4 (2): NBA Four Factor Index vs Oliver's weights

Run 2026-12-15T02:19:31+00:00 at 7232d05. Walk-forward games and cutoffs of (1). Each team's eFG margin, turnover edge, offensive-rebound edge and FT-rate margin from games before the cutoff, z-scored across the 30 teams (as `nba_compute_ratings`); game margin = a + b × (weighted z difference), fitted on every other season. All rows are fit the same way; only the weights differ. The site's weights were derived on 2016–2026 (`ratings_config.py`), so **2005–2015 is out of sample** for them and 2016–2026 is not.

## all: 23142 games

| Forecaster | Margin MAE | RMSE | SU % | Brier | Log loss |
|---|---|---|---|---|---|
| Site FFI (0.48 / 0.34 / 0.12 / 0.06) | 10.055 | 12.819 | 65.7 | 0.2144 | 0.6173 |
| Oliver (0.40 / 0.25 / 0.20 / 0.15) | 10.047 | 12.795 | 66.0 | 0.2140 | 0.6164 |
| Four margins, weights fitted | 10.008 | 12.756 | 66.2 | 0.2128 | 0.6139 |
| Adjusted Net difference (reference) | 9.974 | 12.721 | 66.4 | 0.2119 | 0.6117 |

| Difference (negative: first is better) | Δ MAE (game SE, block SE) | Seasons better | Δ Brier (block SE) | Seasons better |
|---|---|---|---|---|
| Site FFI − Oliver | +0.008 (0.011, 0.014) | 9/22 | +0.0004 (0.0004) | 8/22 |
| Site FFI − Four margins, weights fitted | +0.046 (0.008, 0.013) | 4/22 | +0.0015 (0.0004) | 4/22 |
| Site FFI − Adjusted Net difference | +0.080 (0.012, 0.014) | 2/22 | +0.0024 (0.0004) | 2/22 |
| Oliver − Adjusted Net difference | +0.073 (0.012, 0.012) | 2/22 | +0.0021 (0.0003) | 2/22 |

## 2005-2015: 11607 games

| Forecaster | Margin MAE | RMSE | SU % | Brier | Log loss |
|---|---|---|---|---|---|
| Site FFI (0.48 / 0.34 / 0.12 / 0.06) | 9.450 | 11.959 | 66.8 | 0.2108 | 0.6093 |
| Oliver (0.40 / 0.25 / 0.20 / 0.15) | 9.442 | 11.936 | 67.0 | 0.2101 | 0.6078 |
| Four margins, weights fitted | 9.397 | 11.895 | 67.2 | 0.2091 | 0.6054 |
| Adjusted Net difference (reference) | 9.355 | 11.852 | 67.3 | 0.2078 | 0.6025 |

| Difference (negative: first is better) | Δ MAE (game SE, block SE) | Seasons better | Δ Brier (block SE) | Seasons better |
|---|---|---|---|---|
| Site FFI − Oliver | +0.008 (0.015, 0.017) | 4/11 | +0.0006 (0.0006) | 3/11 |
| Site FFI − Four margins, weights fitted | +0.053 (0.012, 0.011) | 2/11 | +0.0017 (0.0004) | 2/11 |
| Site FFI − Adjusted Net difference | +0.095 (0.018, 0.011) | 0/11 | +0.0030 (0.0004) | 0/11 |
| Oliver − Adjusted Net difference | +0.087 (0.018, 0.013) | 0/11 | +0.0024 (0.0004) | 0/11 |

## 2016-2026: 11535 games

| Forecaster | Margin MAE | RMSE | SU % | Brier | Log loss |
|---|---|---|---|---|---|
| Site FFI (0.48 / 0.34 / 0.12 / 0.06) | 10.663 | 13.629 | 64.6 | 0.2180 | 0.6253 |
| Oliver (0.40 / 0.25 / 0.20 / 0.15) | 10.656 | 13.605 | 65.0 | 0.2178 | 0.6250 |
| Four margins, weights fitted | 10.624 | 13.567 | 65.2 | 0.2166 | 0.6224 |
| Adjusted Net difference (reference) | 10.597 | 13.540 | 65.5 | 0.2161 | 0.6210 |

| Difference (negative: first is better) | Δ MAE (game SE, block SE) | Seasons better | Δ Brier (block SE) | Seasons better |
|---|---|---|---|---|
| Site FFI − Oliver | +0.007 (0.015, 0.024) | 5/11 | +0.0001 (0.0007) | 5/11 |
| Site FFI − Four margins, weights fitted | +0.039 (0.012, 0.025) | 2/11 | +0.0013 (0.0006) | 2/11 |
| Site FFI − Adjusted Net difference | +0.066 (0.016, 0.025) | 2/11 | +0.0019 (0.0007) | 2/11 |
| Oliver − Adjusted Net difference | +0.059 (0.016, 0.021) | 2/11 | +0.0018 (0.0005) | 2/11 |

Fitted weight shares (eFG / TOV / OREB / FTr), mean across folds: 0.50 / 0.24 / 0.18 / 0.08 (range 0.50–0.51, 0.23–0.24, 0.17–0.18, 0.08–0.09).

