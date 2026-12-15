# S4: NBA Adjusted Net and matchup forecast, Four Factor weights, Crystal Ball

2026-12-15, branch audit/scorecard, `manage.py scorecard_s4` at 7232d05. Local DB read-only. Card statuses are
unchanged; these are inputs for Spencer's rulings.

Evidence:

- `evidence/B2/S4_matchup_*` (matchup and Adjusted Net)
- `evidence/B1/S4_ffi_*` (Four Factor weights)
- `evidence/B6/S4_crystal_ball_*` (Crystal Ball)

## (1) Adjusted Net and the matchup forecast (B1, B2)

Walk-forward 2005–2026 on the games and method of the 2026-11-28 centring follow-up: 23,142 games. Its margin MAE
(9.972) and total bias (+4.59 un-centred, −1.63 re-centred) reproduce exactly.

| Forecaster | Margin MAE | Brier | Total MAE (bias) |
|---|---|---|---|
| Adjusted Net, re-centred | 9.972 | 0.2115 | 14.77 (−1.63) |
| Adjusted Net, prod (un-centred) | 9.972 | 0.2115 | 15.44 (+4.59) |
| Raw net rating | 10.104 | 0.2125 | 14.84 (−1.54) |
| Last season's rating (2006+) | 10.757 | 0.2301 | 15.59 (−2.24) |
| Home court only | 11.100 | 0.2434 | 15.85 (−1.57) |

- **Opponent adjustment beats raw net rating** by 0.13 points of MAE (block SE 0.01), in all 22 seasons. That is a
  small gain.
- It beats last season's rating by 0.73 (20/21 seasons) and home court by 1.13 (22/22).
- Totals: the re-centred engine beats raw net by 0.06 (22/22). **Prod's totals are biased +4.59 points.**
- **Margins are not identical before and after centring game by game.** The forecast is multiplicative, so the
  shift moves margins by 0.05 points on average and 0.7 at most. Accuracy (MAE and Brier) is identical to three
  decimals.

**538 Elo, 2005–2015, 11,603 matched games** (`nbaallelo.csv` ends in 2015; `nba-forecasts/` on GitHub holds no
data, only links to projects.fivethirtyeight.com, which was not fetched):

| Forecaster | Margin MAE | Brier |
|---|---|---|
| Adjusted Net, re-centred | 9.353 | 0.2068 |
| 538 Elo (margin = diff/28) | 9.327 | 0.2056 |
| 538 Elo frozen at our weekly cutoff | 9.340 | 0.2061 |
| Raw net rating | 9.475 | 0.2080 |

- **Elo is level or slightly ahead.** Adjusted Net minus Elo: MAE +0.027 (block SE 0.021), Brier +0.0012 (block SE
  0.0006). Ours is better in 4/11 seasons on MAE and 3/11 on Brier.
- Freezing Elo at our cutoff removes its within-week updating and shrinks the gap to +0.014 MAE (block SE 0.022).
- 538's margin is not a stored forecast; it is derived from the Elo difference by their ÷28 rule. The win
  probability is their stored forecast.

**Not covered:** the live matchup page uses `NBAModelCalibration` HCA, σ and OLS scale (fit on the same season's
data) and full-season ratings, not this as-of setup. Injury adjustments are not scored.

## (2) Four Factor Index vs Oliver (B1)

Same games; margin fitted on other seasons as a + b × (weighted z difference), so only the weights differ. The
site's weights (0.48/0.34/0.12/0.06) were derived on 2016–2026, so 2005–2015 is out of sample.

| Weights (eFG/TOV/OREB/FTr) | MAE, all | MAE, 2005–15 | MAE, 2016–26 |
|---|---|---|---|
| Site | 10.055 | 9.450 | 10.663 |
| Oliver 40/25/20/15 | 10.047 | 9.442 | 10.656 |
| Fitted (mean shares 0.50/0.24/0.18/0.08) | 10.008 | 9.397 | 10.624 |
| Adjusted Net (reference) | 9.974 | 9.355 | 10.597 |

- **The site's NBA weights do not beat Oliver's**: +0.008 MAE (block SE 0.014), better in 9/22 seasons, and no
  better even on 2016–2026, where they were derived.
- **Fitted weights beat both** (site minus fitted +0.046, block SE 0.013). They put much less on turnovers (0.24
  vs 0.34) and more on offensive rebounding (0.18 vs 0.12).
- Every four-factor index trails Adjusted Net.

## (3) Crystal Ball (B6)

2016–2026, 11 champions. Leave-one-out refits every threshold on the other 10 seasons by the backtest command's
own rule and grids. A team is flagged at k or more of 10 criteria; the simple rules flag the same number per
season.

| Flagged at | Crystal Ball, leave-one-out | Best record | Top net rating | Flagged per season |
|---|---|---|---|---|
| ≥10 | 5/11 | 4/11 | 4/11 | 2.00 |
| ≥9 | 9/11 | 8/11 | 7/11 | 3.73 |
| ≥8 | 10/11 | 9/11 | 8/11 | 4.73 |

- **The checklist catches 1–2 more champions than the simple rules** out of 11. That is too few seasons to
  separate from chance.
- Champion's mean rank in its season: checklist 2.82 (leave-one-out), record 3.09, net rating 3.36.
- **2026 is the only season the shipped thresholds never saw**: New York passes 9/10 and ranks 5th (record 6th,
  net rating 5th).
- Champions failing criteria when held out: 2018 GSW, 2022 GSW, 2023 DEN (4 failures), 2024 BOS, 2025 OKC, 2026 NYK.

**A shipped threshold no longer fits the current MPR.** The star-player rule (best roster MPR ≥ 5) was set in
June. After the 2026-11-18 MPR recompute, 2024 Boston's best is 4.49, so it fails; the same selection rule on
2016–2025 now gives ≥ 4. Whether prod shows this depends on prod's MPR values, which were not read.

## Caveats

- Local DB, not prod. The local NBA ratings rows are re-centred; prod's are not. The walk-forward rebuilds ratings
  from game rows, so only (3) reads stored rows, and ranks and z-scores are unaffected by centring.
- The Crystal Ball's FFI criterion uses weights derived on 2016–2026 and is not refit.
- 538 data: CC BY 4.0 (FiveThirtyEight). The raw file is outside git.
