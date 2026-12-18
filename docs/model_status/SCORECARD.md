# Metric scorecard

2026-12-15 (NCAA AdjEM row updated 2026-12-18 for the V rollout). One row per metric (17): how its accuracy is measured, our result, what it was compared with, and the grade. The numbers come from the S1–S5 audit runs (notes in `notes/`, summaries in `evidence/<card>/S*_*`). The card for each metric carries its grade and the full evidence trail; this page is the summary.

- **Grades are Spencer's rulings** (S6, 2026-12-15), applied to the evidence. The page does not compute them. Card statuses (Validated, Partial, In-sample, …) are unchanged and measure something different: how the evidence was gathered, not how well the metric does.
- **Local DB, not prod.** Every number below was produced on the local DB in a read-only session. It differs from prod in ways that matter (see Caveats).
- **Block SE** clusters by season. **Game SE** clusters by game. With 5–22 seasons, block SEs are rough.

## Grades

| Grade | Rule |
|---|---|
| **A** | Beats or matches the best competitor tested. |
| **B** | Beats naive baselines, trails the best competitor slightly. |
| **C** | Beats naive baselines but clearly trails, has no competitor, or its edge is within chance. |
| **D** | In-sample, no better than naive, or a wide closure miss. |
| **F** | Wrong on the site now. |

How the rule was applied:

- A *competitor* is another published metric or published weights, run on the same games or players. Our own refits (for example per-fold fitted four-factor weights) are references, not competitors.
- *Naive baselines* are last season's rating, home court only, raw net rating, a null forecaster, and top-N AdjEM at the same count for the checklists.
- F is a live defect, and it overrides the other letter. Where a row shows "B; F on site until A3", B is the model's accuracy and F is what prod shows today.

**Count: A 2 · B 8 · C 6 · D 1** (17 metrics; the two F conditions are shown inside their rows).

## Scorecard

| Metric (card) | How accuracy is measured | Our result | Comparison | Grade |
|---|---|---|---|---|
| **NCAA Four Factor Index**, team, raw (N14) | Held-out game margin and win probability. Margin = β × (index difference) + H × home, β, H and σ fitted on the other seasons, same fit for each weight set. 64,395 games, 12 seasons (S1). | Our weights 0.47/0.24/0.21/0.08 beat Oliver's: MAE −0.015 (block SE 0.006), better in 10/12 seasons; Brier −0.0005 (0.0002), 10/12. | Oliver's 40/25/20/15 weights: beaten. Reference: weights fitted per fold beat both (ours +0.019 MAE, Oliver +0.034). The index trails AdjEM by 0.23 MAE: it is a profile, not a forecaster. | **A** (raw) |
| **NCAA AdjEM** (N1) | As-of walk-forward: ratings through the day before predict each game; HCA and σ fitted per fold. 63,566 games, 12 counted seasons (S1, S2). | Live 1.0 prior: margin MAE 9.221, Brier 0.1833 (S2). **V (model 2.0, live for 2027 since 2026-12-18), P1 held-out walk-forward on 66,970 games: MAE 8.869 vs 9.266 for 1.0 (−0.397, SE 0.075; 12/12 seasons), Brier 0.1780 vs 0.1839.** | Beats last season's rating by 0.65 MAE (block SE 0.08; 11/12 seasons) with the 1.0 prior; V beats it by 0.999 (SE 0.039; 12/12). **Torvik beats the 1.0 prior** by 0.413 MAE (block SE 0.064), 12/12 seasons; Brier +0.0062 (0.0009). By month: Nov +1.73, Dec +0.33, Jan +0.06, Feb +0.02, Mar +0.03. On the ADJ-0 games Torvik leads 1.0 by 0.426 and V by 0.032 (SE 0.010). | **B** (not re-graded) |
| **NCAA matchup forecast** (N2) | Same walk-forward through the matchup formula (`forecast_game_unrounded`), 12 seasons (S2). | Margin MAE 9.221, Brier 0.1833, total MAE 14.05 (bias −1.08). | Last season's rating 9.873 / 0.2018 / 15.08; home court only 11.118 / 0.2300; constant total 15.20. Loses to last season's rating in November (10.89 vs 10.12) and in 2020. No outside matchup forecast (closing line, Elo) tested. | **B** |
| **NCAA WAB** (N6) | Order agreement with Torvik's WAB, 2019–2026; at-large picks at Selection Sunday, 7 tournaments, 255 at-large bids (S1). | Spearman 0.989–0.999 (2021 lowest). Picks 233/255. | Torvik 237/255, NET 225/255. Ours minus Torvik by season: −1, −3, 0, 0, +1, 0, −1. | **B** |
| **NCAA MPR** (N4) | Next-season lineup prediction: season S ratings predict S+1 five-man segments (D-I v D-I), possession-weighted squared error per 100, cross-fit by game id, same players and segments for every forecaster; 2022–2026 (S3). | Beats the null forecaster by 85.6 MSE. | **EvanMiya BPR is ahead** by 2.73 (game SE 0.74, block SE 1.13; better in 4/5 seasons), about 3% of MPR's gain over null. MPR's box prior alone is worse (+5.72, 0/5). Torvik PRPG/BPM not compared (captcha). | **B** |
| **NCAA Wins Added** (N5) | Closure: team sum of player W.Add (replacement level held out) vs D-I wins minus an average D-I team's expected wins on the same schedule, per 30 games, 2021–2026 (S3). | r 0.93–0.96, slope 0.61–0.85 (2026: 0.61), intercept −5.9 to −7.3. Descriptive; no forward test. | Team AdjEM on the same fit: slope 0.61–0.67, r 0.95–0.98. No competitor: Torvik WAR not checked. Constants come from two seasons. | **C** |
| **NCAA Crystal Ball** (N8) | Leave-one-champion-out: refit every threshold on the other non-exempt champions, check the held-out one. 2005–2026 without 2020; 19 non-exempt champions (S2). | Keeps 11–12 of 19 champions at 2.1–2.4 flagged per season. In-sample 19/19 is by construction. | Top-N AdjEM at the same N: 10 of 19. An edge of 1–2 champions, within chance. | **C** |
| **Trapezoid** (N9) | Same leave-one-champion-out (S2). | Strict refit keeps 18 of 19 at 5.7 teams per season. The shipped Q flags 7.9 per season and catches 19 in-sample. | Top-N AdjEM at the same N: 17 (strict), 19 (shipped Q); its Final Four rate is higher at the shipped N. No edge shown. 2006 Florida alone sets Q. | **C** |
| **NCAA Landscape** title line (N9) | Same leave-one-champion-out (S2). | 18 of 19 champions at 5.6 teams per season. | Flags exactly the teams top-N AdjEM flags: same champions, same title and Final Four rates. The top-3 average and the 4.6 distance add nothing beyond an AdjEM rank cut. 2015 Duke alone sets the 4.6. | **C** |
| **NCAA Player Four Factor Impact** (N14) | Closure of player impacts against team four-factor margins (in-sample: the factor RAPM is fitted on the same segments), plus next-season lineup prediction (S3). | Per factor r 0.91–0.98, but slopes 1.04–1.63: summed impacts understate team margins by 20–40%. Lineup prediction is +33.5 MSE worse than MPR (block SE 3.3), 0/5 seasons. | Beats the null forecaster, but removes only 59–72% of what MPR removes. Letting the fit choose the factor weights does not help. | **D** |
| **NBA MPR** (B3) | Next-season stint prediction with the existing scorer (`eval_stints`): season Y ratings score season Y+1 stints, same players and stints per panel, joined on NBA person id (S5). | MPR gain 31.34 vs 23.16 (RAPTOR) over 17 seasons; 30.34 vs 25.10 (LEBRON) over 10. | MPR minus RAPTOR −8.19 (block SE 1.57, 17/17), PREDATOR −8.22 (1.32, 16/17), LEBRON −5.24 (0.54, 10/10). Held-out 2006–2015 sources: RAPTOR −4.61 (1.36), 10/10. Players with ≥500 minutes only: RAPTOR −3.26 (0.82). DARKO not used (no stated terms). | **A** |
| **NBA Adjusted Net** (B1) | As-of walk-forward through `forecast_game`, 2005–2026, 23,142 games, weekly cutoffs (S4). | Margin MAE 9.972, Brier 0.2115. Totals: prod bias +4.59, re-centred −1.63. | Raw net rating 10.104, last season's 10.757, home court 11.100. 538 Elo 2005–2015 (11,603 games) is slightly ahead: MAE +0.027 (block SE 0.021), Brier +0.0012 (0.0006); ours better in 4/11 seasons. | **B; F on site until A3** |
| **NBA matchup forecast** (B2) | Same walk-forward and games (S4). | As above; total MAE 14.77 re-centred vs 15.44 on prod. | As above; the live page's calibration and injury adjustments are not scored. | **B; F on site until A3** |
| **NBA Four Factor Index** (B1) | Held-out game margin, same method as the NCAA row, on the 23,142 walk-forward games (S4). | Site weights 0.48/0.34/0.12/0.06: MAE 10.055. | Oliver 10.047 (site minus Oliver +0.008, block SE 0.014; better in 9/22). Fitted weights 10.008 (shares .50/.24/.18/.08): site trails by 0.046 (0.013). Adjusted Net 9.974. | **B** |
| **NBA Wins Added** (B4) | Closure: team sum of stored W.Add vs actual and schedule-adjusted wins per 82 games, pooled within season, 2006–2026 (S5). | r 0.918, slope 0.74, RMSE 4.91 (schedule-adjusted: 0.915, 0.71). One W.Add is about 0.74 wins. Team Adjusted Net reaches r 0.966. | RAPTOR WAR, 2006–2022: r 0.965, slope 1.00, RMSE 3.26; it closes better in 17/17 seasons. No forward test of W.Add. | **C** |
| **NBA Crystal Ball** (B6) | Leave-one-champion-out on the 10 criteria, 2016–2026, 11 champions, flagged at ≥k of 10 (S4). | At ≥9: 9/11 champions at 3.73 flagged per season. At ≥10: 5/11; at ≥8: 10/11. | Same-size rules: best record 8/11, top net rating 7/11 at ≥9. An edge of 1–2 champions in 11 seasons. | **C (F if prod criteria blank)** |
| **CFB power rating L1 v0** (C1) | As-of walk-forward, every week: each game predicted from games dated strictly before it; FBS-v-FBS, 2014–2019 and 2021–2025 (11 seasons, 8,551 games), 2020 and FBS-v-FCS apart (CR-1). | Margin MAE 13.06 (all weeks). Re-tuned on every week in nested LOSO: 12.98 (−0.077 ± 0.021 vs committed constants; the committed constants stay). Brier 0.1814. | Beats last season's rating (14.32), home field only (16.36) and in-house SRS (15.50) in 11/11 seasons; CFBD Elo 13.19 (10/11); own Elo 13.32 (8/11). Trails the closing line (median of providers, 12.29) by +0.761 ± 0.049, in 0 of 11 seasons; target ≤ 0.25 not met. Weeks 0–2: 14.32, worse than last season's rating (+0.292 ± 0.165) and CFBD Elo (+0.182 ± 0.175); gap to line +2.24. FBS-v-FCS: 15.56 vs line 12.47. | **B** |

## What the conditions mean

- **F until A3 (NBA Adjusted Net, NBA matchup).** Prod's NBA ratings are not centred. The fix, Option A (`aa10c6f` on `feat/nba-ratings-recentre`), is not on main; the validation plan ships it as step A3 (audit order item 2, "NBA centring A2 → A3"). Margin accuracy is unaffected (MAE and Brier are the same to three decimals before and after centring). What is wrong on the site is totals (+4.59 points too high on average in the walk-forward; the B1 card records +4 to +13) and the Luck chart (B8). Local ratings are already centred, so this is a prod-only defect.
- **F if prod criteria blank (NBA Crystal Ball).** The B6 card records that the prod page's seed data and criteria were blank in September, and the local seeds are filled. **The prod page was not checked in this audit**, and `PROD_CHECKS.md` has no B6 check. The grade is C until someone looks.

## Caveats on the grades

- **A for NBA MPR rests on a test the recipe was tuned on.**
  - The native-1 recipe was chosen on this same metric, using 2017–2025 targets. On the held-out 2006–2015 sources MPR still leads RAPTOR (−4.61, 10/10), by about a third as much as on 2016–2022 (−12.98).
  - Every LEBRON season falls in the tuned period, so there is no held-out LEBRON comparison.
  - MPR is fitted on our own play-by-play processing, the same that builds the stints it is scored on. RAPTOR and LEBRON use other processing. The size of this advantage is not measured.
  - 2014+ RAPTOR is a different model from 2001–2013 RAPTOR, which this run cannot separate from the tuning effect.
- **NCAA MPR and EvanMiya are not independent.** MPR's box prior is trained on EvanMiya ratings, and the two correlate at r 0.94 (2025). Local MPR also differs from prod's (the 2026 top 10 matches the reviewed prod list in 5 of 10).
- **AdjEM's gap to Torvik is mostly November.** Torvik's early-season values may rest on a preseason prior built after the fact; the rebuild date of the bundles is 2026-12-01. From January the gap is 0.02–0.06. Discounted, the gap is small; taken at face value it is 1.73 points in November. These numbers are for the 1.0 prior; V closes most of the gap on the P1 games (0.426 to 0.032), and V is what 2027 runs on, while 2005–2026 stay 1.0.
- **The NCAA FFI A is for the raw index.** The adjusted four factors (`ffi_adj`) were not rebuilt as-of, so they were not tested; the same weights apply to them, but their numbers would differ.
- **NBA FFI grade is for the weights.** The index does not forecast as well as Adjusted Net (+0.080 MAE for the site weights).
- **Player Four Factor Impact is graded D on the closure basis.** It does carry next-season signal (it beats the null), but its closure is in-sample and misses by 20–40%.
- **The checklists are graded on few champions.** NCAA 19, NBA 11. A 1–2 champion edge is inside noise. The NCAA leave-one-out runs use today's stored Selection Sunday rows, not as-of rows.
- **NBA W.Add's comparison is in-sample for every metric** (end-of-season values against the same season's wins), so RAPTOR WAR's lead is a closure lead, not a forecasting one.
- **The star-player criterion in the NBA checklist no longer fits the local MPR** (best roster MPR ≥ 5; 2024 Boston is 4.49 now, so it fails). Whether prod shows this depends on prod's MPR, which was not read.
- **CFB L1 v0's B is Spencer's ruling, set before the numbers were read; the numbers carry caveats.** The closing line is a benchmark, not a competitor, and v0 trails it by 0.76 MAE (target ≤ 0.25). In weeks 0–2 v0 is worse than last season's rating and CFBD Elo (within about 1–1.7 paired SE); on FBS-v-FCS games it trails the line by 3.1. Re-tuning on every week gains 0.08 pooled but is worse than the committed constants in 2014, 2017, 2020 and 2024. The win-probability σ is a per-fold value, not the 16.28 constant. Local DB, not prod; the line rule is the median of providers (the older consensus-else-median rule scored 12.35).

## Data and terms

- **Torvik:** private benchmark only, never a model input, never displayed or redistributed. Raw files are outside git; no committed file holds a Torvik rating. Torvik's player CSV returned a captcha and was not retried.
- **538:** Elo (to 2015) and RAPTOR (to 2021-22) from the public GitHub `fivethirtyeight/data`, CC BY 4.0. Raw files are outside git.
- **DARKO:** not used. darko.app's pages state no terms for its CSV downloads, so the condition for private benchmarking was not met.
- **EvanMiya:** the local dump. **LEBRON:** the local `data/nba/lebron-data-*.csv`.
- **Evidence rule:** committed files hold derived scores only.

## Where each result came from

| Step | Code | Evidence | Note |
|---|---|---|---|
| S1 AdjEM, Four Factor, WAB vs Torvik | `1bbdc85` | `evidence/N1`, `N14`, `N6` (`S1_*`) | `notes/S1_benchmarks.md` |
| S2 NCAA matchup, Crystal Ball, Trapezoid, Landscape | `f99dcd4` | `894830b`: `evidence/N2`, `N8`, `N9` (`S2_*`) | `notes/S2_matchup_checklists_records.md` |
| S3 NCAA MPR, W.Add, player FFI | `c104d22` | `fccb10c`: `evidence/N4`, `N5`, `N14` (`S3_*`) | `notes/S3_player_metrics.md` |
| S4 NBA Adjusted Net, matchup, FFI, Crystal Ball | `7232d05` | `36eec14`: `evidence/B1`, `B2`, `B6` (`S4_*`) | `notes/S4_nba_team_metrics.md` |
| S5 NBA MPR, W.Add | `cf73427` | `55b5cb9`: `evidence/B3`, `B4` (`S5_*`) | `notes/S5_nba_player_metrics.md` |
| P1 NCAA V prior (held-out), R-prep, prod rollout | `583b663` (P1), `531d450` (R-prep), `277ff23` (guard) | `evidence/N1/P1_*`, `R_prep/`, `rollout/` | `prereg/N1_P1_prior.md` |
| CR-1 CFB L1 v0 every week, baselines | branch `audit/cfb-rating-cr1` | `evidence/C1/cr1_results.md`, `evidence/C1/cr1/` | `prereg/C1_overall_bar.md` |

## What would move a grade

- **NBA Adjusted Net and matchup:** shipping A3 clears the F. They stay B while 538 Elo is ahead.
- **NCAA AdjEM:** the November gap is the early-season prior (1b-3 found it loses to last season's rating before December). Closing it is what separates B from A. V (P1) closes most of it on the held-out games and has been live for 2027 since 2026-12-18; whether that moves the grade is Spencer's ruling. V has no live out-of-sample record yet (the first 2.0 forecasts are logged by the 2026-12-19 nightly), and 2005–2026 remain 1.0.
- **CFB L1 v0:** weeks 0–2 (an early-season prior that beats last season's rating and Elo) and the FBS-v-FCS level; the gap to the closing line must fall from 0.76 toward 0.25 for an A.
- **NCAA matchup:** a comparison with an outside matchup forecast (closing line, Elo). The prod forecast log is the free out-of-sample record.
- **NCAA MPR:** the head-to-head on a model that does not train on EvanMiya, or Torvik PRPG/BPM if a lawful route exists.
- **Both W.Add rows:** a forward test (does W.Add predict next season's wins), and an NCAA competitor (Torvik WAR).
- **All three checklists (and the Landscape line):** more seasons; they cannot be separated from top-N rating cuts on 11–19 champions.
- **NCAA Player FFI:** an out-of-sample closure, or a decision about whether it is a descriptive metric.
