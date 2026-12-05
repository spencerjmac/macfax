"""
Game log opponent_is_d1 is the opponent's D-I membership in that season, not Team.is_d1 ("D1 today").
The web and Expo apps mute a row with opponent_is_d1 false and leave it out of their averages.

From prod, Howard 2020-21: lost 71-85 to Queens on 2020-11-27 (neutral). Queens moved up to D-I later,
so the row said opponent_is_d1 true.
"""
from datetime import date

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from ncaa.models import Game, Season, Team, TeamGameStats, TeamSeasonMembership

URL = "/api/teams/howard/gamelog/?season=2021"


class GamelogOpponentD1Tests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.season = Season.objects.create(year=2021, display_name="2020-21")
        cls.howard = cls._team("howard", "Howard", today=True, in_2021=True)
        cls.belmont = cls._team("belmont", "Belmont", today=True, in_2021=True)
        cls.queens = cls._team("queens", "Queens", today=True, in_2021=False)      # D-I only later
        cls.hartford = cls._team("hartford", "Hartford", today=False, in_2021=True)  # left D-I later
        cls.n = 0
        cls._game(cls.belmont, date(2020, 11, 26), 78, 95, fgm=31, fga=64, fg3m=11, fg3a=28)
        cls._game(cls.queens, date(2020, 11, 27), 71, 85, fgm=24, fga=54, fg3m=2, fg3a=19)

    @classmethod
    def _team(cls, slug, name, today, in_2021):
        team = Team.objects.create(slug=slug, name=name, is_d1=today)
        TeamSeasonMembership.objects.create(season=cls.season, team=team, is_d1=in_2021,
                                            is_reclassifying=False if in_2021 else None,
                                            source=TeamSeasonMembership.SOURCE_MANUAL)
        return team

    @classmethod
    def _game(cls, opp, day, pts, opp_pts, **box):
        cls.n += 1
        g = Game.objects.create(season_year=2021, game_date=day, home_team=cls.howard, away_team=opp,
                                status="final", home_score=pts, away_score=opp_pts, neutral_site=True,
                                source="ncaa", source_game_id=f"g{cls.n}")
        TeamGameStats.objects.create(game=g, team=cls.howard, opponent=opp, home_away="N", pts=pts, **box)
        TeamGameStats.objects.create(game=g, team=opp, opponent=cls.howard, home_away="N", pts=opp_pts)

    def _log(self):
        resp = APIClient().get(URL)
        self.assertEqual(resp.status_code, 200, resp.content[:300])
        return {g["opponent_name"]: g for g in resp.json()["game_log"]}

    def test_queens_was_not_d1_that_season(self):
        log = self._log()
        self.assertIs(log["Queens"]["opponent_is_d1"], False)     # muted
        self.assertIs(log["Belmont"]["opponent_is_d1"], True)
        # the row stays in the log, with its result
        self.assertEqual((log["Queens"]["result"], log["Queens"]["pts"], log["Queens"]["margin"]), ("L", 71, -14))
        # left out of averages, as the apps compute them (rows with opponent_is_d1 not false)
        averaged = [g["efg_pct"] for g in log.values() if g["opponent_is_d1"] is not False]
        self.assertEqual(averaged, [log["Belmont"]["efg_pct"]])
        self.assertNotEqual(log["Queens"]["efg_pct"], log["Belmont"]["efg_pct"])

    def test_team_that_left_d1_was_d1_that_season(self):
        self._game(self.hartford, date(2020, 12, 1), 70, 60)
        self.assertIs(self._log()["Hartford"]["opponent_is_d1"], True)

    def test_one_membership_lookup_however_many_games(self):
        def lookups():
            with CaptureQueriesContext(connection) as ctx:
                self._log()
            return len([q for q in ctx.captured_queries if "core_teamseasonmembership" in q["sql"]])

        two = lookups()
        self._game(self.hartford, date(2020, 12, 1), 70, 60)
        self._game(self.belmont, date(2020, 12, 8), 60, 70)
        self.assertEqual(lookups(), two)
