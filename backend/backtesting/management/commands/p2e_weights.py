"""
N1 P2e: game weighting in the solver, to docs/model_status/prereg/N1_P2e_weights.md.

Read-only on the database (the session is set read only); writes only under --out-dir.

    python manage.py p2e_weights --out-dir ~/Workspace/macfax-runs/p2e/run
"""

from __future__ import annotations

import json
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from django.core.management.base import BaseCommand
from django.db import connection

from backtesting.management.commands.walkforward_ratings import _jsonable

P2B_CACHE = Path("~/Workspace/macfax-runs/p2b/run/cache").expanduser()
NAMES = {"sqrt": "G-sqrt (weight ∝ √possessions)", "equal": "G-equal (every game weighted equally)"}


class Command(BaseCommand):
    help = "N1 P2e game weighting (pre-registered)"

    def add_arguments(self, parser):
        parser.add_argument("--out-dir", required=True)
        parser.add_argument("--workers", type=int, default=0)
        parser.add_argument("--skip-start-check", action="store_true")

    def handle(self, *args, **opts):
        from backtesting.p1 import bars as pb
        from backtesting.p1 import run as pr
        from backtesting.p2a0 import bars as p2a0b
        from backtesting.p2b import bars as nb
        from backtesting.p2d import run as p2d
        from backtesting.p2e import run as p2
        from backtesting.walkforward import run as wr

        with connection.cursor() as cur:
            cur.execute("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY")
        out = Path(opts["out_dir"]).expanduser()
        out.mkdir(parents=True, exist_ok=True)
        log = lambda m: self.stdout.write(m)   # noqa: E731
        t0 = time.time()
        root = Path(__file__).resolve().parents[4]
        meta = {"started_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "commit": subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                                         cwd=root).stdout.strip(),
                "dirty": bool(subprocess.run(["git", "status", "--porcelain", "backend/backtesting", "backend/ncaa"],
                                             capture_output=True, text=True, cwd=root).stdout.strip()),
                "prereg": "docs/model_status/prereg/N1_P2e_weights.md", "spec_b": list(p2.BASE)}

        chk_file = out / "start_check.json"
        if opts["skip_start_check"] and chk_file.exists():
            chk = json.loads(chk_file.read_text())
        else:
            log("Start check: numpy solve vs compute_adjusted_ratings --as-of")
            chk = wr.start_check(out / "start_check")
            chk_file.write_text(json.dumps(_jsonable(chk), indent=1))
        for r in chk:
            log(f"  {r['season']} {r['cutoff']}: max |diff| {r['max_abs_diff']:.6f} ({r['teams']} teams)")
        if not all(r["pass"] for r in chk):
            raise SystemExit("STOP: the numpy solve differs from the production --as-of solve by more than 0.001")
        meta["start_check"] = chk
        meta["pipeline_config"] = wr.check_config()

        workers = opts["workers"] or wr.workers_default()
        runner = p2.Runner(out, workers, log)
        log("Season contexts")
        wr.setup(wr.ALL_SEASONS, log)
        pr.prepare_dev(wr.ALL_SEASONS)
        p2d.prepare(wr.ALL_SEASONS, lambda m: None)
        specs = {"sqrt": p2.SPEC_SQRT, "equal": p2.SPEC_EQUAL}
        log("B and the two candidate solves")
        runner.ensure_full([(y, s) for y in wr.ALL_SEASONS for s in (p2.BASE, *specs.values())])
        chk2 = {}
        for y in wr.ALL_SEASONS:
            p = P2B_CACHE / f"{pr.key(y, p2.BASE)}.npz"
            if p.exists():
                with np.load(p) as z:
                    chk2[y] = max(float(np.max(np.abs(z[k] - runner.full[(y, p2.BASE)][k]))) for k in ("m0", "tot", "hca_cur"))
        meta["b_vs_p2b_max_abs_diff"] = chk2
        log(f"B vs the P2b run (max |diff|): {max(chk2.values()):.1e}")
        meta["size"] = p2.size_of_change()

        run_b = pb.records(runner, {y: p2.BASE for y in wr.ALL_SEASONS})
        pb.save_games(run_b, out / "B")
        res = {"meta": meta, "candidates": {}}
        for k, spec in specs.items():
            run_x = pb.records(runner, {y: spec for y in wr.ALL_SEASONS})
            pb.save_games(run_x, out / f"G_{k}")
            t = p2a0b.tables(run_x, run_b, label=f"G-{k}")
            res["candidates"][k] = {"tables": t, "bar": nb.bar(t)}
        self.finish(out, res, meta, t0, workers, log, lambda: self.md(res, pb, p2a0b))

    def finish(self, out, res, meta, t0, workers, log, md):
        meta["finished_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        meta["seconds"] = round(time.time() - t0, 1)
        meta["workers"] = workers
        (out / "p2e.json").write_text(json.dumps(_jsonable(res), indent=1))
        (out / "p2e.md").write_text(md())
        log(f"Done in {meta['seconds']} s. {out / 'p2e.md'}")

    @staticmethod
    def md(res, pb, p2a0b) -> str:
        m = res["meta"]
        s = m["size"]
        L = ["# N1 P2e: game weighting in the solver", "",
             f"Pre-registration `{m['prereg']}`. Code {m['commit']}{' + uncommitted changes' if m['dirty'] else ''}. "
             f"Run {m['started_utc']} to {m['finished_utc']} ({m['seconds']} s, {m['workers']} workers), local DB, "
             "read-only session.", "",
             "Start check (numpy vs `compute_adjusted_ratings --as-of`, stop above 0.001): " +
             "; ".join(f"{r['season']} {r['cutoff']} {r['max_abs_diff']:.6f}" for r in m["start_check"]) + ".", "",
             f"B = V+d2 at r 0.25, possession-weighted = `{tuple(m['spec_b'])}`. Candidates: game weight base avg_pace·(poss/avg_pace)^e with e = 0.5 "
             "(G-sqrt) and e = 0 (G-equal); nothing tuned. Paired differences candidate − B; SE = larger of paired game SE and season-block SE. "
             "Line 2 is the revised line (no bucket worse by more than 2 SE, at most one by more than 1 SE).", "",
             f"Checks: B against the P2b run, max |diff| of the day arrays {max(m['b_vs_p2b_max_abs_diff'].values()):.1e}.", "",
             "Size of the change on the last forecast day of 2026 (" + s["day"] + f"): weights' coefficient of variation: possessions {s['cv_weights']['poss']:.3f}, "
             f"√possessions {s['cv_weights']['sqrt']:.3f}, equal 0. AdjEM against B: G-sqrt correlation {s['sqrt_corr']:.5f}, mean |Δ| {s['sqrt_mean_abs']:.3f}, "
             f"max |Δ| {s['sqrt_max_abs']:.3f}; G-equal correlation {s['equal_corr']:.5f}, mean |Δ| {s['equal_mean_abs']:.3f}, max |Δ| {s['equal_max_abs']:.3f}.", "",
             "## Bar summary", "",
             "| Candidate | Pooled Δ MAE vs B ± SE | Seasons better | Line 1 gain | Line 2 buckets | Line 3 totals | Result |", "|---|---|---|---|---|---|---|"]
        for k, r in res["candidates"].items():
            b, p = r["bar"], r["tables"]["pooled"]
            L.append(f"| {NAMES[k]} | {pb._d(p['vs_base_mae'], 4)} | {p['vs_base_mae']['season_wins']}/12 | {'PASS' if b['1']['pass'] else 'FAIL'} | "
                     f"{'PASS' if b['2']['pass'] else 'FAIL'} | {'PASS' if b['3']['pass'] else 'FAIL'} | **{'PASS' if b['all'] else 'FAIL'}** |")
        for k, r in res["candidates"].items():
            t, b, p = r["tables"], r["bar"], r["tables"]["pooled"]
            lab = f"G-{k}"
            r1 = b["1"]
            L += ["", f"# {NAMES[k]}", "", "## Bar", "",
                  f"1. Gain. (a) pooled Δ MAE {r1['pooled_d_mae']:+.4f} vs −2 SE = {-2 * r1['pooled_se']:.4f}: **{'PASS' if r1['a'] else 'FAIL'}**. "
                  f"(b) Feb+Mar Δ MAE {r1['feb_mar_d_mae']:+.4f} vs −2 SE = {-2 * r1['feb_mar_se']:.4f}, November Δ {r1['nov_d_mae']:+.4f} vs +1 SE = {r1['nov_se']:.4f}: "
                  f"**{'PASS' if r1['b'] else 'FAIL'}**. Line 1: **{'PASS' if r1['pass'] else 'FAIL'}**.",
                  f"2. Buckets worse than B by more than 2 SE: {b['2']['worse_by_more_than_2se'] or 'none'}; worse by more than 1 SE: "
                  f"{b['2']['worse_by_more_than_1se'] or 'none'} (limit one): **{'PASS' if b['2']['pass'] else 'FAIL'}**. "
                  f"(Old line 2, any bucket over 1 SE: {'PASS' if b['2_old']['pass'] else 'FAIL'}.)",
                  f"3. |totals bias| {lab} {abs(b['3']['bias_vh']):.3f} (signed {b['3']['bias_vh']:+.3f}) vs B {abs(b['3']['bias_v']):.3f} ({b['3']['bias_v']:+.3f}): "
                  f"**{'PASS' if b['3']['pass'] else 'FAIL'}**.",
                  f"**{lab} against the bar: {'PASS' if b['all'] else 'FAIL'}.**", "",
                  "## Pooled, 12 counted seasons", "",
                  f"Games {p['n']}. MAE {lab} {pb.f(p['model']['mae'], 4)}, B {pb.f(p['base']['mae'], 4)}, last {pb.f(p['last']['mae'], 4)}. "
                  f"Δ MAE {lab} − B {pb._d(p['vs_base_mae'], 4)} (game SE {pb.f(p['vs_base_mae']['se_game'], 4)}, block SE "
                  f"{pb.f(p['vs_base_mae']['se_block'], 4)}), seasons {lab} better {p['vs_base_mae']['season_wins']}/12. "
                  f"Brier {lab} {pb.f(p['model']['brier'], 4)}, B {pb.f(p['base']['brier'], 4)}; Δ {pb._d(p['vs_base_brier'], 5)}. "
                  f"Totals bias {lab} {pb.f(t['totals']['x']['bias'], 3, True)}, B {pb.f(t['totals']['base']['bias'], 3, True)}; "
                  f"totals MAE {pb.f(t['totals']['x']['mae'])} vs {pb.f(t['totals']['base']['mae'])}.", "",
                  f"Feb+Mar: Δ MAE {pb._d(t['feb_mar']['vs_base_mae'], 4)} on {t['feb_mar']['n']} games.", "",
                  "## Per season (2012, 2013, 2021 apart)", ""]
            L += pb.compare_md(t["season"], "Season", lab, "B")
            L += ["", "## By games played", ""] + pb.compare_md(t["gp"], "Bin", lab, "B")
            L += ["", "## By month", ""] + pb.compare_md(t["month"], "Month", lab, "B")
            L += ["", "## By predicted margin (B's prediction selects the games)", ""] + p2a0b.margin_md(t, lab)
            L += ["", "## Tail bias (candidate against B)", ""] + p2a0b.tail_md(t, lab) + [""]
        return "\n".join(L) + "\n"
