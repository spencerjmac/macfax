"""Centering experiment: every stored O/D field of a season ends with a zero minutes-weighted D-I mean."""
from django.test import TestCase

from ncaa.analytics.player_value.bpr.pipeline import CENTER_FIELD_PAIRS, _center_season_fields
from ncaa.models import Player, PlayerSeasonStats, Season, Team, TeamSeasonMembership


class CenteringTests(TestCase):
    def test_zero_minutes_weighted_d1_mean_and_sums(self):
        s = Season.objects.create(year=2026, display_name="2025-26")
        d1, nd = Team.objects.create(slug="d1", name="D1"), Team.objects.create(slug="nd", name="ND")
        TeamSeasonMembership.objects.create(season=s, team=d1, is_d1=True)
        TeamSeasonMembership.objects.create(season=s, team=nd, is_d1=False)
        vals = [(30, 30, 3.0, 1.0), (10, 30, -1.0, 0.5), (20, 10, 1.0, -2.0)]
        for i, (mpg, gp, o, d) in enumerate(vals):
            PlayerSeasonStats.objects.create(player=Player.objects.create(espn_athlete_id=f"p{i}", display_name=f"p{i}"),
                                             season=s, team=d1, mpg=mpg, gp=gp, obpr=o, dbpr=d, bpr=o + d,
                                             box_obpr=o / 2, box_dbpr=d / 2, baseline_obpr=o, baseline_dbpr=d)
        other = PlayerSeasonStats.objects.create(player=Player.objects.create(espn_athlete_id="x", display_name="x"),
                                                 season=s, team=nd, mpg=30, gp=1, obpr=9.0, dbpr=9.0, bpr=18.0)
        means = _center_season_fields(2026)
        w = [m * g for m, g, _, _ in vals]
        self.assertAlmostEqual(means["obpr"], sum(v[2] * x for v, x in zip(vals, w)) / sum(w), places=4)
        rows = list(PlayerSeasonStats.objects.filter(team=d1))
        for pair in CENTER_FIELD_PAIRS[:3]:
            for f in pair:
                self.assertAlmostEqual(sum(getattr(r, f) * r.mpg * r.gp for r in rows) / sum(r.mpg * r.gp for r in rows), 0.0, places=3)
        for r in rows:
            self.assertAlmostEqual(r.bpr, r.obpr + r.dbpr, places=4)
            self.assertAlmostEqual(r.box_bpr, r.box_obpr + r.box_dbpr, places=4)
        other.refresh_from_db()   # non-D-I rows shift by the same season means, not their own
        self.assertAlmostEqual(other.obpr, 9.0 - means["obpr"], places=3)
