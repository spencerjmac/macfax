"""
Game values exist only for games where both teams were D1 that season.

compute_game_value clears a value left on any other row (a non-D1 team's own row, or a D1 team's row
against a non-D1 opponent: Howard's 2020-21 loss to Queens), and the data fix does the same for every
season at once, with a backup and a restore.
"""
import csv
import importlib.util
import os
import sys
import tempfile
from datetime import date
from io import StringIO
from pathlib import Path
from unittest import mock

from django.core.management import call_command
from django.test import TestCase

from ncaa.models import (
    Game, NationalAverages, Season, Team, TeamGameStats, TeamSeasonMembership, TeamSeasonRatings,
)

SCRIPT = Path(__file__).resolve().parents[2] / "data_fixes" / "2026-12-05_clear_non_d1_game_values.py"
spec = importlib.util.spec_from_file_location("clear_non_d1_gv_fix", SCRIPT)
fix = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fix)


class Fixture(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.season = Season.objects.create(year=2021, display_name="2020-21")
        cls.t = {}
        for slug, d1, em in (("a", True, 10.0), ("b", True, 0.0), ("n", False, -5.0)):
            team = Team.objects.create(slug=slug, name=slug.upper(), is_d1=(slug != "b"))   # today's flag differs
            TeamSeasonMembership.objects.create(season=cls.season, team=team, is_d1=d1,
                                                is_reclassifying=False if d1 else None,
                                                source=TeamSeasonMembership.SOURCE_MANUAL)
            TeamSeasonRatings.all_objects.create(team=team, season=cls.season, is_pre_tournament=False,
                                                 adj_o=100 + em, adj_d=100.0, adj_em=em, adj_tempo=70.0,
                                                 rank_adj_em=len(cls.t) + 1, games_played=2)
            cls.t[slug] = team
        NationalAverages.objects.create(season=cls.season, avg_ortg=102.0, avg_pace=68.0, avg_efg=50.0, avg_tov=18.0,
                                        avg_orb=29.0, avg_ftr=33.0, total_possessions=1000.0, total_games=10,
                                        hca_points=3.0, prediction_sigma=11.0)
        cls.ab = cls._game("ab", "a", "b", date(2021, 1, 2))
        cls.an = cls._game("an", "a", "n", date(2021, 1, 3))
        cls.nb = cls._game("nb", "n", "b", date(2021, 1, 4))

    @classmethod
    def _game(cls, sid, home, away, day):
        g = Game.objects.create(season_year=2021, game_date=day, home_team=cls.t[home], away_team=cls.t[away],
                                status="final", home_score=80, away_score=70, source="espn", source_game_id=sid)
        TeamGameStats.objects.create(game=g, team=cls.t[home], opponent=cls.t[away], home_away="H", pts=80,
                                     game_value=0.4)
        TeamGameStats.objects.create(game=g, team=cls.t[away], opponent=cls.t[home], home_away="A", pts=70,
                                     game_value=-0.4)
        return g

    def values(self):
        return {(s.game.source_game_id, s.team.slug): s.game_value
                for s in TeamGameStats.objects.select_related("game", "team")}


class ComputeGameValueClearsTests(Fixture):
    def test_non_d1_rows_are_cleared_and_d1_rows_recomputed(self):
        out = StringIO()
        with mock.patch("ncaa.models.PipelineConfig.get_config") as cfg:
            cfg.return_value = mock.Mock(wab_bubble_rank=2, fallback_avg_ortg=100.0, fallback_hca=3.0,
                                         fallback_sigma=11.0, eff_weights=mock.Mock(return_value=None))
            call_command("compute_game_value", season=2021, stdout=out, stderr=StringIO())
        v = self.values()
        for key in (("an", "a"), ("an", "n"), ("nb", "n"), ("nb", "b")):
            self.assertIsNone(v[key], key)
        self.assertIsNotNone(v[("ab", "a")])
        self.assertNotEqual(v[("ab", "a")], 0.4)       # recomputed, not the stale 0.4
        self.assertIn("Cleared 4 game values on games that were not D1 vs D1", out.getvalue())


class DataFixTests(Fixture):
    def run_fix(self, *argv):
        out = StringIO()
        with mock.patch.object(sys, "argv", ["x", *argv]), mock.patch("sys.stdout", out):
            fix.main()
        return out.getvalue()

    def test_rehearsal_changes_nothing(self):
        before = self.values()
        out = self.run_fix()
        self.assertIn("was not D1 vs D1 that season: 4", out)
        self.assertIn("REHEARSAL", out)
        self.assertEqual(self.values(), before)

    def test_apply_needs_backup_and_exact_expect(self):
        with self.assertRaises(SystemExit):
            self.run_fix("--apply")
        with tempfile.TemporaryDirectory() as d, self.assertRaises(AssertionError):
            self.run_fix("--apply", "--backup", os.path.join(d, "bk"), "--expect", "rows=3")
        self.assertNotIn(None, self.values().values())

    def test_apply_backup_restore(self):
        before = self.values()
        with tempfile.TemporaryDirectory() as d:
            backup = os.path.join(d, "bk")
            out = self.run_fix("--apply", "--backup", backup, "--expect", "rows=4")
            self.assertIn("APPLIED", out)
            v = self.values()
            self.assertEqual({k for k, x in v.items() if x is None},
                             {("an", "a"), ("an", "n"), ("nb", "n"), ("nb", "b")})
            self.assertEqual(v[("ab", "a")], 0.4)
            self.assertEqual(sorted(os.listdir(backup)), ["rows.csv", "touched.csv"])
            with open(os.path.join(backup, "touched.csv"), newline="") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 4)
            self.assertEqual({r["category"] for r in rows}, {"non-D1 team's own row", "D1 team vs non-D1 opponent"})
            out = self.run_fix("--restore", backup, "--apply")
            self.assertIn("values restored 4", out)
            self.assertEqual(self.values(), before)
