# Committee ground truth (Power 30)

Fixtures for the Power 30 backtest. Use these, not DB seed columns.

- `seed_lists.csv`: the selection committee's official 1–68 overall seed list for each tournament it
  was published, 2012–2026 (no 2020). 68 rows per season.
  Columns: season, overall_seed, team_id, team_slug, school, seed, region, auto_bid, source_url.
- `top16_reveals.csv`: the committee's February top-16 reveal, 2017–2026 (2020 included).
  16 rows per reveal. Columns: season, reveal_date, overall_seed, team_id, team_slug, school,
  source_url, check_url.

`team_id` is the `core_team` primary key in the local DB as of 2026-11-28. `team_slug` is the stable
key; join on it if ids differ between databases.

## Sources

- **Seed-list order:** the list as published on Selection Sunday (CBS Sports for 2014, 2016, 2018,
  2019, 2021–2026; NBC Sports for 2013, 2015 and 2017; IBTimes for 2012). Dead links point to
  archive.org copies.
- **Cross-check:** every season was compared, team by team, with Wikipedia's regional tables.
  - 12 seasons match exactly.
  - Wikipedia's current pages differ for 2022 (ranks 43–47) and 2024 (ranks 17/21 and 42/44).
  - In both years, Wikipedia's own Selection-week revisions match the published list. A later
    edit re-sorted those rows to fit the seed lines.
  - For 2022, SI's list also matches CBS's.
  - The fixtures keep the published order.
- **Seed, region and auto_bid:** from Wikipedia's tables.
  - Auto-bid counts: 31 in 2012–13, 2021 and 2025–26; 32 in every other season.
  - Exactly one auto bid per conference.
  - Seed lines match the DB's `tournament_seed` for every team.
- **Reveal order:**
  - Taken from the source in `source_url`.
  - Checked against `check_url`, which is either the NCAA release or a second outlet.
  - Only the 2026 seed lines 3–4 rest on SI's ranked table alone; those lines agree with the AP's
    line groupings.

## DB mapping check

Every `team_id` resolves to a `core_team` row with the same slug. To check another database
(read-only):

```sql
SELECT id, slug FROM core_team WHERE id IN (<distinct team_id list>);
```

Hartford (2021 auto bid) is `is_d1 = false` today because it has since left Division I.
