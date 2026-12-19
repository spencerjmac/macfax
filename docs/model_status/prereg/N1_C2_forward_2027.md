# N1 C2 forward test on 2026-27: pre-registration

Committed before any 2026-27 result for the candidate exists. Background: `prereg/N1_P2dt_tails.md`, `evidence/N1/P2dt_report.md` (C2 recorded FAIL on bar line 2 by ruling, not shipped; V+d2 at r = 0.25 is the standing P2 result). This is a forward test of the C2 calibration on games not used for any fit or choice.

## What is frozen

C2, the two-slope forecast calibration `m′ = sign(m) · [ b1 · min(|m|, 15) + b2 · max(|m| − 15, 0) ]`, applied to the forecast home margin `m` of V+d2 (spec `("VL", "d2", 0.25, 3, 0.5, 6, 90, 0)`: V prior, luck-neutral free throws and threes on both sides at r = 0.25). Ratings, HCA and totals are not changed.

Fit: least absolute deviation (`backtesting.p2dt.calib.fit_c2`, code at 9fc336a) on V+d2's stored walk-forward margins of the seasons 2012, 2013, 2014–2020 and 2022–2026 (2021 never trains, as in P2dt), **seasons ≤ 2026 only**: 77,644 games. Values, frozen now:

| Constant | Value |
|---|---|
| b1 (|m| ≤ 15) | 0.9964077178823045 |
| b2 (above 15) | 1.201580365710881 |
| σ of the calibrated margin (win probabilities): SD of actual − m′ over the 12 counted seasons | 11.220048749535108 |
| σ of V+d2 (baseline win probabilities), same rule | 11.23459135970365 |
| k_FT, k_3 for 2027 (empirical Bayes on 2026 final team totals, as in P2d) | 236.85786261704848, 892.316516269399 |

For reference only, not tested: C1 b = 1.0239601278247008. Reproduce: `N1_C2_forward_2027_freeze.py` (output `N1_C2_forward_2027_freeze_output.txt`). These numbers are not refit before or after the test; if the code that produces V+d2's margins changes before the test, the test is run on the code at 9fc336a.

## Test

Season 2026-27 (database season 2027), D-I v D-I games played to a final, dated on or before Selection Sunday 2027 (the announcement day of the men's field, **2027-03-14**, confirmed on NCAA.com 2026-12-19; conference tournament games on that day are in, NCAA tournament and postseason games are out). Run after Selection Sunday, once, on the walk-forward harness exactly as in P2dt: each game predicted from a solve over games dated D−1 or earlier, V prior live for 2027, the 2027 as-of national averages and HCA blending as in 1b-3, luck-neutral rescoring with the k above. The comparison is C2 (frozen b1, b2, σ) against V+d2 (σ above) on the same games. Plain V (live constants) is run too, as the reference for the tail line.

## Bar (C2 vs V+d2, the 2027 games)

Same lines as the P2 bar, with line 2 as revised, plus the tail line. Paired differences C2 − V+d2 on the same games. With one season there is no season-block SE: **SE = the paired game SE**.

1. **Gain** (either): (a) pooled Δ MAE < −2 SE; or (b) Δ MAE < −2 SE on the February and March games and Δ MAE(Nov) ≤ +1 SE.
2. **No bucket worse (revised):** no month (Nov, Dec, Jan, Feb, Mar; April does not occur before Selection Sunday) and no games-played bucket (0, 1–3, 4–6, 7–10, 11–15, 16–20, 21+) worse than V+d2 by more than 2 paired SE, **and** at most one of those buckets worse by more than 1 paired SE.
3. **Totals:** |pooled totals bias of C2| ≤ |pooled totals bias of V+d2| (unchanged by construction).
4. **Tail:** favourite-side bias `mean(sign(m′)·(m′ − actual))` over the games with C2's own predicted |m′| ≥ 25 is no worse than plain V's at the same threshold on the same 2027 games (V's value is computed in the run, not taken from the history). The number of games is reported; with fewer than 50 such games for either run the line is reported as not decidable and the result is decided on lines 1–3.

**Pass** (lines 1–4) → C2 goes to a ruling for adoption (post-processing of the margin and σ in the forecast function; no rating change). **Fail** → C2 stays unshipped. A decision on adoption is Spencer's either way.

## Reported, not bars

Δ MAE, Brier and totals for C2 and V+d2 against plain V; per-month and games-played tables with Δ ± SE; predicted-margin buckets (V+d2's |margin| 0–5, 5–10, 10–15, 15–20, 20–25, ≥25) with Δ ± SE; tails at ≥ 20, 25, 30 for V, V+d2 and C2 (n, MAE, favourite-side bias); the number of games and the date range.

## Standing change to the bar

From the ruling of 2026-12-19, every later bar line 2 reads: no month or games-played bucket worse than the baseline by more than 2 paired SE, and at most one worse by more than 1 SE. (The P2d, P2dt and earlier results stand as recorded under the old line 2.)

## Addendum 1 (2026-12-19): a second comparison on top of P2f

Committed before any 2026-27 result for either comparison has been looked at. By ruling of 2026-12-19, P2f (the additive forecast-side efficiency weights, `prereg/N1_P2f_effweights.md`, `evidence/N1/P2f_report.md`) is accepted with **a = 1.058, d = 1.035** (the LAD fit on all 12 counted seasons, 1.0583293572466592 and 1.0353056822377396, as ruled). **The original comparison above (C2 on V+d2 against V+d2, constants frozen above) stays unchanged** and is run as written.

**Second comparison:** C2 refit on V+d2+P2f against V+d2+P2f. V+d2+P2f = the margins of V+d2 with the neutral forecast replaced by the additive form at a = 1.058, d = 1.035 (`backtesting.p2f.run.forecast`) plus V+d2's blended as-of HCA, unchanged. C2 is the same two-slope form (hinge 15), fitted by the same LAD (`backtesting.p2dt.calib.fit_c2`) on the V+d2+P2f margins of the same seasons (2012, 2013, 2014–2020, 2022–2026; seasons ≤ 2026 only; 77,644 games). Values, frozen now:

| Constant | Value |
|---|---|
| b1 (|m| ≤ 15) | 0.9572707496108223 |
| b2 (above 15) | 1.1405229452418173 |
| σ of the calibrated margin: SD of actual − m′ over the 12 counted seasons | 11.21750417853429 |
| σ of V+d2+P2f (baseline win probabilities), same rule | 11.22196038753653 |
| k_FT, k_3 for 2027 | unchanged: 236.85786261704848, 892.316516269399 |

Reproduce: `N1_C2_forward_2027_addendum_freeze.py` (output `N1_C2_forward_2027_addendum_freeze_output.txt`), on main at eb01863 with the P2f run cache. Not refit before or after the test.

The test games, the run, and bar lines 1–4 are those of the original comparison, with V+d2+P2f in place of V+d2 as the baseline and C2 (these constants) as the candidate; line 3 is unchanged by construction (C2 changes only the margin), and line 4's reference is plain V as before. Both comparisons are reported side by side; each passes or fails on its own bar. Adoption remains Spencer's ruling.
