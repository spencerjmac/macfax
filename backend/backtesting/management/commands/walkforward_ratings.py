"""
N1 walk-forward (task 1b-3) to the pre-registration docs/model_status/prereg/N1_walkforward.md (6d8eeb0).

Read-only on the database (the session is set read only); writes only under --out-dir. Starts by checking the
numpy solve against compute_adjusted_ratings --as-of at three cutoffs and stops on any difference above 0.001.

    python manage.py walkforward_ratings --out-dir ~/Workspace/macfax-runs/n1-walkforward
"""

from __future__ import annotations

import json
import math
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from django.core.management.base import BaseCommand
from django.db import connection


def _jsonable(o):
    if isinstance(o, dict):
        return {str(k): _jsonable(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_jsonable(v) for v in o]
    if isinstance(o, (np.floating, float)):
        v = float(o)
        return None if math.isnan(v) else ("inf" if math.isinf(v) else v)
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.bool_):
        return bool(o)
    return o


class Command(BaseCommand):
    help = "N1 walk-forward of the as-of ratings, 2012-2026 (pre-registered)"

    def add_arguments(self, parser):
        parser.add_argument("--out-dir", required=True)
        parser.add_argument("--workers", type=int, default=0)
        parser.add_argument("--drop-projection", type=int, nargs="*", default=[],
                            help="Seasons whose frozen projection is left out (flat prior, no projection "
                                 "baseline). Not the pre-registered run.")
        parser.add_argument("--time-one", type=int, default=0,
                            help="Only time the committed configuration on this season, then stop")

    def handle(self, *args, **opts):
        from backtesting.walkforward import evaluate as we
        from backtesting.walkforward import report as rp
        from backtesting.walkforward import run as wr

        with connection.cursor() as cur:
            cur.execute("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY")
        from backtesting.walkforward import data as wd
        wd.DROP_PROJECTION = set(opts["drop_projection"])
        out = Path(opts["out_dir"]).expanduser()
        out.mkdir(parents=True, exist_ok=True)
        log = lambda m: self.stdout.write(m)   # noqa: E731
        t0 = time.time()
        meta = {"started_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "commit": subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                                         cwd=Path(__file__).resolve().parent).stdout.strip(),
                "code_hash": wr.code_hash(), "drop_projection": sorted(wd.DROP_PROJECTION), "prereg": "docs/model_status/prereg/N1_walkforward.md @ 6d8eeb0"}

        log("Start check: numpy solve vs compute_adjusted_ratings --as-of")
        chk = wr.start_check(out / "start_check")
        for r in chk:
            log(f"  {r['season']} {r['cutoff']}: max |diff| {r['max_abs_diff']:.6f} ({r['teams']} teams)")
        if not all(r["pass"] for r in chk):
            raise SystemExit("STOP: the numpy solve differs from the production --as-of solve by more than 0.001")
        meta["start_check"] = chk
        meta["pipeline_config"] = wr.check_config()

        workers = opts["workers"] or wr.workers_default()
        store = wr.SolveStore(out / "cache", workers, log)

        if opts["time_one"]:
            y = opts["time_one"]
            wr.setup([y], log)
            c = wr.COMMITTED
            t = time.time()
            store.workers = 1
            store.ensure([(y, c["s"], c["lam"], c["fade"] if wr._CTX[y].prior_active else None)])
            dt = time.time() - t
            log(f"Timing: {y}, one configuration, {len(wr._CTX[y].days)} daily solves: {dt:.1f} s "
                f"({1000 * dt / len(wr._CTX[y].days):.1f} ms a day)")
            n_tasks = len(wr.tasks_for(wr.GRID, [y]))
            log(f"  grid for this season: {n_tasks} configurations ≈ {n_tasks * dt / workers / 60:.1f} min on {workers} workers")
            return

        log("Season contexts")
        wr.setup(wr.ALL_SEASONS, log)
        log("Tuning (leave-one-season-out, grid-edge rule)")
        choices, grid, edge = wr.tune_all(store, log)
        for h in wr.COUNTED:
            choices[h]["fold"] = "loso"
        cfg_tuned = {y: choices[y] if y in wr.COUNTED else choices["all"] for y in wr.ALL_SEASONS}
        cfg_fixed = {y: dict(wr.COMMITTED) for y in wr.ALL_SEASONS}

        log("Evaluating the tuned run")
        tuned = we.run_eval(store, cfg_tuned)
        log("Evaluating the fixed-constant comparison")
        fixed = we.run_eval(store, cfg_fixed)

        start_ok = all(r["pass"] for r in chk)
        crit_t = we.criteria(tuned, edge["grid_edge"], start_ok)
        crit_f = we.criteria(fixed, [], start_ok)
        tab_t, tab_f = we.tables(tuned), we.tables(fixed)
        hca_rows = [we.hca_by_month(store, y, cfg_tuned[y]) for y in wr.ALL_SEASONS]
        hca_fixed = [we.hca_by_month(store, y, cfg_fixed[y]) for y in wr.ALL_SEASONS]
        excluded = {y: we.excluded_teams(y) for y in wr.ALL_SEASONS}
        ctx_info = {y: {"games": len(c.ev.game), "days": len(c.days), "teams": c.d.n_teams,
                        "team_game_rows": len(c.d.date), "prior": "projection" if c.prior_active else "flat",
                        "prior_meta": c.prior_meta, "prior_hca": c.prior_hca, "stored_hca": c.stored_hca,
                        "stored_sigma": c.stored_sigma}
                    for y, c in wr._CTX.items() if y in wr.ALL_SEASONS}
        meta["finished_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        meta["seconds"] = round(time.time() - t0, 1)
        meta["workers"] = workers

        # per-game records for the run directory
        for name, run in (("tuned", tuned), ("fixed", fixed)):
            np.savez_compressed(out / f"games_{name}.npz", **{
                f"{y}_{k}": v for y, r in run["recs"].items() for k, v in r.items() if isinstance(v, np.ndarray)})

        summary = {"meta": meta, "seasons": ctx_info, "grid_final": grid, "grid_edge": edge,
                   "choices": {str(k): v for k, v in choices.items()},
                   "tuned": {"criteria": crit_t, "tables": tab_t, "sigmas": tuned["sigmas"], "hca_by_month": hca_rows},
                   "fixed_comparison": {"criteria": crit_f, "tables": tab_f, "sigmas": fixed["sigmas"],
                                        "hca_by_month": hca_fixed},
                   "excluded_teams": excluded}
        (out / "summary.json").write_text(json.dumps(_jsonable(summary), indent=1))

        md = self.markdown(summary, choices, tuned, fixed, crit_t, crit_f, tab_t, tab_f, hca_rows, hca_fixed,
                           excluded, ctx_info, edge, meta, rp, wr)
        (out / "report.md").write_text(md)
        log(f"Done in {meta['seconds']} s. {out / 'report.md'}")

    @staticmethod
    def markdown(summary, choices, tuned, fixed, crit_t, crit_f, tab_t, tab_f, hca_rows, hca_fixed, excluded,
                 ctx_info, edge, meta, rp, wr) -> str:
        L = ["# N1 walk-forward, 2014-2026 (task 1b-3)", "",
             f"Pre-registration: `{meta['prereg']}`. Code commit {meta['commit']} (hash {meta['code_hash']}). "
             f"Run {meta['started_utc']} to {meta['finished_utc']} ({meta['seconds']} s, {meta['workers']} workers), "
             "local DB, read-only session. Nothing written to the database.", "",
             "Start check (numpy vs `compute_adjusted_ratings --as-of`, stop above 0.001): " +
             "; ".join(f"{r['season']} {r['cutoff']} {r['max_abs_diff']:.6f}" for r in meta["start_check"]) + ".", "",
             "## Pass/fail: tuned run (judged)", ""]
        L += rp.criteria_md(crit_t)
        L += ["", "## Pooled, 12 counted seasons: tuned run", ""] + rp.pooled_table(tab_t)
        L += ["", "## Per season: tuned run", "", "Counted seasons:", ""] + rp.season_table(tab_t, wr.COUNTED)
        L += ["", "Reported apart (not judged): 2021 and 2012-13.", ""] + rp.season_table(tab_t, wr.APART)
        L += ["", "Δ = model minus baseline on the games both cover; SE = paired game SE for one season.", ""]
        L += ["## Chosen constants per fold", ""] + rp.folds_table(choices | {y: choices["all"] for y in wr.APART},
                                                                   tuned["sigmas"], wr.ALL_SEASONS)
        L += ["", "Grid after the edge rule: " + "; ".join(
            f"{k} {[rp.f(v, 4) for v in g]}" for k, g in summary["grid_final"].items()) + "."]
        ext = [x for r in edge["rounds"] for x in r["extend"]]
        L += ["", "Extensions: " + ("none" if not ext else "; ".join(f"{k} {e} → {v} (folds {h})" for k, e, v, h in ext)) +
              ". Still at a non-natural edge: " + ("none" if not edge["grid_edge"] else str(edge["grid_edge"])) + "."]
        L += ["", "## In-fold HCA by month vs stored HCA: tuned run", "",
              "Mean of the daily as-of HCA (fold's constants) over the month's game days; stored HCA is the season's "
              "full-season value in `NationalAverages`.", ""] + rp.hca_table(hca_rows)
        L += ["", "## By month, pooled over counted seasons: tuned run", ""] + rp.month_table(tab_t)
        L += ["", "## Calibration, pooled: tuned run", ""] + rp.calib_table(tab_t)
        L += ["", "## Fixed-constant comparison (labelled; not judged)", "",
              "Constants at their committed values (s 1, λ 0.004, fade 30, PRIOR_GAMES 1800) in every season; σ still "
              "fitted per forecaster leave-one-season-out.", ""]
        L += rp.criteria_md(crit_f)
        L += [""] + rp.pooled_table(tab_f)
        L += ["", "Per season:", ""] + rp.season_table(tab_f, wr.ALL_SEASONS)
        L += ["", "HCA by month:", ""] + rp.hca_table(hca_fixed)
        L += ["", "## Inputs per season", "", "| Season | Games | Days | Teams | Team-game rows | Prior | Projection rows mapped | Coverage | Last-season excluded teams | Projection excluded teams |",
              "|---|---|---|---|---|---|---|---|---|---|"]
        for y in wr.ALL_SEASONS:
            c = ctx_info[y]
            ex = excluded[y]
            L.append(f"| {y} | {c['games']} | {c['days']} | {c['teams']} | {c['team_game_rows']} | {c['prior']} | "
                     f"{c['prior_meta'].get('rows_mapped', '—')} | {rp.f(c['prior_meta'].get('coverage'), 3)} | "
                     f"{len(ex['last'])}: {', '.join(ex['last']) or '—'} | "
                     f"{(str(len(ex['proj'])) + ': ' + (', '.join(ex['proj']) or '—')) if 'proj' in ex else '—'} |")
        return "\n".join(L) + "\n"
