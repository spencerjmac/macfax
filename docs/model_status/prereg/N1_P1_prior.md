# N1 P1 pre-registration: a last-season prior for the NCAA as-of ratings

Committed before any P1 result exists. Background: `evidence/N1/adj_as_is.md` (the solve as coded), `evidence/N1/ADJ0_report_2026-12-15.md` (the early-season gap to Torvik), `evidence/N1/P1_0_prior_audit.md` (what the prior is and weighs), `evidence/N1/P1_0b_projection.md` (the preseason projection loses to last season's rating at game 1). Harness: the 1b-3 walk-forward (`backend/backtesting/walkforward/`, pre-registration `N1_walkforward.md`), unchanged except for the prior options below. Local database, read-only; no deploy; `PipelineConfig` unchanged.

## Runs

All runs use the 1b-3 walk-forward: D-I v D-I games played to a final, seasons 2012–2026, each game predicted from a solve over games dated D−1 or earlier; as-of national averages; as-of HCA blended with the prior HCA at `PRIOR_GAMES` 1800; recency λ 0.004; importance weights on; hard-coded constants as in 1b-3. Counted seasons: 2014–2020 and 2022–2026 (12). 2021 and 2012–13 are reported apart with the constants chosen on all 12, not judged.

**B, baseline = the live config.** The production prior: the stored preseason projection (frozen file, ESPN-id mapped; coverage guard 95%), faded over 30 games (`α = max(0, 1 − n/30)`, target `α·projection + (1−α)·avg_ortg` for AdjO and AdjD); tempo shrinks to the league average; shrinkage `k = min(300, max(150, 300 − 6.25·avg games))` possessions. Seasons with no projection (2012–2019, 2021) are flat, as production is. 2020 uses its stored projection, as production would. No constant of B is tuned.

**W, plain swap (checkpoint; not tuned, not judged).** B with the target replaced by last season's ratings for every team in every season, projection off: AdjO, AdjD **and tempo** each target `α·L + (1−α)·avg` with the live α (fade 30) and the live `k`. `L` is centred: `L_o = avg_ortg(D) + (adj_o(S−1) − mean adj_o(S−1))`, likewise AdjD (on avg_ortg) and tempo (on avg_pace), where the S−1 values are the stored final ratings (`is_pre_tournament = False`) and the means run over S−1's D-I teams. A team with no S−1 rating gets the league average.

**V, the variant (tuned, judged).** Prior target and strength:
- Target: a weighted mix of the last m seasons' centred ratings (each season centred on its own D-I means, as in W), weights `w_j ∝ ρ^(j−1)`, j = 1…m. A team missing a season has the weights renormalised over the seasons it has; none → league average. Applied to AdjO, AdjD and tempo.
- Strength, per team, in games: `k_t = avg_pace(D) · max(F, K0 · max(0, 1 − n_t/G))` possessions, where n_t is the team's valid rating games through D−1. It replaces the live `k` and the live fade (the target is not faded). G = ∞ means no decay (k = max(F, K0)). F = 0 means no floor.
- The projection is not used.

**V1 (reported, not judged).** V restricted to m = 1 (one season).

**O, oracle ceiling (leaky, labelled, not judged).** V with m = 1 and the target taken from season S's own stored final ratings. Tuned on the same (K0, G, F) grid.

## Grid and tuning

| Constant | Grid | Extensions (steps outward, in order) | Natural limit |
|---|---|---|---|
| K0 (games) | 0.5, 1, 2, 3, 4, 6, 8, 12 | low 0.25, 0.125; high 16, 24, 32 | — |
| G (games) | 5, 10, 15, 20, 30, 45, 60, 90, ∞ | low 3, 2 | high (∞) |
| F (games) | 0, 0.5, 1, 2, 3 | high 4, 6, 8 | low (0) |
| season weights (m, ρ) | (1), (2, .25), (2, .5), (2, 1), (3, .25), (3, .5), (3, 1) | none | both ends (one season; equal three) |

- Tuning: leave-one-season-out over the 12 counted seasons. Each fold picks the grid point with the lowest pooled margin MAE over its 11 training seasons (the model's margin with its own as-of HCA, as 1b-3). Ties: the lower grid index in the order K0, G, F, weights.
- Grid-edge rule as 1b-3: if any fold picks a non-natural end, extend that end by its next step and re-tune; repeat until no fold sits at an extendable end or the steps run out.
- Schedules that give the same k for every n (for example F ≥ K0, or G = ∞) are solved once.
- λ (0.004) and PRIOR_GAMES (1800) stay at the live values; they are not re-tuned.

## Bar (V against B, 12 counted seasons pooled)

Paired differences are V minus B on the same games; SE = the larger of the paired game SE and the season-block SE (seasons as clusters), as in 1b-3. Margins and win probabilities as 1b-3: as-of HCA of each run's own solve, σ per forecaster per fold.

1. Pooled margin MAE: Δ < −2 SE. Pooled Brier: Δ < 0.
2. V beats last season's rating (the 1b-3 `last` forecaster: S−1 final ratings through the forecast formula, V's as-of HCA) on margin MAE in the **0–3 games bucket** and in **November**, pooled.
   - Games played = the smaller of the two teams' games (any opponent, final, played) dated before D in season S; 0–3 = the 0 and 1–3 buckets together.
3. No month (Nov, Dec, Jan, Feb, Mar, Apr) and no games-played bucket (0, 1–3, 4–6, 7–10, 11–15, 16–20, 21+) where V's MAE is worse than B's by more than 1 SE.
4. Totals: |pooled totals bias of V| ≤ |pooled totals bias of B|.
5. Chosen constants interior: no fold's K0, G or F at a non-natural edge of the final grid.

Pass all five → recommend V's constants for a ruling. No config is changed by P1.

Reported, not bars: Torvik (the S1 daily bundles, a private benchmark) and last season, in the ADJ-0 tables (games played, month, predicted-margin bucket; HCA and σ fitted per forecaster per fold on the games all forecasters cover); W, V1 and O; per-season results; chosen constants per fold.

## Order

1. This file, committed.
2. Checkpoint: W against B, reported before any tuning.
3. Grid, V, V1, O; tables; pass/fail per bar line.

## Addendum 1 (after the checkpoint, before any tuning)

Written after the W-against-B checkpoint (`docs/model_status/evidence/N1/P1_checkpoint.md`, commit 6e7588d) and before any grid solve. No V, V1 or O result has been produced.

1. **Reference.** W (the untuned last-season swap: S−1 centred ratings, live fade 30, live k) is the reference result of P1.
2. **Replacement rule.** V or V1 replaces W only if **both** hold for its nested leave-one-season-out held-out result over the 12 counted seasons:
   - (R) pooled margin MAE beats W by more than 2 paired SE: Δ(candidate − W) < −2 SE, SE = the larger of the paired game SE and the season-block SE, as in the bar; and
   - it passes bar lines 1–5 against B, as written above.
   If both V and V1 qualify, the one with the lower held-out pooled MAE replaces W. If neither qualifies, W is the P1 result.
3. **Oracle.** O is a labelled leaky ceiling (season S's own final ratings). It is never a candidate.
4. **Grid edge: widen once.** The grid-edge rule above is limited to a single extension per end: a fold at a non-natural end extends that end by its first listed step (K0 low 0.25, K0 high 16, G low 3, F high 4) and the grid is re-tuned once. A fold still at a non-natural end after that fails line 5; no further steps (0.125, 24, 32, 2, 6, 8) are used.
5. **Reporting.** Held-out results only (each counted season under its fold's constants; 2012, 2013 and 2021 under the all-season pick, reported apart): pooled and per season against B, W, last season and Torvik; the games-played, month and predicted-margin buckets; per-fold picks; any grid-edge pick; totals bias.
