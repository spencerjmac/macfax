"""forecast_log_report on a small fixture with hand-computed numbers."""

import csv
import json
import math
import tempfile
from datetime import date, datetime
from io import StringIO
from pathlib import Path
from unittest import mock

from django.core.management import call_command
from django.db import InternalError, connection
from django.test import TestCase

from ncaa.models import Game, NationalAverages, Season, Team, TeamExternalId, TeamSeasonRatings
from ncaa.utils.game_time import ET
from validation import report
from validation.models import PredictionSnapshot

HCA, SIGMA = 3.0, 11.0


def et(month, day, hour, year=2026):
    return datetime(year, month, day, hour, tzinfo=ET)


class Fixture(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.prev = Season.objects.create(year=2026, display_name="2025-26")
        cls.season = Season.objects.create(year=2027, display_name="2026-27", selection_sunday_date=date(2027, 3, 14))
        cls.a, cls.b, cls.c, cls.d = (Team.objects.create(name=n, slug=n.lower(), is_d1=True) for n in "ABCD")
        NationalAverages.objects.create(season=cls.prev, avg_ortg=100, avg_pace=70, avg_efg=50, avg_tov=17,
                                        avg_orb=30, avg_ftr=33, total_possessions=1, total_games=1)
        for team, o, d in ((cls.a, 110, 100), (cls.b, 100, 100), (cls.c, 105, 95), (cls.d, 95, 105)):
            TeamSeasonRatings.all_objects.create(team=team, season=cls.prev, is_pre_tournament=False,
                                                 adj_o=o, adj_d=d, adj_em=o - d, adj_tempo=70)

        # graded: two in November (one neutral, one without a tip time), one in December
        cls.g1 = cls.game("g1", date(2026, 11, 3), cls.a, cls.b, 80, 70, tip=et(11, 3, 19))
        cls.g2 = cls.game("g2", date(2026, 11, 4), cls.c, cls.d, 60, 65, neutral_site=True)
        cls.g3 = cls.game("g3", date(2026, 12, 1), cls.b, cls.a, 75, 72, tip=et(12, 1, 19))
        cls.snap(cls.g1, et(11, 3, 6), 6.0, 0.70, 150)
        cls.snap(cls.g2, et(11, 4, 6), 4.0, 0.65, 130)
        cls.snap(cls.g3, et(12, 1, 6), -2.0, 0.40, 140)
        # excluded: canceled, not final, stored 0-0, locked after tip-off, locked after 10:00 with no tip time
        cls.snap(cls.game("x1", date(2026, 11, 5), cls.a, cls.c, None, None, status="canceled"),
                 et(11, 5, 6), 1, 0.5, 140)
        cls.snap(cls.game("x2", date(2026, 12, 2), cls.a, cls.d, None, None, status="scheduled"),
                 et(12, 2, 6), 1, 0.5, 140)
        cls.snap(cls.game("x3", date(2026, 11, 6), cls.a, cls.c, 0, 0), et(11, 6, 6), 1, 0.5, 140)
        cls.late = cls.game("x4", date(2026, 11, 10), cls.a, cls.c, 90, 80, tip=et(11, 10, 12))
        cls.snap(cls.late, et(11, 10, 13), 1, 0.5, 140)
        cls.no_tip = cls.game("x5", date(2026, 11, 30), cls.b, cls.d, 50, 40)
        cls.snap(cls.no_tip, et(11, 30, 10), 1, 0.5, 140)

    @classmethod
    def game(cls, gid, day, home, away, hs, as_, status="final", tip=None, **kw):
        return Game.objects.create(season_year=2027, game_date=day, home_team=home, away_team=away, status=status,
                                   home_score=hs, away_score=as_, start_time_utc=tip, source="ncaa",
                                   source_game_id=gid, **kw)

    @classmethod
    def snap(cls, game, locked, margin, p_home, total, version="1.0"):
        return PredictionSnapshot.objects.create(
            game=game, season_year=2027, model_version=version, locked_at=locked, is_locked=True,
            home_team=game.home_team, away_team=game.away_team, projected_home_score=(total + margin) / 2,
            projected_away_score=(total - margin) / 2, projected_home_margin=margin, projected_total=total,
            home_win_probability=p_home, away_win_probability=1 - p_home, hca_points=HCA, sigma_used=SIGMA)

    def setUp(self):
        # the committed 2027 file must not leak into the fixture; tests that want a file call freeze()
        patcher = mock.patch.dict(report.FROZEN_PRESEASON, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def freeze(self, computed, extra=()):
        """A frozen file with rows for A and B under ESPN ids 9001 and 9002."""
        for team, espn in ((self.a, "9001"), (self.b, "9002")):
            TeamExternalId.objects.create(team=team, source="espn", external_id=espn, external_name=team.name)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "frozen.csv"
        with path.open("w", newline="") as handle:
            w = csv.writer(handle)
            w.writerow(["espn_team_id", "team_name", "projected_adj_o", "projected_adj_d", "computed_date"])
            for espn, o, d in (("9001", 112, 100), ("9002", 100, 100), *extra):
                w.writerow([espn, "x", o, d, computed])
        report.FROZEN_PRESEASON[2027] = path


class SelectionTests(Fixture):
    def test_counts_every_exclusion(self):
        rows, counts, notes = report.load(2027)
        self.assertEqual([r["game_id"] for r in rows], [self.g1.pk, self.g2.pk, self.g3.pk])
        self.assertEqual(
            (counts["locked_in_window"], counts["graded"], counts["graded_neutral"], counts["excluded_not_played"],
             counts["excluded_not_final"], counts["excluded_locked_after_start"]), (8, 3, 1, 2, 1, 2))
        self.assertEqual(notes["locked_after_start_game_ids"], [self.late.pk, self.no_tip.pk])

    def test_window_is_by_game_date(self):
        rows, counts, _ = report.load(2027, date(2026, 12, 1), date(2026, 12, 1))
        self.assertEqual([r["game_id"] for r in rows], [self.g3.pk])
        self.assertEqual(counts["locked_in_window"], 1)


class MetricTests(Fixture):
    def block(self):
        return report.build(2027)["versions"]["1.0"]["windows"]["all"]

    def test_model_metrics(self):
        m = self.block()["model"]
        self.assertAlmostEqual(m["mae"], 6.0)                     # errors -4, +9, -5
        self.assertAlmostEqual(m["bias"], 0.0)
        self.assertAlmostEqual(m["rmse"], math.sqrt(122 / 3))
        self.assertAlmostEqual(m["su"], 1 / 3)
        self.assertAlmostEqual(m["brier"], (0.09 + 0.4225 + 0.36) / 3)
        self.assertAlmostEqual(m["logloss"], -(math.log(0.7) + math.log(0.35) + math.log(0.4)) / 3)

    def test_home_court_baseline_and_paired_se(self):
        hc = self.block()["baselines"]["home_court"]
        self.assertAlmostEqual(hc["baseline"]["mae"], 4.0)        # margins 3, 0 (neutral), 3
        self.assertAlmostEqual(hc["baseline"]["su"], 2.5 / 3)     # a 0 margin counts half
        diff, se = hc["diff"]["mae"]                              # per game -3, +4, +5
        self.assertAlmostEqual(diff, 2.0)
        self.assertAlmostEqual(se, math.sqrt(19 / 3))

    def test_last_season_uses_production_formula(self):
        rows, _, _ = report.load(2027)
        margins = [r["preds"]["last_season"][0] for r in rows]
        for got, want in zip(margins, (10.0, 14.0, -4.0)):
            self.assertAlmostEqual(got, want)
        p = rows[0]["preds"]["last_season"][1]
        self.assertAlmostEqual(p, 0.5 * (1 + math.erf(10 / SIGMA / math.sqrt(2))))

    def test_rmse_difference_has_a_jackknife_se(self):
        diff, se = report.rmse_diff_se([1.0, 2.0, 3.0], [1.0, 2.0, 3.0])
        self.assertEqual((diff, se), (0.0, 0.0))
        diff, se = report.rmse_diff_se([2.0, 2.0, 2.0], [1.0, 1.0, 1.0])
        self.assertAlmostEqual(diff, 1.0)
        self.assertAlmostEqual(se, 0.0)

    def test_totals_against_the_average_to_date(self):
        t = self.block()["totals"]
        self.assertEqual((t["model"]["n"], t["constant"]["n"]), (3, 2))   # nothing is dated before g1
        self.assertAlmostEqual(t["model"]["mae"], 4.0)                    # 0, +5, -7
        # constant: 150 for g2; mean(150, 125, 170, 90) for g3, from games dated before 1 December
        self.assertAlmostEqual(t["constant"]["mae"], (25 + abs((150 + 125 + 170 + 90) / 4 - 147)) / 2)

    def test_calibration_bins(self):
        bins = self.block()["calibration"]
        self.assertEqual([b["n"] for b in bins], [0, 0, 0, 0, 1, 0, 1, 1, 0, 0])
        self.assertAlmostEqual(bins[7]["gap"], 1 - 0.70)

    def test_months_and_versions_are_separate(self):
        self.snap(self.g1, et(11, 3, 6), 8.0, 0.75, 150, version="1.1")
        versions = report.build(2027)["versions"]
        self.assertEqual(sorted(versions), ["1.0", "1.1"])
        self.assertEqual({k: v["n"] for k, v in versions["1.0"]["windows"].items()},
                         {"all": 3, "2026-11": 2, "2026-12": 1})
        self.assertEqual(versions["1.1"]["windows"]["all"]["model"]["n"], 1)


class PreseasonTests(Fixture):
    def test_unavailable_without_a_file(self):
        rows, counts, notes = report.load(2027)
        self.assertIn("unavailable", notes["preseason"])
        self.assertNotIn("preseason", rows[0]["preds"])
        self.assertEqual((counts["preseason_excluded_games"], notes["preseason_excluded_teams"]), (0, {}))

    def test_matches_by_espn_id_and_names_the_excluded(self):
        self.freeze("2026-07-08", extra=(("424242", 100, 100),))
        rows, counts, notes = report.load(2027)
        self.assertEqual(["preseason" in r["preds"] for r in rows], [True, False, True])
        self.assertAlmostEqual(rows[0]["preds"]["preseason"][0], 12 * 0.7 + HCA)
        self.assertEqual(counts["preseason_excluded_games"], 1)
        self.assertEqual(notes["preseason_excluded_teams"], {"C": 1, "D": 1})
        self.assertIn("424242", notes["preseason"])
        self.assertEqual(report.build(2027)["versions"]["1.0"]["windows"]["all"]["baselines"]["preseason"]
                         ["baseline"]["n"], 2)
        out = StringIO()
        call_command("forecast_log_report", season=2027, stdout=out)
        self.assertIn("teams with no row (games excluded): C (1), D (1)", out.getvalue())

    def test_a_file_dated_in_season_is_unavailable(self):
        self.freeze("2026-11-26")
        rows, _, notes = report.load(2027)
        self.assertIn("unavailable", notes["preseason"])
        self.assertNotIn("preseason", rows[0]["preds"])


class FrozenFileTests(TestCase):
    def test_the_committed_2027_file(self):
        with report.FROZEN_PRESEASON[2027].open(newline="") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(list(rows[0]), ["espn_team_id", "team_name", "projected_adj_o", "projected_adj_d",
                                         "computed_date"])
        self.assertEqual(len(rows), 361)
        ids = [r["espn_team_id"] for r in rows]
        self.assertEqual(len(set(ids)), 361)
        self.assertTrue(all(i.isdigit() for i in ids))
        self.assertEqual({r["computed_date"] for r in rows}, {"2026-07-08"})


class CommandTests(Fixture):
    def test_prints_and_writes_json(self):
        out = StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "n2.json"
            call_command("forecast_log_report", season=2027, json=str(path), stdout=out)
            saved = json.loads(path.read_text())
        text = out.getvalue()
        for part in ("model_version 1.0", "Whole window: 3 games", "vs home_court", "vs last_season",
                     "Baseline preseason: unavailable", "Calibration", "Totals"):
            self.assertIn(part, text)
        self.assertEqual(saved["versions"]["1.0"]["windows"]["all"]["n"], 3)

    def test_empty_window(self):
        out = StringIO()
        call_command("forecast_log_report", "--season", "2027", "--from", "2027-02-01", stdout=out)
        self.assertIn("No graded games", out.getvalue())

    def test_runs_read_only(self):
        def writes(*args, **kwargs):
            Team.objects.create(name="Z", slug="z")

        with mock.patch("validation.management.commands.forecast_log_report.build", side_effect=writes):
            with self.assertRaisesMessage(InternalError, "read-only transaction"):
                call_command("forecast_log_report", season=2027, stdout=StringIO())
        with connection.cursor() as cursor:      # the setting ends with the command's transaction
            cursor.execute("SHOW transaction_read_only")
            self.assertEqual(cursor.fetchone()[0], "off")
