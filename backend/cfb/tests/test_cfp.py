import numpy as np
from django.test import SimpleTestCase

from cfb.cfp import PointsModel, fit_points, load_bracket, project_game, run_bracket, validate_bracket


def flat_points(teams):
    return PointsModel(mu=25.0, eta=0.0, off={t: 0.0 for t in teams}, dfn={t: 0.0 for t in teams})


class BracketConfigTests(SimpleTestCase):
    def test_2026_config_is_valid(self):
        cfg = load_bracket(2026)
        self.assertEqual(validate_bracket(cfg), [])
        self.assertEqual(len(cfg["seeds"]), 12)
        self.assertEqual(len(cfg["games"]), 11)

    def test_bad_reference_is_caught(self):
        cfg = load_bracket(2026)
        cfg["games"][4]["away"] = "winner:QF-ROSE"
        self.assertTrue(validate_bracket(cfg))


class ProjectionTests(SimpleTestCase):
    def test_campus_hfa_and_neutral(self):
        pts = flat_points([1, 2])
        rating = {1: 10.0, 2: 8.0}
        self.assertEqual(project_game(1, 2, False, rating, 3.5, pts)["margin_home"], 5.5)
        self.assertEqual(project_game(1, 2, True, rating, 3.5, pts)["margin_home"], 2.0)

    def test_score_agrees_with_margin_and_never_ties(self):
        pts = flat_points([1, 2])
        p = project_game(1, 2, True, {1: 0.4, 2: 0.0}, 3.5, pts)
        self.assertAlmostEqual(p["score_home"] - p["score_away"], 0.4, places=1)
        self.assertGreater(p["score_home_int"], p["score_away_int"])
        self.assertNotIn("prob", " ".join(p))

    def test_bracket_picks_by_margin_and_honours_results(self):
        cfg = load_bracket(2026)
        seeds = {int(k): v for k, v in cfg["seeds"].items()}
        rating = {t: -float(s) for s, t in seeds.items()}  # better seed, better rating
        out = run_bracket(cfg, rating, 3.0, flat_points(seeds.values()))
        self.assertEqual(out[-1]["advances"], seeds[1])
        upset = run_bracket(cfg, rating, 3.0, flat_points(seeds.values()), results={401874295: seeds[9]})
        self.assertEqual(upset[0]["advances"], seeds[9])
        self.assertEqual(upset[4]["away"], seeds[9])


class PointsModelTests(SimpleTestCase):
    def test_recovers_offense_and_defense(self):
        rng = np.random.default_rng(0)
        off = {1: 7.0, 2: 0.0, 3: -7.0, 4: 0.0}
        dfn = {1: 0.0, 2: 5.0, 3: 0.0, 4: -5.0}
        games = []
        for _ in range(400):
            h, a = rng.choice(4, 2, replace=False) + 1
            games.append({"home_id": int(h), "away_id": int(a), "is_neutral": False,
                          "home_points": 28 + off[h] - dfn[a] + 1.5, "away_points": 28 + off[a] - dfn[h] - 1.5})
        m = fit_points(games, set(), lam=0.01, lam_fcs=1.0)
        self.assertAlmostEqual(m.eta, 1.5, places=2)
        self.assertAlmostEqual(m.points(1, 2, 0) - m.points(3, 2, 0), 14.0, places=1)
        self.assertAlmostEqual(m.total(1, 2, False), 56 + 7 - 5, places=1)
