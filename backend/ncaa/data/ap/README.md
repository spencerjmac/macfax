# AP Top 25 polls, 2011-12 to 2025-26

`ap_polls.csv`: every AP Top 25 poll ESPN publishes for seasons 2012-2026 (season = ending year), with the
teams receiving votes. 292 polls, 12,330 rows. Fetched 2026-12-09 for Power 30 v2 (step 1).

**Source:** ESPN core API, `sports.core.api.espn.com/v2/sports/basketball/leagues/mens-college-basketball/
seasons/{season}/types/{2|3}/weeks/{n}/rankings/1` (ranking id 1 = AP). Each row keeps its poll's URL in
`source_url`.

**Columns**
- `season`, `poll_type` (2 regular season, 3 postseason), `poll_week`, `poll_label` (ESPN's, e.g. "Week 10",
  "Final Rankings").
- `week_start`: the ESPN week's start, US Eastern date (the poll's Monday).
- `as_of`: the Sunday before `week_start`; games on or before it are the ones the voters saw.
- `rank`: 1-25 for ranked teams, blank for others receiving votes. `order`: position in the poll, ranked teams
  first, then others by points.
- `points`, `first_place_votes`, `record` (ESPN's W-L field), `espn_team_id`, `team_id` (local core_team pk,
  through TeamExternalId source espn; every row mapped), `team_slug`.

**Gaps and caveats**
- ESPN has no poll for 2020-21 week 18 (as of 2021-03-07) or 2025-26 week 9 (as of 2025-12-28).
- Postseason polls after the NCAA tournament (2024, 2025, 2026) are included; the poll after Selection Sunday
  is "Final Rankings" (type 3 week 1) through 2018 and in 2020, and the last regular-season week in 2019 and from 2021 on.
- `record` is ESPN's field, not a snapshot at poll time: in a few March polls it already counts the Monday
  conference-tournament games. Against the local DB (0-0 canceled rows excluded) ranked teams' records match
  at `as_of` 90-100% of the time in 2014-2026 but about 70% in 2012-2013, where the DB is missing games
  (e.g. Murray St 20-0 vs 23-0 on 2012-02-05).

**Rebuild:** `python3 -I scripts/fetch_ap.py <raw_dir> 2012 2026`, then
`AP_RAW=<raw_dir> AP_OUT=ncaa/data/ap/ap_polls.csv python manage.py shell < ncaa/data/ap/scripts/build_ap_fixture.py`.
Raw JSON of the 2026-12-09 fetch: `~/Workspace/macfax-runs/power30v2/raw_ap`.
