# CR-0: CFB L1 v0 as coded

Branch `audit/cfb-rating` off main `57f3e5f`. `backend/cfb/l1.py` is unchanged since `aa4f90e` (2026-12-08); line numbers below are that file unless another is named. Nothing was changed in code. Numbers that come from a run are in `cr0_errors.md`.

## One-line model

For one season, fit at a cutoff: `clip(home_pts − away_pts, ±cap) = r_home − r_away + HFA·[not neutral] + e`, ridge-penalised toward `κ·(last season's final rating)`. Ratings are then centred on the FBS mean (`l1.py:1-11`, `124-145`).

## 1. Target and centring

| Item | As coded | Where |
|---|---|---|
| Target | `home_points − away_points` of the final score, overtime included, one row per completed game with scores | `l1.py:114`; filters `cfb_backtest_l1.py:35-37`, `cfb_rate_l1.py:43` |
| Clipped to | `±cap`, `cap = 100` (L1_V0) | `l1.py:133`, `42` |
| Intercept | None. The home/away label carries the sign; home advantage is the `HFA` column | `l1.py:75-83` |
| Target centring | Not centred | `l1.py:133` |
| Rating centring | After the solve, `r − mean(r over FBS teams)`, so an FBS rating is points against an average FBS team on a neutral field. FCS teams are centred with the same constant | `l1.py:142-145`, `159-164` |
| Level of the solve | The penalty ties the FBS mean to `κ·mean(prior)`, about 0 because last season's ratings were centred; nothing else pins it | `l1.py:129-132` |

## 2. Margin cap

`L1_V0["cap"] = 100` (`l1.py:42`). The largest margin in 2014-2025 is 79 (FBS-v-FBS 78), so the cap never binds: margins are uncapped. For scale, a cap of 35 would bind in 1,371 of 10,373 games. Held-out fold choices: the narrow-grid run picked cap 35 in 1 of 12 folds (2017), the widened and kappa-extended runs in 4 of 12 (2014, 2017, 2018, 2024); the committed single constants use 100. The pooled MAE of cap 35 vs 100 is within 0.001 at the top of the grid (`cr0_runs.md`).

## 3. λ and shrinkage

- Every FBS team: ridge `λ·(r_t − κ·prior_t)²`, `λ = 3`, `κ = 0.7` (`l1.py:129-132`, `42`). A team with no prior gets prior 0 (an average FBS team), `prior.get(t, 0.0)` (`l1.py:132`).
- Every FCS team: `λ_fcs·d_t²` with `λ_fcs = 2` on the deviation from the shared FCS level (`l1.py:130`, `80`). No prior.
- `HFA` and the shared `fcs_level`: ridge `TINY = 1e-6` only, i.e. unpenalised (`l1.py:28`, `127`).
- `λ` is in pseudo-games: every game has weight 1, so the prior's weight at a team with `g` games is `λ/(λ+g)` (`l1.py:9`): 100% at 0 games, 50% at 3, 25% at 9, 20% at 12.
- All coordinates are solved together by `solve(G + diag(L), X'y + L·μ)`, one solve per distinct cutoff (`l1.py:136-138`).

## 4. Home field: fitted value vs the value the solver uses

- One league-wide HFA, fitted in the same solve on the cutoff games (neutral rows have a 0 in its column, `l1.py:79`). No team, venue, altitude, rest or travel term.
- **Backtest / as-of prediction:** the HFA of that game's cutoff fit, `beta[:,0]` (`l1.py:149-156`). With no earlier game it is exactly 0 (nothing but `TINY` acts on it). Mean value used on campus games: wk 0-2 4.9, wk 3-5 4.3, wk 6-9 3.1, wk 10+ 3.0 (week 2 alone 6.3) (`cr0_errors.md` §4, §9).
- **Stored ratings, CFP projections, ratings page:** the HFA of the fit at the ratings' as-of date, saved on each `CFBTeamRating` row (`l1.py:159-164`, `cfb_rate_l1.py:51,63`) and applied to every non-neutral game (`cfp.py:113-116`, `ratings_table.py:89`). 2026: 3.58 (as of 2026-12-08 and 2026-12-15).
- **Season-final fitted HFA, 2014-2025:** 2.68, 2.40, 2.73, 2.85, 2.54, 3.13, 1.07 (2020), 2.12, 2.35, 2.74, 3.38, 3.53 (`cr0_errors.md` §4).
- So the fitted value (changes every day of the season, starts at 0, is high in weeks 2-5) and the value the product shows (the as-of fit) are the same quantity at different dates; the product never uses an HFA that is shrunk, pooled across seasons or fixed.

## 5. Neutral sites and overtime

- **Neutral:** CFBD `neutralSite` stored as `is_neutral` (`ingest.py:68`); a neutral game has no HFA term (`l1.py:79`). Nothing else is done: the "home" label of a neutral game is arbitrary, and there is no pseudo-home or crowd term. Bowls are neutral; CFP first-round games on campus are not (`cfp.py:5`).
- **Overtime:** no handling. The final score is used, so an overtime game enters as a small margin at full weight. There is no OT flag in the model; 383 of 8,551 pooled FBS-v-FBS games went to overtime (`cr0_errors.md` §9).
- **Garbage time, blowouts, rest, injuries, weather, coaches:** none. Only the final score is used.

## 6. FCS handling

- Level per team-season is the level of the team's first game row in the season (`level.setdefault`, `l1.py:101-103`), from CFBD's classification (`ingest.py:64`). Anything other than `fbs` is treated as FCS (`l1.py:110`: `level != "fbs"`); the stored data has only `fbs` and `fcs`.
- FCS team rating = `fcs_level + d_team`, `d` shrunk to 0 by `λ_fcs` (`l1.py:80`, `130`, `142-143`). `fcs_level` is one number shared by every FCS team, fitted from that season's cutoff games, unpenalised. With no FCS game before the cutoff it is 0: an unseen FCS team is predicted equal to an average FBS team (`cr0_errors.md` §6).
- The FCS side exists only for teams that played an FBS team: the games table holds no FCS-v-FCS games.
- FCS games get full weight in the solve; they inform the FBS rating through the margin like any game (and carry the HFA term).
- FCS teams get no prior (`l1.py:132` is FBS only). A team that moves up carries last season's FCS rating (about −27 against the FBS mean, ×κ) as its prior; that is how the prior chain treats promoted teams (`l1.py:142-145`, `170-178`). Their first-season residuals vs FBS opponents are in `cr0_errors.md` §9 (small n, mixed sign).
- Season fits: fitted FCS level vs the FBS mean was −25.0 to −30.4 in 2014-2025 and −34.2 in 2026.

## 7. Prior and fade

- Prior = the previous season's full-season fit (every completed game, bowls and CFP included), centred (`l1.py:167-178`: `prior = ratings`). The first season of the chain, 2013, starts from an empty prior; its games come from the raw CFBD response, not the DB (`cfb_backtest_l1.py:48-55`). The chain runs year after year with the same constants (`cfb_rate_l1.py:38-40`).
- Memory is one season deep, through `κ·prior`. No roster, transfer, recruiting, talent, returning-production, coach or Elo input exists; Elo and the line are benchmarks only (`l1.py:14-15`). Of the tables in `cr0_data.md`, only games feed the model.
- Fade: only the ridge. Prior weight `λ/(λ+g)` with `g` the team's own games so far (§3). There is no calendar fade and no per-team confidence in the prior (an FBS team that played 12 games and one that played 13 get the same `λ`).
- No-prior FBS teams (new to the data or to FBS): 0 (`l1.py:132`). In 2014-2025 this touched 0 to 22 games a season (`cr0_errors.md` §9).

## 8. Game weights

All games weigh 1. There is no recency weight, no weight by week, margin, site, conference, FCS opponent or OT, and no duplicate or garbage-time handling. Days with several games are not weighted down. (`l1.py:93-94`: `G = X'X`; `133-138`.)

## 9. σ and the win-probability formula

- `win_prob = Φ(pred / σ)` (`l1.py:183-188`).
- `L1_V0_SIGMA = 16.28` (`l1.py:43`) is defined but **referenced nowhere**: `grep` finds it only at its definition. The backtest computes its own σ in each fold as the SD of the training seasons' residuals (`cfb_backtest_l1.py:173`), 16.1-16.4 across folds.
- σ is one number for every game: it does not depend on week, margin, FCS or neutral. Residual RMSE by phase is 16.1 (wk 10+) to 18.1 (wk 0-2) (`cr0_errors.md` §3).
- Win probabilities are not published (C2 is Failed; `cfb/ratings_table.py`, `cfb/cfp.py` state "no win probabilities").

## 10. As-of rules

| Rule | Backtest (`cfb_backtest_l1`, V0-2 and CR-0) | Stored ratings (`cfb_rate_l1`) |
|---|---|---|
| Games used for a prediction | Games with Eastern date **strictly before** the game's Eastern date: `searchsorted(day, day_eval, side="left")` (`l1.py:89`) | Games with Eastern date **on or before** `--as-of` (`cfb_rate_l1.py:45`: skip if `> as_of`) |
| Date | UTC kickoff converted to `America/New_York` (`l1.py:27`, `100`, `115`) | same |
| Same-day games | Never inform each other | The as-of day's games are in the fit |
| Prior | Previous season's final ratings from the chain run with the same constants | same |
| Completed games only | `completed` with both scores (`cfb_backtest_l1.py:35-37`) | same (`cfb_rate_l1.py:43`) |
| Constants | Chosen per held-out season on the other seasons (V0-2), or the single committed set (this run) | Committed set |

What is not as-of: the stored game row is today's (final score, `is_neutral`, `level`, conference title flag, classification); a later correction or reclassification would be visible to an earlier prediction. Not checked how many rows changed. CFBD Elo and closing lines are used as CFBD returned them; whether CFBD's pregame Elo was frozen before kickoff is unverified here. The committed constants were fitted on the same 2014-2025 games they are scored on (`l1.py:38-41`); the held-out figures are the LOYO ones.

## 11. What the model does not use (for the later design)

Prior-season rosters, recruiting, talent, returning production, transfers, coach changes, venue coordinates and elevation, rest days, travel, injuries, weather, per-game offence/defence splits (the points model in `cfp.py` is a separate secondary model, C6), pace, play-by-play. The data for most of these is stored locally for 2014-2026 (`cr0_data.md`); coaches are not stored.
