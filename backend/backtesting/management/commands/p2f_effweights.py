"""
N1 P2f: forecast-side efficiency weights a and d (ratings unchanged), to docs/model_status/prereg/N1_P2f_effweights.md.

Read-only on the database (the session is set read only); writes only under --out-dir.

    python manage.py p2f_effweights --out-dir ~/Workspace/macfax-runs/p2f/run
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
from scipy.stats import norm

from backtesting.management.commands.walkforward_ratings import _jsonable

P2E_CACHE = Path("~/Workspace/macfax-runs/p2e/run/cache").expanduser()


class Command(BaseCommand):
    help = "N1 P2f forecast-side efficiency weights a and d (pre-registered)"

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
        from backtesting.p2dt import calib as cb
        from backtesting.p2f import run as p2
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
                "prereg": "docs/model_status/prereg/N1_P2f_effweights.md", "spec_b": list(p2.BASE)}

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
        log("B and the per-game rating arrays")
        runner.ensure_full([(y, s) for y in wr.ALL_SEASONS for s in (p2.BASE, p2.SPEC_X)])
        chk2 = {}
        for y in wr.ALL_SEASONS:
            p = P2E_CACHE / f"{pr.key(y, p2.BASE)}.npz"
            if p.exists():
                with np.load(p) as z:
                    chk2[y] = max(float(np.max(np.abs(z[k] - runner.full[(y, p2.BASE)][k]))) for k in ("m0", "tot", "hca_cur"))
        meta["b_vs_p2e_max_abs_diff"] = chk2
        arrs = {y: runner.full[(y, p2.SPEC_X)] for y in wr.ALL_SEASONS}
        meta["arrays_vs_b"] = max(max(float(np.max(np.abs(arrs[y]["m0"] - runner.full[(y, p2.BASE)]["m0"]))),
                                      float(np.max(np.abs(arrs[y]["tot"] - runner.full[(y, p2.BASE)]["tot"])))) for y in wr.ALL_SEASONS)
        log(f"B vs the P2e run: {max(chk2.values()):.1e}; per-game arrays vs B's stored forecast: {meta['arrays_vs_b']:.1e}")

        run_b = pb.records(runner, {y: p2.BASE for y in wr.ALL_SEASONS})
        pb.save_games(run_b, out / "B")
        # B's stored margin is m0 + as-of HCA: check
        meta["b_margin_check"] = max(float(np.max(np.abs(run_b["recs"][y]["model"] - run_b["recs"][y]["hca"] - arrs[y]["m0"])))
                                     for y in wr.ALL_SEASONS)
        meta["mult_vs_additive_mean_abs"] = float(np.mean(np.abs(np.concatenate(
            [wr.neutral_forecast(a["o_h"], a["d_h"], a["t_h"], a["o_a"], a["d_a"], a["t_a"], a["avg"])[0] - p2.forecast(a, 1.0, 1.0)[0]
             for y, a in arrs.items() if y in wr.COUNTED]))))

        # folds
        folds = {}
        for h in wr.ALL_SEASONS:
            pool = p2.training_pool(h)
            if not pool:
                folds[h] = {"train": [], "n": 0, "a": 1.0, "d": 1.0}
            else:
                x1 = np.concatenate([p2.regressors(arrs[s])[0] for s in pool])
                x2 = np.concatenate([p2.regressors(arrs[s])[1] for s in pool])
                y = np.concatenate([run_b["recs"][s]["actual"] - run_b["recs"][s]["hca"] for s in pool])
                a_, d_ = p2.fit_ad(x1, x2, y)
                hca = np.concatenate([run_b["recs"][s]["hca"] for s in pool])
                act = np.concatenate([run_b["recs"][s]["actual"] for s in pool])
                mb = np.concatenate([run_b["recs"][s]["model"] for s in pool])
                folds[h] = {"train": pool, "n": int(len(y)), "a": a_, "d": d_, "mae_b": float(np.abs(mb - act).mean()),
                            "mae_f": float(np.abs(a_ * x1 + d_ * x2 + hca - act).mean()),
                            "edge": bool(min(abs(d_ - p2.D_BOUNDS[0]), abs(d_ - p2.D_BOUNDS[1])) < 0.01)}
            f = folds[h]
            log(f"  {h}: train {len(f['train'])} seasons, {f['n']} games; a {f['a']:.4f}, d {f['d']:.4f}")

        def build(params):
            recs, sigmas = {}, {}
            for y in wr.ALL_SEASONS:
                a_, d_ = params[y]
                res = []
                for t in wr.COUNTED:
                    if t != y:
                        res.append(run_b["recs"][t]["actual"] - (p2.forecast(arrs[t], a_, d_)[0] + run_b["recs"][t]["hca"]))
                sig = float(np.std(np.concatenate(res), ddof=1))
                mn, tot = p2.forecast(arrs[y], a_, d_)
                r = dict(run_b["recs"][y])
                r["model"] = mn + run_b["recs"][y]["hca"]
                r["total"] = tot
                r["model_p"] = norm.cdf(r["model"] / sig)
                r["sigma"] = {**run_b["recs"][y]["sigma"], "model": sig}
                recs[y], sigmas[y] = r, r["sigma"]
            return {"recs": recs, "sigmas": sigmas}

        run_f = build({y: (folds[y]["a"], folds[y]["d"]) for y in wr.ALL_SEASONS})
        run_ref = build({y: (1.0, 1.0) for y in wr.ALL_SEASONS})
        pb.save_games(run_f, out / "P2f")
        res = {"meta": meta, "folds": folds, "candidates": {}}
        for name, run_x in (("f", run_f), ("ref", run_ref)):
            t = p2a0b.tables(run_x, run_b, label="P2F" if name == "f" else "ADD")
            res["candidates"][name] = {"tables": t, "bar": nb.bar(t)}
        res["tails"] = cb.tails({"B": run_b, "f": run_f, "ref": run_ref})
        res["sigmas"] = {n: {y: r["recs"][y]["sigma"]["model"] for y in wr.ALL_SEASONS} for n, r in
                         (("B", run_b), ("f", run_f), ("ref", run_ref))}
        all_pool = list(wr.COUNTED)
        x1 = np.concatenate([p2.regressors(arrs[s])[0] for s in all_pool])
        x2 = np.concatenate([p2.regressors(arrs[s])[1] for s in all_pool])
        yy = np.concatenate([run_b["recs"][s]["actual"] - run_b["recs"][s]["hca"] for s in all_pool])
        meta["all12_fit"] = dict(zip(("a", "d"), p2.fit_ad(x1, x2, yy)))
        self.finish(out, res, meta, t0, workers, log, lambda: self.md(res, pb, p2a0b, wr))

    def finish(self, out, res, meta, t0, workers, log, md):
        meta["finished_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        meta["seconds"] = round(time.time() - t0, 1)
        meta["workers"] = workers
        (out / "p2f.json").write_text(json.dumps(_jsonable(res), indent=1))
        (out / "p2f.md").write_text(md())
        log(f"Done in {meta['seconds']} s. {out / 'p2f.md'}")

    @staticmethod
    def md(res, pb, p2a0b, wr) -> str:
        m = res["meta"]
        c = res["candidates"]["f"]
        b, t, p = c["bar"], c["tables"], c["tables"]["pooled"]
        r1 = b["1"]
        ref = res["candidates"]["ref"]
        L = ["# N1 P2f: forecast-side efficiency weights a and d (ratings unchanged)", "",
             f"Pre-registration `{m['prereg']}`. Code {m['commit']}{' + uncommitted changes' if m['dirty'] else ''}. "
             f"Run {m['started_utc']} to {m['finished_utc']} ({m['seconds']} s, {m['workers']} workers), local DB, "
             "read-only session.", "",
             "Start check (numpy vs `compute_adjusted_ratings --as-of`, stop above 0.001): " +
             "; ".join(f"{r['season']} {r['cutoff']} {r['max_abs_diff']:.6f}" for r in m["start_check"]) + ".", "",
             f"B = V+d2 at r 0.25 = `{tuple(m['spec_b'])}`. P2F: efficiency of A's offence against B's defence = avg + a(AdjO_A − avg) + d(AdjD_B − avg), "
             "(a, d) fitted by LAD on strictly earlier seasons (2012, 2013 and counted seasons before h; 2021 never trains; 2012 uses a = d = 1), "
             "ratings and HCA unchanged, σ refit in-fold. ADD = a = d = 1, unfitted (reference, not judged). Paired differences vs B; SE = larger of "
             "paired game SE and season-block SE. Line 2 is the revised line.", "",
             f"Checks: B against the P2e run max |diff| {max(m['b_vs_p2e_max_abs_diff'].values()):.1e}; per-game rating arrays reproduce B's stored multiplicative "
             f"forecast to {m['arrays_vs_b']:.1e}; B's margin minus HCA equals it to {m['b_margin_check']:.1e}. Mean |additive − multiplicative| neutral margin "
             f"(a = d = 1) {m['mult_vs_additive_mean_abs']:.3f} points.", "",
             "## Bar", "",
             f"1. Gain. (a) pooled Δ MAE {r1['pooled_d_mae']:+.4f} vs −2 SE = {-2 * r1['pooled_se']:.4f}: **{'PASS' if r1['a'] else 'FAIL'}**. "
             f"(b) Feb+Mar Δ MAE {r1['feb_mar_d_mae']:+.4f} vs −2 SE = {-2 * r1['feb_mar_se']:.4f}, November Δ {r1['nov_d_mae']:+.4f} vs +1 SE = {r1['nov_se']:.4f}: "
             f"**{'PASS' if r1['b'] else 'FAIL'}**. Line 1: **{'PASS' if r1['pass'] else 'FAIL'}**.",
             f"2. Buckets worse than B by more than 2 SE: {b['2']['worse_by_more_than_2se'] or 'none'}; worse by more than 1 SE: "
             f"{b['2']['worse_by_more_than_1se'] or 'none'} (limit one): **{'PASS' if b['2']['pass'] else 'FAIL'}**. "
             f"(Old line 2, any bucket over 1 SE: {'PASS' if b['2_old']['pass'] else 'FAIL'}.)",
             f"3. |totals bias| P2F {abs(b['3']['bias_vh']):.3f} (signed {b['3']['bias_vh']:+.3f}) vs B {abs(b['3']['bias_v']):.3f} ({b['3']['bias_v']:+.3f}): "
             f"**{'PASS' if b['3']['pass'] else 'FAIL'}**.",
             f"**P2F against the bar: {'PASS' if b['all'] else 'FAIL'}.**", "",
             "## Per-fold a and d (fit on strictly earlier seasons)", "",
             "| Held-out season | Training seasons | Training games | a (offence) | d (opponent defence) | Train MAE B | Train MAE P2F | σ B | σ P2F | σ ADD |",
             "|---|---|---|---|---|---|---|---|---|---|"]
        for h in wr.ALL_SEASONS:
            f = res["folds"][h]
            L.append(f"| {h} | {len(f['train'])} | {f['n']} | {f['a']:.4f} | {f['d']:.4f}{' (bound)' if f.get('edge') else ''} | {pb.f(f.get('mae_b'), 4)} | {pb.f(f.get('mae_f'), 4)} | "
                     f"{res['sigmas']['B'][h]:.3f} | {res['sigmas']['f'][h]:.3f} | {res['sigmas']['ref'][h]:.3f} |")
        a = m["all12_fit"]
        L += ["", f"Descriptive (in-sample, not a result): LAD fit on all 12 counted seasons: a = {a['a']:.4f}, d = {a['d']:.4f}.", "",
              "## Pooled, 12 counted seasons", "",
              f"Games {p['n']}. MAE P2F {pb.f(p['model']['mae'], 4)}, B {pb.f(p['base']['mae'], 4)}. Δ MAE P2F − B {pb._d(p['vs_base_mae'], 4)} "
              f"(game SE {pb.f(p['vs_base_mae']['se_game'], 4)}, block SE {pb.f(p['vs_base_mae']['se_block'], 4)}), seasons P2F better "
              f"{p['vs_base_mae']['season_wins']}/12. Brier P2F {pb.f(p['model']['brier'], 4)}, B {pb.f(p['base']['brier'], 4)}; Δ {pb._d(p['vs_base_brier'], 5)}. "
              f"Totals bias P2F {pb.f(t['totals']['x']['bias'], 3, True)}, B {pb.f(t['totals']['base']['bias'], 3, True)}; totals MAE "
              f"{pb.f(t['totals']['x']['mae'])} vs {pb.f(t['totals']['base']['mae'])}.", "",
              f"Feb+Mar: Δ MAE {pb._d(t['feb_mar']['vs_base_mae'], 4)} on {t['feb_mar']['n']} games.", "",
              f"Reference ADD (a = d = 1, unfitted, not judged): pooled Δ MAE {pb._d(ref['tables']['pooled']['vs_base_mae'], 4)}, Δ Brier "
              f"{pb._d(ref['tables']['pooled']['vs_base_brier'], 5)}, totals bias {pb.f(ref['tables']['totals']['x']['bias'], 3, True)}; seasons better "
              f"{ref['tables']['pooled']['vs_base_mae']['season_wins']}/12.", "",
              "## Tails (counted seasons, each run's own predicted margin)", "",
              "| Predicted |margin| ≥ | Run | Games | MAE | Favourite-side bias | Mean predicted |", "|---|---|---|---|---|---|"]
        for th in ("20", "25", "30"):
            for name, lab in (("B", "V+d2 (B)"), ("f", "P2F"), ("ref", "ADD (a = d = 1)")):
                r = res["tails"][name][th]
                L.append(f"| {th} | {lab} | {r['n']} | {pb.f(r['mae'])} | {pb.f(r['bias_fav'], 3, True)} | {pb.f(r['mean_abs_pred'], 2)} |")
        L += ["", "## Per season (2012, 2013, 2021 apart)", ""] + pb.compare_md(t["season"], "Season", "P2F", "B")
        L += ["", "## By games played", ""] + pb.compare_md(t["gp"], "Bin", "P2F", "B")
        L += ["", "## By month", ""] + pb.compare_md(t["month"], "Month", "P2F", "B")
        L += ["", "## By predicted margin (B's prediction selects the games)", ""] + p2a0b.margin_md(t, "P2F")
        L += ["", "## Tail bias (P2F against B)", ""] + p2a0b.tail_md(t, "P2F") + [""]
        return "\n".join(L) + "\n"
