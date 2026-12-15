# N5 evidence sources

Copied 2026-12-12 (MS-2b). `Date` is the source file's modification time. Files are unmodified copies unless the note says they were written by MS-1/MS-2b.

| File here | Original path | Date | Bytes | What it is |
|---|---|---|---|---|
| boxposs_gate.json | `~/Workspace/macfax-runs/boxposs/gate.json` | 2026-12-02 11:22 | 9552 | G3 LOYO slopes 0.945 / 1.041 (bar 0.95-1.05), constants -1.666 / -0.379 / 26.16 |
| boxposs_gate.py | `~/Workspace/macfax-runs/boxposs/gate.py` | 2026-12-01 11:02 | 7807 | gate definition |
| wadd_calibration_gate.txt | `~/Workspace/macfax-runs/playeradds/wadd_calibration_gate.txt` | 2026-11-26 10:49 | 3099 | W.Add calibration gate output (2026-11-26) |
| wadd_calibration_gate.json | `~/Workspace/macfax-runs/playeradds/wadd_calibration_gate.json` | 2026-11-26 10:49 | 331 | gate verdict JSON |
| wadd_calibration_gate.py | `~/Workspace/macfax-runs/playeradds/wadd_calibration_gate.py` | 2026-11-26 10:49 | 10481 | gate script; its four pre-approved conditions are in the docstring |
| wadd_calibration_report.txt | `~/Workspace/macfax-runs/playeradds/wadd_calibration_report.txt` | 2026-11-25 18:38 | 6561 | closure by side, stability, NBA expected-win slopes |
| wadd_closure_em_report.txt | `~/Workspace/macfax-runs/playeradds/wadd_closure_em_report.txt` | 2026-11-25 17:39 | 2585 | closure vs AdjEM |
| s3_loyo.md | `~/Workspace/macfax-runs/mpr-centering/s3_loyo.md` | 2026-11-28 14:52 | 3553 | LOYO closure, centred MPR (2026-11-28) |
| s3_derive.md | `~/Workspace/macfax-runs/mpr-centering/s3_derive.md` | 2026-11-28 14:52 | 681 | constants derivation |

| boxposs_diag_tworow.json | `~/Workspace/macfax-runs/boxposs/diag/tworow.json` | 2026-12-02 17:28 | 218 | Anthony Lindauer (player 24166): the only two-row D-I player 2015-2027 (team 111, 26 gp; team 14, 1 gp) |
| boxposs_diag_tworow.py | `~/Workspace/macfax-runs/boxposs/diag/tworow.py` | 2026-12-02 17:28 | 933 | script that finds two-row players |
| boxposs_diag_train2026.json | `~/Workspace/macfax-runs/boxposs/diag/train2026.json` | 2026-12-02 17:27 | 352 | 2026 held-out fold: training features identical to Q7's, no duplicates (so 2026's G4 difference arrives through the chain only) |
| boxposs_diag_train2026.py | `~/Workspace/macfax-runs/boxposs/diag/train2026.py` | 2026-12-02 17:15 | 6326 | script for the above |
| boxposs_diag_repro2015.py | `~/Workspace/macfax-runs/boxposs/diag/repro2015.py` | 2026-12-02 14:43 | 6394 | reproduces the 2015 Q7 top-15 with and without the patch |
| boxposs_diag_repro2015.out | `~/Workspace/macfax-runs/boxposs/diag/repro2015.out` | 2026-12-02 14:45 | 6771 | output of the above |

Added 2026-12-12 (MS-2c). Not copied: `~/Workspace/macfax-runs/boxposs/deploy_accept.log` (1.1 MB, over the limit). No file records the 2026-12-03 acceptance itself; it is Spencer's ruling, recorded in the N5 card on his instruction.

S3 (2026-12-15). EvanMiya: the leaderboard dump already committed in `bpr/evan_miya_reference.py` (terms not read, S0); only statistics over players and segments are committed here, no EvanMiya rating. Torvik player data: one request returned a captcha challenge and was not used (see the file). Per-season caches (`run1/cache/*.pkl`) stay outside git.

| File here | Original path | Date | Bytes | What it is |
|---|---|---|---|---|
| S3_wadd_closure_2026-12-15.md | `~/Workspace/macfax-runs/scorecard-s3/run1/wadd.md` | 2026-12-15 01:52 UTC | 6788 | S3(2) W.Add team sums vs raw and schedule-adjusted wins, replacement level held out; written by `manage.py scorecard_s3` at c104d22 (season caches computed with the same code before that commit), local DB, read-only session |
| S3_wadd_closure_summary_2026-12-15.json | `~/Workspace/macfax-runs/scorecard-s3/run1/summary.json` (section) | 2026-12-15 01:52 UTC | 21412 | numbers behind the file above |
