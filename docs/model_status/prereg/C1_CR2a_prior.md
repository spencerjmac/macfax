# C1 CR-2a: preseason team prior for L1, score-based part (pre-registration)

Committed on branch `audit/cfb-rating-cr2a` (from main `cbb6fbf`, which contains CR-3a, CR-3c, CR-3c-2 and DATA-1) at the start of task CR-2a, before any CR-2a result exists. Local DB read-only, CFBD cache only (no network; no CFBD call), `L1_V0` unchanged, `OMP_NUM_THREADS=1`. Harness: the CR-3c-2 harness (`evidence/C1/cr3c2/cr3c2_run.py`); CR-2a adds `evidence/C1/cr2a/`.

## Pass rule (from the task, verbatim)

A variant passes if it **beats the baseline by > 2 paired SE pooled, or by > 2 SE in weeks 0–2 with no phase worse by > 1 SE; constants interior; ties go to the simplest; 2026 confirmation not worse by > 1 SE.**

## Definitions fixed here

- **Sample.** FBS-v-FBS games, as-of (each game predicted from games dated, US Eastern, strictly before its date), 11 counted seasons 2014–2019 and 2021–2025 pooled. 2020 and FBS-v-FCS games are reported apart and do not enter the rule. Phases as in CR-0/CR-1 (wk0-2, wk3-5, wk6-9, wk10+, ccg, bowl, cfp); a phase cell with fewer than 30 games cannot trigger "worse by > 1 SE".
- **Paired SE.** Game SE: SD of the per-game difference of absolute errors / √n. Season-block SE reported beside it. "Beats by > 2 SE" and "worse by > 1 SE" use the game SE.
- **Bias** = predicted − actual home margin. **Brier** = Φ(pred/σ) with a per-fold σ: SD of the predictor's residuals on the training seasons, same game class (for a nested variant, its held-out predictions on those seasons).
- **Gap closed** = (MAE_baseline − MAE_variant) / (MAE_baseline − MAE_oracle), pooled FBS-v-FBS; also for wk0-2.

## Baseline

v0 committed constants (`L1_V0`: cap 100, λ 3, κ 0.7, λ_fcs 2) + CR-3a HFA (a) (last season's final free HFA, held all season) + CR-3c-2 FCS (b-held) (last season's final free FCS level held all season; each FCS team's deviation shrunk toward its last-season deviation with κ 0.7, λ_fcs 2).

**Chain start.** DATA-1 loaded 2005–2013 games, so the chain now starts in **2005** (no rating, HFA or FCS prior in 2005) and runs every season through 2026; 2013 still uses the cached CFBD 2013 games, as in CR-1 through CR-3c-2. This baseline differs from CR-3c-2's only through the start (2014's priors then come from a 2013 fit that itself had a prior). Checks, reported: the same configuration started in 2013 reproduces CR-3c-2's `pred_bheld` within 1e-3 per game; the 2005-start vs 2013-start difference (MAE, by season).

## Lags

`R_y` = the baseline chain's final rating for season y (full-season fit, centred on the FBS mean; FCS teams carry their effective rating, as the baseline's prior does). The variants below read `R_{y−1}` … `R_{y−4}` for season y, from earlier seasons only. **The lags are the baseline's finals for every variant** (a variant's own finals are not fed forward); one sensitivity run feeds the chosen variant's own finals forward (reported, not in the rule).

## Step 1: oracle ceiling (leaky, labelled)

Prior for season y = `R_y` itself (that season's final), κ = 1, fade λ = 3 (current), no floor, HFA and FCS as baseline. Not a candidate; it defines the gap.

## Step 2: variants (FBS team prior only; HFA and FCS treatment unchanged)

The penalty on FBS team t at cutoff c is `L_tc · (r_t − μ_t)^2`.

- **Prior mean** `μ_t = κ · s_t · Σ_j w_j R_{y−j}(t) / Σ_{j: t in R_{y−j}} w_j`, j = 1..4: a weighted mix of the last 1–4 finals (weights renormalised over the lags the team has; no lag → 0, as now), regressed toward the FBS mean (0) by κ. `s_t` = 1 except in the coach variants.
- **Fade** without floor: `L_tc = k` (prior weight k/(k + games), the current mechanism, λ = k).
- **Fade with floor** f: `L_tc = max(k, f·g_tc/(1 − f))`, g_tc = team t's games before cutoff c, so the weight is max(k/(k + g), f).
- **New head coach** (one constant c): `s_t = c` if team t has a new head coach in season y, else 1. **New** = the coach with the most games for t in y−1 (CFBD `/coaches`, DATA-1 table `CFBCoachSeason`; ties: the lowest coach id) is not among t's coaches in y. A team with no coach rows in y−1 or y (e.g. Idaho 2007–2012, teams up from FCS) is "not new" (s = 1); counts reported.

Variants, all four reported in full:

| Variant | tuned |
|---|---|
| **M** mix + fade | w (simplex), κ, k |
| **MF** M + floor | w, κ, k, f |
| **MC** M + new-coach shrink | w, κ, k, c |
| **MFC** M + floor + coach | w, κ, k, f, c |

Decomposition (reported, not a candidate): **M1** = lag 1 only (w = (1,0,0,0)), κ and k tuned (the v0 re-tune of κ/λ on this baseline).

**Nested LOSO.** For each held-out season, the constants are the argmin of pooled FBS-v-FBS all-weeks MAE over the other counted seasons (2020 and 2026: all 11 counted seasons; 2020 and 2026 are never in training). The held-out predictions form the variant's backtest.

**Grids** (initial; one pre-set widening):

| constant | initial | widened once if a pick is at that outer edge |
|---|---|---|
| w | simplex over 4 lags, step 0.1 (286 points) | none (a weight of 0 = a shorter mix; exempt from "interior") |
| κ | 0.5, 0.6, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95, 1.0, 1.1 | low 0.3, 0.4; high 1.2, 1.3 |
| k | 1, 1.5, 2, 3, 4, 6, 8, 12 | low 0.5, 0.75; high 16, 24, 32 |
| f | 0, 0.05, 0.1, 0.15, 0.2, 0.3 | high 0.4, 0.5 |
| c | 0, 0.2, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0 | none |

**Interior** = the full-sample pick and every fold's pick are not at an edge of the final grid for κ, k, f, c. f = 0 (MF/MFC) and c = 1 (MC/MFC) mean the added part does not help: such a pick fails interior. c = 0 is an edge. If any pick is at a widenable outer edge, that constant's grid is widened once (the values above) for that variant and the selection is rerun; an edge pick after that fails interior.

## Selection and ties

A variant passes when the rule above holds (pooled or wk0-2 clause, interior, 2026). If more than one passes, the candidate is the one with the lowest pooled MAE; a **tie** is a pooled difference between two passing variants within 1 paired game SE (between those two), and goes to the simpler, in the order M, MF, MC, MFC. A failing variant is not modified and rerun in this task.

## 2026 confirmation

2026 is not used in any CR step. Its games are read from the local DB as stored when the run starts (completed with scores; count and last date reported). Each variant predicts 2026 with the constants chosen on all 11 counted seasons. **Not worse by > 1 SE**: 2026 FBS-v-FBS pooled MAE, variant − baseline ≤ +1 paired game SE. FBS-v-FCS and 2026 phases reported, not in the rule.

## Step 3: data check for CR-2b (no model)

Seasons loaded per table for player game stats, rosters, transfers, talent, recruiting (local DB, read only); and a diff of the cfb team and venue rows the DATA-1 games ingest re-upserted against DATA-1's pre-write dump (`~/macfax-runs/cfb-data-2005/pre_data1_cfb_tables.dump`, read with `pg_restore` to text; no database is restored).

## Reported

MAE, bias (wk0-2 especially) and Brier by phase and season, FBS-v-FBS and FBS-v-FCS, for baseline, oracle, M1 and the four variants; paired differences with game and block SE; gap to the closing line (cached lines only); chosen constants per fold and full-sample (weights, κ, k, f, c); share of the oracle gap closed; new-coach counts by season; the equivalence checks (variant code at w = (1,0,0,0), κ 0.7, k 3, f 0, c 1 reproduces the baseline within 1e-6).

## Not decided here

Nothing in `L1_V0`, `cfb_rate_l1` or the site changes. A pass is evidence for a later ruling.
