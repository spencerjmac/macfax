"""
Game log quadrants use the opponent's Macfax rank (rank_adj_em), not NET.

- opponent_rank = the opponent's live rank_adj_em for the season; quadrant comes from it.
- opponent_net_rank = the opponent's net_rank or null; no fallback to rank_adj_em.
- The view loads opponent ratings once: one ratings query however many games.

Mirrors prod 2026-27: Utah St. beat USC (Macfax #16, NET 77) on a neutral floor -> Q1
(NET 77 neutral would be Q2).
"""
from datetime import date

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from ncaa.models import Game, Season, Team, TeamGameStats, TeamSeasonRatings

URL = "/api/teams/utah-st/gamelog/?season=2027"


class GamelogQuadrantRankTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.season = Season.objects.create(year=2027, display_name="2026-27", is_current=True)
        cls.usu = Team.objects.create(slug="utah-st", name="Utah St.", is_d1=True)
        cls.usc = Team.objects.create(slug="usc", name="USC", is_d1=True)
        cls.isu = Team.objects.create(slug="idaho-st", name="Idaho St.", is_d1=True)
        cls._rate(cls.usu, 4, 25)
        cls._rate(cls.usc, 16, 77)
        cls._rate(cls.isu, 239, None)
        # a pre-tournament snapshot row must not be read
        TeamSeasonRatings.all_objects.create(team=cls.usc, season=cls.season, is_pre_tournament=True,
                                             rank_adj_em=99, net_rank=99)
        cls.n = 0
        cls._game(cls.isu, date(2026, 11, 2), neutral=False)
        cls._game(cls.usc, date(2026, 11, 26), neutral=True)

    @classmethod
    def _rate(cls, team, rank, net):
        TeamSeasonRatings.all_objects.create(team=team, season=cls.season, is_pre_tournament=False,
                                             adj_o=110.0, adj_d=100.0, adj_em=10.0, adj_tempo=68.0,
                                             rank_adj_em=rank, net_rank=net)

    @classmethod
    def _game(cls, opp, day, neutral):
        cls.n += 1
        g = Game.objects.create(season_year=2027, game_date=day, home_team=cls.usu, away_team=opp,
                                status="final", home_score=80, away_score=70, neutral_site=neutral,
                                source="ncaa", source_game_id=f"g{cls.n}")
        TeamGameStats.objects.create(game=g, team=cls.usu, opponent=opp, home_away="H", pts=80)
        TeamGameStats.objects.create(game=g, team=opp, opponent=cls.usu, home_away="A", pts=70)

    def _log(self):
        resp = APIClient().get(URL)
        self.assertEqual(resp.status_code, 200, resp.content[:300])
        return {g["opponent_name"]: g for g in resp.json()["game_log"]}

    def test_usc_is_macfax_16_and_q1(self):
        usc = self._log()["USC"]
        self.assertEqual(usc["opponent_rank"], 16)
        self.assertEqual(usc["opponent_net_rank"], 77)
        self.assertEqual(usc["quadrant"], "Q1")

    def test_net_rank_has_no_fallback(self):
        isu = self._log()["Idaho St."]
        self.assertEqual(isu["opponent_rank"], 239)
        self.assertIsNone(isu["opponent_net_rank"])
        self.assertEqual(isu["quadrant"], "Q4")

    @staticmethod
    def _ratings_queries(ctx):
        return [q for q in ctx.captured_queries if "core_teamseasonratings" in q["sql"]]

    def test_one_ratings_query_however_many_games(self):
        with CaptureQueriesContext(connection) as two:
            self._log()
        extra = Team.objects.create(slug="weber-st", name="Weber St.", is_d1=True)
        self._rate(extra, 203, 180)
        self._game(extra, date(2026, 11, 18), neutral=False)
        self._game(self.usc, date(2026, 12, 1), neutral=False)
        with CaptureQueriesContext(connection) as four:
            log = self._log()
        self.assertEqual(len(log), 3)
        self.assertEqual(len(self._ratings_queries(two)), 1)
        self.assertEqual(len(self._ratings_queries(four)), 1)
