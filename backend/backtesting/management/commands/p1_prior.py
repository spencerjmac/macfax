"""
N1 P1: a last-season prior for the NCAA as-of ratings, to docs/model_status/prereg/N1_P1_prior.md.

Read-only on the database (the session is set read only); writes only under --out-dir.

    python manage.py p1_prior --out-dir ~/Workspace/macfax-runs/p1 --phase checkpoint
    python manage.py p1_prior --out-dir ~/Workspace/macfax-runs/p1 --phase full

checkpoint: B (live), W (plain swap) and flat, all seasons; W vs B tables. Not judged.
full: tunes V, V1 and O (nested leave-one-season-out, grid-edge rule) and judges V against B.
"""

from __future__ import annotations

import json
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import connection

from backtesting.management.commands.walkforward_ratings import _jsonable

TORVIK = Path("~/Workspace/macfax-runs/scorecard-s1/torvik_raw").expanduser()


class Command(BaseCommand):
    help = "N1 P1 last-season prior (pre-registered)"

    def add_arguments(self, parser):
        parser.add_argument("--out-dir", required=True)
        parser.add_argument("--workers", type=int, default=0)
        parser.add_argument("--phase", choices=("checkpoint", "full"), required=True)
        parser.add_argument("--skip-start-check", action="store_true",
                            help="Only when the start check already passed in this out-dir")

    def handle(self, *args, **opts):
        from backtesting.p1 import bars as pb
        from backtesting.p1 import run as pr
        from backtesting.walkforward import run as wr

        with connection.cursor() as cur:
            cur.execute("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY")
        out = Path(opts["out_dir"]).expanduser()
        out.mkdir(parents=True, exist_ok=True)
        log = lambda m: self.stdout.write(m)   # noqa: E731
        t0 = time.time()
        meta = {"started_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "commit": subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                                         cwd=Path(__file__).resolve().parent).stdout.strip(),
                "dirty": bool(subprocess.run(["git", "status", "--porcelain", "backend/backtesting"],
                                             capture_output=True, text=True,
                                             cwd=Path(__file__).resolve().parents[4]).stdout.strip()),
                "prereg": "docs/model_status/prereg/N1_P1_prior.md", "phase": opts["phase"]}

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
        runner = pr.Runner(out, workers, log)
        log("Season contexts")
        wr.setup(wr.ALL_SEASONS, log)
        pr.prepare_dev(wr.ALL_SEASONS)
        meta["dev_coverage"] = {y: {lag: int((~pr.np.isnan(pr.DEV[(y, lag)][:, 0])).sum()) for lag in (0, 1, 2, 3)}
                                for y in wr.ALL_SEASONS}
        meta["teams"] = {y: int(wr._CTX[y].d.n_teams) for y in wr.ALL_SEASONS}
        meta["prior_active"] = {y: bool(wr._CTX[y].prior_active) for y in wr.ALL_SEASONS}

        log("B (live)")
        run_b = pb.records(runner, {y: ("B",) for y in wr.ALL_SEASONS})
        pb.save_games(run_b, out / "B")
        res = {"meta": meta}
        adj = {"B": pb.adj0_tables(out / "B", TORVIK)}

        if opts["phase"] == "checkpoint":
            log("W (plain swap)")
            run_w = pb.records(runner, {y: ("W",) for y in wr.ALL_SEASONS})
            pb.save_games(run_w, out / "W")
            adj["W"] = pb.adj0_tables(out / "W", TORVIK)
            res["W_vs_B"] = pb.tables(run_w, run_b)
            res["adj0"] = adj
            self.finish(out, "checkpoint", res, meta, t0, workers, log, lambda: self.checkpoint_md(res, pb, wr))
            return

        log("W (reference)")
        run_w = pb.records(runner, {y: ("W",) for y in wr.ALL_SEASONS})
        pb.save_games(run_w, out / "W")
        adj["W"] = pb.adj0_tables(out / "W", TORVIK)
        log("V: tuning")
        ch_v, grid_v, edge_v = pr.tune_all(runner, "V", log=log)
        log("V1: tuning")
        ch_v1, grid_v1, edge_v1 = pr.tune_all(runner, "V", w_only=[(1, 0.0)], log=log)
        log("O (oracle): tuning")
        ch_o, grid_o, edge_o = pr.tune_all(runner, "O", log=log)
        runs = {}
        for name, ch in (("V", ch_v), ("V1", ch_v1), ("O", ch_o)):
            spec_for = {y: (ch[y] if y in wr.COUNTED else ch["all"])["spec"] for y in wr.ALL_SEASONS}
            runs[name] = pb.records(runner, spec_for)
            pb.save_games(runs[name], out / name)
            adj[name] = pb.adj0_tables(out / name, TORVIK)
        res["choices"] = {"V": ch_v, "V1": ch_v1, "O": ch_o}
        res["grid"] = {"V": grid_v, "V1": grid_v1, "O": grid_o}
        res["edge"] = {"V": edge_v, "V1": edge_v1, "O": edge_o}
        res["tables"] = {n: pb.tables(r, run_b, run_w) for n, r in runs.items()}
        res["tables"]["W"] = pb.tables(run_w, run_b)
        res["bar"] = {"V": pb.bar(res["tables"]["V"], edge_v["grid_edge"]),
                      "V1": pb.bar(res["tables"]["V1"], edge_v1["grid_edge"]),
                      "W": pb.bar(res["tables"]["W"], [])}
        cands = [n for n in ("V", "V1") if res["bar"][n]["replaces_w"]]
        res["result"] = (min(cands, key=lambda n: res["tables"][n]["pooled"]["model"]["mae"]) if cands else "W")
        res["adj0"] = adj
        self.finish(out, "full", res, meta, t0, workers, log, lambda: self.full_md(res, pb, wr))

    def finish(self, out, name, res, meta, t0, workers, log, md):
        meta["finished_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        meta["seconds"] = round(time.time() - t0, 1)
        meta["workers"] = workers
        (out / f"{name}.json").write_text(json.dumps(_jsonable(res), indent=1))
        (out / f"{name}.md").write_text(md())
        log(f"Done in {meta['seconds']} s. {out / (name + '.md')}")

    # ── markdown ─────────────────────────────────────────────────────────────────────────────────────────────

    @staticmethod
    def head(res, title) -> list[str]:
        m = res["meta"]
        return [f"# {title}", "",
                f"Pre-registration `{m['prereg']}`. Code {m['commit']}{' + uncommitted changes' if m['dirty'] else ''}. "
                f"Run {m['started_utc']} to {m['finished_utc']} ({m['seconds']} s, {m['workers']} workers), local DB, "
                "read-only session.", "",
                "Start check (numpy vs `compute_adjusted_ratings --as-of`, stop above 0.001): " +
                "; ".join(f"{r['season']} {r['cutoff']} {r['max_abs_diff']:.6f}" for r in m["start_check"]) + ".", ""]

    @staticmethod
    def adj0_block(adj, names, pb) -> list[str]:
        L = []
        for n in names:
            L += ["", f"### {n}: model vs Torvik vs last season (ADJ-0 method, games all three cover, 12 counted seasons)", ""]
            L += pb.adj0_md(adj[n])
            L += ["", "By predicted margin (favourite-side bias):", ""] + pb.margin_md(adj[n])
        return L

    def checkpoint_md(self, res, pb, wr) -> str:
        t = res["W_vs_B"]
        p = t["pooled"]
        L = self.head(res, "N1 P1 checkpoint: plain swap (W) vs live (B)")
        L += ["W: last season's final AdjO, AdjD and tempo (centred on that season's D-I means, then on the day's "
              "league averages) as the prior in every season, live fade 30 and live k. B: live config (projection "
              "prior where the season has one, fade 30). Not judged; the bar applies to V.", "",
              "## Pooled, 12 counted seasons", "",
              f"Games {p['n']}. MAE W {pb.f(p['model']['mae'])}, B {pb.f(p['base']['mae'])}, last {pb.f(p['last']['mae'])}, "
              f"flat {pb.f(p['flat']['mae'])}. Δ MAE W − B {pb._d(p['vs_base_mae'])} (SE = max(game {pb.f(p['vs_base_mae']['se_game'])}, "
              f"block {pb.f(p['vs_base_mae']['se_block'])})), seasons W better {p['vs_base_mae']['season_wins']}/12. "
              f"Brier W {pb.f(p['model']['brier'], 4)}, B {pb.f(p['base']['brier'], 4)}; Δ {pb._d(p['vs_base_brier'], 4)}.", "",
              f"Totals bias W {pb.f(t['totals']['x']['bias'], 3, True)}, B {pb.f(t['totals']['base']['bias'], 3, True)} "
              f"(MAE {pb.f(t['totals']['x']['mae'])} vs {pb.f(t['totals']['base']['mae'])}).", "",
              "## By games played (smaller of the two teams' prior games, any opponent)", ""]
        L += pb.compare_md(t["gp"], "Bin", "W")
        L += ["", "## By month", ""] + pb.compare_md(t["month"], "Month", "W")
        L += ["", "## Per season (2012, 2013, 2021 reported apart)", ""] + pb.compare_md(t["season"], "Season", "W")
        L += ["", "## ADJ-0 tables"] + self.adj0_block(res["adj0"], ["B", "W"], pb)
        return "\n".join(L) + "\n"

    def full_md(self, res, pb, wr) -> str:
        L = self.head(res, "N1 P1: last-season prior (held-out results)")
        L += ["Held-out only: each counted season under the constants its leave-one-season-out fold picked on the other "
              "11; 2012, 2013 and 2021 under the all-12 pick, reported apart. B = live config; W = untuned last-season "
              "swap (the reference, addendum 1); V = tuned prior strength and 1–3 season weights; V1 = V with one "
              "season; O = oracle (season S's own final ratings: leaky, never a candidate).", "",
              f"**P1 result (addendum 1): {res['result']}.**", "",
              "## Pooled, 12 counted seasons", "",
              "| Run | Games | MAE | Brier | Δ MAE vs B ± SE | Δ MAE vs W ± SE | Δ MAE vs last ± SE | Seasons better than B | "
              "Totals bias | MAE − Torvik ± SE (ADJ-0 games) |", "|---|---|---|---|---|---|---|---|---|---|"]
        for n in ("W", "V", "V1", "O"):
            t = res["tables"][n]
            p = t["pooled"]
            a = res["adj0"][n]["pooled"]["d_abs_model_torvik"]
            ase = max(a["se_game"], a["se_block"] if a["se_block"] == a["se_block"] else 0)
            L.append(f"| {n} | {p['n']} | {pb.f(p['model']['mae'])} | {pb.f(p['model']['brier'], 4)} | {pb._d(p['vs_base_mae'])} | "
                     f"{pb._d(p.get('vs_w_mae'))} | {pb._d(p['vs_last_mae'])} | {p['vs_base_mae']['season_wins']}/12 | "
                     f"{pb.f(t['totals']['x']['bias'], 3, True)} | {a['delta']:+.3f} ± {ase:.3f} |")
        pB = res["tables"]["W"]["pooled"]
        aB = res["adj0"]["B"]["pooled"]["d_abs_model_torvik"]
        L.append(f"| B | {pB['n']} | {pb.f(pB['base']['mae'])} | {pb.f(pB['base']['brier'], 4)} | — | — | — | — | "
                 f"{pb.f(res['tables']['W']['totals']['base']['bias'], 3, True)} | {aB['delta']:+.3f} |")
        L.append("")
        for n in ("V", "V1"):
            b = res["bar"][n]
            L += [f"## Bar and replacement rule: {n}", "",
                  f"- R (addendum 1). Δ MAE {n} − W {b['R']['d_mae_vs_w']:+.4f} vs −2 SE = {-2 * b['R']['se']:.4f} "
                  f"({b['R']['season_wins']}/12 seasons better): **{'PASS' if b['R']['pass'] else 'FAIL'}**",
                  f"1. Δ MAE vs B {b['1']['d_mae']:+.3f} vs −2 SE = {-2 * b['1']['se']:.3f}; Δ Brier {b['1']['d_brier']:+.5f}: "
                  f"**{'PASS' if b['1']['pass'] else 'FAIL'}**",
                  f"2. vs last season: 0–3 games {b['2']['d_mae_vs_last_0_3']:+.3f} ± {b['2']['se_0_3']:.3f}; November "
                  f"{b['2']['d_mae_vs_last_nov']:+.3f} ± {b['2']['se_nov']:.3f}: **{'PASS' if b['2']['pass'] else 'FAIL'}**",
                  f"3. buckets worse than B by more than 1 SE: {b['3']['worse_by_more_than_1se'] or 'none'}: "
                  f"**{'PASS' if b['3']['pass'] else 'FAIL'}**",
                  f"4. totals bias {b['4']['bias']:+.3f} vs B {b['4']['base_bias']:+.3f}: **{'PASS' if b['4']['pass'] else 'FAIL'}**",
                  f"5. grid edge after one widening: {b['5']['grid_edge'] or 'none'}: **{'PASS' if b['5']['pass'] else 'FAIL'}**",
                  f"- Lines 1–5: **{'PASS' if b['all'] else 'FAIL'}**. Replaces W: **{'yes' if b['replaces_w'] else 'no'}**.", ""]
        b = res["bar"]["W"]
        L += ["## W against the same bar lines (for reference; W is not tuned, line 5 does not apply)", "",
              f"1. {b['1']['d_mae']:+.3f} vs −2 SE = {-2 * b['1']['se']:.3f}, Δ Brier {b['1']['d_brier']:+.5f}: {'PASS' if b['1']['pass'] else 'FAIL'}. "
              f"2. 0–3 games {b['2']['d_mae_vs_last_0_3']:+.3f}, Nov {b['2']['d_mae_vs_last_nov']:+.3f}: {'PASS' if b['2']['pass'] else 'FAIL'}. "
              f"3. {'PASS' if b['3']['pass'] else 'FAIL'}. 4. {b['4']['bias']:+.3f} vs {b['4']['base_bias']:+.3f}: {'PASS' if b['4']['pass'] else 'FAIL'}.", ""]
        for n in ("V", "V1", "O"):
            g = res["grid"][n]
            ext = [x for r in res["edge"][n]["rounds"] for x in r["extend"]]
            L += [f"## {n}: per-fold picks", "",
                  "Grid after widening: " + "; ".join(f"{k} [{', '.join(str(x) for x in v)}]" for k, v in g.items()
                                                     if not (n == "O" and k == "W")) + ".",
                  "Widened: " + ("none" if not ext else "; ".join(f"{k} {e} → {v} (folds {h})" for k, e, v, h in ext)) +
                  ". Still at a non-natural edge: " + (str(res["edge"][n]["grid_edge"]) if res["edge"][n]["grid_edge"] else "none") + ".", "",
                  "| Fold | K0 | G | F | Seasons (m, ρ) | Solved as | Training MAE |", "|---|---|---|---|---|---|---|"]
            for y, c in res["choices"][n].items():
                pt = c["point"]
                wts = pt[3] if len(pt) > 3 else "—"
                L.append(f"| {y} | {pt[0]:g} | {pt[1]:g} | {pt[2]:g} | {wts} | {c['spec']} | {c['train_mae']:.4f} |")
            L.append("")
        for n in ("V", "V1", "O", "W"):
            t = res["tables"][n]
            label = n + (" (oracle, leaky)" if n == "O" else "")
            L += [f"## {label}: by games played (held-out)", ""] + pb.compare_md(t["gp"], "Bin", n)
            L += ["", f"## {label}: by month (held-out)", ""] + pb.compare_md(t["month"], "Month", n)
            L += ["", f"## {label}: per season (held-out; 2012, 2013, 2021 apart)", ""] + pb.compare_md(t["season"], "Season", n)
            L += ["", f"Totals: bias {pb.f(t['totals']['x']['bias'], 3, True)} (B {pb.f(t['totals']['base']['bias'], 3, True)}), "
                  f"MAE {pb.f(t['totals']['x']['mae'])} (B {pb.f(t['totals']['base']['mae'])}).", ""]
        L += ["## ADJ-0 tables: model vs Torvik vs last season", "",
              "ADJ-0 method: games all three forecasters cover, HCA and σ fitted per forecaster per fold. Rows: all, "
              "games-played buckets, months, then seasons 2014–2026 (2021 included, not counted)."]
        L += self.adj0_block(res["adj0"], ["B", "W", "V", "V1", "O"], pb)
        return "\n".join(L) + "\n"
