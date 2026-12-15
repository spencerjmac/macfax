# N4 evidence sources

Copied 2026-12-12 (MS-2b). `Date` is the source file's modification time. Files are unmodified copies unless the note says they were written by MS-1/MS-2b.

| File here | Original path | Date | Bytes | What it is |
|---|---|---|---|---|
| q7.json | `~/Workspace/macfax-runs/stintdiag/q7.json` | 2026-11-29 15:44 | 15962 | LOYO R2 of the box fit per held-out season (stint vs box-score denominators), Wooden ranks and top 10s |
| q7.py | `~/Workspace/macfax-runs/stintdiag/q7.py` | 2026-11-29 13:30 | 8657 | script that produced q7.json |
| q7_lock.txt | `~/Workspace/macfax-runs/stintdiag/q7_lock.txt` | 2026-11-29 14:29 | 60 | lock/commit marker for the q7 run |
| boxposs_gate.json | `~/Workspace/macfax-runs/boxposs/gate.json` | 2026-12-02 11:22 | 9552 | box-possession gate G1-G6 results (2026-12-02) |
| boxposs_gate.py | `~/Workspace/macfax-runs/boxposs/gate.py` | 2026-12-01 11:02 | 7807 | gate definition |

S3 (2026-12-15). EvanMiya: the leaderboard dump already committed in `bpr/evan_miya_reference.py` (terms not read, S0); only statistics over players and segments are committed here, no EvanMiya rating. Torvik player data: one request returned a captcha challenge and was not used (see the file). Per-season caches (`run1/cache/*.pkl`) stay outside git.

| File here | Original path | Date | Bytes | What it is |
|---|---|---|---|---|
| S3_mpr_lineups_2026-12-15.md | `~/Workspace/macfax-runs/scorecard-s3/run1/lineups.md` | 2026-12-15 01:52 UTC | 8059 | S3(1) next-season lineup prediction: MPR (current code, captured in memory) vs EvanMiya BPR and player FFI, same players and segments; written by `manage.py scorecard_s3` at c104d22 (season caches computed with the same code before that commit), local DB, read-only session |
| S3_mpr_lineups_summary_2026-12-15.json | `~/Workspace/macfax-runs/scorecard-s3/run1/summary.json` (section) | 2026-12-15 01:52 UTC | 24354 | numbers behind the file above |
