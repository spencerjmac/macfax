# Committee ground truth (Power 30)

Fixtures for the Power 30 backtest. Use these, not DB seed columns.

- `seed_lists.csv`: the selection committee's official 1–68 overall seed list for each tournament it
  was published, 2012–2026 (no 2020). 68 rows per season.
  Columns: season, overall_seed, team_id, team_slug, school, seed, region, auto_bid, source_url.
- `top16_reveals.csv`: the committee's February top-16 reveal, 2017–2026 (2020 included).
  16 rows per reveal. Columns: season, reveal_date, overall_seed, team_id, team_slug, school,
  source_url, check_url.

- `net_selection_sunday.csv`: the NCAA NET ranking at the end of each Selection Sunday, 2019–2026
  (no 2020). One row per D-I team that season (TeamSeasonMembership). Columns: season, team_id,
  team_slug, net_rank, source_url. **Baseline only: never a production input.**

- `ineligible.csv`: every D-I team ineligible for the NCAA tournament that season, 2012–2027 (153 rows).
  Columns: season, team_id, team_slug, reason, source_url, check_url. `reason` is `apr`,
  `ncaa_infractions`, `self_imposed` or `reclassifying`. The backtest drops these teams from at-large
  picks; ordering metrics keep them.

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

- **NET (`net_selection_sunday.csv`):**
  - The primary source is NCAA.com's NET page, as captured by archive.org. Each season uses a capture
    whose "Through Games" date is Selection Sunday; `source_url` names it.
  - Every ranked team maps to a team that was D-I that season, and every D-I team is ranked, except
    the eight Ivy League teams in 2021. They did not play, so `net_rank` is blank for them.
  - **Cross-check:** the top 25 of each season was compared with a second publication of the same
    list. 2019 has one disagreement outside the top 25: Mount St. Mary's is 319 at NCAA.com and 336 at
    Warren Nolan. The NCAA value is kept.

    | season | second source | top 25 | full list equal |
    |---|---|---|---|
    | 2019 | Warren Nolan NET (archive.org, through Mar 17) | match | 338/339 |
    | 2021 | Massey compare, NET column (archive.org, Mar 17) | match | 278/278 |
    | 2022 | Warren Nolan nitty gritty (archive.org, Mar 14) | match | 124/124 |
    | 2023 | Warren Nolan NET (frozen at Selection Sunday) | match | 349/349 |
    | 2024 | Warren Nolan NET (frozen at Selection Sunday) | match | 349/349 |
    | 2025 | second NCAA.com capture (Mar 18) | match | 364/364 |
    | 2026 | Warren Nolan NET (frozen at Selection Sunday) | match | 351/351 |

  - **2025:** no independent copy of the Sunday-night NET was found. Torvik's team sheets (archive.org,
    "as of March 16 11:04 am") equal NCAA.com's Saturday NET in the top 25. They differ from the final
    list only where Sunday's games moved teams: Wisconsin/Kentucky 14↔15, and Michigan 25→23, which
    pushed Louisville and BYU down one each.
  - Raw pages and the build script are kept outside the repo (`~/macfax-runs/power30-net`).

- **Eligibility (`ineligible.csv`):**
  - **Bans (62 rows: 46 APR, 5 NCAA infractions, 11 self-imposed):** APR postseason bans, NCAA infractions bans and self-imposed bans.
    - `source_url` is the list or story the ban comes from: Wikipedia season pages, NCAA releases, or
      ESPN/NBC/CBS stories.
    - `check_url` is an independent second source, usually the Wikipedia page for that conference's
      tournament, which records that the team was ineligible or sat out.
  - **Left out on purpose:**
    - Hawaii 2017: it won its appeal before the tournament.
    - Savannah State 2018: it got a waiver.
    - Cal State Bakersfield 2013: it was cleared on review.
    - Conference-only bans, such as Stony Brook 2022 and the CAA's 2013 bans on departing members: the
      team could still get an at-large bid.
  - **2020** is listed for completeness; there was no tournament.
  - **APR deferrals in 2020–21:**
    - Stephen F. Austin moved its ban back to 2020–21. It is absent from the 2021 Southland bracket and
      present in the 2022 WAC bracket.
    - Delaware State is absent from the 2021 MEAC bracket.
  - **No APR bans 2022–2025:** APR penalties were suspended through 2023–24. Every team that would have
    lost 2024–25 access got a waiver.
  - **Reclassifying (85 rows):**
    - These come from `core_teamseasonmembership.is_reclassifying`. Presbyterian 2012 is added because
      Wikipedia says it was given an extra transition year; the DB does not flag it.
    - `source_url` is a Wikipedia page that names the team as ineligible during its transition when one
      exists. Otherwise it is that season's page.
    - North Dakota, South Dakota and Seattle (2012) rest on the DB flag alone.
    - From 2024–25, transitions from Division II take three years instead of four, so the 2022–23 cohort is
      eligible in 2026.

- **2027 (2026–27) eligibility (6 rows):**
  - **APR bans from the May 2026 report:**
    - Detroit Mercy: the school's statement of 2026-05-04, checked against the Horizon League standings template on Wikipedia.
    - Alabama A&M: the school's release of 2026-05-05, checked against the SWAC standings template. Its football program got a waiver; men's basketball did not.
  - **No infractions or self-imposed bans** were found for 2026–27.
  - **Reclassifying:** Mercyhurst and New Haven (NEC), West Florida (ASUN) and West Georgia (United Athletic Conference, formerly the WAC). All four match the DB's flags, and each conference's 2026–27 standings template marks them ineligible.
    - West Georgia is in year 3 of an accelerated three-year transition, so it is eligible from 2027–28.
  - **Le Moyne is eligible:** it finished an accelerated reclassification (its own release, June 2026), and the DB does not flag it.
  - **Arkansas–Pine Bluff:** one search summary named it as 2027-ineligible, but the SWAC template marks only Alabama A&M, and no other source was found. Not listed.

- `reveal_cutoffs.csv`: each February reveal's data cutoff, the as-of date for its inputs (Power 30 Task 7.5).
  `stated` means the release gives it (2020, 2021). Otherwise it is the day before the reveal, because the reveal
  airs early Saturday afternoon (Sunday in 2018). The old as-of, the reveal date itself, included that day's
  afternoon games.
  - **Game-date convention (important):** 2012-13 to 2024-25 rows come from ESPN, whose ingest stored the **UTC**
    date of the tip-off, so most night games are dated one day late. 2025-26 and 2026-27 (NCAA feed) are US
    Eastern dates. The tip-off timestamp is kept in `core_game.raw_json->>'date'`. Until that is fixed, a UTC-dated
    season's "day before" cutoff also drops that day's night games (it never includes a later game). Selection
    Sunday cutoffs are unaffected: no game tips after the bracket show.

## DB mapping check

Every `team_id` resolves to a `core_team` row with the same slug. To check another database
(read-only):

```sql
SELECT id, slug FROM core_team WHERE id IN (<distinct team_id list>);
```

Hartford (2021 auto bid) is `is_d1 = false` today because it has since left Division I.
