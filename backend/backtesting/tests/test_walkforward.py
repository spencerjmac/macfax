import math
from datetime import date

import numpy as np
from django.test import SimpleTestCase

from api.matchup_engine import forecast_game_unrounded
from backtesting.walkforward import evaluate as we
from backtesting.walkforward import run as wr
from backtesting.walkforward.solver import SeasonData, SolveInputs, solve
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
