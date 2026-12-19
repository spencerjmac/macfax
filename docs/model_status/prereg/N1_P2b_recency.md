# N1 P2b pre-registration: recency weighting of the games in the solve

Committed before any P2b result exists. Background: `prereg/N1_P2d_luck.md`, `evidence/N1/P2d_report.md` (V+d2 at r = 0.25 is the standing P2 result), `prereg/N1_P2dt_tails.md` and `prereg/N1_C2_forward_2027.md` (standing change to bar line 2). Harness: the 1b-3 walk-forward and the P1/P2d specs, unchanged except for the one option below. Local database, read-only; no deploy; `PipelineConfig` unchanged. Branch `audit/ncaa-p2b`.

## Question

The solve weights each game by its age: `w = exp(−λ · a)` with λ = 0.004 per day (live; hard-coded, never tuned on these data after V), `a` = days from the game to the latest game dated on or before the cutoff, then rescales each team's weights to keep its total possession weight (clip 0.80 to 1.25). Does a different weighting of the games' ages improve the forecast: a re-tuned exponential, a piecewise rule (full weight for D days, linear to a floor F at 2D, floor beyond), or no recency at all?

## Runs

All runs use the 1b-3 / P1 / P2d walk-forward as before: D-I v D-I games played to a final, seasons 2012–2026, each game predicted from a solve over games dated D−1 or earlier; as-of national averages; as-of HCA blended at 1800; importance weights on; shrinkage and other constants as in 1b-3. Counted seasons 2014–2020 and 2022–2026 (12); 2012, 2013 and 2021 reported apart, not judged. σ per forecaster per fold as in 1b-3.

**B, baseline = V+d2.** The spec `("VL", "d2", 0.25, 3, 0.5, 6, 90, 0)` of P2d (V prior, luck-neutral free throws and threes on both sides at r = 0.25) with the live recency (exponential, λ = 0.004) in every season. Pooled MAE 8.8424 (P2dt). Every candidate below is V+d2 with only the recency weighting changed.

**Candidates** (weights by age a in days, `a = max(0, latest game date ≤ cutoff − game date)`; the per-team possession rescale and its clip are as in the live solve in every candidate):

- **R-exp, exponential re-tuned:** `w = exp(−λ a)`. λ ∈ {0.001, 0.002, 0.003, 0.004, 0.006, 0.008, 0.012}, nested LOSO.
- **R-pw, piecewise:** `w = 1` for `a ≤ D`; `w = 1 − (1 − F)(a − D)/D` for `D < a < 2D`; `w = F` for `a ≥ 2D`. D ∈ {20, 30, 40, 60, 80, 120} days, F ∈ {0, 0.2, 0.4, 0.6, 0.8, 1.0} (36 points; F = 1 is no recency), nested LOSO. Only the shape is borrowed; no external data is used.
- **R-none, no recency:** `w = 1` for every game (λ = 0, no rescale). No constant to tune.

**Tuning (R-exp and R-pw).** For each counted season h, the grid point with the lowest pooled margin MAE (each run's own as-of HCA, as P1) over the other 11 counted seasons; ties go to the earlier grid point (λ ascending; D ascending, then F ascending). 2012, 2013 and 2021 use the pick on all 12. Held-out: each counted season is judged under its own fold's pick. **Grid edge:** if any fold picks an end value (λ 0.001 or 0.012; D 20 or 120), the grid is widened once at that end (λ 0.0005 / 0.016; D 10 / 160) and the whole nested tuning is redone; a fold still at an end after that is reported as edge-limited (F's ends 0 and 1 are natural limits and are not edges). Edge-limited results are flagged in the report for the ruling and are not by themselves a bar failure.

## Bar (each candidate, held-out, against B, 12 counted seasons pooled)

Paired differences candidate − B on the same games; SE = larger of the paired game SE and the season-block SE (seasons as clusters). A candidate passes if all hold:

1. **Gain** (either): (a) pooled Δ MAE < −2 SE; or (b) Δ MAE < −2 SE on February and March games (pooled over the counted seasons) and Δ MAE(Nov) ≤ +1 SE.
2. **No bucket worse (revised line 2):** no month (Nov–Apr) and no games-played bucket (0, 1–3, 4–6, 7–10, 11–15, 16–20, 21+) worse than B by more than 2 paired SE of that bucket, and at most one of those buckets worse by more than 1 paired SE.
3. **Totals:** |pooled totals bias of the candidate| ≤ |pooled totals bias of B|.

No correction for three candidates and no choice among them by result; if several pass, all are reported and the ruling picks. Pass → recommend for a ruling; no config or code default changes in P2b (the option is off unless asked). Tails are reported, not a bar line.

## Reported, not bars

- Pooled and per-season MAE, Brier, Δ vs B ± SE, seasons better (2012, 2013, 2021 apart); games-played, month and B-predicted-margin buckets with Δ ± SE; totals bias and MAE; the old line 2 (any bucket worse than 1 SE) for reference.
- Tails at predicted |margin| ≥ 20, 25, 30: favourite-side bias `mean(sign(m)·(m − actual))`, n, MAE, own selection, for B and each candidate.
- Per-fold picks (λ; D, F) with the training MAE; the training MAE of every grid point on all 12 counted seasons; grid-edge widening rounds.
- The weights themselves: for each pick of the all-12 fold, the weight at ages 0, 20, 40, 60, 80, 120, 200 days against the live λ = 0.004.

## Checks

- Unit tests: with `recency = None` the solve equals the live path; the piecewise weight is 1, linear, F at the stated ages; F = 1 equals λ = 0 (no recency); a piecewise D large enough that all ages ≤ D gives w = 1 everywhere.
- Start check as in P1 (numpy vs `compute_adjusted_ratings --as-of`); B against the P2d/P2dt run (max |diff| of the day arrays, expected 0).

## Order

1. This file, committed.
2. Option, tests.
3. B, R-none solves; the grids (SAE for tuning, full arrays for the picks); tables; bar per candidate; the report.
