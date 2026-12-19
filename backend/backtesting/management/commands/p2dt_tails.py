"""
N1 P2dt: forecast-side calibration of the predicted margin, to docs/model_status/prereg/N1_P2dt_tails.md.

Read-only on the database (the session is set read only); writes only under --out-dir.

    python manage.py p2dt_tails --out-dir ~/Workspace/macfax-runs/p2dt/run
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

P2D_CACHE = Path("~/Workspace/macfax-runs/p2d/run/cache").expanduser()
NAMES = {"c1": "C1 (one slope b)", "c2": "C2 (b1 up to 15, b2 above)"}


class Command(BaseCommand):
    help = "N1 P2dt forecast-side margin calibration (pre-registered)"

    def add_arguments(self, parser):
        parser.add_argument("--out-dir", required=True)
        parser.add_argument("--workers", type=int, default=0)
        parser.add_argument("--skip-start-check", action="store_true")

    def handle(self, *args, **opts):
        from backtesting.p1 import bars as pb
        from backtesting.p1 import run as pr
        from backtesting.p2a0 import bars as p2b
        from backtesting.p2d import run as p2d
        from backtesting.p2dt import calib as cb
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
                "prereg": "docs/model_status/prereg/N1_P2dt_tails.md", "spec_b": list(cb.SPEC_B), "spec_v": list(cb.SPEC_V)}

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
        runner = p2d.Runner(out, workers, log)
        log("Season contexts")
        wr.setup(wr.ALL_SEASONS, log)
        pr.prepare_dev(wr.ALL_SEASONS)
        p2d.prepare(wr.ALL_SEASONS, log)
        log("B (V+d2, r 0.25) and V solves")
        runner.ensure_full([(y, s) for y in wr.ALL_SEASONS for s in (cb.SPEC_V, cb.SPEC_B)])
        chk2 = {}
        for name, sp in (("V", cb.SPEC_V), ("B", cb.SPEC_B)):
            for y in wr.ALL_SEASONS:
                p = P2D_CACHE / f"{pr.key(y, sp)}.npz"
                if p.exists():
                    with np.load(p) as z:
                        chk2[f"{name}_{y}"] = max(float(np.max(np.abs(z[k] - runner.full[(y, sp)][k]))) for k in ("m0", "tot", "hca_cur"))
        meta["vs_p2d_max_abs_diff"] = chk2
        log(f"B and V vs the P2d run (max |diff|): {max(chk2.values()):.1e} over {len(chk2)} season-specs")

        run_v = pb.records(runner, {y: cb.SPEC_V for y in wr.ALL_SEASONS})
        run_b = pb.records(runner, {y: cb.SPEC_B for y in wr.ALL_SEASONS})
        pb.save_games(run_b, out / "B")

        # folds: fits on strictly earlier seasons
        folds = {}
        for h in wr.ALL_SEASONS:
            folds[h] = cb.fit_fold(run_b, h)
            f = folds[h]
            log(f"  {h}: train {len(f['train'])} seasons, {f['n']} games; b {f['c1'][0]:.4f}; b1 {f['c2'][0]:.4f} b2 {f['c2'][1]:.4f}")
        # identity: b = 1 reproduces B (margin, sigma, probabilities)
        ident = {y: {"c1": (1.0,), "c2": (1.0, 1.0)} for y in wr.ALL_SEASONS}
        for kind in ("c1", "c2"):
            r1 = cb.calibrated_run(run_b, ident, kind)
            d = max(max(float(np.max(np.abs(r1["recs"][y]["model_p"] - run_b["recs"][y]["model_p"]))),
                        abs(r1["recs"][y]["sigma"]["model"] - run_b["recs"][y]["sigma"]["model"])) for y in wr.ALL_SEASONS)
            meta[f"identity_{kind}"] = d
            if d > 1e-12:
                raise SystemExit(f"STOP: b = 1 does not reproduce B ({kind}: {d:.2e})")
        log(f"b = 1 reproduces B: max |diff| of probabilities and sigma {max(meta['identity_c1'], meta['identity_c2']):.1e}")
        all12 = {"n": int(sum(len(run_b["recs"][y]["model"]) for y in wr.COUNTED))}
        m = np.concatenate([run_b["recs"][y]["model"] for y in wr.COUNTED])
        a = np.concatenate([run_b["recs"][y]["actual"] for y in wr.COUNTED])
        all12["c1"], all12["c2"] = (cb.fit_c1(m, a),), cb.fit_c2(m, a)
        meta["all12_fit"] = all12

        res = {"meta": meta, "folds": {h: {k: v for k, v in f.items()} for h, f in folds.items()}, "candidates": {}}
        runs = {"V": run_v, "B": run_b}
        for kind in ("c1", "c2"):
            run_c = cb.calibrated_run(run_b, folds, kind)
            pb.save_games(run_c, out / kind)
            runs[kind] = run_c
            t = p2b.tables(run_c, run_b, label=kind.upper())
            bar = p2b.bar(t)
            bar["4"] = cb.line4(run_c, run_v)
            bar["all"] = bar["all"] and bar["4"]["pass"]
            tv = p2b.tables(run_c, run_v, label=kind.upper())
            res["candidates"][kind] = {"tables": t, "bar": bar, "vs_v_pooled": tv["pooled"]["vs_base_mae"],
                                       "vs_v_brier": tv["pooled"]["vs_base_brier"]}
        res["tails"] = cb.tails(runs)
        res["sigmas"] = {n: {y: r["recs"][y]["sigma"]["model"] for y in wr.ALL_SEASONS} for n, r in runs.items()}
        res["b_vs_v"] = p2b.tables(run_b, run_v, label="B")
        self.finish(out, res, meta, t0, workers, log, lambda: self.md(res, pb, p2b, cb, wr))

    def finish(self, out, res, meta, t0, workers, log, md):
        meta["finished_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        meta["seconds"] = round(time.time() - t0, 1)
        meta["workers"] = workers
        (out / "p2dt.json").write_text(json.dumps(_jsonable(res), indent=1))
        (out / "p2dt.md").write_text(md())
        log(f"Done in {meta['seconds']} s. {out / 'p2dt.md'}")

    @staticmethod
    def md(res, pb, p2b, cb, wr) -> str:
        m = res["meta"]
        cands = res["candidates"]
        L = ["# N1 P2dt: forecast-side calibration of the predicted margin", "",
             f"Pre-registration `{m['prereg']}`. Code {m['commit']}{' + uncommitted changes' if m['dirty'] else ''}. "
             f"Run {m['started_utc']} to {m['finished_utc']} ({m['seconds']} s, {m['workers']} workers), local DB, "
             "read-only session.", "",
             "Start check (numpy vs `compute_adjusted_ratings --as-of`, stop above 0.001): " +
             "; ".join(f"{r['season']} {r['cutoff']} {r['max_abs_diff']:.6f}" for r in m["start_check"]) + ".", "",
             f"B = V+d2 at r 0.25 = `{tuple(m['spec_b'])}`; V = `{tuple(m['spec_v'])}`. C1: m′ = b·m. C2: m′ = sign(m)·[b1·min(|m|,15) + "
             "b2·max(|m|−15, 0)]. LAD fit on B's margins of strictly earlier seasons only (2012, 2013 and counted seasons; 2021 never trains); "
             "ratings, HCA and totals unchanged; σ of the calibrated forecast refit in-fold (counted seasons ≠ h, fold b applied). "
             "Paired differences C − B; SE = larger of paired game SE and season-block SE.", "",
             f"Checks: B and V against the P2d run, max |diff| of the day arrays {max(m['vs_p2d_max_abs_diff'].values()):.1e}; with b = 1 the calibrated run "
             f"equals B (probabilities and σ) to {max(m['identity_c1'], m['identity_c2']):.1e}.", "",
             "## Bar summary (P2d bar + tail line)", "",
             "| Candidate | Pooled Δ MAE vs B ± SE | Line 1 gain | Line 2 buckets | Line 3 totals | Line 4 tail ≥ 25 (bias vs V) | Result |", "|---|---|---|---|---|---|---|"]
        for k, r in cands.items():
            b, p = r["bar"], r["tables"]["pooled"]
            L.append(f"| {NAMES[k]} | {pb._d(p['vs_base_mae'], 4)} | {'PASS' if b['1']['pass'] else 'FAIL'} | "
                     f"{'PASS' if b['2']['pass'] else 'FAIL'} | {'PASS' if b['3']['pass'] else 'FAIL'} | "
                     f"{b['4']['bias_c']:+.3f} vs {b['4']['bias_v']:+.3f}: {'PASS' if b['4']['pass'] else 'FAIL'} | **{'PASS' if b['all'] else 'FAIL'}** |")
        L += ["", "## Per-fold b (fit on strictly earlier seasons)", "",
              "| Held-out season | Training seasons | Training games | b (C1) | b1 (C2) | b2 (C2) | Train MAE B | Train MAE C1 | Train MAE C2 | σ B | σ C1 | σ C2 |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for h in wr.ALL_SEASONS:
            f = res["folds"][h]
            s = {k: res["candidates"][k]["tables"] for k in ("c1", "c2")}
            L.append(f"| {h} | {len(f['train'])} | {f['n']} | {f['c1'][0]:.4f} | {f['c2'][0]:.4f} | {f['c2'][1]:.4f} | "
                     f"{pb.f(f.get('mae_b'), 4)} | {pb.f(f.get('mae_c1'), 4)} | {pb.f(f.get('mae_c2'), 4)} | "
                     f"{res['sigmas']['B'][h]:.3f} | {res['sigmas']['c1'][h]:.3f} | {res['sigmas']['c2'][h]:.3f} |")
        a = m["all12_fit"]
        L += ["", f"Descriptive (in-sample, not a result): LAD fit on all 12 counted seasons ({a['n']} games): b = {a['c1'][0]:.4f}; "
              f"b1 = {a['c2'][0]:.4f}, b2 = {a['c2'][1]:.4f}.", "",
              "## Tails (counted seasons, each run's own predicted margin)", "",
              "| Predicted |margin| ≥ | Run | Games | MAE | Favourite-side bias | Mean predicted |", "|---|---|---|---|---|---|"]
        for th in ("20", "25", "30"):
            for name in ("V", "B", "c1", "c2"):
                r = res["tails"][name][th]
                L.append(f"| {th} | {name.upper() if name in ('c1', 'c2') else ('V+d2 (B)' if name == 'B' else 'V')} | {r['n']} | "
                         f"{pb.f(r['mae'])} | {pb.f(r['bias_fav'], 3, True)} | {pb.f(r['mean_abs_pred'], 2)} |")
        L += ["", "B against plain V (context; the P2d result): pooled Δ MAE " +
              f"{pb._d(res['b_vs_v']['pooled']['vs_base_mae'], 4)}, Brier Δ {pb._d(res['b_vs_v']['pooled']['vs_base_brier'], 5)}.", ""]
        for k, r in cands.items():
            t, b, p = r["tables"], r["bar"], r["tables"]["pooled"]
            lab = k.upper()
            r1 = b["1"]
            L += [f"# {NAMES[k]}", "", "## Bar", "",
                  f"1. Gain. (a) pooled Δ MAE {r1['pooled_d_mae']:+.4f} vs −2 SE = {-2 * r1['pooled_se']:.4f}: "
                  f"**{'PASS' if r1['a'] else 'FAIL'}**. (b) Feb+Mar Δ MAE {r1['feb_mar_d_mae']:+.4f} vs −2 SE = {-2 * r1['feb_mar_se']:.4f}, "
                  f"November Δ {r1['nov_d_mae']:+.4f} vs +1 SE = {r1['nov_se']:.4f}: **{'PASS' if r1['b'] else 'FAIL'}**. "
                  f"Line 1: **{'PASS' if r1['pass'] else 'FAIL'}**.",
                  f"2. Buckets worse than B by more than 1 SE: {b['2']['worse_by_more_than_1se'] or 'none'}: **{'PASS' if b['2']['pass'] else 'FAIL'}**.",
                  f"3. |totals bias| {abs(b['3']['bias_vh']):.3f} (unchanged by construction) vs B {abs(b['3']['bias_v']):.3f}: **{'PASS' if b['3']['pass'] else 'FAIL'}**.",
                  f"4. Favourite-side bias at own predicted |m′| ≥ 25: {lab} {b['4']['bias_c']:+.3f} (n {b['4']['n_c']}) vs V {b['4']['bias_v']:+.3f} (n {b['4']['n_v']}): "
                  f"**{'PASS' if b['4']['pass'] else 'FAIL'}**.",
                  f"**{lab} against the bar: {'PASS' if b['all'] else 'FAIL'}.**", "",
                  "## Pooled, 12 counted seasons", "",
                  f"Games {p['n']}. MAE {lab} {pb.f(p['model']['mae'], 4)}, B {pb.f(p['base']['mae'], 4)}; against plain V "
                  f"{pb._d(r['vs_v_pooled'], 4)}. Δ MAE {lab} − B {pb._d(p['vs_base_mae'], 4)} (game SE {pb.f(p['vs_base_mae']['se_game'], 4)}, block SE "
                  f"{pb.f(p['vs_base_mae']['se_block'], 4)}), seasons {lab} better {p['vs_base_mae']['season_wins']}/12. "
                  f"Brier {lab} {pb.f(p['model']['brier'], 4)}, B {pb.f(p['base']['brier'], 4)}; Δ {pb._d(p['vs_base_brier'], 5)} (vs V {pb._d(r['vs_v_brier'], 5)}). "
                  f"Totals bias {pb.f(t['totals']['x']['bias'], 3, True)}.", "",
                  f"Feb+Mar: Δ MAE {pb._d(t['feb_mar']['vs_base_mae'], 4)} on {t['feb_mar']['n']} games.", "",
                  "## Per season (2012, 2013, 2021 apart)", ""]
            L += pb.compare_md(t["season"], "Season", lab, "B")
            L += ["", "## By games played", ""] + pb.compare_md(t["gp"], "Bin", lab, "B")
            L += ["", "## By month", ""] + pb.compare_md(t["month"], "Month", lab, "B")
            L += ["", "## By predicted margin (B's prediction selects the games)", ""] + p2b.margin_md(t, lab)
            L += ["", "## Tail bias against B", ""] + p2b.tail_md(t, lab) + [""]
        return "\n".join(L) + "\n"
