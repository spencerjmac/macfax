# B2 evidence sources

Copied 2026-12-12 (MS-2b). `Date` is the source file's modification time. Files are unmodified copies unless the note says they were written by MS-1/MS-2b.

| File here | Original path | Date | Bytes | What it is |
|---|---|---|---|---|
| matchup.csv | `~/Workspace/macfax-runs/nba-centering/matchup.csv` | 2026-11-27 21:41 | 4503 | projected totals bias by season |
| followup_notes.md | `~/Workspace/macfax-runs/nba-centering/followup/notes.md` | 2026-11-27 21:55 | 11208 | total bias +4.59 / -1.63 table |

S4 (2026-12-15). FiveThirtyEight `nba-elo/nbaallelo.csv` from github.com/fivethirtyeight/data (CC BY 4.0), downloaded 2026-12-15 to `~/Workspace/macfax-runs/scorecard-s4/538` (not in git). The repo's `nba-forecasts/` holds only a README pointing to projects.fivethirtyeight.com (not GitHub), which was not fetched. Only scores computed over games are committed.

| File here | Original path | Date | Bytes | What it is |
|---|---|---|---|---|
| S4_matchup_2026-12-15.md | `~/Workspace/macfax-runs/scorecard-s4/run1/matchup.md` | 2026-12-15 02:20 UTC | 9618 | S4(1) walk-forward 2005-2026: Adjusted Net / matchup forecast vs home court, raw net, last season, 538 Elo (2005-2015); margins before/after re-centring; totals; written by `manage.py scorecard_s4` at 7232d05, local DB, read-only session |
| S4_matchup_summary_2026-12-15.json | `~/Workspace/macfax-runs/scorecard-s4/run1/summary.json` (section) | 2026-12-15 02:20 UTC | 108093 | numbers behind the file above |
