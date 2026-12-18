# C1 CR-3d: context adjustments to L1 predictions (pre-registration)

Committed on branch `audit/cfb-rating-cr3d` (from main `684b73b`) at the start of task CR-3d, after the coverage check (step 0) and before any CR-3d result (one clarification of the interior rule for T, amended in a second commit, also before any result). Local DB read-only, CFBD cache only (no network, no CFBD call), no deploy, `L1_V0` and every constant in the repo unchanged, `OMP_NUM_THREADS=1`. CR-3d adds `evidence/C1/cr3d/`.

## 0. Coverage (done before this file; `evidence/C1/cr3d/cr3d_coverage.json`)

On the harness's eval rows 2014–2026 (FBS-v-FBS n 9,860; FBS-v-FCS n 1,415):

| input | FBS-v-FBS all | FBS-v-FBS worst season | FBS-v-FCS all |
|---|---|---|---|
| venue coordinates (CFBGame.venue) | 99.97% | 99.75% | 100% |
| venue elevation | 99.77% | 99.22% | 99.93% |
| campus coordinates, both teams (CFBTeam.home_venue) | 99.97% | 99.75% | 100% |
| campus elevation, both teams | 100% | 100% | 100% |
| kickoff date (CFBGame.start_date) | 100% | 100% | 100% |
| previous game known, both teams | 93.6% | 86.1% | 21.8% |

Every input is above 90% of FBS games, so the task proceeds. "Previous game known" is not missing data for FBS teams: the 6.4% are a team's first game of the season. For FCS teams it is missing (their games against FCS opponents are not in the data), which is why FBS-v-FCS rest is mostly unknown. Campus = the team's **current** home venue (a stadium change within a city moves it a few miles; 25 FBS-v-FBS non-neutral games are played more than 50 miles from the home team's current campus venue and are handled by the home-travel term below). Elevation is in metres (CFBD).

## Baseline

The working L1 as CR-3b ran it, uncapped: v0 + HFA (a) + FCS (b-held) + MC (CR-2a full-sample) + R (γ 1.5): `pred_base` in the committed `evidence/C1/cr3b/cr3b_preds.npz` (same row order as the CR-2a harness, checked on margin, season and game ids). Context adjustments act on the **prediction only**: the ratings, priors and HFA fit are not changed.

## Components and the bundle

P = baseline prediction (home − away). The bundle's prediction is

**P' = s · m(type) · P + τ · (d_away − d_home)/1000 + ρ · (r_home − r_away) + α · (g_away − g_home)/1000**

- **(a) scale s** (all games). Post-hoc: motivated by CR-3b's descriptive finding (baseline calibration slope 0.963; ×0.95 gave −0.014 MAE in-sample), so its gain is not an independent discovery.
- **(b) game-type multipliers m(type)**: m_bowl (phase bowl, non-CFP bowls), m_cfp (phase cfp), m_ccg (phase ccg); m = 1 for every other game. They multiply s.
- **(c) travel τ** (points per 1,000 miles): d_x = great-circle miles from team x's campus venue to the game venue (d_home ≈ 0 for campus games; both travel at neutral sites). Missing distance → term 0.
- **(d) rest ρ** (points per day): r_x = days (Eastern dates) since team x's previous game of the season, clipped to [5, 14]; first game of the season → 14; an FCS team's unknown rest → 7. Bowls and playoff games are mostly both-long-rest (difference 0 after the clip).
- **(e) altitude α** (points per 1,000 m) with threshold T (m): g_x = max(0, E_venue − max(E_campus,x, T)), the venue's height above both the team's own campus and T. Missing elevation → term 0.

**Grids** (each widened at most once, in the direction of an edge pick, to the value in brackets): s 0.80…1.10 step 0.01 [0.70…1.20]; m_bowl, m_cfp, m_ccg 0.30…1.50 step 0.05 [0…2.00]; τ −2.0…4.0 step 0.1 [−4…8]; ρ −0.50…0.50 step 0.02 [−1.0…1.0]; α −4…8 step 0.25 [−8…16]; T {500, 750, 1000, 1250, 1500, 1750} [+250 below, +2000 above].

**Fit.** All constants of a model jointly minimise pooled FBS-v-FBS all-weeks MAE (raw margin) over the fit seasons, by coordinate descent on the grids from the identity (s = m = 1, τ = ρ = α = 0, T 1000), (α, T) searched jointly, sweeps until no constant changes (max 30). **Nested LOSO**: each counted season (2014–2019, 2021–2025) predicted with constants fit on the other 10; 2020 and 2026 with constants fit on all 11. Constants fit on FBS-v-FBS games are applied to every game (FBS-v-FCS reported, not fitted). **Interior** = every fold's and the full-sample pick of every bundle constant is off its grid's edge after at most one widening (a pick of 0 for τ, ρ or α, or of 1 for a multiplier, is an interior value; T is not identified when α = 0, so a T pick counts for interior only when that fit's α ≠ 0).

## Pass rule (from the task)

The **bundle** (a–e together) passes if, on the 11 counted seasons FBS-v-FBS (held-out, LOSO), against the baseline:

1. it beats the baseline by **> 2 paired SE pooled**, **or** by **> 2 SE in a target slice** with **no phase worse by > 1 SE** — and
2. its constants are **interior** — and
3. **2026** FBS-v-FBS (partial: to 2026-12-12, no bowls or playoff) is **not worse by > 1 SE**.

**Target slices** (two; either can trigger, multiplicity noted): **bowls** = phase bowl (non-CFP bowls); **title games** = conference title games and CFP games together (phases ccg ∪ cfp). Phases for "worse": wk0-2, wk3-5, wk6-9, wk10+, ccg, bowl, cfp; a phase cell under 30 games cannot trigger "worse". Paired SE = SD of the per-game difference of absolute errors / √n; season-block SE beside it. 2020 and FBS-v-FCS are reported and do not enter the rule.

## Ablation (reported, no rule)

Each component (a, b, c, d, e) **alone** (other constants at identity) and the bundle **without** it (the rest refit), each in the same nested LOSO, against the baseline and (drop-one) against the bundle; pooled, by phase, the target slices, 2026; constants per fold.

## Reported

MAE, bias (prediction − margin) and Brier by phase and season, FBS-v-FBS and FBS-v-FCS apart, the bowl and title-game slices (and ccg, cfp apart), 2020 and 2026 apart; constants per fold and full-sample; descriptive feature distributions. Brier = Φ(pred / σ) with σ per held-out season = SD of that model's residuals on its fit seasons (same game class; the fold's constants), so no test-season information enters σ.

## Not decided here

Nothing in `L1_V0`, `cfb_rate_l1`, the stored ratings or the site changes. A pass is evidence for a later ruling, not an adoption.
