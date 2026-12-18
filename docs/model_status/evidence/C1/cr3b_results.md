# C1 CR-3b: margin cap / transform for L1

Pre-registration: `docs/model_status/prereg/C1_CR3b_cap.md` (committed `ae36018` before any result). Branch `audit/cfb-rating-cr3b` (from main `41902d6`); local DB read-only, CFBD cache only (**0 CFBD requests**), no deploy, no constant or model changed. Harness `evidence/C1/cr3b/cr3b_run.py` (runs the CR-2a harness unchanged, then rebuilds the L1 chain per margin treatment); this file from `cr3b_render.py`; predictions in `cr3b/cr3b_preds.npz`, every number in `cr3b/cr3b_report.json`. ± is one paired game SE unless stated (SD of the per-game difference of absolute errors / √n; the season-block SE is beside it where it matters). Differences are variant − baseline in MAE points (negative = better). FBS-v-FBS held-out predictions on the 11 counted seasons (2014-2019, 2021-2025; 8,551 games) unless a table says otherwise; 2020 and 2026 are reported apart; **2026 is partial** (902 games to 2026-12-12, no bowls or playoff).

## 1. As-is

The working model clips each game margin before the ridge fit: `y = np.clip(s.margin, -params["cap"], params["cap"])` at [backend/cfb/l1.py:154](../../../../backend/cfb/l1.py#L154) (`solve_season`; the CR-2a harness's `Prep.__init__` repeats it for the batched solver), with **`cap = 100.0`** in `L1_V0` at [backend/cfb/l1.py:42](../../../../backend/cfb/l1.py#L42). The largest margin in any season of the chain (2005-2026) is **84**, so the clip never binds: **the as-is model is uncapped**, and the task's "no cap" variant is the baseline itself (identical predictions; not run separately). The V0-2 grid (l1.py:32) tried caps 17-35 and 100; CR-1's in-sample re-tune found cap 50, not adopted. The cap is the only margin transform in L1.

**Baseline** = the working L1: v0 (λ 3, κ 0.7, λ_fcs 2) + HFA (a) + FCS (b-held) + MC (CR-2a full-sample: lag weights [0.7, 0, 0.1, 0.2], κ 1.0, new-coach 0.9, fade k 4) + R (γ 1.5 on the 4-class recruiting z), constants fixed for every season and every variant. Checks: with cap 100 and CR-2a's per-fold MC picks at γ = 0 the rebuilt predictions equal CR-2a's `pred_MC` (max difference 2.6e-06); the harness's batched-solver equivalence to `run_chain` held at 1.8e-12. Each variant replaces the clip by its transform f(margin) in **every** solve of the chain from 2005 (so priors, MC lags, the HFA and FCS-level carry-over are all on the variant's scale); predictions stay on the transformed-margin scale and are scored against the raw margin.

## Answer

**A cap is worth about 0.02 points of MAE at best (cap 50); a cap of 42 is a wash and caps of 35 and 28 hurt.** On FBS-v-FBS (11 counted seasons, nested LOSO) the baseline MAE is 12.782.

- **Three candidates pass the pre-registered rule** (beat the baseline by > 2 paired SE pooled; 2026 not worse by > 1 SE; constant interior where one is fitted): **cap 60** -0.0087 ± 0.0033 (2.6 SE), **cap 50** -0.0206 ± 0.0078 (2.6 SE), **tanh** (c = 100 in every fold) -0.0187 ± 0.0077 (2.4 SE). Cap 42 (-0.0130 ± 0.0144), log (-0.0060 ± 0.0164) and caps 35 and 28 (worse: +0.036 ± 0.024, +0.172 ± 0.036) do not.
- **The gains are tiny**: 0.009 (cap 60), 0.021 (cap 50), 0.019 (tanh) points of MAE, 0.07-0.16% of the baseline; Brier is unchanged to the fourth decimal (0.1781 vs 0.1781). Block SE (season to season) gives the same 2.3-2.6 SE; better in 9 / 9 / 8 of 11 seasons.
- **Simplest passing candidate (the pre-registered tie-break) = cap 60**, but its gain (0.0087) is under the 0.01 MAE the pre-registration set for calling a pass a tie with the baseline, so the text calls it a tie: **no change is warranted by this evidence.** If a cap were ever adopted, the nested cap family picks **cap 50 in all 13 folds** (every LOSO fold, 2020 and 2026), the same as the full-sample minimum, so a cap of 50 is the stable choice; it costs weeks 0-2 (+0.039 ± 0.022, 1.8 SE worse) and helps weeks 6-9 and bowls (-0.051 ± 0.015, -0.044 ± 0.026). The strict reading of the rule (cap 60) and the practical reading (tie) differ; this is flagged for ruling, not decided here.
- **Smooth compression does not beat a cap.** Log never beats the baseline for any c: its MAE falls monotonically as c grows toward the identity, so its constant sits at the grid edge (c = 140 after the one widening; interior fails). Tanh's optimum is c = 100, which only compresses margins above about 40 (tanh(0.4) · 100 = 38): it behaves like a soft cap near 50-60 and passes with the same gain as cap 50.
- **Blowouts are not noise to be removed.** Heavier compression (cap 35, 28; log with small c; tanh with c ≤ 35) cuts MAE in close games (|margin| ≤ 14: 8.91 → 7.64 at cap 28) but raises it in blowouts (> 28: 22.24 → 25.62); net worse. Under cap 28, 6 of 7 phases are worse (bowls are the exception and improve steadily with compression: -0.256 ± 0.115 at cap 28). FBS-v-FCS games get worse already at cap 50 (14.13 → 14.27).
- **Where the small gain comes from.** The baseline's predictions are slightly too spread (calibration slope 0.963 of margin on prediction); cap 50 and tanh pull the slope to 0.99-1.01. Scaling the baseline's own predictions by one constant (0.95, fitted in-sample, not a candidate) gives -0.0140 ± 0.0077, about two thirds of cap 50's gain. So the cap gain is largely a mild shrinkage of the prediction scale, not robustness to blowout games in the fit.
- **2026 (partial)**: cap 60 +0.012 ± 0.016, cap 50 +0.021 ± 0.031, tanh -0.025 ± 0.026; none worse by > 1 SE. 2020 apart is in the season table.

## 2. Constants (nested LOSO)

Pooled counted-season FBS-v-FBS MAE of the working model at each constant (the objective each fold minimises, over the fit seasons; the table shows the full sample):

**log c** (grid 7…140; widened ['high']; full-sample pick **140**; edge picks 14 of 14; interior **no**)

| c | 7 | 10 | 14 | 21 | 28 | 42 | 70 | 100 | 140 |
|---|---|---|---|---|---|---|---|---|---|
| MAE | 14.1550 | 13.8475 | 13.5826 | 13.3050 | 13.1440 | 12.9753 | 12.8446 | 12.7976 | 12.7756 |

**tanh c** (grid 14…200; widened ['high']; full-sample pick **100**; edge picks 0 of 14; interior **yes**)

| c | 14 | 21 | 28 | 35 | 42 | 56 | 70 | 100 | 140 | 200 |
|---|---|---|---|---|---|---|---|---|---|---|
| MAE | 13.9393 | 13.4103 | 13.1174 | 12.9555 | 12.8646 | 12.7893 | 12.7677 | 12.7629 | 12.7683 | 12.7739 |

**cap** (grid 28…60; widened no; full-sample pick **50**; edge picks 0 of 14; interior **yes**)

| c | 28 | 35 | 42 | 50 | 60 |
|---|---|---|---|---|---|
| MAE | 12.9535 | 12.8175 | 12.7687 | 12.7611 | 12.7730 |

Folds: log picks c = [140.0] in all 13 folds; tanh [100.0]; cap family [50.0]. Every fold picks the full-sample constant (the 10-season fit sets are almost the same set), so the nested figures here are close to in-sample; the fixed-cap rows have no fit at all. The baseline (cap 100, unclipped) has pooled MAE 12.7816.

## 3. Pass rule (pre-registered)

| candidate | pooled Δ MAE ± game SE | SE gained | block mean ± SE (seasons better) | > 2 SE pooled | wk0-2 Δ (target) | target clause | phases worse > 1 SE | interior | 2026 Δ | 2026 ok | result |
|---|---|---|---|---|---|---|---|---|---|---|---|
| cap 60 | -0.0087 ± 0.0033 | +2.6 | -0.0088 ± 0.0034 (9/11) | yes | +0.011 ± 0.008 (target) | no | wk0-2 | n/a (fixed) | +0.012 ± 0.016 | yes | **PASS** |
| cap 50 | -0.0206 ± 0.0078 | +2.6 | -0.0207 ± 0.0088 (9/11) | yes | +0.039 ± 0.022 (target) | no | wk0-2 | n/a (fixed) | +0.021 ± 0.031 | yes | **PASS** |
| cap 42 | -0.0130 ± 0.0144 | +0.9 | -0.0133 ± 0.0141 (6/11) | no | +0.098 ± 0.044 (target) | no | wk0-2, ccg | n/a (fixed) | +0.018 ± 0.053 | yes | fail |
| cap 35 | +0.0359 ± 0.0235 | -1.5 | +0.0353 ± 0.0229 (5/11) | no | +0.227 ± 0.076 (target) | no | wk0-2, wk10+, ccg, cfp | n/a (fixed) | +0.031 ± 0.080 | yes | fail |
| cap 28 | +0.1719 ± 0.0364 | -4.7 | +0.1712 ± 0.0395 (0/11) | no | +0.529 ± 0.120 (target) | no | wk0-2, wk3-5, wk10+, ccg, cfp | n/a (fixed) | +0.146 ± 0.118 | no | fail |
| log (c nested) | -0.0060 ± 0.0164 | +0.4 | -0.0062 ± 0.0180 (5/11) | no | +0.137 ± 0.056 (target) | no | wk0-2, ccg, cfp | no (edge) | -0.017 ± 0.053 | yes | fail |
| tanh (c nested) | -0.0187 ± 0.0077 | +2.4 | -0.0188 ± 0.0081 (8/11) | yes | +0.048 ± 0.026 (target) | no | wk0-2, ccg | yes | -0.025 ± 0.026 | yes | **PASS** |

The rule's first branch (pooled > 2 SE) carries all three passes; the target-phase branch (wk0-2) fails for every candidate: weeks 0-2 are the one phase where a cap is worse, not better (cap 60 +0.011 ± 0.008, cap 50 +0.039 ± 0.022, tanh +0.048 ± 0.026), so the pre-registered target-phase reason (blowouts dominate early ratings) is not supported. Passing the pooled branch does not require that no phase is worse; the "phases worse" column is reported for that reason (it lists phase cells with at least 30 games and Δ > +1 SE).

**Multiplicity.** Seven candidates were tested; the best of seven by pooled SE is cap 50 (2.6 SE). Its stability across folds (13 of 13) is what the nested cap family adds; it does not remove the best-of-seven selection of the cap grid itself, which the pre-registration fixed to the task's list. A Bonferroni-style reading at 7 candidates would put the bar near 2.7 SE, which none of the three clears (2.4-2.65).

## 4. MAE, bias and Brier

### 4.1 Pooled, FBS-v-FBS and FBS-v-FCS apart (11 counted seasons)

| variant | FBS-v-FBS MAE | Δ vs base ± SE | bias | Brier | Δ Brier ×1000 ± SE | FBS-v-FCS MAE | Δ vs base ± SE | bias | Brier |
|---|---|---|---|---|---|---|---|---|---|
| baseline (as-is, no cap) | 12.7816 | – | -0.045 | 0.17811 | – | 14.132 | – | -0.93 | 0.0556 |
| cap 60 | 12.7730 | -0.0087 ± 0.0033 | -0.056 | 0.17803 | -0.07 ± 0.06 | 14.168 | +0.036 ± 0.020 | -1.33 | 0.0558 |
| cap 50 | 12.7611 | -0.0206 ± 0.0078 | -0.110 | 0.17807 | -0.04 ± 0.12 | 14.272 | +0.139 ± 0.053 | -2.33 | 0.0565 |
| cap 42 | 12.7687 | -0.0130 ± 0.0144 | -0.245 | 0.17845 | +0.34 ± 0.22 | 14.552 | +0.420 ± 0.101 | -4.02 | 0.0581 |
| cap 35 | 12.8175 | +0.0359 ± 0.0235 | -0.462 | 0.17927 | +1.16 ± 0.33 | 15.138 | +1.006 ± 0.164 | -6.40 | 0.0611 |
| cap 28 | 12.9535 | +0.1719 ± 0.0364 | -0.795 | 0.18113 | +3.02 ± 0.49 | 16.304 | +2.172 ± 0.244 | -9.70 | 0.0669 |
| log (c nested) | 12.7756 | -0.0060 ± 0.0164 | -0.443 | 0.17851 | +0.40 ± 0.17 | 14.476 | +0.344 ± 0.105 | -4.52 | 0.0576 |
| tanh (c nested) | 12.7629 | -0.0187 ± 0.0077 | -0.207 | 0.17816 | +0.05 ± 0.09 | 14.224 | +0.092 ± 0.054 | -2.68 | 0.0565 |
| cap family (nested) | 12.7611 | -0.0206 ± 0.0078 | -0.110 | 0.17807 | -0.04 ± 0.12 | 14.272 | +0.139 ± 0.053 | -2.33 | 0.0565 |

Bias = mean(prediction − margin), home-side positive. n: FBS-v-FBS 8551, FBS-v-FCS 1252. Block means FBS-v-FCS (variant − base): cap 60 +0.035 ± 0.020; cap 50 +0.141 ± 0.065; tanh (c nested) +0.090 ± 0.068. FBS-v-FCS is worse under every candidate (the capped model understates how much better FBS teams are than FCS teams), by 0.04-0.14 points at caps 60-50.

### 4.2 By phase, FBS-v-FBS (11 counted seasons): baseline MAE and Δ MAE ± SE

| phase | n | base MAE | base bias | base Brier | cap 60 | cap 50 | cap 42 | cap 35 | cap 28 | log (c nested) | tanh (c nested) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| wk0-2 | 1015 | 12.771 | -1.35 | 0.1572 | +0.011 ± 0.008 | +0.039 ± 0.022 | +0.098 ± 0.044 | +0.227 ± 0.076 | +0.529 ± 0.120 | +0.137 ± 0.056 | +0.048 ± 0.026 |
| wk3-5 | 1761 | 12.628 | +0.31 | 0.1637 | +0.000 ± 0.009 | -0.023 ± 0.021 | -0.015 ± 0.039 | +0.046 ± 0.062 | +0.228 ± 0.093 | -0.029 ± 0.041 | -0.032 ± 0.020 |
| wk6-9 | 2362 | 12.804 | -0.13 | 0.1882 | -0.026 ± 0.007 | -0.051 ± 0.015 | -0.057 ± 0.027 | -0.040 ± 0.044 | +0.036 ± 0.066 | -0.068 ± 0.029 | -0.048 ± 0.014 |
| wk10+ | 2859 | 12.751 | +0.39 | 0.1771 | -0.006 ± 0.005 | -0.016 ± 0.011 | -0.011 ± 0.021 | +0.037 ± 0.036 | +0.163 ± 0.057 | +0.013 ± 0.027 | -0.009 ± 0.012 |
| ccg | 100 | 12.516 | -1.77 | 0.1719 | -0.012 ± 0.021 | +0.032 ± 0.051 | +0.143 ± 0.103 | +0.341 ± 0.175 | +0.548 ± 0.269 | +0.218 ± 0.111 | +0.095 ± 0.052 |
| bowl | 405 | 13.513 | -0.14 | 0.2417 | -0.013 ± 0.010 | -0.044 ± 0.026 | -0.098 ± 0.048 | -0.170 ± 0.077 | -0.256 ± 0.115 | -0.120 ± 0.045 | -0.062 ± 0.023 |
| cfp | 49 | 13.775 | -2.72 | 0.1907 | +0.010 ± 0.047 | +0.075 ± 0.120 | +0.191 ± 0.208 | +0.395 ± 0.293 | +0.650 ± 0.396 | +0.187 ± 0.148 | +0.078 ± 0.082 |

Slices asked for: **bowl** (n 405) and title games = **conference title games (ccg)** (n 100) and **playoff (cfp)** (n 49). Bowls improve under cap 50 and tanh (−0.044 ± 0.026, −0.062 ± 0.023); under cap 50 and tanh the conference title games and the playoff get worse (+0.03 to +0.10, 0.6-1.8 SE; the cells are small, so only the sign is informative), and bowls improve steadily as compression grows (cap 28: −0.256 ± 0.115). Cells under 150 games: ccg, cfp.

Brier by phase (Δ ×1000 vs base ± SE):

| phase | cap 60 | cap 50 | cap 42 | cap 35 | cap 28 | log (c nested) | tanh (c nested) |
|---|---|---|---|---|---|---|---|
| wk0-2 | +0.06 ± 0.11 | +0.02 ± 0.30 | +0.30 ± 0.55 | +1.12 ± 0.85 | +3.25 ± 1.31 | +0.24 ± 0.47 | +0.06 ± 0.23 |
| wk3-5 | +0.16 ± 0.16 | +0.57 ± 0.34 | +1.71 ± 0.57 | +3.28 ± 0.82 | +6.05 ± 1.17 | +1.15 ± 0.38 | +0.51 ± 0.21 |
| wk6-9 | -0.23 ± 0.12 | -0.21 ± 0.26 | +0.04 ± 0.44 | +0.61 ± 0.67 | +2.23 ± 0.98 | +0.05 ± 0.34 | -0.13 ± 0.18 |
| wk10+ | -0.13 ± 0.08 | -0.24 ± 0.17 | -0.06 ± 0.31 | +0.75 ± 0.49 | +2.54 ± 0.76 | +0.51 ± 0.28 | +0.02 ± 0.13 |
| ccg | -0.11 ± 0.49 | +0.50 ± 1.05 | +1.15 ± 1.91 | +3.90 ± 3.00 | +8.40 ± 4.13 | +3.16 ± 1.22 | +1.11 ± 0.69 |
| bowl | -0.16 ± 0.20 | -0.73 ± 0.53 | -1.73 ± 1.01 | -3.41 ± 1.65 | -5.30 ± 2.53 | -2.18 ± 0.86 | -1.22 ± 0.44 |
| cfp | +0.22 ± 0.88 | +1.91 ± 2.44 | +5.32 ± 3.80 | +8.37 ± 5.40 | +12.95 ± 7.16 | +3.34 ± 2.30 | +1.73 ± 1.27 |

Bias by phase (prediction − margin; variant minus base, then the base value in the table above): wk0-2: base -1.35, cap 50 -1.53, tanh -1.68; wk3-5: base +0.31, cap 50 +0.22, tanh +0.09; wk6-9: base -0.13, cap 50 -0.17, tanh -0.25; wk10+: base +0.39, cap 50 +0.35, tanh +0.26; ccg: base -1.77, cap 50 -1.71, tanh -1.82; bowl: base -0.14, cap 50 -0.17, tanh -0.18; cfp: base -2.72, cap 50 -2.70, tanh -2.80.

### 4.3 By phase, FBS-v-FCS (11 counted seasons): baseline MAE and Δ MAE ± SE

| phase | n | base MAE | base bias | base Brier | cap 60 | cap 50 | cap 42 | cap 35 | cap 28 | log (c nested) | tanh (c nested) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| wk0-2 | 836 | 14.654 | -0.82 | 0.0554 | +0.042 ± 0.023 | +0.145 ± 0.062 | +0.439 ± 0.119 | +0.935 ± 0.198 | +1.945 ± 0.299 | +0.325 ± 0.128 | +0.095 ± 0.065 |
| wk3-5 | 299 | 13.404 | -2.18 | 0.0663 | +0.047 ± 0.045 | +0.199 ± 0.116 | +0.523 ± 0.213 | +1.367 ± 0.327 | +2.751 ± 0.480 | +0.581 ± 0.208 | +0.212 ± 0.110 |
| wk6-9 | 33 | 12.114 | +3.02 | 0.0338 | -0.215 ± 0.160 | -0.284 ± 0.322 | -0.324 ± 0.624 | +0.069 ± 0.965 | +1.676 ± 1.271 | -0.445 ± 0.606 | -0.374 ± 0.322 |
| wk10+ | 84 | 12.329 | +0.99 | 0.0275 | +0.032 ± 0.104 | +0.035 ± 0.267 | +0.155 ± 0.500 | +0.787 ± 0.785 | +2.568 ± 1.117 | -0.003 ± 0.498 | -0.187 ± 0.260 |

### 4.4 By season, FBS-v-FBS: baseline MAE and Δ MAE ± SE (negative = better)

| season | n | base MAE | base bias | cap 60 | cap 50 | cap 42 | cap 35 | cap 28 | log (c nested) | tanh (c nested) |
|---|---|---|---|---|---|---|---|---|---|---|
| 2014 | 760 | 12.740 | +1.32 | -0.016 ± 0.011 | -0.027 ± 0.029 | -0.056 ± 0.052 | -0.049 ± 0.084 | +0.054 ± 0.128 | -0.118 ± 0.058 | -0.061 ± 0.027 |
| 2015 | 765 | 12.880 | +0.17 | -0.017 ± 0.010 | -0.035 ± 0.025 | -0.033 ± 0.047 | -0.010 ± 0.078 | +0.115 ± 0.123 | +0.002 ± 0.056 | -0.015 ± 0.025 |
| 2016 | 760 | 13.497 | -0.53 | -0.026 ± 0.014 | -0.064 ± 0.031 | -0.083 ± 0.052 | -0.077 ± 0.081 | +0.026 ± 0.124 | -0.063 ± 0.055 | -0.056 ± 0.026 |
| 2017 | 776 | 12.737 | +0.22 | +0.001 ± 0.006 | -0.004 ± 0.023 | +0.041 ± 0.048 | +0.156 ± 0.079 | +0.367 ± 0.124 | +0.074 ± 0.055 | +0.021 ± 0.026 |
| 2018 | 772 | 12.853 | +0.45 | -0.009 ± 0.010 | +0.004 ± 0.021 | +0.034 ± 0.042 | +0.112 ± 0.075 | +0.312 ± 0.120 | +0.044 ± 0.055 | +0.005 ± 0.025 |
| 2019 | 774 | 12.612 | -0.89 | -0.013 ± 0.012 | -0.021 ± 0.025 | +0.017 ± 0.045 | +0.105 ± 0.076 | +0.344 ± 0.119 | +0.077 ± 0.056 | +0.010 ± 0.026 |
| 2020 (COVID, not in fits) | 534 | 13.394 | +2.14 | -0.012 ± 0.006 | -0.032 ± 0.019 | -0.069 ± 0.042 | -0.078 ± 0.076 | -0.012 ± 0.127 | -0.075 ± 0.061 | -0.049 ± 0.027 |
| 2021 | 770 | 13.280 | -0.72 | -0.001 ± 0.007 | -0.004 ± 0.019 | -0.016 ± 0.041 | -0.001 ± 0.072 | +0.073 ± 0.118 | +0.018 ± 0.053 | -0.007 ± 0.024 |
| 2022 | 776 | 12.510 | +0.04 | -0.009 ± 0.008 | -0.051 ± 0.021 | -0.070 ± 0.044 | -0.020 ± 0.074 | +0.096 ± 0.118 | -0.024 ± 0.052 | -0.034 ± 0.024 |
| 2023 | 792 | 12.728 | -0.07 | -0.010 ± 0.012 | -0.015 ± 0.026 | +0.003 ± 0.046 | +0.014 ± 0.075 | +0.030 ± 0.115 | -0.059 ± 0.052 | -0.036 ± 0.025 |
| 2024 | 798 | 12.587 | -0.26 | +0.017 ± 0.013 | +0.038 ± 0.030 | +0.056 ± 0.053 | +0.108 ± 0.083 | +0.194 ± 0.122 | -0.021 ± 0.053 | -0.006 ± 0.026 |
| 2025 | 808 | 12.223 | -0.19 | -0.013 ± 0.014 | -0.049 ± 0.031 | -0.039 ± 0.053 | +0.049 ± 0.079 | +0.272 ± 0.116 | +0.002 ± 0.052 | -0.028 ± 0.026 |
| 2026 (partial) | 775 | 12.192 | +0.38 | +0.012 ± 0.016 | +0.021 ± 0.031 | +0.018 ± 0.053 | +0.031 ± 0.080 | +0.146 ± 0.118 | -0.017 ± 0.053 | -0.025 ± 0.026 |

FBS-v-FCS by season (Δ MAE vs base; negative = better):

| season | n | base MAE | base bias | cap 60 | cap 50 | cap 42 | cap 28 | tanh |
|---|---|---|---|---|---|---|---|---|
| 2014 | 108 | 14.63 | -1.82 | +0.08 ± 0.09 | +0.22 ± 0.26 | +0.54 ± 0.46 | +2.27 ± 0.99 | +0.07 ± 0.22 |
| 2015 | 105 | 15.47 | -2.19 | +0.13 ± 0.09 | +0.40 ± 0.22 | +0.74 ± 0.37 | +2.36 ± 0.84 | +0.28 ± 0.19 |
| 2016 | 113 | 14.52 | +1.96 | -0.03 ± 0.07 | -0.04 ± 0.19 | +0.11 ± 0.38 | +1.66 ± 0.91 | -0.13 ± 0.20 |
| 2017 | 98 | 14.51 | +0.02 | -0.04 ± 0.07 | +0.03 ± 0.15 | +0.17 ± 0.30 | +1.51 ± 0.71 | -0.04 ± 0.17 |
| 2018 | 112 | 13.81 | -2.75 | +0.14 ± 0.05 | +0.55 ± 0.17 | +1.13 ± 0.33 | +3.34 ± 0.76 | +0.42 ± 0.17 |
| 2019 | 114 | 12.28 | +1.82 | -0.04 ± 0.07 | -0.04 ± 0.18 | +0.14 ± 0.33 | +1.71 ± 0.84 | -0.17 ± 0.19 |
| 2020 | 36 | 11.69 | +0.40 | +0.05 ± 0.05 | +0.10 ± 0.23 | +0.15 ± 0.45 | +2.58 ± 1.09 | +0.11 ± 0.28 |
| 2021 | 117 | 15.76 | -2.06 | +0.02 ± 0.02 | +0.13 ± 0.08 | +0.56 ± 0.24 | +2.42 ± 0.74 | +0.25 ± 0.15 |
| 2022 | 120 | 16.02 | -1.85 | +0.02 ± 0.06 | +0.07 ± 0.15 | +0.21 ± 0.29 | +1.51 ± 0.75 | -0.02 ± 0.17 |
| 2023 | 118 | 13.34 | +0.81 | -0.03 ± 0.05 | -0.21 ± 0.16 | -0.19 ± 0.34 | +1.27 ± 0.82 | -0.25 ± 0.18 |
| 2024 | 121 | 13.45 | -2.21 | +0.07 ± 0.06 | +0.20 ± 0.15 | +0.46 ± 0.29 | +2.23 ± 0.71 | +0.24 ± 0.16 |
| 2025 | 126 | 12.01 | -1.76 | +0.07 ± 0.09 | +0.25 ± 0.19 | +0.75 ± 0.34 | +3.48 ± 0.80 | +0.33 ± 0.19 |
| 2026 | 127 | 14.45 | -3.93 | +0.05 ± 0.07 | +0.33 ± 0.18 | +0.87 ± 0.37 | +4.38 ± 0.82 | +0.25 ± 0.20 |

Brier by season, FBS-v-FBS (baseline, then Δ ×1000 vs base):

| season | base Brier | cap 60 | cap 50 | tanh |
|---|---|---|---|---|
| 2014 | 0.1722 | -0.09 | +0.23 | +0.21 |
| 2015 | 0.1607 | -0.25 | -0.18 | +0.35 |
| 2016 | 0.1892 | -0.24 | -0.32 | -0.40 |
| 2017 | 0.1719 | +0.13 | +0.27 | +0.43 |
| 2018 | 0.1699 | -0.20 | -0.12 | +0.13 |
| 2019 | 0.1675 | -0.18 | -0.10 | +0.26 |
| 2020 | 0.1860 | -0.13 | -0.16 | -0.04 |
| 2021 | 0.1861 | +0.07 | -0.02 | -0.19 |
| 2022 | 0.1953 | -0.21 | -0.81 | -0.43 |
| 2023 | 0.1800 | -0.12 | -0.10 | -0.12 |
| 2024 | 0.1866 | +0.15 | +0.60 | +0.13 |
| 2025 | 0.1794 | +0.12 | +0.12 | +0.14 |
| 2026 | 0.1840 | +0.08 | +0.35 | +0.07 |

2026 phases (FBS-v-FBS, Δ MAE ± SE; only phases with games): wk0-2: n 100, cap 50 +0.154 ± 0.095, tanh +0.087 ± 0.094; wk3-5: n 171, cap 50 +0.155 ± 0.087, tanh +0.015 ± 0.071; wk6-9: n 229, cap 50 -0.103 ± 0.054, tanh -0.105 ± 0.042; wk10+: n 265, cap 50 -0.005 ± 0.037, tanh -0.019 ± 0.033; ccg: n 10, cap 50 -0.091 ± 0.193, tanh -0.153 ± 0.166.

## 5. Descriptive: why compression costs, rating scale

| variant | calibration slope (margin on prediction) | SD of predictions | SD of final ratings (FBS, mean of seasons) | |margin| ≤ 14: MAE / bias | 14-28: MAE / bias | > 28: MAE / bias |
|---|---|---|---|---|---|---|
| baseline (as-is, no cap) | 0.963 | 13.75 | 12.51 | 8.91 / -3.2 | 13.94 / -12.3 | 22.24 / -21.8 |
| cap 60 | 0.969 | 13.66 | 12.44 | 8.86 / -3.2 | 13.95 / -12.4 | 22.32 / -21.9 |
| cap 50 | 0.988 | 13.39 | 12.21 | 8.72 / -3.3 | 13.99 / -12.5 | 22.60 / -22.2 |
| cap 42 | 1.026 | 12.86 | 11.73 | 8.48 / -3.4 | 14.09 / -12.9 | 23.19 / -22.9 |
| cap 35 | 1.091 | 12.06 | 10.99 | 8.15 / -3.6 | 14.30 / -13.4 | 24.10 / -24.0 |
| cap 28 | 1.211 | 10.81 | 9.82 | 7.64 / -4.0 | 14.74 / -14.2 | 25.62 / -25.6 |
| log (c nested) | 1.077 | 12.30 | 11.19 | 8.23 / -3.6 | 14.22 / -13.2 | 23.76 / -23.6 |
| tanh (c nested) | 1.010 | 13.11 | 11.93 | 8.60 / -3.4 | 14.04 / -12.7 | 22.89 / -22.6 |
| cap family (nested) | 0.988 | 13.39 | 12.21 | 8.72 / -3.3 | 13.99 / -12.5 | 22.60 / -22.2 |

Bias in the bands is signed toward the winner (prediction − margin, times the sign of the margin), so a negative value means the model under-predicts the winning margin; it is large and negative in every row because a predicted margin is a regression to the mean (the band is chosen on the outcome). The comparison across rows is what matters: under cap 50 / tanh the rating scale shrinks by about 2% and 5%, the blowout band's MAE rises by 0.4-0.7 points and the close-game band's falls by 0.2-0.3; cap 28 shrinks the scale by about 21% and the calibration slope rises to 1.21 (predictions too compressed), which is the MAE cost in the table above. The baseline's slope is below 1 (0.963), and the slope crosses 1 near cap 47; the best cap sits where the slope is closest to 1. Descriptive check, one in-sample constant (not a candidate): the baseline's predictions times 0.95 give pooled MAE 12.7676 against 12.7816, -0.0140 ± 0.0077. No variant was rescaled; a rescaled model is a different candidate and was not tested.

## 6. Caveats

- **Fixed working constants.** MC (CR-2a full-sample) and γ = 1.5 (CR-2b-3 full-sample) were fit under cap 100 on all counted seasons and are held for every variant; λ, κ, λ_fcs of v0 were also tuned uncapped. That favours the baseline, so the gains above are, if anything, understated; a joint re-tune was not done (not in the pre-registration).
- **Nested LOSO is nearly in-sample for these constants.** Every fold picks the full-sample constant (cap 50; tanh c = 100; log at the edge). The cap grid is the task's, picked by the analyst's prior; the 2.3-2.6 SE gains are best-of-seven.
- **Paired game SE** treats games as independent (a team's games share its rating). The season-block SE (11 seasons) agrees; with 11 blocks it is itself coarse.
- **2026 is partial and no bowls.** It enters the rule only as "not worse by > 1 SE", which cap 60, cap 50 and tanh meet; cap 50 is +0.021 ± 0.031 (the wrong sign, within noise).
- **Transform scale.** Log and tanh predictions are in transformed units and not rescaled; their small-c rows are penalised for it. At the chosen constants (tanh c = 100) the transform is close to the identity below about 40 points.
- **Ratings published on the site would change units** under any transform, and the MC prior uses those ratings; adopting even a cap is a separate decision, as is any change to λ, κ or γ to go with it.
- Nothing in `L1_V0`, `cfb_rate_l1`, the stored ratings or the site changed.
