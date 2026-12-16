# P1-0b: what the NCAA preseason projection is, and how good it is

2026-12-15, `main` (07bc913 + this file). Local `macfax` database, read-only; nothing written, nothing deployed, no constant changed. Script: `P1_0b_projection.py` (same folder); its numbers are in `P1_0b_projection_summary.json`. Inputs: 1b-3 run1 (`~/Workspace/macfax-runs/n1-walkforward/run1/games_tuned.npz`, commit 3a5f082) and the S1 Torvik bundles (`~/Workspace/macfax-runs/scorecard-s1/torvik_raw`; Torvik is a private benchmark, only game-level and team-level statistics of the comparison are kept here). Line references are to `main` at e4e35ef. "S" is the projected season, "S−1" the source season.

## Findings

1. **The projection is last season's roster, not next season's.** Every player with a stats row in S−1 is projected, on his S−1 team, at S−1 minutes (reshuffled by the minutes model), whether or not he returns. Graduates, early entrants and transfers-out stay in; freshmen, transfers-in and anyone without an S−1 row are absent. Of the minutes the projection hands out, the share that belongs to players who actually played for that team in S is 51% (2020), 54% (2022), 46%, 45%, 39%, 30% (2026); in the other direction, players the projection knows played only 59% (2022) falling to 34% (2026) of that team's actual minutes. "Returner" and "transfer" in the continuity terms describe how a player arrived in S−1, not who returns (`projection/pipeline.py:45-90`, `team_projection/engine.py:309-405`).
2. **Nothing from season S enters a row.** No game, box score, rating, roster or recruiting row dated in S is read; the one S-dated input is D-I *membership* of S, which decides only who gets a rank (`service.py:218-231`). What does leak is **hindsight in the constants and the build**: the translation slopes, continuity neutral point, development constants and sigma bands were fitted on the S−1→S outcomes of 2022-26, the same seasons the rows are judged on; the rows were built after the fact (2026-04-29/30) from player ratings of the model versions then stored, and the source ratings of 2021, 2024 and 2025 have been recomputed since (section 1.5).
3. **At each team's first game the projection loses to last season's rating.** 2022-26, games where both teams are at game 1 (n = 647): margin MAE 11.81 projection vs 10.68 last season vs 10.02 Torvik preseason (HCA-only reference 12.89); Brier 0.112 / 0.103 / 0.101. Projection − last season: MAE +1.127 ± 0.216 (block 0.202), Brier +0.0093 ± 0.0036 (block 0.0030); it loses in each of the five seasons. Rescaling the projection with a leave-one-season-out factor (about 1.5) closes only part of the gap (MAE 11.60).
4. **Regressing last season's rating to the mean buys nothing at game 1.** The leave-one-season-out factor is 0.93-1.00; the regressed forecast is +0.011 ± 0.014 (block 0.009) MAE from the raw one (not a gain).
5. **Correlation with the final AdjEM (our stored final), 2022-26:** projection 0.61-0.69, last season 0.78-0.79, Torvik preseason 0.84-0.87. The projection's own spread is small (SD 4.3-6.2 AdjEM points against 10.5-12.3 for the final ratings) and it tracks last season's rating closely (r 0.77-0.89).
6. **The 2020 row is unusable.** Projected AdjEM has mean +7.7, SD 25.0, maximum +90.1 (2022-26: SD 4-6); first-game MAE 20.09 vs 9.94 for last season. The source (2019) player ratings are on the pre-2021 scale that the team-projection constants call inconsistent (player RMSE 34-117 vs 3-5, `team_projection/constants.py:15`); I did not isolate the cause.
7. **Why no 2014-19 or 2021 rows:** nobody ran the projection chain for those source seasons; the chain is off for every season but the last of a backfill range unless asked (`backfill_player_pipeline.py:104-106, 360-368`). 2014-15 also lack source data (player stats start in 2015). No reason is recorded for 2021 (section 2).
8. **For P1:** the prior the solver now leans on (about half of a team's AdjO at 3 games for teams that have a projection, from P1-0) is a talent-sum of last season's roster, and it is less accurate than last season's final rating, raw or regressed. That supports a last-season prior as the candidate, and is consistent with the walk-forward's tuned fade falling to 2 games (the tuned run found the projection worse than a flat prior after the second game; this audit does not test that directly).

## 1. What `TeamSeasonProjection` is

### 1.1 The chain and what writes each table

Five commands, in this order (stage numbers are those of `backfill_player_pipeline`), for one source season S−1 = `--season`; the rows land in `projected_season_year = S` (`compute_team_projections.py:54`, `service.py:77`).

| Stage | Command | Writes | Code |
|---|---|---|---|
| 5 | `compute_ncaa_bpr --season S−1` (before the chain) | `PlayerSeasonStats.obpr/dbpr/box_obpr/box_dbpr` (the player ratings) | `bpr/pipeline.py`; box model trained on Evan Miya targets of years < S−1 (`:927-957`); RAPM pool and preseason model trained on S−1 and earlier |
| 7 | `compute_player_projections` | `PlayerSeasonProjection`: projected OBPR/DBPR/BPR, uncertainty, baseline minutes | `management/commands/compute_player_projections.py` → `projection/pipeline.py:120` → `projection/engine.py:431` |
| 8 | `compute_player_minutes` | `PlayerSeasonProjection.minutes_share_p2`, role bucket, rotation rank | `minutes/service.py` → `minutes/engine.py:298` |
| 9 | `compute_roster_fit` | `TeamRosterFit` (fit scores; zero weight on ratings, used for uncertainty only) | `fit/service.py`; `team_projection/constants.py:110-125` |
| 10 | `compute_team_projections` | `TeamSeasonProjection` | `service.py:53` (`run_team_projection_pipeline`), `engine.py:177` (`project_team`), upsert `service.py:442-454` |

The chain is run for a season by `update_ncaa_players` (`:205-229`; the nightly runs it for the season in play, so it writes S+1 rows), by `backfill_player_pipeline` (stages 7-10 only for the last season of the range unless `--include-projections`, `:104-106, 360-368`), or by hand. Running order inside stage 10: load players of S−1 grouped by their S−1 team (`service.py:80-114`); average team base aggregates to get the league centring (`:125-132`); D-I means of S−1's final AdjO and AdjD (`_get_d1_averages`, `:319-357`); run `project_team` for each team (`:171-179`); rank among D-I teams of S (`:184`, `ranked_team_ids` `:218-231`); upsert.

### 1.2 Every input

| Input | Read from | Where | Vintage | Used for |
|---|---|---|---|---|
| Player BPR (RAPM-based `obpr`/`dbpr`; box BPR as fallback) | `PlayerSeasonStats` S−1 | `projection/pipeline.py:156-183`, `projection/engine.py:508-520` | S−1 final, as stored when the chain ran | the talent signal |
| Possessions, MPG, GP | `PlayerSeasonStats` S−1 | `projection/engine.py:520-531`, `minutes/service.py:82-101` | S−1 | shrinkage weight, baseline minutes |
| Prior-season BPR | `PlayerSeasonStats` S−2 (canonical row) | `pipeline.py:226-254` | S−2 | trend term |
| Years in the database | `PlayerSeasonStats` before S−1 | `pipeline.py:278-287` | ≤ S−2 | development adjustment |
| Team history | `PlayerSeasonStats` before S−1 | `pipeline.py:289-297` | ≤ S−2 | grad-transfer-return rule |
| Team AdjEM, S−1 and S−2 | `TeamSeasonRatings` | `pipeline.py:262-275` | final | transfer competition adjustment |
| Recruiting rank / stars | `PlayerRecruitingProfile`, `class_year = S−1`, newcomers only | `pipeline.py:300-318` | S−1 class | newcomer prior. The table holds only class 2026 (48 rows), so **no 2020-2026 row used it**; 48 players in the 2027 rows |
| Position / box rates | `Player`, `PlayerSeasonStats` S−1 | `pipeline.py:340-358`, `minutes/service.py:103-105` | S−1 | role bucket for development and minutes |
| Team fit scores | `TeamRosterFit` S−1 | `service.py:149-158` | S−1 | uncertainty only (fit weight 0.0) |
| First-year-coach flag | `TeamSeasonStats` S−1 | `service.py:162-168` | S−1 | uncertainty only (+0.08) |
| D-I mean AdjO and AdjD | `TeamSeasonRatings` S−1, D-I teams of S−1 | `service.py:319-357` | S−1 final | the centre of the rating scale |
| D-I membership | `TeamSeasonMembership` of S (S−1 if S not yet synced) | `service.py:218-231` | known before S | which teams get ranks |
| Transfers in, freshmen of the incoming class, departures, graduation, draft, portal | **not read** | — | — | — |

### 1.3 Formulas and constants

**Player (`projection/engine.py:431-600`; constants `projection/constants.py`, version 1.1).**

1. Talent signal = RAPM-based `obpr`/`dbpr` if both exist, else box. (The transfer blend with box BPR, `BOX_BLEND_WEIGHT_TRANSFER` 0.35, is **never applied**: `_select_talent_signal` is called without the recruitment type, `engine.py:516`, so every player takes the default branch.)
2. Shrink to zero: `(1 − λ)·signal`, `λ = 500/(500 + poss)` (transfers 750); with a recruiting prior, shrink toward that prior instead (`YTY_SHRINK_POSS_*`).
3. Trend: + 0.10·(obpr − prior obpr), + 0.08·(dbpr − prior dbpr) (transfers 0.05/0.04).
4. Development by stage and role bucket: newcomer +0.6/+0.6, second year +0.4/+0.4, senior +0.1/+0.1 (offense/defense; `USE_STRATIFIED_DEV_ADJUSTMENTS`, fitted by BT-3 on source years 2016-2025, N = 20,136).
5. Transfers: + 0.04·(prior team AdjEM − current team AdjEM) on each side (`TRANSFER_COMP_WEIGHT_*`, BT-2).
6. Baseline minutes share = `mpg/40` (≥ 5 GP) else 0.55/0.45/0.25 by type, + 0.008·BPR, clipped 0.05-0.90.
7. Phase 2 minutes (`minutes/engine.py`): demand = (BPR − (−7)) + 0.5·mpg/40 + returner bonus 0.10 + 0.04 per prior season (≤ 3), × (1 − 0.15·uncertainty); scarcity (+0.15) and crowding (−0.08 per slot) by role bucket; squared; water-filled to 5.0 shares with a floor 0.025 and a cap 0.875 per player. This is `minutes_share_p2`, the weight the team uses.

**Team (`team_projection/engine.py:177-296`; constants `team_projection/constants.py`).**

```
base_off = Σ minutes_share_p2 · projected_obpr          base_def = Σ minutes_share_p2 · projected_dbpr
projected_adj_o = D1_avg_O + 0.73 · (base_off − league mean base_off) + continuity_off + fit_off(0) + coaching(0)
projected_adj_d = D1_avg_D − 0.66 · (base_def − league mean base_def) − continuity_def − fit_def(0) − coaching(0)
projected_adj_em = projected_adj_o − projected_adj_d
continuity_{off,def} = clip(2·cap·(blend − 0.50), ±cap), cap 1.5 (offense) / 2.0 (defense),
    blend = 0.6·returner minutes share + 0.4·returner BPR share      ("returner" = arrived in S−1 as a returner)
```

Slopes 0.73 / 0.66: BT-4 OLS on 2021-2025 source seasons (N = 1,779 team pairs, R² 0.436 / 0.378; `constants.py:14-16, 58-63`). Continuity neutral point 0.50: Phase 9c, four pairs 2022→2023 to 2025→2026 (`:72-98`). Fit scaling zeroed: Phase 9e, source years 2023-25 (`:110-125`). Uncertainty (0.10-0.90) = 0.20 + 0.30·mean player uncertainty + 0.05·newcomer minutes share + 0.10·(1 − continuity) + small terms; bands from `derive_ncaa_sigma` on pairs 2022→2023 to 2025→2026 (`SIGMA_*`, `constants.py:243-281`). Bands, ranks and uncertainty do not move the mean.

### 1.4 When each season's rows were made

| Projected S | Source S−1 | D-I teams with a row | Team rows computed | Player rows created | Mean projected AdjEM | SD | Mean returner-minutes fraction |
|---|---|---|---|---|---|---|---|
| 2020 | 2019 | 349/353 | 2026-04-29 18:47 UTC | 2026-04-29 18:47 UTC | +7.70 | 24.98 | 0.58 |
| 2022 | 2021 | 344/358 | 2026-04-29 19:54 UTC | 2026-04-29 19:54 UTC | +0.29 | 4.42 | 0.49 |
| 2023 | 2022 | 356/363 | 2026-04-30 00:53 UTC | 2026-04-27 21:02 UTC | +2.74 | 6.17 | 0.59 |
| 2024 | 2023 | 359/362 | 2026-04-30 01:13 UTC | 2026-04-16 21:28 UTC | +2.02 | 5.74 | 0.52 |
| 2025 | 2024 | 360/364 | 2026-04-30 01:40 UTC | 2026-04-16 21:45 UTC | +1.33 | 4.74 | 0.50 |
| 2026 | 2025 | 362/365 | 2026-04-30 04:07 UTC | 2026-04-16 21:45 UTC | +0.49 | 4.25 | 0.42 |
| 2027 | 2026 | 360/365 | 2026-07-08 20:44 UTC | 2026-04-13 03:33 UTC | +0.09 | 4.63 | 0.34 |

Team rows come from `update_or_create`, so `computed_at` is the last run. Player rows are updated by `bulk_update`, which does not touch `auto_now` (`pipeline.py:448`, `minutes/service.py:184`; field `models/players.py:556`): the player timestamp is **when the row was created, not when it was last recomputed**. Rows for 2020-2026 were all written in April 2026 (a retro-projection of seven seasons in two days); the 2027 rows on 2026-07-08.

The source ratings have been recomputed since:

| Source S−1 | BPR model version stored now | Source rows last updated | Source rows updated after the team rows were computed |
|---|---|---|---|
| 2019 | 1.5 | 2026-04-29 | 0 |
| 2021 | 1.5 | 2026-04-29 | 3,081 of 5,522 |
| 2022 | 1.5 | 2026-04-29 | 0 |
| 2023 | 1.5 | 2026-04-29 | 0 |
| 2024 | 1.6 | 2026-05-09 | 3,902 of 6,926 |
| 2025 | 1.7 | 2026-11-25 | 5,436 of 7,518 |
| 2026 | 1.6 and 1.7 | 2026-05-11 to 2026-07-05 | 0 |

So the stored rows for 2022, 2025 and 2026 (sources 2021, 2024, 2025) are not what today's chain would write: their source ratings changed after the rows were computed (BPR v1.6 for 2024, v1.7 for 2025 on 2026-11-25; 3,081 of the 2021 rows). Whether a rerun would change the first-game results is **not tested** here; it needs the chain run again for those seasons (writes, so not done).

### 1.5 Leakage review

| Question | Answer |
|---|---|
| Is any game, box score, rating or roster dated in S read by a row for S? | **No.** Every player, team, rating and recruiting read is keyed to S−1 or earlier (table 1.2). |
| Is any input dated after the preseason? | D-I membership of S (ranks only, not ratings). |
| Evan Miya data (`bpr/evan_miya_reference.py`) | Third-party leaderboard text for 2010-2026, used as training targets for the box model only for years < S−1 (`bpr/pipeline.py:941`). Not read for S. |
| Constants fitted on the evaluation seasons? | **Yes (hindsight).** Slopes: pairs 2021→2022 to 2025→2026. Continuity neutral point: four pairs 2022→2023 to 2025→2026. Development constants: sources 2016-2025 (targets to 2026). Transfer weight: BT-2, ten pairs. Fit zeroed: sources 2023-25. Sigma bands: four pairs to 2026. All are in-sample for 2022-26, none nested by season. 2020 is outside the slope window but its source ratings are broken (section 3). |
| Was each row built from what existed in the preseason? | **No.** Rows were built 2026-04-29/30 with that day's code and stored BPR; the 2020-2026 projections are retro-projections. The stored source ratings have been recomputed since for 2021, 2024, 2025 (table above). |
| Timing of the 2027 rows | Player rows created 2026-04-13, before the 2026 source ratings were updated (2026-05-11 to 2026-07-05); team rows 2026-07-08. Whether the player rows were refreshed in between is not recorded (`bulk_update`). |
| Torvik comparison | Torvik's preseason file (dated the day before the season's first game) is a rating the market had before tip-off. Ours are retro-built with hindsight constants (above), so the comparison flatters ours, not Torvik's. |

## 2. Why there are no rows for 2014-19 and 2021

The stored rows exist for source seasons 2019 and 2021-2026 only (`TeamSeasonProjection`: 457, 392, 477, 484, 498, 526, 562 rows for projected 2020, 2022-2027). The chain's own code excludes no season (no `2020`, `2021` or season list in the projection, minutes or team-projection modules). What the code and the database show:

- **2014 and 2015:** `PlayerSeasonStats` starts in 2015 (12 seasons, 2015-2026). There is no source season 2013 or 2014.
- **2016-2019 (sources 2015-2018):** source data exist, but the chain was not run for them. `backfill_player_pipeline` skips stages 7-10 for every season of a range but the last unless `--include-projections` (`:104-106, 360-368`). The database holds no `PlayerSeasonProjection` or `TeamRosterFit` for those sources. The data are also poor: ratings exist for 2.8-3.0k of 6.0-6.3k player rows a season (2015-2019), most from placeholder-stint seasons that the BPR code now drops (`compute_ncaa_bpr.py:107-118`), and the team-projection constants record that pre-2021 player ratings are on an inconsistent scale (player RMSE 34-117 vs 3-5 for 2021+, `team_projection/constants.py:15`). The 2020 row, built on a 2019 source, shows what that does (finding 6).
- **2021 (source 2020):** `PlayerSeasonStats` has 6,251 rows for 2020 (2,814 with ratings), so a projection was possible. The chain was not run for source 2020, and the roster-outlook backtest starts at 2021→2022 (`backtest_output/backtest_report.md:3`). I found no recorded reason in the code, the docs or the notes. The 2019-20 season ended without a tournament; that is a guess at why, **unverified**.
- **Consequence:** the walk-forward and the live solver treat seasons without rows as flat (the coverage guard, `compute_adjusted_ratings.py:293-310`); the 1b-3 pre-registration states it (`N1_walkforward.md:138`).

## 3. Accuracy at each team's first game, 2020 and 2022-26

**Games.** D-I v D-I games played to a final in the 1b-3 walk-forward set. "Both teams at game 1" (primary) = both teams have no earlier game that season, so all four forecasts are pure preseason: 2020 122, 2022 129, 2023 132, 2024 133, 2025 125, 2026 128 games. "Either team at game 1" = the ADJ-0 "0 games" bucket (the smaller of the two teams' counts is zero; 2020 183, 2022 174, 2023 174, 2024 181, 2025 164, 2026 145), where the other team's rating is still the preseason one for ours and last season's, but Torvik's file is as of the day. Only games all of the projection, last season and Torvik cover.

**Forecasts.** Neutral-site margin from each rating pair through the forecast formula of the walk-forward (`neutral_forecast`: possession-adjusted, S−1 tempo and league scoring level for projection and last season; Torvik's own tempo and level). **Projection only** = the frozen `projection_<S>.csv` rows (the stored `TeamSeasonProjection` AdjO/AdjD). **Last season, raw** = S−1 final stored ratings. **Last season, regressed** = the raw neutral margin times a factor `c`. **Torvik preseason** = his file dated the day before the season's first game.

**Constants.** Every forecaster gets a home-court term `H` and a Brier sigma fitted on the other seasons' first-game games, leave-one-season-out, on the same game set as the one scored (for the projection, the other 2022-26 seasons: the 2020 projection is not used to fit anything). The regression factor `c` is fitted jointly with `H` by least squares through the origin on the training seasons. First games are mismatches (a strong home team against a weaker visitor), so `H` is about 7 points, not the 3-4 of a full season; it is fitted the same way for every forecaster, so it does not favour one. Deltas are the first forecaster minus the second, ± the paired game SE (and the season-block SE, with five or six seasons).

**3a. Both teams at game 1 (primary).**

| Pool | Games | MAE proj | MAE last raw | MAE last regressed | MAE Torvik | MAE HCA only | Brier proj | Brier last raw | Brier last regr. | Brier Torvik | Brier HCA only | Bias proj | Bias last | Bias Torvik |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2022-26 | 647 | 11.81 | 10.68 | 10.69 | 10.02 | 12.89 | 0.112 | 0.103 | 0.103 | 0.101 | 0.123 | -0.26 | -0.38 | -0.34 |
| 2020 alone | 122 | 20.09 | 9.94 | 9.94 | 9.06 | 12.52 | 0.203 | 0.137 | 0.137 | 0.123 | 0.168 | +9.96 | +0.88 | +0.51 |
| 2020 and 2022-26 | 769 | 13.12 | 10.57 | 10.57 | 9.87 | 12.83 | 0.127 | 0.108 | 0.108 | 0.104 | 0.130 | +1.36 | -0.18 | -0.20 |

**3b. Paired differences, both teams at game 1** (first minus second; negative = first better).

| Pool | Comparison | Δ MAE | Δ Brier |
|---|---|---|---|
| 2022-26 | projection − last raw | +1.127 ± 0.216 (block 0.202) | +0.0093 ± 0.0036 (block 0.0030) |
| 2022-26 | projection − last regressed | +1.115 ± 0.208 (block 0.201) | +0.0094 ± 0.0034 (block 0.0026) |
| 2022-26 | projection − Torvik | +1.786 ± 0.239 (block 0.319) | +0.0117 ± 0.0041 (block 0.0025) |
| 2022-26 | last regressed − last raw | +0.011 ± 0.014 (block 0.009) | -0.0001 ± 0.0003 (block 0.0004) |
| 2022-26 | last regressed − Torvik | +0.671 ± 0.182 (block 0.150) | +0.0023 ± 0.0027 (block 0.0039) |
| 2022-26 | last raw − Torvik | +0.660 ± 0.185 (block 0.149) | +0.0024 ± 0.0027 (block 0.0043) |
| 2020 | projection − last raw | +10.150 ± 1.412 | +0.0657 ± 0.0179 |
| 2020 | projection − last regressed | +10.152 ± 1.412 | +0.0657 ± 0.0179 |
| 2020 | projection − Torvik | +11.033 ± 1.540 | +0.0795 ± 0.0214 |
| 2020 | last regressed − last raw | -0.002 ± 0.002 | +0.0000 ± 0.0000 |
| 2020 | last regressed − Torvik | +0.881 ± 0.526 | +0.0138 ± 0.0107 |
| 2020 | last raw − Torvik | +0.883 ± 0.526 | +0.0138 ± 0.0107 |
| 2020 and 2022-26 | projection − last raw | +2.558 ± 0.312 (block 1.455) | +0.0183 ± 0.0042 (block 0.0094) |
| 2020 and 2022-26 | projection − last regressed | +2.549 ± 0.308 (block 1.457) | +0.0183 ± 0.0041 (block 0.0093) |
| 2020 and 2022-26 | projection − Torvik | +3.253 ± 0.338 (block 1.505) | +0.0225 ± 0.0049 (block 0.0111) |
| 2020 and 2022-26 | last regressed − last raw | +0.009 ± 0.012 (block 0.008) | -0.0000 ± 0.0002 (block 0.0003) |
| 2020 and 2022-26 | last regressed − Torvik | +0.704 ± 0.174 (block 0.128) | +0.0041 ± 0.0028 (block 0.0037) |
| 2020 and 2022-26 | last raw − Torvik | +0.695 ± 0.177 (block 0.128) | +0.0042 ± 0.0029 (block 0.0040) |

**3c. By season, both teams at game 1** (MAE / Brier).

| Season | Games | Projection | Last raw | Last regressed | Torvik |
|---|---|---|---|---|---|
| 2020 | 122 | 20.09 / 0.203 | 9.94 / 0.137 | 9.94 / 0.137 | 9.06 / 0.123 |
| 2022 | 129 | 11.18 / 0.120 | 10.56 / 0.112 | 10.54 / 0.112 | 10.21 / 0.115 |
| 2023 | 132 | 10.95 / 0.121 | 10.30 / 0.103 | 10.34 / 0.104 | 9.78 / 0.113 |
| 2024 | 133 | 11.89 / 0.112 | 10.44 / 0.112 | 10.47 / 0.111 | 9.99 / 0.098 |
| 2025 | 125 | 12.56 / 0.112 | 11.13 / 0.102 | 11.13 / 0.102 | 10.30 / 0.099 |
| 2026 | 128 | 12.51 / 0.097 | 11.02 / 0.085 | 11.03 / 0.085 | 9.85 / 0.078 |

Fitted factors `c` by held-out season (both teams at game 1): last season regressed 2020: 1.00, 2022: 0.97, 2023: 0.95, 2024: 0.93, 2025: 0.98, 2026: 0.98; projection rescaled (extra row, not requested) 2020: 1.56, 2022: 1.49, 2023: 1.56, 2024: 1.55, 2025: 1.62, 2026: 1.57. The projection needs stretching by about 1.5 because its spread is a third to a half of the final ratings' (finding 5); even stretched it stays behind (MAE 11.60 vs 10.68). Last season's rating needs almost no regression at game 1.

**3d. Either team at game 1 (the ADJ-0 "0 games" bucket), for comparison.**

| Pool | Games | MAE proj | MAE last raw | MAE last regressed | MAE Torvik | MAE HCA only | Brier proj | Brier last raw | Brier last regr. | Brier Torvik | Brier HCA only | Bias proj | Bias last | Bias Torvik |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2022-26 | 838 | 11.68 | 10.54 | 10.55 | 10.04 | 12.84 | 0.120 | 0.110 | 0.110 | 0.108 | 0.133 | -0.16 | -0.43 | -0.42 |
| 2020 alone | 183 | 20.35 | 10.00 | 10.00 | 9.76 | 13.10 | 0.228 | 0.145 | 0.145 | 0.139 | 0.190 | +9.15 | +1.17 | +1.09 |
| 2020 and 2022-26 | 1021 | 13.23 | 10.44 | 10.45 | 9.99 | 12.89 | 0.140 | 0.117 | 0.116 | 0.113 | 0.143 | +1.51 | -0.14 | -0.15 |

| Pool | Comparison | Δ MAE | Δ Brier |
|---|---|---|---|
| 2022-26 | projection − last raw | +1.139 ± 0.191 (block 0.233) | +0.0099 ± 0.0034 (block 0.0025) |
| 2022-26 | projection − last regressed | +1.130 ± 0.188 (block 0.226) | +0.0100 ± 0.0033 (block 0.0024) |
| 2022-26 | projection − Torvik | +1.636 ± 0.211 (block 0.289) | +0.0125 ± 0.0039 (block 0.0020) |
| 2022-26 | last regressed − last raw | +0.009 ± 0.007 (block 0.008) | -0.0001 ± 0.0001 (block 0.0001) |
| 2022-26 | last raw − Torvik | +0.498 ± 0.164 (block 0.136) | +0.0026 ± 0.0026 (block 0.0026) |
| 2020 | projection − last raw | +10.346 ± 1.116 | +0.0830 ± 0.0158 |
| 2020 | projection − last regressed | +10.350 ± 1.116 | +0.0830 ± 0.0158 |
| 2020 | projection − Torvik | +10.587 ± 1.216 | +0.0892 ± 0.0184 |
| 2020 | last regressed − last raw | -0.004 ± 0.004 | +0.0001 ± 0.0001 |
| 2020 | last raw − Torvik | +0.241 ± 0.446 | +0.0061 ± 0.0101 |

**3e. Correlation of each preseason rating with the final AdjEM.** Per season, over the D-I teams that have a projection, a last-season rating, a Torvik preseason file and both finals (n in the table). Pearson r with our stored final AdjEM (`is_pre_tournament = False`); in brackets Spearman ρ; last column r with Torvik's last file of the season. A regression factor is a linear rescale and does not change r, so "last season regressed" has the same correlations as "last season raw".

| Season | Teams | Projection r (ρ) | Last season r (ρ) | Torvik preseason r (ρ) | vs Torvik final r: proj / last / Torvik | SD of rating: proj / last / Torvik | r(projection, last season) |
|---|---|---|---|---|---|---|---|
| 2020 | 349 | 0.47 (0.45) | 0.81 (0.81) | 0.85 (0.84) | 0.43 / 0.70 / 0.76 | 25.0 / 11.2 / 11.4  (final 10.9) | 0.63 |
| 2022 | 344 | 0.63 (0.61) | 0.79 (0.78) | 0.86 (0.86) | 0.60 / 0.71 / 0.78 | 4.4 / 10.4 / 10.0  (final 10.8) | 0.77 |
| 2023 | 355 | 0.61 (0.57) | 0.79 (0.78) | 0.85 (0.85) | 0.56 / 0.74 / 0.77 | 6.1 / 10.8 / 10.5  (final 10.5) | 0.79 |
| 2024 | 359 | 0.62 (0.60) | 0.78 (0.76) | 0.84 (0.83) | 0.63 / 0.79 / 0.86 | 5.7 / 10.5 / 10.7  (final 11.2) | 0.78 |
| 2025 | 360 | 0.64 (0.62) | 0.79 (0.77) | 0.87 (0.86) | 0.65 / 0.80 / 0.89 | 4.7 / 11.2 / 11.0  (final 11.9) | 0.81 |
| 2026 | 362 | 0.69 (0.65) | 0.79 (0.76) | 0.87 (0.85) | 0.70 / 0.80 / 0.89 | 4.3 / 12.0 / 11.1  (final 12.3) | 0.89 |

## 4. Limits

- First-game samples are small (122-183 games per season, 647-1,021 pooled); season-block SEs rest on five or six seasons. The projection's loss to last season is far outside the noise (about 5 paired SE pooled over 2022-26, and it is behind in each of the five seasons). The difference between last season raw and regressed is under 1 SE; last season against Torvik is about 3.5 game SE (block SE 0.15), so read it with the block SE.
- The projection rows are the stored April-2026 rows. Rows rebuilt with today's code and ratings might score differently (section 1.4); that is not tested.
- The leakage review is by reading code and the stored dates. I did not run the chain on a shifted database to prove it. The one S-dated input found is D-I membership (ranks only).
- The roster-continuity figures (finding 1) read season S player rows only to measure turnover; the projection never reads them. They count a player as kept only if he has a row with at least one game for the same team in S, so a player who stayed but did not play is counted as gone.
- Torvik's preseason file is what he published the day before the first game; I have not checked what it contains beyond the ratings.
- Not verified: why 2021 has no rows; whether prod's `TeamSeasonProjection` rows match the local ones (prod not read); how the 2027 player rows were refreshed between 2026-04-13 and 2026-07-08.
