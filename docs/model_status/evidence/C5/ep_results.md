# C5 CR-4a: MacFax expected points model, results (filed under C4 at first; moved to C5 in CR-4a-2)

Branch `audit/cfb-ep`. Pre-registration: `docs/model_status/prereg/C4_ep.md`, committed before any fit. Local DB read-only, no CFBD calls, no deploy, no rating change. Built by `python manage.py cfb_ep_build --enable` (`backend/cfb/ep.py`, off by default; tests `backend/cfb/tests/test_ep.py`). Report JSON: `evidence/C5/ep_report.json`; final coefficients: `evidence/C5/ep_model.json`.

## Answer

**Fails the pre-registered bar, on closure. Per-play files are not written (disk floor).**

- **Log loss clause passes.** Held-out (LOSO) log loss beats the binned baseline (down × distance bucket × yard-line bucket) in all 12 seasons 2014–2025:
  - M1 (the task's spec) by 0.115–0.140 a season, pooled 1.262 vs 1.390;
  - the pre-declared fallback M2 by 0.125–0.152, pooled 1.251.
- **Closure clause fails for both.** The test is joint cells with ≥ 500 rows, predicted EP within ±0.25 of observed next-score points.
  - **M1:** 82 of 197 cells miss, worst 0.91. One-way by yard line it is off up to 0.50 at both ends of the field.
  - **M2:** 39 of 197 miss, worst 1.32. Its one-way closure is good (yard line ≤ 0.09, distance ≤ 0.06, time ≤ 0.10). Its misses are concentrated on 4th down (20 of 39 cells), e.g. 4th & 1 at own 10–19: predicted −0.90, observed −2.21.
  - **Kept model:** the prereg lets M2 replace M1 only if it passes every clause, so the kept model is **M1**. M1 is the worse of the two on every measure; this needs your ruling.
  - **The bar is reachable:** the binned baseline's own held-out cell means close all 197 cells (worst 0.011; `ep_baseline_closure.json`). The misses come from missing down × distance × field-position structure (4th-down decisions above all), not from noise.
- **Stalled clocks: option A (interpolate within the drive) kept.** Pooled held-out log loss 1.2621 vs 1.2694 for B. On frozen-drive rows it is 1.465 vs 1.541. Frozen drives are 14–21% of EP rows in 2014–2020 and ≤ 2.1% after.
- **Per-play EP/EPA: computed, not written.** Free disk was 9.38 GiB, under the 10 GiB floor, so the command stopped before the files (about 0.2 GiB). Rerun `cfb_ep_build --enable` once disk is above the floor (about 17 min). As things stand it writes M1 values.
- **CFBD PPA agreement (not accuracy):** MacFax EPA vs `cfbd_ppa` on 1.41 M plays: Pearson 0.90, Spearman 0.89 (Pearson 0.89–0.92 by season). Mean EPA is +0.01 against a PPA mean of +0.11 (PPA is not centred).
- **Rules:**
  - 1.71 M EP rows out of 1.96 M rows in 10,877 play-based games.
  - Scrambles are not identifiable: 0 rush or pass rows name one in any season.
  - Kneels are identifiable only from 2022 text, and spikes mostly from 2025 (see caveats).
- **Rulings needed:**
  - (1) Accept a model that fails closure, and if so M1 or M2.
  - (2) A new pre-registration for a spec with down-specific terms (separate 4th-down shape, down × distance × yard-line). Not tried here.
  - (3) Free disk for the per-play files.

## 1. Play rules and what they remove

10,877 play-based games 2014–2026 (`play_based_games`: flagged games out, try-only games in), 1,963,467 stored rows. Rules as pre-registered (prereg §1), each with a known-answer test.

| Rows | Count | Share |
|---|---|---|
| ep_row | 1,707,113 | 86.94% |
| non_play | 120,784 | 6.15% |
| kickoff | 119,685 | 6.10% |
| bad_state | 5,866 | 0.30% |
| overtime | 5,382 | 0.27% |
| kneel | 4,109 | 0.21% |
| kickoff_penalty | 245 | 0.01% |
| spike | 196 | 0.01% |
| try | 87 | 0.00% |

Score events on any row: 75,706 TD, 24,561 FG, 640 safety; 0 scoring rows have no scoring team.

| Season | EP rows | TD | FG | Safety | None | Opp TD | Opp FG | Opp safety | Kneels out | Spikes out | Frozen-drive EP rows | Penalty EP rows | of which "no play" | "scrambl" in text (all rows) | in rush/pass rows |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2014 | 137,733 | 40.9% | 16.5% | 0.3% | 14.5% | 21.0% | 6.6% | 0.2% | 1 | 0 | 18,993 (13.8%) | 7,017 (5.1%) | 2,616 | 5 | 0 of 118,436 |
| 2015 | 140,969 | 40.1% | 17.1% | 0.4% | 14.8% | 20.7% | 6.7% | 0.3% | 11 | 0 | 24,967 (17.7%) | 7,391 (5.2%) | 2,839 | 3 | 0 of 120,994 |
| 2016 | 137,424 | 41.3% | 16.5% | 0.3% | 14.0% | 21.2% | 6.4% | 0.3% | 1 | 0 | 25,096 (18.3%) | 7,205 (5.2%) | 2,921 | 2 | 0 of 118,197 |
| 2017 | 136,896 | 40.3% | 16.8% | 0.2% | 15.2% | 20.8% | 6.6% | 0.2% | 0 | 0 | 26,749 (19.5%) | 7,098 (5.2%) | 3,181 | 3 | 0 of 117,566 |
| 2018 | 140,087 | 41.7% | 15.8% | 0.3% | 14.2% | 21.3% | 6.3% | 0.3% | 0 | 0 | 29,613 (21.1%) | 7,487 (5.3%) | 3,278 | 4 | 0 of 120,737 |
| 2019 | 139,182 | 40.9% | 17.1% | 0.2% | 14.6% | 20.5% | 6.5% | 0.1% | 0 | 5 | 28,724 (20.6%) | 7,701 (5.5%) | 3,388 | 1 | 0 of 119,675 |
| 2020 | 88,700 | 42.6% | 16.7% | 0.3% | 13.6% | 20.3% | 6.3% | 0.3% | 3 | 0 | 14,866 (16.8%) | 4,968 (5.6%) | 2,158 | 4 | 0 of 76,697 |
| 2021 | 126,276 | 40.5% | 17.4% | 0.3% | 14.5% | 20.2% | 6.7% | 0.3% | 7 | 0 | 2,647 (2.1%) | 7,785 (6.2%) | 3,889 | 40 | 0 of 108,160 |
| 2022 | 125,260 | 40.3% | 17.7% | 0.3% | 14.0% | 20.5% | 7.0% | 0.2% | 375 | 0 | 1,385 (1.1%) | 7,364 (5.9%) | 3,651 | 37 | 0 of 107,603 |
| 2023 | 131,331 | 40.7% | 17.5% | 0.2% | 14.1% | 20.5% | 7.0% | 0.2% | 787 | 1 | 150 (0.1%) | 7,753 (5.9%) | 4,082 | 66 | 0 of 112,911 |
| 2024 | 129,169 | 40.8% | 18.1% | 0.3% | 13.7% | 20.1% | 6.8% | 0.3% | 873 | 1 | 62 (0.0%) | 8,253 (6.4%) | 4,556 | 85 | 0 of 110,951 |
| 2025 | 139,857 | 39.9% | 18.9% | 0.3% | 13.9% | 19.6% | 7.2% | 0.3% | 991 | 74 | 99 (0.1%) | 8,444 (6.0%) | 7,199 | 0 | 0 of 120,605 |
| 2026 | 134,229 | 40.1% | 18.6% | 0.3% | 13.5% | 20.1% | 7.1% | 0.2% | 1060 | 115 | 101 (0.1%) | 8,129 (6.1%) | 8,091 | 0 | 0 of 116,077 |

**Penalties** are kept as states at their pre-snap down, distance and yard line (the row's own fields), whatever the outcome; a play carrying a penalty in its text keeps its source type. Penalties on kickoffs are out. **Scrambles** are not identifiable: the source types them as rushes without the word, and `scrambl` appears in 0 rush or pass rows in every season (it appears only in penalty and fumble-recovery texts). EP is pre-snap, so this does not touch the model; it limits later per-play attribution (QB rushing vs. scrambles).

Frozen-clock drives (4+ plays on one clock; all periods): 31,472; 56 regulation drives could not be interpolated (drive clocks missing, crossing the half, or running backwards) and keep the raw clock under option A.

## 2. Model and the stalled-clock choice

M1: multinomial logit, seven next-score classes, on down (dummies), log distance, yards to goal, seconds left in the half (t), goal-to-go, era dummies (2018–22, 2023+) and era × t; unpenalised maximum likelihood (lbfgs on a centred, whitened design: same optimum, better conditioned; every fit converged).

| Stalled clocks | Pooled LOSO log loss 2014–2025 (all EP rows) | Frozen-drive rows only |
|---|---|---|
| A interpolate within drive | 1.26208 | 1.46480 |
| B drop the clock terms | 1.26943 | 1.54144 |

Kept: **option A** (lower pooled held-out log loss; tie < 1e-5 → B). Difference A − B: -0.00735.

## 3. Pass rule (prereg §4)

### M1 (primary): log loss by season (held out)

| Season | EP rows | Model | Binned baseline | Model − baseline | Beats |
|---|---|---|---|---|---|
| 2014 | 137,733 | 1.2503 | 1.3882 | -0.1379 | yes |
| 2015 | 140,969 | 1.2646 | 1.4001 | -0.1355 | yes |
| 2016 | 137,424 | 1.2439 | 1.3843 | -0.1404 | yes |
| 2017 | 136,896 | 1.2510 | 1.3905 | -0.1395 | yes |
| 2018 | 140,087 | 1.2537 | 1.3842 | -0.1306 | yes |
| 2019 | 139,182 | 1.2472 | 1.3802 | -0.1330 | yes |
| 2020 | 88,700 | 1.2511 | 1.3790 | -0.1278 | yes |
| 2021 | 126,276 | 1.2781 | 1.3968 | -0.1187 | yes |
| 2022 | 125,260 | 1.2790 | 1.3943 | -0.1153 | yes |
| 2023 | 131,331 | 1.2697 | 1.3845 | -0.1147 | yes |
| 2024 | 129,169 | 1.2707 | 1.3891 | -0.1185 | yes |
| 2025 | 139,857 | 1.2853 | 1.4007 | -0.1153 | yes |
| pooled | | 1.2621 | 1.3896 | -0.1275 | 12/12 |

By era: 2014–17 1.2525 vs 1.3908; 2018–22 1.2620 vs 1.3872; 2023+ 1.2755 vs 1.3916. Frozen-drive rows (173,351): 1.4648 vs 1.6116.

### M1 (primary): closure (pooled held-out 2014–2025; predicted EP − observed next-score points)

Joint cells (down × distance bucket × yard-line bucket) with ≥ 500 rows: 197; max |diff| 0.913; cells over ±0.25: **82** → FAIL.

| Cell (down & distance, yards to goal) | Rows | Predicted | Observed | Diff |
|---|---|---|---|---|
| 2 & 4-6, ytg 91-99 | 1,148 | -0.94 | -0.03 | -0.91 |
| 2 & 1, ytg 61-70 | 4,367 | +2.44 | +1.64 | +0.79 |
| 1 & 11-15, ytg 91-99 | 808 | -0.98 | -0.20 | -0.78 |
| 3 & 16+, ytg 11-20 | 603 | +3.19 | +2.54 | +0.65 |
| 3 & 4-6, ytg 81-90 | 3,386 | -1.33 | -0.70 | -0.63 |
| 4 & 11-15, ytg 81-90 | 2,327 | -3.00 | -2.37 | -0.63 |
| 3 & 16+, ytg 41-50 | 2,249 | +0.91 | +0.30 | +0.61 |
| 3 & 4-6, ytg 91-99 | 923 | -1.85 | -1.26 | -0.59 |
| 4 & 7-10, ytg 81-90 | 2,499 | -2.85 | -2.26 | -0.58 |
| 3 & 1, ytg 1-10 | 4,744 | +5.02 | +5.59 | -0.57 |
| 2 & 4-6, ytg 81-90 | 4,841 | -0.32 | +0.24 | -0.56 |
| 2 & 1, ytg 1-10 | 5,549 | +5.58 | +6.14 | -0.56 |
| 2 & 1, ytg 51-60 | 3,291 | +3.14 | +2.58 | +0.56 |
| 3 & 2-3, ytg 81-90 | 1,897 | -0.89 | -0.34 | -0.55 |
| 4 & 4-6, ytg 1-10 | 3,809 | +3.23 | +2.68 | +0.55 |
| 2 & 4-6, ytg 11-20 | 7,730 | +4.17 | +4.71 | -0.55 |
| 4 & 16+, ytg 91-99 | 1,116 | -3.52 | -2.98 | -0.54 |
| 2 & 2-3, ytg 1-10 | 7,630 | +5.19 | +5.73 | -0.54 |
| 4 & 16+, ytg 71-80 | 2,560 | -2.56 | -2.03 | -0.53 |
| 3 & 1, ytg 81-90 | 1,034 | -0.22 | +0.31 | -0.53 |
| 1 & 7-10, ytg 91-99 | 16,004 | -0.69 | -0.16 | -0.53 |
| 2 & 7-10, ytg 81-90 | 13,101 | -0.72 | -0.19 | -0.53 |
| 4 & 16+, ytg 61-70 | 2,400 | -1.90 | -1.38 | -0.52 |
| 2 & 1, ytg 41-50 | 2,644 | +3.71 | +3.21 | +0.50 |
| 2 & 7-10, ytg 91-99 | 5,700 | -1.39 | -0.88 | -0.50 |
| … 57 more | | | | |

- Yards to goal (one-way, reported only): max |diff| 0.501; 1-10 -0.15, 11-20 -0.30, 21-30 -0.06, 31-40 +0.14, 41-50 +0.22, 51-60 +0.14, 61-70 +0.06, 71-80 +0.04, 81-90 -0.40, 91-99 -0.50.
- Down (one-way, reported only): max |diff| 0.000; 1 +0.00, 2 +0.00, 3 +0.00, 4 +0.00.
- Distance (one-way, reported only): max |diff| 0.059; 1 +0.06, 2-3 -0.01, 4-6 -0.06, 7-10 +0.01, 11-15 +0.04, 16+ -0.02.
- Seconds left in half (tenths of 1,800 s) (one-way, reported only): max |diff| 0.222; 0 -0.18, 1 -0.06, 2 +0.02, 3 +0.07, 4 +0.09, 5 +0.22, 6 +0.10, 7 +0.07, 8 -0.05, 9 -0.21.

Calibration by class (ten equal-count bins of the predicted probability; worst |predicted − observed|): td 0.024; fg 0.050; safety 0.001; none 0.033; opp_td 0.025; opp_fg 0.006; opp_safety 0.001.

Clauses: log loss every season pass; closure FAIL → **FAIL**.

M1 failed closure, so the pre-declared fallback M2 was evaluated (splines of yards to goal and t, down × yards to goal, t × yards to goal), same stalled-clock option.

### M2 (pre-declared fallback): log loss by season (held out)

| Season | EP rows | Model | Binned baseline | Model − baseline | Beats |
|---|---|---|---|---|---|
| 2014 | 137,733 | 1.2387 | 1.3882 | -0.1495 | yes |
| 2015 | 140,969 | 1.2541 | 1.4001 | -0.1460 | yes |
| 2016 | 137,424 | 1.2321 | 1.3843 | -0.1522 | yes |
| 2017 | 136,896 | 1.2396 | 1.3905 | -0.1509 | yes |
| 2018 | 140,087 | 1.2416 | 1.3842 | -0.1427 | yes |
| 2019 | 139,182 | 1.2347 | 1.3802 | -0.1455 | yes |
| 2020 | 88,700 | 1.2387 | 1.3790 | -0.1403 | yes |
| 2021 | 126,276 | 1.2685 | 1.3968 | -0.1283 | yes |
| 2022 | 125,260 | 1.2695 | 1.3943 | -0.1248 | yes |
| 2023 | 131,331 | 1.2586 | 1.3845 | -0.1259 | yes |
| 2024 | 129,169 | 1.2588 | 1.3891 | -0.1303 | yes |
| 2025 | 139,857 | 1.2732 | 1.4007 | -0.1275 | yes |
| pooled | | 1.2507 | 1.3896 | -0.1389 | 12/12 |

By era: 2014–17 1.2412 vs 1.3908; 2018–22 1.2507 vs 1.3872; 2023+ 1.2638 vs 1.3916. Frozen-drive rows (173,351): 1.4567 vs 1.6116.

### M2 (pre-declared fallback): closure (pooled held-out 2014–2025; predicted EP − observed next-score points)

Joint cells (down × distance bucket × yard-line bucket) with ≥ 500 rows: 197; max |diff| 1.317; cells over ±0.25: **39** → FAIL.

| Cell (down & distance, yards to goal) | Rows | Predicted | Observed | Diff |
|---|---|---|---|---|
| 4 & 1, ytg 81-90 | 630 | -0.90 | -2.21 | +1.32 |
| 4 & 4-6, ytg 91-99 | 505 | -2.05 | -2.90 | +0.85 |
| 4 & 2-3, ytg 81-90 | 956 | -1.52 | -2.26 | +0.74 |
| 4 & 16+, ytg 61-70 | 2,400 | -2.00 | -1.38 | -0.62 |
| 2 & 1, ytg 61-70 | 4,367 | +2.23 | +1.64 | +0.58 |
| 4 & 1, ytg 71-80 | 1,440 | -0.59 | -1.11 | +0.52 |
| 4 & 1, ytg 31-40 | 2,171 | +1.53 | +2.04 | -0.51 |
| 4 & 16+, ytg 51-60 | 2,072 | -1.35 | -0.85 | -0.50 |
| 4 & 2-3, ytg 61-70 | 4,803 | -0.88 | -1.37 | +0.48 |
| 4 & 11-15, ytg 91-99 | 855 | -2.67 | -3.15 | +0.47 |
| 4 & 16+, ytg 71-80 | 2,560 | -2.48 | -2.03 | -0.45 |
| 4 & 11-15, ytg 61-70 | 3,724 | -1.84 | -1.39 | -0.45 |
| 1 & 16+, ytg 61-70 | 1,361 | +0.85 | +1.30 | -0.45 |
| 3 & 16+, ytg 41-50 | 2,249 | +0.72 | +0.30 | +0.42 |
| 2 & 4-6, ytg 91-99 | 1,148 | -0.43 | -0.03 | -0.40 |
| 4 & 1, ytg 21-30 | 1,993 | +2.28 | +2.68 | -0.40 |
| 1 & 11-15, ytg 31-40 | 1,117 | +3.26 | +2.87 | +0.39 |
| 4 & 7-10, ytg 91-99 | 1,077 | -2.43 | -2.82 | +0.39 |
| 1 & 11-15, ytg 71-80 | 2,496 | +0.38 | -0.00 | +0.39 |
| 4 & 1, ytg 61-70 | 3,626 | -0.24 | -0.61 | +0.37 |
| 4 & 1, ytg 1-10 | 2,745 | +3.74 | +4.09 | -0.35 |
| 3 & 16+, ytg 91-99 | 1,034 | -2.04 | -2.37 | +0.33 |
| 1 & 16+, ytg 71-80 | 1,430 | +0.26 | +0.59 | -0.33 |
| 4 & 7-10, ytg 61-70 | 6,027 | -1.58 | -1.26 | -0.32 |
| 2 & 1, ytg 51-60 | 3,291 | +2.90 | +2.58 | +0.32 |
| … 14 more | | | | |

- Yards to goal (one-way, reported only): max |diff| 0.090; 1-10 +0.01, 11-20 -0.00, 21-30 -0.02, 31-40 -0.01, 41-50 +0.04, 51-60 -0.02, 61-70 -0.06, 71-80 +0.08, 81-90 -0.09, 91-99 +0.05.
- Down (one-way, reported only): max |diff| 0.000; 1 +0.00, 2 +0.00, 3 +0.00, 4 +0.00.
- Distance (one-way, reported only): max |diff| 0.061; 1 +0.04, 2-3 +0.00, 4-6 -0.05, 7-10 +0.00, 11-15 +0.06, 16+ -0.01.
- Seconds left in half (tenths of 1,800 s) (one-way, reported only): max |diff| 0.096; 0 -0.04, 1 +0.08, 2 +0.01, 3 -0.06, 4 -0.05, 5 +0.10, 6 -0.03, 7 -0.02, 8 -0.02, 9 +0.03.

Calibration by class (ten equal-count bins of the predicted probability; worst |predicted − observed|): td 0.014; fg 0.012; safety 0.001; none 0.009; opp_td 0.010; opp_fg 0.002; opp_safety 0.001.

Clauses: log loss every season pass; closure FAIL → **FAIL**.

M2 rule: M2 replaces M1 only if it passes every clause. M2 does not pass → kept **M1**.

**2026** (reported apart; final fit on 2014–2025): 134,229 EP rows, log loss 1.2882 vs baseline 1.3936; closure cells ≥ 500: 59, max |diff| 0.817, over ±0.25: 30.

## 4. Per-play EP and EPA, and the CFBD PPA cross-check

**Per-play files not written:** STOPPED at the disk floor: per-play EP files: 9.38 GiB free, 0.22 GiB needed, floor 10 GiB

Kept model (M1, option A) refitted on 2014–2025 and applied to 2014–2026; LOSO EP also kept for 2014–2025. Mean EPA over EP rows +0.024.

Agreement with CFBD PPA (correlation only; agreement is not accuracy): EP rows with a PPA 1,407,887 of 1,707,113. Pooled Pearson 0.901, Spearman 0.891 (mean EPA +0.011, mean PPA +0.115).

| Season | Rows | Pearson | Spearman | Mean EPA | Mean PPA |
|---|---|---|---|---|---|
| 2014 | 117,350 | 0.891 | 0.884 | +0.004 | +0.148 |
| 2015 | 119,244 | 0.906 | 0.892 | +0.010 | +0.093 |
| 2016 | 117,588 | 0.905 | 0.892 | +0.023 | +0.108 |
| 2017 | 117,972 | 0.909 | 0.892 | +0.008 | +0.090 |
| 2018 | 111,124 | 0.914 | 0.895 | +0.019 | +0.107 |
| 2019 | 115,213 | 0.911 | 0.895 | +0.019 | +0.107 |
| 2020 | 68,252 | 0.916 | 0.906 | +0.019 | +0.116 |
| 2021 | 97,258 | 0.891 | 0.886 | +0.014 | +0.145 |
| 2022 | 102,932 | 0.885 | 0.884 | -0.015 | +0.111 |
| 2023 | 109,971 | 0.907 | 0.889 | -0.000 | +0.116 |
| 2024 | 108,006 | 0.907 | 0.894 | +0.012 | +0.118 |
| 2025 | 110,529 | 0.893 | 0.890 | +0.011 | +0.118 |
| 2026 | 112,448 | 0.889 | 0.888 | +0.019 | +0.120 |

## 5. Caveats

- **4th down.** The next score after a 4th-down state depends on the decision (punt, field goal, go). M1 and M2 see only down dummies plus shared shapes, so the 4th-down cells carry most of M2's misses. Score margin and timeouts, which drive those decisions, are not in the model by the task's spec.
- **Kneels and spikes before 2022/2025 stay in.** The older CFBD text writes most kneels as plain rushes for a loss (kneel words: 0–11 a season 2014–2021 against 375–1,060 from 2022). Spikes are named mostly in the 2025+ gamebook text. Those rows stay as EP rows in older seasons. They sit mostly at half ends with "none" outcomes, which adds noise there.
- **"No play" penalty rows** repeat the state of the next snap: 2–3.5% of EP rows before 2025, about 5–6% in 2025–2026. They are kept as states per the prereg.
- **Option A** assumes equal time per play inside a frozen drive. 56 regulation frozen drives could not be interpolated and keep the raw clock.
- **Era terms** shift the intercepts and the time slope only. The 2018 and 2023 eras also differ in more than the rule changes they are named for.
- **Numerics.** The first run fitted on a standardised design. M1 converged there, and its pooled log losses equal this run's to 2e-7. M2 did not converge (3,000 lbfgs iterations), so I stopped that run (log `~/macfax-runs/cfb-ep/build_run1_killed.log`). Every fit now uses a centred, whitened design, which has the same optimum, and a non-converged fit raises an error.
- **PPA comparison** is agreement only. CFBD's PPA is its own EP model, with its own play rules and possession conventions.
- **Naming.** The task calls this C4. The registry's `C4.md` is the JARVIS committee model and was not edited.
