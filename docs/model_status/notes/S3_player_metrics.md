# S3: MPR vs EvanMiya on lineups, W.Add closure, player FFI, 2027 non-D-I games

2026-12-15, branch audit/scorecard, `manage.py scorecard_s3` at c104d22. Local DB read-only. Card statuses are
unchanged; these are inputs for Spencer's rulings.

Evidence:

- `evidence/N4/S3_mpr_lineups_*` (MPR lineups)
- `evidence/N5/S3_wadd_closure_*` (W.Add closure)
- `evidence/N14/S3_player_ffi_*` (player FFI)
- `evidence/N1/S3_non_d1_2027_*` (2027 non-D-I games)

## How MPR was run

- "Current model" means today's code, `run_bpr_season` as `compute_ncaa_bpr` calls it: truthful targets,
  write-time caps and box fallbacks, centring.
- It ran on the local DB, one season at a time for 2021–2026, under a READ ONLY session. Its database writes
  were captured in memory, so a missed write would have failed instead of landing.
- **The local DB is not prod**, and the gap is visible:
  - The 2026 top 10 by marginal wins here has 5 of the 10 players in the reviewed prod list.
  - Local 2025–26 stints predate the 3.2a re-sync.
  - The runs read earlier seasons' stored inputs (preseason model, prior history) as stored locally, which is
    before the centring and box-possession recomputes.
  - The replacement level re-derived from these runs is −1.649 / −0.409, close to the shipped −1.666 / −0.379.
- There are no local 2027 player rows, so 2027 is not scored.

## (1) MPR vs EvanMiya: next-season lineup prediction (N4)

**Setup.** Season S ratings predict season S+1 lineup segments. Segments are 5 v 5 intervals from the RAPM
dataset builder, D-I v D-I games only. The target is home margin per 100 possessions, weighted by possessions.

- Each forecaster's scale k, newcomer fill and home court are fitted on even game ids and scored on odd ones,
  then the reverse.
- All forecasters in a set share players and segments. Set A covers players with MPR, a box prior and an
  EvanMiya rating. That is 41–66% of on-court possessions; 2024 is low because the 2023 EvanMiya dump lacks
  ranks 1001–2000.
- The 2022–2024 targets are starter units only, 2025 is mixed (27% of team-games have substitutions) and 2026
  has full lineups.

| Pooled Δ weighted MSE vs MPR (per 100², negative = beats MPR) | 2022–2026 | 2025–2026 |
|---|---|---|
| EvanMiya BPR | −2.73 (game SE 0.74, season-block SE 1.13; better 4/5) | −2.69 (block SE 0.31, 2 clusters; better 2/2) |
| MPR box prior only | +5.72 (block SE 1.05; 0/5) | +3.96 (0/2) |
| Null (home court and newcomer count) | +85.6 | +93.7 |

**EvanMiya is slightly ahead.** Its edge is about 3% of what MPR gains over the null forecaster, and it holds
in 4 of 5 seasons. By season:

- 2025: −2.39 (SE 1.62)
- 2026: −3.01 (SE 1.81)

Each is within 2 SE alone. In RMSE terms the edge is tiny: 2026 is 79.13 vs 79.12 per 100.

This agrees with the earlier game-level result in `docs/bpr_audit/15` (EvanMiya ahead by 0.135 RMSE). It is
**not an independent benchmark**: MPR's box prior is trained on EvanMiya ratings, and the two correlate at
r 0.94 (2025, 2,974 players).

**Other findings:**

- **The box prior alone loses to the full MPR in every season**, so the RAPM part adds information.
- **Fitted scale k is 1.3–1.6 for both MPR and EvanMiya, and 1.7–2.0 for the box prior.** Next-season lineup
  margins are larger than the ratings imply, so the ratings are shrunk for this use. Box is the most compressed.

**Torvik PRPG/BPM: not compared.**

- One request to Torvik's player CSV returned a CloudFront captcha (HTTP 405).
- It was not retried or worked around. S0 had already flagged Torvik's pages as browser-checked.
- Torvik's bulk files cover teams only.

## (2) Wins Added closure (N5)

**Setup.**

- W.Add to date is computed per player as the site does.
- It is summed per team and scaled to 30 games.
- The replacement level is held out:
  - 2025 uses 2026's level (−1.700 / −0.373).
  - 2026 uses 2025's level (−1.582 / −0.456).
  - 2021–2024 use the pooled 2025 + 2026 level.
- Not held out:
  - the 1.007 wins per EM point (from a logistic fit on 2022–2026 games);
  - the 1.0 / 1.0 chain slopes (chosen on 2025-26).

**Raw wins above .500 are the wrong yardstick.** Against them, team W.Add has slopes of only 0.31–0.54. But team
AdjEM itself (1.007 × AdjEM) has slopes of 0.32–0.45 against the same target, because strong teams play strong
schedules.

The like-for-like target is **D-I wins minus what an average D-I team would expect on the same schedule**. The
expectation uses the chain's own logistic on final AdjEM.

| Season | W.Add slope | W.Add intercept | W.Add r | Team AdjEM slope / r |
|---|---|---|---|---|
| 2021 | 0.845 | −7.02 | 0.934 | 0.663 / 0.952 |
| 2022 | 0.826 | −7.33 | 0.953 | 0.666 / 0.970 |
| 2023 | 0.813 | −7.30 | 0.950 | 0.662 / 0.970 |
| 2024 | 0.739 | −6.72 | 0.953 | 0.637 / 0.971 |
| 2025 | 0.692 | −6.92 | 0.961 | 0.618 / 0.968 |
| 2026 | 0.605 | −5.86 | 0.961 | 0.610 / 0.976 |

- **Team W.Add sums track schedule-adjusted wins about as well as team efficiency does.**
  - In 2026 the slope matches AdjEM's (0.61 vs 0.61), with r 0.961 vs 0.976.
  - Before 2025, W.Add's slope sits above AdjEM's. MPR is box-heavy then, and the team spread is compressed.
- **Neither slope reaches 1.** The linear 1.007 wins per EM point overstates wins at the extremes, where the
  logistic flattens. This applies to the team rating as much as to W.Add.
- **The intercept is −5.9 to −7.3 wins per 30.** This is a replacement-level team's wins below average. The mean
  team W.Add is +8.5 to +9.6.
- **The shipped constants instead of the held-out ones change the intercept by ≤0.06 and the slope not at all.**
- **Torvik WAR: not checked**, for the same captcha reason.

## (3) Player Four Factor Impact (N14)

**Team closure** (in-sample; the factor RAPM is fitted on the same segments). Each team's possession-weighted
average of its five players' impact margins is compared with its raw four-factor margins:

- Per factor, r is 0.91–0.98. In 2026, REB is 0.93 and FTR 0.91.
- Slopes are 1.04–1.63: the summed impacts understate team margins by about 20–40% (ridge shrinkage).
- At the index level, the team weighted z and the lineup sum of players' z correlate at r 0.94–0.97.

**Lineup results:** next season, set B (players with MPR and a player FFI):

- **Player FFI predicts lineup margins, but far worse than MPR.** It is +33.5 MSE pooled (block SE 3.3) and
  worse in all 5 seasons.
- It removes 59–72% of what MPR removes over the null forecaster, depending on the season. In 2026 that is 1.00% vs 1.69% of null MSE.
- Letting the fit choose the four factor weights does not help (+33.5).

## (4) 2027 non-D-I games (N1)

**Setup.** The local DB is fully synced through 2026-12-06, so both sides were compared on that day. Torvik's
2027 bundle was downloaded once (Last-Modified 2026-12-14).

**Result:**

- 362 of 365 D-I teams have exactly Torvik's game count.
- We have 385 non-D-I games; Torvik's W+L minus our D-I games is 386.
- The three teams that differ:
  - Detroit Mercy: Torvik +1
  - North Carolina A&T: Torvik +1
  - North Florida: Torvik −1
- **2027 does not repeat the 2020–2025 gap found in S2.**
- Locally, TeamSeasonRatings `games_played` lags the local game rows by 531 games. This is local staleness, not
  prod.

## Caveats

- Local DB, not prod (see "How MPR was run").
- Segment targets are noisy (2026 RMSE ≈ 79 per 100), so the deltas are small in relative terms. The SEs cluster
  by game. Pooled block SEs have only 5 (or 2) season clusters.
- Pre-2025 seasons are starter-unit lineups. Pre-2025 MPR is box prior plus starter-unit RAPM, and player FFI
  there covers starters only.
- EvanMiya and MPR share information through the box prior's training targets.
