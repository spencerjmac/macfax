# C1 CR-3b: margin cap / transform for L1 (pre-registration)

Committed on branch `audit/cfb-rating-cr3b` (from main `41902d6`) at the start of task CR-3b, before any CR-3b result exists. Local DB read-only, CFBD cache only (no network, no CFBD call), no deploy, `L1_V0` and every constant in the repo unchanged, `OMP_NUM_THREADS=1`. Harness: the CR-2a harness (`evidence/C1/cr2a/cr2a_run.py`, executed unchanged up to its grid section, as CR-2b-2/2b-3/ERA-1 did), then a per-variant rebuild of the chain; CR-3b adds `evidence/C1/cr3b/`.

## 1. As-is

The working model clips each game margin before the ridge fit: `y = np.clip(s.margin, -cap, cap)` at `backend/cfb/l1.py:154` (`solve_season`; the harness's `Prep.__init__` repeats it for the batched solver), with `cap = 100.0` from `L1_V0` at `backend/cfb/l1.py:42`. The largest margin in the data is 79 (CR-1 §8), so 100 never binds: **the as-is model is uncapped** and "no cap" is the baseline itself (identical predictions; checked on every season 2005–2026 and reported, max |margin|). The V0-2 grid (`l1.py:32`) tested caps 17–35 and 100; CR-1's re-tune found cap 50 in-sample (all-weeks gain 0.09, not adopted). The cap is the only margin transform in L1; ratings are in margin points because the clip is the identity inside the cap.

## Baseline

The working L1: v0 (`lam` 3, `kappa` 0.7, `lam_fcs` 2, no cap) + HFA (a) (prior = last season's final free HFA, held) + FCS (b-held) + **MC** (CR-2a full-sample constants: weights over the last four baseline finals [0.7, 0, 0.1, 0.2], κ 1.0, new-coach shrink c 0.9, fade k 4) + **R** (CR-2b-3: prior mean + γ·z, z = within-season z-score of the 4-class recruiting mean, γ = 1.5, the CR-2b-3 full-sample value). These constants are held fixed for every season and every variant (they were fit under cap 100 on all counted seasons, which favours the baseline slightly; stated now, not corrected). The lags in MC are the **baseline chain's own finals** (as CR-2a/2b-3 did), i.e. each variant's lags come from that variant's baseline chain (HFA (a) + FCS (b-held) with the same margin treatment, run from 2005). The working model's predictions are recomputed with the batched affine solver (`Prep.solve`); with cap 100 they must reproduce, within 1e-4, (i) CR-2a's `pred_MC` when run with CR-2a's per-fold MC picks and γ = 0, and (ii) the baseline chain's `run_chain` predictions at γ = 0 with the unchanged lags (1e-6, the harness's own equivalence check).

## 2. Variants

Every variant replaces `y = clip(margin, ±cap)` in **all** L1 solves of the chain (2005–2026, so priors and lags are consistent), with the margin transform f applied to the home − away margin; predictions are made in the transformed-margin scale (no back-transform, no rescaling: a transformed model's prediction of a big margin is compressed, and is scored as such against the raw margin; a calibration slope is reported beside, descriptive only). All other constants stay at the baseline values above.

| id | f(m) | constant |
|---|---|---|
| base | clip(m, ±100) = m | none (as-is) |
| cap28, cap35, cap42, cap50, cap60 | clip(m, ±cap) | fixed at the named value (the task's list; no fit) |
| log | sign(m) · c · log(1 + abs(m)/c) | c, nested LOSO |
| tanh | c · tanh(m/c) | c, nested LOSO |

"No cap" is the baseline (§1). The cap values are fixed by the task, so each fixed cap is its own candidate; as a check on selection (best-of-5 caps), the **nested cap family** (cap picked in LOSO from {28, 35, 42, 50, 60}, same rule as log/tanh) is also reported but is **not** a candidate in the pass rule.

**Constant fit (log, tanh, cap family).** c (or cap) minimises pooled FBS-v-FBS all-weeks MAE (raw margin) of the working-model as-of predictions over the fit seasons. Grids: log c ∈ {7, 10, 14, 21, 28, 42, 70}; tanh c ∈ {14, 21, 28, 35, 42, 56, 70, 100}. **Nested LOSO:** for each counted season (2014–2019, 2021–2025) c is fit on the other 10 counted seasons and the held-out season is predicted with it; 2020 and 2026 are predicted with c fit on all 11 counted seasons. 2020 is never in a fit. **Interior** = the full-sample c and every fold's c are not at an edge of the grid; if one is, the grid is widened once (log: + {3.5, 5} below, + {100, 140} above; tanh: + {7, 10} below, + {140, 200} above, as the edge requires) and rerun; an edge pick after that fails interior. For the fixed caps, interior is not applicable (no fit).

## Pass rule (from the task)

A candidate (cap28, cap35, cap42, cap50, cap60, log, tanh) passes if, on the 11 counted seasons FBS-v-FBS (held-out, LOSO predictions), against the baseline:

1. it **beats the baseline by > 2 paired SE pooled** (all weeks), **or by > 2 SE in its target phase with no phase worse by > 1 SE** — and
2. its constant is **interior** (log/tanh/cap family; n/a for fixed caps) — and
3. **2026** FBS-v-FBS (partial season) is **not worse than the baseline by > 1 SE** (variant − baseline MAE ≤ +1 paired game SE).

**Target phase: wk0-2.** Reason, stated before results: a cap acts through blowouts; blowouts carry the largest influence on a rating when few games exist and a team's strength is mostly prior, so the early weeks are where a cap or compression could matter. No other phase is tested for the "target phase" branch. **Paired SE** = SD of the per-game difference of absolute errors / √n (game SE); the season-block SE (SD of per-season mean differences / √seasons) is shown beside and read as a robustness view, not as the rule's SE. "Beats" is by MAE. A phase cell with fewer than 30 games cannot trigger "worse". Phases: wk0-2, wk3-5, wk6-9, wk10+, ccg, bowl, cfp. 2020 and FBS-v-FCS are reported but do not enter the rule; 2014–2016 are counted seasons and do enter (the walk-forward window of CR-2b-3 is **not** used here; the scheme is the LOSO of CR-1/CR-3a/CR-3c).

**Ties go to the simplest.** Ordering of simplicity: baseline < a fixed cap (larger cap = closer to as-is = simpler) < log < tanh. If several candidates pass, the simplest passing one is the only one recommended; if none passes, the baseline stands. A variant that passes by < 0.01 MAE in absolute size is called a tie with the baseline in the text (reported, not hidden). **Multiplicity** (seven candidates, one family selection) is stated in the report: the largest of the seven is a best-of-seven, and the nested cap family is the honest figure for "a cap".

## Reported

MAE, bias (mean prediction − margin) and Brier by phase and by season, for the baseline and every variant (FBS-v-FBS and FBS-v-FCS apart), pooled over the counted seasons, 2020 and 2026 apart; paired differences to the baseline with game and block SE (pooled, by phase, by season); the **bowl** and **title-game** slices (ccg, bowl, cfp; and, within bowl, nothing more); constant tables (full-sample, LOSO folds); descriptive: calibration slope of the margin on the prediction (pooled FBS-v-FBS), MAE and bias by |margin| band (≤ 14, 14–28, > 28) and the effect on rating scale (SD of final ratings) per variant. Brier = Φ(pred / σ) with σ per held-out season = SD of the variant's residuals on that season's fit seasons (same game class: FBS-v-FBS or other; the variant's predictions on the fit seasons with the held-out season's constant), so no test-season information enters σ. 2026 is partial (games to 2026-12-12, no bowls) and is read as a confirmation, not a fit season.

## Not decided here

Nothing in `L1_V0`, `cfb_rate_l1`, the stored ratings or the site changes. A pass is evidence for a later ruling, not an adoption; a cap or transform would also change the units of every published rating and of the MC prior, which is a separate decision.
