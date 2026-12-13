# 1b-2 closure check: STOPPED at (b)

Run 2026-12-13 on branch `audit/n1-asof`, after the pre-registration (`prereg/N1_walkforward.md`, commit 6d8eeb0) was pushed. Local DB, read-only sessions. No walk-forward number has been computed.

## (a) numpy solve vs the production command: PASS

| Check | Seasons | Result |
|---|---|---|
| vs `compute_adjusted_ratings --as-of D --out`, D = Jan 15 and the last game date | 2012-2026 (30 solves) | every team within 0.00005 (CSV rounding), same iteration counts |
| vs the production command's full-season path today (`--out`, stored metrics as start values) | 2012-2026 | every team within 0.00005 |

The vectorised solve is the production solve. It takes 6-17 ms, against about 5 s.

## (b) vs stored final ratings: FAIL in 12 of 15 seasons

The production command today does not reproduce its own stored final ratings either: the two columns below are the same to 0.0001.

| Season | Stored rows computed | numpy vs stored | production today vs stored | UTC-date solve vs stored |
|---|---|---|---|---|
| 2012 | 2026-11-13 | 0.2049 | 0.2049 | 0.2093 |
| 2013 | 2026-11-13 | 0.1967 | 0.1967 | 0.1985 |
| 2014 | 2026-11-13 | 0.0146 | 0.0146 | 0.0029 |
| 2015 | 2026-11-13 | 0.0158 | 0.0158 | 0.0013 |
| 2016 | 2026-11-13 | 0.0140 | 0.0140 | 0.0032 |
| 2017 | 2026-11-13 | 0.0184 | 0.0184 | 0.0043 |
| 2018 | 2026-11-13 | 0.0136 | 0.0136 | 0.0018 |
| 2019 | 2026-11-13 | 0.0161 | 0.0161 | 0.0044 |
| 2020 | 2026-11-13 | 0.0242 | 0.0242 | 0.0101 |
| 2021 | 2026-12-08 | 0.00005 | 0 | 0.0173 |
| 2022 | 2026-12-08 | 0.00005 | 0 | 0.0173 |
| 2023 | 2026-11-13 | 0.0151 | 0.0151 | 0.0011 |
| 2024 | 2026-11-13 | 0.0143 | 0.0143 | 0.0010 |
| 2025 | 2026-11-13 | 0.0170 | 0.0170 | 0.0038 |
| 2026 | 2026-11-24 | 0.00005 | 0 | 0.0150 |

Max absolute difference over teams and adj_o / adj_d / adj_tempo.

**Cause (2014-2025): the stored rows predate the 2026-12-03 Eastern game-date repair.**
- The repair moved about 3,400 games a season back one day. That changes the recency weights.
- When the solve is run with game dates put back on the UTC tip date (in memory only), 2014-2019 and 2023-2025 come within 0.0044 of stored, and 2020 within 0.0101.
- The controls go the other way. 2021 and 2022 were recomputed after the repair, on 12-08. 2026 came from the NCAA feed, which was already Eastern. All three match today's data exactly, and moving to UTC dates breaks them (0.015-0.017).

**2012-13:** about 0.2 either way, the known misses. They are reported apart.

## Rulings needed before the run

1. **Accept closure against today's data.** (a) shows the solve equals the production command on current data, at every cutoff tested and at full season. Stored 2014-2020 and 2023-2025 finals are stale by at most 0.024 because of the date repair. Recommended.
2. **Or recompute the local stored finals** for 2014-2020 and 2023-2025 with `compute_adjusted_ratings`, then rerun (b). This writes stored ratings, which 1b-2 does not allow.
3. **Or accept the UTC-date check.** It does not clear 0.01 for 2020 (0.0101).

Side finding: prod's stored finals for the same seasons probably have the same staleness, since prod was repaired 2026-12-04. Not checked: that needs prod access.
