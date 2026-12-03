"""
Power 30 ground truth: the committee's official 1-68 seed lists and February top-16 reveals
(ncaa/data/committee/*.csv). Shape checks only; team_id -> core_team is verified against the real DB
(see ncaa/data/committee/README.md), since the test DB has no teams.
"""
import csv
from collections import defaultdict
from datetime import date
from pathlib import Path

from django.test import SimpleTestCase

DATA = Path(__file__).resolve().parents[1] / "data" / "committee"
SEED_SEASONS = [2012, 2013, 2014, 2015, 2016, 2017, 2018, 2019, 2021, 2022, 2023, 2024, 2025, 2026]
REVEAL_SEASONS = list(range(2017, 2027))
# Conferences with an automatic bid: no Great West bid in 2012-13, no Ivy tournament in 2021,
# no Pac-12 bid in 2025-26.
AUTO_BIDS = {2012: 31, 2013: 31, 2021: 31, 2025: 31, 2026: 31}


def _rows(name):
    with open(DATA / name, newline="") as fh:
        return list(csv.DictReader(fh))


def _by_season(rows):
    out = defaultdict(list)
    for r in rows:
        out[int(r["season"])].append(r)
    return out


class SeedListFixtureTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.rows = _rows("seed_lists.csv")
        cls.seasons = _by_season(cls.rows)

    def test_every_tournament_since_2012(self):
        self.assertEqual(sorted(self.seasons), SEED_SEASONS)

    def test_68_rows_per_season_seeded_1_to_68(self):
        for season, rows in self.seasons.items():
            with self.subTest(season=season):
                self.assertEqual(len(rows), 68)
                self.assertEqual(sorted(int(r["overall_seed"]) for r in rows), list(range(1, 69)))
                self.assertEqual(len({r["team_id"] for r in rows}), 68)

    def test_every_row_mapped_to_a_team(self):
        for r in self.rows:
            with self.subTest(season=r["season"], seed=r["overall_seed"]):
                self.assertTrue(r["team_id"].isdigit() and int(r["team_id"]) > 0)
                self.assertTrue(r["team_slug"])
                self.assertTrue(r["source_url"].startswith("http"))

    def test_auto_bids(self):
        for season, rows in self.seasons.items():
            with self.subTest(season=season):
                self.assertTrue(all(r["auto_bid"] in ("0", "1") for r in rows))
                self.assertEqual(sum(int(r["auto_bid"]) for r in rows), AUTO_BIDS.get(season, 32))

    def test_seed_lines_and_regions(self):
        for season, rows in self.seasons.items():
            with self.subTest(season=season):
                lines = defaultdict(int)
                for r in rows:
                    lines[int(r["seed"])] += 1
                # 4 per line, plus two First Four lines with 6 (or 5 + 5 when the at-large pair splits lines)
                self.assertEqual(sorted(lines), list(range(1, 17)))
                self.assertEqual(sum(lines.values()), 68)
                self.assertTrue(all(4 <= n <= 6 for n in lines.values()))
                self.assertEqual(len({r["region"] for r in rows}), 4)
                top = sorted(rows, key=lambda r: int(r["overall_seed"]))[:4]
                self.assertEqual([int(r["seed"]) for r in top], [1, 1, 1, 1])


class Top16RevealFixtureTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.rows = _rows("top16_reveals.csv")
        cls.seasons = _by_season(cls.rows)

    def test_every_reveal_since_2017(self):
        self.assertEqual(sorted(self.seasons), REVEAL_SEASONS)

    def test_16_rows_per_reveal(self):
        for season, rows in self.seasons.items():
            with self.subTest(season=season):
                self.assertEqual(len(rows), 16)
                self.assertEqual(sorted(int(r["overall_seed"]) for r in rows), list(range(1, 17)))
                self.assertEqual(len({r["team_id"] for r in rows}), 16)
                self.assertEqual(len({r["reveal_date"] for r in rows}), 1)
                d = date.fromisoformat(rows[0]["reveal_date"])
                self.assertEqual((d.year, d.month), (season, 2))

    def test_every_row_mapped_to_a_team(self):
        for r in self.rows:
            with self.subTest(season=r["season"], seed=r["overall_seed"]):
                self.assertTrue(r["team_id"].isdigit() and int(r["team_id"]) > 0)
                self.assertTrue(r["team_slug"])
                self.assertTrue(r["source_url"].startswith("http"))

    def test_team_ids_agree_with_seed_lists(self):
        slug_by_id = {r["team_id"]: r["team_slug"] for r in _rows("seed_lists.csv")}
        for r in self.rows:
            if r["team_id"] in slug_by_id:
                self.assertEqual(slug_by_id[r["team_id"]], r["team_slug"])


NET_SEASONS = [2019, 2021, 2022, 2023, 2024, 2025, 2026]
# D-I teams per season (TeamSeasonMembership, local DB 2026-11-28); the fixture has one row for each.
NET_D1_TEAMS = {2019: 353, 2021: 355, 2022: 358, 2023: 363, 2024: 362, 2025: 364, 2026: 365}
IVY_2021 = {"brown", "columbia", "cornell", "dartmouth", "harvard", "penn", "princeton", "yale"}


class NetFixtureTests(SimpleTestCase):
    """Selection Sunday NET (baseline only, never a production input)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.rows = _rows("net_selection_sunday.csv")
        cls.seasons = _by_season(cls.rows)

    def test_one_row_per_d1_team_per_season(self):
        self.assertEqual(sorted(self.seasons), NET_SEASONS)
        for y, rows in self.seasons.items():
            self.assertEqual(len(rows), NET_D1_TEAMS[y], y)
            self.assertEqual(len({r["team_id"] for r in rows}), len(rows), y)
            self.assertEqual(len({r["team_slug"] for r in rows}), len(rows), y)

    def test_ranks_are_1_to_n(self):
        for y, rows in self.seasons.items():
            ranks = sorted(int(r["net_rank"]) for r in rows if r["net_rank"])
            self.assertEqual(ranks, list(range(1, len(ranks) + 1)), y)

    def test_only_the_2021_ivies_are_unranked(self):
        unranked = {(int(r["season"]), r["team_slug"]) for r in self.rows if not r["net_rank"]}
        self.assertEqual(unranked, {(2021, s) for s in IVY_2021})

    def test_sources_and_ids(self):
        slug_of = {}
        for r in self.rows:
            self.assertTrue(r["source_url"].startswith("https://web.archive.org/web/"), r)
            self.assertIn("ncaa.com/rankings/basketball-men/d1/ncaa-mens-basketball-net-rankings", r["source_url"])
            self.assertTrue(r["team_id"].isdigit(), r)
            self.assertEqual(slug_of.setdefault(r["team_id"], r["team_slug"]), r["team_slug"], r)
        self.assertEqual(len({(r["season"], r["source_url"]) for r in self.rows}), len(NET_SEASONS))

    def test_seeded_teams_are_ranked(self):
        net = {(int(r["season"]), r["team_slug"]): r for r in self.rows}
        for r in _rows("seed_lists.csv"):
            y = int(r["season"])
            if y in NET_D1_TEAMS:
                n = net.get((y, r["team_slug"]))
                self.assertTrue(n and n["net_rank"], (y, r["team_slug"]))
                self.assertEqual(n["team_id"], r["team_id"], (y, r["team_slug"]))


INELIGIBLE_SEASONS = list(range(2012, 2028))
INELIGIBLE_REASONS = {"apr", "ncaa_infractions", "self_imposed", "reclassifying"}


class IneligibleFixtureTests(SimpleTestCase):
    """Teams ineligible for the NCAA tournament (postseason bans, reclassifying teams), 2012-2026."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.rows = _rows("ineligible.csv")

    def test_columns_reasons_and_uniqueness(self):
        self.assertEqual(list(self.rows[0]), ["season", "team_id", "team_slug", "reason", "source_url", "check_url"])
        self.assertEqual({r["reason"] for r in self.rows}, INELIGIBLE_REASONS)
        self.assertTrue({int(r["season"]) for r in self.rows} <= set(INELIGIBLE_SEASONS))
        keys = [(r["season"], r["team_id"]) for r in self.rows]
        self.assertEqual(len(keys), len(set(keys)))
        slug_of = {}
        for r in self.rows:
            self.assertTrue(r["team_id"].isdigit(), r)
            self.assertEqual(slug_of.setdefault(r["team_id"], r["team_slug"]), r["team_slug"], r)

    def test_bans_have_two_sources(self):
        for r in self.rows:
            self.assertTrue(r["source_url"].startswith("https://"), r)
            if r["reason"] != "reclassifying":
                self.assertTrue(r["check_url"].startswith("https://"), r)
                self.assertNotEqual(r["source_url"], r["check_url"], r)

    def test_known_bans(self):
        have = {(int(r["season"]), r["team_slug"]) for r in self.rows if r["reason"] != "reclassifying"}
        for key in [(2013, "connecticut"), (2015, "syracuse"), (2016, "louisville"), (2016, "smu"),
                    (2021, "arizona"), (2021, "auburn"), (2022, "oklahoma-st"), (2027, "detroit-mercy"),
                    (2027, "alabama-am")]:
            self.assertIn(key, have)

    def test_no_ineligible_team_in_a_committee_field(self):
        inel = {(r["season"], r["team_slug"]) for r in self.rows}
        for name in ("seed_lists.csv", "top16_reveals.csv"):
            clash = [(r["season"], r["team_slug"]) for r in _rows(name) if (r["season"], r["team_slug"]) in inel]
            self.assertEqual(clash, [], name)

    def test_ids_agree_with_seed_lists(self):
        slug_by_id = {r["team_id"]: r["team_slug"] for r in _rows("seed_lists.csv")}
        for r in self.rows:
            if r["team_id"] in slug_by_id:
                self.assertEqual(slug_by_id[r["team_id"]], r["team_slug"])


class RevealCutoffFixtureTests(SimpleTestCase):
    """Data cutoff of each February reveal (Power 30 Task 7.5): the as-of date the backtest uses."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.rows = _rows("reveal_cutoffs.csv")

    def test_one_row_per_reveal_matching_the_reveal_file(self):
        self.assertEqual([int(r["season"]) for r in self.rows], REVEAL_SEASONS)
        dates = {r["season"]: r["reveal_date"] for r in _rows("top16_reveals.csv")}
        for r in self.rows:
            self.assertEqual(r["reveal_date"], dates[r["season"]], r["season"])

    def test_cutoff_is_before_the_reveal_and_sourced(self):
        for r in self.rows:
            d, c = date.fromisoformat(r["reveal_date"]), date.fromisoformat(r["data_cutoff"])
            self.assertTrue(1 <= (d - c).days <= 7, r)
            self.assertIn(r["basis"], {"stated", "day_before"}, r)
            self.assertTrue(r["source_url"].startswith("https://"), r)
            if r["basis"] == "day_before":
                self.assertEqual((d - c).days, 1, r)

    def test_stated_cutoffs(self):
        stated = {int(r["season"]): r["data_cutoff"] for r in self.rows if r["basis"] == "stated"}
        self.assertEqual(stated, {2020: "2020-02-07", 2021: "2021-02-12"})
