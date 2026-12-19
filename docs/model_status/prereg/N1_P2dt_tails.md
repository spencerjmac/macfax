# N1 P2dt pre-registration: forecast-side calibration of the predicted margin (the tails)

Committed before any P2dt result exists. Background: `prereg/N1_P2d_luck.md` and `evidence/N1/P2d_report.md` (luck-neutral FT/3P: d2 at r = 0.25 is the P2d result, passes the bar, but compresses the ratings so blowouts are under-predicted more: favourite-side bias at predicted |margin| ≥ 25 is −2.94 against V's −1.83). Harness: the 1b-3 walk-forward and the P1/P2d specs, unchanged. Local database, read-only; no deploy; `PipelineConfig` unchanged. Branch `audit/ncaa-p2dt`.

## Question

Can a calibration applied only to the forecast (ratings unchanged) take back the tail loss of V+d2 without losing its gain?

## Runs

**B, baseline = V+d2 at r = 0.25.** The spec `("VL", "d2", 0.25, 3, 0.5, 6, 90, 0)` of P2d in every season (the ruling's r, not the per-fold picks): the P1 V prior, luck-neutral free throws and threes on both sides, live constants, hard-coded site factors. Everything in 1b-3 is as before (D-I v D-I games played to a final, each game predicted from a solve over games dated D−1 or earlier, as-of HCA blended at 1800, counted seasons 2014–2020 and 2022–2026, 2012, 2013 and 2021 reported apart). **V** (the plain live spec) is run too, as the reference for the tail line only. Nothing about B's solves changes.

**Candidates (the forecast margin m of B, home margin including the as-of HCA for non-neutral games, is replaced by m′; ratings, HCA, totals and `m0` are unchanged):**

- **C1, one slope:** m′ = b · m.
- **C2, two slopes, continuous:** m′ = sign(m) · [ b1 · min(|m|, 15) + b2 · max(|m| − 15, 0) ]. That is b1 for |m| ≤ 15 and b2 for the part above, joined at 15 so the forecast has no jump. (Reading "b1 for |m| ≤ 15 and b2 above" literally as two slopes with a jump at 15 would reorder games across the threshold; the continuous form is registered.) The hinge at 15 is fixed, not tuned.

**Fit.** Least absolute deviation, the bar's loss, closed form with no grid: C1 minimises Σ |a − b·m| over the training games (a = actual home margin), i.e. b is the |m|-weighted median of a/m (games with m = 0 carry no weight); C2 minimises Σ |sign(m)·a − (b1·u + b2·v)| with u = min(|m|, 15), v = max(|m| − 15, 0), as a linear program (HiGHS). Games of every site (neutral included) are used.

**Walk-forward in time, no later data.** The fit for held-out season h uses only seasons strictly earlier than h from {2012, 2013} ∪ counted seasons before h (2021 is not used for training, as for σ in 1b-3), with B's own margins (the stored forecasts of those seasons, which are themselves from as-of solves). So the picks are 2012: none (b = 1, identical to B), 2013: 2012 only, 2014: 2012–13, and so on up to 2026 on all earlier seasons; 2021 is fitted on the seasons before it. The first folds are thin and are reported as they are. (This reads "nested LOSO on earlier seasons only" as an expanding-window fit; a leave-one-season-out pick that used later seasons for training would not be earlier-only.)

**σ refit in-fold.** The win-probability σ of the calibrated forecast is the sample SD (ddof 1) of (actual − m′) over the counted seasons other than h, with h's fold b applied to those seasons' B margins, exactly the 1b-3 σ rule for the model, with the model's margin replaced. The other forecasters' σ (last season, home, flat) and their forecasts are B's. Brier uses p = Φ(m′/σ).

## Bar (each candidate against B, 12 counted seasons pooled)

Same bar as P2a0 / P2a / P2d. Paired differences C − B on the same games; SE = larger of the paired game SE and the season-block SE (seasons as clusters). A candidate passes if all hold:

1. **Gain** (either): (a) pooled Δ MAE < −2 SE; or (b) Δ MAE < −2 SE on February and March games (counted seasons, pooled) and Δ MAE(Nov) ≤ +1 SE.
2. **No bucket worse.** No month (Nov–Apr) and no games-played bucket (0, 1–3, 4–6, 7–10, 11–15, 16–20, 21+) with Δ MAE > +1 SE of that bucket.
3. **Totals.** |pooled totals bias| no larger than B's. The totals are unchanged by a forecast-side margin calibration, so this line is met by construction (equal); reported anyway.
4. **Tail.** The favourite-side bias `mean(sign(m′)·(m′ − actual))` over the counted-season games where the candidate's own predicted |m′| ≥ 25 is no worse than V's at the same threshold, V's value from the plain V run in the same command (−1.826 at 3 decimals; −1.83 as quoted), i.e. bias(C) ≥ bias(V).

**Pass → recommend for a ruling.** No default changes in P2dt. If neither candidate passes, B stays as the P2d result with its tail cost.

## Reported, not bars

- Pooled, per-season (apart seasons separate), month, games-played and predicted-margin buckets (B's |margin| 0–5, 5–10, 10–15, 15–20, 20–25, ≥25), each with Δ MAE vs B ± SE; Brier and Δ; MAE vs V as well as vs B.
- Tails at predicted |margin| ≥ 20, 25, 30 for V, B, C1, C2: n, MAE, favourite-side bias, own selection and V's-games selection.
- Per-fold b (C1) and b1, b2 (C2), with the number of training games and the training MAE of B and of the calibrated forecast; and, descriptively, the same fit on all 12 counted seasons (in-sample, not a result).
- Fit sanity: for training data the fitted LAD loss equals or is below the loss at b = 1 (checked in the run).

## Checks

- Unit tests: weighted median recovers a known slope; the C2 LP equals the weighted median when b1 = b2 is forced by data with a single slope; b = 1 reproduces B's margin, σ and Brier exactly.
- Start check as in P1; B and V against the P2d run (max |diff| of the day arrays, expected 0).

## Order

1. This file, committed.
2. Calibration code, tests.
3. B, V solves (recompute or reuse); folds; tables; bar per candidate; the report.

## Amendment 1 (before any result)

The C2 fit as a linear program was too slow on 50,000+ games (minutes per fold). The registered objective is unchanged (least absolute deviation of sign(m)·a on b1·u + b2·v); it is now solved exactly by minimising over b1 in closed form (a u-weighted median) inside a golden-section search over b2 (the profile loss is convex in b2), to 1e-7 in b2. The linear program stays in the code as `fit_c2_lp`, the test oracle: on three synthetic sets the search's loss is no larger than the LP's and the parameters agree. No result existed when this was changed.
