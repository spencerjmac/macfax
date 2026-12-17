"""
CR-1 isolation: no CFB model code reads a benchmark table (CFBD Elo, closing lines).

Benchmarks (CFBD pregame/weekly Elo, CFBGameLine, the CFBD /lines cache) are for backtests only. Three checks:
1. Static: the model modules never name a benchmark table, field or related name.
2. Static: every load_games call in a model module passes with_benchmarks=False.
3. Behaviour: load_games(with_benchmarks=False) never selects the Elo relation and returns no Elo fields, and
   the fit does not move when benchmark-looking fields are poisoned.
"""

import ast
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import numpy as np
from django.test import SimpleTestCase

from cfb.l1 import L1_V0, build_season, final_ratings, solve_season
from cfb.management.commands import cfb_backtest_l1

CFB = Path(__file__).resolve().parents[1]
API = CFB.parent / "api"
MODEL_FILES = [
    CFB / "l1.py", CFB / "cfp.py", CFB / "bracket.py", CFB / "ratings_table.py",
    CFB / "management/commands/cfb_rate_l1.py", CFB / "management/commands/cfb_cfp_project.py",
    CFB / "management/commands/cfb_render_cfp.py", CFB / "management/commands/cfb_build_cfp_tiles.py",
    API / "cfb_views.py",
]
# names of benchmark tables / fields / related names ('lines' is the CFBGameLine related name: attribute use only)
FORBIDDEN_NAMES = {"CFBDGameElo", "CFBDEloWeekly", "CFBGameLine", "cfbd_elo", "cfbd_elo_weekly", "elo_h", "elo_a",
                   "home_pregame_elo", "away_pregame_elo", "home_postgame_elo", "away_postgame_elo",
                   "closing_spreads", "spread", "spread_open", "over_under", "over_under_open"}
FORBIDDEN_ATTRS = FORBIDDEN_NAMES | {"lines"}


def offences(path: Path) -> list[str]:
    tree = ast.parse(path.read_text())
    bad = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id in FORBIDDEN_NAMES:
            bad.append(f"{path.name}:{node.lineno} name {node.id}")
        elif isinstance(node, ast.Attribute) and node.attr in FORBIDDEN_ATTRS:
            bad.append(f"{path.name}:{node.lineno} attribute .{node.attr}")
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for a in node.names:
                if a.name in FORBIDDEN_NAMES:
                    bad.append(f"{path.name}:{node.lineno} import {a.name}")
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            v = node.value
            if v in FORBIDDEN_ATTRS or v.startswith(("cfbd_elo__", "lines__", "cfbd_elo_weekly__")):
                bad.append(f"{path.name}:{node.lineno} string {v!r}")
    return bad


class NoBenchmarkInputsTests(SimpleTestCase):
    def test_model_files_exist(self):
        for p in MODEL_FILES:
            self.assertTrue(p.exists(), p)

    def test_model_modules_name_no_benchmark(self):
        bad = [b for p in MODEL_FILES for b in offences(p)]
        self.assertEqual(bad, [])

    def test_scanner_catches_a_benchmark_reference(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "x.py"
            f.write_text("from cfb.models import CFBGameLine\nq = g.lines.all()\nx = g.cfbd_elo.home_pregame_elo\n"
                         "y = qs.select_related('cfbd_elo')\n")
            self.assertGreaterEqual(len(offences(f)), 4)

    def test_model_load_games_calls_pass_with_benchmarks_false(self):
        for p in MODEL_FILES:
            for node in ast.walk(ast.parse(p.read_text())):
                if isinstance(node, ast.Call) and getattr(node.func, "id", getattr(node.func, "attr", "")) == "load_games":
                    kw = {k.arg: k.value for k in node.keywords}
                    self.assertIn("with_benchmarks", kw, f"{p.name}:{node.lineno}")
                    self.assertIs(getattr(kw["with_benchmarks"], "value", None), False, f"{p.name}:{node.lineno}")

    def test_load_games_without_benchmarks_does_not_select_elo(self):
        seen = {}

        class FakeQS:
            def select_related(self, *rel):
                seen["rel"] = rel
                return self

            def __iter__(self):
                return iter([])

        class FakeCFBD:
            def games(self, year):
                return []

        with mock.patch.object(cfb_backtest_l1.CFBGame.objects, "filter", return_value=FakeQS()):
            cfb_backtest_l1.load_games(FakeCFBD(), with_benchmarks=False)
        self.assertNotIn("cfbd_elo", seen["rel"])
        with mock.patch.object(cfb_backtest_l1.CFBGame.objects, "filter", return_value=FakeQS()):
            cfb_backtest_l1.load_games(FakeCFBD())
        self.assertIn("cfbd_elo", seen["rel"])

    def test_fit_ignores_poisoned_benchmark_fields(self):
        rng = np.random.default_rng(3)
        teams = list(range(1, 9))
        start = datetime(2025, 9, 1, 18, tzinfo=timezone.utc)
        games, gid = [], 1
        for r in range(6):
            order = rng.permutation(teams)
            for h, a in zip(order[::2], order[1::2]):
                games.append({"espn_id": gid, "home_id": int(h), "away_id": int(a), "is_neutral": False,
                              "home_level": "fbs", "away_level": "fbs", "home_points": int(20 + rng.integers(0, 20)),
                              "away_points": int(rng.integers(0, 30)), "start_date": start + timedelta(days=7 * r)})
                gid += 1
        poisoned = [dict(g, elo_h=1e9, elo_a=-1e9, spread=1e6, over_under=-5.0, cfbd_elo=object()) for g in games]
        a = final_ratings(build_season(2025, games), solve_season(build_season(2025, games), L1_V0, {}))
        s = build_season(2025, poisoned)
        b = final_ratings(s, solve_season(s, L1_V0, {}))
        self.assertEqual(a[1], b[1])
        for t in a[0]:
            self.assertEqual(a[0][t], b[0][t])
