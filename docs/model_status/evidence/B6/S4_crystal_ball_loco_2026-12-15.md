# S4 (3): NBA Crystal Ball, leave-one-champion-out

Run 2026-12-15T02:19:31+00:00 at 7232d05. Seasons 2016–2026 (11 champions; seeds and playoff finishes exist only from 2016). Ratings are the local re-centred rows (ranks and z-scores are unaffected by centring); MPR is the local database's. **Leave-one-out**: every threshold is refit on the other 10 seasons by `backtest_nba_checklist`'s own rule and grids (most champions captured, then fewest team-seasons passing). **Shipped**: the thresholds in the code, derived on 2016–2025, so 2026 is the only season they never saw. FFI weights (derived on 2016–2026) are not refit.

Running the selection rule on 2016–2025 here gives the shipped thresholds except star_player 4 (shipped 5). MPR was recomputed after the thresholds were set (local values dated 2026-11-18); champions' best roster MPR now: 2022 GSW 6.72, 2023 DEN 11.59, 2024 BOS 4.49, 2025 OKC 7.71, 2026 NYK 6.74.

## Where the champion ranks in its season

Teams ordered by criteria passed (ties by net rating, as the page sorts), vs by record and by adjusted net rating.

| Ordering | Mean rank | Median | #1 | Top 3 | Top 5 | Worst |
|---|---|---|---|---|---|---|
| best record | 3.09 | 3 | 3/11 | 8/11 | 9/11 | 7 |
| top net rating | 3.36 | 3 | 3/11 | 7/11 | 9/11 | 7 |
| checklist (leave-one-out) | 2.82 | 2 | 2/11 | 8/11 | 10/11 | 6 |
| checklist (shipped) | 2.36 | 2 | 3/11 | 8/11 | 11/11 | 5 |

## Flagged sets of the same size

A team is flagged when it passes at least k of the 10 criteria. The two simple rules flag the same number of teams in each season: best regular-season record, and top adjusted net rating.

| Thresholds | k | Rule | Champions | Flagged per season (min–max) | Title rate | Finals rate | Conf. finals rate |
|---|---|---|---|---|---|---|---|
| leave-one-out | ≥10 | Crystal Ball | 5/11 | 2.00 (0–4) | 0.227 | 0.318 | 0.591 |
| leave-one-out | ≥10 | Best record | 4/11 | 2.00 (0–4) | 0.182 | 0.318 | 0.545 |
| leave-one-out | ≥10 | Top net rating | 4/11 | 2.00 (0–4) | 0.182 | 0.364 | 0.636 |
| leave-one-out | ≥9 | Crystal Ball | 9/11 | 3.73 (2–5) | 0.220 | 0.317 | 0.537 |
| leave-one-out | ≥9 | Best record | 8/11 | 3.73 (2–5) | 0.195 | 0.268 | 0.488 |
| leave-one-out | ≥9 | Top net rating | 7/11 | 3.73 (2–5) | 0.171 | 0.293 | 0.512 |
| leave-one-out | ≥8 | Crystal Ball | 10/11 | 4.73 (4–6) | 0.192 | 0.288 | 0.481 |
| leave-one-out | ≥8 | Best record | 9/11 | 4.73 (4–6) | 0.173 | 0.269 | 0.519 |
| leave-one-out | ≥8 | Top net rating | 8/11 | 4.73 (4–6) | 0.154 | 0.250 | 0.462 |
| shipped (in-sample through 2025) | ≥10 | Crystal Ball | 6/11 | 2.00 (0–4) | 0.273 | 0.364 | 0.636 |
| shipped (in-sample through 2025) | ≥10 | Best record | 4/11 | 2.00 (0–4) | 0.182 | 0.318 | 0.545 |
| shipped (in-sample through 2025) | ≥10 | Top net rating | 4/11 | 2.00 (0–4) | 0.182 | 0.364 | 0.636 |
| shipped (in-sample through 2025) | ≥9 | Crystal Ball | 9/11 | 3.64 (2–5) | 0.225 | 0.325 | 0.550 |
| shipped (in-sample through 2025) | ≥9 | Best record | 8/11 | 3.64 (2–5) | 0.200 | 0.275 | 0.475 |
| shipped (in-sample through 2025) | ≥9 | Top net rating | 7/11 | 3.64 (2–5) | 0.175 | 0.300 | 0.525 |
| shipped (in-sample through 2025) | ≥8 | Crystal Ball | 11/11 | 4.55 (3–6) | 0.220 | 0.320 | 0.520 |
| shipped (in-sample through 2025) | ≥8 | Best record | 9/11 | 4.55 (3–6) | 0.180 | 0.280 | 0.540 |
| shipped (in-sample through 2025) | ≥8 | Top net rating | 8/11 | 4.55 (3–6) | 0.160 | 0.260 | 0.460 |

## Per champion

| Season | Champion | Record rank | Net rank | Passed, leave-one-out (rank) | Failed when held out | Passed, shipped (rank) |
|---|---|---|---|---|---|---|
| 2016 | CLE | 3 | 5 | 10/10 (2) | — | 10/10 (2) |
| 2017 | GSW | 1 | 1 | 10/10 (1) | — | 10/10 (1) |
| 2018 | GSW | 3 | 2 | 8/10 (4) | tov_edge_z, no_glaring_weakness | 8/10 (4) |
| 2019 | TOR | 2 | 3 | 10/10 (2) | — | 10/10 (2) |
| 2020 | LAL | 3 | 3 | 10/10 (2) | — | 10/10 (2) |
| 2021 | MIL | 7 | 6 | 10/10 (3) | — | 10/10 (2) |
| 2022 | GSW | 3 | 3 | 9/10 (3) | elite_offense | 10/10 (1) |
| 2023 | DEN | 4 | 7 | 6/10 (6) | net_rating_rank, net_rating_z, elite_defense, tov_edge_z | 8/10 (4) |
| 2024 | BOS | 1 | 1 | 9/10 (1) | star_player | 9/10 (1) |
| 2025 | OKC | 1 | 1 | 9/10 (2) | no_glaring_weakness | 9/10 (2) |
| 2026 | NYK | 6 | 5 | 9/10 (5) | efg_margin_z | 9/10 (5) |

## Thresholds that change when a season is left out

Shipped: net_rating_rank 7, net_rating_z 1.0, top_conference_seed 3, elite_offense 15, elite_defense 18, ffi_z 0.75, efg_margin_z 0.75, tov_edge_z -0.5, no_glaring_weakness 25, star_player 5.

| Held out | Refit differs from shipped |
|---|---|
| 2016 | efg_margin_z → 0.5, star_player → 4 |
| 2017 | efg_margin_z → 0.5, star_player → 4 |
| 2018 | efg_margin_z → 0.5, star_player → 4 |
| 2019 | efg_margin_z → 0.5, star_player → 4 |
| 2020 | efg_margin_z → 0.5, star_player → 4 |
| 2021 | efg_margin_z → 0.5, star_player → 4 |
| 2022 | elite_offense → 12, efg_margin_z → 0.5, star_player → 4 |
| 2023 | net_rating_rank → 6, elite_defense → 10, efg_margin_z → 0.5, star_player → 4 |
| 2024 | efg_margin_z → 0.5, star_player → 6 |
| 2025 | efg_margin_z → 0.5, star_player → 4 |
| 2026 | star_player → 4 |

