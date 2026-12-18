# C1 ERA-1: how team strength carries over between seasons, by era

Descriptive; no model or constant changed; branch `audit/cfb-era` (from main `afff6a5`); local DB read-only; CFBD cache only (**0 CFBD requests**). Harness `evidence/C1/era1/era1_run.py` (runs the CR-2a harness unchanged, then ratings, regressions and Q5), this file from `era1_render.py`; one row per unit in `era1/era1_units.csv`. Unit = FBS team-season S whose team was also FBS in S−1 (1,562 rows: A 770, B 389, C 403). Eras by season S: **A** 2015-2020 (pre-portal), **B** 2021-2023 (portal + NIL), **C** 2024-2026. OLS with team-clustered SEs; ± is one SE. Coefficients are in rating points (points of margin vs an average FBS team); returning / transfer shares are fractions (0 to 1), reported per +0.10 and per era SD.

**Ratings.** *Working* = final rating of the current working model (MC + R, CR-2a MC full-sample constants w [0.7, 0, 0.1, 0.2], κ 1.0, k 4, c 0.9, plus γ 1.5 × recruiting z), run as a chain with the model's **own** finals fed forward from 2014. *Season-only* (check) = a fit of that season's games with no carry-over prior (κ 0, shrink λ 0.5 toward 0): it separates real carry-over from what the prior puts into the working finals. The two rate the same teams (season correlation 0.96-0.98, except 2020: 0.84, a short season). Season-only ratings carry sampling noise (about 13 games per team), which lowers their slopes in every era alike. **2026 is partial**: 902 games through 2026-12-12, no bowls or playoff; its 'final' rating is as of that date.

**Flags respected.** 2021 stale rosters (CFBD lists movers on old and new team): CR-2b-1 already drops portal-confirmed stale entries; here the 7 teams still carrying ≥ 5% of last-season yards on a player also on another roster are dropped from every roster-feature regression (Q2-Q4), and era B is also shown **without 2021**. Defensive shares do not exist for S = 2015-2016 (CFBD 2014-2015 box scores have no defensive category): era A's defense / total regressions use 2017-2020 (n 515); offense uses 2015-2020.

## Answers

**1. Does strength persist less now? No.** Rating S on rating S−1: working-model slope **0.882 ± 0.020** (A), **0.859 ± 0.021** (B), **0.882 ± 0.020** (C); era differences B−A -0.023 ± 0.030, C−A +0.000 ± 0.024: nothing. The prior-free check says the same (0.70, 0.71, 0.74; C−A +0.038 ± 0.036). Year-to-year volatility is also unchanged (SD of the rating change 6.9 / 6.3 / 6.7). A team's strength carries over about as much now as in 2015-2019; the dips are in the COVID years only (season-only slope 0.56 in 2020, 0.65 in 2021).

**2. Retention matters, but about half as much per unit of returning share as before the portal.** At a given S−1 rating, +0.10 of returning production (offense and defense, total) goes with **+2.28 ± 0.23** rating points in 2017-2020, **+0.91 ± 0.21** in 2021-2023 and **+0.85 ± 0.19** in 2024-2026 (drop A→B -1.36 ± 0.29, A→C -1.43 ± 0.30; B vs C no difference). Mean returning share is 0.61 (A), 0.62 (B), 0.43 (C); a one-SD swing in returning share is worth about 2.8 points in 2017-2020 and 1.4 in 2021-2026. Era B's drop in the coefficient is not just 2021: without it, B is still about half of A's (Q2 table). Offense carried the effect before (+1.14 ± 0.13 per +0.10, 2015-2020); in 2024-2026 it is **defense** (+1.00 ± 0.19) while offense is +0.34 ± 0.15. **Returning starting QB:** alone it is worth +2.70 ± 0.55 / +1.50 ± 0.62 / +0.78 ± 0.65 points (A / B / C), but with total returning share in the model it adds nothing (-0.06 ± 0.78 / -0.22 ± 0.73 / -1.31 ± 0.80): the QB effect is largely part of the returning-share effect. **Incoming transfer QB with starting experience** (B, C; n = 75 and 104 teams): +1.28 ± 0.79 (B) and +1.50 ± 0.99 (C) beyond the returning-QB flag: positive, 1.6 SE and 1.5 SE, so suggestive only. The clearest case is a team that **lost** its starter: with an experienced transfer QB it ends +2.4 ± 1.0 (B) and +1.6 ± 0.9 (C) points better than one without, roughly level with a team that kept its starter.

**3. Transfers in help and transfers out hurt, about equally in both portal eras; the flows are twice as big since 2024.** Holding S−1 rating, +0.10 of incoming transfer production (their production at the old team, as a share of the new team's own S−1 total) goes with **+0.92 ± 0.24** points in 2021-2023 and **+1.30 ± 0.18** in 2024-2026; +0.10 of own production lost to transfer / departure goes with **-0.62 ± 0.33** and **-1.06 ± 0.21** (both terms in one model). The era-C minus era-B differences are inside 1 SE (tin +0.30 ± 0.28, tout -0.25 ± 0.41). Both flows are much bigger now (mean transfers-in share 0.12 → 0.22; out 0.13 → 0.24), so the portal now accounts for much of the year-to-year change. Caution: the transfers-out share and the returning share overlap (what leaves is not returning); with returning share in the model the tout coefficient flips sign (+0.51 ± 0.37 in B, -0.23 ± 0.27 in C) while tin stays positive (+1.01 ± 0.23, +1.45 ± 0.17). Read 'tin matters; tout is mostly what returning share already says'. By side: in 2021-2023 the effect is defensive (tin def, tout def); in 2024-2026 incoming offensive and defensive transfers both help, and outgoing defense hurts most (table below).

**4. Recruiting classes predict rating gains by about the same amount in every era.** One SD of the 4-class recruiting average (z) goes with **+3.52 ± 0.41** (A), **+3.36 ± 0.47** (B), **+3.98 ± 0.53** (C) points of rating change at a given S−1 rating; era differences ≤ 1 SE (B−A -0.15 ± 0.55, C−A +0.46 ± 0.59). With returning share in the model it is still +2.88 ± 0.50 / +3.42 ± 0.50 / +3.79 ± 0.51. On the prior-free ratings the portal-era effect is a little larger (A +3.41 ± 0.46, B +4.62 ± 0.50, C +4.99 ± 0.56; C−A +1.58 ± 0.68, 2.3 SE). The working-model figure includes a small mechanical part (the R term puts about 0.35 points per SD into the finals); the check shows the effect is not an artefact of it. Nothing here shows recruiting mattering less in 2024-2026, so the CR-2b-3 fade (2024-2025) is not a change in the underlying relation; by season the effect is 4.3 (2024), 3.0 (2025), 4.7 (2026).

**5. (Exploratory) Fitting the prior on 2021+ seasons only does not beat fitting on all earlier seasons.** Walk-forward 2023-2026, FBS-v-FBS MAE 12.332 (2021+ fit) vs 12.351 (all earlier): -0.019 ± 0.021; 2023-2025 only -0.004 ± 0.024. In weeks 0-2 (n 385) the 2021+ fit is -0.18 ± 0.10 (1.8 SE), mostly from 2026 (-0.47 ± 0.21, 100 games). Both fits pick similar constants (κ 0.6-0.7, lags 1 and 3/4, γ 4-6). The 2021+ fit rests on 2-5 seasons.

**What this says together.** The carry-over of strength has not changed; what changed is **how** it carries over: fewer players return (0.61 → 0.43), returning share predicts the change about half as strongly per unit, and the portal flows that replace the lost production now explain part of the change. Recruiting keeps its effect. None of this is a causal claim: all coefficients are associations, and several (returning share, transfers out) are correlated with each other and with the S−1 rating.

## Q1 Carry-over: rating S on rating S−1

| era | ratings | n | slope ± SE | intercept | R² | SD of rating S−1 | residual SD |
|---|---|---|---|---|---|---|---|
| 2015-2020 (pre-portal) | working | 770 | 0.882 ± 0.020 | +0.02 ± 0.21 | 0.752 | 13.34 | 6.76 |
| 2015-2020 (pre-portal) | season-only | 770 | 0.702 ± 0.030 | +0.04 ± 0.31 | 0.503 | 12.80 | 8.94 |
| 2021-2023 (portal + NIL) | working | 389 | 0.859 ± 0.021 | +0.17 ± 0.28 | 0.788 | 13.51 | 6.04 |
| 2021-2023 (portal + NIL) | season-only | 389 | 0.712 ± 0.034 | +0.10 ± 0.43 | 0.514 | 11.89 | 8.25 |
| 2024-2026 | working | 403 | 0.882 ± 0.020 | +0.23 ± 0.26 | 0.767 | 13.47 | 6.57 |
| 2024-2026 | season-only | 403 | 0.739 ± 0.033 | +0.19 ± 0.36 | 0.539 | 12.44 | 8.53 |

| ratings | A without 2020 | B without 2021 | B − A | C − A | C − B |
|---|---|---|---|---|---|
| working | 0.874 ± 0.022 | 0.876 ± 0.025 | -0.023 ± 0.030 | +0.000 ± 0.024 | +0.023 ± 0.030 |
| season-only | 0.733 ± 0.032 | 0.744 ± 0.036 | +0.011 ± 0.038 | +0.038 ± 0.036 | +0.027 ± 0.040 |

By season S (slope ± SE): working 2015 0.87 ± 0.04; 2016 0.85 ± 0.04; 2017 0.88 ± 0.05; 2018 0.86 ± 0.04; 2019 0.92 ± 0.05; 2020 0.92 ± 0.04; 2021 0.83 ± 0.04; 2022 0.84 ± 0.03; 2023 0.92 ± 0.04; 2024 0.86 ± 0.04; 2025 0.90 ± 0.04; 2026 0.88 ± 0.04. Season-only 2015 0.73; 2016 0.71; 2017 0.75; 2018 0.70; 2019 0.79; 2020 0.56; 2021 0.65; 2022 0.71; 2023 0.78; 2024 0.73; 2025 0.78; 2026 0.71.

Volatility of the rating change S − (S−1): working SD 6.93 / 6.32 / 6.75, mean |change| 5.51 / 5.12 / 5.36; season-only SD 9.71 / 8.92 / 9.10 (A / B / C). Working slopes (about 0.88) exceed the season-only ones (about 0.72) partly because the working finals contain the prior (weight k/(k+games) ≈ 0.2-0.25) and partly because season-only ratings are noisier; the era comparison is what matters, and it is flat in both.

## Q2 Retention: change in rating vs returning share, controlling for rating S−1

Regression of (rating S − rating S−1) on rating S−1 and the feature. Coefficient shown per **+0.10** of share, and per era SD of the feature. A: ret_off 2015-2020, ret_def / ret_all 2017-2020 (no defensive box before 2016 seasons).

**Working-model ratings (headline)**

| feature | era | n | Δ rating per +0.10 ± SE | per era SD (pts) | era SD | |z| |
|---|---|---|---|---|---|---|
| ret_off | 2015-2020 (pre-portal) | 770 | +1.14 ± 0.13 | +2.16 | 0.191 | 8.7 |
| ret_off | 2021-2023 (portal + NIL) | 381 | +0.67 ± 0.15 | +1.40 | 0.209 | 4.6 |
| ret_off | 2024-2026 | 403 | +0.34 ± 0.15 | +0.74 | 0.218 | 2.3 |
| ret_def | 2015-2020 (pre-portal) | 515 | +1.35 ± 0.21 | +1.94 | 0.144 | 6.5 |
| ret_def | 2021-2023 (portal + NIL) | 381 | +0.56 ± 0.19 | +0.90 | 0.161 | 2.9 |
| ret_def | 2024-2026 | 403 | +1.00 ± 0.19 | +1.68 | 0.169 | 5.2 |
| ret_all | 2015-2020 (pre-portal) | 515 | +2.28 ± 0.23 | +2.84 | 0.125 | 9.8 |
| ret_all | 2021-2023 (portal + NIL) | 381 | +0.91 ± 0.21 | +1.41 | 0.155 | 4.4 |
| ret_all | 2024-2026 | 403 | +0.85 ± 0.19 | +1.37 | 0.162 | 4.4 |

**Season-only ratings (check)**

| feature | era | n | Δ rating per +0.10 ± SE | per era SD (pts) | era SD | |z| |
|---|---|---|---|---|---|---|
| ret_off | 2015-2020 (pre-portal) | 770 | +1.38 ± 0.18 | +2.63 | 0.191 | 7.9 |
| ret_off | 2021-2023 (portal + NIL) | 381 | +0.64 ± 0.19 | +1.34 | 0.209 | 3.4 |
| ret_off | 2024-2026 | 403 | +0.40 ± 0.19 | +0.88 | 0.218 | 2.1 |
| ret_def | 2015-2020 (pre-portal) | 515 | +1.68 ± 0.28 | +2.42 | 0.144 | 6.0 |
| ret_def | 2021-2023 (portal + NIL) | 381 | +0.49 ± 0.26 | +0.79 | 0.161 | 1.9 |
| ret_def | 2024-2026 | 403 | +1.36 ± 0.25 | +2.29 | 0.169 | 5.4 |
| ret_all | 2015-2020 (pre-portal) | 515 | +2.81 ± 0.31 | +3.51 | 0.125 | 9.1 |
| ret_all | 2021-2023 (portal + NIL) | 381 | +0.85 ± 0.27 | +1.32 | 0.155 | 3.2 |
| ret_all | 2024-2026 | 403 | +1.10 ± 0.25 | +1.78 | 0.162 | 4.4 |

**Era differences in the returning-share coefficient** (per +0.10; era e1 minus e2; same controls; team-clustered). Working ratings:

| feature | B−A | C−A | C−B | B−A (season-only) | C−A (season-only) | C−B (season-only) |
|---|---|---|---|---|---|---|
| ret_all | -1.36 ± 0.29 | -1.43 ± 0.30 | -0.07 ± 0.29 | -1.96 ± 0.39 | -1.71 ± 0.39 | +0.25 ± 0.38 |
| ret_off | -0.47 ± 0.19 | -0.80 ± 0.19 | -0.33 ± 0.21 | -0.73 ± 0.25 | -0.98 ± 0.24 | -0.24 ± 0.27 |
| ret_def | -0.79 ± 0.27 | -0.35 ± 0.27 | +0.44 ± 0.27 | -1.19 ± 0.37 | -0.33 ± 0.37 | +0.86 ± 0.37 |

Without the two COVID-affected years (A = 2017-2019, B = 2022-2023): total returning share per +0.10 is +2.73 (A), +1.34 (B), +0.85 (C); B−A -1.39 ± 0.42, C−A -1.89 ± 0.35. Era B without 2021 alone: +1.34 ± 0.31 per +0.10 (with 2021: +0.91 ± 0.21). 2021 is the weakest year for this relation (extra eligibility year, stale rosters).

**Returning starting QB** (1 = last year's pass-attempts leader is on the S roster; transfer QB = an S roster member who led another team's S−1 passers with ≥ 50 attempts, 2021+). Coefficients in rating points.

| era | ret QB (alone) | ret QB (+ ret_all) | ret_all per +0.10 in that model | ret QB (with transfer QB) | transfer QB | n |
|---|---|---|---|---|---|---|
| 2015-2020 (pre-portal) | +2.70 ± 0.55 | -0.06 ± 0.78 | +2.29 ± 0.30 | – | – | 770 |
| 2021-2023 (portal + NIL) | +1.50 ± 0.62 | -0.22 ± 0.73 | +0.95 ± 0.25 | +1.77 ± 0.64 | +1.28 ± 0.79 | 381 |
| 2024-2026 | +0.78 ± 0.65 | -1.31 ± 0.80 | +1.09 ± 0.24 | +1.20 ± 0.68 | +1.50 ± 0.99 | 403 |

Cells (2021+; residual = mean of (Δ rating − fit on rating S−1) in the cell; SE of the cell mean):

| era | cell | n | mean Δ rating | mean residual ± SE | mean rating S−1 | flag |
|---|---|---|---|---|---|---|
| 2021-2023 (portal + NIL) | starter returns, no transfer QB | 193 | +0.83 | +0.73 ± 0.42 | +0.2 |  |
| 2021-2023 (portal + NIL) | starter returns + transfer QB | 23 | +0.45 | -0.01 ± 1.01 | -2.4 | small (n < 30) |
| 2021-2023 (portal + NIL) | starter gone, no transfer QB | 113 | -1.56 | -1.62 ± 0.58 | +0.4 |  |
| 2021-2023 (portal + NIL) | starter gone + transfer QB | 52 | +1.01 | +0.82 ± 0.85 | -0.5 |  |
| 2024-2026 | starter returns, no transfer QB | 145 | +0.66 | +0.42 ± 0.50 | -0.1 |  |
| 2024-2026 | starter returns + transfer QB | 14 | +1.12 | +1.02 ± 2.21 | +1.2 | small (n < 30) |
| 2024-2026 | starter gone, no transfer QB | 154 | -0.36 | -0.91 ± 0.52 | -2.7 |  |
| 2024-2026 | starter gone + transfer QB | 90 | +0.43 | +0.73 ± 0.76 | +4.5 |  |

Teams with a transfer QB who is a returning-starter team too (n 23 and 14) are few and have unusually low S−1 ratings in B (−2.4), so that cell is not interpreted. The transfer-QB flag counts anyone who led his old team's passers with ≥ 50 attempts, including FCS teams only seen in games against FBS opponents.

## Q3 Portal (2021+): transfers in and out

tin = the incoming players' S−1 production at their old teams (mean of the six categories, as a share of the new team's own S−1 total); tout = share of the team's own S−1 production that left (id- or portal-confirmed). Coefficients per +0.10 of share, rating points.

| ratings | era | n | tin alone | tout alone | tin (both) | tout (both) | tin (+ret) | tout (+ret) | ret_all (+tin, tout) |
|---|---|---|---|---|---|---|---|---|---|
| working | 2021-2023 (portal + NIL) | 381 | +0.77 ± 0.23 | -0.29 ± 0.33 | +0.92 ± 0.24 | -0.62 ± 0.33 | +1.01 ± 0.23 | +0.51 ± 0.37 | +1.30 ± 0.22 |
| working | 2024-2026 | 403 | +1.07 ± 0.17 | -0.53 ± 0.22 | +1.30 ± 0.18 | -1.06 ± 0.21 | +1.45 ± 0.17 | -0.23 ± 0.27 | +1.26 ± 0.22 |
| working | 2021-2026 | 784 |  |  | +1.14 ± 0.14 | -0.87 ± 0.15 |  |  |  |
| season-only | 2021-2023 (portal + NIL) | 381 | +1.24 ± 0.28 | -0.45 ± 0.46 | +1.44 ± 0.30 | -0.93 ± 0.45 | +1.56 ± 0.29 | +0.12 ± 0.53 | +1.19 ± 0.31 |
| season-only | 2024-2026 | 403 | +1.45 ± 0.21 | -0.86 ± 0.30 | +1.73 ± 0.22 | -1.47 ± 0.28 | +1.89 ± 0.21 | -0.46 ± 0.37 | +1.50 ± 0.29 |
| season-only | 2021-2026 | 784 |  |  | +1.59 ± 0.17 | -1.25 ± 0.21 |  |  |  |

Offense / defense split (both flows in one model, working ratings): 2021-2023 (portal + NIL): tin off +0.15 ± 0.14, tin def +1.31 ± 0.32, tout off -0.13 ± 0.22, tout def -0.83 ± 0.36; 2024-2026: tin off +0.60 ± 0.16, tin def +0.72 ± 0.23, tout off -0.33 ± 0.16, tout def -0.91 ± 0.25.

Era B without 2021 (both flows, working): tin +1.06 ± 0.34, tout -0.78 ± 0.38. Mean flows: tin 0.12 / 0.22, tout 0.13 / 0.24 (B / C); mean players in per team 6.4 → 13.3, out 8.3 → 14.8 (B → C). Transfers in rest on id-detected movers only (portal rows carry no ids); transfers out add portal-listed departures matched by name (8-12% of FBS portal rows unmatched, CR-2b-1).

## Q4 Recruiting: change in rating vs the 4-class recruiting z

| ratings | era | n | per SD of z ± SE | R² | per SD (+ ret_all) | ret_all per +0.10 (same model) | n (+ret) |
|---|---|---|---|---|---|---|---|
| working | 2015-2020 (pre-portal) | 770 | +3.52 ± 0.41 | 0.144 | +2.88 ± 0.50 | +2.07 ± 0.22 | 515 |
| working | 2021-2023 (portal + NIL) | 382 | +3.36 ± 0.47 | 0.199 | +3.42 ± 0.50 | +0.94 ± 0.19 | 381 |
| working | 2024-2026 | 403 | +3.98 ± 0.53 | 0.169 | +3.79 ± 0.51 | +0.72 ± 0.19 | 403 |
| season-only | 2015-2020 (pre-portal) | 770 | +3.41 ± 0.46 | 0.218 | +2.69 ± 0.56 | +2.62 ± 0.31 | 515 |
| season-only | 2021-2023 (portal + NIL) | 382 | +4.62 ± 0.50 | 0.321 | +4.79 ± 0.53 | +1.05 ± 0.24 | 381 |
| season-only | 2024-2026 | 403 | +4.99 ± 0.56 | 0.267 | +4.74 ± 0.55 | +0.84 ± 0.24 | 403 |

Era differences per SD: working B−A -0.15 ± 0.55, C−A +0.46 ± 0.59, C−B +0.61 ± 0.65; season-only +1.21 ± 0.63, +1.58 ± 0.68, +0.37 ± 0.67. Without 2020 (A = 2015-2019): +3.61 ± 0.48; B without 2021: +4.11 ± 0.57.

By season S (per SD ± SE), working: 2015 +3.66 ± 0.90; 2016 +3.46 ± 0.90; 2017 +4.50 ± 1.06; 2018 +2.44 ± 0.97; 2019 +3.97 ± 0.96; 2020 +3.08 ± 0.92; 2021 +1.37 ± 0.91; 2022 +4.04 ± 0.86; 2023 +4.12 ± 0.71; 2024 +4.32 ± 1.06; 2025 +3.01 ± 0.89; 2026 +4.67 ± 0.79.

## Q5 (exploratory, no bar) Walk-forward 2023-2026: prior constants fit on 2021+ vs all seasons

For each test season the MC + R prior constants (lag weights step 0.2, κ, new-coach c, fade k, recruiting γ) are the argmin of pooled FBS-v-FBS MAE over the fit seasons: **all** = every counted season before it (2014-2019, 2021-); **2021+** = only counted seasons from 2021 before it (2 seasons for 2023, 3, 4, 5 for 2026). A joint grid (not the CR-2a / CR-2b-3 grids): κ {0.5…1.15}, c {0.5, 0.7, 0.9, 1.0}, k {2…8}, γ {0…6}; the grid's evaluation matches the solver (max difference 6.5e-07). MC and R (CR-2b-3, one γ) are the fixed-constant references from the earlier reports.

| test | n | MC | R (CR-2b-3) | fit on all | fit on 2021+ | 2021+ − all | bias all | bias 2021+ |
|---|---|---|---|---|---|---|---|---|
| 2023 | 792 | 12.796 | 12.743 | 12.579 | 12.526 | -0.053 ± 0.037 | -0.07 | -0.01 |
| 2024 | 798 | 12.591 | 12.590 | 12.516 | 12.532 | +0.016 ± 0.034 | -0.27 | -0.17 |
| 2025 | 808 | 12.216 | 12.227 | 12.175 | 12.200 | +0.025 ± 0.052 | -0.18 | -0.07 |
| 2026 (partial) | 775 | 12.247 | 12.192 | 12.129 | 12.065 | -0.064 ± 0.045 | +0.30 | +0.24 |
| 2023-2025 | 2398 | 12.533 | 12.518 | 12.422 | 12.418 | -0.004 ± 0.024 | -0.17 | -0.08 |
| 2023-2026 | 3173 | 12.463 | 12.439 | 12.351 | 12.332 | -0.019 ± 0.021 | -0.06 | -0.00 |

Weeks 0-2 only:

| test | n | MC | R (CR-2b-3) | fit on all | fit on 2021+ | 2021+ − all | bias all | bias 2021+ |
|---|---|---|---|---|---|---|---|---|
| 2023 | 99 | 12.576 | 12.233 | 11.866 | 11.718 | -0.148 ± 0.178 | -3.09 | -2.83 |
| 2024 | 88 | 14.110 | 14.067 | 13.987 | 13.819 | -0.168 ± 0.179 | +0.61 | +1.04 |
| 2025 | 98 | 12.475 | 12.423 | 12.458 | 12.527 | +0.069 ± 0.234 | -1.22 | -0.84 |
| 2026 (partial) | 100 | 14.026 | 13.527 | 12.943 | 12.472 | -0.471 ± 0.211 | -2.50 | -2.77 |
| 2023-2025 | 285 | 13.015 | 12.865 | 12.725 | 12.645 | -0.079 ± 0.115 | -1.31 | -0.95 |
| 2023-2026 | 385 | 13.277 | 13.037 | 12.781 | 12.600 | -0.181 ± 0.102 | -1.62 | -1.42 |

Chosen constants:

| fit set | test season | fit seasons | w (lag 1-4) | κ | c | k | γ | training MAE |
|---|---|---|---|---|---|---|---|---|
| all | 2023 | 8 | [0.8, 0.0, 0.0, 0.2] | 0.7 | 1.0 | 4 | 4.0 | 12.846 |
| all | 2024 | 9 | [0.8, 0.0, 0.0, 0.2] | 0.7 | 0.9 | 4 | 4.0 | 12.815 |
| all | 2025 | 10 | [0.8, 0.0, 0.0, 0.2] | 0.7 | 0.9 | 4 | 4.0 | 12.784 |
| all | 2026 | 11 | [0.8, 0.0, 0.0, 0.2] | 0.7 | 0.9 | 4 | 4.0 | 12.726 |
| since21 | 2023 | 2 | [0.8, 0.0, 0.2, 0.0] | 0.7 | 0.7 | 4 | 5.0 | 12.838 |
| since21 | 2024 | 3 | [0.8, 0.0, 0.2, 0.0] | 0.7 | 0.7 | 4 | 5.0 | 12.732 |
| since21 | 2025 | 4 | [0.8, 0.0, 0.2, 0.0] | 0.6 | 0.5 | 4 | 6.0 | 12.674 |
| since21 | 2026 | 5 | [0.8, 0.0, 0.2, 0.0] | 0.6 | 0.7 | 4 | 5.0 | 12.568 |

Flags: the 2021+ fit for 2023 rests on 2 seasons (3, 4, 5 later); γ = 6, the grid's top, is picked once (the 2025 test fit); 2026 is partial (no bowls); weeks 0-2 cells are about 100 games per season. The pooled 2021+ − all difference is within noise. The weeks 0-2 gap (-0.18 over 2023-2026, 1.8 SE) is mostly 2026 (-0.47 ± 0.21); 2023 and 2024 lean the same way (-0.15, -0.17, under 1 SE each) and 2025 does not (+0.07). Both fits beat the fixed MC and CR-2b-3 R constants by about 0.1, but they pick γ 4-6 against R's 1.5, so that gain is a refit of γ, not an era effect.

## Caveats

- Associations, not causes. Returning share, transfers out, transfers in and the S−1 rating are correlated with each other; coefficients move when they are entered together (Q3).
- Rating error: S−1 and S ratings carry sampling error (about 13 games), which attenuates slopes and adds noise to every change regression, the same in every era. The working ratings add a prior; the season-only check removes it.
- 2020 and 2021 are COVID-affected (short schedules, extra eligibility, stale rosters); 2026 is partial. Era comparisons are shown with and without them where the answer could depend on it (A without 2020, B without 2021).
- Era A has no defensive features before 2017 and rosters that are partial in 2015-2016 (CR-2b-1).
- Nothing in `L1_V0`, `cfb_rate_l1` or the site changed.
