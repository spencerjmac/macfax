# Power 30 selection with held-out checks (Task 7.4)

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
- start: `w 1 · current · τ 0 · P 100 · C 25`; folds [2019, 2021, 2022, 2023, 2024, 2025, 2026]; reveal-only training seasons [2020]; adoption margin 0.05; 25 configs evaluated in 3s
- C = 1000 stands for uncapped: no clip can bind (game value is z-scored, so the scale is irrelevant).

Objective = 0.5 × mean SS top-40 line MAE + 0.5 × mean reveal line MAE (lower is better). A season's objective is the mean of its two; held-out objective = mean over held-out seasons.

## Step 1 — margin cap C, leave one season out

**Candidates** — NET era pooled (7 Selection Sundays, 8 reveals); held-out column = mean of the 7 season objectives (no selection, so these are fixed-config numbers).

| config | objective | SS line MAE | reveal line MAE | top-40 ρ | hits | mean season objective | better / worse vs current |
|---|---|---|---|---|---|---|---|
| w 1 · current · τ 0 · P 100 · C 15 (current) | 0.7569 | 0.9357 | 0.5781 | 0.8916 | 231/255 | 0.7536 | — |
| w 1 · current · τ 0 · P 100 · C 20 | 0.7202 | 0.8857 | 0.5547 | 0.9001 | 235/255 | 0.7241 | 4 / 2 |
| w 1 · current · τ 0 · P 100 · C 25 | 0.7013 | 0.8714 | 0.5312 | 0.9025 | 236/255 | 0.7125 | 5 / 2 |
| w 1 · current · τ 0 · P 100 · C 30 | 0.6708 | 0.8571 | 0.4844 | 0.9070 | 237/255 | 0.6830 | 5 / 2 |
| w 1 · current · τ 0 · P 100 · C 40 | 0.6636 | 0.8429 | 0.4844 | 0.9051 | 236/255 | 0.6759 | 5 / 2 |
| w 1 · current · τ 0 · P 100 · C 1000 | 0.6330 | 0.8286 | 0.4375 | 0.9028 | 235/255 | 0.6420 | 6 / 1 |

Per season (objective / SS MAE / reveal MAE / top-40 ρ / hits):

| season | w 1 · current · τ 0 · P 100 · C 15 | w 1 · current · τ 0 · P 100 · C 20 | w 1 · current · τ 0 · P 100 · C 25 | w 1 · current · τ 0 · P 100 · C 30 | w 1 · current · τ 0 · P 100 · C 40 | w 1 · current · τ 0 · P 100 · C 1000 |
|---|---|---|---|---|---|---|
| 2019 | 0.662 / 0.70 / 0.625 / 0.928 / 31 | 0.662 / 0.70 / 0.625 / 0.935 / 31 | 0.600 / 0.70 / 0.500 / 0.937 / 31 | 0.537 / 0.70 / 0.375 / 0.938 / 32 | 0.537 / 0.70 / 0.375 / 0.934 / 32 | 0.481 / 0.65 / 0.312 / 0.935 / 31 |
| 2021 | 1.150 / 1.30 / 1.000 / 0.806 / 33 | 1.125 / 1.25 / 1.000 / 0.828 / 34 | 1.100 / 1.20 / 1.000 / 0.830 / 35 | 1.038 / 1.20 / 0.875 / 0.834 / 35 | 1.012 / 1.15 / 0.875 / 0.821 / 35 | 1.038 / 1.20 / 0.875 / 0.817 / 35 |
| 2022 | 0.613 / 0.85 / 0.375 / 0.910 / 30 | 0.556 / 0.80 / 0.312 / 0.915 / 31 | 0.556 / 0.80 / 0.312 / 0.923 / 31 | 0.556 / 0.80 / 0.312 / 0.925 / 31 | 0.556 / 0.80 / 0.312 / 0.919 / 31 | 0.475 / 0.70 / 0.250 / 0.917 / 31 |
| 2023 | 0.850 / 1.20 / 0.500 / 0.837 / 34 | 0.931 / 1.30 / 0.562 / 0.831 / 34 | 0.963 / 1.30 / 0.625 / 0.822 / 34 | 0.906 / 1.25 / 0.562 / 0.840 / 34 | 0.963 / 1.30 / 0.625 / 0.841 / 34 | 0.900 / 1.30 / 0.500 / 0.843 / 34 |
| 2024 | 0.700 / 1.15 / 0.250 / 0.868 / 32 | 0.744 / 1.05 / 0.438 / 0.877 / 33 | 0.719 / 1.00 / 0.438 / 0.889 / 33 | 0.756 / 0.95 / 0.562 / 0.900 / 33 | 0.787 / 0.95 / 0.625 / 0.902 / 33 | 0.675 / 0.85 / 0.500 / 0.905 / 33 |
| 2025 | 0.694 / 0.70 / 0.688 / 0.929 / 36 | 0.581 / 0.60 / 0.562 / 0.944 / 36 | 0.581 / 0.60 / 0.562 / 0.947 / 36 | 0.519 / 0.60 / 0.438 / 0.946 / 36 | 0.431 / 0.55 / 0.312 / 0.948 / 36 | 0.456 / 0.60 / 0.312 / 0.939 / 36 |
| 2026 | 0.606 / 0.65 / 0.562 / 0.964 / 35 | 0.469 / 0.50 / 0.438 / 0.971 / 36 | 0.469 / 0.50 / 0.438 / 0.968 / 36 | 0.469 / 0.50 / 0.438 / 0.967 / 36 | 0.444 / 0.45 / 0.438 / 0.971 / 35 | 0.469 / 0.50 / 0.438 / 0.965 / 35 |
| 2020 (reveal only) | — / — / 0.625 / — / — | — / — / 0.500 / — / — | — / — / 0.375 / — / — | — / — / 0.312 / — / — | — / — / 0.312 / — / — | — / — / 0.312 / — / — |

RPI era, for transparency (Selection Sundays 2012–18, reveals 2017–18):

| config | objective | SS line MAE | reveal line MAE | top-40 ρ | hits |
|---|---|---|---|---|---|
| w 1 · current · τ 0 · P 100 · C 15 | 0.8634 | 0.9143 | 0.8125 | 0.9028 | 227/254 |
| w 1 · current · τ 0 · P 100 · C 20 | 0.7795 | 0.8714 | 0.6875 | 0.9083 | 232/254 |
| w 1 · current · τ 0 · P 100 · C 25 | 0.8009 | 0.9143 | 0.6875 | 0.9067 | 233/254 |
| w 1 · current · τ 0 · P 100 · C 30 | 0.8009 | 0.9143 | 0.6875 | 0.9058 | 232/254 |
| w 1 · current · τ 0 · P 100 · C 40 | 0.7696 | 0.9143 | 0.6250 | 0.9014 | 232/254 |
| w 1 · current · τ 0 · P 100 · C 1000 | 0.8286 | 0.9071 | 0.7500 | 0.9021 | 231/254 |

| held-out season | C chosen on the other 6 | training objective | held-out objective | fixed C 15 held-out |
|---|---|---|---|---|
| 2019 | 1000 | 0.6568 | 0.4813 | 0.6625 |
| 2021 | 1000 | 0.5708 | 1.0375 | 1.1500 |
| 2022 | 1000 | 0.6571 | 0.4750 | 0.6125 |
| 2023 | 1000 | 0.5893 | 0.9000 | 0.8500 |
| 2024 | 1000 | 0.6268 | 0.6750 | 0.7000 |
| 2025 | 1000 | 0.6610 | 0.4562 | 0.6937 |
| 2026 | 1000 | 0.6604 | 0.4688 | 0.6062 |

Pooled held-out: LOSO-chosen C 0.6420 vs fixed C 15 0.7536 (gap +0.1116). **Adopted C = 1000**.

## Step 2 — one re-check of weights, τ, P under the adopted C

Rule as in 7.3: the best challenger is adopted only if it beats the current config by ≥ 0.05 full NET-era objective. The held-out line applies the same rule on each fold's training seasons.

### weights

**Candidates** — NET era pooled (7 Selection Sundays, 8 reveals); held-out column = mean of the 7 season objectives (no selection, so these are fixed-config numbers).

| config | objective | SS line MAE | reveal line MAE | top-40 ρ | hits | mean season objective | better / worse vs current |
|---|---|---|---|---|---|---|---|
| w 1 · current · τ 0 · P 100 · C 1000 (current) | 0.6330 | 0.8286 | 0.4375 | 0.9028 | 235/255 | 0.6420 | — |
| w 1 · equal · τ 0 · P 100 · C 1000 | 0.6480 | 0.8429 | 0.4531 | 0.9047 | 235/255 | 0.6580 | 1 / 3 |
| w 1 · WAB-heavy · τ 0 · P 100 · C 1000 | 0.6658 | 0.8786 | 0.4531 | 0.9049 | 237/255 | 0.6759 | 0 / 7 |

Per season (objective / SS MAE / reveal MAE / top-40 ρ / hits):

| season | w 1 · current · τ 0 · P 100 · C 1000 | w 1 · equal · τ 0 · P 100 · C 1000 | w 1 · WAB-heavy · τ 0 · P 100 · C 1000 |
|---|---|---|---|
| 2019 | 0.481 / 0.65 / 0.312 / 0.935 / 31 | 0.537 / 0.70 / 0.375 / 0.934 / 31 | 0.562 / 0.75 / 0.375 / 0.937 / 31 |
| 2021 | 1.038 / 1.20 / 0.875 / 0.817 / 35 | 1.038 / 1.20 / 0.875 / 0.826 / 35 | 1.062 / 1.25 / 0.875 / 0.826 / 35 |
| 2022 | 0.475 / 0.70 / 0.250 / 0.917 / 31 | 0.525 / 0.80 / 0.250 / 0.920 / 31 | 0.525 / 0.80 / 0.250 / 0.917 / 31 |
| 2023 | 0.900 / 1.30 / 0.500 / 0.843 / 34 | 0.875 / 1.25 / 0.500 / 0.843 / 34 | 0.906 / 1.25 / 0.562 / 0.841 / 35 |
| 2024 | 0.675 / 0.85 / 0.500 / 0.905 / 33 | 0.675 / 0.85 / 0.500 / 0.904 / 33 | 0.700 / 0.90 / 0.500 / 0.902 / 33 |
| 2025 | 0.456 / 0.60 / 0.312 / 0.939 / 36 | 0.487 / 0.60 / 0.375 / 0.942 / 36 | 0.481 / 0.65 / 0.312 / 0.947 / 36 |
| 2026 | 0.469 / 0.50 / 0.438 / 0.965 / 35 | 0.469 / 0.50 / 0.438 / 0.965 / 35 | 0.494 / 0.55 / 0.438 / 0.965 / 36 |
| 2020 (reveal only) | — / — / 0.312 / — / — | — / — / 0.312 / — / — | — / — / 0.312 / — / — |

RPI era, for transparency (Selection Sundays 2012–18, reveals 2017–18):

| config | objective | SS line MAE | reveal line MAE | top-40 ρ | hits |
|---|---|---|---|---|---|
| w 1 · current · τ 0 · P 100 · C 1000 | 0.8286 | 0.9071 | 0.7500 | 0.9021 | 231/254 |
| w 1 · equal · τ 0 · P 100 · C 1000 | 0.8250 | 0.9000 | 0.7500 | 0.9040 | 232/254 |
| w 1 · WAB-heavy · τ 0 · P 100 · C 1000 | 0.7638 | 0.8714 | 0.6562 | 0.9093 | 232/254 |

Best challenger w 1 · equal · τ 0 · P 100 · C 1000: -0.0150 vs current. **Adopted: w 1 · current · τ 0 · P 100 · C 1000**.
Held-out view: rule applied per fold → 2019: current, 2021: current, 2022: current, 2023: current, 2024: current, 2025: current, 2026: current; pooled held-out 0.6420 vs current 0.6420.

### tau

**Candidates** — NET era pooled (7 Selection Sundays, 8 reveals); held-out column = mean of the 7 season objectives (no selection, so these are fixed-config numbers).

| config | objective | SS line MAE | reveal line MAE | top-40 ρ | hits | mean season objective | better / worse vs current |
|---|---|---|---|---|---|---|---|
| w 1 · current · τ 0 · P 100 · C 1000 (current) | 0.6330 | 0.8286 | 0.4375 | 0.9028 | 235/255 | 0.6420 | — |
| w 1 · current · τ 0.15 · P 100 · C 1000 | 0.6633 | 0.8500 | 0.4766 | 0.9013 | 235/255 | 0.6750 | 1 / 5 |
| w 1 · current · τ 0.3 · P 100 · C 1000 | 0.7042 | 0.8929 | 0.5156 | 0.8970 | 235/255 | 0.6964 | 1 / 6 |
| w 1 · current · τ 0.45 · P 100 · C 1000 | 0.7345 | 0.9143 | 0.5547 | 0.8940 | 235/255 | 0.7295 | 1 / 6 |

Per season (objective / SS MAE / reveal MAE / top-40 ρ / hits):

| season | w 1 · current · τ 0 · P 100 · C 1000 | w 1 · current · τ 0.15 · P 100 · C 1000 | w 1 · current · τ 0.3 · P 100 · C 1000 | w 1 · current · τ 0.45 · P 100 · C 1000 |
|---|---|---|---|---|
| 2019 | 0.481 / 0.65 / 0.312 / 0.935 / 31 | 0.569 / 0.70 / 0.438 / 0.937 / 31 | 0.562 / 0.75 / 0.375 / 0.937 / 31 | 0.625 / 0.75 / 0.500 / 0.936 / 32 |
| 2021 | 1.038 / 1.20 / 0.875 / 0.817 / 35 | 1.069 / 1.20 / 0.938 / 0.820 / 35 | 1.075 / 1.15 / 1.000 / 0.825 / 35 | 1.231 / 1.40 / 1.062 / 0.796 / 34 |
| 2022 | 0.475 / 0.70 / 0.250 / 0.917 / 31 | 0.500 / 0.75 / 0.250 / 0.912 / 31 | 0.500 / 0.75 / 0.250 / 0.923 / 31 | 0.506 / 0.70 / 0.312 / 0.925 / 31 |
| 2023 | 0.900 / 1.30 / 0.500 / 0.843 / 34 | 0.900 / 1.30 / 0.500 / 0.839 / 34 | 1.044 / 1.40 / 0.688 / 0.817 / 34 | 1.019 / 1.35 / 0.688 / 0.824 / 34 |
| 2024 | 0.675 / 0.85 / 0.500 / 0.905 / 33 | 0.681 / 0.80 / 0.562 / 0.897 / 33 | 0.644 / 0.85 / 0.438 / 0.895 / 33 | 0.644 / 0.85 / 0.438 / 0.895 / 33 |
| 2025 | 0.456 / 0.60 / 0.312 / 0.939 / 36 | 0.562 / 0.75 / 0.375 / 0.938 / 36 | 0.531 / 0.75 / 0.312 / 0.933 / 36 | 0.531 / 0.75 / 0.312 / 0.933 / 36 |
| 2026 | 0.469 / 0.50 / 0.438 / 0.965 / 35 | 0.444 / 0.45 / 0.438 / 0.965 / 35 | 0.519 / 0.60 / 0.438 / 0.950 / 35 | 0.550 / 0.60 / 0.500 / 0.950 / 35 |
| 2020 (reveal only) | — / — / 0.312 / — / — | — / — / 0.312 / — / — | — / — / 0.625 / — / — | — / — / 0.625 / — / — |

RPI era, for transparency (Selection Sundays 2012–18, reveals 2017–18):

| config | objective | SS line MAE | reveal line MAE | top-40 ρ | hits |
|---|---|---|---|---|---|
| w 1 · current · τ 0 · P 100 · C 1000 | 0.8286 | 0.9071 | 0.7500 | 0.9021 | 231/254 |
| w 1 · current · τ 0.15 · P 100 · C 1000 | 0.8272 | 0.9357 | 0.7188 | 0.9017 | 231/254 |
| w 1 · current · τ 0.3 · P 100 · C 1000 | 0.7888 | 0.9214 | 0.6562 | 0.9020 | 229/254 |
| w 1 · current · τ 0.45 · P 100 · C 1000 | 0.8344 | 0.9500 | 0.7188 | 0.8960 | 228/254 |

Best challenger w 1 · current · τ 0.15 · P 100 · C 1000: -0.0302 vs current. **Adopted: w 1 · current · τ 0 · P 100 · C 1000**.
Held-out view: rule applied per fold → 2019: current, 2021: current, 2022: current, 2023: current, 2024: current, 2025: current, 2026: current; pooled held-out 0.6420 vs current 0.6420.

### pool

**Candidates** — NET era pooled (7 Selection Sundays, 8 reveals); held-out column = mean of the 7 season objectives (no selection, so these are fixed-config numbers).

| config | objective | SS line MAE | reveal line MAE | top-40 ρ | hits | mean season objective | better / worse vs current |
|---|---|---|---|---|---|---|---|
| w 1 · current · τ 0 · P 100 · C 1000 (current) | 0.6330 | 0.8286 | 0.4375 | 0.9028 | 235/255 | 0.6420 | — |
| w 1 · current · τ 0 · P 75 · C 1000 | 0.6334 | 0.8214 | 0.4453 | 0.9038 | 235/255 | 0.6429 | 2 / 1 |
| w 1 · current · τ 0 · P 150 · C 1000 | 0.6555 | 0.8500 | 0.4609 | 0.9036 | 234/255 | 0.6571 | 1 / 3 |

Per season (objective / SS MAE / reveal MAE / top-40 ρ / hits):

| season | w 1 · current · τ 0 · P 100 · C 1000 | w 1 · current · τ 0 · P 75 · C 1000 | w 1 · current · τ 0 · P 150 · C 1000 |
|---|---|---|---|
| 2019 | 0.481 / 0.65 / 0.312 / 0.935 / 31 | 0.537 / 0.70 / 0.375 / 0.934 / 31 | 0.481 / 0.65 / 0.312 / 0.936 / 31 |
| 2021 | 1.038 / 1.20 / 0.875 / 0.817 / 35 | 1.038 / 1.20 / 0.875 / 0.822 / 35 | 1.038 / 1.20 / 0.875 / 0.824 / 34 |
| 2022 | 0.475 / 0.70 / 0.250 / 0.917 / 31 | 0.475 / 0.70 / 0.250 / 0.917 / 31 | 0.500 / 0.75 / 0.250 / 0.918 / 31 |
| 2023 | 0.900 / 1.30 / 0.500 / 0.843 / 34 | 0.875 / 1.25 / 0.500 / 0.843 / 34 | 0.925 / 1.35 / 0.500 / 0.840 / 34 |
| 2024 | 0.675 / 0.85 / 0.500 / 0.905 / 33 | 0.675 / 0.85 / 0.500 / 0.903 / 33 | 0.756 / 0.95 / 0.562 / 0.905 / 33 |
| 2025 | 0.456 / 0.60 / 0.312 / 0.939 / 36 | 0.456 / 0.60 / 0.312 / 0.940 / 36 | 0.431 / 0.55 / 0.312 / 0.938 / 36 |
| 2026 | 0.469 / 0.50 / 0.438 / 0.965 / 35 | 0.444 / 0.45 / 0.438 / 0.967 / 35 | 0.469 / 0.50 / 0.438 / 0.965 / 35 |
| 2020 (reveal only) | — / — / 0.312 / — / — | — / — / 0.312 / — / — | — / — / 0.438 / — / — |

RPI era, for transparency (Selection Sundays 2012–18, reveals 2017–18):

| config | objective | SS line MAE | reveal line MAE | top-40 ρ | hits |
|---|---|---|---|---|---|
| w 1 · current · τ 0 · P 100 · C 1000 | 0.8286 | 0.9071 | 0.7500 | 0.9021 | 231/254 |
| w 1 · current · τ 0 · P 75 · C 1000 | 0.8094 | 0.9000 | 0.7188 | 0.9044 | 232/254 |
| w 1 · current · τ 0 · P 150 · C 1000 | 0.8442 | 0.9071 | 0.7812 | 0.9004 | 231/254 |

Best challenger w 1 · current · τ 0 · P 75 · C 1000: -0.0003 vs current. **Adopted: w 1 · current · τ 0 · P 100 · C 1000**.
Held-out view: rule applied per fold → 2019: current, 2021: current, 2022: current, 2023: current, 2024: current, 2025: current, 2026: current; pooled held-out 0.6420 vs current 0.6420.

## Step 3 — experiment 9: w sweep, leave one season out

| w | objective | SS line MAE | reveal line MAE | top-40 ρ | hits | mean season objective |
|---|---|---|---|---|---|---|
| 0.4 | 0.8811 | 1.0357 | 0.7266 | 0.8573 | 228/255 | 0.8929 |
| 0.45 | 0.8551 | 1.0071 | 0.7031 | 0.8640 | 228/255 | 0.8652 |
| 0.5 | 0.8363 | 0.9929 | 0.6797 | 0.8687 | 229/255 | 0.8446 |
| 0.55 | 0.8028 | 0.9571 | 0.6484 | 0.8738 | 231/255 | 0.8134 |
| 0.6 | 0.7843 | 0.9357 | 0.6328 | 0.8795 | 234/255 | 0.7937 |
| 0.65 | 0.7501 | 0.9143 | 0.5859 | 0.8851 | 234/255 | 0.7607 |
| 0.7 | 0.7469 | 0.9000 | 0.5938 | 0.8902 | 234/255 | 0.7491 |
| 0.75 | 0.7205 | 0.8786 | 0.5625 | 0.8955 | 234/255 | 0.7205 |
| 0.8 | 0.6860 | 0.8643 | 0.5078 | 0.8983 | 235/255 | 0.6866 |
| 0.85 | 0.6558 | 0.8429 | 0.4688 | 0.8998 | 236/255 | 0.6536 |
| 0.9 | 0.6448 | 0.8286 | 0.4609 | 0.9025 | 234/255 | 0.6464 |
| 0.95 | 0.6555 | 0.8500 | 0.4609 | 0.9027 | 233/255 | 0.6571 |
| 1 | 0.6330 | 0.8286 | 0.4375 | 0.9028 | 235/255 | 0.6420 |

| held-out season | w chosen on the other 6 | training objective | held-out objective | résumé alone held-out |
|---|---|---|---|---|
| 2019 | 1 | 0.6568 | 0.4813 | 0.4813 |
| 2021 | 1 | 0.5708 | 1.0375 | 1.0375 |
| 2022 | 1 | 0.6571 | 0.4750 | 0.4750 |
| 2023 | 1 | 0.5893 | 0.9000 | 0.9000 |
| 2024 | 1 | 0.6268 | 0.6750 | 0.6750 |
| 2025 | 1 | 0.6610 | 0.4562 | 0.4562 |
| 2026 | 1 | 0.6604 | 0.4688 | 0.4688 |

Pooled held-out: LOSO blend 0.6420 vs résumé alone 0.6420 (gap +0.0000). **Power weight stays 0 (w = 1)**.

## Step 4 — final config and held-out pass bar

**Final config: w 1 · current · τ 0 · P 100 · C 1000**

Held-out numbers: the whole pipeline (steps 1–3, with leave-one-season-out inside steps 1 and 3) is rerun on each fold's other six seasons plus the 2020 reveal; its config is scored on the held-out season. Baselines involve no selection.

| held-out season | config chosen on the other 6 | objective | SS MAE | reveal MAE | top-40 ρ | hits | AdjEM obj | WAB obj | NET SS MAE | NET ρ |
|---|---|---|---|---|---|---|---|---|---|---|
| 2019 | w 1 · current · τ 0 · P 100 · C 1000 (= final) | 0.4813 | 0.65 | 0.312 | 0.935 | 31/36 | 0.6813 | 0.8063 | 0.65 | 0.915 |
| 2021 | w 1 · current · τ 0 · P 100 · C 1000 (= final) | 1.0375 | 1.20 | 0.875 | 0.817 | 35/37 | 1.5562 | 1.4500 | 1.15 | 0.813 |
| 2022 | w 1 · current · τ 0 · P 100 · C 1000 (= final) | 0.4750 | 0.70 | 0.250 | 0.917 | 31/36 | 1.3813 | 1.0250 | 1.15 | 0.836 |
| 2023 | w 1 · current · τ 0 · P 100 · C 1000 (= final) | 0.9000 | 1.30 | 0.500 | 0.843 | 34/36 | 1.6125 | 0.9875 | 1.70 | 0.749 |
| 2024 | w 1 · current · τ 0 · P 100 · C 1000 (= final) | 0.6750 | 0.85 | 0.500 | 0.905 | 33/36 | 1.0875 | 0.8500 | 1.10 | 0.862 |
| 2025 | w 1 · current · τ 0 · P 100 · C 1000 (= final) | 0.4562 | 0.60 | 0.312 | 0.939 | 36/37 | 0.9625 | 0.9062 | 1.05 | 0.859 |
| 2026 | w 1 · current · τ 0 · P 100 · C 1000 (= final) | 0.4688 | 0.50 | 0.438 | 0.965 | 35/37 | 0.7188 | 0.6250 | 0.60 | 0.958 |

| pooled held-out | objective | SS line MAE | reveal line MAE | top-40 ρ | hits |
|---|---|---|---|---|---|
| Power 30 (nested) | 0.6420 | 0.8286 | 0.4554 | 0.9028 | 235/255 |
| AdjEM (prior) | 1.1429 | 1.2143 | 1.0714 | 0.8150 | 216/255 |
| WAB | 0.9500 | 1.0786 | 0.8214 | 0.8756 | 235/255 |
| NET (Selection Sunday only) | — | 1.0571 | — | 0.8557 | 225/255 |

Pass bar (seasons of 7, held-out): objective better than AdjEM 7, than WAB 7; SS line MAE better than NET 5; top-40 ρ better than NET 7.

In-sample numbers for the final config (not used for claims):

| config | objective | SS line MAE | reveal line MAE | top-40 ρ | hits |
|---|---|---|---|---|---|
| w 1 · current · τ 0 · P 100 · C 1000 | 0.6330 | 0.8286 | 0.4375 | 0.9028 | 235/255 |

RPI era, for transparency:

| config | objective | SS line MAE | reveal line MAE | top-40 ρ | hits |
|---|---|---|---|---|---|
| w 1 · current · τ 0 · P 100 · C 1000 | 0.8286 | 0.9071 | 0.7500 | 0.9021 | 231/254 |
| AdjEM (prior) | 1.3933 | 1.4429 | 1.3438 | 0.7721 | 213/254 |
| WAB | 0.7112 | 0.8286 | 0.5938 | 0.9226 | 228/254 |
