# N2 evidence sources

Copied 2026-12-13 (N2-1). `Date` is the source file's modification time. Unmodified copy.

| File here | Original path | Date | Bytes | What it is |
|---|---|---|---|---|
| prod_checks_2026-12-12.txt | `~/macfax-notes/prod_checks_2026-12-12.txt` | 2026-12-13 13:49 | 3794 | read-only prod `SELECT`s run 2026-12-13 (file name says 12-12): forecast log by game date and version, stored validation summaries, kill-shot rows per season |
| `backend/validation/data/preseason_2027_projection.csv` (not copied here; the command reads it) | local DB `core_teamseasonprojection`, `projected_season_year` = 2027, rows of teams with a final 2026 rating; team ids from `TeamExternalId` source `espn` | computed 2026-07-08 (exported 2026-12-13) | 361 rows | Frozen preseason baseline (ruling 2026-12-13). sha256 `ca9d1b33c5539ad52952fc87e5c6d36d89167de081ceca0ea16b28037afa49f1` |

**Commit behind the 2026-07-08 values:** the run did not record one. `main`'s last commit before the computed time is `2ea5845` (2026-07-07); the projection engine rewrite `1613d12` was committed the next day (07-09), so the run may have used code not yet committed. These are not the rows prod shows today (computed 2026-11-26).
