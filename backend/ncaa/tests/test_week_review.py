"""Week in Review: team and player scores, the forecast-log record and the slide's checks (no network)."""

from datetime import date

from django.test import SimpleTestCase

from ncaa.analytics import week_review as wr
from ncaa.management.commands import render_week_in_review as cmd


def _model():
    """A toy box model: offense = points per 100 - 20, defense = steals per 100; ratios clipped to [0.4, 0.6]."""
    off = ["pts100", "efg_pct", "ts_pct", "on_off_adj_em_delta"]
    return {"off": {"features": off, "coef": [1.0, 10.0, 0.0, 5.0], "intercept": -25.0,
                    "mean": [20.0, 0.5, 0.55, 0.0], "lo": [0.0, 0.4, 0.4, -6.0], "hi": [99.0, 0.6, 0.7, 6.0]},
            "def": {"features": ["stl100"], "coef": [1.0], "intercept": 0.0, "mean": [2.0], "lo": [0.0],
                    "hi": [9.0]}}


def _line(**kw):
    base = {"minutes": 40.0, "points": 20, "fg_made": 8, "fg_attempted": 16, "fg3_made": 0, "fg3_attempted": 0,
            "ft_made": 4, "ft_attempted": 4, "offensive_rebounds": 1, "defensive_rebounds": 4, "assists": 3,
            "turnovers": 2, "steals": 2, "blocks": 0, "fouls": 2, "off_poss": 100.0, "def_poss": 100.0,
            "opp_adj_em": 0.0, "athlete_id": "1", "name": "A", "team": "t", "rebounds": 5}
    return {**base, **kw}


class TeamScoreTests(SimpleTestCase):
    def test_game_level_is_opponent_plus_capped_margin_per_100(self):
        self.assertAlmostEqual(wr.game_level(0, 70, "N", 12.0, 5.32), 12.0)
        self.assertAlmostEqual(wr.game_level(10, 100, "N", 0.0, 5.32), 30 * __import__("math").tanh(1 / 3))
        # home court removed: a home win by hca/2 is an even game
        self.assertAlmostEqual(wr.game_level(2.66, 70, "H", 5.0, 5.32), 5.0)
        self.assertAlmostEqual(wr.game_level(-2.66, 70, "A", 5.0, 5.32), 5.0)

    def test_soft_cap(self):
        self.assertAlmostEqual(wr.soft_cap(20), 17.5, delta=0.05)
        self.assertAlmostEqual(wr.soft_cap(30), 22.8, delta=0.1)
        self.assertLess(wr.soft_cap(50), 28.0)
        self.assertEqual(wr.soft_cap(-40), -wr.soft_cap(40))

    def test_team_table_minimum_games_and_winning_record(self):
        def g(level):
            return {"level": level}
        games = {"a": {"d1": [g(40), g(30)], "all": ["W", "L"]},       # best score, 1-1: not eligible
                 "b": {"d1": [g(30), g(20)], "all": ["W", "W", "L"]},  # 2-1 with a non-D-I win
                 "c": {"d1": [g(99)], "all": ["W"]}}                   # one D-I game: not listed
        rows = wr.team_table(games)
        self.assertEqual([r["slug"] for r in rows], ["a", "b"])
        self.assertFalse(rows[0]["eligible"])
        self.assertEqual(wr.pick_team(rows)["slug"], "b")
        self.assertEqual(rows[1]["key"]["level"], 30)
        self.assertIsNone(wr.pick_team([rows[0]]))


class PlayerScoreTests(SimpleTestCase):
    def test_ratio_inputs_clip_counting_inputs_do_not_and_stint_inputs_are_zero(self):
        inputs = wr.box_inputs(_line(points=60, fg_made=16, fg_attempted=16, ft_attempted=0, ft_made=0), _model())
        self.assertEqual(inputs["off"]["pts100"], 60.0)
        self.assertEqual(inputs["off"]["efg_pct"], 0.6)
        self.assertEqual(inputs["off"]["on_off_adj_em_delta"], 0.0)

    def test_no_shots_uses_the_training_mean(self):
        inputs = wr.box_inputs(_line(fg_made=0, fg_attempted=0, points=0, ft_made=0, ft_attempted=0), _model())
        self.assertEqual(inputs["off"]["efg_pct"], 0.5)

    def test_impact_is_centred_and_scaled_by_possessions(self):
        games = [_line(athlete_id="1", points=30), _line(athlete_id="1", points=30, off_poss=50.0, def_poss=50.0,
                                                          minutes=20.0),
                 _line(athlete_id="2", name="B", points=10), _line(athlete_id="2", name="B", points=10),
                 _line(athlete_id="3", name="C", points=20)]
        rows, centre = wr.player_table(games, _model())
        self.assertEqual([r["name"] for r in rows], ["A", "B"])  # C has one game
        total = sum(g["minutes"] for g in games)
        self.assertAlmostEqual(sum((g["o"] + g["d"]) * g["minutes"] for g in games) / total, 0.0)
        a = rows[0]["games"]
        self.assertAlmostEqual(a[1]["impact"], (a[1]["o"] + a[1]["d"]) * 0.5)
        self.assertEqual(rows[0]["points"], 30)
        self.assertEqual(rows[0]["fg_attempted"], 32)


class CommandTests(SimpleTestCase):
    def test_model_record_from_the_weekly_log(self):
        weekly = {"weeks": [{"week_start": "2026-11-23", "games": 349, "winner_accuracy": 0.702, "spread_mae": 8.91}]}
        self.assertEqual(cmd.model_record(weekly, date(2026, 11, 23)), (245, 104, 8.91))
        self.assertIsNone(cmd.model_record(weekly, date(2026, 11, 30)))
        self.assertIsNone(cmd.model_record({"weeks": []}, date(2026, 11, 23)))

    def test_week_team_games(self):
        ratings = {"a": {"team_name": "A", "rank": 1, "adj_em": 20.0}, "b": {"team_name": "B", "rank": 2, "adj_em": 10.0}}
        log = lambda opp, day, res, margin, d1=True, site="H": {  # noqa: E731
            "game_date": day, "opponent_slug": opp, "opponent_is_d1": d1, "home_away": site, "result": res,
            "pts": 70 + max(margin, 0), "margin": margin, "poss_team": 70.0, "poss_game": 70.0}
        logs = {"a": {"game_log": [log("b", "2026-11-24", "W", 10), log("x", "2026-11-25", "W", 30, d1=False),
                                   log("b", "2026-12-01", "W", 5)]},
                "b": {"game_log": [log("a", "2026-11-24", "L", -10, site="A")]}}
        teams, pairs = cmd.week_team_games(logs, ratings, date(2026, 11, 23), date(2026, 11, 29), 5.32)
        self.assertEqual(teams["a"]["all"], ["W", "W"])
        self.assertEqual(len(teams["a"]["d1"]), 1)
        self.assertEqual(len(pairs), 1)
        self.assertEqual(set(next(iter(pairs.values()))), {"a", "b"})

    def test_labels_and_text(self):
        game = {"result": "W", "pts": 84, "opp_pts": 64, "site": "N", "opp": "Tennessee"}
        self.assertEqual(cmd.key_result_label(game), "W 84-64 vs Tennessee (neutral)")
        self.assertEqual(cmd.key_result_label({**game, "site": "A", "result": "L", "pts": 70, "opp_pts": 71}),
                         "L 70-71 at Tennessee")
        team = {"name": "Louisville", "wins": 4, "losses": 0, "key": game}
        player = {"name": "Jake Hall", "team_name": "New Mexico", "n": 2, "points": 37.0, "rebounds": 2.0,
                  "assists": 3.0, "fg_made": 24, "fg_attempted": 35}
        text = cmd.slide_text(date(2026, 11, 23), date(2026, 11, 29), team, player, None)
        self.assertIn(("range", "November 23–29, 2026"), text)
        self.assertIn(("stat", "68.6"), text)
        self.assertNotIn(("label", "The model this week"), text)
        with_record = cmd.slide_text(date(2026, 11, 23), date(2026, 11, 29), team, player, (245, 104, 8.91))
        self.assertIn(("figure", "245-104"), with_record)
        self.assertIn(("figure", "8.9"), with_record)

    def test_check_result(self):
        expected = [("title", cmd.TITLE)]
        good = {"logos": 2, "broken": 0, "overflow": [], "tall": False, "font": True, "text": [["title", cmd.TITLE]]}
        self.assertEqual(cmd.check_result(good, expected), [])
        bad = {**good, "broken": 1, "overflow": ["x"], "tall": True, "font": False, "text": []}
        self.assertEqual(len(cmd.check_result(bad, expected)), 5)
