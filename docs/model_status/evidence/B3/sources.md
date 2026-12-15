# B3 evidence sources

Copied 2026-12-12 (MS-2b). `Date` is the source file's modification time. Files are unmodified copies unless the note says they were written by MS-1/MS-2b.

| File here | Original path | Date | Bytes | What it is |
|---|---|---|---|---|
| t1_holdout_analysis.log | `~/Workspace/macfax-runs/t1/analysis.log` | 2026-11-16 09:40 | 1877 | T.1 holdout result: 33.64 vs 28.52 vs 17.88, PASS |
| analyze_t1.py | `~/Workspace/macfax-runs/t1/analyze_t1.py` | 2026-11-15 19:18 | 4186 | T.1 analysis script |
| t41_nested.log | `~/Workspace/macfax-runs/t41/nested.log` | 2026-11-11 11:07 | 6550 | nested LOYO run |
| t41_grid_tables.md | `~/Workspace/macfax-runs/t41/grid_tables.md` | 2026-11-11 11:08 | 1341 | nested grid |
| t44_scorecard.md | `~/Workspace/macfax-runs/t44/scorecard.md` | 2026-11-11 14:26 | 2707 | 4.4 scorecard (final N 33.04 vs A 28.19) |
| gate_final.log | `~/Workspace/macfax-runs/t510/gate_final.log` | 2026-11-19 16:30 | 15545 | gate 5.10 final: PASS (2026-11-19) |
| gate_final.py | `~/Workspace/macfax-runs/t510/gate_final.py` | 2026-11-19 16:29 | 6490 | gate script |

S5 (2026-12-15). External data: 538 RAPTOR (GitHub fivethirtyeight/data `nba-raptor/`, CC BY 4.0, raw files in `~/Workspace/macfax-runs/scorecard-s5/538`, not in git) and local LEBRON CSVs (`data/nba/lebron-data-*.csv`). Only derived scores are here, no third-party ratings. DARKO not used (no stated terms).

| File here | Original path | Date | Bytes | What it is |
|---|---|---|---|---|
| S5_mpr_stints_2026-12-15.md | `~/Workspace/macfax-runs/scorecard-s5/run1/mpr_stints.md` | 2026-12-15 02:39 UTC | 12171 | S5(1) MPR vs RAPTOR / PREDATOR / LEBRON, next-season stint MSE (eval_stints), same players and stints, game and season-block SEs; written by `manage.py scorecard_s5` at cf73427, local DB, read-only session |
| S5_mpr_stints_summary_2026-12-15.json | `~/Workspace/macfax-runs/scorecard-s5/run1/summary_stints.json` | 2026-12-15 02:39 UTC | 103885 | numbers behind the file above |
