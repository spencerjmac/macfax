"""
Power 30 backtest (Task 6): ncaa.analytics.power30_backtest metrics and backtest_power30.

Invariants pinned here:
- Top-40: committee seeds 1-40 ordered by the model; Spearman vs overall seed; lines ceil(seed/4) vs
  ceil(model position/4) -> MAE, exact, within 1.
- Selection: auto bids fixed; the model's top k eligible non-auto-bid teams -> hits and misses both ways;
  ineligible teams (ncaa/data/committee/ineligible.csv) are skipped for at-large spots only.
- Reveals: top-16 overlap; line = ceil(model overall rank / 4) vs the committee line.
- NET (baseline) ranks Selection Sundays the NET fixture covers, never reveals.
- backtest_power30: per-date inputs cached under a key of data fingerprint + C (and benchmark ranks, code);
  a second run solves nothing; a different C or changed data re-solves; report stamped; no DB writes.
"""
import csv
import os
import tempfile
from datetime import date
from io import StringIO

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase

from ncaa.analytics.power30_backtest import (aggregate_selection, head_to_head_counts, line, reveal_metrics,
                                             selection_sunday_metrics)
from ncaa.management.commands.backtest_power30 import load_reveal_cutoffs, reveal_as_of, season_fingerprint
from ncaa.models import Game, TeamSeasonRatings
from ncaa.tests.test_resume import build_league


def field68():
    """Team id == overall seed; seeds 37-68 are auto bids, so the 36 at-large teams are seeds 1-36."""
    return [{"team_id": s, "overall_seed": s, "auto_bid": int(s >= 37)} for s in range(1, 69)]


class MetricTests(SimpleTestCase):
    def test_line(self):
        self.assertEqual([line(r) for r in (1, 4, 5, 8, 9, 40)], [1, 1, 2, 2, 3, 10])

    def test_perfect_order(self):
        m = selection_sunday_metrics(list(range(1, 100)), field68())
        self.assertAlmostEqual(m["top40_spearman"], 1.0)
        self.assertAlmostEqual(m["all68_spearman"], 1.0)
        self.assertEqual((m["line_mae"], m["line_exact"], m["line_within1"]), (0.0, 1.0, 1.0))
        self.assertEqual((m["hits"], m["k"], m["model_only"], m["committee_only"]), (36, 36, [], []))

    def test_swap_and_outsider(self):
        order = [100, 5, 2, 3, 4, 1] + list(range(6, 69))    # 100: not in the field; seeds 1 and 5 swapped
        m = selection_sunday_metrics(order, field68())
        # within the 40-team set, 100 is skipped: seed 5 sits 1st (line 1 vs 2), seed 1 sits 5th (2 vs 1)
        self.assertAlmostEqual(m["line_mae"], 2 / 40)
        self.assertAlmostEqual(m["line_exact"], 38 / 40)
        self.assertAlmostEqual(m["line_within1"], 1.0)
        self.assertLess(m["top40_spearman"], 1.0)
        # 100 takes an at-large spot; seed 36 drops out
        self.assertEqual((m["hits"], m["model_only"], m["committee_only"]), (35, [100], [36]))

    def test_auto_bids_never_take_at_large_spots(self):
        order = list(range(68, 0, -1))                       # every auto bid first
        m = selection_sunday_metrics(order, field68())
        self.assertEqual(m["hits"], 36)

    def test_ineligible_teams_skip_at_large_only(self):
        order = [100, 101] + list(range(1, 69))               # 100, 101: outside the field, ranked first
        base = selection_sunday_metrics(order, field68())
        self.assertEqual((base["hits"], base["model_only"], base["committee_only"]), (34, [100, 101], [35, 36]))
        m = selection_sunday_metrics(order, field68(), ineligible={100, 101})
        self.assertEqual((m["hits"], m["model_only"], m["committee_only"]), (36, [], []))
        for k in ("top40_spearman", "line_mae", "line_exact", "line_within1", "all68_spearman"):
            self.assertEqual(m[k], base[k], k)                 # ordering metrics ignore eligibility
        one = selection_sunday_metrics(order, field68(), ineligible={101, 7})   # 7: an at-large team (not real)
        self.assertEqual((one["hits"], one["model_only"], one["committee_only"]), (35, [100], [7]))

    def test_committee_team_missing_from_model(self):
        with self.assertRaises(ValueError):
            selection_sunday_metrics(list(range(2, 100)), field68())

    def test_reveal(self):
        reveal = [{"team_id": s, "overall_seed": s} for s in range(1, 17)]
        order = [99] + list(range(1, 30))                    # every committee team one spot low
        m = reveal_metrics(order, reveal)
        self.assertEqual((m["overlap"], m["n"]), (15, 16))
        # ranks 2..17: lines change at seeds 4, 8, 12, 16
        self.assertAlmostEqual(m["line_mae"], 4 / 16)

    def test_aggregate_and_counts(self):
        a = {"top40_spearman": 0.9, "line_mae": 1.0, "line_exact": 0.4, "line_within1": 0.8, "all68_spearman": 0.9,
             "hits": 30, "k": 36}
        b = {**a, "top40_spearman": 0.8, "line_mae": 1.0, "hits": 33}
        agg = aggregate_selection({2012: a, 2013: b})
        self.assertAlmostEqual(agg["top40_spearman"], 0.85)
        self.assertEqual((agg["hits"], agg["k"]), (63, 72))
        h = head_to_head_counts({2012: a, 2013: b}, {2012: b, 2013: a})
        self.assertEqual((h["spearman_wins"], h["spearman_ties"], h["mae_wins"], h["mae_ties"]), (1, 0, 0, 2))


class RevealAsOfTests(SimpleTestCase):
    def test_cutoff_else_day_before(self):
        d = date(2024, 2, 17)
        self.assertEqual(reveal_as_of(2024, d, {}), date(2024, 2, 16))
        self.assertEqual(reveal_as_of(2024, d, {2024: date(2024, 2, 14)}), date(2024, 2, 14))
        self.assertEqual(reveal_as_of(2024, d, {2024: date(2024, 2, 14)}, "reveal-date"), d)
        self.assertEqual(load_reveal_cutoffs(""), {})


class BacktestCommandTests(TestCase):
    def setUp(self):
        build_league(self)
        tmp = tempfile.mkdtemp()
        self.cache, self.out = os.path.join(tmp, "cache"), os.path.join(tmp, "out")
        self.seed_file, self.reveal_file = os.path.join(tmp, "seeds.csv"), os.path.join(tmp, "reveals.csv")
        self.net_file = os.path.join(tmp, "net.csv")
        self.inel_file = os.path.join(tmp, "inel.csv")
        with open(self.inel_file, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["season", "team_id", "team_slug", "reason", "source_url", "check_url"])
            w.writerow([2010, self.t[0].id, self.t[0].slug, "self_imposed", "x", "y"])   # seed 1, at-large
        with open(self.net_file, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["season", "team_id", "team_slug", "net_rank", "source_url"])
            for r, t in enumerate(reversed(self.t), start=1):     # NET exactly reverses the seed list
                w.writerow([2010, t.id, t.slug, r, "x"])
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

    def run_cmd(self, **kw):
        out = StringIO()
        call_command("backtest_power30", out_dir=self.out, cache_dir=self.cache, seed_file=self.seed_file,
                     reveal_file=self.reveal_file, net_file=self.net_file, pool_size=6, sor_rank=2, bubble_rank=3, gv_rank=1, stdout=out,
                     **kw)
        return out.getvalue()

    def test_report_cache_and_no_writes(self):
        first = self.run_cmd()
        self.assertIn("0 hits, 2 solved", first)
        self.assertEqual(len(os.listdir(self.cache)), 2)        # Selection Sunday + reveal
        self.assertIn("2 hits, 0 solved", self.run_cmd(sweep_w="0.5,0.6", sweep_tau="0,0.3"))
        self.assertIn("0 hits, 2 solved", self.run_cmd(margin_cap=10.0))   # C is part of the key
        self.assertEqual(len(os.listdir(self.cache)), 4)
        self.assertEqual(TeamSeasonRatings.all_objects.count(), 0)

        report = open(os.path.join(self.out, "report.md")).read()
        self.assertIn("- commit: `", report)
        self.assertIn("- data_fingerprint: `", report)
        rows = list(csv.DictReader(open(os.path.join(self.out, "selection_by_season.csv"))))
        self.assertEqual({r["config"] for r in rows},
                         {"AdjEM (prior)", "Résumé pillar", "WAB", "NET", "Default composite"})
        net = next(r for r in rows if r["config"] == "NET")
        self.assertAlmostEqual(float(net["top40_spearman"]), -1.0)            # the reversed fixture order
        self.assertEqual(net["hits"], "4")                                   # only 4 non-auto-bid teams exist
        rv = list(csv.DictReader(open(os.path.join(self.out, "reveals_by_season.csv"))))
        self.assertEqual(len(rv), 4)                                         # no NET on reveal dates
        self.assertNotIn("NET", {r["config"] for r in rv})

    def test_ineligible_file_drops_at_large_hits(self):
        self.run_cmd(ineligible_file=self.inel_file)
        rows = {r["config"]: r for r in csv.DictReader(open(os.path.join(self.out, "selection_by_season.csv")))}
        self.assertEqual(rows["NET"]["hits"], "3")             # 4 non-auto-bid teams, one of them ineligible
        self.assertIn("inel.csv", open(os.path.join(self.out, "report.md")).read())
        self.run_cmd(ineligible_file="")
        rows = {r["config"]: r for r in csv.DictReader(open(os.path.join(self.out, "selection_by_season.csv")))}
        self.assertEqual(rows["NET"]["hits"], "4")

    def test_resume_variants(self):
        self.run_cmd(resume_variants="qs=0.3/0.25/0.25/0.2;nogv=0.5/0.5/0/0")
        rows = {r["config"] for r in csv.DictReader(open(os.path.join(self.out, "selection_by_season.csv")))}
        self.assertTrue({"variant qs", "variant nogv"} <= rows)
        with self.assertRaisesRegex(CommandError, "SOR/WAB/GV/QS"):
            self.run_cmd(resume_variants="bad=0.5/0.5")

    def test_compare_report(self):
        self.run_cmd(compare=True, loso_folds="2010", loso_train_reveals="", resume_variants="eq=0.34/0.33/0.33/0")
        text = open(os.path.join(self.out, "compare.md")).read()
        self.assertIn("| config | objective | mean season objective | SS line MAE | reveal line MAE |", text)
        self.assertIn("| variant | objective | gap (default − variant) | seasons better | seasons worse | verdict |", text)
        self.assertIn("| variant eq |", text)
        self.assertIn("objective better than WAB", text)

    def test_reveal_inputs_use_the_data_cutoff(self):
        def reveal_dates():
            return sorted(f.split("_")[1] for f in os.listdir(self.cache) if f.startswith("2010_2010-0"))
        self.run_cmd(reveal_cutoff_file="")                       # no cutoff row: reveal date - 1
        self.assertIn("2010-01-31", reveal_dates())
        self.assertNotIn("2010-02-01", reveal_dates())
        cuts = os.path.join(os.path.dirname(self.out), "cuts.csv")
        with open(cuts, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["season", "reveal_date", "data_cutoff"])
            w.writerow([2010, "2010-02-01", "2010-01-05"])
        self.run_cmd(reveal_cutoff_file=cuts)
        self.assertIn("2010-01-05", reveal_dates())
        self.run_cmd(reveal_asof="reveal-date")                    # pre-fix behaviour, for reproduction
        self.assertIn("2010-02-01", reveal_dates())

    def test_data_change_during_run_is_flagged(self):
        from unittest import mock
        with mock.patch("ncaa.management.commands.backtest_power30.global_fingerprint", side_effect=["a", "b"]):
            err = StringIO()
            call_command("backtest_power30", out_dir=self.out, cache_dir=self.cache, seed_file=self.seed_file,
                         reveal_file=self.reveal_file, pool_size=6, sor_rank=2, bubble_rank=3, gv_rank=1,
                         stdout=StringIO(), stderr=err)
        self.assertIn("data changed during this run", err.getvalue())
        self.assertIn("data changed during this run", open(os.path.join(self.out, "report.md")).read())
        self.run_cmd()                                                     # unchanged data: no warning
        self.assertNotIn("data changed", open(os.path.join(self.out, "report.md")).read())

    def test_select_needs_fold_seasons(self):
        with self.assertRaisesRegex(CommandError, "--select"):
            self.run_cmd(select=True)

    def test_compare_needs_fold_seasons(self):
        with self.assertRaisesRegex(CommandError, "--compare"):
            self.run_cmd(compare=True)

    def test_fingerprint_follows_data(self):
        before = season_fingerprint(self.season)
        self.assertEqual(season_fingerprint(self.season), before)
        self.assertIn("0 hits, 2 solved", self.run_cmd())
        Game.objects.filter(source_game_id="res-late").update(home_score=91)   # any row of the season
        self.assertNotEqual(season_fingerprint(self.season), before)
        self.assertIn("0 hits, 2 solved", self.run_cmd())                        # both dates re-solve
        self.assertIn("2 hits, 0 solved", self.run_cmd())
