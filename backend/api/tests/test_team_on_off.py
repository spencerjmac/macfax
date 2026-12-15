"""3.2b: GET /api/team/<slug>/on-off/ (on/off ratings from the stored plays, api/on_off.py)."""
from datetime import date

from api.tests.base import IsolatedCacheTestCase
from ncaa.models import Game, GamePlay, Player, Season, Team, TeamSeasonMembership

E = GamePlay.Event


class OnOffTests(IsolatedCacheTestCase):
    """One 20-minute-style game: home five (h1-h5) start; at 10:00 of period 1 h6 replaces h1. Each side scores
    a two-pointer per possession, so ratings are easy to check by hand."""

    def setUp(self):
        super().setUp()
        self.season = Season.objects.create(year=2026, display_name="2025-26", is_current=True)
        self.home = Team.objects.create(slug="home", name="Home", is_d1=True)
        self.away = Team.objects.create(slug="away", name="Away", is_d1=True)
        self.other = Team.objects.create(slug="nond1", name="Non D-I", is_d1=False)
        for team, d1 in ((self.home, True), (self.away, True), (self.other, False)):
            TeamSeasonMembership.objects.create(team=team, season=self.season, is_d1=d1)
        self.h = [Player.objects.create(display_name=f"H{i}", espn_athlete_id=f"h{i}") for i in range(1, 7)]
        self.a = [Player.objects.create(display_name=f"A{i}", espn_athlete_id=f"a{i}") for i in range(1, 6)]
        self.game = self._game(self.home, self.away, "1")

    def _game(self, home, away, source_id):
        return Game.objects.create(season_year=2026, game_date=date(2026, 1, 5), status="final",
                                   home_team=home, away_team=away, home_score=1, away_score=2,
                                   source_game_id=source_id)

    def _plays(self, game, possessions_on, possessions_off, home_team, away_team):
        """possessions_on home possessions (2 points each) with h1-h5, then h6 for h1 and possessions_off more."""
        rows, seq = [], 0

        def add(event, clock, team, player, points=0, period=1):
            nonlocal seq
            seq += 1
            rows.append(GamePlay(game=game, seq=seq, period=period, clock_secs=clock, team=team, event=event,
                                 player=player, points=points, home_score=0, away_score=0))

        for p in self.h[:5]:
            add(E.STARTER, 1200, home_team, p)
        for p in self.a:
            add(E.STARTER, 1200, away_team, p)
        for _ in range(possessions_on):
            add(E.MADE_2, 900, home_team, self.h[1], 2)
            add(E.MADE_2, 900, away_team, self.a[0], 2)
        add(E.SUB_OUT, 600, home_team, self.h[0])
        add(E.SUB_IN, 600, home_team, self.h[5])
        for _ in range(possessions_off):
            add(E.MADE_2, 300, home_team, self.h[1], 2)
            add(E.MADE_2, 300, away_team, self.a[0], 1)
        add(E.END_PERIOD, 0, None, None)
        GamePlay.objects.bulk_create(rows)

    def _get(self, season=None, slug="home"):
        url = f"/api/team/{slug}/on-off/" + (f"?season={season}" if season else "")
        return self.client.get(url)

    def test_ratings_and_closure(self):
        self._plays(self.game, 100, 100, self.home, self.away)
        body = self._get(2026).json()
        self.assertTrue(body["available"])
        self.assertEqual(body["games"], 1)
        rows = {r["player_id"]: r for r in body["rows"]}
        h1 = rows["h1"]
        self.assertEqual(h1["on"]["poss"], 100)
        self.assertEqual(h1["off"]["poss"], 100)
        self.assertAlmostEqual(h1["on"]["ortg"], 200.0)
        self.assertAlmostEqual(h1["on"]["drtg"], 200.0)
        self.assertAlmostEqual(h1["off"]["drtg"], 100.0)
        self.assertAlmostEqual(h1["on_off_net"], 0.0 - 100.0)
        team = body["team"]
        for r in body["rows"]:
            for k in ("secs", "poss", "opp_poss", "pts", "opp_pts"):
                self.assertEqual(r["on"][k] + r["off"][k], team[k], (r["player_id"], k))
        # minutes: h1 played the first 10 minutes, h2 all 20
        self.assertAlmostEqual(rows["h1"]["minutes"], 10.0)
        self.assertAlmostEqual(rows["h2"]["minutes"], 20.0)
        self.assertEqual([r["minutes"] for r in body["rows"]], sorted((r["minutes"] for r in body["rows"]), reverse=True))
        # played all the time: no off possessions, no difference
        self.assertEqual(rows["h2"]["off"]["poss"], 0)
        self.assertIsNone(rows["h2"]["off"]["ortg"])
        self.assertIsNone(rows["h2"]["on_off_net"])

    def test_difference_needs_100_possessions_on_both_sides(self):
        self._plays(self.game, 100, 99, self.home, self.away)
        rows = {r["player_id"]: r for r in self._get(2026).json()["rows"]}
        self.assertEqual(rows["h1"]["off"]["poss"], 99)
        self.assertIsNone(rows["h1"]["on_off_net"])
        self.assertIsNotNone(rows["h1"]["off"]["net"])

    def test_non_d1_opponent_games_are_left_out(self):
        self._plays(self.game, 100, 100, self.home, self.away)
        cupcake = self._game(self.home, self.other, "2")
        self._plays(cupcake, 50, 50, self.home, self.other)
        self.assertEqual(self._get(2026).json()["games"], 1)

    def test_season_defaults_to_current(self):
        self._plays(self.game, 100, 100, self.home, self.away)
        self.assertEqual(self._get().json()["season"], 2026)

    def test_seasons_before_2025_are_unavailable(self):
        Season.objects.create(year=2024, display_name="2023-24")
        body = self._get(2024).json()
        self.assertFalse(body["available"])
        self.assertEqual(body["rows"], [])

    def test_no_plays_gives_no_rows(self):
        body = self._get(2026).json()
        self.assertTrue(body["available"])
        self.assertEqual((body["games"], body["rows"]), (0, []))

    def test_bad_season_and_unknown_team(self):
        self.assertEqual(self._get("abc").status_code, 400)
        self.assertEqual(self._get(2026, slug="nobody").status_code, 404)
