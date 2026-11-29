"""
MPR's box rates cover the same games as their stint-possession denominators (2026-11-29).

The box model's per-100 rates divide a player's box totals by his stint possessions. Box totals counted every
D-I v D-I game while stints exist only where ESPN has play-by-play, so a team whose play-by-play was missing
for most games (2019-20 Quinnipiac: 66 stint possessions over 30 games) got box rates many times too high and
box priors of 12-22.

Invariants:
- d1_box_lines(stint_games_only=True): only games where the player has stints for that team; default unchanged;
- overlay_d1_box(stint_games_only=True): box columns from those games, rows with no stint game dropped, and with
  replace_poss the possessions are those same games' stint possessions;
- extract_box_features' per-100 rates are then box totals over the stint games / their possessions;
- the pipeline's training rows (_d1_only) use the stint games.
"""
from datetime import date

from django.test import TestCase

from ncaa.analytics.player_value.bpr.box_bpr import extract_box_features
from ncaa.analytics.player_value.bpr.pipeline import _d1_only
from ncaa.analytics.player_value.d1_games import d1_box_lines, overlay_d1_box
from ncaa.models import (Game, Player, PlayerGameStats, PlayerGameStint, Season, Team,
                         TeamSeasonMembership)

Y = 2027
N_STINT_GAMES, N_NO_PBP_GAMES = 6, 3
POSS_PER_GAME = 60 + 0.44 * 20 + 10 - 8          # stint box: FGA + 0.44 FTA + TOV - ORB
DEF_POSS_PER_GAME = 60 + 0.44 * 15 + 12 - 7


def stint(player, team, game):
    box = {"team_fgm": 30, "team_fga": 60, "team_fg3m": 8, "team_fta": 20, "team_tov": 10, "team_oreb": 8,
           "team_dreb": 25, "opp_fgm": 25, "opp_fga": 60, "opp_fg3m": 6, "opp_fta": 15, "opp_tov": 12,
           "opp_oreb": 7, "opp_dreb": 24}
    return PlayerGameStint(player=player, team=team, game=game, stint_index=0, period=1, clock_start_secs=1200,
                           clock_end_secs=0, secs_on=1200, pts_scored=70, pts_allowed=66, plus_minus=4, **box)


def box(player, team, game, pts):
    return PlayerGameStats(player=player, game=game, team=team, starter=True, minutes=30, points=pts,
                           fg_made=pts // 2, fg_attempted=pts, fg3_made=0, fg3_attempted=2, ft_made=0,
                           ft_attempted=2, rebounds=6, offensive_rebounds=2, defensive_rebounds=4, assists=3,
                           turnovers=2, steals=1, blocks=1, fouls=2)


class BoxRatesOverStintGamesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.season = Season.objects.create(year=Y, display_name="2026-27")
        cls.a, cls.b = (Team.objects.create(slug=s, name=s.upper(), is_d1=True) for s in ("a", "b"))
        for t in (cls.a, cls.b):
            TeamSeasonMembership.objects.create(season=cls.season, team=t, is_d1=True)
        cls.games = [Game.objects.create(home_team=cls.a, away_team=cls.b, game_date=date(2026, 11, 10 + i),
                                         season_year=Y, status="final", home_score=70, away_score=66,
                                         source="espn", source_game_id=f"g{i}")
                     for i in range(N_STINT_GAMES + N_NO_PBP_GAMES)]
        cls.p = Player.objects.create(espn_athlete_id="p", display_name="P")            # stints in 6 of 9 games
        cls.no_pbp = Player.objects.create(espn_athlete_id="q", display_name="Q")       # box rows, no stints
        stints, rows = [], []
        for i, g in enumerate(cls.games):
            has_pbp = i < N_STINT_GAMES
            if has_pbp:
                stints.append(stint(cls.p, cls.a, g))
            rows.append(box(cls.p, cls.a, g, 10 if has_pbp else 30))   # 30 a game where there is no play-by-play
            rows.append(box(cls.no_pbp, cls.a, g, 12))
        PlayerGameStint.objects.bulk_create(stints)
        PlayerGameStats.objects.bulk_create(rows)

    def test_box_lines_stint_games_only(self):
        every = d1_box_lines(Y)[(self.p.pk, self.a.pk)]
        self.assertEqual(every["gp"], 9)
        self.assertAlmostEqual(every["pts"], (6 * 10 + 3 * 30) / 9, places=2)
        lines = d1_box_lines(Y, stint_games_only=True)
        line = lines[(self.p.pk, self.a.pk)]
        self.assertEqual((line["gp"], line["pts"], line["mpg"]), (6, 10.0, 30.0))
        self.assertNotIn((self.no_pbp.pk, self.a.pk), lines)          # no stint game: no line

    def test_overlay_box_and_possessions_cover_the_same_games(self):
        rows = [{"player_id": self.p.pk, "team_id": self.a.pk, "gp": 9, "mpg": 30.0, "pts": 16.67,
                 "off_poss": 1.0, "def_poss": 1.0},
                {"player_id": self.no_pbp.pk, "team_id": self.a.pk, "gp": 9, "mpg": 30.0, "pts": 12.0,
                 "off_poss": 1.0, "def_poss": 1.0}]
        out = overlay_d1_box(rows, year=Y, replace_poss=True, stint_games_only=True)
        self.assertEqual([r["player_id"] for r in out], [self.p.pk])
        self.assertEqual((out[0]["gp"], out[0]["pts"]), (6, 10.0))
        self.assertAlmostEqual(out[0]["off_poss"], N_STINT_GAMES * POSS_PER_GAME)
        self.assertAlmostEqual(out[0]["def_poss"], N_STINT_GAMES * DEF_POSS_PER_GAME)
        self.assertEqual(len(overlay_d1_box(rows, year=Y)), 2)       # default: every D-I v D-I game

    def test_per100_rates_use_matching_games(self):
        rows = overlay_d1_box([{"player_id": self.p.pk, "team_id": self.a.pk}], year=Y, stint_games_only=True)
        off = N_STINT_GAMES * POSS_PER_GAME
        feats = extract_box_features(rows, {self.p.pk: off}, {self.p.pk: N_STINT_GAMES * DEF_POSS_PER_GAME})
        self.assertAlmostEqual(feats[self.p.pk]["off"][0], 6 * 10 / off * 100, places=6)   # pts per 100
        every = overlay_d1_box([{"player_id": self.p.pk, "team_id": self.a.pk}], year=Y)
        inflated = extract_box_features(every, {self.p.pk: off}, {self.p.pk: off})[self.p.pk]["off"][0]
        self.assertGreater(inflated, 2 * feats[self.p.pk]["off"][0])   # what every-game totals gave

    def test_training_rows_use_stint_games(self):
        rows = [{"player_id": self.p.pk, "team_id": self.a.pk, "season__year": Y, "gp": 9, "pts": 16.67,
                 "off_poss": 999.0, "def_poss": 999.0}]
        out = _d1_only(rows)
        self.assertEqual(len(out), 1)                                 # 6 x 70.8 possessions >= 200
        self.assertEqual((out[0]["gp"], out[0]["pts"]), (6, 10.0))
        self.assertAlmostEqual(out[0]["off_poss"], N_STINT_GAMES * POSS_PER_GAME)
