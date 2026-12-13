# Model status report

One place that says how accurate each MacFax rating and model is: what it is tested against, when, with what result, what is broken, and what is next. Source plan: `~/macfax-notes/model-validation-plan.md` (registry v0, card template, validation standard, recompute protocol).

**State:** MS-1 skeleton. Written 2026-12-12 from `main` at `59bd738` and the local DB; read-only. Statuses are the registry v0 values, unchanged; MS-2 sets final statuses. Cards mark anything not confirmed as "unverified". The local DB is **not prod**: it holds an NBA re-centre (`aa10c6f`) that prod does not, empty forecast-log tables, kill shots for 2026 only, and an older NCAA MPR recompute than prod's 2026-12-03 one.

Findings that differ from the plan, and the models the registry misses: [MS-1_findings.md](MS-1_findings.md).

## Status scale (plan)

Validated · Partial · In-sample · Untested · Defect live · Correctness (descriptive; judged by closure and known answers). The registry also uses "Failed (not published)" (C2) and "Not built" (C5), which are not on this scale.

## Index

| ID | Model | Status (registry v0) | Last tested | Headline result | Baseline beaten | Next action |
|---|---|---|---|---|---|---|
| [N1](N1.md) | Team ratings (AdjO / AdjD / AdjEM, tempo; preseason projection fading over 30 games) | Untested (predictive) | 2026-12-12 replay (one season) | Replay 2026: margin MAE 9.460, Brier 0.1890; not a validation | k=0 only | Fix as-of look-ahead, then walk-forward backtest vs baselines |
| [N2](N2.md) | Matchup forecast (`forecast_game`: margin, total, win prob) | Untested | not tested | No result in local DB (forecast log tables empty) | none | Same walk-forward as N1: margin MAE, Brier, calibration, totals bias |
| [N3](N3.md) | Preseason projection / Outlook (`TeamSeasonProjection`) | Untested (unverified) | 2026-04-20 report (stale?) | Talent-only MAE 7.4-7.7 vs prior-year 5.63; blend 5.59 | no (talent-only loses to last year's rating) | MS-2: decide whether the April 2026 report counts as the test or is stale; rerun on current MPR. Registry v0 said: MS-1 looks for any backtest (done). |
| [N4](N4.md) | MPR / O-MPR / D-MPR (NCAA player rating) | Partial | 2026-09-21 (docs 14/15) | 2025→26: RMSE 12.68 vs EvanMiya 12.55, AdjEM 13.52 | box MPR, AdjEM, home-only; not EvanMiya | Forward test (2025-26 → 2026-27 stints); EvanMiya dependency decision (D5). Docs 14/15 should be rerun on the current MPR with a season floor of 2025 (doc 15's own recommendation). |
| [N5](N5.md) | Wins Added + market value (NCAA) | Partial | 2026-12-03 re-derivation | LOYO closure slopes 0.945 / 1.041 | none | Closure check each new season |
| [N6](N6.md) | Résumé metrics (WAB, SOR, SOS, game value, quadrants) | Correctness | unverified | Recompute = stored: unverified | — | Closure after any recompute |
| [N7](N7.md) | Power 30 | Validated | 2026-11-29 at f678d9a (v1; v2 untested vs committee) | Held-out top-40 ρ 0.903, seed-line MAE 0.829, at-large 92% | AdjEM 7/7, WAB 7/7, NET 5/7 (MAE), 7/7 (ρ) | Look-ahead check; run v2 against the committee with the same pass bar; re-derive bubble after Selection Sunday 2027 |
| [N8](N8.md) | Crystal Ball (15 checks) | In-sample | 2026-12-12 rerun | 19/19 non-exempt champions at 15/15; 57 at 15/15: 19 titles, 32 Final Fours | none | Leave-one-champion-out; title rate vs a simple rule such as top-4 AdjEM |
| [N9](N9.md) | Trapezoid + NCAA Landscape lines | In-sample | 2026-11-27 audit | Champions inside 19/21; Final Four inside 45/84 | none | LOYO + no-tempo comparison |
| [N10](N10.md) | Team-profile metrics (Luck, Kill Shot Margin, FFI, Game Score, Form, Consistency, Opponent/Pace split) | Correctness | unverified | Luck r(AdjEM) +0.04; Form/Consistency/splits dropped | — | Confirm current state on prod; reliability gate (2.3) already ran. Update registry rows accordingly (MS-2). |
| [N11](N11.md) | In-game win probability (game page) | Untested (unverified) | never | None | none | Registry said "MS-1": answered here (untested, no calibration check on record). Next: calibrate the reconstructed curve against final outcomes before any claim. |
| [N12](N12.md) | Cinderella Index | Untested (unverified) | never | None | none | Registry said "MS-1": answered here (untested, no backtest). Next: define success (e.g. seed-adjusted deep runs) before any test. |
| [B1](B1.md) | Team ratings (`ratings_engine.py`) | Defect live (margins validated) | 2026-11-28 walk-forward | Margin MAE 9.972, log loss 0.6105 (23,142 games) | none on record | A2 → A3; add baselines to the walk-forward |
| [B2](B2.md) | Matchup forecast (NBA) | Defect live | 2026-11-28 walk-forward | Total bias +4.59 (−1.63 after Option A) | none | Ships with A3 |
| [B3](B3.md) | MPR (NBA native, no LEBRON) | Validated | 2026-11-15 prereg; results unverified here | Gain 33.04 vs 28.19 (nested), 33.64 vs 28.52 (holdout) | LEBRON production, old native, x1 | DARKO/EPM benchmark if obtainable |
| [B4](B4.md) | Wins Added (NBA) | Partial (unverified) | no test; divisor recalibrated 2026-11-26 | Derivation output: scale table only | — | MS-2: locate or rerun the divisor derivation; closure check by season |
| [B5](B5.md) | Team outlook / win projection (age curve, SLOPE, WINS_PER_EM) | Partial | 2026-11-19 gate | Pooled wins MAE 6.91 vs legacy 6.92 (PASS, 4 pairs) | legacy, native-old; no Vegas | Rerun `backtest_outlook_pipeline` in A2 |
| [B6](B6.md) | Crystal Ball (NBA) | Defect live (unverified) | 2026-06-17 (derivation) | Champions 9.50/10 vs field 4.04/10 (in-sample) | none | MS-2: reconcile 6 vs 10 criteria; then fix the seed data on prod if blank |
| [B7](B7.md) | Landscape lines (NBA, top 7 / 10 / 15) | Validated | 2026-11-27 calibration | 22/22 champions top 7; 81/88 finalists top 10; 302/330 top 15 | gap-based lines (drift) | Yearly re-check |
| [B8](B8.md) | Luck chart (NBA) | Defect live | 2026-11-28 measurement | League mean luck −13.59…+6.66 → −0.39…+0.16 after centring | — | Ships with A3 |
| [B9](B9.md) | Injury engine (NBA) | Untested (unverified) | never | None | none | Registry said "MS-1": answered here (untested, no backtest exists). Next: a leave-out test of injury-adjusted vs unadjusted game margins. |
| [C1](C1.md) | Power Rating L1 v0 (margins) - CFB | Validated | 2026-12-08 | MAE 12.87 vs Elo 13.01 (−0.142 ± 0.054), 9/11 seasons | CFBD Elo; closing line 12.50 ahead | Log the 2026-27 CFP as a dry run |
| [C2](C2.md) | Win probability v0 - CFB | Failed (not published) | 2026-12-08 | Calibration within 3.5 pts; Brier beats Elo 7/11 (bar 8) | fails | Waits for the 2027 build |
| [C3](C3.md) | CFP bracket picks v0 | Untested | never | None | none | Grade against the 2026-27 results |
| [C4](C4.md) | JARVIS committee model - CFB | Untested | never | Not in code | — | Phase 5 rebuild: fit to committee top 25, 2014-2025 |
| [C5](C5.md) | EP, WP, L2-L4 - CFB | Not built | — | Not built | — | 2027 build |

## How a card is kept current

After any test or recompute: update the card's version, date and results in the same commit as the code or constants change (recompute protocol, step 6). Commit dates are the audit trail.
