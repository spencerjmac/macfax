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

from ncaa.analytics.conference_record import conference_records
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
