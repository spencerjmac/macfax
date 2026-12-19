# N1 P2e pre-registration: game weighting in the solver

Committed before any P2e result exists. Background: `prereg/N1_P2d_luck.md` and `evidence/N1/P2d_report.md` (V+d2 at r = 0.25 is the standing P2 result), `prereg/N1_P2b_recency.md` (same recency, bar line 2 revised). Harness: the 1b-3 walk-forward and the P1/P2d specs, unchanged except for the one option below. Local database, read-only; no deploy; `PipelineConfig` unchanged. Branch `audit/ncaa-p2e`.

## Question

In the solve each game's contribution to a team's rating is weighted by the team's possessions in that game (`w = poss · recency · importance · importance rescale`, `compute_adjusted_ratings.py`). A long (overtime) or fast game counts more than a short one. Would weighting every game equally, or by √possessions, forecast better?

## Runs

All runs use the 1b-3 / P1 / P2d walk-forward as before: D-I v D-I games played to a final, seasons 2012–2026, each game predicted from a solve over games dated D−1 or earlier; as-of national averages; as-of HCA blended at 1800; live recency (exponential, λ = 0.004); importance weights on; other constants as in 1b-3. Counted seasons 2014–2020 and 2022–2026 (12); 2012, 2013 and 2021 reported apart, not judged. σ per forecaster per fold as in 1b-3.

**B, baseline = V+d2.** The spec `("VL", "d2", 0.25, 3, 0.5, 6, 90, 0)` of P2d (V prior, luck-neutral free throws and threes on both sides at r = 0.25), possession-weighted (pooled MAE 8.8424). Every candidate is V+d2 with only the game weight changed.

**Candidates.** The game weight base replaces `poss` (the team's possessions in the game) in three places that use it as a weight: the game weight `w`, the per-team time-weight rescale (its sums of possessions) and the importance rescale (same). The efficiencies, the possession estimate used in them and the national averages are untouched. With the as-of national average pace `P̄` of the day (a constant in each solve):

`g = P̄ · (poss / P̄)^e` for poss > 0 (and 0 otherwise).

- **G-sqrt:** e = 0.5 (weight ∝ √possessions).
- **G-equal:** e = 0 (weight P̄ for every game with poss > 0, i.e. equal weights).
- (e = 1 is the current rule: g = poss exactly.)

Scaling by `P̄` keeps the game weights in "possessions of a typical game", so the shrinkage prior (strength k in the same units) and the convergence behaviour keep their meaning; without it the prior would become 8 to 68 times too strong. Nothing is tuned: e is fixed at the two values above.

## Bar (each candidate against B, 12 counted seasons pooled)

Paired differences candidate − B on the same games; SE = larger of the paired game SE and the season-block SE (seasons as clusters). A candidate passes if all hold:

1. **Gain** (either): (a) pooled Δ MAE < −2 SE; or (b) Δ MAE < −2 SE on February and March games (counted seasons pooled) and Δ MAE(Nov) ≤ +1 SE.
2. **No bucket worse (revised line 2):** no month (Nov–Apr) and no games-played bucket (0, 1–3, 4–6, 7–10, 11–15, 16–20, 21+) worse than B by more than 2 paired SE of that bucket, and at most one of those buckets worse by more than 1 paired SE.
3. **Totals:** |pooled totals bias of the candidate| ≤ |pooled totals bias of B|.

No correction for two candidates and no choice between them by result; if both pass, both are reported and the ruling picks. Pass → recommend for a ruling; no config or code default changes in P2e (the option is off unless asked). Tails are reported, not a bar line.

## Reported, not bars

- Pooled and per-season MAE, Brier, Δ vs B ± SE, seasons better (2012, 2013, 2021 apart); games-played, month and B-predicted-margin buckets with Δ ± SE; totals bias and MAE.
- Tails at predicted |margin| ≥ 20, 25, 30 (own selection, and on B's games): favourite-side bias `mean(sign(m)·(m − actual))`, n, MAE, for B and each candidate.
- Size of the change: the weights' coefficient of variation by candidate on a sample season (2026 last day), the correlation of the all-teams AdjEM with B's, mean |ΔAdjEM|.

## Checks

- Unit tests: e = 1 reproduces the live solve exactly; with every game having the same possessions all e give the same ratings (the weights are constant, the prior is unchanged by the P̄ scaling); the weight base is 0 where poss ≤ 0.
- Start check as in P1; B against the P2b run (max |diff| of the day arrays, expected 0).

## Order

1. This file, committed.
2. Option, tests.
3. B and the two candidate solves; tables; bar per candidate; the report.
