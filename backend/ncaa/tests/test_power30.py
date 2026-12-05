"""
Power 30 composite and head-to-head engine (Task 5): ncaa.analytics.power30 and compute_power30.

Invariants pinned here:
- 0-game teams are excluded; any non-finite input stops the build.
- SOR enters as -sor_logit; SOR, WAB and game value must correlate positively with AdjEM over the pool.
- Pool = top P by AdjEM union top P by WAB; every team is z-scored with the pool's mean and population SD.
- Résumé = 0.35 SOR + 0.30 WAB + 0.35 GV; power = mean of the two AdjEM z's; composite = w R + (1 - w) P.
- Pillar r = Pearson(résumé, power) over the pool; VIF = 1 / (1 - r^2).
- Head-to-head: both teams in the pool, A below B, A won the series (splits ignored), gap <= tau x pool
  composite SD; smallest gap first; A goes directly ahead of B; a touched team never moves or anchors again.
- compute_power30: one row per team with games, ranks 1..N unique, nothing written to the DB.
"""
import csv
import math
from datetime import date
from io import StringIO

import numpy as np
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase

from ncaa.analytics.power30 import build_power30, head_to_head, quadrant_score, series_wins
from ncaa.models import TeamSeasonRatings
from ncaa.tests.test_resume import build_league


def league(n=10):
    """Team i + 1: better with lower id on every input, with some noise so the inputs differ."""
    rng = np.random.default_rng(3)
    teams = {}
    for i in range(n):
        q = n - i
        teams[i + 1] = {"games": 20, "sor_logit": -q + rng.normal(0, 0.2), "wab": q / 2 + rng.normal(0, 0.1),
                        "game_value": q / 20 + rng.normal(0, 0.01), "adj_em_prior": 2 * q + rng.normal(0, 1),
                        "adj_em_no_prior": 2 * q + rng.normal(0, 1)}
    return teams


class SeriesAndH2HTests(SimpleTestCase):
    def test_series_wins_per_side(self):
        games = [(1, 2, "home", 70, 60), (2, 1, "away", 60, 70), (2, 1, "home", 80, 75), (1, 2, "away", 75, 80),
                 (3, 1, "neutral", 50, 49), (1, 3, "neutral", 49, 50)]
        self.assertEqual(series_wins(games), {(1, 2): 1, (2, 1): 1, (3, 1): 1})

    def test_smallest_gap_first_and_touched(self):
        order = [1, 2, 3, 4, 5]
        comp = {1: 5.0, 2: 4.0, 3: 3.95, 4: 3.8, 5: 1.0}
        wins = {(3, 2): 1,              # gap 0.05: applied first
                (4, 2): 1,              # gap 0.20: 2 already touched
                (4, 1): 2,              # gap 1.2: over the limit
                (5, 4): 1, (4, 5): 1}   # split: ignored
        new, moved = head_to_head(order, comp, wins, threshold=0.3)
        self.assertEqual(new, [1, 3, 2, 4, 5])
        self.assertEqual(moved, {3: 2})

    def test_moves_directly_ahead_and_only_upward(self):
        comp = {1: 3.0, 2: 2.9, 3: 2.8}
        self.assertEqual(head_to_head([1, 2, 3], comp, {(3, 1): 1}, 0.5), ([3, 1, 2], {3: 1}))
        self.assertEqual(head_to_head([1, 2, 3], comp, {(1, 3): 1}, 0.5), ([1, 2, 3], {}))   # winner already ahead
        self.assertEqual(head_to_head([1, 2, 3], comp, {(3, 1): 2, (1, 3): 1}, 0.5)[0], [3, 1, 2])

    def test_eligible_pairs_only(self):
        comp = {1: 3.0, 2: 2.9, 3: 2.8}
        self.assertEqual(head_to_head([1, 2, 3], comp, {(3, 2): 1}, 0.5, eligible={1, 2}), ([1, 2, 3], {}))
        self.assertEqual(head_to_head([1, 2, 3], comp, {(3, 2): 1}, 0.5, eligible={2, 3}), ([1, 3, 2], {3: 2}))


class BuildPower30Tests(SimpleTestCase):
    def test_composite_math(self):
        teams = league()
        teams[11] = {"games": 0, "sor_logit": 27.6, "wab": 0.0, "game_value": None, "adj_em_prior": None,
                     "adj_em_no_prior": None}
        rows, st = build_power30(teams, {}, pool_size=4, w_resume=0.6, w_sor=0.35, w_wab=0.3, w_gv=0.35, tau=0.0)
        by = {r["team_id"]: r for r in rows}
        self.assertEqual(st["excluded"], [11])
        self.assertNotIn(11, by)
        pool = sorted(t for t in by if by[t]["in_pool"])
        em = sorted(range(1, 11), key=lambda t: -teams[t]["adj_em_prior"])[:4]
        wab = sorted(range(1, 11), key=lambda t: -teams[t]["wab"])[:4]
        self.assertEqual(pool, sorted(set(em) | set(wab)))
        sor = np.array([-teams[t]["sor_logit"] for t in pool])
        t = 7
        self.assertAlmostEqual(by[t]["z_sor"], (-teams[t]["sor_logit"] - sor.mean()) / sor.std())
        z = by[t]
        R = 0.35 * z["z_sor"] + 0.3 * z["z_wab"] + 0.35 * z["z_gv"]
        P = (z["z_adj_em_prior"] + z["z_adj_em_no_prior"]) / 2
        self.assertAlmostEqual(z["resume_score"], R)
        self.assertAlmostEqual(z["power_score"], P)
        self.assertAlmostEqual(z["composite"], 0.6 * R + 0.4 * P)
        r = np.corrcoef([by[t]["resume_score"] for t in pool], [by[t]["power_score"] for t in pool])[0, 1]
        self.assertAlmostEqual(st["pillar_r"], r)
        self.assertAlmostEqual(st["vif"], 1 / (1 - r * r))
        self.assertEqual([x["rank"] for x in rows], list(range(1, 11)))
        self.assertEqual([x["team_id"] for x in rows], sorted(by, key=lambda t: -by[t]["composite"]))   # tau 0

    def test_h2h_threshold_uses_pool_composite_sd(self):
        teams = league()
        rows, st = build_power30(teams, {}, pool_size=10, tau=0.3)
        order = [r["team_id"] for r in rows]
        comp = {r["team_id"]: r["composite"] for r in rows}
        self.assertAlmostEqual(st["h2h_threshold"], 0.3 * np.std(list(comp.values())))
        a, b = order[5], order[4]
        rows2, st2 = build_power30(teams, {(a, b): 1}, pool_size=10, tau=0.3)
        moved = comp[b] - comp[a] <= st["h2h_threshold"]
        self.assertEqual(st2["h2h_moves"], int(moved))
        self.assertEqual([r["team_id"] for r in rows2][4:6], [a, b] if moved else [b, a])
        big, _ = build_power30(teams, {(a, b): 1}, pool_size=10, tau=100.0)
        self.assertEqual([r["team_id"] for r in big][4:6], [a, b])
        self.assertTrue(next(r for r in big if r["team_id"] == a)["h2h_moved"])

    def test_h2h_only_inside_the_pool(self):
        teams = league(12)
        rows, st = build_power30(teams, {}, pool_size=4, tau=100.0)
        order = [r["team_id"] for r in rows]
        pool = {r["team_id"] for r in rows if r["in_pool"]}
        out = [t for t in order if t not in pool]
        a, b = out[-1], out[0]                 # outside the pool: never moves
        inside = [t for t in order if t in pool]
        c, d = inside[-1], inside[0]           # both in the pool: moves (tau is huge)
        rows2, st2 = build_power30(teams, {(a, b): 1, (c, d): 1, (a, d): 1}, pool_size=4, tau=100.0)
        self.assertEqual(st2["h2h_moves"], 1)
        moved = {r["team_id"]: r["h2h_over"] for r in rows2 if r["h2h_moved"]}
        self.assertEqual(moved, {c: d})

    def test_quadrant_score(self):
        self.assertEqual(quadrant_score({"q1_w": 3, "q2_w": 4, "q3_l": 1, "q4_l": 2}), 3 + 2 - 1 - 4)

    def test_qs_enters_only_with_weight(self):
        teams = league()
        plain, _ = build_power30(teams, {}, pool_size=10, tau=0.0)
        for i, t in enumerate(sorted(teams)):
            q = len(teams) - i
            teams[t].update(q1_w=q, q2_w=q % 3, q3_l=i % 2, q4_l=1 if i > 7 else 0)
        same, _ = build_power30(teams, {}, pool_size=10, tau=0.0)
        self.assertEqual([r["composite"] for r in same], [r["composite"] for r in plain])   # w_qs = 0
        rows, _ = build_power30(teams, {}, pool_size=10, tau=0.0, w_sor=0.3, w_wab=0.25, w_gv=0.25, w_qs=0.2)
        by = {r["team_id"]: r for r in rows}
        qs = np.array([quadrant_score(teams[t]) for t in sorted(teams)])
        t = 4
        z_qs = (quadrant_score(teams[t]) - qs.mean()) / qs.std()
        self.assertAlmostEqual(by[t]["z_qs"], z_qs)
        z = by[t]
        self.assertAlmostEqual(z["resume_score"], 0.3 * z["z_sor"] + 0.25 * z["z_wab"] + 0.25 * z["z_gv"] + 0.2 * z_qs)

    def test_qs_weight_needs_quadrants(self):
        with self.assertRaisesRegex(ValueError, "quadrant"):
            build_power30(league(), {}, pool_size=10, w_qs=0.2)

    def test_direction_and_finite_asserts(self):
        bad = league()
        for t in bad:
            bad[t]["sor_logit"] = -bad[t]["sor_logit"]   # reversed: worse teams look better
        with self.assertRaisesRegex(ValueError, "direction.*sor"):
            build_power30(bad, {}, pool_size=10)
        nan = league()
        nan[3]["wab"] = math.nan
        with self.assertRaisesRegex(ValueError, "team 3: non-finite"):
            build_power30(nan, {}, pool_size=10)


class ComputePower30CommandTests(TestCase):
    def setUp(self):
        build_league(self)

    def test_rows_ranks_and_no_writes(self):
        out = StringIO()
        call_command("compute_power30", season=2010, as_of=date(2010, 2, 1), out=self.out, pool_size=6,
                     sor_rank=2, bubble_rank=3, gv_rank=1, stdout=out)
        rows = list(csv.DictReader(open(self.out)))
        self.assertEqual(sorted(r["team_slug"] for r in rows), sorted(t.slug for t in self.t))   # no Exie
        self.assertEqual([int(r["rank"]) for r in rows], list(range(1, 7)))
        self.assertEqual(TeamSeasonRatings.all_objects.count(), 0)
        self.assertEqual(len({r["vif"] for r in rows}), 1)
        r0 = rows[0]
        self.assertAlmostEqual(float(r0["vif"]), 1 / (1 - float(r0["pillar_r"]) ** 2), places=4)
        self.assertEqual(r0["bubble_rank"], "3")
        self.assertNotEqual(r0["qs"], "")                                      # quadrant score carried through
        self.assertIn("VIF", out.getvalue())
