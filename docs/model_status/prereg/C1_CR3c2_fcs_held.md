# C1 CR-3c-2: FCS level held, FCS team priors (post-hoc variant), with a 2026 confirmation (pre-registration)

Committed on branch `audit/cfb-rating-cr3c2` (from main `10be0ff`, which contains CR-3a and CR-3c) at the start of task CR-3c-2, before any CR-3c-2 result exists. Local DB read-only, CFBD cache only (no network), v0 constants (`L1_V0`) unchanged, `OMP_NUM_THREADS=1`. Harness: the CR-3c harness (`evidence/C1/cr3c/cr3c_run.py`); CR-3c-2 adds `evidence/C1/cr3c2/`.

## This variant is post-hoc

It was **derived from CR-3c's result, after seeing it**. CR-3c (`evidence/C1/cr3c_results.md`) found that no variant passed its rule: (a), (b) and (d) failed only the "constants interior" clause because the tuned `k` (FCS level shrinkage) was the largest value at every widening (MAE fell monotonically with `k` up to 102,400, the held-level limit), and (b) (level + FCS team priors) gave FBS-v-FCS MAE 13.95 vs 15.48 (-1.532 ± 0.208) with FBS-v-FBS -0.022 ± 0.006 on 2014-2025. The variant below is (b) at that limit, with no `k`. Because it was chosen after seeing 2014-2025 results, the 2014-2025 bar here is **not** an independent test; the independent evidence is the 2026 confirmation below. Both are reported, labelled.

## Baseline

v0 committed constants + the CR-3a HFA prior (a): last season's final free HFA held all season (`hfa_mode="last"`, `hfa_k=inf`). Unchanged from CR-3c.

## Variant (b-held)

- **Shared FCS level** = last season's final free level (relative to that solve's FBS mean), **held all season**: no in-season fit of the level, at any cutoff (CR-3c `fcs_mode="last"`, `fcs_k=inf`).
- **Each FCS team's deviation** shrinks toward its last-season deviation: penalty `lam_fcs*(d_t - kappa*d_prior_t)^2`, `d_prior_t` = the team's final deviation from last season's level (0 if it had none), `kappa` = the committed 0.7, `lam_fcs` = the committed 2 (unchanged).
- **No new constants.** Nothing is tuned; there is no nested LOSO in this task. The HFA is the baseline's (held at last season's final free HFA).
- Priors come from earlier seasons only. 2014's priors come from the cached 2013 CFBD games (flagged, as in CR-3a/CR-3c). 2021's priors come from 2020 (a short, no-crowd season; flagged).
- Equivalence check: (b-held) must reproduce CR-3c's (b) predictions at its k = 102,400 within 0.05 points per game (the limit is numerical, not a different model); reported.

## Bar, 2014-2025 (post-hoc, not independent)

Pooled over the 11 counted seasons (2014-2019, 2021-2025); 2020 reported apart. Game-level paired SE (SD of the per-game difference of absolute errors / sqrt(n)); season-block SE beside it.

1. FBS-v-FCS MAE better than baseline by **> 2 paired SE**.
2. FBS-v-FBS pooled MAE **not worse than baseline by > 1 SE**.
3. **No FBS-v-FBS phase worse than baseline by > 1 SE** (phases wk0-2, wk3-5, wk6-9, wk10+, ccg, bowl, cfp; a phase cell with fewer than 30 games cannot trigger this clause, as in CR-3c).

There is no interior clause (no constant). The variant passes the 2014-2025 bar only if all three hold.

## Confirmation on 2026 (the independent test)

The 2026 season is **not used in any CR step**: CR-0 through CR-3c load seasons 2014-2025 only (`load_games` season list), and no constant, grid or rule was chosen with 2026 games. (The live site rates 2026 with committed v0; that is not a CR step and chose nothing here.) The 2026 games are read from the local DB as stored when the run starts: completed games with scores, through the date of the run (**the season is not finished: regular season and conference title games, no bowls or playoff**; the exact count and last date are reported). 2026 is predicted by the same chain, as-of every game (games dated strictly before it), with priors from 2025.

- **Confirmed** if **FBS-v-FCS MAE and FBS-v-FBS MAE are both not worse than baseline** on 2026: point difference (variant - baseline) <= 0 in each class. SEs are reported (game SE; n about 125 FBS-v-FCS and about 775 FBS-v-FBS games) so that the strength of a sign check is visible; with about 125 FBS-v-FCS games one season cannot show a > 2 SE difference unless the effect is large. A difference > 0 on either class is "not confirmed", whatever its size.
- 2026 phases: wk0-2, wk3-5, wk6-9, wk10+, ccg (no bowl/cfp games yet). Reported with the same cells as the 2014-2025 tables; they are descriptive, not part of the confirmation rule.

## CR-3a HFA prior (a) vs v0, on 2026 alone (its confirmation)

Same reading: baseline minus v0, FBS-v-FBS MAE overall and in weeks 0-2, FBS-v-FCS MAE, with SEs. "Confirmed" if the FBS-v-FBS MAE difference and the weeks 0-2 FBS-v-FBS difference are both <= 0 (CR-3a's claim was a pooled gain concentrated in weeks 0-5; one season is a sign check). Reported as is.

## Reported (as in CR-3c, plus 2026)

MAE, bias and Brier for FBS-v-FCS and FBS-v-FBS by phase and season; weeks 0-2 bias; the FCS level path by week; the equivalence check; the 2026 tables (overall, by phase, FBS-v-FCS and FBS-v-FBS, baseline vs v0 vs (b-held), with SEs and the line where the cached closing lines exist; no network request is made to get them). Brier uses a per-fold sigma (2014-2025: SD of the other counted seasons' residuals of the same predictor on the same game class; 2026: SD over all 11 counted seasons).

## Not decided here

This task changes nothing in `L1_V0`, `cfb_rate_l1` or the site. A pass and a confirmation would be the evidence for a later ruling; the ruling is not made here.
