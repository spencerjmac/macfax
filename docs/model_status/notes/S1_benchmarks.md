# S1: AdjEM, Four Factor Index and WAB against external benchmarks

Run 2026-12-13, read-only (local DB, read-only session). Code: `backend/backtesting/scorecard/` and `manage.py scorecard_s1`. Reports and summaries (no Torvik values): `evidence/N1/S1_adjem_vs_torvik_*`, `evidence/N14/S1_ffi_vs_oliver_*`, `evidence/N6/S1_wab_vs_torvik_*`. Card statuses are not changed here.

## Headlines

| Row | Comparison | Result |
|---|---|---|
| N1 AdjEM | MacFax as-of vs Torvik as-of, 63,566 walk-forward games, 12 counted seasons | **Torvik better.** MAE +0.413 for us (block SE 0.064), worse in 12/12 seasons; Brier +0.0062 (block SE 0.0009), worse in 11/12 |
| | by month | Nov +1.73, Dec +0.33, Jan +0.06, Feb +0.02, Mar +0.03. The gap is the start of the season |
| N14 FFI | our weights 0.47/0.24/0.21/0.08 vs Oliver 0.40/0.25/0.20/0.15, 64,395 games, held out | **Ours slightly better.** MAE −0.015 (block SE 0.006), better in 10/12; Brier −0.0005 (block SE 0.0002), 10/12 |
| | vs free coefficients per fold | Both trail fitted weights (ours +0.019, Oliver +0.034). Fitted shares are stable at eFG 0.40, TOV 0.26, REB 0.25, FTR 0.08 |
| | vs AdjEM, same games | The index trails AdjEM by 0.23 MAE (better in 1/12 seasons). It is a profile, not a forecaster |
| N6 WAB | stored WAB vs Torvik WAB, 2019–2026 | **Same order.** Spearman 0.989–0.999 (2021 lowest). Mean ours − Torvik −0.2 to +0.45 a season (+1.0 in 2021) |
| | at-large picks, Selection Sunday, 7 tournaments | Ours 233/255, Torvik 237/255, NET 225/255. Ours minus Torvik by season: −1, −3, 0, 0, +1, 0, −1 |

## Method

**(1) AdjEM vs Torvik**
- Games and our margins: the 1b-3 run (`games_tuned.npz`, commit 3a5f082). The games were rebuilt from the DB and checked equal to the file.
- Torvik: per-season daily bundles. A file dated D includes D's games, so a game on D uses the file dated D−1.
- Same forecast formula for both (`forecast_game_unrounded`). For Torvik, avg = that day's mean adjoe/adjde across its file.
- **Primary treatment:** HCA and σ fitted per forecaster per leave-one-season-out fold (training = the other counted seasons' games).
- **Check:** the 1b-3 as-of daily HCA for both, σ per forecaster per fold. MAE +0.348 (block SE 0.068), worse in 11/12. Same conclusion.
- Paired SEs: game and season-block, as the N1 pre-registration defines them.

**(2) FFI weights**
- As-of raw four-factor margins through D−1 (`compute_team_metrics` definitions, both-box games only), z-scored across D-I that day: the `ffi_raw` formula.
- Margin = β·(index difference) + H·home. β, H and σ are fitted per fold, the same way for both weight sets.
- `ffi_adj` (adjusted margins) was not rebuilt as-of. The weight comparison applies to it unchanged, but its numbers would differ.

**(3) WAB**
- Ours: stored `TeamSeasonRatings.wab`, full-season rows and pre-tournament rows.
- Torvik: the file dated Selection Sunday, and the last file on or before the season's final game. Later files roll to next season's preseason, with 0-0 records.
- At-large: the pool is D-I minus auto bids minus `ineligible.csv`. Each metric picks its top N, where N is the season's at-large count in `seed_lists.csv`.

## Caveats

- **Torvik's early-season numbers may not be true as-of.**
  - Every bundle was rebuilt 2026-12-01 (Last-Modified). Torvik's November ratings lean on his preseason projections.
  - We cannot tell whether the historical preseason projections were made before each season or later, with a model fitted on data that includes it.
  - The record check rules out files that knew later games. It cannot rule out a retro-fitted prior.
  - So the November gap (1.73 MAE) is the least certain part. From January on, the gap is small: 0.06 in January, 0.02–0.03 in February and March (about 2 SE).
- **Our side of the gap is the known prior problem.**
  - 1b-3 found our model loses to last season's rating in November, and that the 2020 projection file is broken.
  - 2020 is our worst season against Torvik (+1.08).
- **Torvik coverage:**
  - 2012–2014 bundles start Jan 31, so 2014, a counted season, is compared on 2,104 of 5,508 games.
  - From 2015 on, every game is covered.
- **Record check:**
  - Torvik's W+L counts D-I games only through 2019. From 2020 it includes non-D-I opponents.
  - For 2020–2025 our DB lacks many non-D-I games (Torvik ahead for 35–48% of team-days). 2026 matches 99%.
  - The excess never shrinks over time (≤0.5% of steps), which is the signature of missing games, not of a file that knew later games.
  - Side finding: **our DB is missing non-D-I games for 2020–2025.** Not checked further; D-I ratings don't use them.
- **WAB bubbles differ:** ours is the #45 team by our ratings; Torvik's is his own. Level differences are expected; order is the test.

## Torvik terms

- No published terms of use found (S0). The site serves the bundles publicly, and its 410 notice directs automated users to them.
- Use here: private benchmark only, never a model input, never displayed or redistributed.
- 16 requests on 2026-12-13, 2 s or more apart (15 bundles plus one retry after a timeout).
- Raw files are at `~/Workspace/macfax-runs/scorecard-s1/torvik_raw`, outside git. Nothing committed holds a Torvik rating, WAB or team row.
