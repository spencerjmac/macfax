# C4 CR-4a: MacFax expected points (EP) model (pre-registration)

Committed on branch `audit/cfb-ep` (from main `a1b0990`) at the start of task CR-4a, before any model was fitted or scored. The local DB is read-only. No CFBD calls, no deploy, no rating changes, `OMP_NUM_THREADS=1`. Code goes in `backend/cfb/ep.py` (off by default), with tests in `backend/cfb/tests/test_ep.py` and evidence in `docs/model_status/evidence/C4/`. Per-play outputs go to `~/macfax-runs/cfb-ep/`, never the repo. No per-play file is written while free disk is under 10 GiB.

Note on naming: the task names this work C4. The registry file `docs/model_status/C4.md` currently describes the JARVIS committee model. This file follows the task's naming and does not edit the registry.

Only descriptive counts were looked at before this file: play types, score points by type, null and invalid fields, frozen-clock drives by season, and how often kneel, spike and scramble words appear in the text. No next-score label, fit or log loss was computed.

## 1. Play rules

**Games.** `cfb.models.play_based_games(2014–2026)`: games whose stored plays derive the final, plus the try-only games (TRY_ONLY_CAUSE; Dec 14 ruling). Every other flagged game is out.

**State rows (EP rows).** A play is an EP row when all of the following hold:
- period is 1–4 (overtime is out);
- down is 1–4, distance is 1–99, yards to goal is 1–99, and the clock is not null;
- it is not one of these types: kickoffs (`Kickoff`, `Kickoff Return (Offense)`, `Kickoff Return Touchdown`); non-plays (`Timeout`, `End Period`, `End of Half`, `End of Game`, `End of Regulation`, `Coin Toss`, `placeholder`, empty, `Uncategorized`); tries (`Two Point Pass`, `Two Point Rush`, `Defensive 2pt Conversion`);
- its score points are not 1 (a stand-alone try or a duplicate touchdown row that adds only try points);
- it is not a kneel: text matches `kneel` or `takes|took a knee`;
- it is not a spike: a pass type whose text matches `spike`;
- it is not a penalty on a kickoff: a `Penalty` row whose text matches `kickoff|kick-off`.

Punts, field-goal attempts, sacks, turnovers and scoring plays are EP rows; their state is the pre-snap down, distance and yard line.

**Penalties.** A `Penalty` row is kept as a state at its pre-snap down, distance and yard line, whatever the outcome: accepted, declined, offsetting, or "no play". A play carrying a penalty in its text keeps its source type. Shares of `Penalty` rows and "no play" texts are reported.

**Scrambles.** The source types scrambles as `Rush` or pass plays without naming them. Before this file, `scrambl` appeared in 259 rows in total, all of them `Penalty` rows or fumble recoveries, and in none of the rush or pass rows. Scrambles are therefore not identified; the identifiable share per season is reported. EP is pre-snap, so this affects only later per-play attribution, not the model.

**Score events.** Taken from the derived `score_points` and `score_team` on every row in the game, EP rows or not:
- 6, 7 or 8 points is a touchdown, valued at **7** whatever the try;
- 3 is a field goal;
- 2 is a safety, unless the row is a try type, in which case it is not an event;
- 1 is never an event.

**Next score.** For each EP row, this is the first score event at or after the row, in the same game and the same half (periods 1–2 or 3–4), seen from the row's offense:
- TD 7, FG 3, safety 2: the event's `score_team` is the offense;
- opponent TD −7, opponent FG −3, opponent safety −2: the `score_team` is the defense;
- none 0: no event in the rest of the half.

That gives seven classes.

**Seconds left in the half:** the clock plus 900 in periods 1 and 3, and the clock in periods 2 and 4.

**Known-answer tests** in `test_ep.py` cover each rule above:
- the own and opponent signs of a TD, a FG and a safety;
- a pick-six on the row itself;
- a score in the next half not counting;
- an overtime row out;
- kneel, spike, try and kickoff-penalty rows out;
- a 2-point try typed as a try not being a safety;
- a duplicate touchdown row worth 1 not being an event;
- the half-seconds arithmetic, the era map and frozen-clock interpolation.

## 2. Model

**Primary model (M1).** A multinomial logit over the seven classes, with no penalty, fitted by maximum likelihood on standardised features:
- down 2, 3 and 4 (dummies);
- log(distance);
- yards to goal;
- t = seconds left in the half / 1800;
- goal-to-go (distance ≥ yards to goal);
- era: dummies for E2 (2018–2022) and E3 (2023+, the clock-rule era), plus E2 × t and E3 × t. E1 is 2014–2017.

Each term enters linearly, as listed.

**Stalled clocks.** Drives flagged `frozen_clock` (4+ plays showing one clock; mostly 2014–2020) get one of two treatments:
- **Option A (interpolate):** a frozen drive's rows get t interpolated linearly in play order from the drive's start (period, clock) to its end (period, clock). Row k of n gets s0 − (s0 − s1)·k/n, in seconds left in the half. This needs both ends present, in the same half, with s0 ≥ s1; otherwise the raw clock stays. The share that falls back is reported.
- **Option B (drop the clock term):** on frozen-drive rows the t terms (t, E2 × t, E3 × t) are set to 0 and a frozen-drive dummy takes their place.

The option kept is the one with the lower pooled held-out (LOSO) M1 log loss over all 2014–2025 EP rows. A difference under 1e-5 counts as a tie and goes to B. The chosen option is then used everywhere, including the pass rule. Both options apply to every flagged drive in every season; the counts by season are reported.

**Pre-declared fallback (M2).** M2 is evaluated only if M1 fails a pass clause. It adds to M1:
- natural cubic splines of yards to goal (knots 5, 15, 30, 50, 70, 90) and of t (knots 0.05, 0.25, 0.5, 0.75, 0.95);
- down × yards to goal;
- t × yards to goal.

Linear terms already in the splines are not repeated. M2 replaces M1 only if it passes every clause M1 failed and every clause M1 passed. Otherwise the report gives M1 and states the failure. No other variant is chosen on these results; anything else tried is reported as a post-hoc lead only.

## 3. Baseline

**Binned baseline.** Cells are down (1–4) × distance bucket × yard-line bucket, 240 cells:
- distance buckets: 1, 2–3, 4–6, 7–10, 11–15, 16+;
- yard-line buckets: yards to goal 1–10, 11–20, …, 81–90, 91–99.

Each cell gives p_k = (n_k + π_k)/(n + 1), where n_k is the training count of class k in the cell and π is the training-wide class share. One pseudo-play is spread by π, so an empty cell gives π.

## 4. Evaluation and pass rule

**Leave-one-season-out.** Each season 2014–2025 is predicted by a model (and a baseline) fitted on the other eleven. 2026 is predicted by the fit on all twelve and reported apart; it is not in the pass rule.

**Log loss** is the mean of −ln p(observed class) over a season's EP rows.

**Pass rule.** M1 passes when both hold:
1. **Log loss:** held-out log loss is below the binned baseline's in **every** season 2014–2025 (12 of 12).
2. **Closure:** pooled held-out predictions, 2014–2025. In every joint cell of down × distance bucket × yard-line bucket (the baseline's cells) with **≥ 500 EP rows**, |mean predicted EP − mean observed next-score points| ≤ **0.25**. The one-way margins (yard-line bucket, down, distance bucket, each with ≥ 500 rows) are reported. They pass when the joint clause passes, so they add nothing to the rule.

EP = Σ_k p_k · v_k, with v = (7, 3, 2, 0, −7, −3, −2).

**Also reported, not part of the rule:**
- log loss by era and on frozen-drive rows;
- 2026;
- calibration of each class's probability;
- closure by seconds-left bucket.

## 5. Per-play EP and EPA (outputs, outside the repo)

**Model.** The kept model is refitted on all of 2014–2025 and applied to 2014–2026. The LOSO held-out EP is also written for 2014–2025.

**EPA of an EP row** is EP_after − EP_before:
- **Score on the row:** EP_after is the event's value from the row's offense (±7, ±3, ±2).
- **Score on a non-EP row before the next EP row** (for example a return touchdown typed as a kickoff): EP_after is that event's value from the row's offense.
- **Next EP row in the same half:** its EP, with the sign flipped when its offense differs.
- **No later EP row in the half:** 0.

Non-EP rows get no EP or EPA.

**Files.** One gzipped CSV per season in `~/macfax-runs/cfb-ep/` with:
- ids, state and t used;
- the class;
- EP, EP (LOSO) and EPA;
- CFBD's PPA, as a cross-check column only.

**Cross-check against CFBD PPA:** Pearson and Spearman correlation of MacFax EPA with `cfbd_ppa` on rows that have both, pooled and by season. This measures agreement, not accuracy, and has no pass or fail. `cfb/ep.py` never reads `cfbd_ppa`, and a static test checks that.

**Off by default.** Nothing in ingest, nightly or the API calls `cfb.ep`. The command `cfb_ep_build` refuses to run unless given `--enable` or `settings.CFB_EP_ENABLED` is set.
