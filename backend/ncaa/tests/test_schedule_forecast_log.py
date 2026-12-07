"""
The schedule ahead and the forecast log (nightly, update_ncaa_teams).

Invariants pinned here:
- The nightly ingest and neutral backfill cover the week ahead (SCHEDULE_LOOKAHEAD_DAYS), and the nightly
  scores the forecast log, then logs the next FORECAST_HOURS of games, after the ratings steps.
- backfill_neutral_flags stores ESPN's tip-off on games not yet final (never a TBD time, never a final's).
- A scheduled NCAA game that drops off its date's scoreboard is marked canceled; it is listed again (back to
  scheduled) when the scoreboard lists it again. A date whose feed lost most games is left alone.
- Re-listed scheduled games count as updated in the ingest summary, not skipped.
- NCAA feed states canceled / postponed (or a canceled note) map to those statuses.
- snapshot_predictions --next-hours: D-I v D-I games tipping in the window (untimed: today's), never a game
  past tip-off, never a replaced forecast of a started game (--force included); a missing rating fails the
  step without stopping the other games.
- compute_validation_results scores played finals only: a canceled, 0-0 or score-less game is not scored and
  is not an error.
"""

from datetime import date, datetime, timedelta, timezone as dt_tz
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from django.utils import timezone

from ncaa.management.commands.ingest_gamelogs import Command as Ingest
from ncaa.management.commands.update_ncaa_teams import FORECAST_HOURS, SCHEDULE_LOOKAHEAD_DAYS
from ncaa.models import Game, NationalAverages, Season, Team, TeamExternalId, TeamSeasonRatings
from ncaa.utils.game_time import ET
from ncaa.utils.ncaa_api import NCAAAPIClient
from ncaa.utils.team_mapping import TeamMapper
from validation.management.commands.snapshot_predictions import has_started, in_next_hours
from validation.models import GameValidationResult, PredictionSnapshot

NOW = datetime(2026, 12, 6, 11, 0, tzinfo=dt_tz.utc)   # 06:00 ET, when the nightly logs forecasts
TODAY = date(2026, 12, 6)


def at_et(day, hour, minute=0):
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=ET).astimezone(dt_tz.utc)


class PipelineTests(TestCase):
    def test_week_ahead_and_forecast_steps(self):
        Season.objects.create(year=2027, display_name="2026-27")
        with mock.patch("ncaa.management.commands._pipeline_base.call_command") as cc, \
             mock.patch("ncaa.management.commands.update_ncaa_teams.connection"), \
             mock.patch("ncaa.management.commands.update_ncaa_teams.Command._season_has_final_games",
                        return_value=True):
            call_command("update_ncaa_teams", season=2027, days=3, stdout=StringIO(), stderr=StringIO())
        calls = {c.args[0]: c.kwargs for c in cc.call_args_list}
        names = [c.args[0] for c in cc.call_args_list]
        end = (date.today() + timedelta(days=SCHEDULE_LOOKAHEAD_DAYS)).isoformat()
        self.assertEqual(calls["ingest_gamelogs"]["end"], end)
        self.assertEqual(calls["backfill_neutral_flags"]["end"], end)
        self.assertEqual(calls["snapshot_predictions"], {"season": 2027, "next_hours": FORECAST_HOURS})
        self.assertLess(names.index("compute_wab"), names.index("compute_validation_results"))
        self.assertLess(names.index("compute_validation_results"), names.index("snapshot_predictions"))


class Teams:
    @classmethod
    def teams(cls):
        cls.season = Season.objects.create(year=2027, display_name="2026-27")
        cls.ku = Team.objects.create(name="Kansas", slug="kansas", is_d1=True)
        cls.uk = Team.objects.create(name="Kentucky", slug="kentucky", is_d1=True)
        cls.duke = Team.objects.create(name="Duke", slug="duke", is_d1=True)
        cls.d2 = Team.objects.create(name="Tiny College", slug="tiny-college", is_d1=False)

    def game(self, gid, day, home, away, status="scheduled", tip=None, raw=None, **kw):
        return Game.objects.create(season_year=2027, game_date=day, home_team=home, away_team=away, status=status,
                                   source="ncaa", source_game_id=gid, start_time_utc=tip, raw_json=raw or {}, **kw)


class TipTimeTests(Teams, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.teams()
        TeamExternalId.objects.create(team=cls.ku, source="espn", external_id="2305", external_name="Kansas",
                                      confidence=1.0)
        TeamExternalId.objects.create(team=cls.uk, source="espn", external_id="96", external_name="Kentucky",
                                      confidence=1.0)

    def backfill(self, events):
        client = mock.Mock()
        client.get_scoreboard.side_effect = lambda d: events
        with mock.patch("ncaa.utils.ncaa_api.ESPNAPIClient", return_value=client):
            call_command("backfill_neutral_flags", season=2027, stdout=StringIO())

    @staticmethod
    def event(stamp, time_valid=True, detail="Sat, December 12th at 7:00 PM EST"):
        return {"home": {"id": "96"}, "away": {"id": "2305"}, "neutral_site": False, "date": stamp,
                "_raw": {"competitions": [{"timeValid": time_valid}], "status": {"type": {"detail": detail}}}}

    def test_scheduled_game_gets_espn_tip(self):
        g = self.game("1", date(2026, 12, 12), self.uk, self.ku)
        self.backfill([self.event("2026-12-13T00:00Z")])
        g.refresh_from_db()
        self.assertEqual(g.start_time_utc, at_et(date(2026, 12, 12), 19))

    def test_tbd_time_final_game_and_other_date_are_left_alone(self):
        g = self.game("1", date(2026, 12, 12), self.uk, self.ku)
        self.backfill([self.event("2026-12-12T05:00Z", time_valid=False)])
        self.backfill([self.event("2026-12-12T05:00Z", detail="TBD")])
        g.refresh_from_db()
        self.assertIsNone(g.start_time_utc)
        # ESPN's time falls on another Eastern date than the stored game: not this game's tip
        self.backfill([self.event("2026-12-14T00:00Z")])
        g.refresh_from_db()
        self.assertIsNone(g.start_time_utc)
        f = self.game("2", date(2026, 12, 5), self.uk, self.ku, status="final", home_score=70, away_score=60)
        self.backfill([self.event("2026-12-06T00:00Z")])
        f.refresh_from_db()
        self.assertIsNone(f.start_time_utc)


def ncaa_row(gid, home, away, state="pre", day=date(2026, 12, 12)):
    """A row as NCAAAPIClient.get_scoreboard normalizes it."""
    return {"id": gid, "date": day.strftime("%m/%d/%Y"), "status": NCAAAPIClient()._map_game_state(state),
            "neutral_site": False, "home": {"id": f"{gid}_home", "name": home, "score": ""},
            "away": {"id": f"{gid}_away", "name": away, "score": ""}, "_raw": {"gameState": state}}


class ScheduleIngestTests(Teams, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.teams()

    def ingest(self, boards, start=date(2026, 12, 12), end=date(2026, 12, 12)):
        api = mock.Mock()
        api.get_scoreboard.side_effect = lambda d: boards.get(d, [])
        cmd = Ingest(stdout=StringIO())
        return cmd._ingest_games(self.season, start, end, api, TeamMapper(source="ncaa"),
                                 refresh=False, dry_run=False)

    def test_relisted_scheduled_games_count_as_updated(self):
        board = {date(2026, 12, 12): [ncaa_row("100", "Kentucky", "Kansas"), ncaa_row("101", "Duke", "Kansas")]}
        first = self.ingest(board)
        self.assertEqual((first["games_created"], first["games_updated"], first["games_skipped"]), (2, 0, 0))
        second = self.ingest(board)
        self.assertEqual((second["games_created"], second["games_updated"], second["games_skipped"]), (0, 2, 0))

    def test_moved_game_updates_in_place(self):
        self.ingest({date(2026, 12, 12): [ncaa_row("100", "Kentucky", "Kansas"), ncaa_row("101", "Duke", "Kansas")]})
        moved = {date(2026, 12, 12): [ncaa_row("101", "Duke", "Kansas")],
                 date(2026, 12, 13): [ncaa_row("100", "Kentucky", "Kansas", day=date(2026, 12, 13))]}
        stats = self.ingest(moved, end=date(2026, 12, 13))
        g = Game.objects.get(source_game_id="100")
        self.assertEqual((g.game_date, g.status), (date(2026, 12, 13), "scheduled"))
        self.assertEqual(stats["games_unlisted"], 0)
        self.assertEqual(Game.objects.filter(home_team__slug="kentucky").count(), 1)

    def test_unlisted_game_is_canceled_and_comes_back(self):
        rows = [ncaa_row(str(i), "Kentucky", "Kansas") for i in range(100, 103)]
        self.ingest({date(2026, 12, 12): rows})
        stats = self.ingest({date(2026, 12, 12): rows[1:]})
        self.assertEqual(stats["games_unlisted"], 1)
        self.assertEqual(Game.objects.get(source_game_id="100").status, "canceled")
        self.ingest({date(2026, 12, 12): rows})
        self.assertEqual(Game.objects.get(source_game_id="100").status, "scheduled")

    def test_broken_or_empty_feed_cancels_nothing(self):
        rows = [ncaa_row(str(i), "Kentucky", "Kansas") for i in range(100, 103)]
        self.ingest({date(2026, 12, 12): rows})
        self.assertEqual(self.ingest({date(2026, 12, 12): rows[:1]})["games_unlisted"], 0)   # 2 of 3 missing
        self.assertEqual(self.ingest({})["games_unlisted"], 0)                                 # fetch gave nothing
        self.assertEqual(set(Game.objects.values_list("status", flat=True)), {"scheduled"})

    def test_final_and_other_dates_are_not_touched(self):
        self.game("900", date(2026, 12, 12), self.uk, self.duke, status="final", home_score=70, away_score=60)
        self.game("901", date(2026, 12, 20), self.uk, self.duke)
        self.ingest({date(2026, 12, 12): [ncaa_row("100", "Kentucky", "Kansas"), ncaa_row("101", "Duke", "Kansas")]})
        self.assertEqual(Game.objects.get(source_game_id="900").status, "final")
        self.assertEqual(Game.objects.get(source_game_id="901").status, "scheduled")

    def test_ncaa_states(self):
        m = NCAAAPIClient()._map_game_state
        self.assertEqual([m(s) for s in ("pre", "live", "final", "canceled", "Cancelled", "postponed", "PPD", None)],
                         ["scheduled", "in_progress", "final", "canceled", "canceled", "postponed", "postponed",
                          "scheduled"])
        self.assertEqual(m("pre", {"currentPeriod": "Canceled"}), "canceled")
        self.assertEqual(m("pre", {"finalMessage": "Postponed"}), "postponed")
        self.assertEqual(m("final", {"finalMessage": "FINAL"}), "final")


class ForecastLogTests(Teams, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.teams()
        NationalAverages.objects.create(season=cls.season, avg_ortg=105.0, avg_pace=68.0, avg_efg=50.0, avg_tov=18.0,
                                        avg_orb=30.0, avg_ftr=33.0, total_possessions=1000.0, total_games=10,
                                        hca_points=3.0, prediction_sigma=11.0)
        for team, em in ((cls.ku, 25.0), (cls.uk, 10.0)):
            TeamSeasonRatings.objects.create(team=team, season=cls.season, adj_o=110 + em / 2, adj_d=110 - em / 2,
                                             adj_em=em, adj_tempo=68.0)

    def snapshot(self, now=NOW, **kw):
        with mock.patch("validation.management.commands.snapshot_predictions.timezone.now", return_value=now):
            call_command("snapshot_predictions", season=2027, next_hours=24, stdout=StringIO(), **kw)

    def logged(self):
        return set(PredictionSnapshot.objects.values_list("game__source_game_id", flat=True))

    def test_window(self):
        self.game("tonight", TODAY, self.uk, self.ku, tip=at_et(TODAY, 19))
        self.game("late", TODAY + timedelta(days=1), self.uk, self.ku, tip=at_et(TODAY + timedelta(days=1), 0, 30))
        self.game("tomorrow", TODAY + timedelta(days=1), self.uk, self.ku, tip=at_et(TODAY + timedelta(days=1), 19))
        self.game("tba", TODAY, self.uk, self.ku, raw={"_raw": {"startTime": "TBA", "startTimeEpoch": "1765000000"}})
        self.game("tba-tomorrow", TODAY + timedelta(days=1), self.uk, self.ku, raw={"_raw": {"startTime": "TBA"}})
        self.game("tipped", TODAY, self.uk, self.ku, tip=at_et(TODAY, 5))
        self.game("non-d1", TODAY, self.uk, self.d2, tip=at_et(TODAY, 19))
        self.game("canceled", TODAY, self.uk, self.ku, status="canceled", tip=at_et(TODAY, 19))
        self.snapshot()
        self.assertEqual(self.logged(), {"tonight", "late", "tba"})

    def test_saved_forecast_is_kept_and_never_replaced_after_tip(self):
        g = self.game("tonight", TODAY, self.uk, self.ku, tip=at_et(TODAY, 19))
        self.snapshot()
        first = PredictionSnapshot.objects.get(game=g)
        self.snapshot(now=NOW + timedelta(hours=1))              # a second run: kept
        self.assertEqual(PredictionSnapshot.objects.get(game=g).pk, first.pk)
        self.snapshot(now=NOW + timedelta(hours=1), force=True)  # forced before tip: replaced
        second = PredictionSnapshot.objects.get(game=g)
        self.assertNotEqual(second.pk, first.pk)
        with mock.patch("validation.management.commands.snapshot_predictions.timezone.now",
                        return_value=at_et(TODAY, 19, 5)):
            call_command("snapshot_predictions", season=2027, date=TODAY.isoformat(), force=True, stdout=StringIO())
        self.assertEqual(PredictionSnapshot.objects.get(game=g).pk, second.pk)   # after tip: never

    def test_missing_rating_fails_the_step_but_logs_the_rest(self):
        self.game("ok", TODAY, self.uk, self.ku, tip=at_et(TODAY, 19))
        self.game("no-rating", TODAY, self.duke, self.ku, tip=at_et(TODAY, 20))
        with self.assertRaises(CommandError):
            self.snapshot()
        self.assertEqual(self.logged(), {"ok"})

    def test_forecast_uses_full_season_ratings_only(self):
        for team, em in ((self.ku, -40.0), (self.uk, 40.0)):     # pre-tournament rows that would flip the pick
            TeamSeasonRatings.all_objects.create(team=team, season=self.season, is_pre_tournament=True,
                                                 adj_o=110 + em / 2, adj_d=110 - em / 2, adj_em=em, adj_tempo=68.0)
        self.game("tonight", TODAY, self.uk, self.ku, tip=at_et(TODAY, 19))
        self.snapshot()
        p = PredictionSnapshot.objects.get()
        self.assertEqual((p.home_adj_o, p.away_adj_o), (115.0, 122.5))   # the full-season rows
        self.assertEqual(p.predicted_winner, self.ku)

    def test_has_started_and_window_helpers(self):
        g = self.game("x", TODAY, self.uk, self.ku, raw={"_raw": {"startTime": "TBA"}})
        self.assertFalse(has_started(g, NOW))
        self.assertTrue(has_started(g, at_et(TODAY, 10)))
        self.assertTrue(in_next_hours(g, NOW, 24))
        g.start_time_utc = at_et(TODAY, 19)
        self.assertTrue(in_next_hours(g, NOW, 24))
        self.assertFalse(in_next_hours(g, NOW, 6))
        self.assertTrue(has_started(g, at_et(TODAY, 19)))

    def test_scoring(self):
        games = {gid: self.game(gid, TODAY, self.uk, self.ku, tip=at_et(TODAY, 19))
                 for gid in ("won", "canceled", "zero", "no-score")}
        self.snapshot()
        Game.objects.filter(source_game_id="won").update(status="final", home_score=60, away_score=75)
        Game.objects.filter(source_game_id="canceled").update(status="canceled")
        Game.objects.filter(source_game_id="zero").update(status="final", home_score=0, away_score=0)
        Game.objects.filter(source_game_id="no-score").update(status="final")
        call_command("compute_validation_results", season=2027, stdout=StringIO())   # no error
        result = GameValidationResult.objects.get()
        self.assertEqual(result.game, games["won"])
        self.assertTrue(result.winner_correct)    # Kansas (away, AdjEM 25) favored over Kentucky (10) + 3 HCA
        snap = PredictionSnapshot.objects.get(game=games["won"])
        self.assertAlmostEqual(result.margin_abs_error, abs(snap.projected_home_margin - (60 - 75)))
