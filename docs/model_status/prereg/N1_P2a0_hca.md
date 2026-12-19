# N1 P2a0 pre-registration: the solver's home/away adjustment from the as-of fitted HCA

Committed before any P2a0 result exists. Background: `evidence/N1/adj_as_is.md` (the solve as coded), `evidence/N1/P1_report.md` (V), `evidence/N1/rollout/README.md` (V is live for 2027). Harness: the 1b-3 walk-forward (`backend/backtesting/walkforward/`, pre-registration `N1_walkforward.md`) and the P1 specs (`N1_P1_prior.md`), unchanged except for the one candidate option below. Local database, read-only; no deploy; `PipelineConfig` unchanged. Branch `audit/ncaa-p2a0`.

## Question

The production solve neutralises every home and away game with two hard-coded constants, `HOME_OFF = 0.9862` and `HOME_DEF = 1.0140` (`compute_adjusted_ratings.py`; `HOME_DEF` is 1/`HOME_OFF` to 5 digits). Separately, the model's forecast adds a fitted HCA (as-of, blended with the prior seasons' HCA) on top of the neutral margin. The constants imply about 2.0 points per game at league-average efficiency and pace, against fitted HCA of 3.4 to 4.2 in the stored seasons (the exact figure per season is reported). If the two disagree, the ratings carry the unremoved part of home advantage. P2a0 asks whether neutralising with the as-of fitted HCA improves the walk-forward forecast.

## Runs

All runs use the 1b-3 / P1 walk-forward exactly as in `N1_P1_prior.md`: D-I v D-I games played to a final, seasons 2012–2026, each game predicted from a solve over games dated D−1 or earlier; as-of national averages; as-of HCA blended with the prior HCA at `PRIOR_GAMES` 1800 for the margin forecast; recency λ 0.004; importance weights on; shrinkage and the other hard-coded constants as in 1b-3. Counted seasons: 2014–2020 and 2022–2026 (12). 2021 and 2012–13 are reported apart, not judged. σ per forecaster per fold as in 1b-3. Nothing is tuned: there is no grid and no leave-one-season-out choice in P2a0.

**V, baseline (the live model).** The P1 spec `("V", 3, 0.5, 6, 90, 0)`: last 3 seasons' centred final ratings, weights ρ^(j−1) with ρ = 0.5, applied to AdjO, AdjD and tempo; per-team prior strength `k = avg_pace · max(0, 6 · max(0, 1 − n/90))` possessions; projection not used; hard-coded site factors 0.9862 / 1.0140. These are the constants in `PipelineConfig` on prod, used for every season (not the per-fold picks of P1), so V here can differ slightly from P1's held-out V (8.869).

**VH, the candidate.** V with one change: the home/away adjustment comes from the as-of fitted HCA instead of the constants. For each forecast day D:

1. `H(D)` = the model's HCA of that day in points per game: `blend(hca_cur, n, prior_hca, 1800)` (`ncaa.analytics.hca.blend_hca`), where `hca_cur` is the strength-adjusted estimate of the solve through D−1 (`hca_asof`: mean over non-neutral home games before D of margin − (em_home − em_away) · mean tempo / 100) and `n` its home-game count; `prior_hca` is the mean stored HCA of the three seasons before S. Only games dated D−1 or earlier enter.
2. Conversion to site factors, with the as-of national averages of day D: `g = H · 100 / (avg_ortg · avg_pace)`, `f = (−g + √(g² + 4)) / 2`, so that `1/f − f = g`. The home team's offence factor is `f`, its defence factor `1/f`; the away team's are `1/f` and `f`; neutral and `home_away = N` games are 1.0. This reproduces the constants when `H` is about 2.0 points. The elevation term is unchanged (±0.001 per 1,000 ft, added to the factors as in the solve).
3. Fixed point: `H` depends on the ratings and the ratings on `H`. Pass 0 solves with the constants and gives `H0`; pass k+1 solves with `f(H_k)` and gives `H_{k+1}` from its own ratings. Stop when `max_D |H_{k+1} − H_k| < 0.01` points over the day's single value, or after 4 passes. The forecast uses the final pass's ratings and the final pass's `H` (the blend of that pass's estimate), as the baseline does. The number of passes and the largest remaining `|ΔH|` are reported per season; if any season stops at 4 passes with `|ΔH| ≥ 0.01`, that is reported as not converged and the result stands as run.

The forecast margin is the neutral margin from the candidate's ratings plus the candidate's `H` for non-neutral games, as for V. Every other forecaster in the tables (last season) gets the run's own `H`, as in 1b-3.

## Bar (VH against V, 12 counted seasons pooled)

Paired differences are VH minus V on the same games; SE = the larger of the paired game SE and the season-block SE (seasons as clusters), as in `N1_P1_prior.md`. MAE is the margin MAE with each run's own as-of HCA.

VH passes if all of the following hold:

1. **Gain** (either):
   - **(a)** pooled Δ MAE < −2 SE; or
   - **(b)** Δ MAE < −2 SE on the games of February and March (pooled over the counted seasons), **and** November is not worse: Δ MAE(Nov) ≤ +1 SE.
2. **No bucket worse.** No month (Nov, Dec, Jan, Feb, Mar, Apr) and no games-played bucket (0, 1–3, 4–6, 7–10, 11–15, 16–20, 21+; games played = the smaller of the two teams' games dated before D) where VH's MAE is worse than V's by more than 1 SE (Δ MAE > +1 SE of that bucket).
3. **Totals.** |pooled totals bias of VH| ≤ |pooled totals bias of V| (totals as 1b-3: the model's neutral total, counted seasons).

Pass → recommend VH for a ruling. No config or code default is changed by P2a0 (the option is off unless asked).

## Reported, not bars

- Pooled and per-season: MAE, Brier, Δ vs V with SE, seasons better; 2012, 2013 and 2021 apart.
- Buckets: games played, month, and predicted-margin buckets (|margin| 0–5, 5–10, 10–15, 15–20, 20–25, ≥25), each with Δ MAE vs V ± SE.
- **Tail bias at ≥ 25**: for games where the run's own predicted |margin| ≥ 25, the favourite-side bias `mean(sign(m) · (m − actual))` for V and for VH, with n and MAE.
- What the hard-coded factors equal in points per season: `H_hc = avg_ortg · (1/0.9862 − 1/1.0140) · avg_pace / 100` for each season with its stored final national averages, beside the stored fitted HCA, and the as-of fitted `H` of VH by month (mean over the days, first day, last day).
- Convergence of the fixed point (passes, remaining |ΔH|), and the team-rating shift VH − V (mean |ΔAdjEM| at the last day, home-heavy and road-heavy teams if the data show a pattern).

## Part 2: ORDER BY in the production load

`compute_adjusted_ratings` loads its team-game rows (`_all_tgs_rows`) with no ORDER BY. On prod the query is planned in parallel and the row order changes between runs, which makes a repeated solve differ at about 1e-13 (`evidence/N1/rollout/README.md`). A fixed sort `ORDER BY game_id, team_id` is added. This changes no value except float summation order.

Check, before the candidate runs: the production `--as-of` solve under V (the guard's first season patched in the process, as the closure scripts do) at the start-check cutoffs and at every counted season's mid-season cutoff, once on `main` (7ec408d) and once on this branch, same database; every team's AdjO, AdjD and tempo must agree to 1e-9 (expected about 1e-12). Pass → the ORDER BY stays. The numpy walk-forward harness sorts its own rows in Python and does not read this query; its V result is compared run to run to show it is unchanged (pooled MAE equal to 1e-9).

## Order

1. This file, committed.
2. ORDER BY and the check above.
3. VH and V solves; tables; pass or fail per line; the report.
