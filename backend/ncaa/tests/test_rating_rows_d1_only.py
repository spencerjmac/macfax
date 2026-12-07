"""
compute_adjusted_ratings creates TeamSeasonRatings rows only for the season's D1 teams (membership that
season). A team that is "D1 today" but was not D1 that season, even one with metrics and games, gets no
rating row: Saint Francis (PA) 2026-27 had an all-zero row (id 16428) that no page should ever show.
"""
from datetime import date
from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from ncaa.models import (Game, NationalAverages, Season, Team, TeamGameStats, TeamSeasonMembership,
                         TeamSeasonMetrics, TeamSeasonRatings)


def box(game, team, opp, ha, pts):
    return TeamGameStats.objects.create(game=game, team=team, opponent=opp, home_away=ha, pts=pts,
                                        fgm=pts // 2 - 5, fga=60, fta=20, ftm=10, oreb=10, dreb=25, tov=12)


class RatingRowsD1OnlyTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.season = Season.objects.create(year=2010, display_name="2009-10", is_current=False,
                                           selection_sunday_date=date(2010, 3, 14))
        spec = [("Alpha", True), ("Beta", True), ("Gamma", True), ("Delta", False)]
        cls.t = {}
        for name, d1_that_season in spec:
            team = Team.objects.create(name=name, slug=name.lower(), is_d1=True)        # "D1 today": all four
            TeamSeasonMembership.objects.create(season=cls.season, team=team, is_d1=d1_that_season,
                                                is_reclassifying=False if d1_that_season else None, source="manual")
            TeamSeasonMetrics.all_objects.create(team=team, season=cls.season, is_pre_tournament=False, games=3,
                                                 ortg=100.0, drtg=100.0, pace=68.0, total_possessions=200)
            cls.t[name] = team
        NationalAverages.objects.create(season=cls.season, avg_ortg=100.0, avg_pace=68.0, avg_efg=50.0, avg_tov=18.0,
                                        avg_orb=30.0, avg_ftr=33.0, total_possessions=1000.0, total_games=10)
        games = [("Alpha", "Beta", 80, 70), ("Beta", "Gamma", 75, 65), ("Gamma", "Alpha", 70, 72),
                 ("Alpha", "Delta", 90, 60), ("Delta", "Beta", 70, 68)]
        for n, (h, a, hs, as_) in enumerate(games, start=1):
            g = Game.objects.create(season_year=2010, game_date=date(2010, 1, n), home_team=cls.t[h],
                                    away_team=cls.t[a], status="final", home_score=hs, away_score=as_,
                                    source="espn", source_game_id=f"rr{n}", period_count=2)
            box(g, cls.t[h], cls.t[a], "H", hs)
            box(g, cls.t[a], cls.t[h], "A", as_)

    def test_only_d1_teams_get_rating_rows(self):
        call_command("compute_adjusted_ratings", season=2010, iterations=20, no_bpr_prior=True,
                     stdout=StringIO(), stderr=StringIO())
        rated = set(TeamSeasonRatings.all_objects.filter(season=self.season).values_list("team__name", flat=True))
        self.assertEqual(rated, {"Alpha", "Beta", "Gamma"})
        # ranks run over the D1 teams alone
        ranks = sorted(TeamSeasonRatings.all_objects.filter(season=self.season).values_list("rank_adj_em", flat=True))
        self.assertEqual(ranks, [1, 2, 3])
