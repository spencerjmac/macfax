"""Known-answer tests for the CR-4a EP play rules (docs/model_status/prereg/C4_ep.md). No database."""

import ast
from pathlib import Path

import numpy as np
from django.test import SimpleTestCase

from cfb import ep
from cfb.ep import CLASSES, NONE

OFF, DEF = 10, 20
C = {name: i for i, name in enumerate(CLASSES)}


def ok(**kw):
    """exclusion_reason for a normal 1st-and-10 rush, with overrides."""
    args = dict(period=1, down=1, distance=10, yards_to_goal=75, clock=600, play_type="Rush",
                text="J. Doe run for 4 yds", score_points=0)
    args.update(kw)
    return ep.exclusion_reason(**args)


class ExclusionTests(SimpleTestCase):
    def test_scrimmage_rows_are_ep_rows(self):
        for t in ("Rush", "Pass Reception", "Pass Incompletion", "Sack", "Punt", "Field Goal Good",
                  "Field Goal Missed", "Penalty", "Interception Return Touchdown", "Rushing Touchdown"):
            self.assertIsNone(ok(play_type=t), t)

    def test_overtime_out(self):
        self.assertEqual(ok(period=5), "overtime")
        self.assertEqual(ok(period=0), "overtime")

    def test_kickoffs_and_non_plays_out(self):
        self.assertEqual(ok(play_type="Kickoff"), "kickoff")
        self.assertEqual(ok(play_type="Kickoff Return Touchdown"), "kickoff")
        for t in ("Timeout", "End Period", "End of Half", "Coin Toss", "", "Uncategorized"):
            self.assertEqual(ok(play_type=t), "non_play", t)

    def test_tries_out(self):
        for t in ("Two Point Pass", "Two Point Rush", "Defensive 2pt Conversion"):
            self.assertEqual(ok(play_type=t), "try", t)
        # a duplicate touchdown row that adds only the try point
        self.assertEqual(ok(play_type="Passing Touchdown", score_points=1), "try")

    def test_kneel_out(self):
        self.assertEqual(ok(text="(00:33) Kneel down by #8 B.Jackson at USA36 for loss of 1 yard"), "kneel")
        self.assertEqual(ok(text="B. Underwood takes a knee"), "kneel")
        self.assertIsNone(ok(text="J. Doe run for 3 yds, injured knee"))

    def test_spike_out(self):
        self.assertEqual(ok(play_type="Pass Incompletion", text="No Huddle #3 B.Barnett pass incomplete, Spike"),
                         "spike")
        self.assertIsNone(ok(play_type="Rush", text="spike"))  # only pass types are spikes

    def test_kickoff_penalty_out_scrimmage_penalty_in(self):
        self.assertEqual(ok(play_type="Penalty", text="UTAH Penalty, Offside on kickoff (5 Yards)"),
                         "kickoff_penalty")
        self.assertIsNone(ok(play_type="Penalty", text="MEMPHIS Penalty, False Start (-5 Yards) to the Memph 47"))
        self.assertIsNone(ok(play_type="Penalty", text="PENALTY BSU False Start 5 yards. NO PLAY."))

    def test_bad_state_out(self):
        self.assertEqual(ok(down=0), "bad_state")
        self.assertEqual(ok(distance=0), "bad_state")
        self.assertEqual(ok(yards_to_goal=100), "bad_state")
        self.assertEqual(ok(clock=None), "bad_state")


class ScoreTests(SimpleTestCase):
    def test_score_kind(self):
        self.assertEqual(ep.score_kind(7, "Rushing Touchdown"), "td")
        self.assertEqual(ep.score_kind(6, "Passing Touchdown"), "td")  # failed try: still a TD worth 7
        self.assertEqual(ep.score_kind(8, "Passing Touchdown"), "td")
        self.assertEqual(ep.score_kind(3, "Field Goal Good"), "fg")
        self.assertEqual(ep.score_kind(3, "placeholder"), "fg")
        self.assertEqual(ep.score_kind(2, "Safety"), "safety")
        self.assertEqual(ep.score_kind(2, "Punt"), "safety")
        self.assertIsNone(ep.score_kind(2, "Two Point Pass"))  # a try, not a safety
        self.assertIsNone(ep.score_kind(2, "Defensive 2pt Conversion"))
        self.assertIsNone(ep.score_kind(1, "Passing Touchdown"))
        self.assertIsNone(ep.score_kind(0, "Rush"))

    def test_values(self):
        self.assertEqual(list(ep.VALUES), [7, 3, 2, 0, -7, -3, -2])
        self.assertEqual(ep.event_value("td", OFF, OFF), 7)
        self.assertEqual(ep.event_value("td", DEF, OFF), -7)
        self.assertEqual(ep.event_value("safety", DEF, OFF), -2)


def labels(rows):
    period, offense, kind, team = zip(*rows)
    return list(ep.next_score_classes(np.array(period), np.array(offense), list(kind), list(team)))


class NextScoreTests(SimpleTestCase):
    def test_own_td_and_fg(self):
        rows = [(1, OFF, None, None), (1, OFF, "td", OFF), (1, DEF, None, None), (2, DEF, "fg", DEF)]
        self.assertEqual(labels(rows), [C["td"], C["td"], C["fg"], C["fg"]])

    def test_opponent_side(self):
        rows = [(1, OFF, None, None), (1, DEF, None, None), (1, DEF, "td", DEF)]
        self.assertEqual(labels(rows), [C["opp_td"], C["td"], C["td"]])

    def test_pick_six_on_the_row(self):
        rows = [(2, OFF, "td", DEF)]  # offense throws an interception returned for a TD
        self.assertEqual(labels(rows), [C["opp_td"]])

    def test_safety_scored_by_defense(self):
        rows = [(3, OFF, None, None), (3, OFF, "safety", DEF)]
        self.assertEqual(labels(rows), [C["opp_safety"], C["opp_safety"]])

    def test_next_half_does_not_count(self):
        rows = [(2, OFF, None, None), (3, OFF, "td", OFF)]
        self.assertEqual(labels(rows), [NONE, C["td"]])

    def test_quarter_break_within_half_counts(self):
        rows = [(1, OFF, None, None), (2, OFF, "fg", OFF)]
        self.assertEqual(labels(rows), [C["fg"], C["fg"]])

    def test_overtime_score_does_not_count(self):
        rows = [(4, OFF, None, None), (5, OFF, "td", OFF)]
        self.assertEqual(labels(rows), [NONE, NONE])

    def test_first_event_wins(self):
        rows = [(1, OFF, None, None), (1, DEF, "fg", DEF), (1, OFF, "td", OFF)]
        self.assertEqual(labels(rows), [C["opp_fg"], C["fg"], C["td"]])


class EPAfterTests(SimpleTestCase):
    def run_rows(self, rows):
        period, offense, kind, team, is_ep, epv = zip(*rows)
        return list(ep.ep_after(np.array(period), np.array(offense), list(kind), list(team), np.array(is_ep),
                                np.array(epv, float)))

    def test_change_of_possession_flips_sign(self):
        out = self.run_rows([(1, OFF, None, None, True, 1.0), (1, DEF, None, None, True, 2.5)])
        self.assertEqual(out, [-2.5, 0.0])  # last row of the half: 0

    def test_score_on_row_and_on_non_ep_row(self):
        out = self.run_rows([(1, OFF, "td", OFF, True, 4.0), (1, DEF, None, None, False, np.nan),
                             (1, DEF, None, None, True, 0.5), (1, OFF, "td", DEF, False, np.nan),
                             (1, OFF, None, None, True, 1.0)])
        self.assertEqual(out[0], 7.0)
        self.assertEqual(out[2], 7.0)  # kickoff-return TD by DEF... seen from row 2's offense (DEF)
        self.assertTrue(np.isnan(out[1]) and np.isnan(out[3]))
        self.assertEqual(out[4], 0.0)

    def test_half_end(self):
        out = self.run_rows([(2, OFF, None, None, True, 1.0), (3, DEF, None, None, True, 2.0)])
        self.assertEqual(out[0], 0.0)


class ClockAndEraTests(SimpleTestCase):
    def test_seconds_left_half(self):
        self.assertEqual(ep.seconds_left_half(1, 600), 1500)
        self.assertEqual(ep.seconds_left_half(2, 600), 600)
        self.assertEqual(ep.seconds_left_half(3, 0), 900)
        self.assertEqual(ep.seconds_left_half(4, 59), 59)

    def test_era(self):
        self.assertEqual([ep.era_of(y) for y in (2014, 2017, 2018, 2022, 2023, 2026)], [1, 1, 2, 2, 3, 3])

    def test_frozen_interpolation(self):
        se = ep.drive_interpolation(2, 476, 2, 369)
        self.assertEqual(se, (476.0, 369.0))
        np.testing.assert_allclose(ep.interpolate_drive(4, *se), [476, 449.25, 422.5, 395.75])
        self.assertEqual(ep.drive_interpolation(1, 100, 2, 800), (1000.0, 800.0))  # Q1 -> Q2, same half
        self.assertIsNone(ep.drive_interpolation(2, 30, 3, 880))   # crosses the half
        self.assertIsNone(ep.drive_interpolation(1, 100, 1, 200))  # clock runs backwards
        self.assertIsNone(ep.drive_interpolation(1, None, 1, 200))


class FeatureTests(SimpleTestCase):
    def test_buckets(self):
        self.assertEqual(list(ep.dist_bucket(np.array([1, 2, 3, 4, 6, 7, 10, 11, 15, 16, 40]))),
                         [0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5])
        self.assertEqual(list(ep.ytg_bucket(np.array([1, 10, 11, 50, 91, 99]))), [0, 0, 1, 4, 9, 9])
        self.assertEqual(int(ep.cell_of(np.array([4]), np.array([20]), np.array([99]))[0]), ep.N_CELLS - 1)

    def test_goal_to_go_and_option_b(self):
        X = ep.design(np.array([1, 1]), np.array([10, 5]), np.array([75, 5]), np.array([0.5, 0.5]),
                      np.array([3, 3]), np.array([False, True]), option="B")
        self.assertEqual(list(X[:, 4]), [0.0, 1.0])            # goal-to-go
        self.assertEqual(list(X[:, -2]), [0.5, 0.0])           # t dropped on the frozen row
        self.assertEqual(list(X[:, 8]), [0.5, 0.0])            # E3 x t dropped too
        self.assertEqual(list(X[:, -1]), [0.0, 1.0])           # frozen dummy

    def test_baseline_empty_cell_is_overall_share(self):
        b = ep.BinnedBaseline.fit(np.array([0, 0, 1]), np.array([0, 3, 3]))
        np.testing.assert_allclose(b.proba(np.array([5]))[0], b.pi)
        np.testing.assert_allclose(b.proba(np.array([0]))[0].sum(), 1.0)

    def test_natural_spline_linear_beyond_boundary(self):
        x = np.array([95.0, 96.0, 97.0, 98.0])
        B = ep.ncs_basis(x, ep.YTG_KNOTS)
        np.testing.assert_allclose(np.diff(B, n=2, axis=0), 0, atol=1e-9)


class IsolationTests(SimpleTestCase):
    def test_ep_never_reads_cfbd_ppa(self):
        src = Path(ep.__file__).read_text()
        tree = ast.parse(src)
        names = {getattr(n, "id", None) for n in ast.walk(tree)} | {getattr(n, "attr", None) for n in ast.walk(tree)}
        strings = " ".join(n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)
                           and not n.value.startswith("\n"))
        self.assertNotIn("cfbd_ppa", names)
        self.assertNotIn("cfbd_ppa", strings)
        self.assertNotIn("cfbd_ppa", ep.ROW_SQL)

    def test_not_wired_into_pipelines(self):
        import os

        backend = Path(ep.__file__).resolve().parents[1]
        callers = []
        for root, dirs, files in os.walk(backend):
            dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("node_modules", "tests", "__pycache__",
                                                                                "static", "media")]
            for f in files:
                p = Path(root) / f
                if (f.endswith(".py") and f not in ("ep.py", "cfb_ep_build.py", "cfb_ep2_build.py", "cfb_ep3_check.py")
                        and ("cfb.ep " in p.read_text(errors="ignore") or "cfb.ep\n" in p.read_text(errors="ignore")
                             or "from cfb import ep" in p.read_text(errors="ignore"))):
                    callers.append(p)
        self.assertEqual(callers, [])


class SecondAttemptTests(SimpleTestCase):
    """CR-4a-2 (prereg C5_ep2.md): M3 and M4 building blocks."""

    def test_m3_design(self):
        X = ep.design_m3(np.array([10, 3]), np.array([75, 3]), np.array([0.5, 0.1]), np.array([1, 3]))
        # 6 ytg knots -> 5 cols, 6 log-distance knots -> 5, interaction 1, 5 t knots -> 4, gtg, e2, e3, e2t, e3t
        self.assertEqual(X.shape, (2, 5 + 5 + 1 + 4 + 5))
        self.assertEqual(list(X[:, 15]), [0.0, 1.0])               # goal-to-go
        np.testing.assert_allclose(X[:, 10], [0.75 * np.log(10), 0.03 * np.log(3)])  # interaction
        self.assertEqual(list(X[:, 17]), [0.0, 1.0])               # E3
        self.assertEqual(list(X[:, 19]), [0.0, 0.1])               # E3 x t

    def test_per_down_routes_rows(self):
        rng = np.random.default_rng(1)
        n = 4000
        down = rng.integers(1, 5, n)
        X = rng.normal(size=(n, 2))
        y = rng.integers(0, 7, n)
        m = ep.PerDownModel.fit(down, X, y)
        P = m.proba(down, X)
        np.testing.assert_allclose(P.sum(axis=1), 1.0)
        k = down == 4
        np.testing.assert_allclose(P[k], m.models[4].proba(X[k]))

    def test_gbm_features_and_tune(self):
        rng = np.random.default_rng(2)
        n = 3000
        down, dist, ytg = rng.integers(1, 5, n), rng.integers(1, 20, n), rng.integers(1, 100, n)
        X = ep.gbm_features(down, dist, ytg, rng.random(n), rng.integers(1, 4, n))
        self.assertEqual(list(X[0, [0, 1]]), [down[0], ytg[0]])
        self.assertAlmostEqual(X[0, 2], np.log(dist[0]))
        self.assertEqual(X[0, 4], float(dist[0] >= ytg[0]))
        y = np.arange(n) % 7
        seasons = np.repeat([2014, 2015, 2016, 2017], n // 4)
        pick = ep.gbm_tune(X, y, seasons, depths=(2, 3), rounds=5)
        self.assertEqual(pick["halves"], [[2014, 2016], [2015, 2017]])
        self.assertIn(pick["depth"], (2, 3))
        self.assertTrue(1 <= pick["rounds"] <= 5)


class ThirdAttemptTests(SimpleTestCase):
    """CR-4a-3 (prereg C5_ep3_closure.md): cluster-robust closure z and the smoothness check."""

    def test_singleton_clusters_equal_iid_with_g_over_g_minus_1(self):
        d = np.array([1.0, -2.0, 4.0, 0.5, -0.5])
        mean, se = ep.cluster_mean_se(d, np.arange(5))
        self.assertAlmostEqual(mean, d.mean())
        n = len(d)
        self.assertAlmostEqual(se, np.sqrt(n / (n - 1) * ((d - d.mean()) ** 2).sum()) / n)

    def test_cluster_known_answer(self):
        # two clusters, each constant at +1 / -1: the cluster sums of (d - mean) are +2 and -2 (mean 0), G 2
        d = np.array([1.0, 1.0, -1.0, -1.0])
        mean, se = ep.cluster_mean_se(d, np.array([7, 7, 9, 9]))
        self.assertEqual(mean, 0.0)
        self.assertAlmostEqual(se, np.sqrt(2.0 * (4 + 4)) / 4)

    def test_clustering_widens_se_for_correlated_rows(self):
        rng = np.random.default_rng(3)
        base = rng.normal(size=200)
        d = np.repeat(base, 5)                       # 200 drives of 5 identical plays
        _, se_cluster = ep.cluster_mean_se(d, np.repeat(np.arange(200), 5))
        _, se_iid = ep.cluster_mean_se(d, np.arange(1000))
        self.assertGreater(se_cluster, 1.9 * se_iid)  # design effect about sqrt(5)

    def test_closure_z_counts_and_min_rows(self):
        rng = np.random.default_rng(4)
        n = 3000
        cells = np.repeat([0, 1, 2], 1000)
        cells[:100] = 5                              # a cell under 500 rows is skipped
        obs = rng.normal(size=n)
        pred = obs.copy()
        pred[cells == 1] += 1.0                      # a cell off by 1 point: huge z
        out = ep.closure_z(pred, obs, cells, np.arange(n))
        self.assertEqual(out["n_cells"], 3)
        self.assertEqual(out["n_over_3.5"], 1)
        self.assertFalse(out["pass"])
        self.assertAlmostEqual(out["allowed_over_2.58"], 3 * 0.009882 + 3)
        pred2 = obs.copy()
        pred2[0] += 0.01
        self.assertTrue(ep.closure_z(pred2, obs, cells, np.arange(n))["pass"])

    def test_smoothness_check(self):
        y = np.arange(11, 100)
        good = 5.0 - 0.05 * (y - 11)
        self.assertTrue(ep.smoothness_check(y, good)["pass"])
        rise = good.copy()
        rise[40:] += 0.2                             # a 0.2 step up with yards to goal
        r = ep.smoothness_check(y, rise)
        self.assertFalse(r["right_way"])
        self.assertTrue(r["no_jump"])
        self.assertEqual(r["max_rise_at"], int(y[39]))
        jump = good.copy()
        jump[:5] += 0.5                              # a 0.5 step down at one yard
        self.assertFalse(ep.smoothness_check(y, jump)["no_jump"])
        flat = np.full(len(y), 1.0)
        self.assertFalse(ep.smoothness_check(y, flat)["pass"])  # last not below first

    def test_smoothness_states(self):
        got = {(d, dist): (ytg[0], ytg[-1]) for d, dist, ytg in ep.smoothness_states()}
        self.assertEqual(got, {(1, 10): (11, 99), (3, 3): (4, 99), (3, 10): (11, 99)})
