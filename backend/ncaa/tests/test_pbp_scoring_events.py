"""
sync_ncaa_pbp writes ScoringEvent rows (kill shots = 10-0 runs in compute_team_metrics).

- scoring_events_from_plays: one event per play where exactly one side's running score rises,
  read in the plays' orientation; corrections and two-sided changes make no event.
- _write_scoring_events: stores the running score in the Game's home/away order (an NCAA-sourced
  game's home can be ESPN's away), only for the game's own two teams, replacing earlier rows.
- compute_team_metrics counts a 10-0 run once per team from those rows.
- ingest_gamelogs no longer has the placeholder extractor (it deleted a game's events on re-ingest).
"""
from collections import defaultdict
from datetime import date

from django.test import SimpleTestCase, TestCase

from ncaa.management.commands.compute_team_metrics import Command as MetricsCommand
from ncaa.management.commands.ingest_gamelogs import Command as IngestCommand
from ncaa.management.commands.sync_ncaa_pbp import Command as PbpCommand
from ncaa.management.commands.sync_ncaa_pbp import scoring_events_from_plays
from ncaa.models import Game, ScoringEvent, Season, Team, TeamGameStats


def play(seq, h, a, team="", period=1, clock="10:00", scoring=True, value=None):
    p = {"sequenceNumber": str(seq), "homeScore": h, "awayScore": a, "team": {"id": team},
         "period": {"number": period}, "clock": {"displayValue": clock}, "id": f"p{seq}", "scoringPlay": scoring}
    if value is not None:
        p["scoreValue"] = value
    return p


class EventsFromPlaysTests(SimpleTestCase):
    def test_basic_sequence_in_numeric_order(self):
        plays = [play(1000, 5, 2), play(1, 0, 0), play(2, 2, 0, "H"), play(3, 2, 3, "A"),
                 play(4, 2, 3), play(999, 4, 2, "H")]  # 999 must sort before 1000
        ev, anom = scoring_events_from_plays(plays, "H", "A")
        self.assertEqual([(e["espn_team_id"], e["points"], e["home_score"], e["away_score"]) for e in ev],
                         [("H", 2, 2, 0), ("A", 3, 2, 3), ("H", 1, 5, 2)])
        self.assertEqual(anom["score_fell"], 1)    # 2-3 -> 4-2: away fell (correction); 4-2 -> 5-2 is +1

    def test_orientation_is_the_callers(self):
        plays = [play(1, 2, 0, "X"), play(2, 2, 1, "Y")]
        ev, _ = scoring_events_from_plays(plays, "X", "Y")
        self.assertEqual([e["espn_team_id"] for e in ev], ["X", "Y"])
        ev, _ = scoring_events_from_plays(plays, "Y", "X")   # flipped: homeScore is Y's
        self.assertEqual([e["espn_team_id"] for e in ev], ["Y", "X"])

    def test_anomalies(self):
        plays = [play(1, 2, 2), play(2, 6, 2, "A", value=2), play(3, "x", None), play(4, 6, 0)]
        ev, anom = scoring_events_from_plays(plays, "H", "A")
        self.assertEqual(anom, {"both_changed": 1, "score_fell": 1, "rise_over_3": 1,
                                "value_mismatch": 1, "team_mismatch": 1})
        self.assertEqual([(e["points"]) for e in ev], [4])
        self.assertEqual([e["seq"] for e in ev], [1])

    def test_late_entered_non_scoring_play_with_old_score_is_ignored(self):
        # ESPN 401823224: a substitution entered late carries the score at its real time (47-29)
        # between plays at 57-31; it must not become a drop and a fake 10-2 basket.
        plays = [play(1, 55, 31, "H"), play(2, 57, 31, "H"), play(3, 47, 29, "A", scoring=False),
                 play(4, 57, 31, "H", scoring=False), play(5, 57, 33, "A")]
        ev, anom = scoring_events_from_plays(plays, "H", "A")
        self.assertEqual([(e["espn_team_id"], e["points"], e["home_score"], e["away_score"]) for e in ev],
                         [("H", 2, 57, 31), ("A", 2, 57, 33)])
        self.assertEqual(anom["both_changed"], 1)   # 0-0 -> 55-31: the fixture starts mid-game
        self.assertEqual(anom["score_fell"], 0)


class ClockOrderTests(SimpleTestCase):
    def test_late_entered_scoring_play_goes_back_to_its_clock(self):
        # entered late: sequenceNumber after the 10:00 basket, clock 12:00, score at 12:00
        plays = [play(1, 2, 0, "H", clock="15:00"), play(3, 4, 3, "H", clock="10:00"),
                 play(9, 2, 3, "A", clock="12:00")]
        ev, anom = scoring_events_from_plays(plays, "H", "A")
        self.assertEqual([(e["espn_team_id"], e["points"]) for e in ev], [("H", 2), ("A", 3), ("H", 2)])
        self.assertEqual(sum(anom.values()), 0)

    def test_sub_minute_clocks_and_ties(self):
        plays = [play(5, 2, 0, "H", clock="0:58"), play(6, 2, 3, "A", clock="45.3"),
                 play(7, 3, 3, "H", clock="45.3"), play(8, 4, 3, "H", clock="0:12.0"),
                 play(1, 0, 0, "H", clock="1:30", scoring=False)]
        ev, _ = scoring_events_from_plays(plays, "H", "A")
        self.assertEqual([(e["espn_team_id"], e["points"]) for e in ev], [("H", 2), ("A", 3), ("H", 1), ("H", 1)])


class WriteEventsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        Season.objects.create(year=2026, display_name="2025-26")
        cls.home = Team.objects.create(slug="h", name="Home", is_d1=True)
        cls.away = Team.objects.create(slug="a", name="Away", is_d1=True)
        cls.other = Team.objects.create(slug="o", name="Other", is_d1=True)
        cls.game = Game.objects.create(season_year=2026, game_date=date(2025, 11, 28), home_team=cls.home,
                                       away_team=cls.away, status="final", home_score=12, away_score=2,
                                       source="ncaa", source_game_id="g1")
        # box rows: kill shots count over the metrics' games (TeamGameStats vs D1 opponents)
        TeamGameStats.objects.create(game=cls.game, team=cls.home, opponent=cls.away, home_away="H", pts=12)
        TeamGameStats.objects.create(game=cls.game, team=cls.away, opponent=cls.home, home_away="A", pts=2)

    def _write(self, plays, h_espn, a_espn, team_map):
        mism, anom = [], defaultdict(int)
        n = PbpCommand()._write_scoring_events(self.game, plays, h_espn, a_espn, team_map, False, mism, anom)
        return n, mism

    def test_flipped_orientation_stores_game_order(self):
        # plays' home is our away team (neutral site): homeScore is Away's score
        plays = [play(1, 2, 0), play(2, 2, 3), play(3, 2, 6), play(4, 2, 9), play(5, 2, 12)]
        n, mism = self._write(plays, "EA", "EH", {"EA": self.away, "EH": self.home})
        self.assertEqual(n, 5)
        self.assertEqual(mism, [])          # last event 12-2 in Game order = the final
        rows = list(ScoringEvent.objects.filter(game=self.game).order_by("seq"))
        self.assertEqual([(r.scoring_team_id, r.points, r.home_score, r.away_score) for r in rows],
                         [(self.away.pk, 2, 0, 2), (self.home.pk, 3, 3, 2), (self.home.pk, 3, 6, 2),
                          (self.home.pk, 3, 9, 2), (self.home.pk, 3, 12, 2)])
        # 10-0 run by Home: one kill shot for Home, one against Away
        cmd = MetricsCommand()
        season = Season.objects.get(year=2026)
        self.assertEqual(cmd._compute_kill_shots(self.home, season, False), {"kill_shot_games": 1, "kill_shots_for": 1, "kill_shots_against": 0})
        self.assertEqual(cmd._compute_kill_shots(self.away, season, False), {"kill_shot_games": 1, "kill_shots_for": 0, "kill_shots_against": 1})
        self.assertTrue(all(r.raw_json is None for r in rows))   # raw plays not stored
        # rewrite replaces
        n, _ = self._write(plays[:2], "EA", "EH", {"EA": self.away, "EH": self.home})
        self.assertEqual(ScoringEvent.objects.filter(game=self.game).count(), 2)

    def test_wrong_teams_or_unmapped_write_nothing(self):
        plays = [play(1, 2, 0), play(2, 2, 3)]
        self.assertEqual(self._write(plays, "EH", "EO", {"EH": self.home, "EO": self.other})[0], 0)
        self.assertEqual(self._write(plays, "EH", "EA", {"EH": self.home, "EA": None})[0], 0)
        self.assertFalse(ScoringEvent.objects.filter(game=self.game).exists())

    def test_final_mismatch_reported(self):
        n, mism = self._write([play(1, 2, 0), play(2, 2, 3)], "EH", "EA", {"EH": self.home, "EA": self.away})
        self.assertEqual((n, mism), (2, [self.game.pk]))


class PlaceholderRetiredTests(SimpleTestCase):
    def test_ingest_has_no_scoring_event_extractor(self):
        for name in ("_extract_scoring_events", "_extract_points_from_play", "_find_team_by_external_id"):
            self.assertFalse(hasattr(IngestCommand, name), name)
