import math
from datetime import date

import numpy as np
from django.test import SimpleTestCase

from api.matchup_engine import forecast_game_unrounded
from backtesting.walkforward import evaluate as we
from backtesting.walkforward import run as wr
from backtesting.walkforward.solver import SeasonData, SolveInputs, date_averages, nat_avg_asof, solve
from ncaa.analytics.hca import blend_hca


class ForecastTests(SimpleTestCase):
    def test_vectorised_forecast_equals_production(self):
        rng = np.random.default_rng(1)
        for _ in range(200):
            oh, dh, oa, da = rng.uniform(90, 125, 4)
            th, ta = rng.uniform(60, 75, 2)
            avg, hca, sigma = rng.uniform(100, 110), rng.uniform(0, 5), rng.uniform(9, 12)
            neutral = bool(rng.integers(2))
            ref = forecast_game_unrounded(oh, dh, oh - dh, th, oa, da, oa - da, ta, avg, hca, sigma,
                                          site="neutral" if neutral else "home")
            m0, tot = wr.neutral_forecast(np.array([oh]), np.array([dh]), np.array([th]), np.array([oa]),
                                          np.array([da]), np.array([ta]), avg)
            margin = m0[0] + (0 if neutral else hca)
            self.assertAlmostEqual(margin, ref["margin"], places=10)
            self.assertAlmostEqual(tot[0], ref["total"], places=10)
            from scipy.stats import norm
            self.assertAlmostEqual(norm.cdf(margin / sigma), ref["prob_a"], places=10)

    def test_blend_matches_hca_module(self):
        cur, n = np.array([4.0, 3.0, 0.0]), np.array([100, 2500, 0])
        for pg in (0.0, 450.0, 1800.0, 7200.0):
            out = wr.blend(cur, n, 3.5, pg)
            self.assertAlmostEqual(out[0], blend_hca(4.0, 100, 3.5, pg) if 100 + pg else 3.5)
            self.assertAlmostEqual(out[1], blend_hca(3.0, 2500, 3.5, pg))
            self.assertEqual(out[2], 3.5)          # no home game yet: the prior
        np.testing.assert_array_equal(wr.blend(cur, n, 3.5, math.inf), [3.5, 3.5, 3.5])


class CompareTests(SimpleTestCase):
    def _rec(self, year, model, other, act):
        act = np.array(act, float)
        return {"year": year, "actual": act, "model": np.array(model, float), "model_p": np.full(len(act), 0.5),
                "last": np.array(other, float), "last_p": np.full(len(act), 0.5)}

    def test_paired_and_block_se(self):
        recs = [self._rec(1, [1, 2, 3], [2, 2, 5], [0, 0, 0]), self._rec(2, [1, 1], [1, 3], [0, 0])]
        c = we.compare(recs, "last", "mae")
        d = np.array([-1, 0, -2, 0, -2], float)
        self.assertAlmostEqual(c["delta"], d.mean())
        self.assertAlmostEqual(c["se_game"], d.std(ddof=1) / math.sqrt(5))
        per = [(3, -1.0), (2, -1.0)]
        block = math.sqrt(2) * math.sqrt(sum(n * n * (m - d.mean()) ** 2 for n, m in per)) / 5
        self.assertAlmostEqual(c["se_block"], block)
        self.assertEqual(c["season_wins"], 2)

    def test_nan_rows_are_left_out(self):
        recs = [self._rec(1, [1, 2], [np.nan, 4], [0, 0])]
        c = we.compare(recs, "last", "mae")
        self.assertEqual(c["n"], 1)
        self.assertAlmostEqual(c["delta"], -2.0)


class SolverRecencyPathTests(SimpleTestCase):
    def _season(self, with_index: bool) -> SeasonData:
        rng = np.random.default_rng(3)
        rows = []
        gid = 0
        for day in range(30):
            for _ in range(3):
                h, a = rng.choice(6, 2, replace=False)
                gid += 1
                for t, o, ha in ((h, a, "H"), (a, h, "A")):
                    rows.append((738000 + day, gid, t, o, ha))
        n = len(rows)
        fga = rng.uniform(50, 65, n); oreb = rng.uniform(5, 15, n); tov = rng.uniform(8, 16, n)
        fta = rng.uniform(10, 25, n); pts = rng.uniform(55, 90, n)
        opp_ix = [i + 1 if i % 2 == 0 else i - 1 for i in range(n)]
        poss = fga - oreb + tov + 0.44 * fta
        games = np.array([r[1] for r in rows])
        all_ids = np.unique(games)
        return SeasonData(
            year=2000, team_ids=np.arange(6), team_elev=np.zeros(6), date=np.array([r[0] for r in rows]),
            game=games, team=np.array([r[2] for r in rows]), opp=np.array([r[3] for r in rows]),
            fga=fga, oreb=oreb, tov=tov, fta=fta, pts=pts, opp_pts=pts[opp_ix], opp_fga=fga[opp_ix],
            opp_poss=poss[opp_ix], minutes=np.full(n, 40.0), home_away=np.array([r[4] for r in rows]),
            neutral=np.zeros(n, bool), game_elev=np.zeros(n), opp_elev=np.zeros(n), all_game_ids=all_ids,
            all_game_dates=np.array([rows[2 * (g - 1)][0] for g in all_ids]),
            row_gidx=np.searchsorted(all_ids, games) if with_index else None)

    def test_index_path_equals_lookup_path(self):
        x = SolveInputs(avg_ortg=105, avg_pace=68, shrink_floor=150, shrink_ceiling=300, shrink_decay=6.25,
                        recency_lambda=0.01)
        for cutoff in (date.fromordinal(738010), date.fromordinal(738040)):
            a = solve(self._season(True), cutoff, x)
            b = solve(self._season(False), cutoff, x)
            np.testing.assert_allclose(a.aor, b.aor, atol=1e-12)
            np.testing.assert_allclose(a.adr, b.adr, atol=1e-12)
            self.assertEqual(a.iterations, b.iterations)


class SolverP1OptionsTests(SolverRecencyPathTests):
    """The P1 prior options (N1_P1_prior.md) reduce to the production arithmetic where they should."""

    def _x(self, **kw):
        base = dict(avg_ortg=105.3, avg_pace=68.2, shrink_floor=150.0, shrink_ceiling=300.0, shrink_decay=6.25,
                    recency_lambda=0.004)          # floats: the production prior fills np.full(..., avg_ortg)
        base.update(kw)
        return SolveInputs(**base)

    def _same(self, a, b):
        np.testing.assert_allclose(a.aor, b.aor, atol=1e-10)
        np.testing.assert_allclose(a.adr, b.adr, atol=1e-10)
        np.testing.assert_allclose(a.pace, b.pace, atol=1e-10)

    def test_zero_deviations_equal_flat(self):
        d = self._season(True)
        for cutoff in (date.fromordinal(738005), date.fromordinal(738040)):
            self._same(solve(d, cutoff, self._x()), solve(d, cutoff, self._x(target_dev=np.zeros((6, 3)))))
            self._same(solve(d, cutoff, self._x()),
                       solve(d, cutoff, self._x(target_dev=np.full((6, 3), np.nan), target_fade=30.0)))

    def test_faded_deviations_equal_projection_prior(self):
        d = self._season(True)
        rng = np.random.default_rng(5)
        dev = np.column_stack([rng.normal(0, 6, 6), rng.normal(0, 6, 6), np.zeros(6)])
        prior = {i: (105.3 + dev[i, 0], 105.3 + dev[i, 1]) for i in range(6)}
        for cutoff in (date.fromordinal(738003), date.fromordinal(738020), date.fromordinal(738040)):
            a = solve(d, cutoff, self._x(prior=prior, prior_decay_games=30.0))
            b = solve(d, cutoff, self._x(target_dev=dev, target_fade=30.0))
            self._same(a, b)

    def test_constant_games_k_equals_fixed_possession_k(self):
        d = self._season(True)
        dev = np.random.default_rng(6).normal(0, 4, (6, 3))
        for cutoff in (date.fromordinal(738004), date.fromordinal(738040)):
            a = solve(d, cutoff, self._x(shrink_floor=3 * 68.2, shrink_ceiling=3 * 68.2, target_dev=dev))
            b = solve(d, cutoff, self._x(target_dev=dev, k_games=(3.0, math.inf, 0.0)))
            c = solve(d, cutoff, self._x(target_dev=dev, k_games=(1.0, 10.0, 3.0)))   # floor 3 >= K0: constant 3
            self._same(a, b)
            self._same(a, c)

    def test_k_decays_to_floor(self):
        d = self._season(True)
        cutoff = date.fromordinal(738040)                      # every team has well over 5 games
        dev = np.random.default_rng(7).normal(0, 4, (6, 3))
        a = solve(d, cutoff, self._x(target_dev=dev, k_games=(8.0, 5.0, 1.0)))
        b = solve(d, cutoff, self._x(shrink_floor=68.2, shrink_ceiling=68.2, target_dev=dev))
        self._same(a, b)


class SolverP2aDateAverageTests(SolverP1OptionsTests):
    """The P2a per-date national average (N1_P2a_natavg.md) reduces to the production solve where it should."""

    def test_constant_date_average_equals_production(self):
        d = self._season(True)
        arr = np.full(40, 105.3)
        for cutoff in (date.fromordinal(738005), date.fromordinal(738040)):
            self._same(solve(d, cutoff, self._x()), solve(d, cutoff, self._x(date_avg=arr, date_avg_base=738000)))

    def test_a_drifting_average_moves_the_ratings(self):
        d = self._season(True)
        arr = np.linspace(100.0, 110.0, 40)
        cutoff = date.fromordinal(738040)
        a, b = solve(d, cutoff, self._x()), solve(d, cutoff, self._x(date_avg=arr, date_avg_base=738000))
        self.assertGreater(np.abs(a.aor - b.aor).max(), 0.05)

    def test_season_to_date_average_equals_nat_avg_asof(self):
        d = self._season(True)
        base, arr = date_averages(d, 99.0, None, blend_games=1.0)        # blend weight 1 from the first game
        for day in (738000, 738007, 738029):
            cur_o, _, g = nat_avg_asof(d, date.fromordinal(day))
            self.assertGreater(g, 0)
            self.assertAlmostEqual(arr[day - base], cur_o, places=9)

    def test_trailing_window_and_blend(self):
        d = self._season(True)
        base, arr = date_averages(d, 99.0, 5, blend_games=1.0)
        # a 5-day window ending 738020 holds 738016 ... 738020: compute it directly
        keep = (d.date >= 738016) & (d.date <= 738020)
        poss = 0.5 * (d.fga - d.oreb + d.tov + 0.44 * d.fta + d.opp_poss)
        self.assertAlmostEqual(arr[738020 - base], 100 * d.pts[keep].sum() / poss[keep].sum(), places=9)
        base, arr = date_averages(d, 99.0, None, blend_games=1000.0)       # 3 games on day 1: weight 0.003
        _, _, g = nat_avg_asof(d, date.fromordinal(738000))
        cur, _, _ = nat_avg_asof(d, date.fromordinal(738000))
        w = g / 1000.0
        self.assertAlmostEqual(arr[0], w * cur + (1 - w) * 99.0, places=9)


class SolverP2dLuckTests(SolverP1OptionsTests):
    """The P2d luck option (N1_P2d_luck.md): closure and the reduction to the production solve."""

    def _shots(self, d, rng=None):
        n = len(d.date)
        opp_ix = np.array([i + 1 if i % 2 == 0 else i - 1 for i in range(n)])
        if rng is None:      # nothing deviates: every game 14/20 FT, 7/20 3P
            fta, ftm, a3, m3 = np.full(n, 20.0), np.full(n, 14.0), np.full(n, 20.0), np.full(n, 7.0)
        else:
            fta = rng.integers(5, 30, n).astype(float); ftm = np.floor(fta * rng.uniform(0.5, 0.9, n))
            a3 = rng.integers(10, 30, n).astype(float); m3 = np.floor(a3 * rng.uniform(0.2, 0.5, n))
        d.fta = fta
        d.ftm, d.fg3a, d.fg3m = ftm, a3, m3
        d.opp_ftm, d.opp_fta, d.opp_fg3m, d.opp_fg3a = ftm[opp_ix], fta[opp_ix], m3[opp_ix], a3[opp_ix]
        d.opp_poss = (d.fga - d.oreb + d.tov + 0.44 * d.fta)[opp_ix]
        return d

    def test_nothing_deviates_equals_production(self):
        d = self._shots(self._season(True))
        for cutoff in (date.fromordinal(738005), date.fromordinal(738040)):
            base = solve(d, cutoff, self._x())
            for v in ("d1", "d2"):
                for r in (0.0, 0.5, 1.0):
                    for k in (0.0, 250.0, math.inf):
                        self._same(base, solve(d, cutoff, self._x(luck=(v, r, k, k))))

    def test_k0_team_deltas_sum_to_zero(self):
        from backtesting.walkforward.solver import luck_deltas
        d = self._shots(self._season(True), np.random.default_rng(11))
        n = int(np.searchsorted(d.date, 738020, side="right"))
        vi = np.arange(n)
        own, _ = luck_deltas(d, n, vi, ("d2", 1.0, 0.0, 0.0))
        sums = np.bincount(d.team[:n], own, 6)
        np.testing.assert_allclose(sums, 0.0, atol=1e-9)

    def test_d1_changes_only_through_defence(self):
        d = self._shots(self._season(True), np.random.default_rng(12))
        cutoff = date.fromordinal(738040)
        base = solve(d, cutoff, self._x())
        a = solve(d, cutoff, self._x(luck=("d1", 1.0, 100.0, 300.0)))
        b = solve(d, cutoff, self._x(luck=("d2", 1.0, 100.0, 300.0)))
        self.assertGreater(np.abs(a.adr - base.adr).max(), 0.05)
        self.assertGreater(np.abs(b.aor - a.aor).max(), 0.05)


class P2dtCalibrationTests(SimpleTestCase):
    """The P2dt fits and calibrated-forecast mechanics (N1_P2dt_tails.md)."""

    def _data(self, b1, b2, n=4000, seed=1):
        rng = np.random.default_rng(seed)
        m = rng.normal(0, 12, n)
        u, v = np.minimum(np.abs(m), 15), np.maximum(np.abs(m) - 15, 0)
        a = np.sign(m) * (b1 * u + b2 * v) + rng.laplace(0, 4, n)
        return m, a

    def test_c1_recovers_slope_and_is_the_lad_minimum(self):
        from backtesting.p2dt.calib import fit_c1
        m, a = self._data(1.2, 1.2)
        b = fit_c1(m, a)
        self.assertAlmostEqual(b, 1.2, delta=0.03)
        loss = lambda x: np.abs(a - x * m).sum()    # noqa: E731
        self.assertLessEqual(loss(b), min(loss(b - 1e-4), loss(b + 1e-4)) + 1e-9)

    def test_c2_recovers_two_slopes_and_equals_c1_for_one(self):
        from backtesting.p2dt.calib import fit_c1, fit_c2
        m, a = self._data(1.0, 1.4, n=3000, seed=2)
        b1, b2 = fit_c2(m, a)
        self.assertAlmostEqual(b1, 1.0, delta=0.05)
        self.assertAlmostEqual(b2, 1.4, delta=0.1)
        m, a = self._data(1.1, 1.1, n=3000, seed=3)
        b1, b2 = fit_c2(m, a)
        self.assertAlmostEqual(b1, 1.1, delta=0.05)
        self.assertAlmostEqual(b2, 1.1, delta=0.1)
        self.assertAlmostEqual(fit_c1(m, a), 1.1, delta=0.05)

    def test_identity_and_continuity(self):
        from backtesting.p2dt.calib import apply
        m = np.array([-30.0, -15.0, -3.0, 0.0, 5.0, 15.0, 15.0 + 1e-9, 22.0])
        np.testing.assert_allclose(apply("c1", m, (1.0,)), m)
        np.testing.assert_allclose(apply("c2", m, (1.0, 1.0)), m)
        a, b = apply("c2", np.array([15.0]), (1.3, 1.9)), apply("c2", np.array([15.0 + 1e-9]), (1.3, 1.9))
        self.assertAlmostEqual(float(a[0]), float(b[0]), places=6)
        self.assertAlmostEqual(float(a[0]), 19.5)

    def test_training_pool_is_strictly_earlier(self):
        from backtesting.p2dt.calib import training_pool
        self.assertEqual(training_pool(2012), [])
        self.assertEqual(training_pool(2013), [2012])
        self.assertEqual(training_pool(2014), [2012, 2013])
        self.assertEqual(training_pool(2022), [2012, 2013, 2014, 2015, 2016, 2017, 2018, 2019, 2020])
        self.assertNotIn(2021, training_pool(2026))

    def test_c2_search_matches_the_linear_program(self):
        from backtesting.p2dt.calib import fit_c2, fit_c2_lp, hinge_parts
        for seed, (b1, b2) in enumerate(((1.0, 1.4), (1.2, 0.9), (0.95, 1.1)), start=5):
            m, a = self._data(b1, b2, n=1500, seed=seed)
            x, y = fit_c2(m, a), fit_c2_lp(m, a)
            u, v = hinge_parts(m)
            s = np.sign(m) * a
            loss = lambda p: np.abs(s - p[0] * u - p[1] * v).sum()   # noqa: E731
            self.assertLessEqual(loss(x), loss(y) + 1e-6)           # the search is at least as good as the LP
            self.assertAlmostEqual(x[0], y[0], delta=0.02)
            self.assertAlmostEqual(x[1], y[1], delta=0.05)


class SolverP2bRecencyTests(SolverP1OptionsTests):
    """The P2b recency options (N1_P2b_recency.md)."""

    def test_piecewise_weight_shape(self):
        from backtesting.walkforward.solver import recency_weight
        x = self._x(recency=("pw", 40.0, 0.6))
        age = np.array([-3, 0, 20, 40, 60, 80, 81, 300], float)
        np.testing.assert_allclose(recency_weight(x, age), [1, 1, 1, 1, 0.8, 0.6, 0.6, 0.6])
        x = self._x(recency=("pw", 40.0, 0.0))
        np.testing.assert_allclose(recency_weight(x, np.array([40.0, 50.0, 79.0, 80.0, 90.0])), [1, 0.75, 0.025, 0, 0], atol=1e-12)

    def test_exponential_default_path_unchanged(self):
        d = self._season(True)
        for cutoff in (date.fromordinal(738005), date.fromordinal(738040)):
            a = solve(d, cutoff, self._x())
            b = solve(d, cutoff, self._x(recency=None))
            self._same(a, b)

    def test_floor_one_and_none_equal_lambda_zero(self):
        d = self._season(True)
        cutoff = date.fromordinal(738040)
        base = solve(d, cutoff, self._x(recency_lambda=0.0))
        self._same(base, solve(d, cutoff, self._x(recency=("none",))))
        self._same(base, solve(d, cutoff, self._x(recency=("pw", 10.0, 1.0))))

    def test_all_ages_within_d_is_no_recency(self):
        d = self._season(True)
        cutoff = date.fromordinal(738040)           # the season spans 30 days
        self._same(solve(d, cutoff, self._x(recency_lambda=0.0)), solve(d, cutoff, self._x(recency=("pw", 60.0, 0.2))))

    def test_piecewise_differs_from_exponential(self):
        d = self._season(True)
        cutoff = date.fromordinal(738040)
        a = solve(d, cutoff, self._x())
        b = solve(d, cutoff, self._x(recency=("pw", 5.0, 0.1)))
        self.assertGreater(np.abs(a.aor - b.aor).max(), 0.01)


class SolverP2eWeightTests(SolverP1OptionsTests):
    """The P2e game-weight exponent (N1_P2e_weights.md)."""

    def test_exponent_one_is_the_live_solve(self):
        d = self._season(True)
        for cutoff in (date.fromordinal(738005), date.fromordinal(738040)):
            self._same(solve(d, cutoff, self._x()), solve(d, cutoff, self._x(weight_exp=1.0)))

    def test_constant_possessions_make_every_exponent_equal(self):
        d = self._season(True)
        d.fga = np.full(len(d.date), 60.0)
        d.oreb, d.tov, d.fta = np.full(len(d.date), 10.0), np.full(len(d.date), 12.0), np.full(len(d.date), 20.0)
        n = len(d.date)
        opp_ix = np.array([i + 1 if i % 2 == 0 else i - 1 for i in range(n)])
        d.opp_fga, d.opp_poss = d.fga[opp_ix], (d.fga - d.oreb + d.tov + 0.44 * d.fta)[opp_ix]
        cutoff = date.fromordinal(738040)
        poss = 60 - 10 + 12 + 0.44 * 20
        x = lambda **kw: self._x(avg_pace=poss, **kw)    # noqa: E731
        base = solve(d, cutoff, x(weight_exp=1.0))
        for e in (0.5, 0.0):
            self._same(base, solve(d, cutoff, x(weight_exp=e)))

    def test_weight_base(self):
        from backtesting.walkforward.solver import game_weight
        poss = np.array([0.0, -5.0, 36.0, 64.0, 100.0])
        np.testing.assert_allclose(game_weight(poss, 64.0, 1.0), [0, 0, 36, 64, 100])
        np.testing.assert_allclose(game_weight(poss, 64.0, 0.0), [0, 0, 64, 64, 64])
        np.testing.assert_allclose(game_weight(poss, 64.0, 0.5), [0, 0, 48, 64, 80])

    def test_other_exponents_move_the_ratings(self):
        d = self._season(True)
        cutoff = date.fromordinal(738040)
        a, b = solve(d, cutoff, self._x()), solve(d, cutoff, self._x(weight_exp=0.0))
        self.assertGreater(np.abs(a.aor - b.aor).max(), 1e-4)


class P2fEffWeightTests(SimpleTestCase):
    """The P2f additive forecast and its fit (N1_P2f_effweights.md)."""

    def _arr(self, n=3000, seed=1):
        rng = np.random.default_rng(seed)
        return {"o_h": rng.normal(105, 6, n), "d_h": rng.normal(105, 6, n), "t_h": rng.uniform(62, 74, n),
                "o_a": rng.normal(105, 6, n), "d_a": rng.normal(105, 6, n), "t_a": rng.uniform(62, 74, n),
                "avg": np.full(n, 105.0)}

    def test_unit_weights_equal_multiplicative_minus_cross_term(self):
        from backtesting.p2f.run import forecast
        arr = self._arr()
        m, tot = forecast(arr, 1.0, 1.0)
        m0, tot0 = wr.neutral_forecast(arr["o_h"], arr["d_h"], arr["t_h"], arr["o_a"], arr["d_a"], arr["t_a"], 105.0)
        pace = 2 * arr["t_h"] * arr["t_a"] / (arr["t_h"] + arr["t_a"])
        avg = 105.0
        cross_h = (arr["o_h"] - avg) * (arr["d_a"] - avg) / avg
        cross_a = (arr["o_a"] - avg) * (arr["d_h"] - avg) / avg
        np.testing.assert_allclose(m0 - m, (cross_h - cross_a) * pace / 100, atol=1e-10)
        np.testing.assert_allclose(tot0 - tot, (cross_h + cross_a) * pace / 100, atol=1e-10)

    def test_fit_recovers_weights_and_is_a_lad_minimum(self):
        from backtesting.p2f.run import fit_ad, forecast, regressors
        arr = self._arr()
        x1, x2 = regressors(arr)
        rng = np.random.default_rng(2)
        y = 0.8 * x1 + 1.3 * x2 + rng.laplace(0, 4, len(x1))
        a, d = fit_ad(x1, x2, y)
        self.assertAlmostEqual(a, 0.8, delta=0.05)
        self.assertAlmostEqual(d, 1.3, delta=0.05)
        loss = lambda p, q: np.abs(y - p * x1 - q * x2).sum()    # noqa: E731
        for da, dd in ((1e-3, 0), (-1e-3, 0), (0, 1e-3), (0, -1e-3)):
            self.assertLessEqual(loss(a, d), loss(a + da, d + dd) + 1e-6)
        m, _ = forecast(arr, a, d)
        np.testing.assert_allclose(m, a * x1 + d * x2, atol=1e-10)

    def test_training_pool_is_strictly_earlier(self):
        from backtesting.p2f.run import training_pool
        self.assertEqual(training_pool(2012), [])
        self.assertEqual(training_pool(2014), [2012, 2013])
        self.assertNotIn(2021, training_pool(2026))
