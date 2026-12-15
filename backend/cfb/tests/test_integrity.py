"""
CFB-4: the integrity command passes a clean write and fails a broken one; the try-only cause is in play-based work
but not WP training; the cross-check prints final and play-count mismatches without touching the database.
"""

import io
import tempfile
from unittest import mock

from django.core.management import call_command
from django.test import TestCase, override_settings

from cfb import ingest_detail as D
from cfb.models import CFBGame, CFBGamePlayCheck, CFBPlay, play_based_games, wp_training_games
from cfb.tests.test_detail_ingest import WriterTests


class _Fixture(TestCase):
    setUp = WriterTests.setUp
    _plays = WriterTests._plays

    def write(self):
        drives, plays = self._plays()
        D.write_drives_and_plays(self.games, drives, plays)


class TrainingSetTests(_Fixture):
    def test_try_only_in_play_based_not_wp(self):
        self.write()
        check = CFBGamePlayCheck.objects.filter(game=self.game)
        for cause, play_based, wp in ((D.CAUSE_TRY_MISSING, True, False), (D.CAUSE_MISSING, False, False)):
            check.update(matches_final=False, flag_cause=cause)
            self.assertEqual(play_based_games([2025]).filter(pk=self.game.pk).exists(), play_based)
            self.assertEqual(wp_training_games([2025]).filter(pk=self.game.pk).exists(), wp)


@override_settings(CFB_CACHE_DIR=tempfile.mkdtemp())
class IntegrityCommandTests(_Fixture):
    def run_check(self):
        out = io.StringIO()
        try:
            call_command("check_cfb_integrity", "--run-logs", tempfile.mkdtemp(), stdout=out)
        except SystemExit as exc:
            return exc.code, out.getvalue()
        return 0, out.getvalue()

    def test_clean_then_broken(self):
        self.write()
        code, text = self.run_check()
        self.assertEqual(code, 0, text)
        self.assertIn("not cached", text)   # no CFBD request is made for an uncached season

        CFBGamePlayCheck.objects.update(derived_home=99)
        CFBPlay.objects.filter(espn_id=4010002).update(drive=None)
        code, text = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("[FAIL] stored_closure", text)

    def test_flagged_without_evidence_fails(self):
        self.write()
        CFBGame.objects.update(home_points=14)
        CFBGamePlayCheck.objects.update(matches_final=False, flag_cause=D.CAUSE_MISSING)
        code, text = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("flagged with no evidence", text)

    def test_play_drive_of_another_game_fails(self):
        self.write()
        other = CFBGame.objects.create(
            espn_id=402, season=2025, week=4, season_type="regular", start_date=self.game.start_date,
            home_team=self.home, away_team=self.away, home_level="fbs", away_level="fbs", is_neutral=False)
        drive = self.game.drives.first()
        drive.game = other
        drive.save()
        code, text = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("[FAIL] play_drive_game", text)


@override_settings(CFB_CACHE_DIR=tempfile.mkdtemp(), CFBD_API_KEY="test", CFB_DISK_FLOOR_GIB=0)
class CrossCheckTests(_Fixture):
    def test_prints_final_and_play_count_mismatches(self):
        self.write()
        games = [{"id": 401, "completed": True, "startDate": "2025-09-13T23:30:00.000Z", "week": 3,
                  "seasonType": "regular", "homeClassification": "fbs", "awayClassification": "fbs",
                  "homeTeam": "Home U", "awayTeam": "Away St", "homePoints": 7, "awayPoints": 3}]
        plays = [{"gameId": 401, "id": i} for i in ("4010001", "4010002", "-5")]
        summary = {"header": {"id": "401", "season": {"year": 2025}, "competitions": [{
            "status": {"type": {"completed": True}}, "neutralSite": False, "competitors": [
                {"homeAway": "home", "id": "10", "score": "7"}, {"homeAway": "away", "id": "20", "score": "6"}]}]},
            "drives": {"previous": [{"plays": [{"id": "4010001"}]}]}}
        out = io.StringIO()
        base = "cfb.providers."
        with mock.patch(base + "cfbd.CFBDClient.games", return_value=games), \
                mock.patch(base + "cfbd.CFBDClient.plays", return_value=plays), \
                mock.patch(base + "espn.ESPNClient.summary", return_value=summary), \
                self.assertRaises(SystemExit):
            call_command("cfb_cross_check", "--since", "2025-09-13", stdout=out)
        text = out.getvalue()
        self.assertIn("Final mismatches: 1", text)
        self.assertIn("CFBD 2 (+1 CFBD other-feed rows) | ESPN 1", text)
        self.assertEqual(CFBPlay.objects.count(), 2)
