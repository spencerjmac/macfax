# C5 CR-4a-2: MacFax expected points model, second attempt (pre-registration)

**This is a second attempt.** CR-4a (`prereg/C4_ep.md`, results `evidence/C5/ep_results.md`) failed its closure clause:
- M1 missed 82 of 197 joint cells;
- the pre-declared fallback M2 missed 39 of 197, 20 of them on 4th down.

M3 and M4 below were chosen after seeing that failure, on the same seasons. So passing here is not an independent test of the bar.

The EP card is **C5**:
- C4 is JARVIS.
- C5 was the EP / WP / L2–L4 slot dropped from the registry in MS-1 as "not built", and it is now the lowest free C-number.
- CR-4a's evidence moved from `evidence/C4/` to `evidence/C5/` in the same commit as this file. CR-4a's pre-registration keeps its original name, `prereg/C4_ep.md`.

Branch `audit/cfb-ep2`, from `audit/cfb-ep` at `987c535`. This file is committed before any CR-4a-2 fit or score.
- The local DB is read-only.
- No CFBD calls, no deploy, `OMP_NUM_THREADS=1`.
- Per-play outputs go to `~/macfax-runs/cfb-ep/`, and only for the kept model if it passes. No file is written while free disk is under 10 GiB.

## Same as CR-4a (unchanged)

The data, the play rules and stalled-clock **option A** are all unchanged from CR-4a:
- games: `play_based_games` for 2014–2026;
- rows: the EP-row rules;
- labels: next-score classes from the offense's view (TD 7, FG 3, safety 2, none, and the opponent's three);
- clock: option A, the frozen-drive clock interpolated within the drive;
- code: `cfb/ep.py` at `987c535`, with additions only.
- Binned baseline: down × distance bucket × yard-line bucket, with one pseudo-play spread by the overall class share.
- Leave-one-season-out over 2014–2025.

## Bar (identical to CR-4a)

A model passes when both hold:
1. **Log loss:** its held-out (LOSO) log loss on the next-score class is below the binned baseline's in **every** season 2014–2025 (12 of 12).
2. **Closure:** pooled held-out predictions 2014–2025. In every joint cell of down × distance bucket × yard-line bucket with **≥ 500 EP rows**, |mean predicted EP − mean observed next-score points| ≤ **0.25**.

**Kept model.** Among the models that pass, keep the one with the lowest pooled held-out log loss (2014–2025). Ties go to the simpler model: a simpler passing model within **0.001** of the best is kept instead. Simplicity runs M1 < M2 < M3 < M4. If no model passes, nothing is kept and no per-play file is written.

## Models

All four are fitted on the same EP rows with the same folds, and all are reported.

**M1 and M2:** exactly as in CR-4a, refitted in this run so all four come from one run. They are deterministic, so they should reproduce CR-4a. Any difference above 1e-6 in pooled log loss is reported.

**M3: a separate multinomial logit per down** (down 1, 2, 3, 4), unpenalised. It uses the same solver as CR-4a: maximum likelihood on a centred, whitened design, and a non-converged fit is an error. Features within each down:
- natural cubic spline of yards to goal, knots 5, 15, 30, 50, 70, 90 (as M2);
- natural cubic spline of log(distance), knots log 1, 2, 4, 7, 10, 15;
- yards to goal × log(distance), the interaction;
- natural cubic spline of t = seconds left in the half / 1800 (option A), knots 0.05, 0.25, 0.5, 0.75, 0.95 (as M2);
- goal-to-go;
- era dummies E2 (2018–2022) and E3 (2023+), and E2 × t, E3 × t.

A rank-deficient design in any down stops the run and is reported. It is not patched silently.

**M4: gradient-boosted multiclass trees** (the nflfastR approach). It uses scikit-learn `HistGradientBoostingClassifier` (1.8): xgboost and lightgbm are not installed, and nothing is installed for this task. Features are the same as M3's raw inputs plus down:
- down (categorical);
- yards to goal;
- log(distance);
- t (option A);
- goal-to-go;
- era (categorical).

Fixed settings: learning rate 0.1, `min_samples_leaf` 100, no L2, 255 bins, no leaf-count cap (depth-limited), no early stopping, `random_state` 0.

**Monotone in yards to goal:** scikit-learn refuses monotone constraints for multiclass ("monotonic constraints are not supported for multiclass classification", checked before this file), so M4 has none. (xgboost's per-class constraint would force every class's score the same way, which is wrong for own versus opponent scores.)

**Tuning, nested within LOSO.** Two settings are tuned: max depth ∈ {3, 4, 5, 6, 8} and rounds 1–250, scored with staged predictions.
- **Inner folds:** for each outer held-out season, the 11 training seasons, sorted, split into two inner folds by alternate position.
- **Scoring:** each depth is fitted on one inner fold and scored on the other, both ways. Every (depth, rounds) pair gets its pooled inner log loss, and the lowest is picked.
- **Outer fit:** M4 is refitted on all 11 seasons with the picked depth and rounds, then predicts the held-out season.
- **Final fit:** settings for 2026 and per-play use come from the same inner procedure on all 12 seasons.
- **Grid edge:** if the pick is at an edge (depth 8, or rounds 250) in at least 6 of the 12 outer folds, the grid is widened once (depth adds 10, rounds to 500) and M4 is rerun. Edge picks are reported either way.

## Reported, not part of the bar

For every model:
- log loss by season, pooled and by era;
- closure, joint and one-way, with the worst cells and the number of failing cells by down (4th down called out);
- 2026, from each model's final fit on 2014–2025: log loss against the baseline fitted on 2014–2025, and closure on 2026's own cells with ≥ 500 rows.

Also reported: M4's picks per fold.

If the kept model passes, per-play EP and EPA come from it: the final fit on 2014–2025 applied to 2014–2026, plus LOSO EP for 2014–2025. The CR-4a EPA rules and file layout apply, along with the CFBD PPA agreement correlation, which is agreement only.
