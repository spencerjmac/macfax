# S1 (3): MacFax WAB vs Torvik WAB, 2019–2026

Run 2026-12-13T22:14:19+00:00 at f4becd3. MacFax: stored `TeamSeasonRatings.wab` (local DB), full season and pre-tournament rows. Torvik: the season's last daily file, and the file dated Selection Sunday (it includes that day's games). Summaries only; no Torvik value.

Bubbles differ: ours is the #45 team by our ratings; Torvik's is his own. Agreement is about order more than level.

## Agreement

| Season | When | Teams | Pearson | Spearman | Mean abs Δ | Mean Δ (ours − T) | SD ratio | Top 25 / 50 / 68 overlap | Rank MAD, top 60 of either |
|---|---|---|---|---|---|---|---|---|---|
| 2019 | season's end | 353 | 0.997 | 0.998 | 0.54 | +0.42 | 1.00 | 23 / 48 / 67 | 3.8 |
| 2019 | Selection Sunday | 353 | 0.999 | 0.999 | 0.51 | +0.39 | 0.97 | 24 / 49 / 67 | 2.8 |
| 2020 | season's end | 353 | 0.999 | 0.999 | 0.33 | +0.23 | 0.98 | 22 / 48 / 67 | 2.4 |
| 2020 | Selection Sunday | 353 | 0.999 | 0.999 | 0.33 | +0.23 | 0.98 | 22 / 48 / 67 | 2.4 |
| 2021 | season's end | 347 | 0.990 | 0.991 | 1.12 | +1.01 | 0.95 | 21 / 47 / 63 | 6.9 |
| 2021 | Selection Sunday | 347 | 0.990 | 0.989 | 1.25 | +1.12 | 0.93 | 20 / 45 / 61 | 7.8 |
| 2022 | season's end | 358 | 0.997 | 0.997 | 0.47 | +0.23 | 0.98 | 24 / 48 / 66 | 4.0 |
| 2022 | Selection Sunday | 358 | 0.998 | 0.998 | 0.36 | +0.15 | 0.98 | 24 / 49 / 66 | 2.5 |
| 2023 | season's end | 363 | 0.996 | 0.996 | 0.44 | +0.07 | 0.98 | 24 / 47 / 66 | 4.6 |
| 2023 | Selection Sunday | 363 | 0.997 | 0.997 | 0.37 | -0.00 | 0.97 | 25 / 49 / 67 | 2.9 |
| 2024 | season's end | 362 | 0.997 | 0.998 | 0.60 | +0.45 | 0.98 | 19 / 46 / 63 | 4.9 |
| 2024 | Selection Sunday | 362 | 0.998 | 0.997 | 0.54 | +0.20 | 0.95 | 23 / 47 / 65 | 4.9 |
| 2025 | season's end | 364 | 0.997 | 0.998 | 0.46 | +0.30 | 1.00 | 24 / 49 / 65 | 2.9 |
| 2025 | Selection Sunday | 364 | 0.998 | 0.998 | 0.46 | +0.28 | 0.97 | 24 / 49 / 66 | 2.2 |
| 2026 | season's end | 365 | 0.997 | 0.998 | 0.45 | -0.20 | 0.98 | 24 / 48 / 65 | 3.8 |
| 2026 | Selection Sunday | 365 | 0.998 | 0.998 | 0.39 | -0.05 | 0.97 | 23 / 48 / 66 | 3.2 |

## At-large prediction (Selection Sunday values)

Pool: that season's D-I teams minus automatic bids and teams in `ineligible.csv`. Each metric picks its top N, N = the season's at-large count from `seed_lists.csv`. NET (Selection Sunday, `net_selection_sunday.csv`) shown as the committee's own tool. AUC: share of (selected, not selected) pairs the metric orders correctly.

| Season | Pool | At-large | Ours hits | Torvik hits | NET hits | Ours AUC | Torvik AUC | NET AUC | Lowest selected rank O / T / NET |
|---|---|---|---|---|---|---|---|---|---|
| 2019 | 317 | 36 | 32 | 33 | 30 | 0.995 | 0.996 | 0.990 | 48 / 48 / 57 |
| 2020 | — | no tournament | | | | | | | |
| 2021 | 311 | 37 | 32 | 35 | 35 | 0.996 | 0.998 | 0.995 | 49 / 51 / 56 |
| 2022 | 317 | 36 | 32 | 32 | 30 | 0.995 | 0.997 | 0.993 | 54 / 46 / 61 |
| 2023 | 320 | 36 | 34 | 34 | 30 | 0.998 | 0.998 | 0.994 | 44 / 45 / 51 |
| 2024 | 319 | 36 | 33 | 32 | 31 | 0.995 | 0.996 | 0.994 | 47 / 44 / 45 |
| 2025 | 324 | 37 | 35 | 35 | 35 | 0.999 | 0.999 | 0.999 | 44 / 42 / 42 |
| 2026 | 329 | 37 | 35 | 36 | 34 | 0.999 | 1.000 | 0.996 | 46 / 39 / 53 |

Pooled: ours 233/255 (mean AUC 0.997, 7 seasons); Torvik 237/255 (mean AUC 0.998, 7 seasons); NET 225/255 (mean AUC 0.994, 7 seasons).
Ours minus Torvik hits by season: [-1, -3, 0, 0, 1, 0, -1].

Record check, Selection Sunday and final files (Torvik W+L vs our final games, any opponent, through the file date; share equal / Torvik ahead / excess falls from the first file to the second): 2019 0.635 / 0.000 / 0.000; 2020 0.490 / 0.510 / 0.000; 2021 0.579 / 0.401 / 0.006; 2022 0.448 / 0.527 / 0.006; 2023 0.457 / 0.540 / 0.000; 2024 0.459 / 0.541 / 0.000; 2025 0.527 / 0.473 / 0.000; 2026 0.986 / 0.014 / 0.000.

Files used: 2019 SS 2019-03-17, final 2019-04-08; 2020 SS 2020-03-15, final 2020-03-11; 2021 SS 2021-03-14, final 2021-04-05; 2022 SS 2022-03-13, final 2022-04-04; 2023 SS 2023-03-12, final 2023-04-03; 2024 SS 2024-03-17, final 2024-04-08; 2025 SS 2025-03-16, final 2025-04-07; 2026 SS 2026-03-15, final 2026-04-06.
