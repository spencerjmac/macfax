# C1 CR-2b-3: a recruiting level term on the MC prior, walk-forward (pre-registration)

Committed on branch `audit/cfb-rating-cr2b3` (from main `d151b91`, which contains CR-2a and CR-2b-1/2) at the start of task CR-2b-3, before any CR-2b-3 result exists. Local DB read-only, CFBD cache only (no network, no CFBD call), `L1_V0` unchanged, `OMP_NUM_THREADS=1`. Harness: the CR-2a harness (`evidence/C1/cr2a/cr2a_run.py`, executed unchanged up to its grid section, as CR-2b-2 did), then a one-constant fit; CR-2b-3 adds `evidence/C1/cr2b3/`.

## This variant is post-hoc

It was **derived from CR-2b-2's result, after seeing it**: CR-2b-2 (`evidence/C1/cr2b2_results.md`) found that the pre-registered candidate D-s owed its gain to the 4-class recruiting mean (a level term of about +5 points per SD in the prior mean; leave-one-out +0.02 to +0.05 MAE), not to returning production or transfers, with a fit that moved between eras. The variant below keeps only that term, with one constant, and tests it walk-forward so that no fit season is later than the test season. Because the term was chosen after seeing 2017–2025 results, the 2014–2025 walk-forward is **not an independent test**; the 2026 confirmation is the only season not used in any CR step, and the label stands on every number reported.

## Baseline

**MC** as CR-2a ran it: v0 + HFA (a) + FCS (b-held), chain from 2005, FBS prior mean μ_MC,t = κ · s_t · (weighted mix of the last 4 baseline finals), with CR-2a's per-fold constants (weights, κ, c, fade k) from `cr2a_report.json` (`selection.MC.picks`). Predictions must reproduce CR-2a's `pred_MC` within 1e-4 (CR-2a stored float32). **Caveat, stated now:** MC's per-fold constants were picked in CR-2a's nested LOSO and so used later seasons; they are essentially identical across folds (weights [0.7, 0, 0.1, 0.2], κ 1.0, c 0.9, k 3 or 4), and they are held fixed here for both MC and R, so the comparison isolates γ. A walk-forward re-pick of MC's constants is not done.

## Variant R

Prior mean for FBS team t in season S: **μ'_t = μ_MC,t + γ · z_t**, where z_t = the team's mean recruiting rating over classes S−3..S (CFBRecruit.rating, recruits matched to the team, high-school class years as in CR-2b-1's `rec_avg4`), z-scored within season over the season's FBS teams (mean 0, SD 1 over teams with a value; a team with no rated recruits gets z = 0; counts reported). Class S is the signing class for season S (known before the season). The fade (k, from MC's per-fold value), HFA, FCS level and everything else are MC's. **One constant γ** (points of rating per SD). The feature is recomputed from the DB for 2014–2026 (CR-2b-1's CSV starts at 2015); it must reproduce the CSV's `rec_avg4` for 2015–2026 within 1e-6 (checked).

## γ fit

γ is the minimiser over fit seasons of pooled FBS-v-FBS all-weeks MAE of the as-of predictions (affine in γ), over the grid **γ ∈ {−4, −3.75, …, 12}** (step 0.25). Each fit season uses its own MC constants (the CR-2a fold picks for that season).

- **Walk-forward (the test).** For each test season S, γ is fit on the **counted seasons earlier than S** (2020 is never in a fit; the first test season needs ≥ 3 fit seasons, so the tests are **2017–2019 and 2021–2025**, fit on 2014–2016, 2014–2017, …). 2020 is tested apart (fit on 2014–2019). **2026** is tested with γ fit on all 11 counted seasons 2014–2025.
- **Nested LOSO (comparison only).** For each counted season, γ fit on the other 10 counted seasons (held-out predictions for all 11 counted seasons, and for 2020 and 2026 on all 11).
- **γ by season**: the walk-forward γ per test season, the LOSO γ, the full-sample γ, and each season's own best γ (descriptive, in-sample).

**Interior** = the full-sample γ, every walk-forward fold's γ and every LOSO fold's γ are not at an edge of the grid (−4 or 12). If any is at an edge, the grid is widened once, to [−8, 24], and rerun; an edge pick after that fails interior. (γ = 0 is interior; it means the term does not help.)

## Pass rule (from the task)

R passes if it **beats MC by > 2 paired SE pooled (walk-forward, 2017–2019 + 2021–2025, FBS-v-FBS), or by > 2 SE in weeks 0–2 with no phase worse by > 1 SE; the constant is interior; and 2026 is not worse than MC by > 1 SE** (2026 FBS-v-FBS MAE, R − MC ≤ +1 paired game SE). Paired SE = SD of the per-game difference of absolute errors / √n (game SE); season-block SE beside it. A phase cell with fewer than 30 games cannot trigger "worse". 2020, FBS-v-FCS and 2014–2016 (fit-only seasons) do not enter the rule.

## Sensitivity: talent composite instead of recruiting (no choosing)

Same form with z_t = the CFBD talent composite of season S (CFBTeamTalent), z-scored within season over FBS teams (missing → 0), one γ_T, the same grids and walk-forward. Talent exists from 2015, so fit seasons are 2015+ and the first test season is 2018 (fit 2015–2017); tests 2018–2019 and 2021–2025, 2020 apart, 2026 confirmation. R is also reported on exactly these games. Nothing here selects anything; T is not a candidate.

## Reported

MAE, bias and Brier by phase and by season, for baseline (CR-2a), oracle (CR-2a), MC, R (walk-forward and LOSO), T; weeks 0–2 bias by week; paired differences with game and block SE (overall, by phase, by season); γ tables; **share of the CR-2a oracle gap closed** (total = (MAE_base − MAE_variant) / (MAE_base − MAE_oracle); increment over MC; pooled and weeks 0–2; 2026). Brier = Φ(pred / σ) with σ per test season = SD of that predictor's residuals on the test season's **fit seasons** (same game class; for R the predictions on those seasons use that season's γ, i.e. in-sample on the fit seasons; the same rule for MC), so no test-season information enters σ. Feature coverage (teams without recruits) by season.

## Not decided here

Nothing in `L1_V0`, `cfb_rate_l1` or the site changes. A pass is evidence for a later ruling, not an adoption.
