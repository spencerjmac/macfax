"""DATA-1 head coaches: /coaches rows flatten to one row per (coach, season, team) inside the year range."""

from datetime import date

from django.test import SimpleTestCase

from cfb import ingest_coaches as C
from cfb.ingest_detail import duplicates


def coach(cid, first, last, seasons, hire="2004-12-01T00:00:00.000Z"):
    return {"id": cid, "firstName": first, "lastName": last, "hireDate": hire, "seasons": seasons}


def season(year, team_id, school="Idaho", games=12, **kw):
    return {"year": year, "teamId": team_id, "school": school, "conference": "WAC", "games": games, "wins": 5,
            "losses": 7, "ties": 0, **kw}


class ParseCoachesTests(SimpleTestCase):
    def test_flatten_and_range(self):
        rows = [coach(1, "A", "One", [season(2004, 70), season(2005, 70), season(2013, 70), season(2014, 70)])]
        out = C.parse_coaches(rows, 2005, 2013)
        self.assertEqual([r["season"] for r in out], [2005, 2013])
        self.assertTrue(all(r["coach_id"] == 1 and r["team_espn_id"] == 70 for r in out))

    def test_team_matched_by_id_and_missing_team_skipped(self):
        rows = [coach(2, "B", "Two", [season(2010, 2, "Auburn"), season(2011, None)])]
        out = C.parse_coaches(rows, 2005, 2026)
        self.assertEqual([(r["season"], r["team_espn_id"], r["school"]) for r in out], [(2010, 2, "Auburn")])

    def test_one_coach_two_teams_same_season_kept(self):
        rows = [coach(3, "C", "Three", [season(2012, 70, games=4), season(2012, 2, "Auburn", games=8)])]
        out = C.parse_coaches(rows, 2005, 2026)
        self.assertEqual(len(out), 2)
        self.assertEqual(duplicates((r["coach_id"], r["season"], r["team_espn_id"]) for r in out), [])

    def test_duplicate_key_detected(self):
        rows = [coach(4, "D", "Four", [season(2012, 70), season(2012, 70)])]
        out = C.parse_coaches(rows, 2005, 2026)
        self.assertEqual(len(duplicates((r["coach_id"], r["season"], r["team_espn_id"]) for r in out)), 1)

    def test_blank_numbers_are_none(self):
        rows = [coach(5, "E", "Five", [season(2026, 70, games=None, srs=None, spOverall="")])]
        r = C.parse_coaches(rows, 2005, 2026)[0]
        self.assertIsNone(r["games"])
        self.assertIsNone(r["srs"])
        self.assertIsNone(r["sp_overall"])


class ParseHireTests(SimpleTestCase):
    def test_iso_timestamp(self):
        self.assertEqual(C.parse_hire("2004-12-01T00:00:00.000Z"), date(2004, 12, 1))

    def test_bad_or_missing(self):
        self.assertIsNone(C.parse_hire(None))
        self.assertIsNone(C.parse_hire("not-a-date"))
