# N1 evidence sources

Copied 2026-12-12 (MS-2b). `Date` is the source file's modification time. Files are unmodified copies unless the note says they were written by MS-1/MS-2b.

| File here | Original path | Date | Bytes | What it is |
|---|---|---|---|---|
| backtest_shrinkage_2026_ms1_run.txt | `(session scratchpad, not retained)` | 2026-12-12 19:54 | 3136 | MS-1 run 2026-12-12 (stdout of `manage.py backtest_shrinkage --season 2026 --k-vals 150 0`, main 59bd738, local DB) |
| kenpom_agreement.md | `(session scratchpad, not retained)` | 2026-12-12 20:26 | 1113 | MS-2b summary derived from the KenPom 2025-26 table; contains no KenPom values (see N1 card) |
| asof_closure.log | `~/macfax-runs/power30-asof/closure.log` | 2026-11-28 15:35 | 12716 | as-of rerun at each Selection Sunday vs stored pre-tournament ratings, 2012-2026 (2026-11-28) |
| asof_closure.py | `~/macfax-runs/power30-asof/closure.py` | 2026-11-28 15:32 | 3121 | closure script |
| closure_a_2026-12-13.json | `~/Workspace/macfax-runs/n1-walkforward/closure/closure_a.json` | 2026-12-13 | 3703 | 1b-2 closure (a): numpy solve vs `compute_adjusted_ratings --as-of` output, 2012-2026 at Jan 15 and the last game date (branch audit/n1-asof 6d8eeb0 + closure.py, local DB, read-only session) |
| closure_full_prodnow_2026-12-13.json | `~/Workspace/macfax-runs/n1-walkforward/closure/closure_full_prodnow.json` | 2026-12-13 | 1930 | 1b-2: numpy full-season solve vs the production command's full-season `--out` output today, and stored finals vs that output |
| closure_utc_dates_2026-12-13.txt | `~/Workspace/macfax-runs/n1-walkforward/closure/utc_dates_check.txt` plus the 2017/2021/2025 lines of an earlier run of the same script | 2026-12-13 | 1200 | 1b-2 diagnosis: full-season solve with game dates put back on the UTC tip date (pre-2026-12-03 repair) vs stored finals |
| closure_utc_dates.py | `(session scratchpad, not retained)` | 2026-12-13 | 1472 | Script that produced the file above (in-memory date change only; nothing written) |
