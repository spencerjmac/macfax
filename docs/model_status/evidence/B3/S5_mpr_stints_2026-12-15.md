# S5 (1): NBA MPR vs RAPTOR, PREDATOR and LEBRON on next-season stints

Run 2026-12-15T02:39:30+00:00 at cf73427, local DB, read-only session.

- **Scorer:** `nba.analytics.eval_stints`, logic unchanged. It builds two rows per lineup stint from `build_nba_observations`, excluding quality-flagged games and dropping rows under 2 possessions. Target: points per 100. Weight: possessions. Prediction = intercept + home sign × HCA + Σ O(offense) − Σ D(defense). Intercept and HCA are refit per candidate per season; unrated players count as 0.
- **Sparse version:** the sparse re-implementation used here reproduces `eval_stints.score` (mse and mse_zero) to machine precision on 2015 → 2016.
- **Reading the numbers:** gain = MSE with every rating 0 minus the candidate's MSE (higher is better). Δ MSE = MPR minus the other source (negative: MPR better). Game SE clusters by game, as in the T.1 holdout analysis; block SE clusters by season.
- **Next-season:** each source season Y's ratings score season Y+1's stints. 2026 → 2027 uses the partial 2026-27 season in the local DB. It is reported separately, outside the pooled figures.
- **Same players and stints:** in each panel, every candidate keeps only the players that all of the panel's sources rate for Y (others count as 0), and every candidate is scored on the same Y+1 stints.
- **Slot share:** the share of possession-weighted offensive player slots in Y+1 that the rated set covers.
- **Calibrated:** the scorer fits no slope, and the sources differ in spread. The calibrated column multiplies each candidate's ratings by one slope fitted on the panel's other full target seasons (leave-one-season-out), then rescores.
- **MPR:** stored local `NBAPlayerSeasonStats` obpr/dbpr (native-1, regular season). Season Y uses data through Y only: the box model is trained on seasons before Y and the chain priors come from earlier seasons. Local ratings are not the same as prod's.
- **RAPTOR / PREDATOR:** `historical_RAPTOR_by_player.csv` from GitHub fivethirtyeight/data (CC BY 4.0), columns raptor_offense/raptor_defense and predator_offense/predator_defense.
  - Per 538, 2014 onward is full player-tracking RAPTOR; 2001–2013 is box score plus single-year regularised plus-minus.
  - The GitHub files end with 2021-22. 2022-23 is only on projects.fivethirtyeight.com and was not used.
  - 538 fitted these on full seasons with its own model history, so they are end-of-season ratings for Y, like ours.
- **Player mapping:** RAPTOR carries Basketball-Reference ids. Each regular-season (player, season, team) row was matched by normalised name inside our roster for that season and franchise. Fallbacks: same last name and first initial, then season-wide.
  - 1838 ids mapped; 0 with conflicting matches; 0 NBA ids claimed twice.
  - The mapped share of RAPTOR possessions is ≥ 99.5% every season.
  - LEBRON files carry NBA person ids (`nba_id`; `_id` in 2026).
- **DARKO:** not used. darko.app (home and About pages) states no terms of use or licence for its CSV downloads, so the S5 condition (stated terms allowing private benchmarking) is not met.

## MPR vs RAPTOR and PREDATOR, sources 2006–2022 (common players)

| MPR minus | Seasons | Games | Δ MSE (game SE, block SE) | Seasons MPR better | Δ MSE calibrated (game SE, block SE) | Seasons better |
|---|---|---|---|---|---|---|
| RAPTOR | 17 | 20317 | **-8.19** (0.69, 1.57) | 17/17 | -5.62 (0.56, 1.04) | 16/17 |
| PREDATOR | 17 | 20317 | **-8.22** (0.66, 1.32) | 16/17 | -5.40 (0.54, 0.89) | 16/17 |

Per season:

| Source → target | Games | MSE zero | MPR gain (players, slot share) | RAPTOR gain (players, slot share) | PREDATOR gain (players, slot share) | MPR − RAPTOR (game SE) | MPR − PREDATOR (game SE) |
|---|---|---|---|---|---|---|---|
| 2006 → 2007 | 1228 | 3910.0 | 29.76 (454, 0.909) | 13.93 (454, 0.909) | 14.42 (454, 0.909) | -15.83 (3.82) | -15.34 (3.75) |
| 2007 → 2008 | 1230 | 3851.0 | 39.10 (456, 0.912) | 38.44 (456, 0.912) | 38.24 (456, 0.912) | -0.66 (2.31) | -0.86 (2.38) |
| 2008 → 2009 | 1229 | 3829.1 | 36.76 (449, 0.883) | 30.00 (449, 0.883) | 29.64 (449, 0.883) | -6.76 (2.17) | -7.12 (2.24) |
| 2009 → 2010 | 1230 | 3806.6 | 26.65 (441, 0.880) | 23.04 (441, 0.880) | 22.12 (441, 0.880) | -3.61 (2.10) | -4.53 (2.20) |
| 2010 → 2011 | 1229 | 3718.8 | 30.72 (438, 0.906) | 25.65 (438, 0.906) | 23.51 (438, 0.906) | -5.07 (2.03) | -7.21 (2.10) |
| 2011 → 2012 | 989 | 3753.9 | 36.80 (448, 0.887) | 34.07 (448, 0.887) | 33.40 (448, 0.887) | -2.74 (2.47) | -3.40 (2.58) |
| 2012 → 2013 | 1229 | 3917.5 | 29.13 (477, 0.885) | 26.79 (477, 0.885) | 25.89 (477, 0.885) | -2.34 (2.18) | -3.24 (2.19) |
| 2013 → 2014 | 1230 | 3971.8 | 29.29 (468, 0.910) | 27.52 (468, 0.910) | 29.41 (468, 0.910) | -1.78 (2.15) | +0.11 (2.18) |
| 2014 → 2015 | 1227 | 4004.3 | 36.93 (482, 0.904) | 32.21 (482, 0.904) | 27.70 (482, 0.904) | -4.72 (2.58) | -9.23 (2.70) |
| 2015 → 2016 | 1224 | 4019.1 | 25.51 (491, 0.911) | 22.96 (491, 0.911) | 21.95 (491, 0.911) | -2.55 (3.44) | -3.56 (3.28) |
| 2016 → 2017 | 1227 | 4090.8 | 37.53 (475, 0.895) | 19.45 (475, 0.895) | 20.55 (475, 0.895) | -18.08 (3.15) | -16.97 (2.91) |
| 2017 → 2018 | 1227 | 4069.0 | 28.06 (483, 0.867) | 25.37 (483, 0.867) | 21.76 (483, 0.867) | -2.69 (2.38) | -6.30 (2.34) |
| 2018 → 2019 | 1225 | 4133.3 | 30.01 (538, 0.895) | 10.76 (538, 0.895) | 13.49 (538, 0.895) | -19.25 (3.34) | -16.51 (3.04) |
| 2019 → 2020 | 1059 | 4337.2 | 27.26 (527, 0.887) | 15.21 (527, 0.887) | 15.99 (527, 0.887) | -12.05 (3.06) | -11.26 (3.00) |
| 2020 → 2021 | 1079 | 4201.4 | 34.98 (528, 0.892) | 24.90 (528, 0.892) | 25.85 (528, 0.892) | -10.08 (3.34) | -9.13 (3.13) |
| 2021 → 2022 | 1228 | 4293.7 | 32.40 (540, 0.887) | 18.98 (540, 0.887) | 23.76 (540, 0.887) | -13.42 (2.98) | -8.64 (2.87) |
| 2022 → 2023 | 1227 | 4212.9 | 23.95 (602, 0.898) | 9.12 (602, 0.898) | 9.57 (602, 0.898) | -14.82 (3.35) | -14.38 (2.78) |
| **Pooled (full seasons)** | | | **31.34** (calibrated 31.58) | **23.16** (calibrated 25.96) | **23.12** (calibrated 26.19) | | |

Full-sample slope each source's ratings would need on these stints (1 = scale already right): MPR 0.92, RAPTOR 0.75, PREDATOR 0.74.

## MPR vs LEBRON, sources 2016–2026 (common players)

| MPR minus | Seasons | Games | Δ MSE (game SE, block SE) | Seasons MPR better | Δ MSE calibrated (game SE, block SE) | Seasons better |
|---|---|---|---|---|---|---|
| LEBRON | 10 | 11957 | **-5.24** (0.62, 0.54) | 10/10 | -4.19 (0.58, 0.55) | 10/10 |

Per season:

| Source → target | Games | MSE zero | MPR gain (players, slot share) | LEBRON gain (players, slot share) | MPR − LEBRON (game SE) |
|---|---|---|---|---|---|
| 2016 → 2017 | 1227 | 4090.8 | 35.21 (384, 0.864) | 29.77 (384, 0.864) | -5.44 (2.01) |
| 2017 → 2018 | 1227 | 4069.0 | 27.53 (381, 0.824) | 25.11 (381, 0.824) | -2.42 (1.93) |
| 2018 → 2019 | 1225 | 4133.3 | 28.93 (403, 0.847) | 25.06 (403, 0.847) | -3.87 (2.01) |
| 2019 → 2020 | 1059 | 4337.2 | 26.69 (405, 0.842) | 21.42 (405, 0.842) | -5.27 (2.09) |
| 2020 → 2021 | 1079 | 4201.4 | 33.13 (399, 0.838) | 26.66 (399, 0.838) | -6.48 (1.87) |
| 2021 → 2022 | 1228 | 4293.7 | 30.65 (407, 0.848) | 22.44 (407, 0.848) | -8.21 (1.82) |
| 2022 → 2023 | 1227 | 4212.9 | 22.88 (423, 0.856) | 19.19 (423, 0.856) | -3.69 (2.00) |
| 2023 → 2024 | 1226 | 4291.5 | 35.06 (406, 0.862) | 29.87 (406, 0.862) | -5.19 (2.12) |
| 2024 → 2025 | 1230 | 4510.0 | 33.87 (410, 0.838) | 28.86 (410, 0.838) | -5.00 (1.81) |
| 2025 → 2026 | 1229 | 4522.0 | 29.51 (428, 0.821) | 22.50 (428, 0.821) | -7.02 (1.90) |
| 2026 → 2027 (partial) | 236 | 4595.3 | 29.19 (435, 0.872) | 26.16 (435, 0.872) | -3.03 (4.45) |
| **Pooled (full seasons)** | | | **30.34** (calibrated 30.37) | **25.10** (calibrated 26.19) | |

Full-sample slope each source's ratings would need on these stints (1 = scale already right): MPR 0.95, LEBRON 1.26.

## All four, sources 2016–2022 (players all four rate)

| MPR minus | Seasons | Games | Δ MSE (game SE, block SE) | Seasons MPR better | Δ MSE calibrated (game SE, block SE) | Seasons better |
|---|---|---|---|---|---|---|
| RAPTOR | 7 | 8272 | **-6.31** (0.87, 1.53) | 7/7 | -4.80 (0.76, 1.32) | 7/7 |
| PREDATOR | 7 | 8272 | **-8.35** (0.89, 0.87) | 7/7 | -5.47 (0.73, 0.86) | 7/7 |
| LEBRON | 7 | 8272 | **-5.02** (0.74, 0.75) | 7/7 | -4.20 (0.68, 0.53) | 7/7 |

Per season:

| Source → target | Games | MSE zero | MPR gain (players, slot share) | RAPTOR gain (players, slot share) | PREDATOR gain (players, slot share) | LEBRON gain (players, slot share) | MPR − RAPTOR (game SE) | MPR − PREDATOR (game SE) | MPR − LEBRON (game SE) |
|---|---|---|---|---|---|---|---|---|---|
| 2016 → 2017 | 1227 | 4090.8 | 35.21 (384, 0.864) | 26.55 (384, 0.864) | 24.32 (384, 0.864) | 29.77 (384, 0.864) | -8.66 (2.10) | -10.89 (2.24) | -5.44 (2.01) |
| 2017 → 2018 | 1227 | 4069.0 | 27.53 (381, 0.824) | 26.56 (381, 0.824) | 22.76 (381, 0.824) | 25.11 (381, 0.824) | -0.97 (2.03) | -4.77 (2.03) | -2.42 (1.93) |
| 2018 → 2019 | 1225 | 4133.3 | 28.93 (403, 0.847) | 21.88 (403, 0.847) | 21.10 (403, 0.847) | 25.06 (403, 0.847) | -7.06 (2.34) | -7.83 (2.34) | -3.87 (2.01) |
| 2019 → 2020 | 1059 | 4337.2 | 26.69 (405, 0.842) | 22.66 (405, 0.842) | 20.77 (405, 0.842) | 21.42 (405, 0.842) | -4.03 (2.46) | -5.92 (2.57) | -5.27 (2.09) |
| 2020 → 2021 | 1079 | 4201.4 | 33.13 (399, 0.838) | 25.67 (399, 0.838) | 24.08 (399, 0.838) | 26.66 (399, 0.838) | -7.46 (2.68) | -9.05 (2.65) | -6.48 (1.87) |
| 2021 → 2022 | 1228 | 4293.7 | 30.65 (407, 0.848) | 17.84 (407, 0.848) | 20.02 (407, 0.848) | 22.44 (407, 0.848) | -12.81 (2.38) | -10.63 (2.37) | -8.21 (1.82) |
| 2022 → 2023 | 1227 | 4212.9 | 22.88 (423, 0.856) | 19.78 (423, 0.856) | 13.73 (423, 0.856) | 19.19 (423, 0.856) | -3.10 (2.19) | -9.15 (2.31) | -3.69 (2.00) |
| **Pooled (full seasons)** | | | **29.24** (calibrated 29.30) | **22.93** (calibrated 24.49) | **20.89** (calibrated 23.83) | **24.22** (calibrated 25.09) | | | |

Full-sample slope each source's ratings would need on these stints (1 = scale already right): MPR 0.94, RAPTOR 0.80, PREDATOR 0.74, LEBRON 1.24.

## Sensitivity: only players with ≥ 500 regular-season minutes in Y

Same panels, rated set further limited to players with at least 500 minutes in the source season in our box scores (everyone else 0 for every source). Checks whether extreme ratings of low-minute players drive the gaps.

Sources 2006–2022:

| MPR minus | Seasons | Games | Δ MSE (game SE, block SE) | Seasons MPR better | Δ MSE calibrated (game SE, block SE) | Seasons better |
|---|---|---|---|---|---|---|
| RAPTOR | 17 | 20317 | **-3.26** (0.50, 0.82) | 15/17 | -2.82 (0.45, 0.71) | 14/17 |
| PREDATOR | 17 | 20317 | **-4.76** (0.52, 0.78) | 16/17 | -3.66 (0.45, 0.59) | 15/17 |

Pooled gains: MPR 28.32 (calibrated 28.57), RAPTOR 25.06 (calibrated 25.75), PREDATOR 23.55 (calibrated 24.91).

Sources 2016–2022:

| MPR minus | Seasons | Games | Δ MSE (game SE, block SE) | Seasons MPR better | Δ MSE calibrated (game SE, block SE) | Seasons better |
|---|---|---|---|---|---|---|
| RAPTOR | 7 | 8272 | **-4.88** (0.80, 1.37) | 7/7 | -3.84 (0.70, 1.17) | 6/7 |
| PREDATOR | 7 | 8272 | **-7.01** (0.83, 0.66) | 7/7 | -4.67 (0.69, 0.58) | 7/7 |
| LEBRON | 7 | 8272 | **-4.41** (0.71, 0.51) | 7/7 | -3.68 (0.65, 0.32) | 7/7 |

Pooled gains: MPR 27.45 (calibrated 27.52), RAPTOR 22.57 (calibrated 23.68), PREDATOR 20.45 (calibrated 22.85), LEBRON 23.04 (calibrated 23.84).

## Each source on its own coverage (informational)

Not a same-players comparison: each source keeps every player it rates.

| MPR minus | Seasons | Games | Δ MSE (game SE, block SE) | Seasons MPR better | Δ MSE calibrated (game SE, block SE) | Seasons better |
|---|---|---|---|---|---|---|
| RAPTOR | 17 | 20317 | **-8.48** (0.70, 1.61) | 17/17 | -5.78 (0.56, 1.06) | 16/17 |

| MPR minus | Seasons | Games | Δ MSE (game SE, block SE) | Seasons MPR better | Δ MSE calibrated (game SE, block SE) | Seasons better |
|---|---|---|---|---|---|---|
| LEBRON | 10 | 11957 | **-6.83** (0.66, 0.71) | 10/10 | -5.76 (0.62, 0.65) | 10/10 |

