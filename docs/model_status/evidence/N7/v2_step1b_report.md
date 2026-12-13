# Power 30 v2, step 1: résumé + AdjEM blend against the AP poll

- commit: `8c0993a17f20183bb1af92f1b2776dc163287cdc`
- data_fingerprint: `e31eadd89398516a`
- code_hash: `919e218ca312a192`
- cache: `13 hits, 177 solved (/home/spencer/.cache/macfax/power30)`
- runtime_s: `871.6`
- seasons: [2012, 2013, 2014, 2015, 2016, 2017, 2018, 2019, 2021, 2022, 2023, 2024, 2025, 2026] (14); poll dates: 190 (every AP poll whose as-of Sunday is Dec 12 … Selection Sunday; as-of = the Sunday before the poll's Monday)
- AP-listed teams per poll (Top 25 + others receiving votes): median 40.0, min 33

## Selection (leave one season out)

Objectives over the training seasons: **borda** = sum of the candidate's rank on pooled 7-day prediction and its rank on mean top-40 ρ (primary); **pred7** = pooled 7-day prediction alone; **rho** = mean top-40 ρ alone. Pools: static w only, or static + time-varying.

| objective | pool | full-sample pick | fold picks |
|---|---|---|---|
| borda | all | ramp 0.0→0.9 | ramp 0.0→0.9 ×13; ramp 0.1→0.9 ×1 |
| borda | static | w=0.6 | w=0.6 ×10; w=0.5 ×4 |
| pred7 | all | ramp 0.0→0.3 | ramp 0.0→0.3 ×13; ramp 0.0→0.4 ×1 |
| pred7 | static | w=0.0 | w=0.0 ×13; w=0.1 ×1 |
| rho | all | ramp 0.2→1.0 | ramp 0.2→1.0 ×11; ramp 0.4→1.0 ×3 |
| rho | static | w=0.7 | w=0.6 ×2; w=0.7 ×11; w=0.8 ×1 |

### Held-out: borda, static pool

Each season scored with the setting chosen without it.

| season | held-out pick | 7-day pred (AP) | ROS pred (AP) | top-40 ρ (AP) | stability median (AP) |
|---|---|---|---|---|---|
| 2012 | w=0.6 | 60.0% (60.0%), n 135 | 63.1% (63.9%) | 0.680 (0.751) | 2.0 (3.0) |
| 2013 | w=0.6 | 54.2% (54.9%), n 144 | 55.8% (55.8%) | 0.606 (0.701) | 2.0 (3.0) |
| 2014 | w=0.6 | 54.7% (47.8%), n 139 | 52.2% (53.7%) | 0.670 (0.677) | 2.0 (3.0) |
| 2015 | w=0.6 | 66.2% (60.5%), n 157 | 65.3% (64.0%) | 0.800 (0.822) | 2.0 (2.0) |
| 2016 | w=0.5 | 59.9% (60.8%), n 172 | 59.9% (62.4%) | 0.704 (0.723) | 2.0 (3.0) |
| 2017 | w=0.5 | 61.8% (60.5%), n 157 | 62.7% (62.9%) | 0.797 (0.834) | 2.0 (2.0) |
| 2018 | w=0.6 | 63.3% (58.2%), n 158 | 61.6% (58.8%) | 0.801 (0.772) | 2.0 (3.0) |
| 2019 | w=0.6 | 63.3% (60.5%), n 147 | 59.9% (60.3%) | 0.804 (0.825) | 2.0 (2.0) |
| 2021 | w=0.6 | 54.0% (55.2%), n 163 | 59.9% (58.1%) | 0.641 (0.670) | 3.0 (3.0) |
| 2022 | w=0.5 | 63.7% (61.0%), n 168 | 62.2% (61.9%) | 0.790 (0.791) | 2.0 (2.0) |
| 2023 | w=0.6 | 60.0% (55.4%), n 185 | 59.0% (57.5%) | 0.758 (0.832) | 2.0 (3.0) |
| 2024 | w=0.6 | 60.3% (57.9%), n 184 | 63.2% (61.6%) | 0.818 (0.826) | 2.0 (2.0) |
| 2025 | w=0.5 | 57.9% (59.9%), n 202 | 62.4% (59.6%) | 0.753 (0.721) | 2.0 (2.0) |
| 2026 | w=0.6 | 65.6% (63.7%), n 160 | 63.8% (64.1%) | 0.830 (0.864) | 2.0 (2.0) |

Held-out pooled: 7-day 60.4% vs AP 58.4%; ROS 60.9% vs AP 60.4%; ρ 0.746 vs AP 0.772; stability median 2.0 (mean 2.93) vs AP 2.0 (3.27).

Seasons beating AP (win-tie-loss): pred7 9-1-4; ros 8-0-6; rho 2-0-12; stab 6-8-0

### Held-out: borda, all pool

Each season scored with the setting chosen without it.

| season | held-out pick | 7-day pred (AP) | ROS pred (AP) | top-40 ρ (AP) | stability median (AP) |
|---|---|---|---|---|---|
| 2012 | ramp 0.0→0.9 | 59.3% (60.0%), n 135 | 62.0% (63.9%) | 0.650 (0.751) | 2.0 (3.0) |
| 2013 | ramp 0.0→0.9 | 54.9% (54.9%), n 144 | 55.8% (55.8%) | 0.629 (0.701) | 2.0 (3.0) |
| 2014 | ramp 0.0→0.9 | 53.2% (47.8%), n 139 | 50.9% (53.7%) | 0.674 (0.677) | 2.0 (3.0) |
| 2015 | ramp 0.0→0.9 | 66.2% (60.5%), n 157 | 65.8% (64.0%) | 0.787 (0.822) | 2.0 (2.0) |
| 2016 | ramp 0.0→0.9 | 59.9% (60.8%), n 172 | 60.7% (62.4%) | 0.708 (0.723) | 2.0 (3.0) |
| 2017 | ramp 0.0→0.9 | 65.0% (60.5%), n 157 | 63.6% (62.9%) | 0.806 (0.834) | 2.0 (2.0) |
| 2018 | ramp 0.0→0.9 | 65.8% (58.2%), n 158 | 62.3% (58.8%) | 0.803 (0.772) | 2.0 (3.0) |
| 2019 | ramp 0.0→0.9 | 64.6% (60.5%), n 147 | 60.4% (60.3%) | 0.810 (0.825) | 2.0 (2.0) |
| 2021 | ramp 0.0→0.9 | 55.8% (55.2%), n 163 | 60.2% (58.1%) | 0.629 (0.670) | 3.0 (3.0) |
| 2022 | ramp 0.0→0.9 | 64.9% (61.0%), n 168 | 63.0% (61.9%) | 0.811 (0.791) | 2.0 (2.0) |
| 2023 | ramp 0.1→0.9 | 57.3% (55.4%), n 185 | 57.4% (57.5%) | 0.755 (0.832) | 2.0 (3.0) |
| 2024 | ramp 0.0→0.9 | 58.2% (57.9%), n 184 | 62.4% (61.6%) | 0.824 (0.826) | 2.0 (2.0) |
| 2025 | ramp 0.0→0.9 | 60.9% (59.9%), n 202 | 63.9% (59.6%) | 0.787 (0.721) | 2.0 (2.0) |
| 2026 | ramp 0.0→0.9 | 66.2% (63.7%), n 160 | 64.8% (64.1%) | 0.834 (0.864) | 2.0 (2.0) |

Held-out pooled: 7-day 60.9% vs AP 58.4%; ROS 61.1% vs AP 60.4%; ρ 0.750 vs AP 0.772; stability median 2.0 (mean 2.88) vs AP 2.0 (3.27).

Seasons beating AP (win-tie-loss): pred7 11-1-2; ros 10-0-4; rho 3-0-11; stab 6-8-0

### Held-out: pred7, static pool

Each season scored with the setting chosen without it.

| season | held-out pick | 7-day pred (AP) | ROS pred (AP) | top-40 ρ (AP) | stability median (AP) |
|---|---|---|---|---|---|
| 2012 | w=0.0 | 60.0% (60.0%), n 135 | 63.2% (63.9%) | 0.570 (0.751) | 2.0 (3.0) |
| 2013 | w=0.0 | 54.2% (54.9%), n 144 | 54.9% (55.8%) | 0.577 (0.701) | 2.0 (3.0) |
| 2014 | w=0.0 | 51.8% (47.8%), n 139 | 51.4% (53.7%) | 0.613 (0.677) | 2.0 (3.0) |
| 2015 | w=0.0 | 67.5% (60.5%), n 157 | 65.4% (64.0%) | 0.743 (0.822) | 1.0 (2.0) |
| 2016 | w=0.0 | 59.3% (60.8%), n 172 | 60.8% (62.4%) | 0.676 (0.723) | 2.0 (3.0) |
| 2017 | w=0.0 | 63.1% (60.5%), n 157 | 63.2% (62.9%) | 0.742 (0.834) | 2.0 (2.0) |
| 2018 | w=0.0 | 65.8% (58.2%), n 158 | 62.9% (58.8%) | 0.785 (0.772) | 2.0 (3.0) |
| 2019 | w=0.0 | 64.6% (60.5%), n 147 | 61.2% (60.3%) | 0.793 (0.825) | 2.0 (2.0) |
| 2021 | w=0.1 | 55.8% (55.2%), n 163 | 60.9% (58.1%) | 0.604 (0.670) | 2.0 (3.0) |
| 2022 | w=0.0 | 61.9% (61.0%), n 168 | 63.8% (61.9%) | 0.750 (0.791) | 1.0 (2.0) |
| 2023 | w=0.0 | 59.5% (55.4%), n 185 | 56.9% (57.5%) | 0.690 (0.832) | 2.0 (3.0) |
| 2024 | w=0.0 | 60.3% (57.9%), n 184 | 63.5% (61.6%) | 0.796 (0.826) | 2.0 (2.0) |
| 2025 | w=0.0 | 61.4% (59.9%), n 202 | 64.6% (59.6%) | 0.759 (0.721) | 2.0 (2.0) |
| 2026 | w=0.0 | 66.2% (63.7%), n 160 | 65.1% (64.1%) | 0.826 (0.864) | 2.0 (2.0) |

Held-out pooled: 7-day 60.9% vs AP 58.4%; ROS 61.4% vs AP 60.4%; ρ 0.709 vs AP 0.772; stability median 2.0 (mean 2.76) vs AP 2.0 (3.27).

Seasons beating AP (win-tie-loss): pred7 11-1-2; ros 9-0-5; rho 2-0-12; stab 9-5-0

### Held-out: rho, static pool

Each season scored with the setting chosen without it.

| season | held-out pick | 7-day pred (AP) | ROS pred (AP) | top-40 ρ (AP) | stability median (AP) |
|---|---|---|---|---|---|
| 2012 | w=0.6 | 60.0% (60.0%), n 135 | 63.1% (63.9%) | 0.680 (0.751) | 2.0 (3.0) |
| 2013 | w=0.6 | 54.2% (54.9%), n 144 | 55.8% (55.8%) | 0.606 (0.701) | 2.0 (3.0) |
| 2014 | w=0.7 | 56.1% (47.8%), n 139 | 52.3% (53.7%) | 0.675 (0.677) | 2.0 (3.0) |
| 2015 | w=0.7 | 65.6% (60.5%), n 157 | 65.3% (64.0%) | 0.802 (0.822) | 2.0 (2.0) |
| 2016 | w=0.7 | 58.1% (60.8%), n 172 | 60.4% (62.4%) | 0.714 (0.723) | 2.0 (3.0) |
| 2017 | w=0.7 | 63.1% (60.5%), n 157 | 62.6% (62.9%) | 0.813 (0.834) | 2.0 (2.0) |
| 2018 | w=0.7 | 62.0% (58.2%), n 158 | 60.9% (58.8%) | 0.797 (0.772) | 2.0 (3.0) |
| 2019 | w=0.7 | 61.9% (60.5%), n 147 | 60.0% (60.3%) | 0.798 (0.825) | 2.0 (2.0) |
| 2021 | w=0.7 | 53.4% (55.2%), n 163 | 59.1% (58.1%) | 0.642 (0.670) | 3.0 (3.0) |
| 2022 | w=0.7 | 63.1% (61.0%), n 168 | 60.5% (61.9%) | 0.787 (0.791) | 2.0 (2.0) |
| 2023 | w=0.7 | 57.3% (55.4%), n 185 | 58.2% (57.5%) | 0.764 (0.832) | 2.0 (3.0) |
| 2024 | w=0.7 | 59.8% (57.9%), n 184 | 62.4% (61.6%) | 0.811 (0.826) | 3.0 (2.0) |
| 2025 | w=0.8 | 59.4% (59.9%), n 202 | 60.5% (59.6%) | 0.723 (0.721) | 2.0 (2.0) |
| 2026 | w=0.7 | 65.0% (63.7%), n 160 | 63.7% (64.1%) | 0.830 (0.864) | 2.0 (2.0) |

Held-out pooled: 7-day 59.9% vs AP 58.4%; ROS 60.4% vs AP 60.4%; ρ 0.746 vs AP 0.772; stability median 2.0 (mean 3.02) vs AP 2.0 (3.27).

Seasons beating AP (win-tie-loss): pred7 9-1-4; ros 7-0-7; rho 2-0-12; stab 6-7-1

## Full grid: static w (pooled over all seasons, in-sample)

| candidate | 7-day pred | rest-of-season pred | top-40 ρ | top-40 ρ (censored) | stability median (mean) | seasons W-T-L vs AP: 7-day | ROS | ρ | stability |
|---|---|---|---|---|---|---|---|---|---|
| w=0.0 | 61.0% | 61.4% | 0.708 | 0.704 | 2.0 (2.75) | 11-1-2 | 9-0-5 | 2-0-12 | 9-5-0 |
| w=0.1 | 60.9% | 61.4% | 0.718 | 0.714 | 2.0 (2.77) | 11-1-2 | 9-0-5 | 2-0-12 | 8-6-0 |
| w=0.2 | 60.2% | 61.3% | 0.727 | 0.723 | 2.0 (2.77) | 10-2-2 | 9-0-5 | 2-0-12 | 7-7-0 |
| w=0.3 | 60.3% | 61.2% | 0.734 | 0.730 | 2.0 (2.82) | 10-1-3 | 8-1-5 | 2-0-12 | 7-7-0 |
| w=0.4 | 60.5% | 61.0% | 0.740 | 0.737 | 2.0 (2.84) | 11-0-3 | 8-1-5 | 2-0-12 | 7-7-0 |
| w=0.5 | 60.7% | 60.9% | 0.744 | 0.742 | 2.0 (2.90) | 10-0-4 | 7-0-7 | 2-0-12 | 6-8-0 |
| w=0.6 | 60.5% | 60.8% | 0.747 | 0.745 | 2.0 (2.93) | 9-1-4 | 7-0-7 | 3-0-11 | 6-8-0 |
| w=0.7 | 59.8% | 60.4% | 0.748 | 0.746 | 2.0 (3.02) | 9-1-4 | 6-0-8 | 2-0-12 | 6-7-1 |
| w=0.8 | 59.8% | 60.2% | 0.747 | 0.745 | 2.0 (3.10) | 9-0-5 | 6-0-8 | 3-0-11 | 6-8-0 |
| w=0.9 | 59.5% | 59.9% | 0.745 | 0.743 | 2.0 (3.17) | 10-0-4 | 4-1-9 | 2-0-12 | 6-7-1 |
| w=1.0 | 59.4% | 59.6% | 0.741 | 0.739 | 2.0 (3.23) | 8-3-3 | 4-0-10 | 2-0-12 | 6-6-2 |
| AP | 58.4% | 60.4% | 0.772 | 0.772 | 2.0 (3.27) | — | — | — | — |

## Time-varying w: the 10 best by Borda (full list in grid.csv)

| candidate | 7-day pred | rest-of-season pred | top-40 ρ | top-40 ρ (censored) | stability median (mean) | seasons W-T-L vs AP: 7-day | ROS | ρ | stability |
|---|---|---|---|---|---|---|---|---|---|
| ramp 0.0→0.9 | 60.9% | 61.1% | 0.750 | 0.747 | 2.0 (2.89) | 11-1-2 | 11-0-3 | 3-0-11 | 6-8-0 |
| ramp 0.1→0.9 | 60.6% | 61.1% | 0.752 | 0.749 | 2.0 (2.91) | 9-2-3 | 9-0-5 | 4-0-10 | 6-8-0 |
| ramp 0.0→1.0 | 60.5% | 61.0% | 0.753 | 0.749 | 2.0 (2.94) | 10-1-3 | 9-0-5 | 4-0-10 | 6-8-0 |
| ramp 0.2→0.9 | 60.5% | 61.0% | 0.754 | 0.751 | 2.0 (2.94) | 10-0-4 | 8-0-6 | 5-0-9 | 6-8-0 |
| ramp 0.2→0.8 | 60.5% | 61.0% | 0.751 | 0.748 | 2.0 (2.90) | 9-1-4 | 10-0-4 | 4-0-10 | 6-8-0 |
| ramp 0.0→0.8 | 60.9% | 61.2% | 0.747 | 0.744 | 2.0 (2.86) | 10-1-3 | 9-0-5 | 3-0-11 | 6-8-0 |
| ramp 0.4→0.8 | 60.5% | 60.8% | 0.753 | 0.750 | 2.0 (2.96) | 9-1-4 | 8-0-6 | 3-0-11 | 7-7-0 |
| ramp 0.5→0.6 | 60.7% | 60.9% | 0.748 | 0.745 | 2.0 (2.91) | 9-1-4 | 8-0-6 | 3-0-11 | 7-7-0 |
| ramp 0.4→0.9 | 60.2% | 60.8% | 0.754 | 0.752 | 2.0 (3.01) | 9-1-4 | 7-1-6 | 4-0-10 | 7-7-0 |
| ramp 0.2→1.0 | 59.9% | 60.9% | 0.756 | 0.753 | 2.0 (2.97) | 8-1-5 | 10-0-4 | 5-0-9 | 7-7-0 |
| AP | 58.4% | 60.4% | 0.772 | 0.772 | 2.0 (3.27) | — | — | — | — |

## Head-to-head (neighbouring teams' season series)

At the full-sample Borda pick: a team that won the season series moves directly ahead of the team just above it when the score gap is at most τ × the pool SD of the score (v1 engine, pool teams only). Changed picks = games between AP-listed teams whose higher-ranked side H2H flips.

| pick | τ | moves | 7-day pred: base → H2H | changed 7-day picks (H2H right) | ROS: base → H2H | changed ROS picks (H2H right) | seasons H2H better / same / worse (7-day) |
|---|---|---|---|---|---|---|---|
| w=0.6 | 0.15 | 2546 | 60.5% → 60.3% | 55 (25) | 60.8% → 60.7% | 344 (152) | 6 / 0 / 8 |
| w=0.6 | 0.3 | 3946 | 60.5% → 59.1% | 109 (38) | 60.8% → 60.4% | 666 (281) | 1 / 1 / 12 |
| w=0.6 | 0.45 | 4774 | 60.5% → 58.9% | 135 (49) | 60.8% → 60.2% | 920 (392) | 1 / 1 / 12 |
| ramp 0.0→0.9 | 0.15 | 2594 | 60.9% → 60.6% | 51 (22) | 61.1% → 60.9% | 315 (137) | 5 / 1 / 8 |
| ramp 0.0→0.9 | 0.3 | 4055 | 60.9% → 59.8% | 99 (36) | 61.1% → 60.7% | 616 (259) | 2 / 5 / 7 |
| ramp 0.0→0.9 | 0.45 | 4958 | 60.9% → 59.5% | 118 (43) | 61.1% → 60.6% | 884 (383) | 2 / 4 / 8 |

## Definitions

- **7-day prediction**: games dated Monday–Sunday after the poll's as-of Sunday, between two teams the AP lists (Top 25 or receiving votes) at that poll; share won by the team the ranking puts higher. AP ties (others with equal points) score 0.5. Every candidate is scored on exactly AP's games.
- **Rest-of-season**: the same, for every later game of the season (conference and NCAA tournaments included); a game counts once per earlier poll date.
- **Top-40 ρ**: Spearman(committee overall seed, ranking position) over the committee's top 40 at that date, averaged over the season's poll dates. AP's unlisted teams tie just below its last listed team; 'censored' applies the same cut to the model.
- **Stability**: |Δposition| from the previous week (7 days earlier; gaps skipped) for each team in the current top 30; previous positions beyond the AP list's length are censored at length + 1 for both the model and AP. Lower is better; the season's median is compared.
- Blend: S = w z(résumé pillar .35 SOR/.30 WAB/.35 GV) + (1 − w) z(power pillar = mean z(AdjEM with prior), z(AdjEM without)), z on the v1 pool (top 100 AdjEM ∪ top 100 WAB). Ramp: w rises linearly from w_start on the season's first poll date to w_end on Selection Sunday.

