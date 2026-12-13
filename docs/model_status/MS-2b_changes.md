# MS-2b: what changed, and where v1 disagrees with the evidence

> Superseded in part by [MS-2c_changes.md](MS-2c_changes.md): N7, B7 and B5 were ruled Partial, and the G3/G4 acceptance is recorded.

2026-12-12, branch `docs/model-status`, from `main` `59bd738`. DB and prod read-only. Source: registry v1 and rule R1 in `~/macfax-notes/model-validation-plan.md`.

## Status changes, v0 (MS-1 cards) to v1

| ID | v0 | v1 | Note |
|---|---|---|---|
| N3 | Untested (unverified) | **Partial** | A committed backtest exists (2026-04-20) |
| B5 | Partial | **Untested** | The only cited figure (6.67 → 6.53) is one pair of one change, not a pipeline test |
| B6 | Defect live (unverified) | **In-sample** (Defect live if prod criteria are blank) | Prod check pending |
| C5 | Not built | **dropped** | Card removed |
| N13, N14, N15, B10, C6 | — | Untested, Correctness, Untested, Partial, Untested | New cards |

Label-only changes (same grade): N1 "Untested (predictive)" → Untested; B1 "Defect live (margins validated)" → Defect live (prod); B4 "Partial (unverified)" → Partial; C2 "Failed (not published)" → Failed; N11, N12, B9 "(unverified)" dropped. All other cards keep their v0 grade. The README scale now has 7 levels (Failed added) and the Not-graded list.

## Where the evidence disagrees with v1 (not changed here; Spencer to rule)

1. **N7 (Validated) does not meet the plan's own definition.** (a) v2 has no pass bar. (b) The v1 pass bar is in `~/macfax-notes/ncaa-power-30-ranking-plan.md`, file dated 2026-12-03, after the 2026-11-29 run. (c) The v2 figures quoted in v1 (60.7% vs AP 58.4%, 10 of 14) are the **in-sample w = 0.5 grid row**. Held out (leave one season out): 7-day **60.4% vs 58.4%** (9-1-4 seasons), rest of season **60.9% vs 60.4%** (8-0-6), top-40 ρ **0.746 vs AP 0.772** (2 of 14 seasons). v1's "ρ .779 vs .798 on committee seeding, Jan-Mar" has no source in the evidence copied.
2. **B7 (Validated) is in-sample by its own card.** Cutoffs were chosen on the full 22-season sample; not nested, no leave-one-season-out, no pre-committed bar found. By the scale that is In-sample.
3. **N5 / N4: the box-possession gate failed two checks and no file records an acceptance.** `boxposs_gate.json` (2026-12-03): G3 (LOYO slopes within 0.95-1.05) failed with 0.945 and 1.041; G4 (top 10 lists match Q7) failed. The change shipped (`5121bac`). v1's "LOYO slopes 0.945 / 1.041" are the failing numbers, not a pass. The earlier 2026-11-26 W.Add gate is ALL PASS.
4. **B5: 6.67 → 6.53 is a one-pair persistence figure.** `git show -s 6d7755e` (2026-09-10): 2024-25 → 2025-26 only, curve fit on 2022-2024 sources, persistence MAE on player-value inputs. The usable result is the 2026-11-19 gate: pooled wins MAE 6.91 vs legacy 6.92 over four pairs (a tie).
5. **N4's "11/11 seasons box vs old box" and the Wooden ranks** come from `q7.json`, held out on **EvanMiya targets**, so they show the box prior fits EvanMiya, not that MPR predicts games. The 2026 fold has negative held-out R² for both sides.
6. **N1's 2026 replay (MAE 9.460, Brier 0.1890) is in-sample**, not a validation (tuned and scored on the same season, full-season league averages).

## Filled as asked

- **N1:** KenPom agreement (365 of 365 teams matched, Spearman 0.995, MAE 1.40 points) from `~/Workspace/macfax-runs/kenpom/kenpom_2026.txt` (note: not `~/macfax-runs`). Summary only, **no KenPom values in the repo** (terms unchecked, D4). As-of closure 2014-2026 ≤ 0.0094 (2012 0.406, 2013 0.287).
- **N5:** W.Add gate output read (2026-11-26 ALL PASS: slopes 0.960 / 0.930, r 0.980 / 0.965; $669M, −1.3%).
- **B4:** NBA divisor closure read (21 left-out seasons, 27.71-28.17, median 27.97, all within ±10% of 27.6; old divisor 37.73). Closure only, no accuracy test.
- **B5:** `6d7755e` checked (item 4).

## Evidence copied (all under 1 MB; 856 KB total)

`evidence/<ID>/` with a `sources.md` (original path, source file date, size) for N1, N4-N10, B1-B5, B7, B8, C1, C2. Cards with no file say "unsourced" in their Evidence line: N2, N3 (report already in repo), N11-N15, B6, B9, B10, C3, C4, C6. Not copied: KenPom table; EvanMiya data; anything over 1 MB (none hit the limit).

## Prepared, not run

[PROD_CHECKS.md](PROD_CHECKS.md): forecast-log rows by game date with finals and scored counts; kill-shot rows per season. Read-only, no prod lock needed, waiting on Spencer's go-ahead.

## Open for MS-2c / later

C6-check (total MAE); ruling on N7/B7 status and on the G3/G4 acceptance; B1 walk-forward script to a repo command; N3/N13 rerun on current MPR.
