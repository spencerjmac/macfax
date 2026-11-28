"""
NCAA MPR centering (ncaa/analytics/player_value/bpr/centering.py): every stored O/D field of a season has a zero
minutes-weighted D-I mean after center_season; non-D-I rows shift by the same season means; bpr and box_bpr are
re-summed; a second pass changes nothing; Evan Miya targets are demeaned per season.
"""
from io import StringIO

from django.core.management import call_command
from django.test import SimpleTestCase, TestCase

from ncaa.analytics.player_value.bpr.centering import FIELDS, center_season, demean_weighted, season_means
from ncaa.models import Player, PlayerSeasonStats, Season, Team, TeamSeasonMembership


class DemeanTests(SimpleTestCase):
    def test_weighted(self):
        out = demean_weighted([3.0, 1.0, -1.0], [1.0, 2.0, 1.0])
        self.assertAlmostEqual(sum(v * w for v, w in zip(out, [1.0, 2.0, 1.0])), 0.0)
        self.assertEqual(out, [2.0, 0.0, -2.0])

    def test_no_weight_unchanged(self):
        self.assertEqual(demean_weighted([1.0, 2.0], [0.0, 0.0]), [1.0, 2.0])


class CenterSeasonTests(TestCase):
    def setUp(self):
        self.s = Season.objects.create(year=2026, display_name="2025-26")
        self.d1, nd = Team.objects.create(slug="d1", name="D1"), Team.objects.create(slug="nd", name="ND")
        TeamSeasonMembership.objects.create(season=self.s, team=self.d1, is_d1=True)
        TeamSeasonMembership.objects.create(season=self.s, team=nd, is_d1=False)
        self.vals = [(30, 30, 3.0, 1.0), (10, 30, -1.0, 0.5), (20, 10, 1.0, -2.0)]
        for i, (mpg, gp, o, d) in enumerate(self.vals):
            PlayerSeasonStats.objects.create(
                player=Player.objects.create(espn_athlete_id=f"p{i}", display_name=f"p{i}"), season=self.s,
                team=self.d1, mpg=mpg, gp=gp, obpr=o, dbpr=d, bpr=o + d, box_obpr=o / 2, box_dbpr=d / 2,
                box_bpr=(o + d) / 2, baseline_obpr=o + 1, baseline_dbpr=d - 1, prior_mean_obpr=o, prior_mean_dbpr=d)
        self.other = PlayerSeasonStats.objects.create(
            player=Player.objects.create(espn_athlete_id="x", display_name="x"), season=self.s, team=nd,
            mpg=30, gp=1, obpr=9.0, dbpr=9.0, bpr=18.0)

    def test_every_field_zero_mean_and_sums(self):
        w = [m * g for m, g, _, _ in self.vals]
        shift = center_season(2026)
        self.assertAlmostEqual(shift["obpr"], sum(v[2] * x for v, x in zip(self.vals, w)) / sum(w), places=4)
        for f, m in season_means(2026).items():
            if m is not None:
                self.assertAlmostEqual(m, 0.0, places=3, msg=f)
        for r in PlayerSeasonStats.objects.filter(team=self.d1):
            self.assertAlmostEqual(r.bpr, r.obpr + r.dbpr, places=4)
            self.assertAlmostEqual(r.box_bpr, r.box_obpr + r.box_dbpr, places=4)
        self.other.refresh_from_db()
        self.assertAlmostEqual(self.other.obpr, 9.0 - shift["obpr"], places=3)

    def test_second_pass_changes_nothing(self):
        center_season(2026)
        before = {r.pk: tuple(getattr(r, f) for f in FIELDS) for r in PlayerSeasonStats.objects.all()}
        again = center_season(2026)
        self.assertTrue(all(abs(v) < 1e-3 for v in again.values()), again)
        after = {r.pk: tuple(getattr(r, f) for f in FIELDS) for r in PlayerSeasonStats.objects.all()}
        for pk in before:
            for a, b in zip(before[pk], after[pk]):
                if a is not None:
                    self.assertAlmostEqual(a, b, places=3)

    def test_command(self):
        out = StringIO()
        call_command("center_ncaa_mpr", "--all", stdout=out)
        self.assertIn("2026: subtracted obpr=", out.getvalue())
        self.assertIn("max |mean| 0.000", out.getvalue())
