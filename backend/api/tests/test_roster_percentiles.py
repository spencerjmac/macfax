"""
1.8b: league percentiles on /api/team/<slug>/players/ and kill_shot_margin_pg on /api/rankings/.
"""
from django.test import SimpleTestCase

from api.player_percentiles import auto_min_minutes, percentiles_for_pool, season_percentiles
from api.tests.base import IsolatedCacheTestCase
from ncaa.models import Player, PlayerSeasonStats, Season, Team, TeamSeasonMetrics, TeamSeasonRatings


def ratings_kwargs(**over):
    base = dict(
        wins=20, losses=5, games_played=25, rank_adj_em=10, adj_em=18.5, adj_o=115.0, adj_d=96.5, adj_tempo=70.0,
        adj_efg_pct=53.5, adj_tov_pct=16.0, adj_orb_pct=30.0, adj_ftr=35.0, adj_opp_efg_pct=48.5,
        adj_opp_tov_pct=19.0, adj_drb_pct=72.0, adj_opp_ftr=30.0, adj_efg_margin=5.0, adj_tov_edge=3.0,
        adj_reb_edge=2.0, adj_ftr_margin=5.0, ffi_adj=55.0, ffi_raw=52.0, total_possessions=1750,
    )
    base.update(over)
    return base


class PoolMathTests(SimpleTestCase):
    def test_percentile_is_position_in_the_pool(self):
        # best -> 1.0, worst -> 0.0, the rest in between; None values are not ranked
        got = percentiles_for_pool({"a": 9.0, "b": 5.0, "c": 7.0, "d": 1.0, "e": None})
        self.assertEqual(got, {"a": 1.0, "b": 1 / 3, "c": 2 / 3, "d": 0.0, "e": None})

    def test_ties_share_the_better_rank_and_a_single_player_is_1(self):
        got = percentiles_for_pool({"a": 3.0, "b": 3.0, "c": 1.0})
        self.assertEqual(got["a"], got["b"])
        self.assertEqual(got["a"], 1.0)
        self.assertEqual(got["c"], 0.0)
        self.assertEqual(percentiles_for_pool({"only": 2.0}), {"only": 1.0})

    def test_auto_minutes_floor_matches_the_web_rule(self):
        # 10 minutes x games so far (cap 40), tidied: 5 below 100, 10 below 1000
        self.assertEqual(auto_min_minutes(0), 10)    # at least one game
        self.assertEqual(auto_min_minutes(9), 90)
        self.assertEqual(auto_min_minutes(13), 130)
        self.assertEqual(auto_min_minutes(33), 330)
        self.assertEqual(auto_min_minutes(80), 400)  # capped at 40 games


class RosterPercentileApiTests(IsolatedCacheTestCase):
    @classmethod
    def setUpTestData(cls):
        cls.season = Season.objects.create(year=2026, display_name="2025-26", is_current=True)
        cls.team_a = Team.objects.create(slug="team-a", name="Team A", is_d1=True)
        cls.team_b = Team.objects.create(slug="team-b", name="Team B", is_d1=True)
        cls.rows = {}
        # (name, team, gp, mpg, bpr, obpr, dbpr, source)
        spec = [
            ("a1", cls.team_a, 10, 30.0, 8.0, 5.0, 3.0, "rapm"),
            ("a2", cls.team_a, 10, 25.0, 2.0, 1.0, 1.0, "rapm"),
            ("a3", cls.team_a, 10, 5.0, 9.9, 9.0, 0.9, "rapm"),     # under the minutes floor (50 < 100)
            ("a4", cls.team_a, 10, 25.0, 7.0, 4.0, 3.0, "box_bpr"),  # box estimate: not in the default pool
            ("b1", cls.team_b, 10, 28.0, 5.0, 2.0, 3.0, "rapm"),
            ("b2", cls.team_b, 10, 20.0, -1.0, 0.5, None, "rapm"),
            ("b3", cls.team_b, 10, 22.0, 6.0, 3.0, 2.0, "rapm"),
        ]
        for i, (name, team, gp, mpg, bpr, obpr, dbpr, src) in enumerate(spec):
            p = Player.objects.create(espn_athlete_id=f"p{i}", display_name=name)
            cls.rows[name] = PlayerSeasonStats.objects.create(
                player=p, team=team, season=cls.season, gp=gp, mpg=mpg, bpr=bpr, obpr=obpr, dbpr=dbpr, bpr_source=src,
            )

    def roster(self, slug, season=2026):
        r = self.client.get(f"/api/team/{slug}/players/?season={season}")
        self.assertEqual(r.status_code, 200)
        return {row["player_name"]: row for row in r.json()}

    def test_percentile_is_the_players_position_in_the_league_pool(self):
        # pool (10 games -> floor 100 minutes; rapm only): a1 8.0, a2 2.0, b1 5.0, b2 -1.0, b3 6.0
        a, b = self.roster("team-a"), self.roster("team-b")
        # bpr order best->worst: a1, b3, b1, a2, b2  -> 1, .75, .5, .25, 0
        self.assertEqual(a["a1"]["bpr_percentile"], 1.0)
        self.assertEqual(b["b3"]["bpr_percentile"], 0.75)
        self.assertEqual(b["b1"]["bpr_percentile"], 0.5)
        self.assertEqual(a["a2"]["bpr_percentile"], 0.25)
        self.assertEqual(b["b2"]["bpr_percentile"], 0.0)
        # obpr over 5 values: 5, 3, 2, 1, .5
        self.assertEqual(a["a1"]["obpr_percentile"], 1.0)
        self.assertEqual(b["b2"]["obpr_percentile"], 0.0)
        # dbpr: b2 has none -> null and not ranked; the other four: 3, 3, 2, 1 (tie shares the better rank)
        self.assertIsNone(b["b2"]["dbpr_percentile"])
        self.assertEqual(a["a1"]["dbpr_percentile"], 1.0)
        self.assertEqual(b["b1"]["dbpr_percentile"], 1.0)
        self.assertAlmostEqual(b["b3"]["dbpr_percentile"], 1 / 3, places=4)
        self.assertEqual(a["a2"]["dbpr_percentile"], 0.0)

    def test_player_outside_the_pool_has_null_percentiles(self):
        a = self.roster("team-a")
        for name in ("a3", "a4"):  # under the minutes floor; box estimate
            for key in ("bpr_percentile", "obpr_percentile", "dbpr_percentile"):
                self.assertIsNone(a[name][key], (name, key))

    def test_other_roster_fields_are_unchanged(self):
        a = self.roster("team-a")
        self.assertEqual(a["a1"]["bpr"], 8.0)
        self.assertEqual(a["a1"]["gp"], 10)

    def test_non_d1_team_players_are_not_in_the_pool(self):
        # a non-D-I team's player with the best MPR must not shift anyone's percentile
        self.season  # membership falls back to Team.is_d1 when the season has no membership rows
        t = Team.objects.create(slug="non-d1", name="Non D1", is_d1=False)
        p = Player.objects.create(espn_athlete_id="nd", display_name="nd")
        PlayerSeasonStats.objects.create(player=p, team=t, season=self.season, gp=10, mpg=30.0,
                                         bpr=50.0, obpr=25.0, dbpr=25.0, bpr_source="rapm")
        self.assertEqual(self.roster("team-a")["a1"]["bpr_percentile"], 1.0)

    def test_lineup_incomplete_season_has_no_percentiles(self):
        s = Season.objects.create(year=2017, display_name="2016-17")
        p = Player.objects.create(espn_athlete_id="old", display_name="old")
        PlayerSeasonStats.objects.create(player=p, team=self.team_a, season=s, gp=30, mpg=30.0,
                                         bpr=3.0, obpr=1.0, dbpr=2.0, bpr_source="rapm")
        self.assertEqual(season_percentiles(2017), {})
        row = self.roster("team-a", 2017)["old"]
        self.assertEqual(row["bpr"], 3.0)
        self.assertIsNone(row["bpr_percentile"])


class RankingsKillShotTests(IsolatedCacheTestCase):
    @classmethod
    def setUpTestData(cls):
        cls.season = Season.objects.create(year=2026, display_name="2025-26", is_current=True)
        cls.covered = Team.objects.create(slug="covered", name="Covered", is_d1=True)
        cls.uncovered = Team.objects.create(slug="uncovered", name="Uncovered", is_d1=True)
        for i, team in enumerate((cls.covered, cls.uncovered)):
            TeamSeasonRatings.objects.create(team=team, season=cls.season, **ratings_kwargs(adj_em=20.0 - i))
        TeamSeasonMetrics.objects.create(
            team=cls.covered, season=cls.season, games=25, kill_shot_games=25, kill_shots_for=30,
            kill_shots_against=5, kill_shots_pg=1.2, kill_shots_conceded_pg=0.2, kill_shot_margin_pg=1.0,
        )
        TeamSeasonMetrics.objects.create(team=cls.uncovered, season=cls.season, games=25)  # no coverage

    def test_rankings_field_equals_the_season_stats_value_and_null_without_coverage(self):
        rows = {r["team_slug"]: r for r in self.client.get("/api/rankings/?season=2026").json()["results"]}
        for slug in ("covered", "uncovered"):
            ss = self.client.get(f"/api/teams/{slug}/season-stats/?season=2026").json()["metrics"]
            self.assertEqual(rows[slug]["kill_shot_margin_pg"], ss["kill_shot_margin_pg"], slug)
        self.assertEqual(rows["covered"]["kill_shot_margin_pg"], 1.0)
        self.assertIsNone(rows["uncovered"]["kill_shot_margin_pg"])
