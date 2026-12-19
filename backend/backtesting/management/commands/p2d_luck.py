"""
N1 P2d: luck-neutral game efficiencies before solving, to docs/model_status/prereg/N1_P2d_luck.md.

Read-only on the database (the session is set read only); writes only under --out-dir.

    python manage.py p2d_luck --out-dir ~/Workspace/macfax-runs/p2d/run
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

P2A_CACHE = Path("~/Workspace/macfax-runs/p2a/run/cache").expanduser()
NAMES = {"d1": "VL-d1 (defence only)", "d2": "VL-d2 (offence and defence)"}
BOX_SQL = """
select g.season_year, count(*), sum((t.fga > 0)::int), sum((t.ftm > t.fta or t.fg3m > t.fg3a or t.fg3a > t.fga)::int),
       sum((t.fga > 0 and t.pts <> 2 * t.fgm + t.fg3m + t.ftm)::int)
from core_teamgamestats t join core_game g on g.id = t.game_id
where g.status = 'final' and g.season_year between 2011 and 2026 group by 1 order by 1
"""


class Command(BaseCommand):
    help = "N1 P2d luck-neutral game efficiencies (pre-registered)"

    def add_arguments(self, parser):
        parser.add_argument("--out-dir", required=True)
        parser.add_argument("--workers", type=int, default=0)
        parser.add_argument("--skip-start-check", action="store_true")

    def handle(self, *args, **opts):
        from backtesting.p1 import bars as pb
        from backtesting.p1 import run as pr
        from backtesting.p2a0 import bars as p2b
        from backtesting.p2d import run as p2
        from backtesting.walkforward import run as wr

        with connection.cursor() as cur:
            cur.execute("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY")
            cur.execute(BOX_SQL)
            box_sql = [dict(zip(("season", "rows", "with_box", "inconsistent", "pts_identity_mismatch"), r))
                       for r in cur.fetchall()]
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
                "prereg": "docs/model_status/prereg/N1_P2d_luck.md", "spec_v": list(p2.LIVE_V), "r_grid": list(p2.R_GRID),
                "box_sql": box_sql}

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
        log("Empirical-Bayes k per season (from S-1)")
        p2.prepare(wr.ALL_SEASONS, log)
        meta["coverage"] = p2.coverage()
        meta["closure_k0"] = p2.closure_k0()
        log("Closure, k = 0 (max |team sum of deltas|): " +
            "; ".join(f"{r['season']} {r['cutoff']} {r['max_abs_team_sum']:.1e}" for r in meta["closure_k0"]))
        if any(r["max_abs_team_sum"] > 1e-6 for r in meta["closure_k0"]):
            raise SystemExit("STOP: closure with k = 0 fails")
        meta["sizes"] = p2.sizes()

        sv = p2.LIVE_V
        all_specs = [p2.spec(v, r) for v in p2.VARIANTS for r in p2.R_GRID]
        log(f"V and {len(all_specs)} VL specs")
        runner.ensure_full([(y, s) for y in wr.ALL_SEASONS for s in [sv] + all_specs])

        vcheck = {}
        for y in wr.ALL_SEASONS:
            p = P2A_CACHE / f"{pr.key(y, sv)}.npz"
            if p.exists():
                with np.load(p) as z:
                    vcheck[y] = max(float(np.max(np.abs(z[k] - runner.full[(y, sv)][k]))) for k in ("m0", "tot", "hca_cur"))
        meta["v_vs_p2a_max_abs_diff"] = vcheck
        log("V vs the P2a run (max |diff|): " + "; ".join(f"{y} {v:.1e}" for y, v in vcheck.items()))

        run_v = pb.records(runner, {y: sv for y in wr.ALL_SEASONS})
        pb.save_games(run_v, out / "V")
        res = {"meta": meta, "variants": {}}
        for v in p2.VARIANTS:
            ch = p2.tune(runner, v)
            log(f"{v}: picks " + ", ".join(f"{h}:{ch[h]['r']:g}" for h in wr.COUNTED) + f"; all {ch['all']['r']:g}")
            spec_for = {y: p2.spec(v, (ch[y] if y in wr.COUNTED else ch["all"])["r"]) for y in wr.ALL_SEASONS}
            run_x = pb.records(runner, spec_for)
            pb.save_games(run_x, out / f"VL_{v}")
            t = p2b.tables(run_x, run_v, label=f"VL-{v}")
            res["variants"][v] = {"choices": ch, "tables": t, "bar": p2b.bar(t)}
        self.finish(out, res, meta, t0, workers, log, lambda: self.md(res, pb, p2b, wr))

    def finish(self, out, res, meta, t0, workers, log, md):
        meta["finished_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        meta["seconds"] = round(time.time() - t0, 1)
        meta["workers"] = workers
        (out / "p2d.json").write_text(json.dumps(_jsonable(res), indent=1))
        (out / "p2d.md").write_text(md())
        log(f"Done in {meta['seconds']} s. {out / 'p2d.md'}")

    @staticmethod
    def md(res, pb, p2b, wr) -> str:
        m = res["meta"]
        L = ["# N1 P2d: luck-neutral game efficiencies before solving", "",
             f"Pre-registration `{m['prereg']}`. Code {m['commit']}{' + uncommitted changes' if m['dirty'] else ''}. "
             f"Run {m['started_utc']} to {m['finished_utc']} ({m['seconds']} s, {m['workers']} workers), local DB, "
             "read-only session.", "",
             "Start check (numpy vs `compute_adjusted_ratings --as-of`, stop above 0.001): " +
             "; ".join(f"{r['season']} {r['cutoff']} {r['max_abs_diff']:.6f}" for r in m["start_check"]) + ".", "",
             f"V = `{tuple(m['spec_v'])}`, live constants in every season. VL = V with free throws at the shooter's as-of "
             "FT% and threes pulled toward its as-of 3P% by r (nested LOSO over r ∈ {0, .25, .5, .75, 1}); d1 rescoring the "
             "opponent's shooting only (defence), d2 both sides. Held-out: each counted season under its own fold's r. "
             "Paired differences VL − V; SE = larger of paired game SE and season-block SE.", "",
             "Checks: closure with k = 0 (max |team sum of Δ|) " +
             "; ".join(f"{r['season']} {r['cutoff']} {r['max_abs_team_sum']:.1e}" for r in m["closure_k0"]) +
             f". V against the P2a run of the same spec, max |diff| {max(m['v_vs_p2a_max_abs_diff'].values()):.1e}.", "",
             "## Bar summary (same bar as P2a0 / P2a)", "",
             "| Variant | r picks (held-out folds) | Pooled Δ MAE ± SE | Line 1 gain | Line 2 buckets | Line 3 totals | Result |",
             "|---|---|---|---|---|---|---|"]
        for v, r in res["variants"].items():
            b, p, ch = r["bar"], r["tables"]["pooled"], r["choices"]
            picks = sorted({ch[h]["r"] for h in wr.COUNTED})
            L.append(f"| {NAMES[v]} | {', '.join(f'{x:g}' for x in picks)} | {pb._d(p['vs_base_mae'], 4)} | "
                     f"{'PASS' if b['1']['pass'] else 'FAIL'} | {'PASS' if b['2']['pass'] else 'FAIL'} | "
                     f"{'PASS' if b['3']['pass'] else 'FAIL'} | **{'PASS' if b['all'] else 'FAIL'}** |")
        L += ["", "## Box data", "",
              "All final rows (any division), from the database:", "",
              "| Season | Rows | With box | Inconsistent (FTM>FTA, 3PM>3PA, 3PA>FGA) | pts ≠ 2·FGM+3PM+FTM |", "|---|---|---|---|---|"]
        for r in m["box_sql"]:
            L.append(f"| {r['season']} | {r['rows']} | {r['with_box']} | {r['inconsistent']} | {r['pts_identity_mismatch']} |")
        L += ["", "The solve's D-I v D-I rows, the empirical-Bayes k (attempts, from season S−1) and league rates:", "",
              "| Season | Rows | Box ok | No box | Inconsistent | League FT% | League 3P% | k_FT | k_3 |", "|---|---|---|---|---|---|---|---|---|"]
        for r in m["coverage"]:
            L.append(f"| {r['season']} | {r['rows']} | {r['box_ok']} | {r['no_box']} | {r['inconsistent']} | {r['league_ft']:.4f} | "
                     f"{r['league_3']:.4f} | {r['k_ft']:.0f} | {r['k_3']:.0f} |")
        L += ["", "Size of the adjustment per team-game row at the season's last forecast day (points; 3P part at r = 1):", "",
              "| Season | mean |Δ FT| | mean |Δ 3P| | mean |Δ both| | SD Δ both | mean Δ FT | mean Δ 3P |", "|---|---|---|---|---|---|---|"]
        for r in m["sizes"]:
            L.append(f"| {r['season']} | {r['mean_abs_ft']:.3f} | {r['mean_abs_3']:.3f} | {r['mean_abs_both']:.3f} | {r['sd_both']:.3f} | "
                     f"{r['mean_ft']:+.3f} | {r['mean_3']:+.3f} |")
        L.append("")
        for v, r in res["variants"].items():
            t, b, p, ch = r["tables"], r["bar"], r["tables"]["pooled"], r["choices"]
            lab = f"VL-{v}"
            r1 = b["1"]
            L += [f"# {NAMES[v]}", "", "## r: per-fold picks and training MAE", "",
                  "| Held-out season | r | Training MAE (other 11) |", "|---|---|---|"]
            L += [f"| {h} | {ch[h]['r']:g} | {ch[h]['train_mae']:.5f} |" for h in wr.COUNTED]
            L += [f"| all 12 (used for 2012, 2013, 2021) | {ch['all']['r']:g} | {ch['all']['train_mae']:.5f} |", "",
                  "MAE on all 12 counted seasons by r: " + "; ".join(f"r {float(k):g}: {val:.5f}" for k, val in ch["mae_by_r_all12"].items()) + ".", "",
                  "## Bar", "",
                  f"1. Gain. (a) pooled Δ MAE {r1['pooled_d_mae']:+.4f} vs −2 SE = {-2 * r1['pooled_se']:.4f}: "
                  f"**{'PASS' if r1['a'] else 'FAIL'}**. (b) Feb+Mar Δ MAE {r1['feb_mar_d_mae']:+.4f} vs −2 SE = {-2 * r1['feb_mar_se']:.4f}, "
                  f"November Δ {r1['nov_d_mae']:+.4f} vs +1 SE = {r1['nov_se']:.4f}: **{'PASS' if r1['b'] else 'FAIL'}**. "
                  f"Line 1: **{'PASS' if r1['pass'] else 'FAIL'}**.",
                  f"2. Buckets worse than V by more than 1 SE: {b['2']['worse_by_more_than_1se'] or 'none'}: "
                  f"**{'PASS' if b['2']['pass'] else 'FAIL'}**.",
                  f"3. |totals bias| {lab} {abs(b['3']['bias_vh']):.3f} (signed {b['3']['bias_vh']:+.3f}) vs V {abs(b['3']['bias_v']):.3f} "
                  f"({b['3']['bias_v']:+.3f}): **{'PASS' if b['3']['pass'] else 'FAIL'}**.",
                  f"**{lab} against the bar: {'PASS' if b['all'] else 'FAIL'}.**", "",
                  "## Pooled, 12 counted seasons (held-out)", "",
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
            L += ["", "## Tail bias", ""] + p2b.tail_md(t, lab) + [""]
        return "\n".join(L) + "\n"
