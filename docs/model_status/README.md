# Model status report

One place that says how accurate each MacFax rating and model is: what it is tested against, when, with what result, what is broken, and what is next. Source plan: `~/macfax-notes/model-validation-plan.md` (registry v1, card template, validation standard, evidence rule R1, recompute protocol).

**State:** MS-2c. Written 2026-12-12 from `main` at `59bd738` and the local DB; read-only. Statuses are registry v1 values with Spencer's MS-2c rulings applied (N7, B7, B5 and C6 are Partial). Anything not confirmed is marked "unverified"; anything without a file in `evidence/` is marked "unsourced". The local DB is **not prod**: it holds an NBA re-centre (`aa10c6f`) that prod does not, empty forecast-log tables, kill shots for 2026 only, and an older NCAA MPR recompute than prod's 2026-12-03 one.

- Findings that differ from the plan, and the models the registry misses: [MS-1_findings.md](MS-1_findings.md)
- What MS-2b changed and where v1 disagreed with the evidence: [MS-2b_changes.md](MS-2b_changes.md); the rulings that followed: [MS-2c_changes.md](MS-2c_changes.md)
- Prod read-only checks, prepared and not run: [PROD_CHECKS.md](PROD_CHECKS.md)
- Grades, one row per metric (how accuracy is measured, our result, the comparison, the grade): [SCORECARD.md](SCORECARD.md)
- Evidence copies, one folder per card with a `sources.md` (original path, date): [evidence/](evidence/)

## Status scale

| Status | Meaning (plan, 2026-12) |
|---|---|
| **Validated** | Out-of-sample test, pass bar set before the run, beats at least one baseline, reproducible from committed evidence |
| **Partial** | Out-of-sample evidence for part of the model, or only against a proxy target |
| **In-sample** | Fit and judged on the same data |
| **Untested** | No accuracy test on record (or only unsourced claims) |
| **Failed** | Tested against a bar set beforehand, missed it; not published |
| **Defect live** | A known error is visible on the site or in posts right now. Overrides the others |
| **Correctness** | Descriptive metric. Judged by closure and known-answer checks, not accuracy |

## Validation standard (leakage rules, every test)

From the plan's validation standard (`~/macfax-notes/model-validation-plan.md`), rule 9 added by MS-2c.

1. As-of reruns at each cutoff. Never stored snapshots unless they're proven frozen.
2. League averages, HCA and σ from games before the cutoff only.
3. Priors (preseason projections, aging curves, box models) fit on earlier seasons only.
4. Constants tuned inside folds (nested leave-one-season-out); publish the as-run numbers.
5. Season-appropriate inputs: membership, rosters and eligibility as of the cutoff.
6. Pass bar committed to the repo before the run (as `docs/bpr_audit/06_holdout_preregistration.md` did).
7. Report per season and pooled, with SE.
8. A pass on the edge of a grid is not a pass.
9. **Quote held-out numbers only.** An in-sample figure (a grid row, a tuning-fold score, a full-sample fit) may be shown but is labelled in-sample and is never the headline or the basis of a status. Example: Power 30 v2's 60.7% is the in-sample w = 0.5 row; the held-out figure is 60.4%.

## Not graded

- Content heuristics and data features: Games to Watch watchability, conference records and flags, Week in Review (on hold).
- Folded into a card: forecast-log infrastructure (N2), HCA and σ (N1/N2), NBA Projection Value (B5), Power 30 stability QA (N7), legacy LEBRON path (B3).
- C5 was dropped from the registry in MS-1 (EP, WP, L2-L4: not built). Restored in CR-4a-2 (2026-12-18) as the CFB EP card; L2-L4 remain unbuilt (WP is C2).

## Index

| ID | Model | Status (registry v1) | Last tested | Headline result | Baseline beaten | Next action |
|---|---|---|---|---|---|---|
| [N1](N1.md) | Team ratings (AdjO / AdjD / AdjEM, tempo; prior: projection fading over 30 games through 2026, last three seasons (V, model 2.0) from 2027) | Untested | 2026-12-12 replay (one season, in-sample); KenPom level agreement; as-of walk-forward 2026-12-13; V held-out walk-forward 2026-12-16 | In-sample replay 2026: margin MAE 9.460, Brier 0.1890; KenPom Spearman 0.995 (level agreement only); 2012-13 as-of closure misses; P1 held-out: V MAE 8.869 vs 9.266 for the 1.0 prior (12/12 seasons); V live for 2027 on prod since 2026-12-18 | k=0; last season's rating; Torvik (private benchmark); no Elo or closing line | Score the 2.0 forecast log against the 1.0 record once enough games finish; Spencer's grade ruling after P1; 2012-13 closure misses stay outside the bar. |
| [N2](N2.md) | Matchup forecast (`forecast_game`: margin, total, win prob) | Untested | not tested | No result in local DB (forecast log tables empty) | none | Run the prod forecast-log check (PROD_CHECKS.md, needs Spencer's go); then audit step 1. |
| [N3](N3.md) | Preseason projection / Outlook (`TeamSeasonProjection`) | Partial | 2026-04-20 report (stale?) | Talent-only MAE 7.4-7.7 vs prior-year 5.63; blend 5.59 | no (talent-only loses to last year's rating) | Audit step 1. |
| [N4](N4.md) | MPR / O-MPR / D-MPR (NCAA player rating) | Partial | 2026-09-21 (docs 14/15) | 2025→26: RMSE 12.68 vs EvanMiya 12.55, AdjEM 13.52 | box MPR, AdjEM, home-only; not EvanMiya | Rerun the EvanMiya head-to-head on the current model (season floor 2025); D5 (EvanMiya dependency). |
| [N5](N5.md) | Wins Added + market value (NCAA) | Partial | 2026-11-26 gate (ALL PASS); 2026-12-03 gate (G3 missed by 0.005) | Closure slopes 0.960 / 0.930 (1.0/1.0); LOYO 0.945 / 1.041 | none | Closure check each new season; fix the methodology doc's stale slopes. |
| [N6](N6.md) | Résumé metrics (WAB, SOR, SOS, game value, quadrants) | Correctness | unverified | Recompute = stored: unverified | — | Closure after any recompute. |
| [N7](N7.md) | Power 30 | Partial | 2026-11-29 (v1 vs committee); v2 vs AP 2026-12-08 | v2 held out: 60.4% vs AP 58.4% (9/14 seasons), ρ 0.746 vs 0.772; v1 vs committee: ρ 0.903, seed-line MAE 0.829 | v1: AdjEM 7/7, WAB 7/7, NET 5/7 MAE, 7/7 ρ (bar file post-dates the run); v2: AP in games only, no pass bar | Rerun on the fixed as-of harness (audit step 1); commit a v2 pass bar before the next run; quote held-out numbers only. |
| [N8](N8.md) | Crystal Ball (15 checks) | In-sample | 2026-12-12 rerun | 19/19 non-exempt champions at 15/15; 57 at 15/15: 19 titles, 32 Final Fours | none | Leave-one-champion-out. |
| [N9](N9.md) | Trapezoid + NCAA Landscape lines | In-sample | 2026-11-27 audit | Champions inside 19/21; Final Four inside 45/84 | none | LOYO + no-tempo comparison. |
| [N10](N10.md) | Team-profile metrics (Luck, Kill Shot Margin, FFI, Game Score, Form, Consistency, Opponent/Pace split) | Correctness | 2026-12-08 (Game Score check) | Game Score closure 0 of 365 over 0.01; Luck r(AdjEM) +0.04 | — | Prod kill-shot check (PROD_CHECKS.md, needs go). |
| [N11](N11.md) | In-game win probability (game page) | Untested | never | None | none | Later. |
| [N12](N12.md) | Cinderella Index | Untested | never | None | none | Later. |
| [N13](N13.md) | NCAA player projections (season projections, minutes allocator, roster fit) | Untested | never (component regressions only) | Returners r 0.585 (doc 13) | none | Test with N3. |
| [N14](N14.md) | Four Factor Index + adjusted four factors (team, player) + the four-factor regression | Correctness | unverified | None | — | Closure check (recompute equals stored; factor identities). |
| [N15](N15.md) | NCAA bracket simulation (`bracket_engine`: p Sweet 16 and later rounds) | Untested | never | None | none | Before the March bracket posts: backtest on 2005-2026 brackets vs seed baselines. |
| [B1](B1.md) | Team ratings (`ratings_engine.py`) | Defect live (prod) | 2026-11-28 walk-forward | Margin MAE 9.972, log loss 0.6105 (23,142 games) | none on record | A2 → A3; commit the walk-forward script as a command. |
| [B2](B2.md) | Matchup forecast (NBA) | Defect live | 2026-11-28 walk-forward | Total bias +4.59 (−1.63 after Option A) | none | Ships with A3. |
| [B3](B3.md) | MPR (NBA native, no LEBRON) | Validated | 2026-11-15 prereg; results unverified here | Gain 33.04 vs 28.19 (nested), 33.64 vs 28.52 (holdout) | LEBRON production, old native, x1 | Retire the legacy path later; DARKO/EPM benchmark if obtainable. |
| [B4](B4.md) | Wins Added (NBA) | Partial | 2026-11-26 gate (divisor 27.97) | LOSO divisor 27.71-28.17, all within ±10%; closure, not accuracy | — | Closure check by season; no accuracy claim without a forward test. |
| [B5](B5.md) | Team outlook / win projection (age curve, SLOPE, WINS_PER_EM) | Partial | 2026-11-19 gate | Pooled wins MAE 6.91 vs legacy 6.92 (tie, 4 pairs); 6.67→6.53 is one pair, persistence | none (no last-season-wins baseline) | Add a last-season-wins baseline (and Vegas win totals if permitted); rerun `backtest_outlook_pipeline` in A2. |
| [B6](B6.md) | Crystal Ball (NBA) | In-sample | 2026-06-17 (derivation) | Champions 9.50/10 vs field 4.04/10 (in-sample) | none | Spencer checks the prod page; then out-of-sample test. |
| [B7](B7.md) | Landscape lines (NBA, top 7 / 10 / 15) | Partial | 2026-11-27 calibration (in-sample) | In-sample: 22/22 champions top 7; 81/88 finalists top 10; 302/330 top 15. Rank form held across the 2005-15 / 2016-26 split | gap-based lines (drift) | Yearly re-check; leave-one-season-out on the cutoffs against a bar committed first. |
| [B8](B8.md) | Luck chart (NBA) | Defect live | 2026-11-28 measurement | League mean luck −13.59…+6.66 → −0.39…+0.16 after centring | — | Ships with A3. |
| [B9](B9.md) | Injury engine (NBA) | Untested | never | None | none | Later. |
| [B10](B10.md) | MPS draft Prospect Score (`/nba/prospects`) | Partial | 2022 holdout (docstring) | Holdout ρ 0.430, one class | none | Add a baseline (draft slot, consensus board). |
| [C1](C1.md) | Power Rating L1 v0 (margins) - CFB | Validated | 2026-12-08 | MAE 12.87 vs Elo 13.01 (−0.142 ± 0.054), 9/11 seasons | CFBD Elo; closing line 12.50 ahead | Public claim (9 of 11) holds. Grade the 2026-27 CFP. |
| [C2](C2.md) | Win probability v0 - CFB | Failed | 2026-12-08 | Calibration within 3.5 pts; Brier beats Elo 7/11 (bar 8) | fails | 2027 build. |
| [C3](C3.md) | CFP bracket picks v0 | Untested | never | None | none | Grade on the 2026-27 results. |
| [C4](C4.md) | JARVIS committee model - CFB | Untested | never | Not in code | — | Phase 5 rebuild. |
| [C5](C5.md) | Expected points (EP / EPA) - CFB | Failed | 2026-12-18 (CR-4a-3) | Log loss beats binned baseline 12/12 (M4 1.2424 vs 1.3896); post-hoc noise-aware bar: M4 fails count and smoothness (own-25 spike), M3 fails closure z | binned baseline (log loss only) | Ruling: drive-start feature, or exclude the own 25, or accept M4 unpublished; per-play EP not written. |
| [C6](C6.md) | Projected score / total (CFB CFP matchup slides) | Partial | 2026-12-12 (C6-check) | Total MAE 13.44 vs closing over/under 12.95 (+0.49 ± 0.07), constant 14.47; no pre-set bar | constant only | Decide whether totals are published; if so, commit a pass bar before the next run. Grade on the 2026-27 CFP games. Quote held-out numbers only. |

## How a card is kept current

After any test or recompute: update the card's `Grade:` line and [SCORECARD.md](SCORECARD.md) when the result changes a grade, and the card's version, date, results and evidence in the same commit as the code or constants change (recompute protocol, step 6). Copy outputs under 1 MB into `evidence/<ID>/` and add a row to its `sources.md`. Commit dates are the audit trail.
