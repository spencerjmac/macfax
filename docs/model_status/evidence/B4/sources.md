# B4 evidence sources

Copied 2026-12-12 (MS-2b). `Date` is the source file's modification time. Files are unmodified copies unless the note says they were written by MS-1/MS-2b.

| File here | Original path | Date | Bytes | What it is |
|---|---|---|---|---|
| wadd_calibration_gate.txt | `~/Workspace/macfax-runs/playeradds/wadd_calibration_gate.txt` | 2026-11-26 10:49 | 3099 | section 2: NBA leave-one-season-out divisor, 21 seasons, PASS |
| wadd_calibration_gate.py | `~/Workspace/macfax-runs/playeradds/wadd_calibration_gate.py` | 2026-11-26 10:49 | 10481 | gate script (condition 2 is the divisor) |
| wadd_calibration_report.txt | `~/Workspace/macfax-runs/playeradds/wadd_calibration_report.txt` | 2026-11-25 18:38 | 6561 | section c: NBA W.Add vs schedule-neutral expected wins, by season |

S5 (2026-12-15). External data: 538 RAPTOR WAR (GitHub fivethirtyeight/data `nba-raptor/historical_RAPTOR_by_team.csv`, CC BY 4.0, raw file in `~/Workspace/macfax-runs/scorecard-s5/538`, not in git). Only fit statistics are here.

| File here | Original path | Date | Bytes | What it is |
|---|---|---|---|---|
| S5_wadd_closure_2026-12-15.md | `~/Workspace/macfax-runs/scorecard-s5/run1/wadd_closure.md` | 2026-12-15 02:39 UTC | 5659 | S5(2) team W.Add closure vs actual and schedule-adjusted wins 2006–2027, with RAPTOR WAR 2006–2022; written by `manage.py scorecard_s5` at cf73427, local DB, read-only session |
| S5_wadd_closure_summary_2026-12-15.json | `~/Workspace/macfax-runs/scorecard-s5/run1/summary_wadd.json` | 2026-12-15 02:39 UTC | 36014 | numbers behind the file above |
