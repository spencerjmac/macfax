# C1 CR-2b-2: roster information on top of the MC preseason prior (pre-registration)

Committed on branch `audit/cfb-rating-cr2b2` (from main `92bba86`, which contains CR-2a and CR-2b-1) at the start of task CR-2b-2, before any CR-2b-2 result exists. Local DB read-only, CFBD cache only (no network, no CFBD call), `L1_V0` unchanged, `OMP_NUM_THREADS=1`. Harness: the CR-2a harness (`evidence/C1/cr2a/cr2a_run.py`: baseline chain from 2005, batched affine solver); CR-2b-2 adds `evidence/C1/cr2b2/`. Features: `evidence/C1/cr2b/roster_features.csv` (CR-2b-1), as committed.

## Pass rule (from the task, verbatim)

A variant passes if it **beats MC by > 2 paired SE pooled, or by > 2 SE in weeks 0–2 with no phase worse by > 1 SE; constants interior; ties go to the simplest; 2026 not worse by > 1 SE.** The share of the CR-2a oracle gap closed is reported.

## Definitions fixed here

- **Baseline = MC** as CR-2a ran it: v0 + HFA (a) + FCS (b-held), chain from 2005, FBS prior mean μ_MC = κ · s_t · (weighted mix of the last 4 baseline finals), with CR-2a's per-fold constants (weights, κ, k, c) from `cr2a_report.json`. Its predictions must reproduce CR-2a's `pred_MC` within 1e-6 (checked; also: each variant at a = 1 and every other coefficient 0, at MC's k, reproduces MC).
- **Window.** Rule sample: FBS-v-FBS games, as-of every game, seasons **2017–2019 and 2021–2025** (8 seasons, pooled); 2020 reported apart; 2026 = confirmation. 2014–2016 are not used (2014–2015 have no defensive box stats, so S = 2015–2016 lack the defensive features, and 2014–2016 rosters are partial). **2021** (stale source rosters, partly fixed in CR-2b-1) is in the rule sample; every result is also reported **without 2021** (excluded from training and evaluation, folds refit); a pass that holds only with 2021 is flagged.
- Phases, paired game SE, block SE, bias, Brier (per-fold σ from the predictor's held-out residuals on the training seasons, same class), "phase worse" (cells of ≥ 30 games) as in CR-2a.
- **Gap closed** (CR-2a oracle: that season's own final as prior, leaky): total = (MAE_CR2a-baseline − MAE_variant) / (MAE_CR2a-baseline − MAE_oracle); increment over MC = (MAE_MC − MAE_variant) / (same denominator). Pooled and weeks 0–2.

## Features (from roster_features.csv, season S, team t)

- `ret_off` = mean of the returning shares of passing, rushing and receiving yards; `ret_def` = mean of the shares of tackles, TFL+sacks, PBU+INT; `ret_all` = mean of the six.
- `qb` = returning starting QB (1/0).
- `z_tal`, `z_rec` = talent composite and 4-class recruiting mean, standardised within the season over its FBS teams.
- From 2021: `tin_off` / `tin_def` = mean over the same categories of transfers-in production as a share of t's own S−1 total; `tout_off` / `tout_def` likewise for transfers out; `tin_all`, `tout_all` = means of six.
- Missing values (teams up from FCS, missing talent) → the season's FBS mean of that feature; counts reported.

## Variants (FBS prior mean only; everything else as MC)

Let m = the mean of μ_MC over the season's FBS teams, D_t = μ_MC,t − m.

| variant | prior mean μ'_t |
|---|---|
| **A** | m + D_t · (a + b · ret_all) |
| **A-s** | m + D_t · (a + b1 · ret_off + b2 · ret_def) |
| **B** | A + c · qb inside the scale |
| **B-s** | A-s + c · qb inside the scale |
| **C** | B + d · z_tal + e · z_rec (additive, points) |
| **C-s** | B-s + d · z_tal + e · z_rec |
| **D** | C + f · tin_all + g · tout_all inside the scale |
| **D-s** | C-s + f1 · tin_off + f2 · tin_def + g1 · tout_off + g2 · tout_def inside the scale |

"-s" = offense and defense shares as separate terms; whether they add is decided by the tie rule (the split form is the more complex one).

**D and D-s** need transfers (2021+): they are fit and tested on **2021–2025 only** (5 seasons, LOSO inside those), compared with MC on the same games, and reported as such; they are not pooled with the 2017–2025 rule sample.

**Fitting (nested LOSO).** For each held-out season, on the other rule-sample seasons (2020 and 2026: all of them): for each fade k in CR-2a's grid {1, 1.5, 2, 3, 4, 6, 8, 12} (floor 0), the coefficients θ are fit by **least absolute deviations** (minimising pooled FBS-v-FBS all-weeks MAE of the as-of predictions, which are affine in θ), within box bounds; k = the grid value with the lowest training MAE. **Bounds:** a ∈ [−2, 4]; scale slopes (b, c, f, g) ∈ [−4, 4]; level coefficients (d, e) ∈ [−20, 20] points per SD.

**Interior** = in the full-sample fit and every fold: k is not at an edge of its grid, and no coefficient is at a bound (tolerance 1e-6). A k at the outer edge widens its grid once (0.5, 0.75 / 16, 24, 32); a coefficient at a bound widens that bound once (doubled); an edge or bound after that fails interior.

## Selection and ties

Passing variants among A–C-s: candidate = lowest pooled MAE; a tie (pooled difference within 1 paired game SE between two passing variants) goes to the simpler, order A, A-s, B, B-s, C, C-s. D / D-s become the candidate only if they pass on 2021–2025 and beat the A–C candidate (or MC if none passes) on 2021–2025 by > 1 paired SE.

## 2026 confirmation

Constants fit on all rule-sample seasons (D: 2021–2025). 2026 FBS-v-FBS MAE, variant − MC ≤ +1 paired game SE. 2026 games as stored in the local DB (count and last date reported).

## Era check (step 2, descriptive)

At the full-sample k of C-s (D-s for transfers), θ is fit on 2017–2019 and on 2021–2025 separately, with game-bootstrap SEs (200 resamples); coefficient differences reported in SE. Cross-era MAE: each era's fit applied to the other era vs that era's own fit (in-sample, labelled). Feature means by season reported.

## Reported

MAE, bias (weeks 0–2 especially) and Brier by phase and season for MC and every variant; paired differences with game and block SE; with and without 2021; fitted coefficients per fold and full-sample; gap closed; which features carry the gain (the A → B → C ladder, split vs combined, and leave-one-feature-out refits of the full-sample C-s / D-s, in-sample, labelled); missing-feature counts.

## Not decided here

Nothing in `L1_V0`, `cfb_rate_l1` or the site changes.
