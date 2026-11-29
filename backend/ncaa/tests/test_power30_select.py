"""
Power 30 sequential selection with held-out checks (Task 7.4): ncaa.analytics.power30_select.

Invariants pinned here:
- Step 1 (C): each fold picks C by training objective (ties -> lower C); adopted only if the pooled held-out
  objective beats fixed base C by >= margin, else revert to base C.
- Step 2: a challenger is adopted only if it beats current by >= margin on the full objective; ties keep current.
- Step 3 (w): the blend is adopted only if its pooled held-out objective beats w = 1 by >= margin.
- nested(): a fold's config depends only on its training seasons (+ reveal-only seasons), never on itself.
"""
from dataclasses import replace

from django.test import SimpleTestCase

from ncaa.analytics.power30_select import (Config, Spec, Tables, loso_pick, nested, pipeline, step_alternatives,
                                           step_cap, step_w)

FOLDS = [1, 2, 3, 4]
EXTRA = [9]
SPEC = Spec(caps=(15.0, 20.0, 25.0), base_cap=15.0, taus=(0.0, 0.15), pools=(100, 150), ws=(0.5, 0.75, 1.0),
            margin=0.05)


def tables(fn):
    """fn(cfg, season) -> line MAE used for both the Selection Sunday and the reveal."""
    def evaluate(cfg):
        return {"ss": {y: {"line_mae": fn(cfg, y), "top40_spearman": 0.9, "hits": 30, "k": 36} for y in FOLDS},
                "rv": {y: {"line_mae": fn(cfg, y)} for y in FOLDS + EXTRA}}
    return Tables(evaluate, list(EXTRA))


class StepCapTests(SimpleTestCase):
    def test_adopted_when_held_out_beats_base_by_margin(self):
        tb = tables(lambda c, y: 1.0 - (0.2 if c.cap == 25 else 0.0))
        chosen, info = step_cap(tb, Config(cap=25.0), FOLDS, SPEC)
        self.assertTrue(info["adopted"])
        self.assertEqual(chosen.cap, 25.0)
        self.assertEqual({r["cfg"].cap for r in info["rows"]}, {25.0})
        self.assertAlmostEqual(info["fixed_held"] - info["held"], 0.2)

    def test_reverts_to_base_when_gap_is_small(self):
        tb = tables(lambda c, y: 1.0 - (0.02 if c.cap == 25 else 0.0))
        chosen, info = step_cap(tb, Config(cap=25.0), FOLDS, SPEC)
        self.assertFalse(info["adopted"])
        self.assertEqual(chosen.cap, 15.0)

    def test_ties_go_to_lower_cap(self):
        tb = tables(lambda c, y: 1.0 - (0.2 if c.cap in (20, 25) else 0.0))
        chosen, info = step_cap(tb, Config(), FOLDS, SPEC)
        self.assertEqual(chosen.cap, 20.0)
        self.assertEqual({r["cfg"].cap for r in info["rows"]}, {20.0})

    def test_held_out_season_does_not_pick_its_own_cap(self):
        # season 2 alone loves C 25; the others prefer C 20
        def fn(c, y):
            if y == 2:
                return 0.1 if c.cap == 25 else 2.0
            return 0.5 if c.cap == 20 else 1.0
        rows = {r["season"]: r for r in loso_pick(tables(fn), [replace(Config(), cap=x) for x in (15.0, 20.0, 25.0)],
                                                    FOLDS, lambda c: c.cap)}
        self.assertEqual(rows[2]["cfg"].cap, 20.0)
        self.assertAlmostEqual(rows[2]["held"], 2.0)


class StepAlternativeTests(SimpleTestCase):
    def test_adopt_only_by_margin_and_ties_keep_current(self):
        cur = Config()
        alts = [replace(cur, tau=0.15), replace(cur, tau=0.30)]
        big = tables(lambda c, y: 1.0 - (0.06 if c.tau == 0.30 else 0.0))
        chosen, info = step_alternatives(big, cur, alts, FOLDS, 0.05)
        self.assertEqual(chosen.tau, 0.30)
        self.assertTrue(info["adopted"])
        small = tables(lambda c, y: 1.0 - (0.04 if c.tau == 0.30 else 0.0))
        self.assertEqual(step_alternatives(small, cur, alts, FOLDS, 0.05)[0], cur)
        tie = tables(lambda c, y: 1.0 - (0.10 if c.tau > 0 else 0.0))
        self.assertEqual(step_alternatives(tie, cur, alts, FOLDS, 0.05)[0].tau, 0.15)   # first listed
        self.assertEqual(len(info["held_rows"]), len(FOLDS))

    def test_current_is_never_its_own_challenger(self):
        cur = Config()
        chosen, info = step_alternatives(tables(lambda c, y: 1.0), cur, [cur], FOLDS, 0.05)
        self.assertEqual((chosen, info["best"]), (cur, None))


class StepWTests(SimpleTestCase):
    def test_blend_needs_held_out_margin(self):
        big = tables(lambda c, y: 1.0 - (0.1 if c.w == 0.75 else 0.0))
        chosen, info = step_w(big, Config(), FOLDS, SPEC)
        self.assertEqual(chosen.w, 0.75)
        small = tables(lambda c, y: 1.0 - (0.03 if c.w == 0.75 else 0.0))
        self.assertEqual(step_w(small, Config(), FOLDS, SPEC)[0].w, 1.0)

    def test_ties_go_to_current_w(self):
        chosen, info = step_w(tables(lambda c, y: 1.0), Config(), FOLDS, SPEC)
        self.assertEqual({r["cfg"].w for r in info["rows"]}, {1.0})
        self.assertEqual(chosen.w, 1.0)


class PipelineTests(SimpleTestCase):
    @staticmethod
    def fn(c, y):
        # C 25 is better everywhere except season 3, where it is terrible
        if c.cap == 25:
            return 5.0 if y == 3 else 0.7
        return 1.0

    def test_full_sample_keeps_base_cap(self):
        final, trace = pipeline(tables(self.fn), Config(cap=25.0), FOLDS, SPEC)
        self.assertEqual(final, Config(cap=15.0))
        self.assertFalse(trace["cap"]["adopted"])

    def test_nested_uses_training_seasons_only(self):
        rows = {r["season"]: r for r in nested(tables(self.fn), Config(cap=25.0), FOLDS, SPEC)}
        self.assertEqual(rows[3]["cfg"].cap, 25.0)        # trained on 1, 2, 4: C 25 looks great
        self.assertAlmostEqual(rows[3]["held"], 5.0)      # ...and is scored on 3, where it is not
        for y in (1, 2, 4):
            self.assertEqual(rows[y]["cfg"].cap, 15.0)    # training includes season 3

    def test_nested_needs_three_folds(self):
        with self.assertRaises(ValueError):
            nested(tables(self.fn), Config(), [1, 2], SPEC)
