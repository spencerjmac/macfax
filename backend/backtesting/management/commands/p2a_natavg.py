"""
N1 P2a: each game measured against the national average of its own date, to docs/model_status/prereg/N1_P2a_natavg.md.

Read-only on the database (the session is set read only); writes only under --out-dir.

    python manage.py p2a_natavg --out-dir ~/Workspace/macfax-runs/p2a/run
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

P2A0_CACHE = Path("~/Workspace/macfax-runs/p2a0/run/cache").expanduser()
NAMES = {"a": "VN-a (season to date)", "b": "VN-b (trailing 21 days)"}


class Command(BaseCommand):
    help = "N1 P2a per-date national average in the solve (pre-registered)"

    def add_arguments(self, parser):
        parser.add_argument("--out-dir", required=True)
        parser.add_argument("--workers", type=int, default=0)
        parser.add_argument("--skip-start-check", action="store_true")

    def handle(self, *args, **opts):
        from backtesting.p1 import bars as pb
        from backtesting.p1 import run as pr
        from backtesting.p2a import bars as nb
        from backtesting.p2a import run as p2
        from backtesting.p2a0 import bars as p2b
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
                "prereg": "docs/model_status/prereg/N1_P2a_natavg.md", "spec_v": list(p2.LIVE_V),
                "spec_a": list(p2.SPEC_A), "spec_b": list(p2.SPEC_B)}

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
        p2.prepare(wr.ALL_SEASONS)
        meta["teams"] = {y: int(wr._CTX[y].d.n_teams) for y in wr.ALL_SEASONS}

        asof = nb.a_equals_asof()
        meta["a_vs_natavg_max_abs_diff"] = asof
        log("A(E) of (a) at E = D-1 vs the 1b-3 as-of average, max |diff|: " +
            "; ".join(f"{y} {v:.1e}" for y, v in asof.items() if v is not None))
        if any(v is not None and v > 1e-9 for v in asof.values()):
            raise SystemExit("STOP: variant (a) at E = D-1 differs from the as-of national average by more than 1e-9")

        sv = p2.LIVE_V
        specs = {"a": p2.SPEC_A, "b": p2.SPEC_B}
        log("V, VN-a and VN-b solves")
        runner.ensure_full([(y, s) for y in wr.ALL_SEASONS for s in (sv, *specs.values())])

        vcheck = {}
        for y in wr.ALL_SEASONS:
            p = P2A0_CACHE / f"{pr.key(y, sv)}.npz"
            if p.exists():
                with np.load(p) as z:
                    vcheck[y] = {k: float(np.max(np.abs(z[k] - runner.full[(y, sv)][k]))) for k in ("m0", "tot", "hca_cur")}
        meta["v_vs_p2a0_max_abs_diff"] = vcheck
        log("V vs the P2a0 run (max |diff|): " + "; ".join(f"{y} {max(v.values()):.1e}" for y, v in vcheck.items()))

        run_v = pb.records(runner, {y: sv for y in wr.ALL_SEASONS})
        pb.save_games(run_v, out / "V")
        res = {"meta": meta, "variants": {}}
        for v, spec in specs.items():
            run_x = pb.records(runner, {y: spec for y in wr.ALL_SEASONS})
            pb.save_games(run_x, out / f"VN_{v}")
            t = p2b.tables(run_x, run_v, label=f"VN-{v}")
            res["variants"][v] = {"tables": t, "bar": p2b.bar(t), "correction": nb.correction(v),
                                  "shift": nb.rating_shift(runner, v)}
        self.finish(out, res, meta, t0, workers, log, lambda: self.md(res, pb, p2b))

    def finish(self, out, res, meta, t0, workers, log, md):
        meta["finished_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        meta["seconds"] = round(time.time() - t0, 1)
        meta["workers"] = workers
        (out / "p2a.json").write_text(json.dumps(_jsonable(res), indent=1))
        (out / "p2a.md").write_text(md())
        log(f"Done in {meta['seconds']} s. {out / 'p2a.md'}")

    @staticmethod
    def md(res, pb, p2b) -> str:
        m = res["meta"]
        L = ["# N1 P2a: each game measured against the national average of its own date", "",
             f"Pre-registration `{m['prereg']}`. Code {m['commit']}{' + uncommitted changes' if m['dirty'] else ''}. "
             f"Run {m['started_utc']} to {m['finished_utc']} ({m['seconds']} s, {m['workers']} workers), local DB, "
             "read-only session.", "",
             "Start check (numpy vs `compute_adjusted_ratings --as-of`, stop above 0.001): " +
             "; ".join(f"{r['season']} {r['cutoff']} {r['max_abs_diff']:.6f}" for r in m["start_check"]) + ".", "",
             f"V = `{tuple(m['spec_v'])}`, hard-coded site factors, live constants in every season. VN-a / VN-b = V with each "
             "row's raw efficiencies rescaled by A_ref / A(E), A(E) the national average of the game's date: season to date (a) "
             "or trailing 21 days (b), games on or before E only. Paired differences VN − V; SE = larger of paired game SE and "
             "season-block SE.", "",
             "Checks: A(E) of (a) at E = D−1 equals the 1b-3 as-of average, max |diff| " +
             f"{max(v for v in m['a_vs_natavg_max_abs_diff'].values() if v is not None):.1e}. V against the P2a0 run of the same spec, "
             f"max |diff| of the day arrays {max(max(v.values()) for v in m['v_vs_p2a0_max_abs_diff'].values()):.1e}.", "",
             "## Bar summary (same bar as P2a0)", "",
             "| Variant | Pooled Δ MAE ± SE | Line 1 gain | Line 2 buckets | Line 3 totals | Result |", "|---|---|---|---|---|---|"]
        for v, r in res["variants"].items():
            b, p = r["bar"], r["tables"]["pooled"]
            L.append(f"| {NAMES[v]} | {pb._d(p['vs_base_mae'], 4)} | {'PASS' if b['1']['pass'] else 'FAIL'} | "
                     f"{'PASS' if b['2']['pass'] else 'FAIL'} | {'PASS' if b['3']['pass'] else 'FAIL'} | "
                     f"**{'PASS' if b['all'] else 'FAIL'}** |")
        L.append("")
        for v, r in res["variants"].items():
            t, b, p = r["tables"], r["bar"], r["tables"]["pooled"]
            lab = f"VN-{v}"
            r1 = b["1"]
            L += [f"# {NAMES[v]}", "", "## Bar", "",
                  f"1. Gain. (a) pooled Δ MAE {r1['pooled_d_mae']:+.4f} vs −2 SE = {-2 * r1['pooled_se']:.4f}: "
                  f"**{'PASS' if r1['a'] else 'FAIL'}**. (b) Feb+Mar Δ MAE {r1['feb_mar_d_mae']:+.4f} vs −2 SE = {-2 * r1['feb_mar_se']:.4f}, "
                  f"November Δ {r1['nov_d_mae']:+.4f} vs +1 SE = {r1['nov_se']:.4f}: **{'PASS' if r1['b'] else 'FAIL'}**. "
                  f"Line 1: **{'PASS' if r1['pass'] else 'FAIL'}**.",
                  f"2. Buckets worse than V by more than 1 SE: {b['2']['worse_by_more_than_1se'] or 'none'}: "
                  f"**{'PASS' if b['2']['pass'] else 'FAIL'}**.",
                  f"3. |totals bias| {lab} {abs(b['3']['bias_vh']):.3f} (signed {b['3']['bias_vh']:+.3f}) vs V {abs(b['3']['bias_v']):.3f} "
                  f"({b['3']['bias_v']:+.3f}): **{'PASS' if b['3']['pass'] else 'FAIL'}**.",
                  f"**{lab} against the bar: {'PASS' if b['all'] else 'FAIL'}.**", "",
                  "## Pooled, 12 counted seasons", "",
                  f"Games {p['n']}. MAE {lab} {pb.f(p['model']['mae'], 4)}, V {pb.f(p['base']['mae'], 4)}, last {pb.f(p['last']['mae'], 4)}. "
                  f"Δ MAE {lab} − V {pb._d(p['vs_base_mae'], 4)} (game SE {pb.f(p['vs_base_mae']['se_game'], 4)}, block SE "
                  f"{pb.f(p['vs_base_mae']['se_block'], 4)}), seasons {lab} better {p['vs_base_mae']['season_wins']}/12. "
                  f"Brier {lab} {pb.f(p['model']['brier'], 4)}, V {pb.f(p['base']['brier'], 4)}; Δ {pb._d(p['vs_base_brier'], 5)}. "
                  f"Totals bias {lab} {pb.f(t['totals']['x']['bias'], 3, True)}, V {pb.f(t['totals']['base']['bias'], 3, True)}; "
                  f"totals MAE {pb.f(t['totals']['x']['mae'])} vs {pb.f(t['totals']['base']['mae'])}.", "",
                  f"Feb+Mar: Δ MAE {pb._d(t['feb_mar']['vs_base_mae'], 4)} on {t['feb_mar']['n']} games.", "",
                  "## Per season (2012, 2013, 2021 apart)", ""]
            L += pb.compare_md(t["season"], "Season", lab, "V")
            L += ["", "## By games played", ""] + pb.compare_md(t["gp"], "Bin", lab, "V")
            L += ["", "## By month", ""] + pb.compare_md(t["month"], "Month", lab, "V")
            L += ["", "## By predicted margin (V's prediction selects the games)", ""] + p2b.margin_md(t, lab)
            L += ["", "## Tail bias", ""] + p2b.tail_md(t, lab)
            L += ["", "## Size of the correction: mean A_ref / A(E) over the rows used, by month of the forecast day", "",
                  "| Season | A(E) first day | A_ref first | A(E) last day | A_ref last | Nov | Dec | Jan | Feb | Mar | Apr |",
                  "|---|---|---|---|---|---|---|---|---|---|---|"]
            for c in r["correction"]:
                L.append(f"| {c['season']} | {c['first_day_avg']:.2f} | {c['ref_first']:.2f} | {c['last_day_avg']:.2f} | {c['ref_last']:.2f} | " +
                         " | ".join(f"{c[mo]:.4f}" if c[mo] is not None else "—" for mo in ("Nov", "Dec", "Jan", "Feb", "Mar", "Apr")) + " |")
            L += ["", "## Team-rating shift at the season's last forecast day", "",
                  "| Season | Day | Teams | mean |ΔAdjEM| | max |ΔAdjEM| | mean |ΔAdjO| | mean ΔAdjO (league level) |", "|---|---|---|---|---|---|---|"]
            for s in r["shift"]:
                L.append(f"| {s['season']} | {s['day']} | {s['teams']} | {s['mean_abs_d_em']:.3f} | {s['max_abs_d_em']:.3f} | "
                         f"{s['mean_abs_d_adjo']:.3f} | {s['mean_d_adjo']:+.3f} |")
            L.append("")
        return "\n".join(L) + "\n"
