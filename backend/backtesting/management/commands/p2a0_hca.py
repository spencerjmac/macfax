"""
N1 P2a0: the solver's home/away factors from the as-of fitted HCA, to docs/model_status/prereg/N1_P2a0_hca.md.

Read-only on the database (the session is set read only); writes only under --out-dir.

    python manage.py p2a0_hca --out-dir ~/Workspace/macfax-runs/p2a0/run [--seasons 2024] [--smoke]

Runs V (the live spec) and VH on all 15 seasons, compares V with the P1 cache (run to run), judges VH against V.
--smoke: the given seasons only, convergence and V check, no tables.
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

P1_CACHE = Path("~/Workspace/macfax-runs/p1/cache").expanduser()


class Command(BaseCommand):
    help = "N1 P2a0 as-of fitted HCA in the solver's site factors (pre-registered)"

    def add_arguments(self, parser):
        parser.add_argument("--out-dir", required=True)
        parser.add_argument("--workers", type=int, default=0)
        parser.add_argument("--smoke", action="store_true")
        parser.add_argument("--seasons", type=int, nargs="*")
        parser.add_argument("--skip-start-check", action="store_true")

    def handle(self, *args, **opts):
        from backtesting.p1 import bars as pb
        from backtesting.p1 import run as pr
        from backtesting.p2a0 import bars as p2b
        from backtesting.p2a0 import run as p2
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
                "prereg": "docs/model_status/prereg/N1_P2a0_hca.md", "spec_v": list(p2.LIVE_V),
                "spec_vh": list(p2.LIVE_VH)}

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

        seasons = tuple(opts["seasons"] or wr.ALL_SEASONS)
        workers = opts["workers"] or wr.workers_default()
        runner = p2.Runner(out, workers, log)
        log("Season contexts")
        wr.setup(wr.ALL_SEASONS if not opts["smoke"] else seasons, log)
        pr.prepare_dev(seasons)
        meta["teams"] = {y: int(wr._CTX[y].d.n_teams) for y in seasons}

        sv, sx = p2.LIVE_V, p2.LIVE_VH
        log("V and VH solves")
        runner.ensure_full([(y, s) for y in seasons for s in (sv, sx)])

        # V run to run: the numpy harness does not read the changed production query; compare with the P1 cache
        vcheck = {}
        for y in seasons:
            p = P1_CACHE / f"{pr.key(y, sv)}.npz"
            if p.exists():
                with np.load(p) as z:
                    vcheck[y] = {k: float(np.max(np.abs(z[k] - runner.full[(y, sv)][k]))) for k in ("m0", "tot", "hca_cur")}
        meta["v_vs_p1_cache_max_abs_diff"] = vcheck
        log("V vs earlier P1 run (max |diff| m0, tot, hca_cur): " +
            "; ".join(f"{y} {max(v.values()):.2e}" for y, v in vcheck.items()))

        res = {"meta": meta}
        res["h"] = p2b.h_tables(runner, sv, sx) if not opts["smoke"] else []
        if opts["smoke"]:
            for y in seasons:
                r = runner.full[(y, sx)]
                log(f"  {y}: passes max {r['passes'].max()} mean {r['passes'].mean():.2f}; remaining max "
                    f"{r['remaining'].max():.4f}; f first/last {r['f_used'][0]:.5f}/{r['f_used'][-1]:.5f}")
            log(f"Smoke done in {time.time() - t0:.0f} s")
            return

        run_v = pb.records(runner, {y: sv for y in wr.ALL_SEASONS})
        run_x = pb.records(runner, {y: sx for y in wr.ALL_SEASONS})
        pb.save_games(run_v, out / "V")
        pb.save_games(run_x, out / "VH")
        t = p2b.tables(run_x, run_v)
        res["tables"] = t
        res["bar"] = p2b.bar(t)
        # V pooled MAE vs the P1-cached V under the same evaluation (run to run)
        res["shift"] = p2b.rating_shift(runner, sv, sx)
        self.finish(out, res, meta, t0, workers, log, lambda: self.md(res, pb, p2b))

    def finish(self, out, res, meta, t0, workers, log, md):
        meta["finished_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        meta["seconds"] = round(time.time() - t0, 1)
        meta["workers"] = workers
        (out / "p2a0.json").write_text(json.dumps(_jsonable(res), indent=1))
        (out / "p2a0.md").write_text(md())
        log(f"Done in {meta['seconds']} s. {out / 'p2a0.md'}")

    @staticmethod
    def md(res, pb, p2b) -> str:
        m, t, b = res["meta"], res["tables"], res["bar"]
        p = t["pooled"]
        L = ["# N1 P2a0: as-of fitted HCA in the solver's site factors", "",
             f"Pre-registration `{m['prereg']}`. Code {m['commit']}{' + uncommitted changes' if m['dirty'] else ''}. "
             f"Run {m['started_utc']} to {m['finished_utc']} ({m['seconds']} s, {m['workers']} workers), local DB, "
             "read-only session.", "",
             "Start check (numpy vs `compute_adjusted_ratings --as-of`, stop above 0.001): " +
             "; ".join(f"{r['season']} {r['cutoff']} {r['max_abs_diff']:.6f}" for r in m["start_check"]) + ".", "",
             f"V = `{tuple(m['spec_v'])}` with the hard-coded site factors, live constants in every season; "
             f"VH = the same with each day's site factor from the as-of blended HCA (per-day fixed point, ≤ 4 passes, "
             f"stop at |ΔH| < 0.01). Paired differences VH − V; SE = larger of paired game SE and season-block SE.", "",
             "V against the earlier P1 run of the same spec (numpy harness, run to run), max |diff| over the day arrays: " +
             ("; ".join(f"{y} {max(v.values()):.1e}" for y, v in m["v_vs_p1_cache_max_abs_diff"].items()) or "no cache") + ".", "",
             "## Bar", ""]
        r1 = b["1"]
        L += [f"1. Gain. (a) pooled Δ MAE {r1['pooled_d_mae']:+.4f} vs −2 SE = {-2 * r1['pooled_se']:.4f}: "
              f"**{'PASS' if r1['a'] else 'FAIL'}**. (b) Feb+Mar Δ MAE {r1['feb_mar_d_mae']:+.4f} vs −2 SE = {-2 * r1['feb_mar_se']:.4f}, "
              f"November Δ {r1['nov_d_mae']:+.4f} vs +1 SE = {r1['nov_se']:.4f}: **{'PASS' if r1['b'] else 'FAIL'}**. "
              f"Line 1: **{'PASS' if r1['pass'] else 'FAIL'}**.",
              f"2. Buckets worse than V by more than 1 SE: {b['2']['worse_by_more_than_1se'] or 'none'}: "
              f"**{'PASS' if b['2']['pass'] else 'FAIL'}**.",
              f"3. |totals bias| VH {abs(b['3']['bias_vh']):.3f} (signed {b['3']['bias_vh']:+.3f}) vs V {abs(b['3']['bias_v']):.3f} "
              f"({b['3']['bias_v']:+.3f}): **{'PASS' if b['3']['pass'] else 'FAIL'}**.",
              f"**VH against the bar: {'PASS' if b['all'] else 'FAIL'}.**", "",
              "## Pooled, 12 counted seasons", "",
              f"Games {p['n']}. MAE VH {pb.f(p['model']['mae'], 4)}, V {pb.f(p['base']['mae'], 4)}, last {pb.f(p['last']['mae'], 4)}. "
              f"Δ MAE VH − V {pb._d(p['vs_base_mae'], 4)} (game SE {pb.f(p['vs_base_mae']['se_game'], 4)}, block SE "
              f"{pb.f(p['vs_base_mae']['se_block'], 4)}), seasons VH better {p['vs_base_mae']['season_wins']}/12. "
              f"Brier VH {pb.f(p['model']['brier'], 4)}, V {pb.f(p['base']['brier'], 4)}; Δ {pb._d(p['vs_base_brier'], 5)}. "
              f"Totals bias VH {pb.f(t['totals']['x']['bias'], 3, True)}, V {pb.f(t['totals']['base']['bias'], 3, True)}; "
              f"totals MAE {pb.f(t['totals']['x']['mae'])} vs {pb.f(t['totals']['base']['mae'])}.", "",
              "Feb+Mar: " + f"Δ MAE {pb._d(t['feb_mar']['vs_base_mae'], 4)} on {t['feb_mar']['n']} games.", "",
              "## Per season (2012, 2013, 2021 apart)", ""]
        L += pb.compare_md(t["season"], "Season", "VH", "V")
        L += ["", "## By games played", ""] + pb.compare_md(t["gp"], "Bin", "VH", "V")
        L += ["", "## By month", ""] + pb.compare_md(t["month"], "Month", "VH", "V")
        L += ["", "## By predicted margin (V's prediction selects the games)", ""] + p2b.margin_md(t)
        L += ["", "## Tail bias", ""] + p2b.tail_md(t)
        L += ["", "## Hard-coded factors in points, stored HCA and the as-of H (points per game)", "",
              "H_hc = avg_ortg · (1/0.9862 − 1/1.0140) · avg_pace / 100 with the season's stored final national averages. "
              "As-of H = blend of the day's fitted HCA with the prior-season HCA (1800 games), for V's ratings and VH's.", "",
              "| Season | avg ORtg | avg pace | H_hc | Stored HCA | Prior HCA | H V first / mean / last | H VH first / mean / last |",
              "|---|---|---|---|---|---|---|---|"]
        for r in res["h"]:
            v, x = r["V"], r["VH"]
            L.append(f"| {r['season']} | {r['avg_ortg']:.2f} | {r['avg_pace']:.2f} | {r['hard_coded_points']:.3f} | "
                     f"{pb.f(r['stored_hca'])} | {r['prior_hca']:.3f} | {v['first']:.2f} / {v['mean']:.2f} / {v['last']:.2f} | "
                     f"{x['first']:.2f} / {x['mean']:.2f} / {x['last']:.2f} |")
        L += ["", "As-of H by month (mean over the days), V → VH:", "",
              "| Season | " + " | ".join(["Nov", "Dec", "Jan", "Feb", "Mar", "Apr"]) + " |", "|---|---|---|---|---|---|---|"]
        for r in res["h"]:
            L.append(f"| {r['season']} | " + " | ".join(
                f"{r['V']['month'][mo]:.2f} → {r['VH']['month'][mo]:.2f}" if r["V"]["month"][mo] is not None else "—"
                for mo in ["Nov", "Dec", "Jan", "Feb", "Mar", "Apr"]) + " |")
        L += ["", "## Convergence of the fixed point", "",
              "| Season | passes (max / mean) | remaining |ΔH| max | days not converged | f first / mean / last |",
              "|---|---|---|---|---|"]
        for r in res["h"]:
            f = r["f_used"]
            L.append(f"| {r['season']} | {r['passes_max']} / {r['passes_mean']:.2f} | {r['remaining_max']:.4f} | "
                     f"{r['not_converged_days']} | {f['first']:.5f} / {f['mean']:.5f} / {f['last']:.5f} |")
        L += ["", "## Team-rating shift VH − V at the season's last forecast day", "",
              "AdjEM = AdjO − AdjD. Home share = a team's home games over its non-neutral games before that day; "
              "home-heavy = top quartile, road-heavy = bottom quartile.", "",
              "| Season | Day | mean |ΔEM| | mean ΔEM | max |ΔEM| | corr(ΔEM, home share) | home-heavy mean ΔEM | road-heavy mean ΔEM |",
              "|---|---|---|---|---|---|---|---|"]
        for r in res["shift"]:
            L.append(f"| {r['season']} | {r['day']} | {r['mean_abs_d_em']:.3f} | {r['mean_d_em']:+.3f} | {r['max_abs_d_em']:.3f} | "
                     f"{r['corr_with_home_share']:+.3f} | {r['home_heavy_mean_d_em']:+.3f} | {r['road_heavy_mean_d_em']:+.3f} |")
        return "\n".join(L) + "\n"
