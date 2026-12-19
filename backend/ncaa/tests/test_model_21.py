"""
Model 2.1 (V + luck-neutral d2 at r 0.25 + the P2f forecast weights), behind PipelineConfig.model_21 and the
season guard MODEL_21_FIRST_SEASON (2027).

Pinned:
- off by default; the version tag is 2.1 only with model_21 on top of last_seasons; set_ratings_prior refuses
  2.1 without V, and leaving V switches 2.1 off;
- the guard: 2.1 applies to seasons >= MODEL_21_FIRST_SEASON only (solve and forecast weights);
- the matchup engine: no weights = the multiplicative forecast as before; weights = the additive form;
- the luck-neutral port equals the walk-forward's luck_deltas / eb_k on the same rows, and with k = 0 each team's
  own deltas sum to 0 (closure);
- a guarded (earlier) season solves exactly as with model_21 off; compute_sigma stores FORECAST_SIGMA_21 for a
  2.1 season and the in-sample SD otherwise.
The fixture is the V test's (seasons 2007-2010), with shooting splits added; setUp moves both guards to 2010.
"""
from datetime import date
from io import StringIO
from unittest import mock

import numpy as np
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase

from api.matchup_engine import compute_expected_efficiency, forecast_game_unrounded
from ncaa.analytics import luck_neutral as ln
from ncaa.management.commands.compute_adjusted_ratings import Command as Solver
from ncaa.models import Game, NationalAverages, PipelineConfig, Season, TeamGameStats, TeamSeasonRatings
from ncaa.tests.test_ratings_prior_v import LastSeasonsPriorTests, box
from validation.models import current_model_version


class ForecastWeightsTests(SimpleTestCase):
    def test_no_weights_is_multiplicative(self):
        self.assertEqual(compute_expected_efficiency(112.0, 98.0, 105.0), 112.0 * 98.0 / 105.0)
        self.assertEqual(compute_expected_efficiency(112.0, 98.0, 105.0, None), 112.0 * 98.0 / 105.0)

    def test_weights_are_the_additive_form(self):
        a, d = 1.058, 1.035
        self.assertAlmostEqual(compute_expected_efficiency(112.0, 98.0, 105.0, (a, d)),
                               105.0 + a * 7.0 + d * (-7.0), places=12)

    def test_forecast_margin_and_total(self):
        kw = dict(adj_o_a=115.0, adj_d_a=96.0, adj_em_a=19.0, tempo_a=70.0, adj_o_b=104.0, adj_d_b=103.0,
                  adj_em_b=1.0, tempo_b=66.0, nat_avg_ortg=106.0, hca_points=3.2, sigma=11.2, site="home")
        a, d = 1.058, 1.035
        f = forecast_game_unrounded(**kw, eff_weights=(a, d))
        pace = 2 * 70.0 * 66.0 / 136.0
        e_a = 106.0 + a * (115.0 - 106.0) + d * (103.0 - 106.0)
        e_b = 106.0 + a * (104.0 - 106.0) + d * (96.0 - 106.0)
        self.assertAlmostEqual(f["margin"], (e_a - e_b) * pace / 100 + 3.2, places=10)
        self.assertAlmostEqual(f["total"], (e_a + e_b) * pace / 100, places=10)
        base = forecast_game_unrounded(**kw)
        self.assertEqual(base, forecast_game_unrounded(**kw, eff_weights=None))
        self.assertNotAlmostEqual(base["margin"], f["margin"], places=3)

    def test_constants(self):
        self.assertEqual(PipelineConfig.MODEL_21_FIRST_SEASON, 2027)
        self.assertEqual(PipelineConfig.LUCK_R, 0.25)
        self.assertEqual(PipelineConfig.FORECAST_EFF_WEIGHTS, (1.058, 1.035))
        self.assertEqual(PipelineConfig.FORECAST_SIGMA_21, 11.22196038753653)


class Model21Tests(TestCase):
    def setUp(self):
        LastSeasonsPriorTests.setUp(self)
        patcher = mock.patch.object(PipelineConfig, "MODEL_21_FIRST_SEASON", 2010)
        patcher.start()
        self.addCleanup(patcher.stop)
        a, b, c = self.teams
        # shooting splits that differ by team and game, so the rescoring moves points
        for i, r in enumerate(TeamGameStats.objects.filter(game__season_year=2010).order_by("id")):
            r.ftm, r.fta = 8 + 3 * (i % 4), 18 + (i % 3)
            r.fg3m, r.fg3a = 5 + 2 * (i % 5), 20 + i
            r.save()
        # season 2009 boxes: the empirical-Bayes k's
        s09 = Season.objects.get(year=2009)
        for n, (h, aw, ftm, m3) in enumerate([(a, b, 15, 9), (b, c, 9, 4), (c, a, 12, 7), (a, c, 17, 11)], start=1):
            g = Game.objects.create(season_year=2009, game_date=date(2009, 1, n + 2), home_team=h, away_team=aw,
                                    status="final", home_score=70, away_score=65, source="espn",
                                    source_game_id=f"k{n}", period_count=2)
            for t, o, ha, f_m, t_m in ((h, aw, "H", ftm, m3), (aw, h, "A", 30 - ftm, 14 - m3)):
                r = box(g, t, o, ha, 70 if ha == "H" else 65)
                r.ftm, r.fta, r.fg3m, r.fg3a = f_m, 22, t_m, 24
                r.save()
        self.assertTrue(s09)

    _solve = LastSeasonsPriorTests._solve
    _set = LastSeasonsPriorTests._set

    def _v21(self):
        self._set(adj_prior_mode="last_seasons", model_21=True)

    # ── switch and version ──────────────────────────────────────────────────────────────────────────────
    def test_default_off(self):
        cfg = PipelineConfig.get_config()
        self.assertFalse(cfg.model_21)
        self.assertIsNone(PipelineConfig.forecast_weights(2010))
        self._set(adj_prior_mode="last_seasons")
        self.assertEqual(current_model_version(), "2.0")
        self.assertIsNone(PipelineConfig.forecast_weights(2010))

    def test_version_and_guard(self):
        self._v21()
        cfg = PipelineConfig.get_config()
        self.assertEqual(current_model_version(), "2.1")
        self.assertTrue(cfg.model_21_applies(2010))
        self.assertTrue(cfg.model_21_applies("2010"))
        self.assertFalse(cfg.model_21_applies(2009))
        self.assertEqual(PipelineConfig.forecast_weights(2010), (1.058, 1.035))
        self.assertIsNone(PipelineConfig.forecast_weights(2009))
        self._set(adj_prior_mode="projection")      # 2.1 is built on V
        self.assertFalse(PipelineConfig.get_config().model_21_applies(2010))
        self.assertEqual(current_model_version(), "1.0")

    def test_set_ratings_prior_model21(self):
        with self.assertRaises(CommandError):
            call_command("set_ratings_prior", model21="on", stdout=StringIO())
        self.assertFalse(PipelineConfig.get_config().model_21)
        call_command("set_ratings_prior", mode="last_seasons", stdout=StringIO())
        out = StringIO()
        call_command("set_ratings_prior", model21="on", stdout=out)
        self.assertIn("after: adj_prior_mode=last_seasons model_21=on (model 2.1)", out.getvalue())
        self.assertEqual(current_model_version(), "2.1")
        call_command("set_ratings_prior", model21="off", stdout=StringIO())
        self.assertEqual(current_model_version(), "2.0")
        call_command("set_ratings_prior", model21="on", stdout=StringIO())
        call_command("set_ratings_prior", mode="projection", stdout=StringIO())   # leaving V turns 2.1 off
        cfg = PipelineConfig.get_config()
        self.assertEqual((cfg.adj_prior_mode, cfg.model_21), ("projection", False))
        call_command("set_ratings_prior", mode="last_seasons", stdout=StringIO())
        self.assertEqual(current_model_version(), "2.0")

    # ── luck-neutral port ───────────────────────────────────────────────────────────────────────────────
    def _rows(self, cutoff):
        return list(TeamGameStats.objects.filter(game__season_year=2010, game__status="final",
                                                 game__game_date__lte=cutoff).order_by("game_id", "team_id")
                    .values("team_id", "opponent_id", "game_id", "fga", "ftm", "fta", "fg3m", "fg3a"))

    def test_luck_deltas_equal_the_walk_forward(self):
        from backtesting.p2d import run as p2d
        from backtesting.walkforward import data as wd
        from backtesting.walkforward.solver import luck_deltas as wf_luck

        ids = sorted(t.id for t in self.teams)
        cutoff = date(2010, 2, 1)
        k_ft, k_3 = ln.prior_season_k(2010)
        prev = wd.load_season(2009, wd.d1_team_set(2009), played_only=True)
        tot = p2d.team_totals(prev)
        from backtesting.walkforward.solver import eb_k
        self.assertEqual((k_ft, k_3), (eb_k(tot["ftm"], tot["fta"]), eb_k(tot["fg3m"], tot["fg3a"])))
        rows = self._rows(cutoff)
        mine = ln.luck_deltas(rows, {(r["game_id"], r["team_id"]): r for r in rows}, ids, 0.25, k_ft, k_3)
        d = wd.load_season(2010, ids, played_only=False)
        n = int(np.searchsorted(d.date, cutoff.toordinal(), side="right"))
        vi = np.flatnonzero((d.team[:n] >= 0) & (d.opp[:n] >= 0) & ~np.isnan(d.opp_pts[:n]))
        own, opp = wf_luck(d, n, vi, ("d2", 0.25, k_ft, k_3))
        self.assertEqual(len(vi), len(rows))
        worst = max(max(abs(mine[(int(d.game[i]), int(d.team_ids[d.team[i]]))][0] - own[j]),
                        abs(mine[(int(d.game[i]), int(d.team_ids[d.team[i]]))][1] - opp[j])) for j, i in enumerate(vi))
        self.assertLess(worst, 1e-12)
        self.assertGreater(max(abs(v[0]) for v in mine.values()), 0.1)

    def test_luck_closure_k0(self):
        rows = self._rows(date(2010, 2, 1))
        own = ln.luck_deltas(rows, {(r["game_id"], r["team_id"]): r for r in rows}, [t.id for t in self.teams],
                             1.0, 0.0, 0.0)
        for t in self.teams:
            self.assertAlmostEqual(sum(v[0] for (g, tid), v in own.items() if tid == t.id), 0.0, places=10)

    def test_inconsistent_box_is_left_alone(self):
        rows = self._rows(date(2010, 2, 1))
        rows[0]["ftm"] = rows[0]["fta"] + 1
        out = ln.luck_deltas(rows, {(r["game_id"], r["team_id"]): r for r in rows}, [t.id for t in self.teams],
                             0.25, 200.0, 800.0)
        self.assertEqual(out[(rows[0]["game_id"], rows[0]["team_id"])][0], 0.0)

    # ── the solve and its guard ─────────────────────────────────────────────────────────────────────────
    def test_luck_applies_in_a_21_season(self):
        self._set(adj_prior_mode="last_seasons")
        v20 = self._solve()
        self.assertIsNone(v20.luck)
        self._v21()
        v21 = self._solve()
        self.assertEqual(v21.prior_mode, "last_seasons")
        self.assertEqual(v21.luck[0], 0.25)
        self.assertNotEqual(v20.solved, v21.solved)

    def test_guard_earlier_season_unchanged(self):
        self._set(adj_prior_mode="last_seasons")
        v20 = self._solve()
        self._v21()
        with mock.patch.object(PipelineConfig, "MODEL_21_FIRST_SEASON", 2011):
            out = StringIO()
            s = Solver()
            call_command(s, season=2010, stdout=out, iterations=40, as_of=date(2010, 2, 1))
        self.assertIsNone(s.luck)
        self.assertIn("Season guard: model 2.1 applies from 2011", out.getvalue())
        self.assertEqual(s.solved, v20.solved)
        self.assertEqual(s.team_terms, v20.team_terms)

    def test_no_bpr_prior_has_no_luck(self):
        self._v21()
        self.assertIsNone(self._solve(no_bpr_prior=True).luck)

    def test_compute_sigma(self):
        def sigma():
            call_command("compute_adjusted_ratings", season=2010, stdout=StringIO(), iterations=40)
            NationalAverages.objects.filter(season=self.season).update(hca_points=3.0)
            call_command("compute_sigma", season=2010, stdout=StringIO())
            return NationalAverages.objects.get(season=self.season).prediction_sigma
        self._set(adj_prior_mode="last_seasons")
        s20 = sigma()
        self.assertNotEqual(s20, PipelineConfig.FORECAST_SIGMA_21)
        TeamSeasonRatings.all_objects.filter(season=self.season).delete()
        self._v21()
        self.assertEqual(sigma(), PipelineConfig.FORECAST_SIGMA_21)
        with mock.patch.object(PipelineConfig, "MODEL_21_FIRST_SEASON", 2011):
            TeamSeasonRatings.all_objects.filter(season=self.season).delete()
            self.assertEqual(sigma(), s20)
