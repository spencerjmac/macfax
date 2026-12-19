# C5 CR-4a-3: EP acceptance with a noise-aware closure rule (pre-registration, POST HOC)

**This bar is post hoc.** CR-4a (`prereg/C4_ep.md`) and CR-4a-2 (`prereg/C5_ep2.md`) used a fixed rule: every joint cell with ≥ 500 rows within ±0.25 of observed next-score points. CR-4a-2 showed (descriptively, `evidence/C5/ep2_noise_floor.*`) that this rule fails even a perfectly calibrated model through sampling noise: about 5 of the 197 cells would be expected to miss. Spencer ruled a new acceptance rule after seeing M3's and M4's results, so it is not a bar set before the data. A pass here is weaker evidence than a pass of a pre-set bar, and the card says so.

Branch `audit/cfb-ep3`, from `audit/cfb-ep2` at `3a8202a`. This file is committed before any CR-4a-3 check is computed. The local DB is read-only. No CFBD calls, no deploy, `OMP_NUM_THREADS=1`. Per-play outputs go to `~/macfax-runs/cfb-ep/` and no file is written while free disk is under 10 GiB.

What was seen before this file: everything in CR-4a-2's results, including the iid-SE z-scores of M3's and M4's cells (`ep2_noise_floor.json`: M4 Σz² 322, 3 cells with |z| > 3). **No drive-clustered z and no smoothness curve has been computed.** Clustered SEs are larger than iid ones by construction, so the closure clause below is likely easier than the iid picture suggested. That is a reason to treat a pass as modest.

## What is not changed

No new models. **M3 and M4 are used as CR-4a-2 fitted them:**
- the same EP rows, option A clock, features, folds and settings;
- the held-out class probabilities come from `~/macfax-runs/cfb-ep/ep2/M3_all.npz` and `M4_*.npz`;
- the final fits (all of 2014–2025, applied to 2026 and to per-play EP) are refitted here by the same code with the stored settings (M4: the final depth 6 and 43 rounds from the stored picks). The refit must reproduce the stored final EP for every EP row to within 1e-4, else the run stops and reports.

## Acceptance (all three, for a model to be accepted)

**(a) Log loss, unchanged.** Held-out (LOSO) log loss below the binned baseline's in every season 2014–2025 (12 of 12). Already shown for M3 and M4 in CR-4a-2; recomputed from the stored probabilities.

**(b) Closure with drive-clustered standard errors.** Pooled held-out predictions 2014–2025, over the same joint cells as before (down × distance bucket × yard-line bucket, ≥ 500 EP rows). For each cell:
- d_i = predicted EP_i − observed next-score points_i (the value of the play's next-score class);
- the cell's mean d, and its cluster-robust standard error with the **drive** as the cluster (plays without a drive are each their own cluster);
- SE = sqrt( G/(G−1) · Σ_c (S_c)² ) / n, where S_c = Σ_{i in c}(d_i − mean d), G the number of clusters, n the plays in the cell;
- z = mean d / SE.

Pass when **both**:
1. no cell has |z| > 3.5;
2. the number of cells with |z| > 2.58 is at most **expected + 3**, where expected = (number of cells) × 2·(1 − Φ(2.58)) = cells × 0.00988. For 197 cells that is 1.95 + 3 = 4.95, so at most 4 cells.

The 2026 cells (final fit on 2014–2025, cells with ≥ 500 rows in 2026) get the same two checks, **reported apart and not part of the acceptance** (as in CR-4a and CR-4a-2: 2026 is one partial season and its cells are few).

Also reported, not part of the rule:
- iid z (as in CR-4a-2) and a sensitivity with the game-half as the cluster (all plays of one game and half share the next-score structure; this is more conservative than the drive);
- the fixed ±0.25 count, for continuity;
- the largest |z| cells, with 4th down named.

**(c) Smoothness.** Computed on the **final fit** (2014–2025), which is the model that writes per-play EP. At fixed state: seconds left in the half 1350 (t = 0.75), era 2023+ (E3), not a frozen-drive row, not goal-to-go.

For each of three situations: 1st & 10, 3rd & 3, 3rd & 10:
- EP is evaluated at every whole yard to goal from distance + 1 to 99 (1st & 10: 11–99; 3rd & 3: 4–99; 3rd & 10: 11–99). The goal-to-go region is excluded because the goal-to-go indicator is a defined discontinuity.
- **Right way:** EP does not rise as yards to goal grows. Every adjacent step EP(y+1) − EP(y) is ≤ **+0.05** (the 0.05 is a tolerance for wiggle in a tree model, set here before the result), and EP at 99 is below EP at the smallest yards-to-goal.
- **No jump:** every adjacent step |EP(y+1) − EP(y)| is ≤ **0.3**.

Sensitivity (reported, not in the rule): the same checks at t = 0.25 and at era 2014–17 (E1), and the largest reversal and largest jump with their locations. If a model passes at the primary state and fails a sensitivity, the report says so.

A model passes (c) when all three situations pass both checks.

## Choice and consequences

- **Kept model:** M4 if it passes (a), (b) and (c); otherwise M3 if it does; otherwise none.
- **If a model is kept:** per-play EP and EPA are written for 2014–2026 from its final fit under CR-4a's EPA rules and file layout, with LOSO EP for 2014–2025 and the CFBD PPA agreement (agreement only), after a disk-floor check.
- **If none is kept:** no per-play file is written and the card stays Failed.
- **Card C5:** if a model is kept, the status becomes **Partial** (post-hoc bar; unpublished; the real test is CR-5's game predictions). The card states that the acceptance rule was set after seeing the data.
