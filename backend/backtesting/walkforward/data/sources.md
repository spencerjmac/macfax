# Sources: walk-forward frozen inputs

| File | What | Source | Computed (UTC) | Frozen | Commit at freeze | Rows |
|---|---|---|---|---|---|---|
| projection_2020.csv | Preseason projection of 2019-20 from 2018-19 data, keyed on ESPN team id | local `TeamSeasonProjection` (projected_season_year 2020), via `walkforward.data.write_frozen_projection` | 2026-04-29 18:47 | 2026-12-13 | 7a1d637 | 457 |
| projection_2022.csv | 2021-22 from 2020-21 | same (2022) | 2026-04-29 19:54 | 2026-12-13 | 7a1d637 | 392 |
| projection_2023.csv | 2022-23 from 2021-22 | same (2023) | 2026-04-30 00:53 | 2026-12-13 | 7a1d637 | 477 |
| projection_2024.csv | 2023-24 from 2022-23 | same (2024) | 2026-04-30 01:13 | 2026-12-13 | 7a1d637 | 484 |
| projection_2025.csv | 2024-25 from 2023-24 | same (2025) | 2026-04-30 01:40 | 2026-12-13 | 7a1d637 | 498 |
| projection_2026.csv | 2025-26 from 2024-25 | same (2026) | 2026-04-30 04:07 | 2026-12-13 | 7a1d637 | 526 |

All six were rebuilt on 2026-04-29 (Mountain time) by that day's projection code, which reads only season S−1 and earlier. Labelled "rebuilt 2026-04-29" wherever used. sha256 values are in `docs/model_status/prereg/N1_walkforward.md`.
