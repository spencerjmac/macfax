# C5 CR-4a-3: EP acceptance with a noise-aware closure rule (results)

Branch `audit/cfb-ep3` (from `audit/cfb-ep2`). Pre-registration: `docs/model_status/prereg/C5_ep3_closure.md`, committed before any clustered z or smoothness curve was computed, **labelled post hoc**: the bar was changed after CR-4a and CR-4a-2 failed the fixed ±0.25 rule. No new models: M3 and M4 as CR-4a-2 fitted them (the refitted final models reproduce the stored final EP to 2.4e-7). Built by `python manage.py cfb_ep3_check --enable`. Report JSON: `evidence/C5/ep3_report.json`.

## Answer

**Neither model passes all three clauses, so nothing is kept, no per-play file is written, and the C5 card stays Failed.** The task's "Partial" outcome applies only if a model is kept (as the prereg says).

| Clause | M4 boosted trees | M3 per-down logit |
|---|---|---|
| (a) log loss beats baseline in all 12 seasons | pass | pass |
| (b) closure, drive-clustered z: no cell above 3.5, count above 2.58 ≤ 1.95 + 3 | **fail**: no cell above 3.5 (max z 3.4), but 12 cells above 2.58 against ≤ 4 allowed | **fail**: 8 cells above 3.5 (max 5.7), 17 above 2.58 |
| (c) smoothness at 1st & 10, 3rd & 3, 3rd & 10 | **fail** | pass |

- **Why the models fail, post hoc, descriptive.** M3's closure failure and M4's smoothness failure share one cause, a real spike at the own 25. M4's closure failure is a different thing: 12 cells just over 2.58, scattered over 2nd–4th down and not at the spike.
  - At 1st & 10 and yards-to-goal 75 (the own 25 after a touchback) there are 18,762 plays in 2023–2025, about 13× each neighbouring yard. 97% of them open their drive, and their observed EP is 0.27, against about 1.1 for drive-opening plays at the 74 and 76.
  - M4 fits that spike (EP 0.29 at the 75, 0.96 at the 74, 0.68 at the 76). That gives a 0.67 jump at 1st & 10, so it fails smoothness.
  - M3's curve is smooth and cannot. Its large cells near that spot (ytg 61–90, 7–10 yards) are biased by 0.1–0.2 points, with z up to 5.7.
  - M4 also fails smoothness at 3rd & 3 (a 0.45 jump at 91) and 3rd & 10 (0.34 at 17).
- **Clustering by drive changes almost nothing** (median SE ratio 1.00; game-half clusters give the same counts). The z-test is the same test as iid for these cells, so the failures are not a clustering artefact.
- **4th down is no longer the problem:** none of M3's cells above 3.5 is a 4th-down cell, and M4 has 3 of 12 cells above 2.58 on 4th down, the largest z 3.0 (4th & 2–3 at 61–70).
- **2026 (reported apart):** M4 has 3 cells above 2.58, none above 3.5 (allowed ≤ 3.58); M3 has 9 above 2.58, none above 3.5.
- **Refit check:** the final M3 and M4 refits reproduce the stored CR-4a-2 final EP to 2.4e-7.

**Rulings needed:**
(1) Allow a drive-start (first scrimmage play of the drive) feature, which targets the spike. That is a new model, a third attempt after this post-hoc bar.
(2) Or exclude yards-to-goal 75 from the smoothness check. The prereg did not, so that is a new rule.
(3) Or accept M4 as the working EP model without a pass.


## 1. The three clauses

| | M4 boosted trees | M3 per-down logit |
|---|---|---|
| (a) held-out log loss beats baseline every season | pass (12/12; pooled 1.2424) | pass (12/12; pooled 1.2479) |
| (b) cells with abs z > 3.5 (must be 0) | 0 | 8 |
| (b) cells with abs z > 2.58 (must be ≤ expected + 3) | 12 | 17 |
| (b) of 197 cells: expected by chance 1.95, allowed ≤ 4.95 | | |
| (b) verdict | **FAIL** (count over 2.58) | **FAIL** (max z and count) |
| (c) smoothness (3 situations) | **FAIL** | **pass** |
| All three | **FAIL** | **FAIL** |

Kept: **none**. Per-play files: not written: neither M4 nor M3 passes all three.

## 2. Closure with clustered SEs (2014–2025, held out)

Clusters: 246,917 drives (the rule), 19,957 game-halves (sensitivity). Clustering barely moves the SE: the median SE ratio, clustered over iid, is 1.00 (M4) and 1.00 (M3), and game-half clusters agree. (Likely reason, not checked: a drive seldom puts more than one play into the same down × distance × yard-line cell.) Cells with abs z > 3.5 / > 2.58:

| SE | M4 | M3 |
|---|---|---|
| drive-clustered (the rule) | 0 / 12 | 8 / 17 |
| iid | 0 / 12 | 8 / 19 |
| game-half clusters | 0 / 12 | 8 / 17 |
| fixed ±0.25 (CR-4a-2 rule, for continuity) | 8 cells | 8 cells |

### M3: cells with abs z > 2.58 (drive-clustered)

| Cell (down & distance, yards to goal) | Rows | Predicted | Observed | Diff | SE | z |
|---|---|---|---|---|---|---|
| 1 & 7-10, ytg 71-80 | 127,121 | +0.75 | +0.65 | +0.095 | 0.017 | +5.67 |
| 1 & 7-10, ytg 61-70 | 90,534 | +1.43 | +1.53 | -0.098 | 0.019 | -5.23 |
| 2 & 7-10, ytg 71-80 | 46,085 | +0.11 | -0.02 | +0.131 | 0.027 | +4.88 |
| 1 & 7-10, ytg 81-90 | 37,650 | +0.28 | +0.43 | -0.144 | 0.031 | -4.69 |
| 3 & 7-10, ytg 71-80 | 18,811 | -0.79 | -0.98 | +0.185 | 0.041 | +4.47 |
| 2 & 7-10, ytg 61-70 | 32,884 | +0.74 | +0.87 | -0.126 | 0.031 | -4.05 |
| 2 & 7-10, ytg 81-90 | 13,101 | -0.38 | -0.19 | -0.193 | 0.050 | -3.90 |
| 3 & 7-10, ytg 61-70 | 13,179 | -0.17 | +0.01 | -0.185 | 0.049 | -3.74 |
| 2 & 4-6, ytg 11-20 | 7,730 | +4.57 | +4.71 | -0.140 | 0.041 | -3.43 |
| 2 & 1, ytg 71-80 | 1,816 | +1.27 | +1.69 | -0.420 | 0.127 | -3.30 |
| 3 & 2-3, ytg 41-50 | 5,951 | +2.05 | +1.84 | +0.210 | 0.069 | +3.02 |
| 1 & 16+, ytg 31-40 | 900 | +2.89 | +3.32 | -0.427 | 0.144 | -2.96 |
| 1 & 11-15, ytg 71-80 | 2,496 | +0.33 | -0.00 | +0.336 | 0.115 | +2.92 |
| 2 & 4-6, ytg 21-30 | 8,833 | +3.87 | +4.00 | -0.129 | 0.045 | -2.88 |
| 2 & 1, ytg 1-10 | 5,549 | +6.04 | +6.14 | -0.097 | 0.034 | -2.87 |
| 4 & 2-3, ytg 61-70 **(4th)** | 4,803 | -1.16 | -1.37 | +0.209 | 0.079 | +2.65 |
| 3 & 4-6, ytg 1-10 | 7,018 | +4.25 | +4.14 | +0.112 | 0.044 | +2.58 |

### M4: cells with abs z > 2.58 (drive-clustered)

| Cell (down & distance, yards to goal) | Rows | Predicted | Observed | Diff | SE | z |
|---|---|---|---|---|---|---|
| 3 & 2-3, ytg 41-50 | 5,951 | +2.08 | +1.84 | +0.233 | 0.069 | +3.36 |
| 2 & 2-3, ytg 31-40 | 4,530 | +3.50 | +3.72 | -0.215 | 0.066 | -3.29 |
| 3 & 7-10, ytg 71-80 | 18,811 | -0.84 | -0.98 | +0.134 | 0.041 | +3.24 |
| 2 & 2-3, ytg 71-80 | 4,099 | +0.97 | +1.23 | -0.260 | 0.086 | -3.01 |
| 4 & 2-3, ytg 61-70 **(4th)** | 4,803 | -1.13 | -1.37 | +0.237 | 0.079 | +3.00 |
| 1 & 16+, ytg 31-40 | 900 | +2.92 | +3.32 | -0.400 | 0.144 | -2.78 |
| 2 & 7-10, ytg 71-80 | 46,085 | +0.05 | -0.02 | +0.074 | 0.027 | +2.76 |
| 4 & 1, ytg 81-90 **(4th)** | 630 | -1.64 | -2.21 | +0.572 | 0.208 | +2.74 |
| 3 & 16+, ytg 81-90 | 3,803 | -1.76 | -2.00 | +0.237 | 0.086 | +2.74 |
| 2 & 4-6, ytg 11-20 | 7,730 | +4.60 | +4.71 | -0.109 | 0.041 | -2.69 |
| 4 & 4-6, ytg 31-40 **(4th)** | 3,646 | +0.62 | +0.85 | -0.233 | 0.088 | -2.65 |
| 2 & 1, ytg 71-80 | 1,816 | +1.36 | +1.69 | -0.332 | 0.127 | -2.61 |

### 2026 (final fit on 2014–2025; reported apart, not part of the acceptance)

| Model | Log loss (baseline 1.3936) | Cells ≥ 500 rows | abs z > 3.5 | abs z > 2.58 (allowed ≤) |
|---|---|---|---|---|
| M4 | 1.2669 | 59 | 0 | 3 (3.58) |
| M3 | 1.2722 | 59 | 0 | 9 (3.58) |

## 3. Smoothness (final fits; seconds left in half 1350, era 2023+, not goal-to-go)

Rule: every adjacent step up in EP as yards to goal grows ≤ 0.05 and EP at 99 below EP at the nearest yard; every adjacent step ≤ 0.3 in size.

| Model | Situation | Max rise (at ytg) | Max jump (at ytg) | EP first → last | Pass |
|---|---|---|---|---|---|
| M4 | 1 & 10 | +0.392 (75) | 0.665 (74) | +5.13 → -0.39 | FAIL |
| M4 | 3 & 3 | +0.034 (73) | 0.446 (91) | +4.71 → -1.04 | FAIL |
| M4 | 3 & 10 | +0.141 (75) | 0.342 (17) | +3.65 → -2.18 | FAIL |
| M3 | 1 & 10 | -0.030 (11) | 0.094 (61) | +5.15 → -0.65 | pass |
| M3 | 3 & 3 | -0.049 (98) | 0.090 (59) | +5.11 → -1.74 | pass |
| M3 | 3 & 10 | -0.038 (98) | 0.088 (30) | +3.69 → -2.52 | pass |

Sensitivity (t 0.25; era 2014–17): M4 t 0.25, era 2023+: fail, t 0.75, era 2014-17: fail; M3 t 0.25, era 2023+: pass, t 0.75, era 2014-17: pass.

### The jump at the own 25 (post hoc, descriptive)

1st & 10, seasons 2023–2025. Observed = mean next-score points of plays at that yard line (`ep3_ytg75.py`); models = final fits at the primary state.

| Yards to goal | Plays (2023–25) | Observed | M4 EP | M3 EP |
|---|---|---|---|---|
| 72 | 1,419 | +1.47 | +1.14 | +0.81 |
| 73 | 1,504 | +1.27 | +1.14 | +0.73 |
| 74 | 1,448 | +1.03 | +0.96 | +0.66 |
| 75 | 18,762 | +0.29 | +0.29 | +0.60 |
| 76 | 1,360 | +1.27 | +0.68 | +0.53 |
| 77 | 1,320 | +0.91 | +0.69 | +0.47 |
| 78 | 1,364 | +0.77 | +0.69 | +0.41 |

At yards-to-goal 75 (the own 25 after a touchback) 1st & 10 has 18,762 plays, about 13× its neighbours, and 97% of them are the first scrimmage play of a drive. Their observed EP is +0.27, against +1.08 and +1.12 for drive-opening plays at the 74 and 76. M4 fits this spike (EP +0.29 at the 75, +0.96 at the 74, +0.68 at the 76), which is why it fails smoothness at the 74/75 and 75/76 steps; M3's smooth curve cannot follow it, which is why its large ytg 61–90, 7–10 yard cells carry 0.1–0.2 of systematic bias (over-predicted at 71–80, under-predicted at 61–70 and 81–90).

## 4. Per-play EP and EPA

**Not written: neither model is kept.** The per-play files, with the PPA agreement, remain to be produced once a model is kept (`cfb_ep3_check` writes them from the kept model after a disk-floor check; free disk was 10.9 GiB at the start of this run).

## 5. Caveats

- **Post hoc.** The bar changed after two failures. A pass would have been weak evidence, and the failure here is not caused by the new bar being strict: clustering widened nothing.
- **Smoothness tolerance (+0.05 per yard) and the fixed state** (t 0.75, era 2023+) were set in the prereg before any curve was computed. The sensitivity states give the same pass/fail per model.
- **The failing-cell lists** are post hoc and descriptive. The 75-yard-line diagnosis uses only 2023–2025 and one situation (1st & 10), and its cause (why drive-opening plays at the 75 are worth much less than at the 74 and 76) was not investigated.
- **Clustering.** The drive is the cluster the task specified. Plays in different drives of one half share a next score; the game-half sensitivity captures that and counts the same.
- **Final fits vs held-out.** (b) uses held-out probabilities; (c) uses the final fits (all 12 seasons); the 2026 check uses the final fit.

