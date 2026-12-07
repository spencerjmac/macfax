"""
refresh_ncaa_schedule (the rest of the season, dates only) and close_stale_games (rows left 'scheduled').

- Rows match by source id: no second row on a rerun, moves update in place, played games are never touched.
- Date-only rows: no tip time, no box fetch, no Team or mapping rows written.
- Stale rows follow the game page; a missed result is ingested.
- The nightly closes stale games, and reloads the schedule one weekday.
"""

from datetime import date, datetime, timedelta, timezone as dt_tz
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from ncaa.management.commands.close_stale_games import status_for
from ncaa.management.commands.update_ncaa_teams import SCHEDULE_REFRESH_WEEKDAY
from ncaa.models import Game, Season, Team, TeamExternalId
from ncaa.utils.game_time import listed_tip
from ncaa.utils.ncaa_api import NCAAAPIClient, NCAAAPIError

NOW = datetime(2026, 12, 7, 15, 0, tzinfo=dt_tz.utc)
D1, D2 = date(2027, 1, 9), date(2027, 1, 10)
REFRESH = "ncaa.management.commands.refresh_ncaa_schedule"
STALE = "ncaa.management.commands.close_stale_games"


def row(gid, home, away, day, state="pre", home_score="", away_score=""):
    """A row as NCAAAPIClient.get_scoreboard normalizes it."""
    return {"id": gid, "date": day.strftime("%m/%d/%Y"), "status": NCAAAPIClient()._map_game_state(state),
            "neutral_site": False, "home": {"id": f"{gid}_home", "name": home, "score": home_score},
            "away": {"id": f"{gid}_away", "name": away, "score": away_score},
            "_raw": {"gameState": state, "startTime": "7:00 PM ET", "startTimeEpoch": "1799000000"}}


class Fixture(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.season = Season.objects.create(year=2027, display_name="2026-27", selection_sunday_date=date(2027, 3, 14))
        cls.ku = Team.objects.create(name="Kansas", slug="kansas", is_d1=True)
        cls.uk = Team.objects.create(name="Kentucky", slug="kentucky", is_d1=True)
        cls.duke = Team.objects.create(name="Duke", slug="duke", is_d1=True)
        cls.d2 = Team.objects.create(name="Tiny College", slug="tiny-college", is_d1=False)

    def game(self, gid, day, home, away, status="scheduled", **kw):
        return Game.objects.create(season_year=2027, game_date=day, home_team=home, away_team=away, status=status,
                                   source="ncaa", source_game_id=gid, **kw)


class RefreshTests(Fixture):
    def refresh(self, boards, start=D1, end=D2, **kw):
        api = mock.Mock()

        def board(day):
            rows = boards.get(day, [])
            if rows is NCAAAPIError:
                raise NCAAAPIError("HTTP 500")
            return rows

        api.get_scoreboard.side_effect = board
        out = StringIO()
        with mock.patch(f"{REFRESH}.NCAAAPIClient", return_value=api):
            call_command("refresh_ncaa_schedule", season=2027, start=start, end=end, stdout=out, **kw)
        api.get_game_details.assert_not_called()   # no box fetch
        return out.getvalue()

    def test_creates_date_only_rows_once(self):
        boards = {D1: [row("1", "Kansas", "Kentucky", D1)], D2: [row("2", "Duke", "Tiny College", D2)]}
        self.assertIn("created 2", self.refresh(boards))
        g = Game.objects.get(source_game_id="1")
        self.assertEqual((g.game_date, g.status, g.home_team, g.away_team), (D1, "scheduled", self.ku, self.uk))
        self.assertEqual((g.home_score, g.away_score, g.start_time_utc), (None, None, None))
        self.assertIsNone(listed_tip(g.start_time_utc, g.raw_json))
        again = self.refresh(boards)
        self.assertIn("created 0", again)
        self.assertIn("unchanged 2", again)
        self.assertEqual(Game.objects.count(), 2)

    def test_unknown_team_is_skipped_and_nothing_else_is_written(self):
        teams, ids = Team.objects.count(), TeamExternalId.objects.count()
        out = self.refresh({D1: [row("1", "Kansas", "Nowhere Bible", D1)]})
        self.assertIn("team not in database 1", out)
        self.assertIn("Nowhere Bible (1)", out)
        self.assertEqual((Game.objects.count(), Team.objects.count(), TeamExternalId.objects.count()),
                         (0, teams, ids))

    def test_same_teams_same_date_under_another_id_is_not_duplicated(self):
        self.game("old", D1, self.uk, self.ku, status="final", home_score=70, away_score=60)
        out = self.refresh({D1: [row("new", "Kansas", "Kentucky", D1)]})
        self.assertIn("same teams same date 1", out)
        self.assertEqual(Game.objects.count(), 1)

    def test_reissued_id_replaces_the_dropped_row(self):
        old = self.game("old", D1, self.ku, self.uk)
        self.game("keep", D1, self.duke, self.d2)
        out = self.refresh({D1: [row("new", "Kansas", "Kentucky", D1), row("keep", "Duke", "Tiny College", D1)]})
        self.assertIn("canceled (unlisted) 1", out)
        old.refresh_from_db()
        self.assertEqual(old.status, "canceled")
        self.assertEqual(Game.objects.get(source_game_id="new").status, "scheduled")

    def test_moved_game_updates_in_place_and_loses_its_tip(self):
        g = self.game("1", D1, self.ku, self.uk, start_time_utc=NOW, neutral_site=True, is_conference=True)
        out = self.refresh({D2: [row("1", "Kansas", "Kentucky", D2)]})
        self.assertIn("(moved 1)", out)
        g.refresh_from_db()
        self.assertEqual((g.game_date, g.start_time_utc, g.neutral_site, g.is_conference), (D2, None, True, True))
        self.assertEqual(Game.objects.count(), 1)

    def test_unchanged_game_keeps_its_feed_row_and_tip(self):
        raw = row("1", "Kansas", "Kentucky", D1)
        g = self.game("1", D1, self.ku, self.uk, start_time_utc=NOW, raw_json=raw)
        self.refresh({D1: [row("1", "Kansas", "Kentucky", D1)]})
        g.refresh_from_db()
        self.assertEqual((g.start_time_utc, g.raw_json), (NOW, raw))

    def test_canceled_row_listed_again_is_scheduled(self):
        g = self.game("1", D1, self.ku, self.uk, status="canceled")
        self.refresh({D1: [row("1", "Kansas", "Kentucky", D1)]})
        g.refresh_from_db()
        self.assertEqual(g.status, "scheduled")

    def test_played_games_are_never_touched_or_created(self):
        g = self.game("1", D1, self.ku, self.uk, status="final", home_score=70, away_score=60)
        out = self.refresh({D1: [row("1", "Kansas", "Kentucky", D1, state="pre"),
                                 row("2", "Duke", "Tiny College", D1, state="final", home_score="80",
                                     away_score="50")]})
        g.refresh_from_db()
        self.assertEqual((g.status, g.home_score, g.away_score), ("final", 70, 60))
        self.assertIn("played or live 1", out)
        self.assertEqual(Game.objects.count(), 1)

    def test_dry_run_reports_the_real_counts_and_writes_nothing(self):
        gone = self.game("gone", D1, self.duke, self.d2)
        self.game("keep", D1, self.duke, self.ku)
        out = self.refresh({D1: [row("1", "Kansas", "Kentucky", D1), row("keep", "Duke", "Kansas", D1)]},
                           dry_run=True)
        self.assertIn("created 1", out)
        self.assertIn("canceled (unlisted) 1", out)
        gone.refresh_from_db()
        self.assertEqual((gone.status, Game.objects.count()), ("scheduled", 2))

    def test_failed_date_is_counted_and_all_failed_is_an_error(self):
        out = self.refresh({D1: NCAAAPIError, D2: [row("2", "Duke", "Kansas", D2)]})
        self.assertIn("(1 failed)", out)
        self.assertIn("created 1", out)
        with self.assertRaises(CommandError):
            self.refresh({D1: NCAAAPIError, D2: NCAAAPIError})

    def test_default_window_is_today_through_selection_sunday(self):
        api = mock.Mock()
        api.get_scoreboard.return_value = []
        with mock.patch(f"{REFRESH}.NCAAAPIClient", return_value=api), \
             mock.patch(f"{REFRESH}.timezone.now", return_value=NOW):
            call_command("refresh_ncaa_schedule", season=2027, stdout=StringIO())
        days = [c.args[0] for c in api.get_scoreboard.call_args_list]
        self.assertEqual((days[0], days[-1]), (date(2026, 12, 7), date(2027, 3, 14)))


class StaleGameTests(Fixture):
    def close(self, states, **kw):
        api = mock.Mock()
        api.get_game_state.side_effect = states.get
        out = StringIO()
        with mock.patch(f"{STALE}.NCAAAPIClient", return_value=api), \
             mock.patch(f"{STALE}.timezone.now", return_value=NOW), \
             mock.patch(f"{STALE}.call_command") as ingest:
            call_command("close_stale_games", season=2027, stdout=out, **kw)
        self.asked = [c.args[0] for c in api.get_game_state.call_args_list]
        return out.getvalue(), ingest

    def statuses(self):
        return dict(Game.objects.values_list("source_game_id", "status"))

    def test_page_states(self):
        self.assertEqual([status_for(s) for s in ("cancelled", "canceled", "deleted", "postponed", "final", "pre",
                                                  None)],
                         ["canceled", "canceled", "canceled", "postponed", "final", None, None])

    def test_stale_rows_follow_the_game_page(self):
        old = date(2026, 11, 14)
        for gid in ("c", "d", "p", "pre", "none"):
            self.game(gid, old, self.ku, self.uk)
        out, ingest = self.close({"c": "cancelled", "d": "deleted", "p": "postponed", "pre": "pre"})
        self.assertEqual(self.statuses(), {"c": "canceled", "d": "canceled", "p": "postponed",
                                           "pre": "scheduled", "none": "scheduled"})
        self.assertIn("marked 3 | played 0 | left 2", out)
        ingest.assert_not_called()

    def test_missed_result_is_ingested(self):
        self.game("f", date(2026, 11, 3), self.ku, self.d2)
        out, ingest = self.close({"f": "final"})
        self.assertIn("played 1", out)
        self.assertEqual(ingest.call_args.args, ("ingest_gamelogs",))
        kwargs = ingest.call_args.kwargs
        self.assertEqual((kwargs["season"], kwargs["start"], kwargs["end"], kwargs["game_ids"]),
                         (2027, "2026-11-03", "2026-11-03", "f"))

    def test_only_scheduled_rows_older_than_three_days(self):
        self.game("edge", date(2026, 12, 4), self.ku, self.uk)      # 3 days ago: not yet
        self.game("old", date(2026, 12, 3), self.duke, self.d2)
        self.game("done", date(2026, 11, 3), self.duke, self.ku, status="final", home_score=1, away_score=0)
        self.game("later", date(2027, 1, 9), self.duke, self.uk)
        self.close({"old": "cancelled"})
        self.assertEqual(self.asked, ["old"])
        self.assertEqual(self.statuses()["edge"], "scheduled")

    def test_dry_run(self):
        self.game("c", date(2026, 11, 14), self.ku, self.uk)
        self.game("f", date(2026, 11, 3), self.ku, self.d2)
        out, ingest = self.close({"c": "cancelled", "f": "final"}, dry_run=True)
        self.assertIn("[dry run]", out)
        self.assertEqual(self.statuses(), {"c": "scheduled", "f": "scheduled"})
        ingest.assert_not_called()


class GameStateTests(TestCase):
    def test_reads_the_game_page_status(self):
        client = NCAAAPIClient()
        with mock.patch.object(client, "_make_request",
                               return_value={"contests": [{"statusCodeDisplay": "Cancelled"}]}) as get:
            self.assertEqual(client.get_game_state("6655725"), "cancelled")
        get.assert_called_once_with("/game/6655725")
        with mock.patch.object(client, "_make_request", return_value={}):
            self.assertIsNone(client.get_game_state("1"))
        with mock.patch.object(client, "_make_request", side_effect=NCAAAPIError("HTTP 404")):
            self.assertIsNone(client.get_game_state("1"))


class NightlyTests(TestCase):
    def run_nightly(self, today, **kw):
        Season.objects.get_or_create(year=2027, defaults={"display_name": "2026-27"})
        with mock.patch("ncaa.management.commands._pipeline_base.call_command") as cc, \
             mock.patch("ncaa.management.commands.update_ncaa_teams.connection"), \
             mock.patch("ncaa.management.commands.update_ncaa_teams.datetime") as clock:
            clock.now.return_value = datetime.combine(today, datetime.min.time())
            call_command("update_ncaa_teams", season=2027, stdout=StringIO(), stderr=StringIO(), **kw)
        return [c.args[0] for c in cc.call_args_list]

    def test_weekly_refresh_runs_on_its_weekday_only(self):
        monday = date(2026, 12, 14)
        self.assertEqual(monday.weekday(), SCHEDULE_REFRESH_WEEKDAY)
        names = self.run_nightly(monday, days=3)
        self.assertLess(names.index("ingest_gamelogs"), names.index("close_stale_games"))
        self.assertLess(names.index("close_stale_games"), names.index("refresh_ncaa_schedule"))
        names = self.run_nightly(monday + timedelta(days=1), days=3)
        self.assertIn("close_stale_games", names)
        self.assertNotIn("refresh_ncaa_schedule", names)

    def test_manual_full_run_leaves_the_schedule_alone(self):
        names = self.run_nightly(date(2026, 12, 14))
        self.assertNotIn("close_stale_games", names)
        self.assertNotIn("refresh_ncaa_schedule", names)
