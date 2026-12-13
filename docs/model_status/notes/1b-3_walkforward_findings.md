# 1b-3: N1 walk-forward, findings

Run 2026-12-13 at commit 3a5f082 to the pre-registration at 6d8eeb0. The report is `evidence/N1/walkforward_report_2026-12-13.md`, and the run is in `~/Workspace/macfax-runs/n1-walkforward/run1`.

## Result: tuned run fails, and the grid-edge rule decides it

Prior fade went to the outermost extension in every fold:
- 2 games in 11 folds;
- 200 games in the 2020 fold.

Under the pre-registration, criteria 1-5 therefore are not a pass.

The numbers before that rule:

| # | Tuned run | Without the edge rule |
|---|---|---|
| 1 | Δ MAE vs last season −0.648 (block SE 0.083); 11/12; home court loses 12/12 | would pass |
| 2 | Δ Brier −0.0186; 12/12 | would pass |
| 3 | Δ MAE vs projection −2.29 (needs < −0.088); Brier −0.044 | would pass |
| 4 | Bin 0.0-0.1 (557 games) off by 4.93 pts | fails |
| 5 | Totals bias −1.08 (needs ±1.0) | fails |

The fixed-constant comparison (labelled; not judged) passes 1-4 and fails 5 (bias −1.17).

## Why fade hit the edge: the 2020 projection is broken

The stored 2020 projection, rebuilt 2026-04-29 and frozen as `projection_2020.csv`, is not a usable projection:
- adj_em SD is 25.7. The other projection seasons are 4.1-7.3.
- 122 of 457 teams have |adj_em| > 25. Examples: Texas Tech has adj_d 6.6 (EM +90), Purdue 139.1 / 52.2, Wofford 151.2 / 75.9.

The projection baseline's 2020 MAE is 17.6 (other seasons 10.4-10.9).

Every fold that trains on 2020 picks the shortest fade, to escape it. The fold that holds 2020 out picks the longest. The pooled flat-prior ablation (9.197) beats the model with prior (9.221) by 0.024, and 2020 is the season the model loses to last season's rating (+0.175).

The other projection files (2022-2026) are compressed, with adj_em SD 4-7 where final ratings are about 11. They lose to last season's rating as forecasts: MAE 10.4-10.9 against 9.8-10.5.

## Other observations (reported, not judged)

- **HCA:**
  - PRIOR_GAMES = 0 in every fold, a natural limit: the in-season estimate alone, no blend.
  - The as-of HCA starts high: 5.6-6.7 in November, settling to 3.2-3.6 by February.
  - The last-day value sits about 0.2 below stored HCA, because stored HCA is against full-season ratings.
- **Shrinkage:** s = 0.5 in every fold (k half the committed schedule). λ = 0.004 in 14 of 15 (0.002 in 2022).
- **November:** the model (10.88) loses to last season's rating (10.12) in November and beats it from December on. Brier trails in November too (0.1755 vs 0.1668).
- **2021, reported apart:** Δ MAE vs last season −0.169 (SE 0.100). **2012-13:** −0.887 and −0.599.

## Rulings needed

1. **The 2020 projection rows.**
   - (a) Accept this run as the N1 result: fail by grid edge.
   - (b) Rule 2020 out of the projection inputs (flat prior, no projection baseline) and rerun to the same pre-registration, with an amendment recording why and when.
   - (c) Rebuild the 2020 projection first. That is a DB write and outside this task.
2. **Totals bias.** It is −1.08 tuned and −1.17 fixed. Totals fail either way.
