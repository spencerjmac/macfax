"""The Saint Francis (PA) 2026-27 empty rating row delete (task 0.13): rehearsal, guards, backup, restore."""
import importlib.util
import os
import sys
import tempfile
from io import StringIO
from pathlib import Path
from unittest import mock

from django.test import TestCase

from ncaa.models import Season, Team, TeamSeasonMembership, TeamSeasonRatings

SCRIPT = Path(__file__).resolve().parents[2] / "data_fixes" / "2026-12-05_delete_saint_francis_2027_rating.py"
spec = importlib.util.spec_from_file_location("delete_sf_row_fix", SCRIPT)
fix = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fix)


class Fixture(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.s27 = Season.objects.create(year=2027, display_name="2026-27")
        cls.s26 = Season.objects.create(year=2026, display_name="2025-26")
        cls.team = Team.objects.create(id=fix.TEAM_ID, slug="saint-francis", name="Saint Francis", is_d1=True)
        TeamSeasonMembership.objects.create(season=cls.s27, team=cls.team, is_d1=False, source="manual")
        TeamSeasonMembership.objects.create(season=cls.s26, team=cls.team, is_d1=True, is_reclassifying=False,
                                            source="manual")
        cls.row = TeamSeasonRatings.all_objects.create(
            id=fix.ROW_ID, team=cls.team, season=cls.s27, is_pre_tournament=False, adj_o=0, adj_d=0, adj_em=0,
            adj_tempo=0, games_played=0, rank_adj_em=154, rank_adj_o=364, rank_adj_d=3, net_rank=353)
        cls.legit = TeamSeasonRatings.all_objects.create(
            team=cls.team, season=cls.s26, is_pre_tournament=False, adj_o=101.0, adj_d=104.0, adj_em=-3.0,
            adj_tempo=68.0, games_played=31, rank_adj_em=250)

    def run_fix(self, *argv):
        out = StringIO()
        with mock.patch.object(sys, "argv", ["x", *argv]), mock.patch("sys.stdout", out):
            fix.main()
        return out.getvalue()

    def ids(self):
        return sorted(TeamSeasonRatings.all_objects.values_list("id", flat=True))


class DeleteTests(Fixture):
    def test_rehearsal_changes_nothing(self):
        before = self.ids()
        out = self.run_fix()
        self.assertIn("REHEARSAL", out)
        self.assertIn("other rating rows of this team (kept): 1", out)
        self.assertEqual(self.ids(), before)

    def test_apply_needs_backup_and_expect(self):
        for argv in (["--apply"], ["--apply", "--backup", "/nonexistent/x"], ["--apply", "--expect", "rows=1"]):
            with self.assertRaises(SystemExit):
                self.run_fix(*argv)
        self.assertIn(fix.ROW_ID, self.ids())

    def test_guards_abort(self):
        TeamSeasonRatings.all_objects.filter(pk=fix.ROW_ID).update(games_played=3)
        with self.assertRaisesRegex(AssertionError, "games_played 3"):
            self.run_fix()
        TeamSeasonRatings.all_objects.filter(pk=fix.ROW_ID).update(games_played=0, adj_em=1.5)
        with self.assertRaisesRegex(AssertionError, "non-zero"):
            self.run_fix()
        TeamSeasonRatings.all_objects.filter(pk=fix.ROW_ID).update(adj_em=0)
        TeamSeasonMembership.objects.filter(season=self.s27).update(is_d1=True)
        with self.assertRaisesRegex(AssertionError, "is D1 in 2027"):
            self.run_fix()
        self.assertIn(fix.ROW_ID, self.ids())

    def test_apply_backup_restore(self):
        with tempfile.TemporaryDirectory() as d:
            backup = os.path.join(d, "bk")
            out = self.run_fix("--apply", "--backup", backup, "--expect", "rows=1")
            self.assertIn("APPLIED", out)
            self.assertEqual(self.ids(), [self.legit.id])
            self.assertEqual(sorted(os.listdir(backup)), ["row.csv", "row.json"])
            out = self.run_fix("--restore", backup, "--apply")
            self.assertIn("APPLIED", out)
            back = TeamSeasonRatings.all_objects.get(pk=fix.ROW_ID)
            for field in ("team_id", "season_id", "games_played", "rank_adj_em", "rank_adj_o", "rank_adj_d",
                          "net_rank", "adj_em", "is_pre_tournament"):
                self.assertEqual(getattr(back, field), getattr(self.row, field), field)
            # a second restore refuses: the row is there
            with self.assertRaisesRegex(AssertionError, "already exists"):
                self.run_fix("--restore", backup, "--apply")
