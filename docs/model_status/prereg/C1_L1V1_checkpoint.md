# C1 L1-V1: checkpoint at the end of the score-side track (pre-registration)

Committed on branch `audit/cfb-rating-l1v1` (from main `499fcf4`) at the start of task L1-V1, before any L1-V1 result. Local DB read-only, CFBD cache only (no network, no CFBD call), no deploy, `L1_V0` and every constant in the repo unchanged, `OMP_NUM_THREADS=1`. Harness: the CR-2a harness (`evidence/C1/cr2a/cr2a_run.py`, executed unchanged up to its grid section), then `evidence/C1/l1v1/`.

## Definitions

- **L1 v1** = v0 + HFA (a) (prior = last season's final free HFA, held) + FCS (b-held) (level held at last season's, FCS team priors) + MC (CR-2a full-sample: lag weights [0.7, 0, 0.1, 0.2], new-coach shrink 0.9) + R (γ = 1.5 on the 4-class recruiting z), **uncapped** (cap 100 never binds; CR-3b): this is CR-3b's baseline `pred_base`. Constants as is: FBS prior pseudo-games k = 4, fade f = 0, MC κ = 1.0, λ_fcs = 2.
- **v1 re-tuned** = the same structure with (k [the v0 λ], f [the prior fade], κ [the prior-mean scale; MC's κ], λ_fcs) re-tuned jointly. MC weights, new-coach shrink, γ, the HFA rule and the FCS rules (level held; FCS team prior scale 0.7) are fixed. The lags, HFA prior, FCS level prior and FCS team priors come from the CR-2a baseline chain (v0 constants, HFA (a), FCS (b-held)), exactly as in CR-2a, 2b-3, 3b and 3d; they are not re-run per grid point (stated limitation: a chain whose own finals feed the next season's prior, as in ERA-1, is a different object and is not tuned here).
- **v0** = the committed v0 (cap 100, λ 3, κ 0.7, λ_fcs 2; free HFA, free FCS level; no MC, no R), as CR-1 scored it (`cr1_preds.npz` `pred_v0`; re-run for 2026 with the same code).

## 1. Re-tune

Prior mean for FBS team t: κ · (MC lag mix with the fixed weights and coach shrink) + γ z; penalty on the FBS prior = max(k, f · g / (1 − f)) with g = the team's games so far (CR-2a's fade); FCS deviations penalised with λ_fcs. Pred is exactly affine in the prior mean for fixed (k, f, λ_fcs), so a grid over (k, f, λ_fcs) × κ is evaluated by three batched solves per config and season. Initial grid: k {2, 3, 4, 6, 8, 12}, f {0, 0.05, 0.1, 0.15, 0.2, 0.3}, κ {0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.3}, λ_fcs {0.5, 1, 2, 4, 8}. **Objective:** pooled FBS-v-FBS all-weeks MAE (raw margin), as CR-1/CR-2a. **Nested LOSO:** each counted season (2014–2019, 2021–2025) is predicted with constants fit on the other 10 counted seasons; 2020 and 2026 with constants fit on all 11 counted seasons; 2020 is never in a fit. **Widened until interior:** after each round, any parameter whose full-sample or any fold pick sits at an edge of its grid gets one more step on that side (k × 1.5 steps taken from {1, 1.5, 2, 3, 4, 6, 8, 12, 16, 24, 32, 48, 64}; κ ± 0.1; f + 0.1; λ_fcs × 2 / ÷ 2), and the whole nested search is rerun, until no edge pick remains or a hard limit is reached (k ∈ [0.5, 64], κ ∈ [0.3, 2.0], λ_fcs ∈ [0.125, 64], f ≤ 0.8), in which case interior fails and that is reported. **f = 0 is interior** (the structure's own no-fade case; the grid cannot extend below it).

## 2. Progress check against the C3 bar (clauses 1, 2, 4; for v1 and for v1 re-tuned)

The bar itself is for the final published rating; here it is a progress check only. Against v0, every week, 2014–2025, 2020 apart, FBS-v-FBS, held-out predictions:

1. **pooled MAE better than v0 by > 2 paired SE and in ≥ 9 of 11 counted seasons.**
2. **no phase worse than v0 by > 1 paired SE** (phases wk0-2, wk3-5, wk6-9, wk10+, ccg, bowl, cfp; a cell with fewer than 30 games cannot trigger "worse"), **and, in weeks 0–2 (pooled over the 11 seasons), MAE below last season's rating (Last+HFA, CR-1's LOSO-mapped baseline) and below CFBD Elo (CR-1's LOSO-mapped mapping)** — "beats" = lower pooled MAE on the common games, the paired SE shown beside it and read as support.
4. **constants interior** (as above; for v1 not re-tuned, its constants are the CR-2a / CR-2b-3 full-sample picks, interior in those reports).

Reported, not assessed: clause 5 (gap to the closing line = model MAE − line MAE on the same games, median-of-providers line as CR-1, by season and phase; target ≤ 0.25 pooled), and clause 3 (below). Paired SE = SD of the per-game difference of absolute errors / √n; the season-block view (SD of per-season mean differences / √seasons) is shown beside it. **2026** (partial: to 2026-12-12, no bowls or playoff) is reported apart with the same tables; Last+HFA and CFBD Elo for 2026 are built by CR-1's rule (mapping fit on the 11 counted seasons; CFBD Elo from the stored game rows, 775 of 775 FBS-v-FBS 2026 games).

## 3. Reference only (WP is rebuilt in CR-7)

Brier and equal-count calibration deciles (pooled FBS-v-FBS, 11 counted seasons) for v0, v1, v1 re-tuned, CFBD Elo and the line. Brier = Φ(pred / σ) with σ per held-out season = SD of that predictor's residuals on the other 10 counted seasons (CR-1's rule; for re-tuned v1 with the fold's constants). Clause 3 (Brier better than CFBD Elo pooled and in ≥ 8 of 11 seasons; every decile with ≥ 200 games within ±3 points) is shown as a count, not as a pass.

## Not decided here

Nothing in `L1_V0`, `cfb_rate_l1`, the stored ratings or the site changes; a re-tuned constant set is evidence for a later ruling, not an adoption.
