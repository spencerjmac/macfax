# ADJ-0.1: the NCAA ratings solver as coded

Read 2026-12-15 on `main` f611f29 (branch `audit/ncaa-adj`). Nothing here is a recommendation; it is what the code does. `CAR` is `backend/ncaa/management/commands/compute_adjusted_ratings.py`. Numbers marked "local" come from the local `macfax` database, read-only; the one fact about production configuration that could not be checked is listed at the end.

## Where it runs

Nightly chain (`update_ncaa_teams.py:156-206`): `compute_team_metrics` → `seed_conferences` → `compute_national_averages` → `compute_adjusted_ratings` (season, iterations) → `compute_hca` → `compute_sigma` → adjusted four factors → FFI → SOR / game value / SOS / WAB. The pre-tournament snapshot runs the same command with `--pre-tournament` (`_pipeline_base.py:24-31`), which cuts the games at Selection Sunday (`CAR:243-244`). `--as-of DATE` is the same cutoff for any date and writes nothing (`CAR:213`).

## 1. What is solved

For every D-I team, three numbers (AdjO, AdjD, AdjTempo), iterated until they agree with the game values they imply (`CAR:499-726`). One team-game gives:

```
raw_oe   = 100 · team pts / own possessions                      CAR:543
raw_de   = 100 · opponent pts / own possessions                  CAR:544
raw_pace = 40 · own possessions / game minutes                   CAR:547
AdjO_g   = raw_oe · (avg_ortg / opp AdjD) · site factor          CAR:572-575
AdjD_g   = raw_de · (avg_ortg / opp AdjO) · site factor          CAR:576-579
Pace_g   = raw_pace · (avg_pace / opp AdjTempo)                  CAR:580-583
```

A team's rating is the weighted mean of its game values pulled toward a prior (section 5). `adj_em = AdjO − AdjD` (`CAR:805`), stored to 4 places with each of the three rounded separately (`CAR:813-816`). Opponent ratings are those of the previous iteration; all teams update together (`new_ratings` replaces `ratings` once per pass, `CAR:726`), not one team at a time.

## 2. Rows and teams

- **Team set:** D-I that season by `TeamSeasonMembership` (`d1_q`, `ncaa/utils/d1.py`) and having a `TeamSeasonMetrics` row of the same kind (`CAR:285`).
- **Rows:** `TeamGameStats` of `status='final'` games where the team **and** the opponent are D-I that season (`CAR:427-443`). A game against a non-D-I opponent is dropped for both sides, not down-weighted. It is also left out of the games count behind the shrinkage constant (`CAR:314-321`). A row also needs the opponent's row (`CAR:538-540`) and an opponent in the team set (`CAR:522`).
- **Canceled and 0-0 games:** the solve has no played-games filter (`played_games_q` is not imported). A final 0-0 row has no box score, so `poss_g ≤ 0` and it is skipped (`CAR:535`), but it is still counted in `team_games_count` (`CAR:321`), so it moves the shrinkage constant and the freeze iteration. Since 0.10b, canceled and postponed games carry their own status and are not `final`. Local counts: no final 0-0 game 2005-2011 or 2014-2027; 68 in 2012 and 52 in 2013 (the 120 games ESPN stored 0-0 that were played, left for 0.10d). The 0-0 rows therefore change nothing for 2014-2027 locally (check 2(b) in the report).
- **Neutral:** `game_site(home_away, neutral_site)` (`ncaa/models/games.py:263-272`) is neutral when the game flag is set or the row says `N`. A neutral game takes factors 1.0 / 1.0 (`CAR:549-557`).
- **Elevation:** away-side bonus of 0.001 on the factor per 1,000 ft above the team's own home elevation, skipped when `Game.neutral_site` is set (`CAR:559-570`). It tests the game flag only, not the row's `N`; no local row has `N` without the flag (check 2(d)).

## 3. Possessions, pace, tempo

- **Possession formula:** `FGA − ORB + TOV + 0.44·FTA`, the team's own box (`CAR:529-534`). No 1.07 offensive-rebound factor and no team-rebound handling. The same expression is `TeamGameStats.poss_team` (`games.py:469-471`).
- **Three different possession counts coexist.**
  - (i) The solver divides both `raw_oe` and `raw_de` by the team's own possessions (`CAR:543-544`); the opponent's points are therefore scaled by the team's count, not the opponent's.
  - (ii) The raw start values of the as-of path and `compute_team_metrics` use the game mean `0.5·(poss_team + poss_opp)` (`CAR:947-949`; `poss_game`, `games.py:481-487`).
  - (iii) `compute_national_averages` uses `poss_game` (`compute_national_averages.py:70-82`).
  Check 2(e) measures the formula against play-by-play.
- **Game minutes:** 40 + 5 per overtime from `period_count`, else 45 when `went_to_ot` (`games.py:252-257`; `CAR:545-547`).
- **Tempo adjustment:** only the pace number has one: opponent-scaled by `avg_pace / opp_pace` (`CAR:580-583`), shrunk toward `avg_pace` with the same k (`CAR:636`). The efficiencies are per possession and carry no pace correction. The forecast turns the two teams' tempos into game pace by `2ab/(a+b)` (`api/matchup_engine.py:12-24`).

## 4. Weights

One weight per team-game: `weight = poss_g · w_time · w_imp · team_imp_scale` (`CAR:612`). The mean is therefore **possession-weighted**, not game-weighted, and a long (overtime) or fast game counts for more.

- **Recency** (`CAR:357-421`, λ = `PipelineConfig.recency_lambda` = 0.004, local row): `w_time = exp(−λ · days before the latest game counted)`. The reference date is the last final game in the season, or the cutoff (`CAR:375-377`). Half-life ≈ 173 days, longer than a season, so the first game of a 130-day season gets 0.59 of the last's weight. Each team's weights are rescaled so Σ poss·w_time stays Σ poss, the rescale clipped to [0.80, 1.25] (`CAR:391-413`).
- **Mismatch / close-game weight** ("importance", `CAR:591-610`; constants hard-coded at `CAR:221-225`, not read from config):
  ```
  gap     = |AdjEM_team − AdjEM_opp|          (this pass's ratings)
  base    = max(0.35, 1 / (1 + (gap/40)²))    reaches the 0.35 floor at a gap of 54.5
  closer  = max(0, |expected margin| − |observed margin|)    per 100 possessions
  boost   = 1 + 0.40 · (1 − exp(−closer/12))
  w_imp   = min(1, base · boost)
  ```
  Because of the `min(1, …)` the weight never exceeds 1: a close game against a mismatched team can only recover what the gap took away. There is **no cap on a blowout's margin**; a 40-point win over an equal opponent counts in full, and a mismatch is down-weighted by the rating gap, not by the score.
- **Freeze:** the importance weights are recomputed each pass up to iteration `FREEZE = max(4, min(20, int(avg games / 2)))` (`CAR:346-352`; 15 for a full season), then held (`CAR:659-662`). At the freeze a per-team rescale makes Σ poss·w_time·w_imp equal Σ poss·w_time again, clipped to [0.85, 1.30] (`CAR:666-701`), and applies from the next pass. A run that converges before the freeze pass would never freeze or rescale; full-season solves take 50-65 passes (numpy check, six seasons), so the freeze at about 15 always comes first.
- **Site factors:** home team 0.9862 offense / 1.0140 defense, away the reverse (`CAR:552-555`), hard-coded. In efficiency terms that moves the home team's per-100 margin by about 2 × 1.4% × 105 ≈ 2.9, or about 2.0 points at 68 possessions. The HCA used in forecasting is a separate number (section 8), measured after the ratings: stored 2.9-3.8 points in 2014-2026 (2021 lowest, 2.88), and the walk-forward's fitted forecast HCA 3.9-4.0. How the two add up has not been tested here.

## 5. Shrinkage (the "150")

```
k          = min(300, max(150, 300 − 6.25 · avg_games))                       CAR:329-337
avg_games  = D-I team-games through the cutoff / D-I teams                     CAR:314-323
AdjO       = (Σ w·AdjO_g + k · prior_off) / (Σ w + k)                           CAR:629-632
AdjD, Pace = the same with prior_def and avg_pace                               CAR:633-636
```

- **Units:** k is a number of possessions: pseudo-observations at the prior's value. At about 68 possessions a game, 150 is about 2.2 games and 300 about 4.4. `k` is one league-wide number, the same for every team on a given day; it reaches 150 when the average team has played 24 games.
- **What it shrinks toward:** the national average `avg_ortg` for both AdjO and AdjD, `avg_pace` for tempo (`CAR:626-627`, `640-642`). **Not** the team's previous rating. If `use_bpr_prior` is on and at least 95% of D-I teams have a `TeamSeasonProjection` for the season, the target is the projection, blended to flat as `α = max(0, 1 − n_games / 30)` (`CAR:619-624`, coverage guard `CAR:293-310`).
- **Local config row:** `use_bpr_prior = True`, decay 30, iterations 150, convergence 0.001 (the code default for `use_bpr_prior` is False and for iterations 75, `models/base.py:244-300`). The 1b-3 notes record that the stored 2020 projection is unusable (adj_em SD 25.7).
- **What that means in numbers:** a team with 30 games has about 2,000 possessions: the prior is 7% of its rating at k = 150. At 3 games (k ≈ 281 on a league average of 3) its ~200 possessions give the prior 58% of the weight; at 8 games (k = 250) about 31%.

## 6. National average

`avg_ortg` and `avg_pace` come from `NationalAverages`, computed by `compute_national_averages` over all D-I v D-I final games where both teams have a box (`compute_national_averages.py:41-98`), possession-weighted by `poss_game`, and recomputed every night, so during a season they follow the games to date. They are read once per solve (`CAR:234-241`) and used in the opponent ratio (`CAR:573-581`) and as the shrinkage target. The solved ratings are never fed back: `--update-natavg` is off by default (`CAR:856-875`), so nothing forces mean AdjO or mean AdjD to equal `avg_ortg`, or mean AdjEM to zero. A historical `--as-of` solve still reads the stored full-season value (`CAR:234`); that is the look-ahead the walk-forward replaces with its own as-of average.

## 7. Convergence

Stops when the largest change in any team's AdjEM between passes is under 0.001, or at the iteration limit (`CAR:716-726`, local 150). Local solves converge in 50-65 passes (numpy check, 2014-2026 seasons sampled). Start values: stored `TeamSeasonMetrics` raw ratings for a full-season run, raw ratings recomputed over the games before the cutoff for `--as-of` (`CAR:465-484`; the as-of start uses the game-mean possessions, `CAR:939-958`).

## 8. What is outside the solver but feeds forecasts

- **HCA** (`compute_hca.py:70-150`): for each non-neutral home game, actual margin minus `(AdjEM_home − AdjEM_away) · mean tempo / 100`, using stored ratings of the full season (so it includes the game itself); the mean is the season's HCA. For the season in progress it is blended with the three prior seasons' stored values at 1,800 games' weight (`analytics/hca.py:17-31`); a completed season keeps its value unless `--recompute`.
- **σ** (`compute_sigma.py`): SD of the residuals of the forecast from the stored full-season ratings and the stored HCA, over the same season's games. It is in-sample and full-season (9.9-10.8 in 2014-2026), over every final D-I v D-I game with both scores, with no played-games filter (`compute_sigma.py:75-130`).
- **Forecast** (`api/matchup_engine.py:164-268`): pace `2ab/(a+b)`; points = `AdjO · opp AdjD / avg_ortg · pace/100` per side; home ± HCA/2; P = Φ(margin/σ). No margin cap, no shrinkage of the forecast margin.

## Not verified here

- Production `PipelineConfig` (use_bpr_prior, iterations, λ, floor/ceiling). Reading it is a prod command, so it waits for a go-ahead: `docker compose exec -T backend python manage.py shell -c "from ncaa.models import PipelineConfig as P; c=P.get_config(); print({f.name: getattr(c, f.name) for f in c._meta.fields})"`.
- Whether the as-coded site factor (about 2 points) and the stored HCA (2.9-3.8 points) double-count or leave a remainder. The report's by-margin table shows the model's blowout forecasts overstate the favourite; that table cannot separate the two.
