"""GET /api/players/?conference=<code> filters by the team's conference in that season."""

from ncaa.models import Conference, Player, PlayerSeasonStats, Season, Team, TeamSeasonMetrics

from api.tests.base import IsolatedCacheTestCase


class PlayersConferenceFilterTests(IsolatedCacheTestCase):
    def setUp(self):
        super().setUp()
        s13 = Season.objects.create(year=2013, display_name="2012-13")
        s26 = Season.objects.create(year=2026, display_name="2025-26", is_current=True)
        b12 = Conference.objects.create(code="B12", name="Big 12")
        sec = Conference.objects.create(code="SEC", name="Southeastern Conference")
        texas = Team.objects.create(slug="texas", name="Texas", is_d1=True)
        lsu = Team.objects.create(slug="lsu", name="LSU", is_d1=True)
        for team, season, conf in ((texas, s13, b12), (texas, s26, sec), (lsu, s13, sec), (lsu, s26, sec)):
            TeamSeasonMetrics.objects.create(team=team, season=season, conference=conf)
            player = Player.objects.create(espn_athlete_id=f"{team.slug}{season.year}", display_name=f"{team.name} {season.year}")
            PlayerSeasonStats.objects.create(player=player, season=season, team=team, gp=10, mpg=30.0, pts=10.0)

    def names(self, **params):
        response = self.client.get("/api/players/", params)
        self.assertEqual(response.status_code, 200)
        return sorted(row["player_name"] for row in response.json())

    def test_filters_by_that_season_conference(self):
        self.assertEqual(self.names(season=2013, conference="B12"), ["Texas 2013"])
        self.assertEqual(self.names(season=2013, conference="SEC"), ["LSU 2013"])
        self.assertEqual(self.names(season=2026, conference="SEC"), ["LSU 2026", "Texas 2026"])
        self.assertEqual(self.names(season=2026, conference="B12"), [])
