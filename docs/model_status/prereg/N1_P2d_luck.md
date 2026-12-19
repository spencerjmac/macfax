# N1 P2d pre-registration: luck-neutral game efficiencies before solving

Committed before any P2d result exists. Background: `prereg/N1_P2a0_hca.md` and `prereg/N1_P2a_natavg.md` (same harness, same bar; both failed), `evidence/N1/P1_report.md` (V). Harness: the 1b-3 walk-forward (`backend/backtesting/walkforward/`) and the P1 specs, unchanged except for the one candidate option below. Local database, read-only; no deploy; `PipelineConfig` unchanged. Branch `audit/ncaa-p2d`.

## Question

A team's game efficiency includes free-throw and three-point shooting that is largely luck at the single-game level: a team's FT% in one game says little beyond its season FT%, and an opponent's 3P% in one game says little about the defence. P2d asks whether replacing that part of each game's points with its expected value, before the solve, improves the walk-forward forecast.

## Box data

`TeamGameStats.ftm`, `fta`, `fg3m`, `fg3a` (and `fga`, `pts`). A row's shooting is adjusted only if its box is present and consistent: `fga > 0`, `0 ≤ ftm ≤ fta`, `0 ≤ fg3m ≤ fg3a`; otherwise its adjustment is 0 (actual points). Reported per season: rows, rows with a box, rows failing consistency, rows where `pts ≠ 2·fgm + fg3m + ftm` (not used, only reported), league FT% and 3P%.

## Runs

All runs use the 1b-3 / P1 walk-forward exactly as in P2a0/P2a: D-I v D-I games played to a final, seasons 2012–2026, each game predicted from a solve over games dated D−1 or earlier; as-of national averages; as-of HCA blended with the prior HCA at 1800; recency λ 0.004; importance weights on; other constants as in 1b-3. Counted seasons 2014–2020 and 2022–2026 (12); 2012, 2013 and 2021 reported apart, not judged. σ per forecaster per fold as in 1b-3.

**V, baseline.** The P1 spec `("V", 3, 0.5, 6, 90, 0)`, live constants in every season (pooled MAE 8.8659 in P2a0/P2a).

**VL, the candidate.** V with the game points rescored before the solve of day D (cutoff C = D−1). For each team i, from its own rows dated on or before C with a consistent box (D-I v D-I rows, the solve's rows):

- as-of FT%: `p_FT(i) = (FTM_i + k_FT · L_FT) / (FTA_i + k_FT)`, `L_FT` = the league FT% over the same rows (all teams, dated ≤ C);
- as-of 3P%: `p_3(i) = (3PM_i + k_3 · L_3) / (3PA_i + k_3)`, likewise.

`k_FT` and `k_3` (attempts) are fixed per season S before it starts, by empirical Bayes on season S−1's final D-I team totals: `k = p̄(1 − p̄) / τ²` with `τ² = var_i(p_i) − mean_i(p̄(1 − p̄) / a_i)` (`p_i` team rate, `a_i` its attempts, `p̄` pooled rate); if `τ² ≤ 0`, the team rate is not used (all teams get `L`). So early in the season every team is near the league rate, and the team's own rate takes over as its attempts pass k. The values are reported.

For a row in which team s shoots (its own row for offence; the opponent's shooting for the defence of the row's team), the points change by

`Δ(s) = [FTA_s · p_FT(s) − FTM_s] + 3 · r · [3PA_s · p_3(s) − 3PM_s]`.

Free throws are always fully replaced by their expected makes. Three-pointers are pulled toward the as-of rate by the fraction r (r = 0: actual 3PM; r = 1: expected 3PM). Possessions are unchanged (they do not depend on makes). Everything else in the solve, the forecast, the totals and the HCA estimate are as in V (the HCA estimate uses actual margins).

**Variants:**

- **d1, defence only.** `raw_de = 100 · (opp_pts + Δ(opponent)) / poss`; `raw_oe` actual.
- **d2, offence and defence.** also `raw_oe = 100 · (pts + Δ(team)) / poss`.

**r** is chosen by nested leave-one-season-out over r ∈ {0, 0.25, 0.5, 0.75, 1}, separately for d1 and d2: for each counted season h, the r with the lowest pooled margin MAE over the other 11 counted seasons (ties: the smaller r); 2012, 2013 and 2021 use the pick on all 12. r is bounded by construction (0 and 1 are natural limits), so there is no grid-edge rule. Each variant is judged on its held-out results (each counted season under its own fold's r). The per-fold picks are reported.

## Checks

- Closure (unit test): when every team's game FT% and 3P% equal its as-of rate and the league rate (nothing deviates), VL equals V to 1e-10, for d1 and d2 and every r.
- Closure (real data): with k = 0, each team's Δ summed over its rows dated ≤ C is 0 (its adjusted makes equal its actual makes), at the start-check cutoffs; max |Σ Δ| reported (expected about 1e-12).
- Start check (numpy vs `compute_adjusted_ratings --as-of`) as in P1, must pass; V compared with the P2a run (max |diff| of the day arrays).

## Bar (each variant, held-out, against V, 12 counted seasons pooled)

Same bar as P2a0 and P2a. Paired differences VL − V on the same games; SE = the larger of the paired game SE and the season-block SE (seasons as clusters).

A variant passes if all hold:

1. **Gain** (either): (a) pooled Δ MAE < −2 SE; or (b) Δ MAE < −2 SE on February and March games (pooled over the counted seasons) **and** Δ MAE(Nov) ≤ +1 SE.
2. **No bucket worse.** No month (Nov–Apr) and no games-played bucket (0, 1–3, 4–6, 7–10, 11–15, 16–20, 21+) with Δ MAE > +1 SE.
3. **Totals.** |pooled totals bias of VL| ≤ |pooled totals bias of V|.

No correction for two variants and no choice between them by result; if both pass, both are reported and the ruling picks. Pass → recommend for a ruling; no config or code default changes in P2d (the option is off unless asked).

## Reported, not bars

- Pooled and per-season MAE, Brier, Δ vs V ± SE, seasons better (2012, 2013, 2021 apart); games-played, month and V-predicted-margin buckets with Δ ± SE; totals bias and MAE.
- Tails at predicted |margin| ≥ 25 (also ≥ 20, ≥ 30): favourite-side bias `mean(sign(m)·(m − actual))`, n, MAE, per run and on V's games.
- Per-fold r picks and the training MAE of every r (all-12 pooled, per variant).
- k_FT and k_3 per season; the size of the adjustment (mean |Δ| per row from FT and from 3P at r = 1, at the season's last day).

## Order

1. This file, committed.
2. Box loader fields, option, checks, tests.
3. V and VL (d1, d2 × 5 r) solves; LOSO picks; held-out tables; pass or fail per line per variant; the report.
