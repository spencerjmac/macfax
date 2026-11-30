"""
MPR box rates are per 100 box-score possessions (ncaa/analytics/player_value/d1_games.py).

Stint possessions undercount wherever a team's stints are thin (no play-by-play, starters missing, duplicate
ESPN ids), and per-100 rates over them inflated: before 2024-25, 152 D-I box priors of 10+ (Stage 2 Q7,
2026-11-29). The box rates now divide by the team's D-I v D-I box possessions x 5 x the player's share of the
team's D-I v D-I player minutes.

Invariants:
- d1_team_box_possessions: team box possessions (FGA + 0.44 FTA + TOV - ORB; defense: the opponents') over
  final D-I v D-I games, and team player minutes in them;
- overlay_d1_box gives each row box_off_poss/box_def_poss = team possessions x 5 x minute share;
- extract_box_features divides the per-100 rates by them, whatever the stint possessions are; stint
  possessions still pick who is rated (< 1 skips) and dampen the on-off delta;
- rows without box possessions (injected backtest rows) divide by the stint possessions as before.
"""
from datetime import date

from django.test import SimpleTestCase, TestCase

from ncaa.analytics.player_value.bpr.box_bpr import extract_box_features
from ncaa.analytics.player_value.d1_games import d1_team_box_possessions, overlay_d1_box
from ncaa.models import Game, Player, PlayerGameStats, Season, Team, TeamGameStats, TeamSeasonMembership

Y = 2027


def row(**kw):
    base = {"player_id": 1, "team_id": 10, "gp": 20, "mpg": 30.0, "pts": 15.0, "ast": 3.0, "tov": 2.0,
            "stl": 1.0, "blk": 0.5, "pf": 2.0, "reb": 6.0, "oreb_pg": 2.0, "dreb_pg": 4.0, "fga_pg": 12.0,
            "fg3a_pg": 4.0, "fta_pg": 4.0, "ftm_pg": 3.0, "efg_pct": 0.5, "ts_pct": 0.55,
            "on_court_adj_em": 14.0}
    base.update(kw)
    return base


class ExtractTests(SimpleTestCase):
    def test_rates_divide_by_box_possessions_not_stint_possessions(self):
        r = row(box_off_poss=1000.0, box_def_poss=800.0)
        thin = extract_box_features([r], {1: 100.0}, {1: 100.0})[1]       # thin stints: 100 possessions
        full = extract_box_features([r], {1: 1000.0}, {1: 1000.0})[1]
        self.assertAlmostEqual(thin["off"][0], 15.0 * 20 / 1000.0 * 100)    # pts100 over box possessions
        self.assertAlmostEqual(thin["def"][0], 1.0 * 20 / 800.0 * 100)      # stl100 over box def possessions
        self.assertEqual(thin["off"][:7], full["off"][:7])                  # rates don't see the stints

    def test_stint_possessions_still_pick_and_dampen(self):
        r = row(box_off_poss=1000.0, box_def_poss=800.0)
        self.assertEqual(extract_box_features([r], {1: 0.5}, {1: 500.0}), {})     # no stints: not rated
        f = extract_box_features([r], {1: 500.0}, {1: 500.0}, team_adj_em_map={10: 10.0})[1]
        self.assertAlmostEqual(f["off"][16], 4.0 * (500 / 2000) ** 1.5)          # on-off delta damped by stints
        self.assertAlmostEqual(f["def"][10], f["off"][16])

    def test_rows_without_box_possessions_fall_back_to_stints(self):
        f = extract_box_features([row()], {1: 500.0}, {1: 400.0})[1]
        self.assertAlmostEqual(f["off"][0], 15.0 * 20 / 500.0 * 100)
        self.assertAlmostEqual(f["def"][0], 1.0 * 20 / 400.0 * 100)


class OverlayTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        season = Season.objects.create(year=Y, display_name="2026-27")
        cls.a, cls.b = (Team.objects.create(slug=s, name=s.upper(), is_d1=True) for s in ("a", "b"))
        cls.c = Team.objects.create(slug="c-nond1", name="C", is_d1=False)
        for t, d1 in ((cls.a, True), (cls.b, True), (cls.c, False)):
            TeamSeasonMembership.objects.create(season=season, team=t, is_d1=d1)
        ab = Game.objects.create(home_team=cls.a, away_team=cls.b, game_date=date(2026, 11, 20), season_year=Y,
                                 status="final", home_score=70, away_score=66, source="espn", source_game_id="ab")
        ac = Game.objects.create(home_team=cls.a, away_team=cls.c, game_date=date(2026, 11, 22), season_year=Y,
                                 status="final", home_score=110, away_score=50, source="espn", source_game_id="ac")
        # a: 60 FGA, 20 FTA, 10 TOV, 8 ORB -> 70.8; b: 55, 10, 12, 7 -> 64.4. The a-c game doesn't count.
        for g, t, o, fga, fta, tov, oreb in ((ab, cls.a, cls.b, 60, 20, 10, 8), (ab, cls.b, cls.a, 55, 10, 12, 7),
                                             (ac, cls.a, cls.c, 90, 30, 5, 20), (ac, cls.c, cls.a, 70, 5, 25, 3)):
            TeamGameStats.objects.create(game=g, team=t, opponent=o, home_away="H" if t == g.home_team else "A",
                                         fga=fga, fta=fta, tov=tov, oreb=oreb)
        # a's players: 40 + 40 + 40 + 40 + 30 + 10 = 200 minutes against b
        cls.players = []
        for i, m in enumerate((40, 40, 40, 40, 30, 10)):
            p = Player.objects.create(espn_athlete_id=f"a{i}", display_name=f"a {i}")
            cls.players.append(p)
            for g, mins in ((ab, m), (ac, 20)):
                PlayerGameStats.objects.create(player=p, game=g, team=cls.a, minutes=mins, points=10,
                                               fg_attempted=8, fg_made=4)

    def test_team_box_possessions_d1_games_only(self):
        poss, mins = d1_team_box_possessions(Y)
        self.assertAlmostEqual(poss[self.a.pk][0], 60 + 0.44 * 20 + 10 - 8)
        self.assertAlmostEqual(poss[self.a.pk][1], 55 + 0.44 * 10 + 12 - 7)
        self.assertEqual(mins[self.a.pk], 200)

    def test_overlay_gives_minute_share_of_team_box_possessions(self):
        p4 = self.players[4]                                              # 30 of the team's 200 minutes
        out = overlay_d1_box([{"player_id": p4.pk, "team_id": self.a.pk, "gp": 2, "mpg": 25.0}], year=Y)
        self.assertEqual((out[0]["gp"], out[0]["mpg"]), (1, 30.0))
        self.assertAlmostEqual(out[0]["box_off_poss"], 70.8 * 5 * 30 / 200)
        self.assertAlmostEqual(out[0]["box_def_poss"], 64.4 * 5 * 30 / 200)
