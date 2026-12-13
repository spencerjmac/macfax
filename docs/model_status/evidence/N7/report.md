# Power 30 backtest

- commit: `f678d9a03eb91fbf0065b1d63d4870d78e5615af`
- data_fingerprint: `beb220de7a5183c0`
- code_hash: `8b913b9b71b9956b`
- margin_cap: `25.0`
- sor_rank: `25`
- bubble_rank: `61 (70 from 2027)`
- gv_rank: `5`
- default: `w=1 tau=0 P=100 weights SOR/WAB/GV/QS=0.35/0.3/0.35/0`
- variants: `none`
- ineligible: `/home/spencer/Workspace/macfax-select/backend/ncaa/data/committee/ineligible.csv`
- cache: `24 hits, 0 solved (/home/spencer/.cache/macfax/power30)`
- runtime_s: `16.4`

Spearman and line metrics are means of per-season values; hits are summed.
NET is a baseline from the Selection Sunday NET fixture: Selection Sundays it covers only (2019-26), no reveals. Its 'all' rows and head-to-head counts cover those seasons.

## Selection Sundays

| config | group | seasons | top-40 ρ | line MAE | exact % | within-1 % | all-68 ρ | hits |
|---|---|---|---|---|---|---|---|---|
| AdjEM (prior) | all | 14 | 0.794 | 1.329 | 29.6 | 65.7 | 0.915 | 429/509 |
| AdjEM (prior) | all ex 2021 | 13 | 0.799 | 1.312 | 29.6 | 66.0 | 0.919 | 398/472 |
| AdjEM (prior) | 2012-18 | 7 | 0.772 | 1.443 | 25.0 | 62.1 | 0.899 | 213/254 |
| AdjEM (prior) | 2019-26 | 7 | 0.815 | 1.214 | 34.3 | 69.3 | 0.931 | 216/255 |
| AdjEM (prior) | 2019-26 ex 2021 | 6 | 0.831 | 1.158 | 35.0 | 70.4 | 0.942 | 185/218 |
| Résumé pillar | all | 14 | 0.905 | 0.893 | 39.8 | 79.1 | 0.956 | 469/509 |
| Résumé pillar | all ex 2021 | 13 | 0.910 | 0.869 | 40.0 | 80.2 | 0.960 | 434/472 |
| Résumé pillar | 2012-18 | 7 | 0.907 | 0.914 | 37.9 | 77.9 | 0.952 | 233/254 |
| Résumé pillar | 2019-26 | 7 | 0.903 | 0.871 | 41.8 | 80.4 | 0.961 | 236/255 |
| Résumé pillar | 2019-26 ex 2021 | 6 | 0.915 | 0.817 | 42.5 | 82.9 | 0.968 | 201/218 |
| WAB | all | 14 | 0.899 | 0.954 | 36.1 | 76.4 | 0.954 | 463/509 |
| WAB | all ex 2021 | 13 | 0.903 | 0.919 | 37.3 | 78.1 | 0.956 | 429/472 |
| WAB | 2012-18 | 7 | 0.923 | 0.829 | 38.9 | 82.1 | 0.958 | 228/254 |
| WAB | 2019-26 | 7 | 0.876 | 1.079 | 33.2 | 70.7 | 0.951 | 235/255 |
| WAB | 2019-26 ex 2021 | 6 | 0.880 | 1.025 | 35.4 | 73.3 | 0.955 | 201/218 |
| NET | all | 7 | 0.856 | 1.057 | 35.7 | 75.7 | 0.951 | 225/255 |
| NET | all ex 2021 | 6 | 0.863 | 1.042 | 35.8 | 76.7 | 0.958 | 190/218 |
| NET | 2019-26 | 7 | 0.856 | 1.057 | 35.7 | 75.7 | 0.951 | 225/255 |
| NET | 2019-26 ex 2021 | 6 | 0.863 | 1.042 | 35.8 | 76.7 | 0.958 | 190/218 |
| Default composite | all | 14 | 0.905 | 0.893 | 39.8 | 79.1 | 0.956 | 469/509 |
| Default composite | all ex 2021 | 13 | 0.910 | 0.869 | 40.0 | 80.2 | 0.960 | 434/472 |
| Default composite | 2012-18 | 7 | 0.907 | 0.914 | 37.9 | 77.9 | 0.952 | 233/254 |
| Default composite | 2019-26 | 7 | 0.903 | 0.871 | 41.8 | 80.4 | 0.961 | 236/255 |
| Default composite | 2019-26 ex 2021 | 6 | 0.915 | 0.817 | 42.5 | 82.9 | 0.968 | 201/218 |

### Per season (top-40 ρ / line MAE / hits)

| season | AdjEM (prior) | Résumé pillar | WAB | NET | Default composite |
|---|---|---|---|---|---|
| 2012 | 0.673 / 1.800 / 31/37 | 0.884 / 1.000 / 35/37 | 0.921 / 0.900 / 33/37 | — | 0.884 / 1.000 / 35/37 |
| 2013 | 0.717 / 1.600 / 31/37 | 0.897 / 1.050 / 34/37 | 0.920 / 0.900 / 34/37 | — | 0.897 / 1.050 / 34/37 |
| 2014 | 0.772 / 1.500 / 29/36 | 0.904 / 0.950 / 32/36 | 0.914 / 0.950 / 31/36 | — | 0.904 / 0.950 / 32/36 |
| 2015 | 0.820 / 1.150 / 32/36 | 0.912 / 0.750 / 34/36 | 0.919 / 0.750 / 32/36 | — | 0.912 / 0.750 / 34/36 |
| 2016 | 0.812 / 1.450 / 30/36 | 0.909 / 1.000 / 32/36 | 0.930 / 0.750 / 32/36 | — | 0.909 / 1.000 / 32/36 |
| 2017 | 0.695 / 1.650 / 31/36 | 0.877 / 1.050 / 35/36 | 0.903 / 1.000 / 35/36 | — | 0.877 / 1.050 / 35/36 |
| 2018 | 0.916 / 0.950 / 29/36 | 0.965 / 0.600 / 31/36 | 0.952 / 0.550 / 31/36 | — | 0.965 / 0.600 / 31/36 |
| 2019 | 0.913 / 0.800 / 28/36 | 0.937 / 0.700 / 31/36 | 0.923 / 0.800 / 32/36 | 0.915 / 0.650 / 30/36 | 0.937 / 0.700 / 31/36 |
| 2021 | 0.719 / 1.550 / 31/37 | 0.830 / 1.200 / 35/37 | 0.848 / 1.400 / 34/37 | 0.813 / 1.150 / 35/37 | 0.830 / 1.200 / 35/37 |
| 2022 | 0.744 / 1.450 / 28/36 | 0.923 / 0.800 / 31/36 | 0.880 / 1.050 / 32/36 | 0.836 / 1.150 / 30/36 | 0.923 / 0.800 / 31/36 |
| 2023 | 0.705 / 1.850 / 30/36 | 0.822 / 1.300 / 34/36 | 0.809 / 1.350 / 34/36 | 0.749 / 1.700 / 30/36 | 0.822 / 1.300 / 34/36 |
| 2024 | 0.855 / 1.050 / 30/36 | 0.889 / 1.000 / 33/36 | 0.826 / 1.200 / 33/36 | 0.862 / 1.100 / 31/36 | 0.889 / 1.000 / 33/36 |
| 2025 | 0.835 / 1.050 / 35/37 | 0.947 / 0.600 / 36/37 | 0.894 / 1.000 / 35/37 | 0.859 / 1.050 / 35/37 | 0.947 / 0.600 / 36/37 |
| 2026 | 0.933 / 0.750 / 34/37 | 0.968 / 0.500 / 36/37 | 0.949 / 0.750 / 35/37 | 0.958 / 0.600 / 34/37 | 0.968 / 0.500 / 36/37 |

### Default composite vs each baseline (seasons where the default is better)

| baseline | top-40 ρ wins | ties | line MAE wins | ties | seasons |
|---|---|---|---|---|---|
| AdjEM (prior) (all) | 14 | 0 | 14 | 0 | 14 |
| AdjEM (prior) (all ex 2021) | 13 | 0 | 13 | 0 | 13 |
| Résumé pillar (all) | 0 | 14 | 0 | 14 | 14 |
| Résumé pillar (all ex 2021) | 0 | 13 | 0 | 13 | 13 |
| WAB (all) | 7 | 0 | 7 | 2 | 14 |
| WAB (all ex 2021) | 7 | 0 | 6 | 2 | 13 |
| NET (all) | 7 | 0 | 5 | 0 | 7 |
| NET (all ex 2021) | 6 | 0 | 5 | 0 | 6 |

### Selection misses, Default composite

| season | hits | model in, committee out | committee in, model out |
|---|---|---|---|
| 2012 | 35/37 | Drexel, Middle Tennessee | Xavier, Colorado St. |
| 2013 | 34/37 | Kentucky, Iowa, Southern Miss | Villanova, California, Boise St. |
| 2014 | 32/36 | SMU, Louisiana Tech, Florida St., Southern Miss | Kansas St., BYU, Dayton, NC State |
| 2015 | 34/36 | Colorado St., Miami (FL) | Indiana, Mississippi |
| 2016 | 32/36 | Saint Mary's, South Carolina, Valparaiso, Florida | Oregon St., Temple, Syracuse, Tulsa |
| 2017 | 35/36 | Illinois St. | Providence |
| 2018 | 31/36 | Saint Mary's, Louisville, Nebraska, Middle Tennessee, USC | Missouri, Providence, Alabama, Arizona St., Syracuse |
| 2019 | 31/36 | NC State, Clemson, TCU, UNC Greensboro, Lipscomb | Baylor, Seton Hall, Temple, Arizona St., St. John's |
| 2021 | 35/37 | Louisville, Colorado St. | Maryland, Michigan St. |
| 2022 | 31/36 | SMU, Texas A&M, Oklahoma, VCU, Wake Forest | Marquette, Michigan, Rutgers, Indiana, Notre Dame |
| 2023 | 34/36 | North Texas, Oklahoma St. | Pittsburgh, Arizona St. |
| 2024 | 33/36 | Indiana St., Oklahoma, St. John's | Texas A&M, Boise St., Virginia |
| 2025 | 36/37 | West Virginia | Texas |
| 2026 | 36/37 | Belmont | Texas |

## February reveals

| config | group | seasons | top-16 overlap | line MAE |
|---|---|---|---|---|
| AdjEM (prior) | all | 10 | 124/160 | 1.119 |
| AdjEM (prior) | all ex 2021 | 9 | 112/144 | 1.069 |
| AdjEM (prior) | 2012-18 | 2 | 25/32 | 1.344 |
| AdjEM (prior) | 2019-26 | 8 | 99/128 | 1.062 |
| AdjEM (prior) | 2019-26 ex 2021 | 7 | 87/112 | 0.991 |
| Résumé pillar | all | 10 | 137/160 | 0.562 |
| Résumé pillar | all ex 2021 | 9 | 125/144 | 0.514 |
| Résumé pillar | 2012-18 | 2 | 27/32 | 0.688 |
| Résumé pillar | 2019-26 | 8 | 110/128 | 0.531 |
| Résumé pillar | 2019-26 ex 2021 | 7 | 98/112 | 0.464 |
| WAB | all | 10 | 137/160 | 0.769 |
| WAB | all ex 2021 | 9 | 126/144 | 0.688 |
| WAB | 2012-18 | 2 | 27/32 | 0.594 |
| WAB | 2019-26 | 8 | 110/128 | 0.812 |
| WAB | 2019-26 ex 2021 | 7 | 99/112 | 0.714 |
| Default composite | all | 10 | 137/160 | 0.562 |
| Default composite | all ex 2021 | 9 | 125/144 | 0.514 |
| Default composite | 2012-18 | 2 | 27/32 | 0.688 |
| Default composite | 2019-26 | 8 | 110/128 | 0.531 |
| Default composite | 2019-26 ex 2021 | 7 | 98/112 | 0.464 |

### Per season (overlap / line MAE)

| season | AdjEM (prior) | Résumé pillar | WAB | NET | Default composite |
|---|---|---|---|---|---|
| 2017 | 12/16 / 1.562 | 13/16 / 0.812 | 13/16 / 0.625 | — | 13/16 / 0.812 |
| 2018 | 13/16 / 1.125 | 14/16 / 0.562 | 14/16 / 0.562 | — | 14/16 / 0.562 |
| 2019 | 13/16 / 0.562 | 13/16 / 0.500 | 13/16 / 0.812 | — | 13/16 / 0.500 |
| 2020 | 11/16 / 1.000 | 14/16 / 0.375 | 15/16 / 0.750 | — | 14/16 / 0.375 |
| 2021 | 12/16 / 1.562 | 12/16 / 1.000 | 11/16 / 1.500 | — | 12/16 / 1.000 |
| 2022 | 14/16 / 1.312 | 15/16 / 0.312 | 15/16 / 1.000 | — | 15/16 / 0.312 |
| 2023 | 11/16 / 1.375 | 12/16 / 0.625 | 13/16 / 0.625 | — | 12/16 / 0.625 |
| 2024 | 12/16 / 1.125 | 15/16 / 0.438 | 15/16 / 0.500 | — | 15/16 / 0.438 |
| 2025 | 12/16 / 0.875 | 14/16 / 0.562 | 13/16 / 0.812 | — | 14/16 / 0.562 |
| 2026 | 14/16 / 0.688 | 15/16 / 0.438 | 15/16 / 0.500 | — | 15/16 / 0.438 |

## Default composite per date

| date | kind | N | pool | pillar r | VIF | H2H moves |
|---|---|---|---|---|---|---|
| 2012-03-11 | selection | 346 | 110 | 0.914 | 6.10 | 0 |
| 2013-03-17 | selection | 347 | 114 | 0.904 | 5.47 | 0 |
| 2014-03-16 | selection | 351 | 114 | 0.931 | 7.49 | 0 |
| 2015-03-15 | selection | 351 | 110 | 0.952 | 10.59 | 0 |
| 2016-03-13 | selection | 351 | 113 | 0.912 | 5.96 | 0 |
| 2017-02-11 | reveal | 351 | 112 | 0.934 | 7.82 | 0 |
| 2017-03-12 | selection | 351 | 110 | 0.946 | 9.56 | 0 |
| 2018-02-11 | reveal | 351 | 112 | 0.929 | 7.32 | 0 |
| 2018-03-11 | selection | 351 | 111 | 0.948 | 9.89 | 0 |
| 2019-02-09 | reveal | 353 | 117 | 0.920 | 6.48 | 0 |
| 2019-03-17 | selection | 353 | 111 | 0.950 | 10.31 | 0 |
| 2020-02-08 | reveal | 353 | 117 | 0.921 | 6.63 | 0 |
| 2021-02-13 | reveal | 347 | 118 | 0.884 | 4.59 | 0 |
| 2021-03-14 | selection | 347 | 110 | 0.919 | 6.41 | 0 |
| 2022-02-19 | reveal | 358 | 112 | 0.890 | 4.80 | 0 |
| 2022-03-13 | selection | 358 | 115 | 0.919 | 6.46 | 0 |
| 2023-02-18 | reveal | 363 | 113 | 0.906 | 5.58 | 0 |
| 2023-03-12 | selection | 363 | 112 | 0.903 | 5.44 | 0 |
| 2024-02-17 | reveal | 362 | 109 | 0.912 | 5.95 | 0 |
| 2024-03-17 | selection | 362 | 109 | 0.929 | 7.32 | 0 |
| 2025-02-15 | reveal | 364 | 112 | 0.935 | 7.94 | 0 |
| 2025-03-16 | selection | 364 | 111 | 0.951 | 10.56 | 0 |
| 2026-02-21 | reveal | 365 | 111 | 0.947 | 9.67 | 0 |
| 2026-03-15 | selection | 365 | 110 | 0.951 | 10.48 | 0 |
