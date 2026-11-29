"""data_fixes/2026-11-29_clear_stale_net_2027.py: rehearsal, apply with backup, restore."""
import csv
import importlib.util
import os
import sys
import tempfile
from io import StringIO
from pathlib import Path
from unittest import mock

from django.test import TestCase

from ncaa.models import Season, Team, TeamSeasonRatings

SCRIPT = Path(__file__).resolve().parents[2] / "data_fixes" / "2026-11-29_clear_stale_net_2027.py"
spec = importlib.util.spec_from_file_location("clear_net_2027", SCRIPT)
fix = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fix)


def run(*argv):
    out = StringIO()
    with mock.patch.object(sys, "argv", ["x", "--skip-payload-check", *argv]), mock.patch("sys.stdout", out):
        fix.main()
    return out.getvalue()


def nets(year):
    return sorted(TeamSeasonRatings.all_objects.filter(season__year=year)
                  .values_list("team__name", "is_pre_tournament", "net_rank"))


class ClearNet2027Tests(TestCase):
    @classmethod
    def setUpTestData(cls):
        s26 = Season.objects.create(year=2026, display_name="2025-26")
        s27 = Season.objects.create(year=2027, display_name="2026-27", is_current=True)
        for i, name in enumerate(["Michigan", "Duke", "USC"], start=1):
            t = Team.objects.create(slug=name.lower(), name=name, is_d1=True)
            TeamSeasonRatings.all_objects.create(team=t, season=s26, net_rank=i)
            TeamSeasonRatings.all_objects.create(team=t, season=s27, net_rank=i, rank_adj_em=10 + i)
        TeamSeasonRatings.all_objects.create(team=t, season=s27, is_pre_tournament=True, net_rank=3)
        no_net = Team.objects.create(slug="x", name="X", is_d1=False)
        TeamSeasonRatings.all_objects.create(team=no_net, season=s27)

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.backup = os.path.join(self.dir.name, "net.csv")

    def tearDown(self):
        self.dir.cleanup()

    def test_rehearsal_rolls_back(self):
        before = nets(2027)
        out = run("--expect", "4")
        self.assertIn("2027 rows with net_rank: 4 (pre-tournament 1)", out)
        self.assertIn("REHEARSAL", out)
        self.assertEqual(nets(2027), before)

    def test_apply_needs_backup(self):
        with self.assertRaises(SystemExit):
            run("--apply")

    def test_apply_backs_up_clears_2027_only_and_restores(self):
        before27, before26 = nets(2027), nets(2026)
        out = run("--apply", "--backup", self.backup, "--expect", "4")
        self.assertIn("APPLIED", out)
        self.assertTrue(all(n is None for _, _, n in nets(2027)))
        self.assertEqual(nets(2026), before26)
        with open(self.backup, newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(sorted(int(r["net_rank"]) for r in rows), [1, 2, 3, 3])
        # backup file must not be overwritten
        with self.assertRaises(SystemExit):
            run("--apply", "--backup", self.backup)
        out = run("--restore", self.backup, "--apply")
        self.assertIn("rows restored: 4", out)
        self.assertEqual(nets(2027), before27)

    def test_expect_mismatch_changes_nothing(self):
        before = nets(2027)
        with self.assertRaises(AssertionError):
            run("--apply", "--backup", self.backup, "--expect", "365")
        self.assertEqual(nets(2027), before)
        self.assertFalse(os.path.exists(self.backup))

    def test_refuses_when_payload_in_season(self):
        resp = mock.Mock()
        resp.json.return_value = {"updated": "Through Games Dec. 01 2026"}
        resp.raise_for_status.return_value = None
        before = nets(2027)
        with mock.patch("requests.get", return_value=resp), mock.patch.object(sys, "argv", ["x"]), \
                mock.patch("sys.stdout", StringIO()), self.assertRaises(SystemExit) as cm:
            fix.main()
        self.assertIn("REFUSED", str(cm.exception))
        self.assertEqual(nets(2027), before)

    def test_stale_payload_passes_check(self):
        resp = mock.Mock()
        resp.json.return_value = {"updated": "Through Games Apr. 06 2026"}
        resp.raise_for_status.return_value = None
        out = StringIO()
        with mock.patch("requests.get", return_value=resp), mock.patch.object(sys, "argv", ["x"]), \
                mock.patch("sys.stdout", out):
            fix.main()
        self.assertIn("REHEARSAL", out.getvalue())
