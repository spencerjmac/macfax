"""
Canceled and postponed games (task 0.10b).

ESPN gives them state "post", like a final game, so the scoreboard path stored them 'final' 0-0.
- espn_game_status reads status.type.name first; both ESPN paths use it.
- Ingest stores no box for a canceled / postponed game and does not delete rows already there.
- played_games_q drops canceled / postponed and still drops final 0-0.
- compute_hca and train_four_factor_regression use played games only.
- compute_game_value clears a value on a game without a result.
- data_fixes/2026-12-04_canceled_games.py: rehearsal, apply with backup, restore.
"""
import csv
import importlib.util
import math
import os
import sys
import tempfile
from datetime import date
from io import StringIO
from pathlib import Path
from unittest import mock

from django.core.management import call_command
from django.test import SimpleTestCase, TestCase

from ncaa.management.commands.ingest_gamelogs import Command as Ingest
from ncaa.models import Game, NationalAverages, Season, Team, TeamGameStats, TeamSeasonRatings
from ncaa.utils.ncaa_api import ESPNAPIClient, espn_game_status
from ncaa.utils.played_games import played_games_q
from ncaa.utils.team_mapping import TeamMapper


def status(name, state="post"):
    return {"type": {"name": name, "state": state}}


def espn_event(st, eid="401"):
    return {"id": eid, "date": "2021-01-05T00:00Z", "competitions": [{
        "status": st, "competitors": [
            {"homeAway": "home", "score": "0", "team": {"id": "1", "shortDisplayName": "A"}},
            {"homeAway": "away", "score": "0", "team": {"id": "2", "shortDisplayName": "B"}}]}]}


class StatusMapperTests(SimpleTestCase):
    CASES = [("STATUS_CANCELED", "post", "canceled"), ("STATUS_CANCELLED", "post", "canceled"),
             ("STATUS_SUSPENDED", "post", "canceled"), ("STATUS_POSTPONED", "post", "postponed"),
             ("STATUS_POSTPONED", "pre", "postponed"), ("STATUS_FINAL", "post", "final"),
             ("STATUS_IN_PROGRESS", "in", "in_progress"), ("STATUS_SCHEDULED", "pre", "scheduled")]

    def test_name_first_then_state(self):
        for name, state, want in self.CASES:
            self.assertEqual(espn_game_status(status(name, state)), want, (name, state))
        self.assertEqual(espn_game_status(None), "scheduled")
        self.assertEqual(espn_game_status({}), "scheduled")

    def test_both_espn_paths_use_it(self):
        client = ESPNAPIClient()
        for name, state, want in self.CASES:
            self.assertEqual(client._normalize_game(espn_event(status(name, state)))["status"], want, name)
            event = espn_event(status(name, state))
            summary = {"header": {"id": "401", "competitions": [dict(event["competitions"][0], date=event["date"])]}}
            self.assertEqual(client.event_from_summary(summary)["status"], want, name)


class IngestCanceledTests(TestCase):
    def setUp(self):
        self.season = Season.objects.create(year=2027, display_name="2026-27")
        self.a = Team.objects.create(slug="brown", name="Brown", is_d1=True)
        self.b = Team.objects.create(slug="yale", name="Yale", is_d1=True)

    def process(self, state):
        data = {"id": "g1", "date": date.today().strftime("%m/%d/%Y"), "status": state, "neutral_site": False,
                "home": {"id": "g1_home", "name": "Brown", "score": "0"},
                "away": {"id": "g1_away", "name": "Yale", "score": "0"}}
        client = mock.Mock()
        client.get_game_details.return_value = {"home": {}, "away": {}}
        Ingest(stdout=StringIO())._process_game(data, self.season, client, TeamMapper(source="ncaa"),
                                                refresh=True, dry_run=False)
        return client

    def test_canceled_is_stored_without_a_box_fetch_and_keeps_existing_rows(self):
        g = Game.objects.create(season_year=2027, game_date=date.today(), home_team=self.a, away_team=self.b,
                                status="final", home_score=0, away_score=0, source="ncaa", source_game_id="g1")
        TeamGameStats.objects.create(game=g, team=self.a, opponent=self.b, home_away="H", pts=0)
        for state in ("canceled", "postponed"):
            client = self.process(state)
            g.refresh_from_db()
            self.assertEqual(g.status, state)
            client.get_game_details.assert_not_called()
            self.assertEqual(TeamGameStats.objects.filter(game=g).count(), 1)

    def test_nested_status_dict_goes_through_the_mapper(self):
        g = Ingest()._upsert_game("g2", {"date": "2027-01-05", "status": status("STATUS_POSTPONED"),
                                         "home": {"score": "0"}, "away": {"score": "0"}},
                                  self.season, self.a, self.b, source="espn")
        self.assertEqual(g.status, "postponed")


class SeasonFixture(TestCase):
    """Two D1 teams; one played game, plus canceled, postponed and old-style final 0-0 games with
    empty box rows and a stale game value."""

    @classmethod
    def setUpTestData(cls):
        cls.season = Season.objects.create(year=2021, display_name="2020-21")
        cls.a = Team.objects.create(slug="a", name="A", is_d1=True)
        cls.b = Team.objects.create(slug="b", name="B", is_d1=True)
        for rank, (team, em) in enumerate([(cls.a, 10.0), (cls.b, 0.0)], start=1):
            TeamSeasonRatings.all_objects.create(team=team, season=cls.season, is_pre_tournament=False,
                                                 adj_o=100 + em, adj_d=100.0, adj_em=em, adj_tempo=70.0,
                                                 rank_adj_em=rank, games_played=1)
        NationalAverages.objects.create(season=cls.season, avg_ortg=102.0, avg_pace=68.0, avg_efg=50.0, avg_tov=18.0,
                                        avg_orb=29.0, avg_ftr=33.0, total_possessions=1000.0, total_games=10,
                                        hca_points=3.0, prediction_sigma=11.0)
        cls.played = cls._game("played", date(2021, 1, 2), "final", 80, 70, value=0.4)
        cls.canceled = cls._game("canceled", date(2021, 1, 3), "canceled", 0, 0, value=-0.5)
        cls.postponed = cls._game("postponed", date(2021, 1, 4), "postponed", 0, 0, value=-0.5)
        cls.zero = cls._game("zero", date(2021, 1, 5), "final", 0, 0, value=-0.6)

    @classmethod
    def _game(cls, sid, day, st, hs, as_, value=None, raw=None):
        g = Game.objects.create(season_year=2021, game_date=day, home_team=cls.a, away_team=cls.b, status=st,
                                home_score=hs, away_score=as_, source="espn", source_game_id=sid, raw_json=raw)
        box = dict(fgm=28, fga=60, fg3m=6, fg3a=20, ftm=12, fta=16, oreb=10, dreb=24, reb=34, tov=12) if hs else {}
        TeamGameStats.objects.create(game=g, team=cls.a, opponent=cls.b, home_away="H", pts=hs,
                                     game_value=value, **box)
        TeamGameStats.objects.create(game=g, team=cls.b, opponent=cls.a, home_away="A", pts=as_,
                                     game_value=None if value is None else -value, **box)
        return g


class PlayedGamesAndRatingsTests(SeasonFixture):
    def test_played_games_q(self):
        self.assertEqual(list(Game.objects.filter(played_games_q()).values_list("source_game_id", flat=True)),
                         ["played"])
        self.assertEqual(set(TeamGameStats.objects.filter(played_games_q("game__"))
                             .values_list("game__source_game_id", flat=True)), {"played"})

    def test_hca_uses_played_games_only(self):
        call_command("compute_hca", season=2021, stdout=StringIO())
        nat = NationalAverages.objects.get(season=self.season)
        # the one played home game: margin 10, neutral expectation (10 - 0) * 70 / 100 = 7
        self.assertTrue(math.isclose(nat.hca_points, 10 - 7.0, abs_tol=1e-9), nat.hca_points)

    def test_four_factor_regression_reads_played_games_only(self):
        out = StringIO()
        call_command("train_four_factor_regression", season=2021, stdout=out)
        self.assertIn("Found 2 game records", out.getvalue())

    def test_game_value_is_cleared_without_a_result(self):
        out = StringIO()
        with mock.patch("ncaa.models.PipelineConfig.get_config") as cfg:
            cfg.return_value = mock.Mock(wab_bubble_rank=2, fallback_avg_ortg=100.0, fallback_hca=3.0,
                                         fallback_sigma=11.0, eff_weights=mock.Mock(return_value=None))
            call_command("compute_game_value", season=2021, stdout=out, stderr=StringIO())
        for game in (self.canceled, self.postponed, self.zero):
            self.assertEqual(list(TeamGameStats.objects.filter(game=game).values_list("game_value", flat=True)),
                             [None, None], game.source_game_id)
        self.assertNotIn(None, TeamGameStats.objects.filter(game=self.played).values_list("game_value", flat=True))
        self.assertIn("Cleared 6 game values", out.getvalue())


SCRIPT = Path(__file__).resolve().parents[2] / "data_fixes" / "2026-12-04_canceled_games.py"
spec = importlib.util.spec_from_file_location("canceled_games_fix", SCRIPT)
fix = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fix)


def raw(name):
    return {"_raw": {"competitions": [{"status": {"type": {"name": name, "state": "post"}}}]}}


class DataFixTests(SeasonFixture):
    @classmethod
    def setUpTestData(cls):
        Season.objects.create(year=2012, display_name="2011-12")
        super().setUpTestData()
        Game.objects.all().delete()
        cls.c = cls._game("c", date(2021, 2, 1), "final", 0, 0, value=-0.5, raw=raw("STATUS_CANCELED"))
        cls.s = cls._game("s", date(2021, 2, 2), "final", 0, 0, value=-0.5, raw=raw("STATUS_SUSPENDED"))
        cls.p = cls._game("p", date(2021, 2, 3), "final", 0, 0, value=-0.5, raw=raw("STATUS_POSTPONED"))
        cls.real = cls._game("real", date(2021, 2, 4), "final", 0, 0, value=-0.7, raw=raw("STATUS_FINAL"))
        cls.scored = cls._game("scored", date(2021, 2, 5), "final", 60, 50, value=0.3, raw=raw("STATUS_CANCELED"))

    def run_fix(self, *argv):
        out = StringIO()
        with mock.patch.object(sys, "argv", ["x", *argv]), mock.patch("sys.stdout", out):
            fix.main()
        return out.getvalue()

    def state(self):
        return (list(Game.objects.order_by("source_game_id").values_list("source_game_id", "status")),
                list(TeamGameStats.objects.order_by("id").values_list("id", "game_value")))

    def test_rehearsal_changes_nothing(self):
        before = self.state()
        out = self.run_fix()
        self.assertIn("canceled 1, postponed 1, suspended 1; game values to clear 8", out)
        self.assertIn("REHEARSAL", out)
        self.assertEqual(self.state(), before)

    def test_apply_backup_restore(self):
        before = self.state()
        expect = "canceled=1,postponed=1,suspended=1,games=4,game_values=8"
        with tempfile.TemporaryDirectory() as d:
            backup = os.path.join(d, "bk")
            out = self.run_fix("--apply", "--backup", backup, "--expect", expect)
            self.assertIn("APPLIED", out)
            got = dict(Game.objects.values_list("source_game_id", "status"))
            self.assertEqual(got, {"c": "canceled", "s": "canceled", "p": "postponed", "real": "final",
                                   "scored": "final"})
            self.assertFalse(TeamGameStats.objects.filter(game__home_score=0, game_value__isnull=False).exists())
            self.assertEqual(TeamGameStats.objects.filter(game=self.scored, game_value__isnull=False).count(), 2)
            self.assertEqual(sorted(os.listdir(backup)), ["core_game.csv", "core_teamgamestats.csv", "touched.csv"])
            with open(os.path.join(backup, "touched.csv"), newline="") as f:
                self.assertEqual(len(list(csv.DictReader(f))), 3 + 8)
            with open(os.path.join(backup, "core_teamgamestats.csv"), newline="") as f:
                self.assertEqual(sum(1 for _ in csv.reader(f)) - 1, 10)
            with self.assertRaises(SystemExit):     # backup directory not empty
                self.run_fix("--apply", "--backup", backup, "--expect", "games=1")
            self.run_fix("--restore", backup, "--apply")
        self.assertEqual(self.state(), before)

    def test_guards(self):
        before = self.state()
        with self.assertRaises(SystemExit):
            self.run_fix("--apply", "--expect", "games=4")            # no --backup
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(SystemExit):
                self.run_fix("--apply", "--backup", d)                # no --expect
            with self.assertRaises(AssertionError):
                self.run_fix("--apply", "--backup", d, "--expect", "canceled=939")
            self.assertEqual(os.listdir(d), [])
        self.assertEqual(self.state(), before)
