# S0: competitor data for the metric scorecard

Date: 2026-12-13. Read-only inventory: local files, plus one test request per public source.

Intended use (model-validation plan, D4): private benchmark only. Never a model input, never displayed, never redistributed. The "Usable" column answers for that use. It is a reading of the terms, not legal advice.

**Evidence tags:** **[T]** seen in today's test request · **[L]** seen in a local file · **[M]** from memory, not verified.

## Bottom line

- **Ready now, no new download:** EvanMiya (NCAA players, 2010–2026, with the gaps below), LEBRON (NBA, 2016–2026), BBRef advanced (NBA, 2022–2026), NCAA NET at Selection Sunday (2019–2026, no 2020), KenPom final 2026 table.
- **Best new source:** Torvik's per-season bulk archives of daily team ratings (2010–2027). They give an as-of external baseline for the walk-forward tests.
- **Blocked:** NCAA's official team sheets (stats.ncaa.org refused the request).
- **Three problems to settle before scoring** (details at the end): the 2023 EvanMiya block is missing 1,000 players; third-party dumps are committed to git; Sports Reference bars using its data with AI or machine learning.

## 1. What is already local

| Data | Where | Seasons | Fields | Notes |
|---|---|---|---|---|
| EvanMiya player leaderboard dump | `backend/ncaa/analytics/player_value/bpr/evan_miya_reference.py` (tracked) | 2010–2026 (season = ending year) | rank, name, team, OBPR, DBPR, BPR, possessions, box OBPR, box DBPR, box BPR, adj team off eff, adj team def eff, adj team margin, +/- | 2010–2022, 2024, 2025: about 2,700–3,000 players each. **2023: 1,951 parsed, ranks 1001–2000 missing.** **2026: top 200 only.** The parser's names differ from the source headers: `raw_*` is box BPR, `on_court_ortg/drtg` and `net_rtg` are the "adj team" columns, `value_extra` is +/- |
| EvanMiya 2026-27 players | `~/Workspace/data5600_project1/data/evanmiya_bpr_2026_27.csv` (tracked in that repo) | 2026-27 preseason, scraped Sep 25 | the above plus position, role, class, EvanMiya player id, portal flag | 5,477 rows. In the rows checked, everything except OBPR/DBPR/BPR is 0 or NA |
| EvanMiya 2026-27 teams | same folder, `evanmiya_team_ratings_2026_27.csv` | 2026-27 preseason | ranks, OBPR, DBPR, BPR, tempo, home rank, kill shots, preseason rank, W/L | 365 rows. A possible preseason baseline for 2027 |
| EvanMiya, keyed by player id | `backend/backtest_output/bpr_suite/ratings_2025_evanmiya.json` | 2025 | one rating per player | 2,985 players. Derived output |
| LEBRON | `data/nba/lebron-data-{year}.csv` (tracked) | 2016–2026 | NBA id, player, team, position, MPG, LEBRON, O-LEBRON, D-LEBRON, WAR, offensive and defensive role | 381–435 rows per season. BBall Index product. The id column is `nba_id` in 2016 and `_id` in 2026 |
| BBRef advanced | `metrics_output/bbref_advanced_{2022..2025, 2025_26}.csv` (tracked) | 2022–2026 | games, minutes, PER, USG%, WS, WS/48, BPM, OBPM, DBPM, VORP | 431–563 rows. Only the 2025_26 file has a BBRef player id; the others match by name |
| FiveThirtyEight RAPTOR | `metrics_output/raptor_2025_26.csv` (tracked) | one row per player, latest season 2022 | RAPTOR offense, defense, total, WAR, minutes | 452 rows. Not a season-by-season history |
| Merged NBA metrics | `metrics_output/nba_metrics_2025_26.csv` (tracked) | 2026 | BBRef, RAPTOR and LEBRON columns | EPM and RPM columns exist but are empty |
| KenPom | `~/Workspace/macfax-runs/kenpom/kenpom_2026.txt` (not in git) | final 2025-26 only, post-tournament | 365 teams: W-L, NetRtg, ORtg, DRtg, AdjT, Luck, SOS (net, off, def), non-conference SOS, with ranks | A single snapshot, so no as-of use. `backend/mappings/kenpom_team_names.yml` maps names to slugs |
| NCAA NET | `backend/ncaa/data/committee/net_selection_sunday.csv` (tracked) | 2019, 2021–2026 | season, team, NET rank, source URL | From archived NCAA.com pages; checked against a second source (see that folder's README). Already marked baseline only |
| Archived web pages | `~/macfax-runs/power30-net/raw/` | 2019–2026, scattered | NCAA NET, Warren Nolan, Massey, Torvik team sheets (2021, 2025) | Raw HTML, not parsed into data |

`~/macfax-runs/kenpom` does not exist; the KenPom file is under `~/Workspace/macfax-runs`. No DARKO file and no Torvik data table was found. The local MacFax database was not running and was not checked.

## 2. Public sources

### NCAA

| Source | Seasons | Fields | Access | Terms | Usable |
|---|---|---|---|---|---|
| **Torvik, daily team ratings** | 2010–2027, current season updated nightly [T] | adjusted offense and defense, Barthag, tempo, WAB, record [M: bundle not opened] | One zip of CSVs per season: `https://barttorvik.com/timemachine/bundles/<YEAR>_team_results_daily.zip`. The old per-day JSON files return 410 and point there [T] | No terms document seen. The 410 message asks users to take the bulk files [T]. Site pages sit behind a browser check [L], so don't script them | **Yes**, bulk files only |
| **Torvik, player PRPG!/BPM** | about 2008 onward [M] | PRPG!, BPM, OBPM, DBPM, usage, minutes [M] | CSV from `getadvstats.php?year=<YEAR>&csv=1` [M: not tested] | None seen; not checked | **Yes, not yet verified**: one test download first |
| **NCAA NET** | 2019 onward [M]; 2019, 2021–2026 local [L] | rank | Local fixture; current page on NCAA.com; history through archive.org captures | NCAA.com terms not read | **Yes** (already in use as a baseline) |
| **NCAA official WAB and team sheets** | WAB on team sheets from 2024-25 [M] | NET, WAB, quadrant records, result and predictive metrics [M] | `stats.ncaa.org/selection_rankings/...` returned **403 Access Denied** to a script [T] | Not read | **No** by script. A manual browser download is the remaining route, untested |

### NBA

| Source | Seasons | Fields | Access | Terms | Usable |
|---|---|---|---|---|---|
| **FiveThirtyEight NBA Elo** | `nbaallelo.csv`: 1946-47 to 2014-15 [M] | pre- and post-game Elo for both teams, forecast win probability, score, location [T] | GitHub `fivethirtyeight/data`, folder `nba-elo/` [T] | Repo has a LICENSE file [T]; CC BY 4.0 [M: text not opened] | **Yes**, but it likely stops before the seasons we test |
| **FiveThirtyEight NBA forecasts** | later Elo and RAPTOR-based forecasts [M] | game forecasts [M] | folder `nba-forecasts/` exists [T]; its live CSV links are probably dead [M] | as above | **Unconfirmed**: check for data before counting on it |
| **FiveThirtyEight RAPTOR** | modern 2014–2022, historical from 1977; frozen [M] | RAPTOR O/D/total, WAR, minutes [L] | GitHub `nba-raptor/` [T]; URL already in `analysis/nba/nba_metrics_pipeline.py` [L] | as above | **Yes**, up to 2022 |
| **BBRef BPM, WS, VORP** | WS all seasons; BPM and VORP from 1973-74 [M]; 2022–2026 local [L] | see local row | Page tables; 2022–2026 already saved. Automated access must not harm the site [T]; rate limit about 20 requests a minute [M: bot page not read] | See below [T] | **Yes, with limits**: script-only comparison. See the AI clause |
| **BBRef SRS** | all NBA seasons; college too on the CBB site [M] | SRS, SOS, margin [M] | Season pages. Not saved locally (current code uses our own adjusted net as a stand-in) [L] | as above | **Yes, with limits** |
| **DARKO DPM** | 1996-97 onward, with a weekly "Time Machine" [T]; current through 2026-12-12 [T] | DPM, offense, defense, per-100, shooting and value columns [T] | `darko.app`; the leaderboard has a "Download CSV" button [T]. No bulk history file seen | None on the home page; About page not read [T] | **Yes, manual download**; terms unconfirmed |

### Sports Reference terms (section 5, last updated 2023-05-19) [T]

- Sharing and using data from individual pages is welcomed, with credit.
- No automated access that adversely affects the site.
- No database or service that competes with or substitutes for theirs.
- No use of their data for training, fine-tuning, **prompting** or instructing AI models, including "machine learning methods used to predict, classify, label, or score".

The last point matters here. Don't paste BBRef values into an AI prompt, and don't fit a model to them. Whether scoring our own model against BPM also falls under it is Spencer's call.

## 3. Settle before scoring

1. **EvanMiya 2023 and 2026 are partial.** The 2023 paste has 1,000 players, then ranks 2001–2951; page two is missing. 2026 holds 200 players. A head-to-head on either season compares different player pools. Nothing was changed.
2. **Third-party data is committed to git:** the EvanMiya dump, LEBRON (a BBall Index product), BBRef and RAPTOR files here, and EvanMiya CSVs in the class-project repo (on another GitHub account). If either repo is public, that is redistribution. Visibility of both was not checked (D5).
3. **EvanMiya is not benchmark-only today.** The box prior was trained on EvanMiya targets (N4), which conflicts with D4 for any EvanMiya comparison: it is not an independent benchmark for MPR.
4. **As-of integrity of Torvik's daily files is unverified.** Before using them in a walk-forward test, open one season and check that early-season rows were not recomputed later. The same question applies to DARKO's Time Machine.
5. **EvanMiya, LEBRON and KenPom terms were not read** (outside the source list, so no request). All three are commercial products [M].

## 4. Test requests

One each, 2 s or more apart, generic User-Agent, 2026-12-13.

| Source | URL | Result |
|---|---|---|
| Torvik | `barttorvik.com/timemachine/team_results/20250115_team_results.json.gz` | 410, with the bulk-archive address |
| NCAA | `stats.ncaa.org/selection_rankings/season_divisions/17783/nitty_gritties` | 403 |
| FiveThirtyEight | `github.com/fivethirtyeight/data/tree/master/nba-elo` | 200 |
| Sports Reference | `sports-reference.com/termsofuse.html` | 200 |
| DARKO | `darko.app/` | 200 |
