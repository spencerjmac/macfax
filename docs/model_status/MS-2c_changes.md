# MS-2c: rulings applied

2026-12-12, branch `docs/model-status`. Rulings are Spencer's, pasted in the MS-2c task. Evidence behind them is in the cards and `evidence/`. DB and prod read-only; the prod checks in [PROD_CHECKS.md](PROD_CHECKS.md) were **not** run.

## Status changes

| ID | MS-2b | MS-2c | Reason on the card |
|---|---|---|---|
| N7 | Validated (pending look-ahead) | **Partial** | Held out 60.4% vs AP 58.4%, 9 of 14 seasons; ρ 0.746 vs 0.772. The 60.7% / 10-of-14 figure is the in-sample grid row. No pass bar in the repo; look-ahead unchecked |
| B7 | Validated | **Partial** | Rank form held across the 2005-15 / 2016-26 split; cutoffs chosen in-sample, no pre-set bar |
| B5 | Untested | **Partial** | 2026-11-19 gate 6.91 vs 6.92 (tie); `6d7755e` is one pair on persistence; needs a last-season-wins baseline |
| C6 | Untested | **Partial** | C6-check (below): trails the closing over/under; no pre-set bar |

All other statuses are unchanged.

## Other changes

- **N5 / N4:** Spencer's 2026-12-03 acceptance recorded: G3 0.945 accepted as a near-miss; the G4 difference traced to Anthony Lindauer's two-row 2015 entry, deployed code correct. The line stays in because the trace holds: `boxposs_diag_tworow.json` shows the two rows, and `boxposs_diag_train2026.json` shows 2026's training inputs identical (so its difference comes through the chain only). The 598 pts/100 and alpha 200-vs-5 detail is from the project trace notes, not from a copied file; no file records the acceptance itself. Six small diag files copied to `evidence/N5/`.
- **N1:** the 2012 (0.406) and 2013 (0.287) as-of closure misses are now a known failure; **2012-13 are excluded from the pass bar unless fixed**. KenPom agreement (ρ 0.995, MAE 1.40; agreement, not accuracy) was already on the card.
- **C6:** `c6check.py`, `c6_preds.npz`, `c6_report.json` copied to `evidence/C6/`; the card has the per-season, pooled and phase tables, the score-vs-margin result and "no pre-set bar".
- **README:** leakage rule 9 added (quote held-out numbers only), with the plan's rules 1-8 above it. Index headlines for B7 and N1 now say "in-sample".

## C6-check, one line

Pooled 11 seasons, n = 3,413: projected total MAE 13.44 (bias −0.12) vs closing over/under 12.95 (bias −0.74); model − line +0.49 ± 0.07; constant 14.47. The projected score's winner matches the L1 pick in every game; the integer margin equals the rounded L1 margin in 71.9%.
