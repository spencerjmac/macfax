# S3 (2): Wins Added closure, team sums vs team wins

Run 2026-12-15T01:51:48+00:00 at c104d22, local DB, read-only session. MPR as in (1). W.Add to date per player as the site computes it (`compute_market_values` + `wins_added_to_date`): one valued D-I row per player (most minutes), 1.007 × (mpg/40) × ((O − rO) + (D − rD)) × gp/30. Team sum over players valued on that team, scaled to 30 team games (x). Targets (y, per 30 games, our DB): **schedule-adjusted**: D-I wins minus the wins an average D-I team (AdjEM 0) would expect against the same D-I opponents and sites, by the chain's own logistic σ(0.1343 ΔEM + 0.544 home) on final AdjEM; **raw**: wins above .500 (all games; D-I games). W.Add prices a player on a league-average schedule (1.007 wins per EM point), so the schedule-adjusted target is the like-for-like one: slope 1 means team W.Add sums move one for one with wins, and the intercept is minus a replacement-level team's wins below average. Raw wins are compressed by schedule (strong teams play strong opponents): the team AdjEM reference row, x = 1.007 × AdjEM, shows how much.

Held out: the replacement level (rO, rD) is re-derived by `derive_market_value`'s rule (minutes-weighted mean of D-I players outside each team's top 8 by mpg) without the tested season: 2025 uses 2026's, 2026 uses 2025's, 2021–2024 use the pooled 2025 + 2026 level (the shipped rule; those seasons never entered it). Not held out: WINS_PER_EM 1.007 (logistic fit on 2022–2026 game results) and the chain slopes 1.0 / 1.0 (chosen on 2025-26 closure against team efficiency).

Replacement level from these runs, pooled 2025 + 2026: O -1.649, D -0.409 (shipped, derived on prod: -1.666 / -0.379). 2026 top 10 by marginal wins here: 5 of 10 in the reviewed prod list.

Torvik player data (PRPG!, BPM, any WAR): not used. One request to `getadvstats.php?year=2025&csv=1` on 2026-12-15 returned HTTP 405 with a CloudFront captcha challenge (S0 had already found Torvik's pages behind a browser check). It was not retried or worked around, and Torvik publishes no player bulk file next to the team bundles. So there is no Torvik PRPG/BPM lineup comparison and no Torvik WAR closure; whether Torvik's player table carries a WAR column was not checked.

| Season | Target | Replacement O / D (source) | Teams | Slope | Intercept | r | RMSE (wins/30) | Team AdjEM reference: slope / intercept / r / RMSE | Mean x vs mean y (per 30) |
|---|---|---|---|---|---|---|---|---|---|
| 2021 | schedule-adjusted, D-I | -1.649 / -0.409 (pooled 2025 + 2026 (this season not used)) | 326 | 0.845 | -7.02 | 0.934 | 2.55 | 0.663 / -0.06 / 0.952 / 2.18 | +8.47 vs +0.14 |
| 2021 | raw, D-I | -1.649 / -0.409 (pooled 2025 + 2026 (this season not used)) | 326 | 0.540 | -4.90 | 0.768 | 3.55 | 0.450 / -0.47 / 0.832 / 3.08 | +8.47 vs -0.33 |
| 2021 | raw, all | -1.649 / -0.409 (pooled 2025 + 2026 (this season not used)) | 326 | 0.528 | -4.59 | 0.762 | 3.54 | 0.438 / -0.25 / 0.822 / 3.11 | +8.47 vs -0.12 |
| 2022 | schedule-adjusted, D-I | -1.649 / -0.409 (pooled 2025 + 2026 (this season not used)) | 343 | 0.826 | -7.33 | 0.953 | 2.28 | 0.666 / -0.13 / 0.970 / 1.84 | +8.82 vs -0.04 |
| 2022 | raw, D-I | -1.649 / -0.409 (pooled 2025 + 2026 (this season not used)) | 343 | 0.535 | -4.99 | 0.821 | 3.23 | 0.442 / -0.33 / 0.858 / 2.91 | +8.82 vs -0.28 |
| 2022 | raw, all | -1.649 / -0.409 (pooled 2025 + 2026 (this season not used)) | 343 | 0.518 | -4.55 | 0.808 | 3.28 | 0.429 / -0.04 / 0.844 / 2.98 | +8.82 vs +0.01 |
| 2023 | schedule-adjusted, D-I | -1.649 / -0.409 (pooled 2025 + 2026 (this season not used)) | 352 | 0.813 | -7.30 | 0.950 | 2.26 | 0.662 / -0.17 / 0.970 / 1.75 | +8.86 vs -0.09 |
| 2023 | raw, D-I | -1.649 / -0.409 (pooled 2025 + 2026 (this season not used)) | 352 | 0.506 | -4.71 | 0.811 | 3.10 | 0.420 / -0.27 / 0.845 / 2.84 | +8.86 vs -0.22 |
| 2023 | raw, all | -1.649 / -0.409 (pooled 2025 + 2026 (this season not used)) | 352 | 0.491 | -4.30 | 0.800 | 3.13 | 0.407 / +0.00 / 0.833 / 2.89 | +8.86 vs +0.05 |
| 2024 | schedule-adjusted, D-I | -1.649 / -0.409 (pooled 2025 + 2026 (this season not used)) | 357 | 0.739 | -6.72 | 0.953 | 2.24 | 0.637 / -0.16 / 0.971 / 1.77 | +8.96 vs -0.10 |
| 2024 | raw, D-I | -1.649 / -0.409 (pooled 2025 + 2026 (this season not used)) | 357 | 0.450 | -4.25 | 0.812 | 3.07 | 0.398 / -0.25 / 0.850 / 2.77 | +8.96 vs -0.22 |
| 2024 | raw, all | -1.649 / -0.409 (pooled 2025 + 2026 (this season not used)) | 357 | 0.432 | -3.79 | 0.796 | 3.13 | 0.383 / +0.04 / 0.835 / 2.84 | +8.96 vs +0.08 |
| 2025 | schedule-adjusted, D-I | -1.700 / -0.373 (from 2026 only (leave this season out)) | 363 | 0.692 | -6.92 | 0.961 | 2.13 | 0.618 / -0.36 / 0.968 / 1.91 | +9.57 vs -0.30 |
| 2025 | raw, D-I | -1.700 / -0.373 (from 2026 only (leave this season out)) | 363 | 0.403 | -4.10 | 0.800 | 3.22 | 0.369 / -0.28 / 0.828 / 3.01 | +9.57 vs -0.24 |
| 2025 | raw, all | -1.700 / -0.373 (from 2026 only (leave this season out)) | 363 | 0.382 | -3.53 | 0.784 | 3.22 | 0.351 / +0.09 / 0.812 / 3.03 | +9.57 vs +0.13 |
| 2026 | schedule-adjusted, D-I | -1.582 / -0.456 (from 2025 only (leave this season out)) | 361 | 0.605 | -5.86 | 0.961 | 2.14 | 0.610 / -0.31 / 0.976 / 1.69 | +9.34 vs -0.21 |
| 2026 | raw, D-I | -1.582 / -0.456 (from 2025 only (leave this season out)) | 361 | 0.345 | -3.43 | 0.798 | 3.19 | 0.358 / -0.26 / 0.833 / 2.93 | +9.34 vs -0.20 |
| 2026 | raw, all | -1.582 / -0.456 (from 2025 only (leave this season out)) | 361 | 0.309 | -2.35 | 0.765 | 3.18 | 0.321 / +0.48 / 0.801 / 2.96 | +9.34 vs +0.53 |

With the shipped constants instead (slope barely moves; the constant shifts every team by about the same amount):

| Season | Target | Slope | Intercept | r |
|---|---|---|---|---|
| 2021 | schedule-adjusted, D-I | 0.845 | -6.97 | 0.934 |
| 2021 | raw, D-I | 0.540 | -4.87 | 0.768 |
| 2021 | raw, all | 0.528 | -4.56 | 0.762 |
| 2022 | schedule-adjusted, D-I | 0.826 | -7.28 | 0.953 |
| 2022 | raw, D-I | 0.535 | -4.96 | 0.821 |
| 2022 | raw, all | 0.518 | -4.52 | 0.808 |
| 2023 | schedule-adjusted, D-I | 0.813 | -7.26 | 0.951 |
| 2023 | raw, D-I | 0.506 | -4.68 | 0.811 |
| 2023 | raw, all | 0.491 | -4.27 | 0.800 |
| 2024 | schedule-adjusted, D-I | 0.739 | -6.67 | 0.953 |
| 2024 | raw, D-I | 0.450 | -4.22 | 0.812 |
| 2024 | raw, all | 0.432 | -3.77 | 0.796 |
| 2025 | schedule-adjusted, D-I | 0.692 | -6.83 | 0.961 |
| 2025 | raw, D-I | 0.403 | -4.04 | 0.800 |
| 2025 | raw, all | 0.382 | -3.48 | 0.784 |
| 2026 | schedule-adjusted, D-I | 0.605 | -5.88 | 0.961 |
| 2026 | raw, D-I | 0.345 | -3.44 | 0.798 |
| 2026 | raw, all | 0.309 | -2.36 | 0.765 |

Through 2024 MPR is mostly the box prior plus starter-unit RAPM (no substitutions), and 2020–2025 lack many non-D-I games in our DB (S2), which affects the all-games rows.

