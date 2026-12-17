# CR-1: v0 re-tuned and in-house baselines, as-of, every week 2014-2025

Branch `audit/cfb-rating-cr1` (main `8c6d7a9`). Read-only DB, CFBD cache only (0 network requests), committed v0 constants unchanged. Pre-registered bar text: `prereg/C1_overall_bar.md` (committed before any result here). Run: `evidence/C1/cr1/cr1_run.py`; outputs `cr1_report.json`, `cr1_preds.npz`. Protocol, phases, bias sign and 2020 handling are those of `cr0_errors.md`: every completed game with an FBS team, each predicted from games dated strictly before its Eastern date; pooled = the 11 seasons 2014-2019 and 2021-2025, FBS-v-FBS; **2020 apart**; FBS-v-FCS apart. ± is 1 SE per game on paired differences (negative = the first predictor is better).

## Summary

- **Pooled, all weeks, 8551 FBS-v-FBS games:** MAE v0 13.06; v0 re-tuned on all weeks 12.98 (-0.077 ± 0.021 vs v0, held-out constants); CFBD Elo 13.19; own Elo 13.32; last-season rating 14.32; SRS 15.50; HFA only 16.36; closing line (median of providers) 12.29.
- **Gap to the line (MAE − line MAE, same games):** v0 +0.761 ± 0.049; v0 re-tuned +0.684 ± 0.046. The plan's target is ≤ 0.25 pooled (reported, not a bar). Neither is close.
- **Re-tuning on every week** moves the full-sample pick to λ 3, κ 0.85, cap 50, λ_fcs 0.5 (all interior after widening the grid once, §8): in-sample all-weeks MAE 12.966 vs 13.056 for the committed constants (rank 84 of 1980). Held-out the gain is -0.077 ± 0.021, better than v0 in 8 of 11 seasons.
- **Beats naive baselines:** v0 beats last-season rating (that minus v0: +1.266 ± 0.078), HFA only and SRS in all 11 seasons; own Elo in 8 of 11; CFBD Elo in 10 of 11 (+0.132 ± 0.043 for CFBD Elo minus v0).
- **Weeks 0-2 (MAE, ± paired SE):** v0 14.32 is worse than last-season rating 14.03 (v0 − last +0.292 ± 0.165) and than CFBD Elo 14.14 (v0 − Elo +0.182 ± 0.175). Re-tuned on all weeks it is 13.86: v0 tuned − last -0.169 ± 0.168, v0 tuned − CFBD Elo -0.278 ± 0.180, v0 tuned − own Elo +0.090 ± 0.185 (own Elo, 13.77, is the best model in weeks 0-2).
- **FBS-v-FCS:** v0 MAE 15.56, re-tuned 15.78 (re-tuned minus v0 +0.227 ± 0.088: tuning on FBS-v-FBS games made FCS games worse), closing line 12.47 (§7).
- **σ:** the win-probability σ is the per-fold SD of the training seasons' residuals (`cfb_backtest_l1.py:173`); the 16.28 constant is never read (§1).
- **Closing line:** one rule (median across providers) for every season changes the pooled line MAE from 12.348 (consensus-else-median) to 12.294 (§2).
- **Isolation test** (`cfb/tests/test_no_benchmark_inputs.py`): passes; `cfb_rate_l1` read the Elo table through `load_games`, now `with_benchmarks=False` (ratings identical, max |Δ| 0.0e+00) (§11).

## 1. The σ the win probability uses

`L1_V0_SIGMA = 16.28` (`backend/cfb/l1.py:43`) is referenced nowhere: `grep -rn L1_V0_SIGMA backend web` finds only its definition (the name also appears in the C1/C2 cards' text as 'σ 16.28'). The win probability anywhere in the repo is computed in one place:

| Step | Where |
|---|---|
| `win_prob(pred, sigma) = Φ(pred / σ)` | `backend/cfb/l1.py:187-188` |
| σ = SD of (actual − predicted) over the **training seasons'** eval games, for the grid point chosen for the held-out season | `backend/cfb/management/commands/cfb_backtest_l1.py:173` (`sigma = float(np.std(margin[tmask] - preds[best, tmask]))`) |
| applied to the held-out season's predictions | `cfb_backtest_l1.py:176` (`model_prob[m] = win_prob(preds[best, m], sigma)`) |
| Elo and line σ the same way (their own residuals) | `cfb_backtest_l1.py:178-186` |
| 16.28 | `cfb_backtest_l1.py:244` (`full_sigma`, the full-sample σ printed as 'proposed'); copied by hand into `l1.py:43` and the C2 card |

So the Brier scores in the C2 card (0.1853 vs Elo 0.1862) use per-fold σ of 16.08-16.40 (V0-2), not 16.28. No live page or API computes a CFB win probability (`ratings_table.py` and `cfp.py` state 'no win probabilities'). In this run each predictor's σ is the SD of its own residuals on the other 10 counted seasons' FBS-v-FBS games, all weeks:

| Held-out season | 2014 | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| σ, v0 committed | 16.48 | 16.47 | 16.40 | 16.51 | 16.48 | 16.52 | 16.51 | 16.50 | 16.54 | 16.54 | 16.55 | 16.59 |
| σ, v0 re-tuned | 16.36 | 16.37 | 16.31 | 16.43 | 16.37 | 16.42 | 16.40 | 16.40 | 16.43 | 16.43 | 16.43 | 16.49 |

σ is the same number for every game of a season (not by week, margin, FCS or site); the residual RMSE it stands for is 16.1 in wk 10+ and 18.1 in wk 0-2 (`cr0_errors.md` §3).

## 2. Closing line: one rule for every season

**Rule:** the closing spread is the **median over providers** of CFBD's `/lines` `spread` (providers with a spread; at least one), for every season; predicted home margin = −spread. The consensus provider's own spread is shown beside it where CFBD returns one. (V0-2 and CR-0 used consensus when present, else the median: 'consensus' exists for 2014-2022 and for 29 games in 2023, none after, so the line changed definition between 2022 and 2024.) Every FBS-v-FBS game in 2014-2025 has a median line (8,551 of 8,551 pooled).

| Season | FBS-v-FBS | With consensus | Mean providers | MAE median (the rule) | MAE old rule | MAE consensus (own games) | MAE median on those games | Games whose line changed | Mean |median − consensus| |
|---|---|---|---|---|---|---|---|---|---|
| 2014 | 760 | 705 | 2.88 | 12.478 | 12.717 | 12.747 | 12.489 | 607 | 1.99 |
| 2015 | 765 | 728 | 2.92 | 12.441 | 12.606 | 12.615 | 12.441 | 638 | 2.17 |
| 2016 | 760 | 736 | 2.95 | 12.847 | 13.048 | 13.000 | 12.792 | 627 | 1.99 |
| 2017 | 776 | 762 | 2.95 | 12.182 | 12.138 | 12.178 | 12.223 | 178 | 0.19 |
| 2018 | 772 | 703 | 3.78 | 12.621 | 12.658 | 12.623 | 12.583 | 248 | 0.19 |
| 2019 | 774 | 773 | 4.39 | 12.158 | 12.150 | 12.141 | 12.148 | 189 | 0.10 |
| 2020 (apart) | 534 | 534 | 5.06 | 12.884 | 12.894 | 12.894 | 12.884 | 102 | 0.25 |
| 2021 | 770 | 768 | 4.18 | 12.538 | 12.564 | 12.570 | 12.544 | 107 | 0.08 |
| 2022 | 776 | 765 | 3.96 | 12.019 | 12.027 | 12.004 | 11.996 | 124 | 0.06 |
| 2023 | 792 | 29 | 3.00 | 12.122 | 12.106 | 11.500 | 11.931 | 19 | 1.02 |
| 2024 | 798 | 0 | 2.97 | 12.068 | 12.068 | – | – | 0 | – |
| 2025 | 808 | 0 | 2.88 | 11.814 | 11.814 | – | – | 0 | – |

Pooled 11 seasons: MAE 12.294 (median rule) vs 12.348 (old rule). In 2014-2016 the consensus spread is on average 2 points away from the provider median (about 0.1-0.2 in 2017-2022) and scores 0.1-0.3 MAE worse than the median on the same games, so the old rule's early seasons were a looser line. Which of CFBD's values is the last pre-kickoff number was not checked (fields are CFBD's `spread` per provider). All later tables use the median line.

## 3. Predictors

All as-of: a game is predicted from games dated strictly before its Eastern date. Mapped predictors use constants fitted on the other 10 counted seasons' FBS-v-FBS games (all weeks), never the held-out season.

| Predictor | What it is |
|---|---|
| v0 committed | `cfb.l1` with `L1_V0` (cap 100, λ 3, κ 0.7, λ_fcs 2), unchanged |
| v0 re-tuned | Same model; for each held-out season the grid point with the lowest pooled MAE on the other counted seasons' FBS-v-FBS games of **all weeks** (nested leave-one-season-out), §8 |
| HFA only | `margin = h·home` |
| Last-season rating + HFA | `margin = a·(last season's v0 final rating, home − away) + h·home`; no prior = 0 |
| SRS | The L1 solve with no cap, no prior, ridge 1e-3: uncapped least squares on the season's games so far (`cfb.baselines.SRS`) |
| Elo (own) | `cfb.baselines.elo_run`: 538-style Elo, margin multiplier ln(|m|+1)·2.2/(0.001·winner's edge+2.2), home field 65 Elo, FBS base 1500, FCS base 1000, season rollover r ← carry·r + (1−carry)·base; K and carryover tuned in nested LOSO (48, 1 full-sample, §8); difference mapped to points by `a·Δ + h·home` |
| CFBD Elo | CFBD pregame Elo from the game row, same mapping (benchmark table; reference only) |
| Line (median) | −median provider spread |

## 4. Pooled, FBS-v-FBS, all weeks, 11 seasons

| Predictor | n | MAE | RMSE | Bias (pred − actual) | Straight-up | Brier | Log loss |
|---|---|---|---|---|---|---|---|
| v0 committed | 8551 | 13.06 | 16.51 | +0.44 | 72.3% | 0.1814 | 0.5367 |
| v0 re-tuned (all weeks) | 8551 | 12.98 | 16.42 | +0.19 | 72.2% | 0.1808 | 0.5347 |
| HFA only | 8551 | 16.36 | 20.86 | -0.07 | 57.8% | 0.2434 | 0.6798 |
| Last-season rating + HFA | 8551 | 14.32 | 18.18 | -0.05 | 67.1% | 0.2053 | 0.5953 |
| SRS | 8551 | 15.50 | 20.04 | -0.29 | 68.5% | 0.2049 | 0.6140 |
| Elo (own) | 8551 | 13.32 | 16.89 | -0.08 | 70.7% | 0.1879 | 0.5525 |
| CFBD Elo | 8551 | 13.19 | 16.69 | -0.08 | 72.0% | 0.1836 | 0.5429 |
| Line (median) | 8551 | 12.29 | 15.62 | +0.12 | 73.8% | 0.1721 | 0.5129 |
| Line (consensus) | 5969 | 12.47 | 15.88 | +0.34 | 74.2% | 0.1716 | 0.5128 |

The consensus line has 5969 games (2014-2022 plus 29 in 2023); its row is on those games only. All other rows are on the 8551 games.

Paired differences against v0 committed and against the median line (game SE; negative = better than the comparator). Block SE = SD across the 11 season means / √11.

| Predictor | MAE − v0 MAE | Brier − v0 Brier | Seasons with lower MAE than v0 | MAE − line MAE (the gap) | Brier − line Brier | Block SE of MAE − v0 | Block SE of the gap |
|---|---|---|---|---|---|---|---|
| v0 committed | – | – | – | +0.761 ± 0.049 | +0.0094 ± 0.0009 | – | +0.762 ± 0.031 |
| v0 re-tuned (all weeks) | -0.077 ± 0.021 | -0.0007 ± 0.0004 | 8/11 | +0.684 ± 0.046 | +0.0087 ± 0.0009 | -0.077 ± 0.029 | +0.685 ± 0.040 |
| HFA only | +3.302 ± 0.111 | +0.0619 ± 0.0019 | – | +4.063 ± 0.119 | +0.0713 ± 0.0020 | +3.303 ± 0.154 | +4.065 ± 0.153 |
| Last-season rating + HFA | +1.266 ± 0.078 | +0.0238 ± 0.0015 | – | +2.028 ± 0.085 | +0.0332 ± 0.0016 | +1.264 ± 0.100 | +2.027 ± 0.098 |
| SRS | +2.446 ± 0.100 | +0.0234 ± 0.0014 | 0/11 | +3.207 ± 0.110 | +0.0328 ± 0.0017 | +2.447 ± 0.091 | +3.209 ± 0.092 |
| Elo (own) | +0.268 ± 0.057 | +0.0064 ± 0.0011 | 3/11 | +1.030 ± 0.060 | +0.0158 ± 0.0011 | +0.268 ± 0.096 | +1.030 ± 0.094 |
| CFBD Elo | +0.132 ± 0.043 | +0.0022 ± 0.0008 | – | +0.894 ± 0.056 | +0.0115 ± 0.0010 | +0.130 ± 0.057 | +0.892 ± 0.044 |
| Line (median) | -0.761 ± 0.049 | -0.0094 ± 0.0009 | – | – | – | -0.762 ± 0.031 | – |
| Line (consensus) | -0.732 ± 0.059 | -0.0084 ± 0.0011 | – | +0.077 ± 0.023 | +0.0017 ± 0.0004 | -0.947 ± 0.232 | +0.025 ± 0.067 |

Seasons (of 11, MAE) in which each row's **first** predictor beats the second:

| | v0 | v0 re-tuned | own Elo |
|---|---|---|---|
| beats CFBD Elo | 10/11 | 10/11 | 4/11 |
| beats own Elo | 8/11 | 11/11 | – |
| beats last-season + HFA | 11/11 | 11/11 | 11/11 |
| beats HFA only | 11/11 | 11/11 | 11/11 |
| beats SRS | 11/11 | 11/11 | 11/11 |
| beats line (median) | 0/11 | 0/11 | 0/11 |
| beats v0 committed | – | 8/11 | 3/11 |

**2020 alone** (not pooled):

| Predictor | n | MAE | RMSE | Bias (pred − actual) | Straight-up | Brier | Log loss |
|---|---|---|---|---|---|---|---|
| v0 committed | 534 | 13.35 | 16.77 | -0.82 | 70.4% | 0.1890 | 0.5553 |
| v0 re-tuned (all weeks) | 534 | 13.42 | 16.81 | -0.90 | 70.6% | 0.1896 | 0.5572 |
| HFA only | 534 | 16.42 | 20.90 | +2.01 | 56.1% | 0.2463 | 0.6858 |
| Last-season rating + HFA | 534 | 14.64 | 18.20 | +1.40 | 65.5% | 0.2083 | 0.5996 |
| SRS | 534 | 17.83 | 24.22 | -1.55 | 66.4% | 0.2301 | 0.7898 |
| Elo (own) | 534 | 13.77 | 17.23 | +1.47 | 70.4% | 0.1939 | 0.5736 |
| CFBD Elo | 534 | 13.45 | 16.73 | +1.73 | 71.3% | 0.1879 | 0.5531 |
| Line (median) | 534 | 12.88 | 16.02 | +0.77 | 73.8% | 0.1772 | 0.5289 |

Paired vs v0 in 2020: v0 re-tuned (all weeks) +0.072 ± 0.065; Elo (own) +0.417 ± 0.231; CFBD Elo +0.101 ± 0.187; Line (median) -0.467 ± 0.237.

## 5. By season (FBS-v-FBS, all weeks)

MAE.

| Season | n | v0 | v0 tuned | HFA | Last+HFA | SRS | Elo own | CFBD Elo | Line |
|---|---|---|---|---|---|---|---|---|---|
| 2014 | 760 | 13.24 | 13.26 | 16.43 | 14.48 | 16.20 | 14.06 | 13.30 | 12.48 |
| 2015 | 765 | 13.39 | 13.24 | 17.00 | 14.43 | 15.43 | 13.57 | 13.20 | 12.44 |
| 2016 | 760 | 13.64 | 13.48 | 16.79 | 14.53 | 16.24 | 13.62 | 13.67 | 12.85 |
| 2017 | 776 | 12.94 | 13.07 | 16.84 | 14.91 | 14.93 | 13.71 | 13.34 | 12.18 |
| 2018 | 772 | 13.28 | 13.17 | 16.88 | 14.34 | 15.82 | 13.42 | 13.36 | 12.62 |
| 2019 | 774 | 12.94 | 12.77 | 17.10 | 14.57 | 15.40 | 12.94 | 12.98 | 12.16 |
| 2020 (apart) | 534 | 13.35 | 13.42 | 16.42 | 14.64 | 17.83 | 13.77 | 13.45 | 12.88 |
| 2021 | 770 | 13.38 | 13.25 | 16.32 | 14.51 | 15.98 | 13.31 | 13.39 | 12.54 |
| 2022 | 776 | 12.81 | 12.66 | 15.27 | 13.86 | 15.06 | 12.95 | 12.95 | 12.02 |
| 2023 | 792 | 12.86 | 12.85 | 15.81 | 13.81 | 15.17 | 12.90 | 12.93 | 12.12 |
| 2024 | 798 | 12.84 | 12.85 | 15.64 | 14.32 | 15.67 | 13.39 | 13.24 | 12.07 |
| 2025 | 808 | 12.36 | 12.23 | 15.92 | 13.81 | 14.69 | 12.76 | 12.75 | 11.81 |
| **Pooled (11)** | 8551 | 13.06 | 12.98 | 16.36 | 14.32 | 15.50 | 13.32 | 13.19 | 12.29 |

Paired difference vs v0 committed (± game SE) and gap to the median line (± game SE), by season:

| Season | v0 tuned − v0 | Own Elo − v0 | CFBD Elo − v0 | v0 − line | v0 tuned − line | Own Elo − line | CFBD Elo − line |
|---|---|---|---|---|---|---|---|
| 2014 | +0.020 ± 0.058 | +0.822 ± 0.206 | +0.063 ± 0.153 | +0.761 ± 0.166 | +0.780 ± 0.168 | +1.583 ± 0.238 | +0.824 ± 0.189 |
| 2015 | -0.145 ± 0.065 | +0.185 ± 0.190 | -0.187 ± 0.137 | +0.947 ± 0.162 | +0.802 ± 0.147 | +1.133 ± 0.214 | +0.760 ± 0.177 |
| 2016 | -0.164 ± 0.072 | -0.023 ± 0.187 | +0.029 ± 0.136 | +0.795 ± 0.166 | +0.631 ± 0.149 | +0.771 ± 0.188 | +0.823 ± 0.165 |
| 2017 | +0.124 ± 0.093 | +0.763 ± 0.183 | +0.394 ± 0.144 | +0.763 ± 0.149 | +0.887 ± 0.150 | +1.526 ± 0.188 | +1.156 ± 0.181 |
| 2018 | -0.115 ± 0.066 | +0.144 ± 0.181 | +0.077 ± 0.142 | +0.659 ± 0.162 | +0.545 ± 0.152 | +0.803 ± 0.176 | +0.737 ± 0.173 |
| 2019 | -0.164 ± 0.068 | -0.001 ± 0.177 | +0.047 ± 0.132 | +0.779 ± 0.160 | +0.615 ± 0.147 | +0.778 ± 0.189 | +0.826 ± 0.185 |
| 2020 (apart) | +0.072 ± 0.065 | +0.417 ± 0.231 | +0.101 ± 0.187 | +0.467 ± 0.237 | +0.539 ± 0.235 | +0.884 ± 0.266 | +0.568 ± 0.248 |
| 2021 | -0.135 ± 0.072 | -0.078 ± 0.197 | +0.007 ± 0.149 | +0.845 ± 0.169 | +0.710 ± 0.160 | +0.767 ± 0.187 | +0.853 ± 0.185 |
| 2022 | -0.151 ± 0.064 | +0.140 ± 0.191 | +0.138 ± 0.142 | +0.789 ± 0.168 | +0.638 ± 0.153 | +0.930 ± 0.201 | +0.927 ± 0.200 |
| 2023 | -0.002 ± 0.064 | +0.040 ± 0.178 | +0.070 ± 0.142 | +0.735 ± 0.165 | +0.733 ± 0.153 | +0.776 ± 0.191 | +0.806 ± 0.194 |
| 2024 | +0.009 ± 0.070 | +0.550 ± 0.195 | +0.399 ± 0.137 | +0.772 ± 0.168 | +0.781 ± 0.153 | +1.322 ± 0.197 | +1.170 ± 0.200 |
| 2025 | -0.128 ± 0.060 | +0.401 ± 0.192 | +0.392 ± 0.155 | +0.542 ± 0.166 | +0.414 ± 0.152 | +0.942 ± 0.197 | +0.934 ± 0.189 |
| **Pooled (11)** | -0.077 ± 0.021 | +0.268 ± 0.057 | +0.132 ± 0.043 | +0.761 ± 0.049 | +0.684 ± 0.046 | +1.030 ± 0.060 | +0.894 ± 0.056 |

## 6. By phase (FBS-v-FBS)

MAE, pooled 11 seasons.

| Phase | n | v0 | v0 tuned | HFA | Last+HFA | SRS | Elo own | CFBD Elo | Line |
|---|---|---|---|---|---|---|---|---|---|
| wk0-2 | 1015 | 14.32 | 13.86 | 18.48 | 14.03 | 18.29 | 13.77 | 14.14 | 12.08 |
| wk3-5 | 1761 | 13.02 | 12.86 | 16.83 | 13.77 | 20.35 | 13.37 | 13.10 | 12.08 |
| wk6-9 | 2362 | 12.88 | 12.89 | 15.44 | 14.18 | 14.14 | 13.26 | 13.05 | 12.30 |
| wk10+ | 2859 | 12.73 | 12.75 | 16.44 | 14.79 | 13.02 | 13.17 | 12.96 | 12.40 |
| ccg | 100 | 12.62 | 12.60 | 15.97 | 14.92 | 12.37 | 12.98 | 12.61 | 12.63 |
| bowl | 405 | 13.41 | 13.44 | 13.78 | 14.59 | 13.86 | 13.37 | 13.63 | 12.74 |
| cfp | 49 | 13.73 | 13.70 | 16.73 | 15.86 | 14.04 | 15.13 | 13.98 | 13.57 |

Paired difference vs v0 committed, by phase (negative = better than v0; ± 1 game SE):

| Phase | v0 tuned | HFA only | Last+HFA | SRS | Own Elo | CFBD Elo | Line |
|---|---|---|---|---|---|---|---|
| wk0-2 | -0.461 ± 0.099 | +4.159 ± 0.332 | -0.292 ± 0.165 | +3.971 ± 0.296 | -0.551 ± 0.208 | -0.182 ± 0.175 | -2.244 ± 0.240 |
| wk3-5 | -0.164 ± 0.060 | +3.809 ± 0.253 | +0.752 ± 0.156 | +7.326 ± 0.374 | +0.347 ± 0.143 | +0.085 ± 0.111 | -0.937 ± 0.120 |
| wk6-9 | +0.011 ± 0.032 | +2.563 ± 0.213 | +1.302 ± 0.151 | +1.261 ± 0.128 | +0.380 ± 0.104 | +0.168 ± 0.076 | -0.576 ± 0.078 |
| wk10+ | +0.023 ± 0.021 | +3.714 ± 0.196 | +2.069 ± 0.150 | +0.292 ± 0.072 | +0.440 ± 0.084 | +0.235 ± 0.059 | -0.329 ± 0.059 |
| ccg | -0.016 ± 0.090 | +3.356 ± 0.694 | +2.306 ± 0.661 | -0.247 ± 0.235 | +0.362 ± 0.470 | -0.005 ± 0.290 | +0.014 ± 0.319 |
| bowl | +0.028 ± 0.052 | +0.369 ± 0.297 | +1.177 ± 0.324 | +0.448 ± 0.149 | -0.044 ± 0.215 | +0.215 ± 0.147 | -0.673 ± 0.211 |
| cfp | -0.036 ± 0.158 | +2.998 ± 0.830 | +2.125 ± 0.975 | +0.311 ± 0.360 | +1.397 ± 0.682 | +0.245 ± 0.362 | -0.163 ± 0.516 |

v0 re-tuned against the others, by phase (MAE difference ± 1 game SE; negative = re-tuned v0 is better):

| Phase | v0 tuned − Last+HFA | v0 tuned − CFBD Elo | v0 tuned − own Elo | v0 − Last+HFA | v0 − CFBD Elo | v0 − own Elo |
|---|---|---|---|---|---|---|
| wk0-2 | -0.169 ± 0.168 | -0.278 ± 0.180 | +0.090 ± 0.185 | +0.292 ± 0.165 | +0.182 ± 0.175 | +0.551 ± 0.208 |
| wk3-5 | -0.916 ± 0.144 | -0.249 ± 0.098 | -0.512 ± 0.124 | -0.752 ± 0.156 | -0.085 ± 0.111 | -0.347 ± 0.143 |
| wk6-9 | -1.291 ± 0.145 | -0.158 ± 0.067 | -0.370 ± 0.096 | -1.302 ± 0.151 | -0.168 ± 0.076 | -0.380 ± 0.104 |
| wk10+ | -2.046 ± 0.146 | -0.212 ± 0.054 | -0.417 ± 0.080 | -2.069 ± 0.150 | -0.235 ± 0.059 | -0.440 ± 0.084 |
| ccg | -2.323 ± 0.642 | -0.012 ± 0.277 | -0.379 ± 0.451 | -2.306 ± 0.661 | +0.005 ± 0.290 | -0.362 ± 0.470 |
| bowl | -1.149 ± 0.309 | -0.187 ± 0.147 | +0.072 ± 0.209 | -1.177 ± 0.324 | -0.215 ± 0.147 | +0.044 ± 0.215 |
| cfp | -2.161 ± 0.963 | -0.282 ± 0.388 | -1.434 ± 0.629 | -2.125 ± 0.975 | -0.245 ± 0.362 | -1.397 ± 0.682 |

Gap to the median line (MAE − line MAE, ± 1 game SE), by phase:

| Phase | v0 | v0 tuned | Own Elo | CFBD Elo | Last+HFA | Bias v0 | Bias v0 tuned |
|---|---|---|---|---|---|---|---|
| wk0-2 | +2.244 ± 0.240 | +1.783 ± 0.218 | +1.693 ± 0.219 | +2.061 ± 0.237 | +1.952 ± 0.226 | -1.31 | -1.01 |
| wk3-5 | +0.937 ± 0.120 | +0.773 ± 0.109 | +1.285 ± 0.144 | +1.022 ± 0.136 | +1.689 ± 0.170 | +1.44 | +0.89 |
| wk6-9 | +0.576 ± 0.078 | +0.587 ± 0.076 | +0.956 ± 0.110 | +0.744 ± 0.096 | +1.878 ± 0.160 | +0.37 | -0.04 |
| wk10+ | +0.329 ± 0.059 | +0.352 ± 0.058 | +0.769 ± 0.089 | +0.564 ± 0.076 | +2.398 ± 0.159 | +0.73 | +0.52 |
| ccg | -0.014 ± 0.319 | -0.030 ± 0.314 | +0.349 ± 0.533 | -0.018 ± 0.383 | +2.293 ± 0.728 | -1.82 | -1.70 |
| bowl | +0.673 ± 0.211 | +0.701 ± 0.207 | +0.629 ± 0.226 | +0.889 ± 0.254 | +1.851 ± 0.372 | -0.24 | -0.14 |
| cfp | +0.163 ± 0.516 | +0.126 ± 0.442 | +1.560 ± 0.593 | +0.408 ± 0.635 | +2.287 ± 1.018 | -2.61 | -2.37 |
| **All weeks** | +0.761 ± 0.049 | +0.684 ± 0.046 | +1.030 ± 0.060 | +0.894 ± 0.056 | +2.028 ± 0.085 | +0.44 | +0.19 |

2020 alone, by phase: MAE and gap to the line.

| Phase | n | v0 | v0 tuned | Own Elo | CFBD Elo | Last+HFA | Line | v0 − line | v0 tuned − line |
|---|---|---|---|---|---|---|---|---|---|
| wk0-2 | 19 | 19.04 | 19.75 | 16.89 | 15.63 | 16.18 | 14.75 | +4.290 ± 2.809 | +5.002 ± 2.581 |
| wk3-5 | 70 | 13.31 | 13.43 | 13.82 | 13.08 | 13.22 | 14.22 | -0.912 ± 0.851 | -0.787 ± 0.846 |
| wk6-9 | 141 | 14.34 | 14.36 | 14.70 | 14.38 | 15.13 | 13.14 | +1.201 ± 0.439 | +1.218 ± 0.447 |
| wk10+ | 269 | 12.52 | 12.56 | 13.07 | 12.96 | 14.67 | 12.35 | +0.170 ± 0.263 | +0.213 ± 0.263 |
| ccg | 9 | 11.97 | 12.18 | 11.84 | 13.28 | 10.97 | 11.78 | +0.192 ± 0.666 | +0.398 ± 0.624 |
| bowl | 23 | 12.70 | 12.80 | 13.44 | 12.65 | 15.16 | 11.98 | +0.721 ± 0.903 | +0.824 ± 0.813 |
| cfp | 3 | 15.66 | 14.97 | 19.98 | 15.58 | 20.30 | 16.17 | -0.506 ± 2.288 | -1.193 ± 2.784 |

v0 tuned − line by season and phase (MAE difference; n per cell is 3-290, so no SE shown; the paired SE by phase is above):

| Season | wk0-2 | wk3-5 | wk6-9 | wk10+ | ccg | bowl | cfp |
|---|---|---|---|---|---|---|---|
| 2014 | +2.85 | +1.35 | +0.78 | +0.12 | -0.56 | -0.74 | -2.73 |
| 2015 | +2.59 | +1.19 | +0.36 | +0.41 | +1.45 | -0.15 | +1.12 |
| 2016 | +1.61 | +0.63 | +0.40 | +0.33 | +1.04 | +1.28 | +4.00 |
| 2017 | +1.99 | +0.84 | +0.90 | +0.60 | +2.08 | -0.11 | +1.15 |
| 2018 | +1.35 | -0.12 | +0.63 | +0.60 | -0.26 | +0.84 | -1.18 |
| 2019 | +1.01 | +0.96 | +0.73 | +0.34 | -1.34 | -0.32 | +5.89 |
| 2020 (apart) | +5.00 | -0.79 | +1.22 | +0.21 | +0.40 | +0.82 | -1.19 |
| 2021 | +1.88 | +0.31 | +0.58 | +0.46 | -0.07 | +2.23 | +1.30 |
| 2022 | +1.70 | +1.10 | +0.36 | +0.28 | -0.14 | +0.01 | -0.19 |
| 2023 | +1.92 | +0.96 | +0.28 | +0.44 | -2.97 | +2.26 | -2.29 |
| 2024 | +1.86 | +0.76 | +1.07 | +0.22 | +0.02 | +1.33 | -0.10 |
| 2025 | +1.02 | +0.56 | +0.34 | +0.14 | +1.10 | +1.16 | -1.26 |

By week (regular season; 99 = postseason), MAE, pooled:

| Week | n | v0 | v0 tuned | HFA | Last+HFA | SRS | Elo own | CFBD Elo | Line |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 494 | 14.97 | 14.48 | 18.75 | 14.26 | 19.27 | 13.81 | 14.55 | 12.31 |
| 2 | 521 | 13.70 | 13.27 | 18.23 | 13.80 | 17.36 | 13.73 | 13.75 | 11.86 |
| 3 | 561 | 13.94 | 13.67 | 18.44 | 14.66 | 23.03 | 13.97 | 14.05 | 12.66 |
| 4 | 595 | 12.64 | 12.48 | 16.51 | 13.51 | 22.32 | 13.23 | 12.88 | 11.83 |
| 5 | 605 | 12.55 | 12.47 | 15.64 | 13.21 | 15.91 | 12.95 | 12.45 | 11.79 |
| 6 | 583 | 12.68 | 12.58 | 15.66 | 14.00 | 14.10 | 13.18 | 12.99 | 11.95 |
| 7 | 589 | 12.99 | 12.93 | 15.05 | 14.05 | 14.58 | 13.10 | 13.03 | 12.39 |
| 8 | 609 | 13.15 | 13.28 | 15.32 | 14.08 | 14.58 | 13.53 | 13.23 | 12.42 |
| 9 | 581 | 12.69 | 12.75 | 15.75 | 14.60 | 13.28 | 13.22 | 12.93 | 12.46 |
| 10 | 623 | 12.75 | 12.81 | 16.13 | 14.77 | 13.20 | 13.38 | 13.07 | 12.42 |
| 11 | 621 | 12.44 | 12.44 | 16.34 | 14.38 | 12.86 | 13.04 | 12.58 | 12.02 |
| 12 | 635 | 13.04 | 13.02 | 16.77 | 14.94 | 13.21 | 13.19 | 13.22 | 12.64 |
| 13 | 675 | 12.95 | 13.00 | 16.61 | 15.09 | 13.18 | 13.38 | 13.21 | 12.66 |
| 14 | 352 | 11.97 | 11.99 | 16.29 | 14.51 | 11.95 | 12.41 | 12.18 | 11.94 |
| 15 | 50 | 14.16 | 14.15 | 15.63 | 16.94 | 14.53 | 13.75 | 14.51 | 13.87 |
| 16 | 3 | 11.78 | 11.07 | 8.67 | 8.74 | 11.50 | 11.85 | 12.43 | 13.00 |
| 99 | 454 | 13.45 | 13.47 | 14.10 | 14.73 | 13.88 | 13.56 | 13.67 | 12.83 |

### By |predicted margin| bucket (CR-0 buckets), pooled, FBS-v-FBS

Favourite bias = mean(sign(pred)·(actual − pred)); positive = favourites beat the prediction. 'Line' columns use only games that have a line (all of them here).

| |pred| | n (v0) | MAE v0 | Fav. bias v0 | Fav. wins v0 | n (tuned) | MAE tuned | Fav. bias tuned | Fav. wins tuned | MAE line on v0's games |
|---|---|---|---|---|---|---|---|---|---|
| 0-3 | 1591 | 12.71 | +0.53 | 55.9% | 1538 | 12.55 | -0.33 | 54.3% | 11.94 |
| 3-7 | 1958 | 13.00 | -0.70 | 60.1% | 1948 | 13.05 | -0.42 | 60.5% | 12.28 |
| 7-14 | 2550 | 13.10 | +0.19 | 74.7% | 2524 | 13.04 | +0.07 | 74.3% | 12.43 |
| 14-21 | 1470 | 13.26 | +0.05 | 86.6% | 1450 | 13.03 | -0.68 | 85.9% | 12.35 |
| 21-28 | 655 | 13.73 | +0.75 | 94.4% | 705 | 13.54 | +0.08 | 94.2% | 12.90 |
| 28-100 | 327 | 12.45 | +0.10 | 98.2% | 386 | 12.70 | -0.95 | 98.2% | 11.55 |

## 7. FBS-v-FCS, apart

1252 pooled games. CFBD Elo exists on 21 of them; own Elo and SRS rate FCS teams (own Elo's mapping is the FBS-v-FBS one). Win probabilities are not comparable with the FBS-v-FBS ones (almost every game is a heavy favourite).

| Predictor | n | MAE | RMSE | Bias (pred − actual) | Straight-up | Brier | Log loss |
|---|---|---|---|---|---|---|---|
| v0 committed | 1252 | 15.56 | 19.40 | -2.77 | 91.7% | 0.0694 | 0.2446 |
| v0 re-tuned (all weeks) | 1252 | 15.78 | 19.68 | -3.63 | 90.9% | 0.0735 | 0.2540 |
| HFA only | 1252 | 27.41 | 32.40 | -25.46 | 92.7% | 0.1858 | 0.5635 |
| Last-season rating + HFA | 1252 | 17.51 | 22.09 | -10.20 | 88.3% | 0.0886 | 0.2971 |
| SRS | 1252 | 18.41 | 23.17 | -3.38 | 90.3% | 0.0852 | 0.3182 |
| Elo (own) | 1252 | 16.70 | 20.80 | -9.38 | 92.8% | 0.0675 | 0.2485 |
| CFBD Elo | 21 | 15.29 | 19.66 | -8.32 | 85.7% | 0.1502 | 0.5332 |
| Line (median) | 1159 | 12.47 | 15.67 | -0.30 | 94.0% | 0.0484 | 0.1730 |

Gap to the line: v0 +3.079 ± 0.289; v0 tuned +3.319 ± 0.297; own Elo +4.311 ± 0.324; last+HFA +5.067 ± 0.371. v0 tuned − v0: +0.227 ± 0.088.

By phase (MAE; FCS games are 91% weeks 0-5):

| Phase | n | v0 | v0 tuned | Own Elo | Last+HFA | SRS | Line | v0 − line | v0 tuned − line |
|---|---|---|---|---|---|---|---|---|---|
| wk0-2 | 836 | 16.51 | 16.75 | 16.82 | 17.60 | 17.61 | 12.97 | +3.564 ± 0.392 | +3.839 ± 0.399 |
| wk3-5 | 299 | 14.13 | 14.39 | 16.93 | 17.78 | 22.14 | 11.88 | +2.217 ± 0.462 | +2.458 ± 0.486 |
| wk6-9 | 33 | 11.85 | 10.73 | 15.09 | 16.14 | 12.76 | 10.22 | +1.967 ± 1.058 | +0.674 ± 1.100 |
| wk10+ | 84 | 12.60 | 13.10 | 15.26 | 16.27 | 15.25 | 10.73 | +2.013 ± 0.820 | +2.523 ± 0.924 |

By week (weeks 0-6): MAE and signed bias (pred − actual).

| Week | n | MAE v0 | MAE v0 tuned | MAE own Elo | MAE line | Bias v0 | Bias v0 tuned | Bias own Elo |
|---|---|---|---|---|---|---|---|---|
| 1 | 499 | 17.17 | 17.47 | 16.27 | 12.43 | -5.0 | -5.3 | -8.5 |
| 2 | 337 | 15.54 | 15.69 | 17.64 | 13.71 | -2.3 | -3.0 | -10.2 |
| 3 | 185 | 13.57 | 13.85 | 16.84 | 11.22 | -1.6 | -3.4 | -11.1 |
| 4 | 85 | 16.07 | 16.36 | 17.71 | 13.63 | +0.4 | -1.3 | -9.0 |
| 5 | 29 | 12.04 | 12.04 | 15.22 | 10.92 | -1.9 | -4.0 | -10.3 |
| 6 | 5 | 20.75 | 14.73 | 20.87 | 17.10 | +18.2 | +13.3 | +10.1 |

By season (MAE; gap to the line ± game SE):

| Season | n | v0 | v0 tuned | Line | v0 − line | v0 tuned − line |
|---|---|---|---|---|---|---|
| 2014 | 108 | 16.08 | 15.88 | 13.61 | +2.318 ± 0.889 | +2.111 ± 0.901 |
| 2015 | 105 | 17.03 | 16.86 | 14.62 | +1.277 ± 0.994 | +0.819 ± 1.069 |
| 2016 | 113 | 16.42 | 17.14 | 11.79 | +4.916 ± 1.113 | +5.691 ± 1.139 |
| 2017 | 98 | 16.04 | 16.92 | 14.19 | +1.924 ± 1.265 | +2.847 ± 1.354 |
| 2018 | 112 | 14.96 | 15.54 | 11.62 | +3.621 ± 0.944 | +4.095 ± 0.928 |
| 2019 | 114 | 13.44 | 13.80 | 10.85 | +2.432 ± 0.785 | +2.862 ± 0.818 |
| 2020 (apart) | 36 | 13.64 | 14.38 | 10.66 | +2.418 ± 1.004 | +3.290 ± 1.054 |
| 2021 | 117 | 16.10 | 16.37 | 12.82 | +3.285 ± 0.833 | +3.549 ± 0.828 |
| 2022 | 120 | 16.44 | 16.67 | 13.27 | +3.533 ± 0.960 | +3.805 ± 0.978 |
| 2023 | 118 | 14.79 | 14.85 | 11.75 | +3.169 ± 0.924 | +3.237 ± 0.952 |
| 2024 | 121 | 15.86 | 15.32 | 11.18 | +4.955 ± 0.934 | +4.456 ± 0.920 |
| 2025 | 126 | 14.26 | 14.64 | 12.38 | +1.881 ± 0.843 | +2.266 ± 0.892 |

By |predicted margin| bucket, pooled FBS-v-FCS:

| |pred| | n (v0) | MAE v0 | Fav. bias v0 | n (tuned) | MAE tuned | Fav. bias tuned | MAE line |
|---|---|---|---|---|---|---|---|
| 0-3 | 27 | 25.13 | +7.77 | 31 | 21.89 | -1.00 | 14.22 |
| 3-7 | 32 | 17.54 | -0.12 | 50 | 17.25 | +8.33 | 13.21 |
| 7-14 | 101 | 17.57 | +4.28 | 140 | 17.48 | +4.47 | 12.32 |
| 14-21 | 192 | 15.93 | +4.67 | 192 | 16.71 | +5.11 | 13.60 |
| 21-28 | 268 | 16.34 | +2.40 | 233 | 16.57 | +3.97 | 12.82 |
| 28-100 | 632 | 14.28 | -0.01 | 606 | 14.36 | -0.53 | 11.90 |

## 8. Re-tuning on every week (nested LOSO)

Objective: pooled MAE on FBS-v-FBS games of **all weeks** over the training seasons (the other counted seasons; 2020 never in training; 2020 held out with all 11). V0-2's objective used only week ≥ 10, title and postseason games. Constants for the held-out season come from that argmin; its predictions, σ and Brier use those constants.

**Final grid (1980 points):** λ [0.5, 1.0, 2.0, 3.0, 4.0, 6.0, 8.0, 12.0, 16.0, 24.0, 32.0]; κ [0.4, 0.55, 0.7, 0.85, 1.0, 1.15]; cap [14.0, 21.0, 28.0, 35.0, 50.0, 100.0] (100 = no cap: the largest margin in the data is 79, so 100 is the limit, not an edge); λ_fcs [0.125, 0.5, 2.0, 8.0, 32.0].

| Round | Grid change | Pick (full sample) | Dimensions with a pick on the edge |
|---|---|---|---|
| 0 | initial grid | λ 3, κ 0.85, cap 50, λ_fcs 0.5 | lam_fcs |
| 1 | lam_fcs + [0.125] | λ 3, κ 0.85, cap 50, λ_fcs 0.5 | none |

Round 0's λ_fcs 0.5 was the grid's lower edge, so 0.125 was added; the pick stayed 0.5, which is now interior. **Constants are interior to the grid** (every fold pick and the full-sample pick: λ, κ, λ_fcs and cap strictly inside their ranges, cap 100 aside).

Held-out fold picks:

| Season | λ | κ | cap | λ_fcs |
|---|---|---|---|---|
| 2014 | 3 | 0.85 | 50 | 0.5 |
| 2015 | 3 | 0.85 | 50 | 0.5 |
| 2016 | 3 | 0.85 | 50 | 0.5 |
| 2017 | 3 | 1 | 35 | 2 |
| 2018 | 3 | 0.85 | 50 | 0.5 |
| 2019 | 3 | 0.85 | 50 | 0.5 |
| 2020 (apart) | 3 | 0.85 | 50 | 0.5 |
| 2021 | 3 | 0.85 | 50 | 0.5 |
| 2022 | 3 | 0.85 | 50 | 0.5 |
| 2023 | 3 | 0.85 | 50 | 0.5 |
| 2024 | 3 | 0.85 | 50 | 0.5 |
| 2025 | 3 | 0.85 | 50 | 0.5 |

Eleven of 12 folds pick the full-sample point (2017 differs). The committed constants (λ 3, κ 0.7, cap 100, λ_fcs 2) score 13.056 on the all-weeks objective, rank 84 of 1980; the best point scores 12.966. In-sample numbers; the held-out comparison is in §4.

Top 15 grid points, all-weeks objective (11 counted seasons):

| λ | κ | cap | λ_fcs | pooled MAE |
|---|---|---|---|---|
| 3 | 0.85 | 50 | 0.5 | 12.9661 |
| 3 | 0.85 | 50 | 2 | 12.9715 |
| 3 | 0.85 | 100 | 0.5 | 12.9735 |
| 3 | 1 | 35 | 2 | 12.9782 |
| 2 | 1 | 35 | 2 | 12.9793 |
| 3 | 0.85 | 100 | 2 | 12.9839 |
| 2 | 0.85 | 50 | 0.5 | 12.9841 |
| 2 | 1 | 35 | 0.5 | 12.9854 |
| 3 | 1 | 50 | 2 | 12.9878 |
| 4 | 0.85 | 50 | 2 | 12.9900 |
| 3 | 1 | 35 | 0.5 | 12.9901 |
| 3 | 0.85 | 50 | 0.125 | 12.9907 |
| 4 | 0.85 | 100 | 2 | 12.9926 |
| 3 | 1 | 35 | 8 | 12.9928 |
| 4 | 0.85 | 50 | 0.5 | 12.9939 |

**Own Elo** (K × carryover, nested LOSO, mapping a·Δ + h·home refit per fold, home field fixed at 65 Elo): final grid K [4.0, 8.0, 12.0, 16.0, 24.0, 32.0, 48.0, 64.0], carryover [0.3, 0.45, 0.6, 0.75, 0.9, 1.0]; full-sample pick K 48, carryover 1; fold picks 2014: 48/1, 2015: 48/1, 2016: 48/1, 2017: 48/1, 2018: 48/1, 2019: 48/1, 2020: 48/1, 2021: 48/1, 2022: 48/1, 2023: 48/1, 2024: 48/1, 2025: 48/1. K is interior. Carryover 1.0 means no regression to the base between seasons, the upper limit of the parameter (a value above 1 has no meaning), so that pick sits at the limit of its range rather than at an edge that could be widened. In-sample pooled MAE (after mapping), K × carryover:

| K \ carryover | 0.3 | 0.45 | 0.6 | 0.75 | 0.9 | 1 |
|---|---|---|---|---|---|---|
| 4 | 15.696 | 15.497 | 15.307 | 15.143 | 15.040 | 15.047 |
| 8 | 14.826 | 14.596 | 14.442 | 14.342 | 14.301 | 14.330 |
| 12 | 14.408 | 14.211 | 14.082 | 14.000 | 13.954 | 13.974 |
| 16 | 14.203 | 14.017 | 13.888 | 13.804 | 13.752 | 13.758 |
| 24 | 14.019 | 13.832 | 13.697 | 13.596 | 13.524 | 13.512 |
| 32 | 13.951 | 13.758 | 13.615 | 13.504 | 13.417 | 13.388 |
| 48 | 13.948 | 13.754 | 13.597 | 13.467 | 13.365 | 13.321 |
| 64 | 14.011 | 13.823 | 13.662 | 13.525 | 13.408 | 13.353 |

## 9. Win probability: Brier and calibration (FBS-v-FBS, pooled, all weeks)

| | Brier | Brier − CFBD Elo (± SE) | Seasons with lower Brier than CFBD Elo | Brier − line (± SE) |
|---|---|---|---|---|
| v0 committed | 0.1814 | -0.0022 ± 0.0008 | 8/11 | +0.0094 ± 0.0009 |
| v0 re-tuned (all weeks) | 0.1808 | -0.0028 ± 0.0007 | 10/11 | +0.0087 ± 0.0009 |
| Elo (own) | 0.1879 | +0.0043 ± 0.0009 | 2/11 | +0.0158 ± 0.0011 |
| CFBD Elo | 0.1836 | – | – | +0.0115 ± 0.0010 |
| Line (median) | 0.1721 | -0.0115 ± 0.0010 | – | – |

Calibration, equal-count deciles of P(home win) (≈855 games each, all ≥ 200). Gap = observed − predicted; ✓ if |gap| ≤ 0.03.

| Decile | v0 pred / obs / gap | v0 tuned pred / obs / gap | Own Elo gap | CFBD Elo gap | Line gap |
|---|---|---|---|---|---|
| 1 (n 856) | 0.162 / 0.127 / -0.034 ✗ | 0.146 / 0.131 / -0.015 ✓ | -0.014 ✓ | -0.011 ✓ | -0.010 ✓ |
| 2 (n 855) | 0.308 / 0.280 / -0.029 ✓ | 0.291 / 0.275 / -0.016 ✓ | -0.008 ✓ | -0.022 ✓ | -0.033 ✗ |
| 3 (n 855) | 0.406 / 0.413 / +0.007 ✓ | 0.389 / 0.412 / +0.023 ✓ | +0.017 ✓ | +0.015 ✓ | +0.004 ✓ |
| 4 (n 855) | 0.490 / 0.467 / -0.024 ✓ | 0.477 / 0.480 / +0.002 ✓ | +0.017 ✓ | +0.004 ✓ | -0.003 ✓ |
| 5 (n 855) | 0.565 / 0.574 / +0.010 ✓ | 0.556 / 0.547 / -0.009 ✓ | +0.017 ✓ | +0.002 ✓ | -0.023 ✓ |
| 6 (n 855) | 0.636 / 0.619 / -0.017 ✓ | 0.630 / 0.626 / -0.004 ✓ | -0.005 ✓ | +0.017 ✓ | +0.031 ✗ |
| 7 (n 855) | 0.708 / 0.719 / +0.011 ✓ | 0.705 / 0.718 / +0.013 ✓ | +0.006 ✓ | +0.006 ✓ | +0.010 ✓ |
| 8 (n 855) | 0.781 / 0.766 / -0.015 ✓ | 0.784 / 0.770 / -0.014 ✓ | -0.013 ✓ | -0.006 ✓ | +0.026 ✓ |
| 9 (n 855) | 0.857 / 0.871 / +0.014 ✓ | 0.862 / 0.873 / +0.011 ✓ | +0.021 ✓ | +0.023 ✓ | +0.016 ✓ |
| 10 (n 855) | 0.942 / 0.959 / +0.017 ✓ | 0.949 / 0.965 / +0.016 ✓ | +0.017 ✓ | +0.012 ✓ | +0.009 ✓ |

Deciles outside ±3 points: v0 committed 1, v0 re-tuned (all weeks) 0, Elo (own) 0, CFBD Elo 0, Line (median) 2.

Brier = REL − RES + UNC + WITHIN on 10 equal-count bins (common set, 8,551 games with every predictor):

| Predictor | Brier | REL | RES | UNC | WITHIN |
|---|---|---|---|---|---|
| v0 committed | 0.1814 | 0.0004 | 0.0620 | 0.2437 | 0.0009 |
| v0 re-tuned (all weeks) | 0.1808 | 0.0002 | 0.0625 | 0.2437 | 0.0009 |
| HFA only | 0.2434 | 0.0004 | 0.0006 | 0.2437 | 0.0001 |
| Last-season rating + HFA | 0.2053 | 0.0002 | 0.0377 | 0.2437 | 0.0008 |
| SRS | 0.2049 | 0.0036 | 0.0418 | 0.2437 | 0.0009 |
| Elo (own) | 0.1879 | 0.0002 | 0.0552 | 0.2437 | 0.0009 |
| CFBD Elo | 0.1836 | 0.0002 | 0.0596 | 0.2437 | 0.0009 |
| Line (median) | 0.1721 | 0.0004 | 0.0714 | 0.2437 | 0.0010 |

## 10. What the C3 bar would compare a published rating against (reference values only)

The bar (`prereg/C1_overall_bar.md`) is for a published rating (L4) against v0; no L4 exists, so nothing is judged here. These are the v0 values its clauses compare with, on this harness:

1. Pooled MAE v0 13.056 (v0 re-tuned 12.978); an L4 would need to beat v0 by more than 2 paired SE and in ≥ 9 of 11 seasons. For scale: v0 tuned − v0 is -0.077 ± 0.021 pooled with 8 of 11 seasons; own Elo − v0 +0.268 ± 0.057.
2. Weeks 0-2 (MAE): v0 committed 14.32, v0 re-tuned (all weeks) 13.86, Last-season rating + HFA 14.03, CFBD Elo 14.14, Elo (own) 13.77, Line (median) 12.08. v0 does not beat both last-season rating and CFBD Elo there; v0 tuned has a lower MAE than both, within 1.7 paired SE (paired: vs last -0.169 ± 0.168, vs CFBD Elo -0.278 ± 0.180).
3. Brier: v0 0.1814, v0 tuned 0.1808, CFBD Elo 0.1836; seasons v0 tuned beats CFBD Elo on Brier 10/11 (v0: 8/11). Deciles outside ±3 points: v0 1, v0 tuned 0 of 10.
4. Constants interior to the grid: v0 re-tuned yes (§8); the committed v0 constants are inside the grid at rank 84.
5. Gap to the closing line (target ≤ 0.25 pooled): v0 +0.761 ± 0.049, v0 tuned +0.684 ± 0.046; by season and phase in §5, §6.

## 11. Isolation test

`backend/cfb/tests/test_no_benchmark_inputs.py` (SimpleTestCase, no database): (a) an AST scan of the model modules (`l1.py`, `cfp.py`, `bracket.py`, `ratings_table.py`, `cfb_rate_l1`, `cfb_cfp_project`, `cfb_render_cfp`, `cfb_build_cfp_tiles`, `api/cfb_views.py`) finds no reference to CFBDGameElo, CFBDEloWeekly, CFBGameLine, `cfbd_elo`, Elo fields, spreads or the `lines` relation; the scanner is itself tested on a planted reference; (b) every `load_games` call in a model module passes `with_benchmarks=False`; (c) `load_games(with_benchmarks=False)` does not select `cfbd_elo` and returns no Elo fields; (d) a fit with poisoned Elo/spread fields on the game rows is bit-identical. **The test found one real read:** `cfb_rate_l1` (the command that writes the published ratings) called `load_games`, which joined the Elo table into every game row (not used by the solver, but read). It now passes `with_benchmarks=False`. Check on the real data: ratings from the benchmark-free loader and the normal loader differ by at most 0.0e+00 (2025 final fit); Elo keys present in the benchmark-free rows: False. The backtest harness and this run still read the Elo table, as benchmarks.

