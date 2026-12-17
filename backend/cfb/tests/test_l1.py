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

    # ── CR-3a: HFA prior (research options; the defaults leave v0 untouched) ──

    def _season(self, hfa=3.0, pred=lambda x: x["week"] >= 2):  # noqa: E731
        return build_season(2025, games(self.true, hfa=hfa), pred)

    def test_hfa_default_and_k_zero_are_the_free_fit(self):
        s = self._season()
        free = solve_season(s, P, {})["beta"]
        np.testing.assert_allclose(solve_season(s, P, {}, 7.0, None)["beta"], free)
        np.testing.assert_allclose(solve_season(s, P, {}, 7.0, 0.0)["beta"], free)
        np.testing.assert_allclose(solve_season(s, P, {}, None, 100.0)["beta"], free)

    def test_hfa_held_and_shrunk(self):
        s = self._season(hfa=3.0)
        free = solve_season(s, P, {})
        held = solve_season(s, P, {}, 6.0, np.inf)["beta"]
        np.testing.assert_allclose(held[:, 0], 6.0)
        n = s.G[:, 0, 0]
        shr = solve_season(s, P, {}, 6.0, 50.0)
        np.testing.assert_allclose(shr["beta"][:, 0], (n * free["beta"][:, 0] + 50.0 * 6.0) / (n + 50.0))
        # the free HFA is still reported, unshrunk
        np.testing.assert_allclose(shr["hfa_free"], free["beta"][:, 0])
        # a very large k is the held limit
        np.testing.assert_allclose(solve_season(s, P, {}, 6.0, 1e12)["beta"][:, 0], 6.0, atol=1e-6)

    def test_hfa_fixed_at_truth_recovers_ratings(self):
        s = self._season(hfa=3.0)
        beta = solve_season(s, P, {}, 3.0, np.inf)["beta"][-1]
        ratings, _, _ = final_ratings(s, {"beta": beta[None, :]})
        self.assertAlmostEqual(ratings[1] - ratings[6], 16.0, places=2)

    def test_hfa_prior_comes_from_earlier_seasons_only(self):
        a = build_season(2024, games(self.true, hfa=5.0))
        b = build_season(2025, games(self.true, hfa=1.0), lambda x: True)
        out = run_chain([a, b], P, hfa_mode="last", hfa_k=np.inf)
        self.assertAlmostEqual(out[2024]["hfa_free_final"], 5.0, places=2)
        self.assertIsNone(out[2024]["hfa_prior"])
        self.assertAlmostEqual(out[2025]["hfa_prior"], 5.0, places=2)
        np.testing.assert_allclose(out[2025]["hfa_eval"], out[2025]["hfa_prior"])
        # changing the later season does not change the prior it was given
        c = build_season(2025, games(self.true, hfa=9.0), lambda x: True)
        self.assertAlmostEqual(run_chain([a, c], P, hfa_mode="last", hfa_k=np.inf)[2025]["hfa_prior"],
                               out[2025]["hfa_prior"])
        # mean of the last three
        z = [build_season(y, games(self.true, hfa=h)) for y, h in ((2021, 2.0), (2022, 4.0), (2023, 6.0), (2024, 8.0))]
        m = run_chain(z + [b], P, hfa_mode="mean3", hfa_k=10.0)
        self.assertAlmostEqual(m[2025]["hfa_prior"], (4.0 + 6.0 + 8.0) / 3, places=2)
        self.assertAlmostEqual(m[2022]["hfa_prior"], 2.0, places=2)

    # ── CR-3c: FCS options (research only; the defaults leave v0 untouched) ──

    def _fcs_true(self):
        return {**self.true, 7: -30.0, 8: -26.0}

    def _fcs_season(self, pred=lambda x: x["week"] >= 2):  # noqa: E731
        return build_season(2025, games(self._fcs_true(), n_rounds=12, fcs=(7, 8)), pred)

    def test_fcs_options_off_are_the_free_fit(self):
        s = self._fcs_season()
        free = solve_season(s, P, {})["beta"]
        np.testing.assert_allclose(solve_season(s, P, {}, None, None, None)["beta"], free)
        np.testing.assert_allclose(solve_season(s, P, {}, None, None, {})["beta"], free)
        np.testing.assert_allclose(solve_season(s, P, {}, None, None, {"weight": 1.0})["beta"], free)

    def test_fcs_level_held_and_shrunk(self):
        s = self._fcs_season()
        sol = solve_season(s, P, {}, None, None, {"level_prior": -20.0, "level_k": 50.0})
        # the shrink formula, with the free level still reported
        m = np.concatenate([[0.0], np.cumsum(np.abs(s._X[:, 1]))])[s.cuts]
        np.testing.assert_allclose(sol["lvl_target"], (m * sol["lvl_free"] + 50 * -20.0) / (m + 50))
        held = solve_season(s, P, {}, None, None, {"level_prior": -20.0, "level_k": np.inf})
        np.testing.assert_allclose(held["lvl_target"], -20.0)
        fm = solve_season(s, P, {})["beta"][:, 2:][:, ~s.is_fcs].mean(axis=1)     # the free fit's FBS mean
        np.testing.assert_allclose(held["beta"][:, 1] - fm, -20.0, atol=1e-6)
        self.assertGreater(abs(held["lvl_free"][-1] + 20.0), 1.0)      # the data say otherwise
        # shrinking is between the free level and the prior at the final cutoff
        shr = solve_season(s, P, {}, None, None, {"level_prior": -20.0, "level_k": 10.0})["lvl_target"][-1]
        lo, hi = sorted([held["lvl_free"][-1], -20.0])
        self.assertTrue(lo - 0.5 < shr < hi + 0.5)

    def test_fcs_pooled_zero_deviations(self):
        s = self._fcs_season()
        sol = solve_season(s, P, {}, None, None, {"level_prior": -25.0, "level_k": np.inf, "pooled": True})
        np.testing.assert_allclose(sol["beta"][:, 2:][:, s.is_fcs], 0.0)

    def test_fcs_team_prior_and_weight(self):
        s = self._fcs_season()
        heavy = dict(P, lam_fcs=1e6)
        t7 = s.team_ids.index(7)
        sol = solve_season(s, dict(heavy, kappa=1.0), {}, None, None, {"team_prior": {7: 4.0}})
        self.assertAlmostEqual(sol["beta"][-1][2 + t7], 4.0, places=2)
        # weight ~0: FBS ratings equal those from a fit without the FCS games
        g = games(self._fcs_true(), n_rounds=12, fcs=(7, 8))
        only_fbs = [x for x in g if x["home_level"] == "fbs" and x["away_level"] == "fbs"]
        a = build_season(2025, only_fbs)
        ra, _, _ = final_ratings(a, solve_season(a, P, {}))
        b = build_season(2025, g)
        rb, _, _ = final_ratings(b, solve_season(b, P, {}, None, None, {"weight": 1e-9}))
        for t in self.true:
            self.assertAlmostEqual(ra[t], rb[t], places=3)

    def test_fcs_prior_comes_from_earlier_seasons_only(self):
        a = build_season(2024, games(self._fcs_true(), n_rounds=12, fcs=(7, 8)))
        b = build_season(2025, games({**self._fcs_true(), 7: -10.0, 8: -10.0}, n_rounds=12, fcs=(7, 8)), lambda x: True)
        out = run_chain([a, b], P, fcs_mode="last", fcs_k=np.inf)
        self.assertIsNone(out[2024]["lvl_prior"])
        self.assertAlmostEqual(out[2025]["lvl_prior"], out[2024]["lvl_free_final"])
        c = build_season(2025, games({**self._fcs_true(), 7: -50.0, 8: -50.0}, n_rounds=12, fcs=(7, 8)), lambda x: True)
        self.assertAlmostEqual(run_chain([a, c], P, fcs_mode="last", fcs_k=np.inf)[2025]["lvl_prior"], out[2025]["lvl_prior"])
        np.testing.assert_allclose(out[2025]["lvl_target"], out[2025]["lvl_prior"], atol=1e-6)
