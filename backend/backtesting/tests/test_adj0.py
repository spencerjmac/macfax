import numpy as np
from django.test import SimpleTestCase

from backtesting.adj0 import buckets, pbp


class PossessionCountTests(SimpleTestCase):
    def test_runs_by_team_and_period(self):
        ev = [[1, "fga_miss", "A"], [1, "oreb", "A"], [1, "fgm2", "A"],      # A: one possession
              [1, "dreb", "B"], [1, "fga_miss", "B"],                         # B: one (the rebound belongs to B)
              [1, "dreb", "A"], [1, "tov", "A"],                              # A: one
              [2, "fgm3", "A"],                                               # new period: A again
              [2, "ftm", "B"], [2, "ftm", "B"]]
        c = pbp.count_possessions(ev)
        self.assertEqual(c["runs"], {"A": 3, "B": 1 + 1})
        self.assertEqual(c["fga"]["A"], 3)
        # formula from events, team A: fga 3 (miss, make, make) - oreb 1 + tov 1 = 3
        self.assertAlmostEqual(c["formula_from_events"]["A"], 3.0)

    def test_summarise_pooled_ratio(self):
        rows = [{"season": 2020, "game_id": 1, "ok": True, "box_fga": 60, "pbp_fga": 60, "box_poss": 68.0,
                 "pbp_formula": 68.0, "pbp_runs": 69},
                {"season": 2020, "game_id": 1, "ok": True, "box_fga": 58, "pbp_fga": 50, "box_poss": 70.0,
                 "pbp_formula": 60.0, "pbp_runs": 62},
                {"season": 2020, "game_id": 2, "ok": False}]
        s = pbp.summarise(rows)["all"]
        self.assertEqual(s["team_games"], 2)
        self.assertAlmostEqual(s["ratio"], 131 / 138)
        self.assertAlmostEqual(s["feed_complete_share"], 0.5)
        self.assertAlmostEqual(s["complete_diff_mean"], 1.0)


class MarginBucketTests(SimpleTestCase):
    def test_favourite_side_bias_and_buckets(self):
        # one forecaster, two games: forecast +12 (home favoured) actual +8; forecast -7 actual -9
        S = {2020: {"covered": np.array([True, True]), "act": np.array([8.0, -9.0])}}
        recs = {f: (np.array([12.0, -7.0]), np.array([0.8, 0.2])) for f in buckets.FORECASTERS}
        R = {"recs": {2020: recs}}
        out = buckets.by_margin(S, R, (2020,))
        b = {x["bin"]: x["model"] for x in out}
        # +12 vs +8: favourite overstated by 4; -7 vs -9: |m| 7, sign -1 * (-7 - -9) = -2 (understated by 2)
        self.assertAlmostEqual(b["10-15"]["bias_fav"], 4.0)
        self.assertAlmostEqual(b["5-10"]["bias_fav"], -2.0)
        self.assertEqual(b["0-5"]["n"], 0)
