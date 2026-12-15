# N14 evidence sources

`Date` is the source file's modification time.

| File here | Original path | Date | Bytes | What it is |
|---|---|---|---|---|
| S1_ffi_vs_oliver_2026-12-13.md | `~/Workspace/macfax-runs/scorecard-s1/run1/ffi_vs_oliver.md` | 2026-12-13 22:14 UTC | 5137 | S1 (2) report: Four Factor Index weights vs Dean Oliver's, held-out game margins. `manage.py scorecard_s1` on branch audit/scorecard (f4becd3 + uncommitted S1 code, committed with this file), local DB, read-only session. No external data: Dean Oliver's 0.40/0.25/0.20/0.15 are published constants; inputs are our own box scores. |
| S1_ffi_vs_oliver_summary_2026-12-13.json | `~/Workspace/macfax-runs/scorecard-s1/run1/summary.json (key ffi)` | 2026-12-13 22:14 UTC | 61229 | Same run, every number in the report. `manage.py scorecard_s1` on branch audit/scorecard (f4becd3 + uncommitted S1 code, committed with this file), local DB, read-only session. No external data: Dean Oliver's 0.40/0.25/0.20/0.15 are published constants; inputs are our own box scores. |

S3 (2026-12-15). EvanMiya: the leaderboard dump already committed in `bpr/evan_miya_reference.py` (terms not read, S0); only statistics over players and segments are committed here, no EvanMiya rating. Torvik player data: one request returned a captcha challenge and was not used (see the file). Per-season caches (`run1/cache/*.pkl`) stay outside git.

| File here | Original path | Date | Bytes | What it is |
|---|---|---|---|---|
| S3_player_ffi_2026-12-15.md | `~/Workspace/macfax-runs/scorecard-s3/run1/ffi.md` | 2026-12-15 01:52 UTC | 3422 | S3(3) player FFI team closure vs team four-factor margins; next-season lineup prediction; written by `manage.py scorecard_s3` at c104d22 (season caches computed with the same code before that commit), local DB, read-only session |
| S3_player_ffi_summary_2026-12-15.json | `~/Workspace/macfax-runs/scorecard-s3/run1/summary.json` (section) | 2026-12-15 01:52 UTC | 15082 | numbers behind the file above |
