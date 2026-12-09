"""
compute_hca: the season in progress is blended toward the last three completed
seasons (1,800 home games of weight); a completed season is never recomputed.
"""

from datetime import date
from io import StringIO

from django.core.management import call_command
from django.test import SimpleTestCase, TestCase

from ncaa.analytics.hca import PRIOR_GAMES, blend_hca, prior_hca
from ncaa.models import (
    Game, NationalAverages, Season, Team, TeamGameStats, TeamSeasonRatings,
)
from ncaa.seasons import season_completed

DONE = 2024       # over
LIVE = 2099       # still to be played


class BlendMathTests(SimpleTestCase):
    def test_prior_weighs_1800_home_games(self):
        self.assertEqual(PRIOR_GAMES, 1800)
        self.assertAlmostEqual(blend_hca(5.0, 1800, 3.0), 4.0)
        self.assertAlmostEqual(blend_hca(5.0, 600, 3.0), 3.5)

    def test_no_games_gives_the_prior_and_many_games_approach_this_season(self):
        self.assertAlmostEqual(blend_hca(9.0, 0, 3.5), 3.5)
        self.assertAlmostEqual(blend_hca(5.0, 4500, 3.5), 3.5 + 1.5 * 4500 / 6300)

    def test_the_values_of_6_december_2026(self):
        prior = (3.48 + 3.67 + 3.48) / 3
        self.assertAlmostEqual(blend_hca(5.0802, 1324, prior), 4.19, places=2)

    def test_season_is_over_after_15_april(self):
        self.assertFalse(season_completed(2027, date(2026, 12, 7)))
        self.assertFalse(season_completed(2027, date(2027, 4, 15)))
        self.assertTrue(season_completed(2027, date(2027, 4, 16)))
        self.assertTrue(season_completed(2026, date(2026, 12, 7)))


class ComputeHcaTests(TestCase):
    def setUp(self):
        self.home = Team.objects.create(slug="h", name="H", is_d1=True)
        self.away = Team.objects.create(slug="a", name="A", is_d1=True)

    def season(self, year, hca=None, games=0, margin=10):
        season = Season.objects.create(year=year, display_name=str(year))
        NationalAverages.objects.create(
            season=season, avg_ortg=105.0, avg_pace=69.0, avg_efg=50.0, avg_tov=17.0, avg_orb=29.0,
            avg_ftr=33.0, total_possessions=1000, total_games=games, hca_points=hca,
        )
        if games:
            for team in (self.home, self.away):   # equal ratings: the neutral expectation is 0
                TeamSeasonRatings.objects.create(
                    team=team, season=season, games_played=games, adj_em=0.0, adj_tempo=70.0,
                )
        for i in range(games):
            game = Game.objects.create(
                source_game_id=f"{year}-{i}", season_year=year, game_date=date(year - 1, 12, 1),
                home_team=self.home, away_team=self.away, home_score=70 + margin, away_score=70, status="final",
            )
            TeamGameStats.objects.create(game=game, team=self.home, opponent=self.away, home_away="H", pts=70 + margin)
            TeamGameStats.objects.create(game=game, team=self.away, opponent=self.home, home_away="A", pts=70)
        return season

    def run_hca(self, year, **options):
        out = StringIO()
        call_command("compute_hca", season=year, stdout=out, **options)
        return out.getvalue(), NationalAverages.objects.get(season__year=year).hca_points

    def test_prior_is_the_last_three_seasons_before(self):
        for year, hca in ((2095, 9.0), (2096, 3.0), (2097, 4.0), (2098, 5.0), (LIVE, 8.0)):
            self.season(year, hca=hca)
        self.assertAlmostEqual(prior_hca(LIVE), 4.0)

    def test_season_in_progress_is_blended(self):
        for year in (2096, 2097, 2098):
            self.season(year, hca=3.5)
        self.season(LIVE, games=4)
        out, stored = self.run_hca(LIVE)
        self.assertAlmostEqual(stored, (4 * 10 + 1800 * 3.5) / 1804)
        self.assertIn("this season 10.00 (4 home games)", out)

    def test_rerun_does_not_blend_the_blend(self):
        self.season(2098, hca=3.5)
        self.season(LIVE, games=4)
        first = self.run_hca(LIVE)[1]
        self.assertAlmostEqual(self.run_hca(LIVE)[1], first)

    def test_completed_season_keeps_its_stored_value(self):
        self.season(DONE - 1, hca=3.0)
        self.season(DONE, hca=3.48, games=4)   # its games would now give 10.0
        out, stored = self.run_hca(DONE)
        self.assertEqual(stored, 3.48)
        self.assertIn("stored HCA 3.48 kept", out)

    def test_recompute_replaces_a_completed_seasons_value_unblended(self):
        self.season(DONE - 1, hca=3.0)
        self.season(DONE, hca=3.48, games=4)
        self.assertAlmostEqual(self.run_hca(DONE, recompute=True)[1], 10.0)

    def test_recompute_leaves_out_canceled_games(self):
        self.season(DONE, hca=3.48, games=4)
        for i in range(3):   # canceled games stored with all-zero box rows: margin 0 would pull HCA down
            game = Game.objects.create(
                source_game_id=f"x-{i}", season_year=DONE, game_date=date(DONE - 1, 12, 2), home_team=self.home,
                away_team=self.away, home_score=0, away_score=0, status="canceled" if i else "final",
            )
            TeamGameStats.objects.create(game=game, team=self.home, opponent=self.away, home_away="H", pts=0)
            TeamGameStats.objects.create(game=game, team=self.away, opponent=self.home, home_away="A", pts=0)
        self.assertAlmostEqual(self.run_hca(DONE, recompute=True)[1], 10.0)

    def test_completed_season_without_a_value_is_computed_unblended(self):
        self.season(DONE - 1, hca=3.0)
        self.season(DONE, games=4)
        self.assertAlmostEqual(self.run_hca(DONE)[1], 10.0)

    def test_no_earlier_season_leaves_the_value_unblended(self):
        self.season(LIVE, games=4)
        out, stored = self.run_hca(LIVE)
        self.assertAlmostEqual(stored, 10.0)
        self.assertIn("not blended", out)
