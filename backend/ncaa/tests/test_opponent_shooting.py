"""
compute_team_metrics stores the opponents' shooting totals (their box rows) over the same games as the
rest of the row (vs D1 opponents), and the rankings API serves opponent 2P%, 3P%, 3PA rate and FT%.
"""
from datetime import date
from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from rest_framework.test import APIClient

from api.serializers import RankingsSerializer
from ncaa.models import Game, Season, Team, TeamGameStats, TeamSeasonMetrics, TeamSeasonRatings

BOX = dict(pts=70, fgm=26, fga=60, fg3m=6, fg3a=20, ftm=12, fta=16, oreb=10, dreb=25, reb=35,
           ast=12, stl=5, blk=3, tov=12, pf=18)


class OpponentShootingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.season = Season.objects.create(year=2026, display_name="2025-26", is_current=True)
        cls.a = Team.objects.create(slug="a", name="A", is_d1=True)
        cls.b = Team.objects.create(slug="b", name="B", is_d1=True)
        cls.c = Team.objects.create(slug="c", name="C", is_d1=True)
        cls.x = Team.objects.create(slug="x", name="X", is_d1=False)
        for t in (cls.a, cls.b, cls.c):
            TeamSeasonRatings.all_objects.create(team=t, season=cls.season, is_pre_tournament=False, adj_o=105.0,
                                                 adj_d=100.0, adj_em=5.0, adj_tempo=68.0, games_played=2,
                                                 wins=1, losses=1)
        cls.n = 0
        # A's opponents shoot: B 10/30 2s... (fgm 25 of 60, 3s 8/24, FT 15/20), C (fgm 20 of 50, 3s 5/20, FT 9/12)
        cls._game(cls.a, cls.b, dict(BOX), dict(BOX, fgm=25, fga=60, fg3m=8, fg3a=24, ftm=15, fta=20))
        cls._game(cls.a, cls.c, dict(BOX), dict(BOX, fgm=20, fga=50, fg3m=5, fg3a=20, ftm=9, fta=12))
        # vs a non-D1 team: outside the row, like every other metric
        cls._game(cls.a, cls.x, dict(BOX), dict(BOX, fgm=40, fga=50, fg3m=20, fg3a=21, ftm=1, fta=10))
        call_command("compute_team_metrics", season=2026, stdout=StringIO())

    @classmethod
    def _game(cls, home, away, hbox, abox):
        cls.n += 1
        g = Game.objects.create(season_year=2026, game_date=date(2026, 1, cls.n), home_team=home, away_team=away,
                                status="final", home_score=hbox["pts"], away_score=abox["pts"] + 1,
                                period_count=2, source="espn", source_game_id=f"g{cls.n}")
        TeamGameStats.objects.create(game=g, team=home, opponent=away, home_away="H", **hbox)
        TeamGameStats.objects.create(game=g, team=away, opponent=home, home_away="A", **abox)

    def _m(self, team):
        return TeamSeasonMetrics.all_objects.get(team=team, season=self.season, is_pre_tournament=False)

    def test_totals_cover_d1_opponents_only(self):
        m = self._m(self.a)
        self.assertEqual(m.games, 2)
        self.assertEqual((m.total_opp_fgm, m.total_opp_fga, m.total_opp_fg3m, m.total_opp_fg3a,
                          m.total_opp_ftm, m.total_opp_fta), (45, 110, 13, 44, 24, 32))

    def test_api_serves_opponent_shooting(self):
        resp = APIClient().get("/api/rankings/?season=2026")
        self.assertEqual(resp.status_code, 200)
        d = next(r for r in resp.json()["results"] if r["team_slug"] == "a")
        self.assertEqual(d["fg2_pct_d"], round((45 - 13) / (110 - 44) * 100, 1))   # 48.5
        self.assertEqual(d["fg3_pct_d"], round(13 / 44 * 100, 1))                  # 29.5
        self.assertEqual(d["fg3_rate_d"], round(44 / 110 * 100, 1))                # 40.0
        self.assertEqual(d["ft_pct_d"], 75.0)

    def test_mirrors_the_opponents_own_offense(self):
        # B's offense in its one D1 game is A's opponent shooting from B
        b = self._m(self.b)
        self.assertEqual((b.total_fgm, b.total_fga, b.total_fg3m, b.total_fg3a), (25, 60, 8, 24))
        self.assertEqual((b.total_opp_fgm, b.total_opp_fga, b.total_opp_fg3m, b.total_opp_fg3a), (26, 60, 6, 20))

    def test_no_attempts_is_null(self):
        self.assertIsNone(RankingsSerializer._pct(0, 0))
