# S3 (3): Player Four Factor Impact, team closure and lineup prediction

Run 2026-12-15T01:51:48+00:00 at c104d22, local DB, read-only session. Player factor RAPM as `compute_player_ffi` fits it (target season, λ per factor by CV), on the segments it fits (all final games). Per D-I team with at least 500 segment possessions: raw four-factor margins over its segments (eFG margin, opponent TOV% − TOV%, ORB% − opponent ORB%, FTR margin; percentage points) vs the possession-weighted average of its five players' impact margins (own) and of own minus the opponents' five (the model's own fit of those segments). This closure is in-sample: the impacts were fitted on these segments. Slope above 1 means the summed impacts understate team margins (ridge shrinkage).

| Season | Teams | Factor | Own: slope / r | Own − opp: slope / r |
|---|---|---|---|---|
| 2021 | 320 | efg | 1.57 / 0.951 | 1.59 / 0.971 |
| 2021 | 320 | tov | 1.47 / 0.969 | 1.39 / 0.989 |
| 2021 | 320 | reb | 1.38 / 0.965 | 1.36 / 0.987 |
| 2021 | 320 | ftr | 1.62 / 0.975 | 1.54 / 0.981 |
| 2021 | 320 | index (team weighted z vs lineup sum of players' wz) | r 0.944 | — |
| 2022 | 338 | efg | 1.33 / 0.969 | 1.46 / 0.980 |
| 2022 | 338 | tov | 1.28 / 0.973 | 1.30 / 0.991 |
| 2022 | 338 | reb | 1.20 / 0.969 | 1.27 / 0.991 |
| 2022 | 338 | ftr | 1.42 / 0.973 | 1.41 / 0.982 |
| 2022 | 338 | index (team weighted z vs lineup sum of players' wz) | r 0.966 | — |
| 2023 | 343 | efg | 1.28 / 0.971 | 1.44 / 0.976 |
| 2023 | 343 | tov | 1.24 / 0.976 | 1.29 / 0.991 |
| 2023 | 343 | reb | 1.20 / 0.967 | 1.26 / 0.993 |
| 2023 | 343 | ftr | 1.41 / 0.976 | 1.42 / 0.981 |
| 2023 | 343 | index (team weighted z vs lineup sum of players' wz) | r 0.968 | — |
| 2024 | 354 | efg | 1.26 / 0.973 | 1.41 / 0.978 |
| 2024 | 354 | tov | 1.28 / 0.980 | 1.27 / 0.993 |
| 2024 | 354 | reb | 1.16 / 0.967 | 1.24 / 0.993 |
| 2024 | 354 | ftr | 1.39 / 0.979 | 1.37 / 0.982 |
| 2024 | 354 | index (team weighted z vs lineup sum of players' wz) | r 0.968 | — |
| 2025 | 362 | efg | 1.31 / 0.972 | 1.47 / 0.980 |
| 2025 | 362 | tov | 1.29 / 0.979 | 1.31 / 0.992 |
| 2025 | 362 | reb | 1.24 / 0.972 | 1.29 / 0.987 |
| 2025 | 362 | ftr | 1.47 / 0.975 | 1.47 / 0.976 |
| 2025 | 362 | index (team weighted z vs lineup sum of players' wz) | r 0.967 | — |
| 2026 | 361 | efg | 1.49 / 0.974 | 1.63 / 0.966 |
| 2026 | 361 | tov | 1.40 / 0.979 | 1.40 / 0.986 |
| 2026 | 361 | reb | 1.04 / 0.933 | 1.10 / 0.938 |
| 2026 | 361 | ftr | 1.35 / 0.911 | 1.46 / 0.927 |
| 2026 | 361 | index (team weighted z vs lineup sum of players' wz) | r 0.967 | — |

Through 2024 the segments are starter units only, so only starters have impacts.

## Does it predict lineup results?

Next season's lineup margins, set B of the lineup report (same players and segments as MPR):

| Scope | Forecaster | Δ MSE vs MPR | game SE | season-block SE | seasons better than MPR |
|---|---|---|---|---|---|
| 2022–2026 | Player FFI (index z) | +33.46 | 1.37 | 3.25 | 0/5 |
| 2022–2026 | Player FFI, 4 factor margins (fitted weights) | +33.47 | 1.39 | 3.13 | 0/5 |
| 2022–2026 | Null (home court + newcomer count) | +92.62 | 2.65 | 5.05 | 0/5 |
| 2025–2026 | Player FFI (index z) | +37.91 | 2.42 | 5.77 | 0/2 |
| 2025–2026 | Player FFI, 4 factor margins (fitted weights) | +38.27 | 2.44 | 5.02 | 0/2 |
| 2025–2026 | Null (home court + newcomer count) | +102.08 | 4.60 | 5.03 | 0/2 |

