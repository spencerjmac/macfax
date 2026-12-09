"""
L1 v0 invariants:
- No look-ahead: an eval game's prediction does not change when any game dated on or after its day changes.
- On noiseless synthetic games with a weak prior, the fit recovers true rating gaps and home field.
- Final ratings are centred (FBS mean 0) and the FCS level is reported relative to it.
"""

from datetime import datetime, timedelta, timezone

import numpy as np
from django.test import SimpleTestCase

from cfb.l1 import build_season, final_ratings, predict_eval, run_chain, solve_season

P = {"cap": 100.0, "lam": 1e-3, "kappa": 0.0, "lam_fcs": 1e-3}


def games(true, n_rounds=8, hfa=3.0, fcs=()):
    rng = np.random.default_rng(1)
    teams = list(true)
    out, gid = [], 1
    start = datetime(2025, 9, 1, 18, tzinfo=timezone.utc)
    for r in range(n_rounds):
        order = rng.permutation(teams)
        for h, a in zip(order[::2], order[1::2]):
            neutral = (gid % 5 == 0)
            margin = true[h] - true[a] + (0 if neutral else hfa)
            out.append({"espn_id": gid, "home_id": int(h), "away_id": int(a), "is_neutral": neutral,
                        "home_level": "fcs" if h in fcs else "fbs", "away_level": "fcs" if a in fcs else "fbs",
                        "home_points": 100 + margin, "away_points": 100, "start_date": start + timedelta(days=7 * r),
                        "week": r + 1, "season_type": "regular", "is_conference_title": False})
            gid += 1
    return out


class L1Tests(SimpleTestCase):
    true = {1: 10.0, 2: 4.0, 3: 0.0, 4: -3.0, 5: -5.0, 6: -6.0}

    def test_recovers_gaps_and_hfa(self):
        s = build_season(2025, games(self.true))
        ratings, hfa, _ = final_ratings(s, solve_season(s, P, {}))
        self.assertAlmostEqual(hfa, 3.0, places=2)
        self.assertAlmostEqual(ratings[1] - ratings[6], 16.0, places=2)
        self.assertAlmostEqual(np.mean(list(ratings.values())), 0.0, places=6)

    def test_no_look_ahead(self):
        g = games(self.true)
        pred = lambda x: x["week"] >= 6  # noqa: E731
        base = build_season(2025, g, pred)
        p0, _ = predict_eval(base, solve_season(base, P, {}))
        weeks = np.array([base.games[r]["week"] for r in base.eval_rows])
        # Changing week 7's results leaves the week 6 and 7 predictions alone and moves week 8's
        changed = [dict(x, home_points=x["home_points"] + 40) if x["week"] == 7 else x for x in g]
        s1 = build_season(2025, changed, pred)
        p1, _ = predict_eval(s1, solve_season(s1, P, {}))
        np.testing.assert_allclose(p0[weeks <= 7], p1[weeks <= 7])
        self.assertGreater(np.abs(p1[weeks == 8] - p0[weeks == 8]).max(), 0.1)

    def test_fcs_level_relative_to_fbs(self):
        true = {**self.true, 7: -30.0, 8: -30.0}
        s = build_season(2025, games(true, n_rounds=12, fcs=(7, 8)))
        ratings, _, fcs = final_ratings(s, solve_season(s, P, {}))
        fbs_mean = np.mean([v for k, v in true.items() if k not in (7, 8)])
        self.assertAlmostEqual(fcs, -30.0 - fbs_mean, delta=0.05)
        self.assertAlmostEqual(np.mean([ratings[t] for t in self.true]), 0.0, places=6)

    def test_chain_prior_used(self):
        """With a heavy prior and one game each, season 2 stays near season 1's final ratings (kappa 1) or near 0
        (kappa 0)."""
        a = build_season(2024, games(self.true))
        b = build_season(2025, games(self.true)[:3])
        heavy = dict(P, lam=50.0)
        kept = run_chain([a, b], dict(heavy, kappa=1.0))
        dropped = run_chain([a, b], dict(heavy, kappa=0.0))
        prev = kept[2024]["ratings"]
        self.assertLess(max(abs(kept[2025]["ratings"][t] - prev[t]) for t in prev), 0.5)
        self.assertLess(max(abs(v) for v in dropped[2025]["ratings"].values()), 0.5)
        self.assertGreater(prev[1] - prev[6], 1.0)
