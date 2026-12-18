# C5 CR-4a-2: MacFax expected points model, second attempt (results)

Branch `audit/cfb-ep2` (from `audit/cfb-ep`). Pre-registration: `docs/model_status/prereg/C5_ep2.md`, committed before any fit; labelled a second attempt after CR-4a failed closure (`evidence/C5/ep_results.md`). Same data, play rules and stalled-clock option A as CR-4a; same bar. Built by `python manage.py cfb_ep2_build --enable fit|assemble` (`backend/cfb/ep.py`, off by default). Report JSON: `evidence/C5/ep2_report.json`.

## Answer

**No model passes the bar, so nothing is kept and no per-play file is written.**

**Log loss: every model passes.** All four beat the binned baseline in all 12 seasons:

| Model | Pooled held-out log loss |
|---|---|
| M4 boosted trees | **1.2424** |
| M3 per-down logit | 1.2479 |
| M2 | 1.2507 |
| M1 | 1.2621 |
| Binned baseline | 1.3896 |

M1 and M2 reproduce CR-4a to 2e-7.

**Closure: every model fails.**
- M3: 8 of 197 joint cells outside ±0.25, worst 0.43, **none on 4th down**.
- M4: 8 of 197, worst 0.57; 3 on 4th down, all short yardage deep in its own territory:
  - 4th & 1 at own 10–19: +0.57;
  - 4th & 4–6 at own 1–9: +0.48;
  - 4th & 2–3 at own 10–19: +0.32.
- M2 misses 39 cells and M1 82.

**4th down called out.** Fitting each down on its own removes the 4th-down misses: 20 cells under M2, 0 under M3. The trees leave three 4th-and-short cells deep in their own territory. Teams that go for it there are probably trailing late, and score margin is not a feature.

**Noise floor (post hoc, descriptive).** Even a model that was exactly right would be expected to miss about 5 of the 197 cells from sampling noise alone (95% ≤ 9). That counts plays as independent, which flatters the noise. So the cell count alone does not separate M3 and M4 from a perfect model. Their z-scores do:
- M4: Σz² 322 against about 197; 3 cells with |z| > 3 against about 0.5 expected.
- M3: Σz² 549, with 12 cells beyond |z| > 3.

As written, the bar can only be met reliably by something that memorises the cells, which is how the binned baseline passes.

**M4 tuning (nested, two inner season halves).**
- Fold picks were depth 3–6 and 40–173 rounds; the final fit used depth 6 and 43 rounds.
- No pick hit the upper edge. Depth 3, the lower edge, was picked in 2 folds; the prereg's edge rule counted only the upper edge.
- There is no monotone constraint, because scikit-learn refuses one for multiclass. xgboost and lightgbm are not installed, and nothing was installed.

**2026 (final fit on 2014–2025):**

| Model | Log loss (baseline 1.3936) | Cells outside ±0.25, of 59 |
|---|---|---|
| M4 | 1.2669 | 10 |
| M3 | 1.2722 | 17 |
| M2 | 1.2755 | 16 |
| M1 | 1.2882 | 30 |

**Card and evidence.** The EP card is now **C5**, status Failed. C5 was the dropped EP/WP slot; C4 stays JARVIS. CR-4a's evidence moved to `evidence/C5/`.

**Rulings needed:**
- (1) Restate the closure clause in a new pre-registration. It could allow for cell noise (for example a z-limit or a χ² test) or require larger cells.
- (2) Or add game-state features (score margin, timeouts) for 4th-down decisions.
- (3) Or accept M4 as the working EP while it stays unpublished.

## 1. Bar, model by model (held-out LOSO 2014–2025)

| Model | Pooled log loss | Baseline | Seasons beating baseline | Joint cells ≥ 500 | Cells outside ±0.25 | of which 4th down | Worst abs diff | Pass |
|---|---|---|---|---|---|---|---|---|
| M1 linear logit (CR-4a) | 1.2621 | 1.3896 | 12/12 | 197 | 82 | 24 of 55 | 0.913 | fail |
| M2 splines (CR-4a fallback) | 1.2507 | 1.3896 | 12/12 | 197 | 39 | 20 of 55 | 1.317 | fail |
| M3 per-down logit | 1.2479 | 1.3896 | 12/12 | 197 | 8 | 0 of 55 | 0.427 | fail |
| M4 boosted trees | 1.2424 | 1.3896 | 12/12 | 197 | 8 | 3 of 55 | 0.572 | fail |

Kept: **none** (passing: none; among passing models the lowest pooled log loss, a simpler one within 0.001 preferred).
M1 reproduces CR-4a: pooled log loss difference +1.7e-07.
M2 reproduces CR-4a: pooled log loss difference +7.6e-08.

### Log loss by season (model − baseline; negative = better)

| Season | Baseline | M1 | M2 | M3 | M4 |
|---|---|---|---|---|---|
| 2014 | 1.3882 | -0.1379 | -0.1495 | -0.1520 | -0.1573 |
| 2015 | 1.4001 | -0.1355 | -0.1460 | -0.1482 | -0.1542 |
| 2016 | 1.3843 | -0.1404 | -0.1522 | -0.1549 | -0.1613 |
| 2017 | 1.3905 | -0.1395 | -0.1509 | -0.1536 | -0.1595 |
| 2018 | 1.3842 | -0.1306 | -0.1427 | -0.1457 | -0.1505 |
| 2019 | 1.3802 | -0.1330 | -0.1455 | -0.1483 | -0.1541 |
| 2020 | 1.3790 | -0.1278 | -0.1403 | -0.1435 | -0.1496 |
| 2021 | 1.3968 | -0.1187 | -0.1283 | -0.1313 | -0.1374 |
| 2022 | 1.3943 | -0.1153 | -0.1248 | -0.1276 | -0.1331 |
| 2023 | 1.3845 | -0.1147 | -0.1259 | -0.1288 | -0.1313 |
| 2024 | 1.3891 | -0.1185 | -0.1303 | -0.1331 | -0.1382 |
| 2025 | 1.4007 | -0.1153 | -0.1275 | -0.1310 | -0.1373 |

By era (model log loss): M1: 2014–17 1.2525, 2018–22 1.2620, 2023+ 1.2755; M2: 2014–17 1.2412, 2018–22 1.2507, 2023+ 1.2638; M3: 2014–17 1.2386, 2018–22 1.2478, 2023+ 1.2607; M4: 2014–17 1.2328, 2018–22 1.2422, 2023+ 1.2560.

### Failing joint cells by down

| Model | 1st | 2nd | 3rd | 4th |
|---|---|---|---|---|
| M1 | 13 of 30 | 22 of 56 | 23 of 56 | 24 of 55 |
| M2 | 4 of 30 | 7 of 56 | 8 of 56 | 20 of 55 |
| M3 | 3 of 30 | 4 of 56 | 1 of 56 | 0 of 55 |
| M4 | 2 of 30 | 3 of 56 | 0 of 56 | 3 of 55 |

### M1 linear logit (CR-4a): worst cells

| Cell (down & distance, yards to goal) | Rows | Predicted | Observed | Diff |
|---|---|---|---|---|
| 2 & 4-6, ytg 91-99 | 1,148 | -0.94 | -0.03 | -0.91 |
| 2 & 1, ytg 61-70 | 4,367 | +2.44 | +1.64 | +0.79 |
| 1 & 11-15, ytg 91-99 | 808 | -0.98 | -0.20 | -0.78 |
| 3 & 16+, ytg 11-20 | 603 | +3.19 | +2.54 | +0.65 |
| 3 & 4-6, ytg 81-90 | 3,386 | -1.33 | -0.70 | -0.63 |
| 4 & 11-15, ytg 81-90 **(4th)** | 2,327 | -3.00 | -2.37 | -0.63 |
| 3 & 16+, ytg 41-50 | 2,249 | +0.91 | +0.30 | +0.61 |
| 3 & 4-6, ytg 91-99 | 923 | -1.85 | -1.26 | -0.59 |
| 4 & 7-10, ytg 81-90 **(4th)** | 2,499 | -2.85 | -2.26 | -0.58 |
| 3 & 1, ytg 1-10 | 4,744 | +5.02 | +5.59 | -0.57 |
| 2 & 4-6, ytg 81-90 | 4,841 | -0.32 | +0.24 | -0.56 |
| 2 & 1, ytg 1-10 | 5,549 | +5.58 | +6.14 | -0.56 |
| … 70 more | | | | |

4th down outside ±0.25: 4 & 11-15, ytg 81-90 -0.63; 4 & 7-10, ytg 81-90 -0.58; 4 & 4-6, ytg 1-10 +0.55; 4 & 16+, ytg 91-99 -0.54; 4 & 16+, ytg 71-80 -0.53; 4 & 16+, ytg 61-70 -0.52; 4 & 7-10, ytg 1-10 +0.49; 4 & 7-10, ytg 91-99 -0.45; 4 & 16+, ytg 31-40 +0.44; 4 & 16+, ytg 81-90 -0.42; 4 & 1, ytg 81-90 +0.42; 4 & 11-15, ytg 71-80 -0.42; 4 & 11-15, ytg 31-40 +0.41; 4 & 11-15, ytg 61-70 -0.40; 4 & 4-6, ytg 81-90 -0.37; 4 & 2-3, ytg 1-10 +0.37; 4 & 7-10, ytg 31-40 +0.35; 4 & 7-10, ytg 41-50 +0.34; 4 & 2-3, ytg 61-70 +0.33; 4 & 2-3, ytg 21-30 +0.31; 4 & 7-10, ytg 61-70 -0.30; 4 & 16+, ytg 51-60 -0.29; 4 & 2-3, ytg 41-50 +0.29; 4 & 11-15, ytg 91-99 -0.27.

One-way max |diff|: ytg_bucket 0.501, down 0.000, dist_bucket 0.059, t_decile_of_half 0.222.

### M2 splines (CR-4a fallback): worst cells

| Cell (down & distance, yards to goal) | Rows | Predicted | Observed | Diff |
|---|---|---|---|---|
| 4 & 1, ytg 81-90 **(4th)** | 630 | -0.90 | -2.21 | +1.32 |
| 4 & 4-6, ytg 91-99 **(4th)** | 505 | -2.05 | -2.90 | +0.85 |
| 4 & 2-3, ytg 81-90 **(4th)** | 956 | -1.52 | -2.26 | +0.74 |
| 4 & 16+, ytg 61-70 **(4th)** | 2,400 | -2.00 | -1.38 | -0.62 |
| 2 & 1, ytg 61-70 | 4,367 | +2.23 | +1.64 | +0.58 |
| 4 & 1, ytg 71-80 **(4th)** | 1,440 | -0.59 | -1.11 | +0.52 |
| 4 & 1, ytg 31-40 **(4th)** | 2,171 | +1.53 | +2.04 | -0.51 |
| 4 & 16+, ytg 51-60 **(4th)** | 2,072 | -1.35 | -0.85 | -0.50 |
| 4 & 2-3, ytg 61-70 **(4th)** | 4,803 | -0.88 | -1.37 | +0.48 |
| 4 & 11-15, ytg 91-99 **(4th)** | 855 | -2.67 | -3.15 | +0.47 |
| 4 & 16+, ytg 71-80 **(4th)** | 2,560 | -2.48 | -2.03 | -0.45 |
| 4 & 11-15, ytg 61-70 **(4th)** | 3,724 | -1.84 | -1.39 | -0.45 |
| … 27 more | | | | |

4th down outside ±0.25: 4 & 1, ytg 81-90 +1.32; 4 & 4-6, ytg 91-99 +0.85; 4 & 2-3, ytg 81-90 +0.74; 4 & 16+, ytg 61-70 -0.62; 4 & 1, ytg 71-80 +0.52; 4 & 1, ytg 31-40 -0.51; 4 & 16+, ytg 51-60 -0.50; 4 & 2-3, ytg 61-70 +0.48; 4 & 11-15, ytg 91-99 +0.47; 4 & 16+, ytg 71-80 -0.45; 4 & 11-15, ytg 61-70 -0.45; 4 & 1, ytg 21-30 -0.40; 4 & 7-10, ytg 91-99 +0.39; 4 & 1, ytg 61-70 +0.37; 4 & 1, ytg 1-10 -0.35; 4 & 7-10, ytg 61-70 -0.32; 4 & 11-15, ytg 51-60 -0.31; 4 & 4-6, ytg 1-10 +0.30; 4 & 2-3, ytg 71-80 +0.30; 4 & 4-6, ytg 81-90 +0.25.

One-way max |diff|: ytg_bucket 0.090, down 0.000, dist_bucket 0.061, t_decile_of_half 0.096.

### M3 per-down logit: worst cells

| Cell (down & distance, yards to goal) | Rows | Predicted | Observed | Diff |
|---|---|---|---|---|
| 1 & 16+, ytg 31-40 | 900 | +2.89 | +3.32 | -0.43 |
| 2 & 1, ytg 71-80 | 1,816 | +1.27 | +1.69 | -0.42 |
| 2 & 16+, ytg 11-20 | 570 | +3.33 | +3.71 | -0.37 |
| 3 & 1, ytg 81-90 | 1,034 | -0.06 | +0.31 | -0.37 |
| 1 & 11-15, ytg 71-80 | 2,496 | +0.33 | -0.00 | +0.34 |
| 1 & 16+, ytg 61-70 | 1,361 | +0.97 | +1.30 | -0.33 |
| 2 & 16+, ytg 91-99 | 912 | -1.26 | -1.56 | +0.30 |
| 2 & 1, ytg 11-20 | 1,548 | +5.17 | +4.89 | +0.28 |

One-way max |diff|: ytg_bucket 0.096, down 0.000, dist_bucket 0.037, t_decile_of_half 0.102.

### M4 boosted trees: worst cells

| Cell (down & distance, yards to goal) | Rows | Predicted | Observed | Diff |
|---|---|---|---|---|
| 4 & 1, ytg 81-90 **(4th)** | 630 | -1.64 | -2.21 | +0.57 |
| 4 & 4-6, ytg 91-99 **(4th)** | 505 | -2.41 | -2.90 | +0.48 |
| 1 & 16+, ytg 31-40 | 900 | +2.92 | +3.32 | -0.40 |
| 1 & 11-15, ytg 91-99 | 808 | -0.54 | -0.20 | -0.34 |
| 2 & 1, ytg 71-80 | 1,816 | +1.36 | +1.69 | -0.33 |
| 4 & 2-3, ytg 81-90 **(4th)** | 956 | -1.94 | -2.26 | +0.32 |
| 2 & 16+, ytg 11-20 | 570 | +3.40 | +3.71 | -0.30 |
| 2 & 2-3, ytg 71-80 | 4,099 | +0.97 | +1.23 | -0.26 |

4th down outside ±0.25: 4 & 1, ytg 81-90 +0.57; 4 & 4-6, ytg 91-99 +0.48; 4 & 2-3, ytg 81-90 +0.32.

One-way max |diff|: ytg_bucket 0.052, down 0.024, dist_bucket 0.040, t_decile_of_half 0.034.

### Noise floor of the closure clause (post hoc, descriptive)

If a model's EP were exactly right in every cell, sampling noise alone would still move each cell's observed mean by about SD/√n (0.016–0.242 across the 197 cells; 35 cells have SE > 0.125). Expected cells outside ±0.25 for such a model: **5.1** (simulated median 5, 95th percentile 9, 99th 11). This treats plays as independent; plays of one drive share a next score, so the true noise is larger. The binned baseline passes (worst 0.011, CR-4a) because its held-out cell means come from 11 of the same 12 seasons, so pooled over folds they nearly reproduce each cell's own mean.

| Model | Cells abs z > 2 (noise ≈ 9) | Cells abs z > 3 (noise ≈ 0.5) | Σ z² over 197 cells (noise ≈ 197) | Failing cells' z |
|---|---|---|---|---|
| M3 | 37 | 12 | 549 | +2.9, -3.0, -2.2, +3.0, -3.3, -2.6, +1.7, -2.1 |
| M4 | 27 | 3 | 322 | -1.7, -2.8, -2.6, -3.0, -2.1, +2.7, +1.8, +2.2 |

z = (predicted − observed) / (SD/√n) per cell.

## 2. M4 tuning (nested LOSO)

Grid: depth {3, 4, 5, 6, 8}, rounds 1–250, learning rate 0.1, min_samples_leaf 100 (scikit-learn HistGradientBoosting; no monotone constraint: not supported for multiclass). Widened: False. Folds with an edge pick: 0 of 12 (the prereg widens once at ≥ 6).

| Held out | Depth | Rounds | Inner log loss | Best rounds by depth |
|---|---|---|---|---|
| 2014 | 5 | 52 | 1.24095 | d3: 189 (1.2418), d4: 80 (1.2422), d5: 52 (1.2409), d6: 42 (1.2414), d8: 31 (1.2447) |
| 2015 | 4 | 103 | 1.24029 | d3: 181 (1.2410), d4: 103 (1.2403), d5: 52 (1.2428), d6: 46 (1.2422), d8: 33 (1.2445) |
| 2016 | 4 | 91 | 1.24371 | d3: 181 (1.2446), d4: 91 (1.2437), d5: 54 (1.2470), d6: 41 (1.2451), d8: 33 (1.2471) |
| 2017 | 5 | 53 | 1.24394 | d3: 155 (1.2459), d4: 82 (1.2450), d5: 53 (1.2439), d6: 44 (1.2456), d8: 33 (1.2476) |
| 2018 | 3 | 151 | 1.24340 | d3: 151 (1.2434), d4: 79 (1.2444), d5: 60 (1.2444), d6: 42 (1.2457), d8: 33 (1.2469) |
| 2019 | 3 | 173 | 1.24310 | d3: 173 (1.2431), d4: 80 (1.2440), d5: 56 (1.2448), d6: 42 (1.2442), d8: 32 (1.2460) |
| 2020 | 4 | 80 | 1.24332 | d3: 173 (1.2445), d4: 80 (1.2433), d5: 56 (1.2451), d6: 42 (1.2447), d8: 33 (1.2453) |
| 2021 | 6 | 40 | 1.24204 | d3: 148 (1.2431), d4: 80 (1.2442), d5: 46 (1.2428), d6: 40 (1.2420), d8: 33 (1.2435) |
| 2022 | 5 | 48 | 1.24007 | d3: 123 (1.2434), d4: 76 (1.2420), d5: 48 (1.2401), d6: 40 (1.2444), d8: 32 (1.2450) |
| 2023 | 4 | 81 | 1.23952 | d3: 165 (1.2418), d4: 81 (1.2395), d5: 51 (1.2422), d6: 44 (1.2427), d8: 35 (1.2448) |
| 2024 | 4 | 87 | 1.24222 | d3: 170 (1.2429), d4: 87 (1.2422), d5: 56 (1.2439), d6: 41 (1.2439), d8: 32 (1.2460) |
| 2025 | 5 | 52 | 1.24051 | d3: 173 (1.2412), d4: 85 (1.2411), d5: 52 (1.2405), d6: 43 (1.2413), d8: 33 (1.2447) |
| final | 6 | 43 | 1.24201 | d3: 173 (1.2424), d4: 81 (1.2433), d5: 57 (1.2421), d6: 43 (1.2420), d8: 34 (1.2452) |

## 3. 2026 (final fit on 2014–2025)

Baseline log loss 1.3936.

| Model | Log loss | Closure cells ≥ 500 | Outside ±0.25 | Worst abs diff |
|---|---|---|---|---|
| M1 | 1.2882 | 59 | 30 | 0.817 |
| M2 | 1.2755 | 59 | 16 | 0.623 |
| M3 | 1.2722 | 59 | 17 | 0.636 |
| M4 | 1.2669 | 59 | 10 | 0.603 |

## 4. Per-play EP and EPA

**not written: no model passes the bar.**

## 5. Caveats

- **Not independent.** This is a second attempt on the same seasons, and M3 and M4 were designed after seeing CR-4a's failing cells. The noise-floor analysis was done after the results and decides nothing.
- **Correlated plays.** The noise floor treats plays as independent. All plays of a drive share one next score, so the true per-cell noise is larger, and a perfect model would miss more cells than 5.
- **M4's tuning** uses two inner folds of alternate seasons, each fit on about half of the training seasons. That may pull the picked round count low. The inner log-loss surface is flat across depths: best log loss per depth within about 0.004 of each other in every fold.
- **M4 is scikit-learn HistGradientBoosting**, not xgboost as nflfastR uses. It has the same features as M3's raw inputs plus down, with no monotone constraint and no weights.
- **M3** uses linear yards-to-goal × log-distance interactions inside each down, without a tensor spline. It is unpenalised, and every fit converged.
- **2026** has only 59 cells with ≥ 500 rows and is one partial season; its cell noise is larger.
- **Runtime.** The M4 nested run took about 90 min across two processes. M1–M3 took 37 min.
