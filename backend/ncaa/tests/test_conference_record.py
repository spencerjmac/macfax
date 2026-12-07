"""
Conference record (Game.is_conference, ncaa/analytics/conference_record.py) and the ESPN flag.

Invariants pinned here:
- ESPN's conferenceCompetition sets the flag; a conference tournament game (competition type TRNMNT) is False;
  a row with no boolean flag gives None (the game stays NULL).
- A conference record counts final games with is_conference true through the as-of date (next-day games that
  tipped before late_until too); False games never count.
- A NULL game counts only when both teams share a conference in the membership file and the game is not
  neutral, and it is listed in "fallback"; a flagged game between teams of different conferences is listed
  in "mismatch" but still counts.
"""

from datetime import date, datetime, time, timezone

from django.test import SimpleTestCase, TestCase

from ncaa.analytics.conference_record import (
    conference_membership, conference_records, flag_coverage, season_records,
)
from ncaa.management.commands.backfill_neutral_flags import espn_is_conference
from ncaa.models import Game, Team


def event(flag, kind="STD"):
    return {"_raw": {"competitions": [{"conferenceCompetition": flag, "type": {"abbreviation": kind}}]}}


class EspnFlagTests(SimpleTestCase):
    def test_flag_and_tournament(self):
        self.assertIs(espn_is_conference(event(True)), True)
        self.assertIs(espn_is_conference(event(False)), False)
        self.assertIs(espn_is_conference(event(True, "TRNMNT")), False)    # conference tournament
        self.assertIs(espn_is_conference(event(False, "TRNMNT")), False)   # a non-conference event
        self.assertIsNone(espn_is_conference(event(None)))
        self.assertIsNone(espn_is_conference({}))
        self.assertIsNone(espn_is_conference({"_raw": {"competitions": []}}))


class RecordTests(TestCase):
    def setUp(self):
        self.t = {s: Team.objects.create(name=s.upper(), slug=s) for s in ("a1", "a2", "a3", "b1")}
        self.membership = {"a1": "AAA", "a2": "AAA", "a3": "AAA", "b1": "BBB"}
        self.n = 0

    def game(self, home, away, day, hs=70, as_=60, flag=True, neutral=False, status="final", start=None):
        self.n += 1
        return Game.objects.create(
            season_year=2027, game_date=day, home_team=self.t[home], away_team=self.t[away], status=status,
            home_score=hs, away_score=as_, is_conference=flag, neutral_site=neutral,
            source_game_id=f"g{self.n}", start_time_utc=start)

    def records(self, as_of=date(2026, 12, 6), late=None):
        return conference_records(2027, as_of, late, self.membership)

    def test_counts_flagged_true_only(self):
        self.game("a1", "a2", date(2026, 12, 1))                       # a1 wins
        self.game("a2", "a3", date(2026, 12, 2), flag=False)           # non-conference or tournament
        self.game("a3", "a1", date(2026, 12, 3), hs=50, as_=60)        # a1 wins away
        self.game("a2", "a3", date(2026, 12, 4), status="scheduled", hs=None, as_=None)
        self.game("a2", "a1", date(2026, 12, 9))                       # after the as-of date
        r = self.records()
        self.assertEqual(r["records"], {"a1": [2, 0], "a2": [0, 1], "a3": [0, 1]})
        self.assertEqual((r["fallback"], r["mismatch"], r["unscored"]), ([], [], []))

    def test_null_flag_uses_membership_and_neutral_rule(self):
        self.game("a1", "a2", date(2026, 12, 1), flag=None)                 # same conference, home: counts
        self.game("a1", "a3", date(2026, 12, 2), flag=None, neutral=True)   # neutral: not counted
        self.game("a1", "b1", date(2026, 12, 3), flag=None)                 # different conferences
        r = self.records()
        self.assertEqual(r["records"], {"a1": [1, 0], "a2": [0, 1]})
        self.assertEqual([(g["home"], g["away"]) for g in r["fallback"]], [("a1", "a2")])

    def test_flagged_game_across_conferences_counts_and_is_listed(self):
        self.game("a1", "b1", date(2026, 12, 1))
        r = self.records()
        self.assertEqual(r["records"], {"a1": [1, 0], "b1": [0, 1]})
        self.assertEqual(len(r["mismatch"]), 1)

    def test_late_games_and_missing_scores(self):
        tip = datetime(2026, 12, 7, 3, 0, tzinfo=timezone.utc)             # Dec 6 10 PM ET, dated Dec 7
        self.game("a1", "a2", date(2026, 12, 7), start=tip)
        self.assertEqual(self.records()["records"], {})
        self.assertEqual(self.records(late=time(6, 0))["records"], {"a1": [1, 0], "a2": [0, 1]})
        self.game("a1", "a3", date(2026, 12, 1), hs=None, as_=None)
        r = self.records()
        self.assertEqual(len(r["unscored"]), 1)
        self.assertNotIn("a3", r["records"])


class SeasonsBeforeTheMembershipFilesTests(TestCase):
    """Past seasons use their own membership file; before the first file the frozen CONF_MAP applies."""

    def setUp(self):
        self.duke = Team.objects.create(name="Duke", slug="duke", is_d1=True)
        self.unc = Team.objects.create(name="North Carolina", slug="north-carolina", is_d1=True)

    def test_independents_are_not_a_conference(self):
        membership = conference_membership(2013)
        self.assertNotIn("IND", set(membership.values()))
        self.assertEqual(membership["utah-st"], "WAC")

    def test_no_error_and_null_flag_uses_membership(self):
        for year, flag in ((2026, None), (2013, True)):
            Game.objects.create(season_year=year, game_date=date(year, 2, 1), home_team=self.duke,
                                away_team=self.unc, status="final", home_score=80, away_score=70,
                                is_conference=flag, source_game_id=f"old{year}")
            r = conference_records(year, date(year, 3, 1))
            self.assertEqual(r["records"], {"duke": [1, 0], "north-carolina": [0, 1]}, year)
        self.assertEqual(conference_membership(2026)["duke"], "ACC")


class SeasonRecordsTests(TestCase):
    """season_records: "W-L" per team with a conference, only for a season whose D1-vs-D1 finals are flagged."""

    def setUp(self):
        self.t = {s: Team.objects.create(name=s, slug=s, is_d1=True) for s in ("utah-st", "boise-st", "duke")}
        self.t["d2"] = Team.objects.create(name="d2", slug="tiny-college", is_d1=False)
        self.n = 0

    def game(self, home, away, flag=True, hs=70, as_=60, day=date(2026, 12, 1), status="final"):
        self.n += 1
        Game.objects.create(season_year=2027, game_date=day, home_team=self.t[home], away_team=self.t[away],
                            status=status, home_score=hs, away_score=as_, is_conference=flag,
                            source_game_id=f"s{self.n}")

    def test_records_and_zero_before_the_first_conference_game(self):
        self.game("utah-st", "boise-st")
        self.game("boise-st", "utah-st", day=date(2026, 12, 5))
        self.game("utah-st", "duke", flag=False)
        r = season_records(2027)
        self.assertEqual((r["utah-st"], r["boise-st"], r["duke"]), ("1-1", "1-1", "0-0"))
        self.assertNotIn("tiny-college", r)
        self.assertEqual(season_records(2027, date(2026, 12, 2))["utah-st"], "1-0")

    def test_null_below_95_percent_flagged(self):
        for _ in range(18):
            self.game("utah-st", "boise-st")
        self.game("utah-st", "duke", flag=None)
        self.assertAlmostEqual(flag_coverage(2027), 18 / 19)           # 94.7%
        self.assertIsNone(season_records(2027))
        self.game("utah-st", "boise-st")                               # 19 of 20 = 95%
        self.assertIsNotNone(season_records(2027))

    def test_coverage_counts_only_played_d1_vs_d1_finals(self):
        self.game("utah-st", "boise-st")
        self.game("utah-st", "d2", flag=None)                          # non-D1 opponent
        self.game("utah-st", "duke", flag=None, hs=0, as_=0)           # canceled, stored 0-0 final
        self.game("utah-st", "duke", flag=None, status="scheduled", hs=None, as_=None)
        self.assertEqual(flag_coverage(2027), 1.0)

    def test_season_with_no_games_has_no_records(self):
        self.assertIsNone(flag_coverage(2013))
        self.assertIsNone(season_records(2013))
