# N1 P2f pre-registration: forecast-side efficiency weights a and d (ratings unchanged)

Committed before any P2f result exists. Background: `prereg/N1_P2d_luck.md` and `evidence/N1/P2d_report.md` (V+d2 at r = 0.25 is the standing P2 result), `prereg/N1_P2dt_tails.md` (the expanding-window fit and in-fold σ rules reused here), `prereg/N1_P2b_recency.md` (revised bar line 2). Harness: the 1b-3 walk-forward and the P2d specs, unchanged. Local database, read-only; no deploy; `PipelineConfig` unchanged. Branch `audit/ncaa-p2f`.

## Question

The forecast combines the two teams' ratings multiplicatively: A's points = AdjO_A · AdjD_B / avg · pace / 100. That is 1·(AdjO_A − avg) + 1·(AdjD_B − avg) plus a cross term, i.e. it gives offence and defence the same, unshrunk weight. Ratings are noisy and may be over-dispersed (or the two sides may carry different amounts of signal). Would additive weights a on the offence deviation and d on the opponent's defence deviation, fitted on earlier seasons, forecast better? The ratings and the HCA are not touched.

## Runs

**B, baseline = V+d2 (r 0.25).** The spec `("VL", "d2", 0.25, 3, 0.5, 6, 90, 0)` of P2d in every season; the as-of solves are B's. Harness as in the earlier P2 tasks: D-I v D-I games played to a final, seasons 2012–2026, each game predicted from a solve over games dated D−1 or earlier; as-of HCA blended at 1800; counted seasons 2014–2020 and 2022–2026 (12); 2012, 2013, 2021 reported apart, not judged. B's margin is the multiplicative neutral forecast plus the as-of blended HCA for non-neutral games (pooled MAE 8.8424).

**P2f, the candidate.** For each game the same as-of ratings of B (AdjO, AdjD, tempo of the home team h and the away team a from the solve through D−1) and the day's as-of national average efficiency `avg` give

- E_h = avg + a·(AdjO_h − avg) + d·(AdjD_a − avg)  (predicted efficiency of h's offence against a's defence)
- E_a = avg + a·(AdjO_a − avg) + d·(AdjD_h − avg)
- pace = the harmonic mean of the two tempos (70 if either is missing), as in the live forecast
- neutral margin = (E_h − E_a) · pace / 100 = pace/100 · [ a·(AdjO_h − AdjO_a) + d·(AdjD_a − AdjD_h) ]; total = (E_h + E_a) · pace / 100
- forecast margin = neutral margin + the day's as-of blended HCA for non-neutral games (B's, unchanged); forecast total as above.

**Fit of (a, d).** Least absolute deviation (the bar's loss) of the actual home margin minus B's HCA term on `x1 = pace/100·(AdjO_h − AdjO_a)` and `x2 = pace/100·(AdjD_a − AdjD_h)`, no intercept: minimise Σ |y − a·x1 − d·x2|, solved exactly (for fixed d, a is the |x1|-weighted median of (y − d·x2)/x1; the profile loss is convex in d, searched by golden section on d ∈ [−0.5, 3] to 1e-7). A fit whose d lies within 0.01 of either bound is flagged. Games of every site, neutral included.

**Walk-forward in time, as in P2dt:** the fit for held-out season h uses only seasons strictly earlier than h from {2012, 2013} ∪ counted seasons before h (2021 never trains), with B's stored as-of ratings of those seasons. 2012 has no earlier season and uses a = d = 1 (the unfitted additive form). The first folds are thin and reported as they are.

**σ refit in-fold** (as P2dt): the win-probability σ of the P2f forecast is the sample SD (ddof 1) of (actual − forecast margin) over the counted seasons other than h, with h's fold (a, d) applied to those seasons; other forecasters' σ and forecasts are B's. Brier uses Φ(margin/σ).

**Reference run P2f-ref (a = d = 1, no fit)**, reported with the same tables but **not judged**: it separates the effect of the additive form (dropping the cross term) from the effect of the fitted weights.

## Bar (P2f against B, 12 counted seasons pooled)

Paired differences P2f − B on the same games; SE = larger of the paired game SE and the season-block SE. P2f passes if all hold:

1. **Gain** (either): (a) pooled Δ MAE < −2 SE; or (b) Δ MAE < −2 SE on February and March games (counted seasons pooled) and Δ MAE(Nov) ≤ +1 SE.
2. **No bucket worse (revised line 2):** no month (Nov–Apr) and no games-played bucket (0, 1–3, 4–6, 7–10, 11–15, 16–20, 21+) worse than B by more than 2 paired SE of that bucket, and at most one of those buckets worse by more than 1 paired SE.
3. **Totals:** |pooled totals bias of P2f| ≤ |pooled totals bias of B| (the totals change with a and d here, so this line is live).

Pass → recommend for a ruling; no default changes in P2f (the forecast function is untouched). Tails are reported, not a bar line.

## Reported, not bars

- Per-fold a and d with the number of training games, the training MAE of B and of P2f, and σ; the all-12 in-sample fit (descriptive).
- Pooled and per-season MAE, Brier, Δ vs B ± SE, seasons better (2012, 2013, 2021 apart); games-played, month and B-predicted-margin buckets with Δ ± SE; totals bias and MAE; the old line 2 for reference.
- Tails at predicted |margin| ≥ 20, 25, 30 (own selection): favourite-side bias, n, MAE, for B, P2f and P2f-ref.
- The mean absolute difference between the additive (a = d = 1) and the multiplicative neutral margin.

## Checks

- With the ratings of B, the multiplicative `neutral_forecast` reproduces B's stored margin and total exactly (run check); B and the as-of arrays are the P2d/P2b solves (max |diff| of the day arrays against the P2e/P2b run, expected 0).
- Unit tests: a = d = 1 equals the multiplicative forecast minus the cross term `pace/100 · [(O_h−avg)(D_a−avg) − (O_a−avg)(D_h−avg)] / avg`; the fit recovers known a, d on synthetic data and is a LAD minimum; the training pool is strictly earlier.
- Start check as in P1.

## Order

1. This file, committed.
2. Per-game rating arrays task, fit, forecast builder, tests.
3. B solves and arrays; folds; tables; bar; the report.
