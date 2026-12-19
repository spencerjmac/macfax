# N1 P2a pre-registration: each game measured against the national average of its own date

Committed before any P2a result exists. Background: `evidence/N1/adj_as_is.md` (the solve as coded), `evidence/N1/P1_report.md` (V), `evidence/N1/rollout/README.md` (V is live for 2027), `prereg/N1_P2a0_hca.md` and `evidence/N1/P2a0_report.md` (same harness, same bar; the as-of HCA site factor failed). Harness: the 1b-3 walk-forward (`backend/backtesting/walkforward/`) and the P1 specs, unchanged except for the one candidate option below. Local database, read-only; no deploy; `PipelineConfig` unchanged. Branch `audit/ncaa-p2a`.

## Question

The solve turns every game's raw efficiency into a rating-scale number with one league average: `aor_g = raw_oe · (avg_ortg / opponent AdjD) · site factor` (`compute_adjusted_ratings.py:613`), and likewise for defence. `avg_ortg` is a single season-to-date figure. League scoring is not constant over a season (November games are played in a different scoring environment from February games), so a team's November games enter its rating measured against a different average than its February games, and the ratings carry that drift. P2a asks whether measuring each game against the national average of its own date improves the walk-forward forecast.

## Runs

All runs use the 1b-3 / P1 walk-forward exactly as in `N1_P1_prior.md` and `N1_P2a0_hca.md`: D-I v D-I games played to a final, seasons 2012–2026, each game predicted from a solve over games dated D−1 or earlier; as-of national averages; as-of HCA blended with the prior HCA at `PRIOR_GAMES` 1800; recency λ 0.004; importance weights on; shrinkage and the other hard-coded constants as in 1b-3. Counted seasons: 2014–2020 and 2022–2026 (12). 2021 and 2012–13 are reported apart, not judged. σ per forecaster per fold as in 1b-3. Nothing is tuned: no grid, no leave-one-season-out choice.

**V, baseline (the live model).** The P1 spec `("V", 3, 0.5, 6, 90, 0)` with the live constants in every season, exactly as in P2a0 (V's pooled MAE there: 8.8659).

**VN, the candidate.** V with one change in the solve. Let `A_ref` be the day's as-of national average efficiency (the existing `avg_ortg` of the solve for forecast day D, through D−1, blended as in 1b-3). For every team-game row dated E (E ≤ D−1) the raw offensive and defensive efficiency are rescaled before the opponent adjustment:

`raw_oe' = raw_oe · A_ref / A(E)`, `raw_de' = raw_de · A_ref / A(E)`,

where `A(E)` is the national average efficiency for the date of that game. Everything else in the solve (opponent adjustment, site factors, weights, shrinkage, prior, tempo, convergence) is as in V and uses `A_ref` as before; the forecast (`neutral_forecast`, `avg_ortg` of the day) is unchanged. Pace is not rescaled (the question is about efficiency). A game on date D−1 has `A(E) = A_ref` in variant (a) and so is unchanged by construction. Each rescale uses only games dated on or before E ≤ D−1, so no information from D or later enters.

`A(E)` has two variants, both from the D-I v D-I rows with both teams' boxes (the rows `compute_national_averages` / `nat_avg_asof` use), `100 · Σ pts / Σ possessions` with possessions the mean of the two teams' estimates, and both blended with the previous season's stored final `avg_ortg` by `w = min(1, g / 1000)` (g = games in the sum), the rule 1b-3 already uses for the day's average:

- **(a) VN-a, season to date.** Games dated on or before E in the season. (At E = D−1 this is `A_ref`.)
- **(b) VN-b, trailing 21 days.** Games dated E−20 … E (21 calendar days, E included), g counted in that window, so the first weeks lean on the previous season's average more than (a) does.

Each variant is judged on its own against the bar below; there is no correction for two comparisons and no choosing between them by result. If both pass, both are reported and the ruling picks. Option off = V: the production solve and the start check are unchanged.

## Bar (each variant against V, 12 counted seasons pooled)

Same bar as P2a0. Paired differences are VN − V on the same games; SE = the larger of the paired game SE and the season-block SE (seasons as clusters), as in `N1_P1_prior.md`. MAE is the margin MAE with each run's own as-of HCA.

A variant passes if all of the following hold:

1. **Gain** (either):
   - **(a)** pooled Δ MAE < −2 SE; or
   - **(b)** Δ MAE < −2 SE on the games of February and March (pooled over the counted seasons), **and** November is not worse: Δ MAE(Nov) ≤ +1 SE.
2. **No bucket worse.** No month (Nov, Dec, Jan, Feb, Mar, Apr) and no games-played bucket (0, 1–3, 4–6, 7–10, 11–15, 16–20, 21+; games played = the smaller of the two teams' games dated before D) where VN's MAE is worse than V's by more than 1 SE (Δ MAE > +1 SE of that bucket).
3. **Totals.** |pooled totals bias of VN| ≤ |pooled totals bias of V| (totals as 1b-3: the model's neutral total, counted seasons).

Pass → recommend for a ruling. No config or code default is changed by P2a (the option is off unless asked).

## Reported, not bars

- Pooled and per-season: MAE, Brier, Δ vs V with SE, seasons better; 2012, 2013 and 2021 apart.
- Buckets: games played, month, predicted-margin buckets (V's |margin| 0–5, 5–10, 10–15, 15–20, 20–25, ≥25), each with Δ MAE vs V ± SE.
- Totals bias per variant and V; totals MAE.
- **Tail bias at ≥ 25** (also ≥ 20, ≥ 30): for games where the run's own predicted |margin| ≥ threshold, the favourite-side bias `mean(sign(m) · (m − actual))` for V and each variant, with n and MAE; and both runs on the games V predicts at ≥ threshold.
- The size of the correction: per season and month, mean `A_ref / A(E)` over the rows used at that month's forecast days, for (a) and (b); and the season's `A(E)` at the first and last game day.
- Team-rating shift VN − V at the last forecast day of each season (mean |ΔAdjEM|, mean |ΔAdjO|, mean ΔAdjO) and the change in the day's league-mean AdjO.

## Checks before the candidate runs

- With `A(E)` set to `A_ref` for every row the candidate solve equals V to 1e-12 (unit test).
- The per-date `A(E)` of (a) at E = D−1 equals the 1b-3 as-of average of day D (`SeasonCtx.natavg`) to 1e-9, and its game count equals `nat_avg_asof`'s (test, three seasons).
- The start check (numpy solve against `compute_adjusted_ratings --as-of`) is run as in P1/P2a0 and must pass.
- V's walk-forward result is compared with the P2a0 run of the same spec (max |diff| of the day arrays; expected about 1e-13).

## Order

1. This file, committed.
2. Option, per-date averages, tests.
3. V, VN-a and VN-b solves; tables; pass or fail per line per variant; the report.
