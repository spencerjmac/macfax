"""
Power 30 leave-one-season-out w selection (Task 7.1): ncaa.analytics.power30_loso and backtest_power30 --loso.

Invariants pinned here:
- Objective = 0.5 mean(Selection Sunday line MAE) + 0.5 mean(reveal line MAE); a fold is the mean of its two.
- Reveal-only seasons (2020) are always in training and never a fold.
- The held-out season never influences its own choice.
- Ties go to the w nearest the reference, then the lower w.
"""
import csv
import os
import tempfile
from io import StringIO

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase

from ncaa.analytics.power30_loso import choose, fold_objective, loso, objective
from ncaa.tests.test_resume import build_league

CANDS = [("a", 0.4), ("b", 0.6), ("c", 0.8)]


def tables():
    ss = {"a": {1: 1.0, 2: 1.0, 3: 1.0}, "b": {1: 0.5, 2: 0.5, 3: 2.0}, "c": {1: 0.8, 2: 0.8, 3: 0.4}}
    rv = {"a": {1: 1.0, 2: 1.0, 3: 1.0, 9: 1.0}, "b": {1: 0.5, 2: 0.5, 3: 2.0, 9: 0.5},
          "c": {1: 0.8, 2: 0.8, 3: 0.4, 9: 3.0}}
    return ss, rv


class ObjectiveTests(SimpleTestCase):
    def test_objective(self):
        self.assertAlmostEqual(objective([1.0, 3.0], [0.5]), 0.5 * 2.0 + 0.5 * 0.5)
        self.assertAlmostEqual(objective([], [0.5, 1.5]), 1.0)
        self.assertAlmostEqual(fold_objective({1: 0.9}, {1: 0.5}, 1), 0.7)
        with self.assertRaises(ValueError):
            objective([], [])

    def test_ties_prefer_reference_then_lower_w(self):
        self.assertEqual(choose(CANDS, {"a": 1.0, "b": 1.0, "c": 1.0}, 0.6), ("b", 0.6))
        self.assertEqual(choose([("a", 0.4), ("c", 0.8)], {"a": 1.0, "c": 1.0}, 0.6), ("a", 0.4))
        self.assertEqual(choose(CANDS, {"a": 0.9, "b": 1.0, "c": 1.0}, 0.6), ("a", 0.4))

    def test_loso_picks_from_training_only(self):
        ss, rv = tables()
        rows = {r["season"]: r for r in loso(ss, rv, CANDS, [1, 2, 3], always_train_reveals=[9], tie_ref=0.6)}
        # holding out 3: training (1, 2 and reveal 9) favours b; b is bad on 3, but 3 cannot see that
        self.assertEqual(rows[3]["chosen"], "b")
        self.assertAlmostEqual(rows[3]["held_objective"], 2.0)
        # holding out 1: a = 1.0, b = 1.125, c = 1.0 -> a/c tie, equally far from 0.6 -> lower w (a)
        self.assertEqual(rows[1]["chosen"], "a")
        self.assertAlmostEqual(rows[1]["train_objective"], 1.0)

    def test_held_out_values_do_not_change_their_own_choice(self):
        ss, rv = tables()
        before = {r["season"]: r["chosen"] for r in loso(ss, rv, CANDS, [1, 2, 3], [9])}
        for c in ss:
            ss[c][2], rv[c][2] = 0.0, 0.0
        ss["a"][2] = rv["a"][2] = 99.0
        after = {r["season"]: r["chosen"] for r in loso(ss, rv, CANDS, [1, 2, 3], [9])}
        self.assertEqual(before[2], after[2])

    def test_reveal_only_seasons_count_in_training(self):
        ss, rv = tables()
        with_9 = loso(ss, rv, CANDS, [1, 2, 3], [9])
        rv_bad = {c: {**v, 9: 0.0 if c == "c" else 9.0} for c, v in rv.items()}
        moved = loso(ss, rv_bad, CANDS, [1, 2, 3], [9])
        self.assertNotEqual([r["chosen"] for r in with_9], [r["chosen"] for r in moved])
        self.assertEqual({r["season"] for r in moved}, {1, 2, 3})   # 9 is never a fold

    def test_needs_two_folds(self):
        ss, rv = tables()
        with self.assertRaises(ValueError):
            loso(ss, rv, CANDS, [1])


class LosoCommandTests(TestCase):
    def setUp(self):
        build_league(self)
        tmp = tempfile.mkdtemp()
        self.out = os.path.join(tmp, "out")
        self.seed_file, self.reveal_file = os.path.join(tmp, "s.csv"), os.path.join(tmp, "r.csv")
        with open(self.seed_file, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["season", "overall_seed", "team_id", "auto_bid"])
            for s, t in enumerate(self.t, start=1):
                w.writerow([2010, s, t.id, int(s > 4)])
        with open(self.reveal_file, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["season", "reveal_date", "overall_seed", "team_id"])
            for s, t in enumerate(self.t[:4], start=1):
                w.writerow([2010, "2010-02-01", s, t.id])
        self.kw = dict(out_dir=self.out, cache_dir=os.path.join(tmp, "cache"), seed_file=self.seed_file,
                       reveal_file=self.reveal_file, net_file="", ineligible_file="", pool_size=6, sor_rank=2,
                       bubble_rank=3, gv_rank=1, sweep_w="0.5,0.6,1.0", stdout=StringIO())

    def test_missing_fold_seasons_refused(self):
        with self.assertRaisesRegex(CommandError, "--loso"):
            call_command("backtest_power30", loso=True, **self.kw)

    def test_single_fold_refused(self):
        with self.assertRaisesRegex(ValueError, "two folds"):
            call_command("backtest_power30", loso=True, loso_folds="2010", loso_train_reveals="", **self.kw)
