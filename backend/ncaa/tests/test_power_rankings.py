"""
Power 30 production rankings (Task 10a, v2 on 2026-12-09): power30_config, power30_qa, compute_power_rankings.

Invariants pinned here:
- v1: stored ranks equal compute_power30 run with the same constants (résumé only, tau 0, uncapped game value).
- v2 (the default): score = 0.5 z(résumé score) + 0.5 z(power pillar), z-scored on the pool; the order equals the
  research harness's (power30_ap.blend_positions on the same inputs); --version v1 is still selectable.
- One row per team with games per (season, date, version); rerunning a date replaces that version's rows only.
- prev_rank comes from the previous stored date of the same version; QA alerts compare with it and never block.
- Bubble rank 61 through 2026, 70 from 2027.
- Overall record counts every final game (incl. non-D-I); the D-I record only D-I v D-I games.
- Uncapped game value = plain point difference.
The synthetic league has 6 teams, so the benchmark ranks are patched down (v1 uses SOR 25 / bubble 61 / GV 5).
"""
import csv
import os
import tempfile
from datetime import date
from io import StringIO
from unittest import mock

import numpy as np
from django.core.management import CommandError, call_command
from django.test import SimpleTestCase, TestCase

from ncaa.analytics import power30_config as cfg
from ncaa.analytics.power30 import blend_v2, build_power30
from ncaa.analytics.power30_ap import blend_positions, zscores
from ncaa.analytics.power30_qa import qa_check
from ncaa.analytics.resume import game_value
from ncaa.models import PowerRanking, PowerRankingRun, Season
from ncaa.tests.test_resume import build_league

SMALL = dict(SOR_RANK=2, GV_RANK=1, POOL_SIZE=6)


def small_config():
    patches = [mock.patch.object(cfg, k, v) for k, v in SMALL.items()]
    patches.append(mock.patch.object(cfg, "bubble_rank", lambda y: 3))
    return patches


class ConfigTests(SimpleTestCase):
    def test_v1_constants(self):
        self.assertEqual((cfg.SOR_WEIGHT, cfg.WAB_WEIGHT, cfg.GV_WEIGHT), (0.35, 0.30, 0.35))
        self.assertEqual((cfg.POWER_WEIGHT, cfg.RESUME_WEIGHT, cfg.TAU, cfg.POOL_SIZE), (0.0, 1.0, 0.0, 100))
        self.assertIsNone(cfg.MARGIN_CAP)
        self.assertEqual((cfg.SOR_RANK, cfg.GV_RANK), (25, 5))

    def test_bubble_switch_2027(self):
        self.assertEqual([cfg.bubble_rank(y) for y in (2012, 2026, 2027, 2030)], [61, 61, 70, 70])

    def test_uncapped_game_value(self):
        self.assertEqual(game_value(40, 5, None), 35)
        self.assertAlmostEqual(game_value(40, 5, 15), (15 - 5) / 30)

    def test_median_limit_by_month(self):
        self.assertEqual([cfg.median_delta_limit(date(2026, m, 2)) for m in (11, 12, 1, 2, 3)], [4, 4, 4, 3, 3])

    def test_v2_is_the_default_and_v1_stays_selectable(self):
        self.assertEqual((cfg.DEFAULT_VERSION, cfg.VERSIONS, cfg.V2_RESUME_WEIGHT), ("v2", ("v1", "v2"), 0.5))
        self.assertEqual(cfg.VERSION, "v1")
        from ncaa.management.commands.compute_power_rankings import config_snapshot
        self.assertEqual(config_snapshot(2027)["version"], "v2")
        self.assertEqual(config_snapshot(2027)["power_weight"], 0.5)
        v1 = config_snapshot(2027, "v1")
        self.assertEqual((v1["version"], v1["power_weight"]), ("v1", 0.0))
        for k in ("sor_weight", "wab_weight", "gv_weight", "tau", "pool_size", "margin_cap", "sor_rank", "gv_rank",
                  "bubble_rank"):
            self.assertEqual(v1[k], config_snapshot(2027, "v2")[k], k)          # same inputs for both versions
        with self.assertRaises(ValueError):
            config_snapshot(2027, "v3")

    def test_qa_thresholds_unchanged(self):
        self.assertEqual((cfg.QA_TOP, cfg.QA_TOP_SMALL, cfg.QA_TURNOVER, cfg.QA_TOP10_MOVE), (30, 10, 8, 15))
        self.assertEqual((cfg.QA_MEDIAN_DELTA_DEC_JAN, cfg.QA_MEDIAN_DELTA_FEB_MAR), (4, 3))


def synthetic_teams(n=14, seed=7):
    """n teams whose résumé inputs and AdjEM rise together with noise, so the pillars differ but agree in sign."""
    rng = np.random.default_rng(seed)
    base = np.linspace(2.0, -2.0, n)
    teams = {}
    for i, b in enumerate(base, start=1):
        teams[100 + i] = {"games": 20, "sor_logit": float(-(b + rng.normal(0, .5))), "wab": float(b + rng.normal(0, .5)),
                          "game_value": float(b + rng.normal(0, .5)), "adj_em_prior": float(10 * b + rng.normal(0, 4)),
                          "adj_em_no_prior": float(10 * b + rng.normal(0, 4))}
    return teams


class BlendV2Tests(SimpleTestCase):
    def rows(self, teams, pool_size=8):
        rows, _ = build_power30(teams, {}, pool_size=pool_size, w_resume=1.0, tau=0.0)
        return rows

    def test_score_is_half_z_resume_plus_half_z_power_on_the_pool(self):
        rows = self.rows(synthetic_teams())
        out = blend_v2(rows)
        pool = [r["team_id"] for r in rows if r["in_pool"]]
        self.assertLess(len(pool), len(rows))                              # a real pool: z uses only its members
        for key, z in (("resume_score", "z_resume"), ("power_score", "z_power")):
            arr = np.array([r[key] for r in rows if r["in_pool"]])
            for r in out:
                self.assertAlmostEqual(r[z], (r[key] - arr.mean()) / arr.std(), places=12)
        for r in out:
            self.assertAlmostEqual(r["composite"], 0.5 * r["z_resume"] + 0.5 * r["z_power"], places=12)
        self.assertEqual([r["rank"] for r in out], list(range(1, len(out) + 1)))
        self.assertEqual([r["composite"] for r in out], sorted((r["composite"] for r in out), reverse=True))

    def test_order_equals_the_research_harness(self):
        rows = self.rows(synthetic_teams())
        pool = [r["team_id"] for r in rows if r["in_pool"]]
        zr = zscores({r["team_id"]: r["resume_score"] for r in rows}, pool)
        zp = zscores({r["team_id"]: r["power_score"] for r in rows}, pool)
        harness = blend_positions(zr, zp, 0.5)
        got = {r["team_id"]: r["rank"] for r in blend_v2(rows)}
        self.assertEqual(got, harness)

    def test_component_ranks_and_weight(self):
        rows = self.rows(synthetic_teams())
        out = {r["team_id"]: r for r in blend_v2(rows)}
        by_res = sorted(out, key=lambda t: (-out[t]["z_resume"], t))
        by_pow = sorted(out, key=lambda t: (-out[t]["z_power"], t))
        self.assertEqual([out[t]["resume_rank"] for t in by_res], list(range(1, len(out) + 1)))
        self.assertEqual([out[t]["power_pillar_rank"] for t in by_pow], list(range(1, len(out) + 1)))
        all_resume = {r["team_id"]: r["rank"] for r in blend_v2(rows, 1.0)}
        self.assertEqual(all_resume, {t: out[t]["resume_rank"] for t in out})       # w = 1 is the résumé order
        self.assertNotEqual({t: o["rank"] for t, o in out.items()}, all_resume)     # and 0.5 is not

    def test_input_rows_untouched_and_ties_go_to_team_id(self):
        teams = {t: dict(d) for t, d in synthetic_teams(6).items()}
        rows = self.rows(teams, pool_size=6)
        before = [dict(r) for r in rows]
        blend_v2(rows)
        self.assertEqual(rows, before)
        tied = [dict(r, resume_score=1.0, power_score=1.0) for r in rows[:3]] + \
               [dict(r, resume_score=0.0, power_score=0.0) for r in rows[3:]]
        self.assertEqual([r["team_id"] for r in blend_v2(tied)[:3]], sorted(r["team_id"] for r in tied[:3]))


class QATests(SimpleTestCase):
    def test_first_date_has_nothing_to_compare(self):
        self.assertEqual(qa_check({}, list(range(1, 50)), date(2026, 1, 5)), ({"compared": False}, []))

    def test_quiet_week(self):
        order = list(range(1, 50))
        metrics, flags = qa_check({t: t for t in order}, order, date(2026, 1, 5))
        self.assertEqual((metrics["median_delta_top30"], metrics["turnover_top30"], flags), (0, 0, []))

    def test_each_alert(self):
        prev = {t: t for t in range(1, 60)}
        # reverse the top 30: median |Δ| 15 (> 4), no turnover; team 1 goes 1 -> 30 and 30 -> 1 (top-10 moves)
        cur = list(range(30, 0, -1)) + list(range(31, 60))
        metrics, flags = qa_check(prev, cur, date(2026, 1, 5))
        self.assertGreater(metrics["median_delta_top30"], 4)
        self.assertTrue(any(f.startswith("median") for f in flags))
        self.assertTrue(any("top-10 move: team 1 1→30" == f for f in flags))
        # swap ranks 1-9 with 41-49: turnover 9 (> 8)
        cur2 = list(range(41, 50)) + list(range(10, 41)) + list(range(1, 10)) + list(range(50, 60))
        metrics2, flags2 = qa_check(prev, cur2, date(2026, 3, 2))
        self.assertEqual(metrics2["turnover_top30"], 9)
        self.assertTrue(any(f.startswith("top-30 turnover = 9") for f in flags2))

    def test_before_dec_1_is_informational(self):
        prev = {t: t for t in range(1, 60)}
        cur = list(range(30, 0, -1)) + list(range(31, 60))
        metrics, flags = qa_check(prev, cur, date(2026, 11, 29))
        self.assertEqual(flags, [])
        self.assertTrue(metrics["informational"])
        self.assertTrue(any(f.startswith("median") for f in metrics["informational_flags"]))
        for on_or_after in (date(2026, 12, 1), date(2027, 3, 14)):
            metrics, flags = qa_check(prev, cur, on_or_after)
            self.assertFalse(metrics["informational"])
            self.assertNotIn("informational_flags", metrics)
            self.assertTrue(flags)

    def test_feb_limit_is_three(self):
        prev = {t: t for t in range(1, 60)}
        shifted = list(range(1, 60))
        shifted[0:30] = [((t + 4) % 30) + 1 for t in range(30)]   # rotate the top 30: 26 teams move 4 places
        m_jan, f_jan = qa_check(prev, shifted, date(2026, 1, 5))
        m_feb, f_feb = qa_check(prev, shifted, date(2026, 2, 2))
        self.assertEqual(m_jan["median_delta_top30"], 4)
        self.assertFalse(any(f.startswith("median") for f in f_jan))   # 4 is not > 4
        self.assertTrue(any(f.startswith("median") for f in f_feb))    # 4 > 3


class CommandTests(TestCase):
    def setUp(self):
        build_league(self)
        self.patches = small_config()
        for p in self.patches:
            p.start()
        self.addCleanup(lambda: [p.stop() for p in self.patches])

    def run_cmd(self, as_of, **kw):
        out = StringIO()
        call_command("compute_power_rankings", season=2010, as_of=as_of, stdout=out, **kw)
        return out.getvalue()

    def test_default_version_is_v2_and_stores_it(self):
        out = self.run_cmd(date(2010, 3, 14))
        self.assertIn("Power 30 v2", out)
        run = PowerRankingRun.objects.get(as_of_date=date(2010, 3, 14))
        self.assertEqual((run.version, run.config["version"], run.config["power_weight"]), ("v2", "v2", 0.5))
        rows = PowerRanking.objects.filter(as_of_date=date(2010, 3, 14))
        self.assertEqual(set(rows.values_list("version", flat=True)), {"v2"})
        for r in rows:
            self.assertAlmostEqual(r.score, 0.5 * r.resume_z + 0.5 * r.power_z, places=12)
            self.assertIsNotNone(r.resume_rank)
            self.assertIsNotNone(r.power_pillar_rank)

    def test_v2_order_equals_the_harness_on_the_same_inputs(self):
        """compute_power_rankings v2 vs the research path (power30_inputs -> build_power30 w=1 -> pool z -> 0.5/0.5)."""
        from ncaa.management.commands.compute_power30 import power30_inputs
        as_of = date(2010, 3, 14)
        self.run_cmd(as_of)
        inp = power30_inputs(2010, as_of, sor_rank=2, bubble_rank=3, gv_rank=1, margin_cap=None)
        rows, _ = build_power30(inp["teams"], inp["wins"], pool_size=6, w_resume=1.0, tau=0.0)
        pool = [r["team_id"] for r in rows if r["in_pool"]]
        harness = blend_positions(zscores({r["team_id"]: r["resume_score"] for r in rows}, pool),
                                  zscores({r["team_id"]: r["power_score"] for r in rows}, pool), 0.5)
        got = dict(PowerRanking.objects.filter(as_of_date=as_of, version="v2").values_list("team_id", "rank"))
        self.assertEqual(got, harness)

    def test_v1_stays_selectable_and_coexists_with_v2(self):
        d = date(2010, 3, 14)
        self.run_cmd(d, version="v1")
        self.run_cmd(d)
        self.assertEqual(PowerRankingRun.objects.filter(as_of_date=d).count(), 2)
        self.assertEqual(sorted(PowerRankingRun.objects.filter(as_of_date=d).values_list("version", flat=True)),
                         ["v1", "v2"])
        v1 = PowerRanking.objects.filter(as_of_date=d, version="v1")
        self.assertEqual((v1.count(), PowerRanking.objects.filter(as_of_date=d, version="v2").count()), (6, 6))
        self.assertEqual(set(v1.values_list("resume_rank", flat=True)), {None})      # v1 rows carry no components
        v1_ranks = dict(v1.values_list("team_id", "rank"))
        self.run_cmd(d)                                                              # rerun v2: v1 rows stay
        self.assertEqual(dict(PowerRanking.objects.filter(as_of_date=d, version="v1").values_list("team_id", "rank")),
                         v1_ranks)
        self.assertEqual(PowerRanking.objects.filter(as_of_date=d, version="v2").count(), 6)

    def test_prev_rank_is_per_version(self):
        self.run_cmd(date(2010, 2, 1), version="v1")
        self.run_cmd(date(2010, 3, 2))                                              # v2: nothing earlier of its own
        run = PowerRankingRun.objects.get(as_of_date=date(2010, 3, 2), version="v2")
        self.assertIsNone(run.prev_date)
        self.assertEqual(set(PowerRanking.objects.filter(as_of_date=date(2010, 3, 2)).values_list("prev_rank", flat=True)),
                         {None})
        self.run_cmd(date(2010, 3, 14))
        self.assertEqual(PowerRankingRun.objects.get(as_of_date=date(2010, 3, 14), version="v2").prev_date,
                         date(2010, 3, 2))

    def test_unknown_version_is_refused(self):
        with self.assertRaises(CommandError):                                      # the command line: argparse choices
            call_command("compute_power_rankings", "--season", "2010", "--as-of", "2010-03-14", "--version", "v3",
                         stdout=StringIO(), stderr=StringIO())
        with self.assertRaises(ValueError):                                        # called from Python
            self.run_cmd(date(2010, 3, 14), version="v3")
        self.assertEqual(PowerRankingRun.objects.count(), 0)

    def test_ranks_match_compute_power30(self):
        self.run_cmd(date(2010, 3, 14), version="v1")
        path = os.path.join(tempfile.mkdtemp(), "p30.csv")
        call_command("compute_power30", season=2010, as_of=date(2010, 3, 14), out=path, pool_size=6, sor_rank=2,
                     bubble_rank=3, gv_rank=1, margin_cap=None, resume_weight=1.0, tau=0.0, stdout=StringIO())
        ref = {int(r["team_id"]): int(r["rank"]) for r in csv.DictReader(open(path))}
        got = dict(PowerRanking.objects.filter(as_of_date=date(2010, 3, 14)).values_list("team_id", "rank"))
        self.assertEqual(got, ref)
        run = PowerRankingRun.objects.get(as_of_date=date(2010, 3, 14))
        self.assertEqual((run.version, run.n_teams, run.config["margin_cap"]), ("v1", 6, None))

    def test_one_row_per_team_and_rerun_replaces(self):
        self.run_cmd(date(2010, 2, 1))
        self.run_cmd(date(2010, 2, 1))
        rows = PowerRanking.objects.filter(as_of_date=date(2010, 2, 1))
        self.assertEqual(rows.count(), 6)                                    # Exie (not D-I that season) absent
        self.assertEqual(sorted(rows.values_list("rank", flat=True)), list(range(1, 7)))
        self.assertEqual(PowerRankingRun.objects.count(), 1)
        alpha = rows.get(team__slug="alpha")
        self.assertEqual((alpha.di_wins, alpha.di_losses), (3, 0))           # D-I v D-I only (the model)
        self.assertEqual((alpha.overall_wins, alpha.overall_losses), (4, 0))  # + the win over non-D-I Exie
        self.assertTrue(alpha.eligible)

    def test_dry_run_writes_nothing(self):
        out = self.run_cmd(date(2010, 2, 1), dry_run=True)
        self.assertIn("DRY RUN", out)
        self.assertEqual(PowerRanking.objects.count(), 0)
        self.assertEqual(PowerRankingRun.objects.count(), 0)

    def test_prev_rank_games_and_qa_on_two_dates(self):
        self.run_cmd(date(2010, 2, 1))
        out = self.run_cmd(date(2010, 3, 2))                                # Zeta beat Alpha 90-50 on 3-01
        first = dict(PowerRanking.objects.filter(as_of_date=date(2010, 2, 1)).values_list("team_id", "rank"))
        second = PowerRanking.objects.filter(as_of_date=date(2010, 3, 2))
        for r in second:
            self.assertEqual(r.prev_rank, first[r.team_id])
        alpha = second.get(team__slug="alpha")
        self.assertEqual((alpha.overall_wins, alpha.overall_losses, alpha.di_wins, alpha.di_losses), (4, 1, 3, 1))
        self.assertEqual(alpha.games_since_prev, [{"date": "2010-03-01", "opponent_id": self.t[5].id,
                                                   "opponent": "Zeta", "site": "A", "result": "L", "score": "50-90"}])
        self.assertEqual(second.get(team__slug="beta").games_since_prev, [])
        run = PowerRankingRun.objects.get(as_of_date=date(2010, 3, 2))
        self.assertEqual(run.prev_date, date(2010, 2, 1))
        self.assertTrue(run.qa_metrics["compared"])
        self.assertIn("QA vs 2010-02-01", out)
        # a date before both has no previous date
        self.run_cmd(date(2010, 1, 15))
        self.assertIsNone(PowerRankingRun.objects.get(as_of_date=date(2010, 1, 15)).prev_date)

    def test_series_vs_neighbors(self):
        self.run_cmd(date(2010, 2, 1))
        rows = {r.team_id: r for r in PowerRanking.objects.filter(as_of_date=date(2010, 2, 1))}
        by_rank = {r.rank: r for r in rows.values()}
        top = by_rank[1]
        self.assertEqual(list(top.series_vs_neighbors), [str(by_rank[2].team_id)])     # no rank 0
        mid = by_rank[3].series_vs_neighbors
        self.assertEqual(set(mid), {str(by_rank[2].team_id), str(by_rank[4].team_id)})
        for n, s in mid.items():
            self.assertEqual(s["wins"] + s["losses"], len(s["games"]))

    def test_qa_flags_are_alerts_not_blocks(self):
        self.run_cmd(date(2010, 2, 1))
        with mock.patch.object(cfg, "QA_TOP10_MOVE", 1), mock.patch.object(cfg, "QA_TOP_SMALL", 6):
            self.run_cmd(date(2010, 3, 2))
        run = PowerRankingRun.objects.get(as_of_date=date(2010, 3, 2))
        self.assertTrue(run.qa_flags)                                       # flagged...
        self.assertEqual(PowerRanking.objects.filter(as_of_date=date(2010, 3, 2)).count(), 6)   # ...and stored


class BubbleSwitchCommandTests(TestCase):
    def test_2027_uses_bubble_70(self):
        Season.objects.create(year=2027, display_name="2026-27", is_current=False)
        seen = {}

        def fake_inputs(year, as_of, **kw):
            seen.update(kw)
            raise RuntimeError("stop")

        with mock.patch("ncaa.management.commands.compute_power_rankings.power30_inputs", fake_inputs):
            with self.assertRaises(RuntimeError):
                call_command("compute_power_rankings", season=2027, as_of=date(2027, 1, 5), stdout=StringIO())
        self.assertEqual(seen["bubble_rank"], 70)
        self.assertIsNone(seen["margin_cap"])
        self.assertEqual((seen["sor_rank"], seen["gv_rank"]), (25, 5))
