"""
cfb_ep3_check: CR-4a-3 acceptance checks on M3 and M4 as CR-4a-2 fitted them (prereg C5_ep3_closure.md, POST HOC).

    python manage.py cfb_ep3_check --enable [--out ~/macfax-runs/cfb-ep]

Reads the CR-4a-2 parts in <out>/ep2/ (held-out probabilities, final-fit EP), refits the final models with the stored
settings (must reproduce the stored final EP), then runs (a) log loss, (b) drive-clustered closure, (c) smoothness for
M3 and M4, keeps M4 if it passes all three (else M3, else none) and, if one is kept, writes per-play EP / EPA for
2014-2026 after a disk-floor check. OFF BY DEFAULT (--enable or settings.CFB_EP_ENABLED). Read-only on the DB.
"""

import json
import time
from pathlib import Path

import numpy as np
from django.conf import settings
from django.core.management.base import CommandError

from cfb import disk, ep
from cfb.management.commands.cfb_ep2_build import Command as Ep2Command
from cfb.management.commands.cfb_ep_build import EVAL, SEASONS, BYTES_PER_ROW, closure, load_ppa, ppa_report, write_plays

CANDIDATES = ("M4", "M3")  # preference order
FINAL_SEASON = 2026
REFIT_TOL = 1e-4
SENSITIVITY = ({"t": 0.75, "era": 3, "label": "primary (t 0.75, era 2023+)"},
               {"t": 0.25, "era": 3, "label": "t 0.25, era 2023+"},
               {"t": 0.75, "era": 1, "label": "t 0.75, era 2014-17"})


class Command(Ep2Command):
    help = "CR-4a-3: noise-aware closure and smoothness checks on M3 / M4; per-play EP from the kept model."

    def add_arguments(self, parser):
        parser.add_argument("--enable", action="store_true")
        parser.add_argument("--out", default=str(Path.home() / "macfax-runs" / "cfb-ep"))

    def handle(self, *args, **o):
        if not (o["enable"] or getattr(settings, "CFB_EP_ENABLED", False)):
            raise CommandError("cfb.ep is off by default: pass --enable (or set CFB_EP_ENABLED)")
        self.t0 = time.time()
        self.out = Path(o["out"]).expanduser()
        self.parts = self.out / "ep2"
        R = self.R = ep.load_rows(SEASONS)
        idx = self.idx = np.flatnonzero(R["is_ep"])
        self.S, self.Y = R["season"][idx], R["y"][idx].astype(int)
        self.D, self.DI, self.YT = R["down"][idx], R["distance"][idx], R["ytg"][idx]
        self.E, self.F, self.CELL = R["era"][idx], R["frozen"][idx], R["cell"][idx]
        self.T = R["t_a"][idx]
        self.evm = np.isin(self.S, EVAL)
        self.log("loaded", len(R["game"]), "rows,", len(idx), "EP rows")
        S, Y, evm = self.S, self.Y, self.evm
        v = ep.VALUES[Y]
        drive = R["drive"][idx]
        drive = np.where(drive >= 0, drive, -1 - np.arange(len(idx)))     # no drive: its own cluster
        half = np.where(np.isin(R["period"][idx], (1, 2)), 0, 1)
        halfkey = R["game"][idx] * 2 + half
        m26 = S == FINAL_SEASON

        PB = np.zeros((len(idx), len(ep.CLASSES)))
        for s in EVAL:
            tr, te = evm & (S != s), S == s
            PB[te] = ep.BinnedBaseline.fit(self.CELL[tr], Y[tr]).proba(self.CELL[te])

        rep = {"models": {}, "clusters_2014_2025": {"drives": int(len(np.unique(drive[evm]))),
                                                     "game_halves": int(len(np.unique(halfkey[evm])))}}
        for model in CANDIDATES:
            P, ep_final, p26, info = self.load_model(model)
            pred = ep.expected_points(P)
            # (a)
            by = {}
            for s in EVAL:
                m = S == s
                by[s] = {"model": ep.log_loss(P[m], Y[m]), "baseline": ep.log_loss(PB[m], Y[m])}
                by[s]["beats"] = by[s]["model"] < by[s]["baseline"]
            a = {"by_season": by, "seasons_beating": sum(b["beats"] for b in by.values()),
                 "pass": all(b["beats"] for b in by.values())}
            # (b)
            cl = ep.closure_z(pred[evm], v[evm], self.CELL[evm], drive[evm])
            sens = {"iid": ep.closure_z(pred[evm], v[evm], self.CELL[evm], np.arange(int(evm.sum()))),
                    "game_half": ep.closure_z(pred[evm], v[evm], self.CELL[evm], halfkey[evm])}
            cl26 = ep.closure_z(ep_final[m26], v[m26], self.CELL[m26], drive[m26])
            fixed = closure(pred[evm], v[evm], self.CELL[evm])
            b = {"drive_clustered": cl, "sensitivity": {k: {x: c[x] for x in c if x != "cells"} for k, c in sens.items()},
                 "season_2026": {"drive_clustered": {k: x for k, x in cl26.items() if k != "cells"},
                                 "cells": cl26["cells"], "log_loss": ep.log_loss(p26, Y[m26])},
                 "fixed_0.25": {"n_fail": fixed["n_fail"], "max_abs_diff": fixed["max_abs_diff"]},
                 "median_se_ratio_cluster_over_iid": float(np.median(
                     [c["se"] / max(i["se"], 1e-12) for c, i in zip(cl["cells"], sens["iid"]["cells"])])),
                 "pass": cl["pass"]}
            # (c) refit the final model, check it reproduces the stored final EP
            fitted = self.refit_final(model, info)
            ep_refit = self.predict_ep(model, fitted, self.D, self.DI, self.YT, self.T, self.E)
            diff = float(np.abs(ep_refit - ep_final).max())
            self.log(model, "refit vs stored final EP: max abs diff", diff)
            if diff > REFIT_TOL:
                raise CommandError(f"{model}: refit does not reproduce the stored final EP (max diff {diff:.2e})")
            c = {"refit_max_abs_diff": diff, "scenarios": []}
            for sc in SENSITIVITY:
                res = {}
                for down, dist, ytg in ep.smoothness_states():
                    n = len(ytg)
                    curve = self.predict_ep(model, fitted, np.full(n, down), np.full(n, dist), ytg,
                                            np.full(n, sc["t"]), np.full(n, sc["era"]))
                    res[f"{down}&{dist}"] = {**ep.smoothness_check(ytg, curve), "ytg": ytg.tolist(), "ep": curve.tolist()}
                c["scenarios"].append({**sc, "states": res, "pass": all(r["pass"] for r in res.values())})
            c["pass"] = c["scenarios"][0]["pass"]
            rep["models"][model] = {"a": a, "b": b, "c": c, "pass_all": a["pass"] and b["pass"] and c["pass"],
                                    "pooled_log_loss": ep.log_loss(P[evm], Y[evm]), "info": info.get("picks", {}).get("final")}
            self.log(model, "(a)", a["pass"], "(b)", b["pass"], "(c)", c["pass"],
                     "over 3.5:", cl["n_over_3.5"], "over 2.58:", cl["n_over_2.58"], "allowed", round(cl["allowed_over_2.58"], 2))
            rep["models"][model]["_final"] = ep_final
            rep["models"][model]["_P"] = P
        kept = next((m for m in CANDIDATES if rep["models"][m]["pass_all"]), None)
        rep["kept"] = kept
        rep["baseline_2026_log_loss"] = ep.log_loss(ep.BinnedBaseline.fit(self.CELL[evm], Y[evm]).proba(self.CELL[m26]), Y[m26])
        if kept is None:
            rep["plays_written"] = "not written: neither M4 nor M3 passes all three"
        else:
            ep_final, P = rep["models"][kept]["_final"], rep["models"][kept]["_P"]
            n = len(R["game"])
            epv = np.full(n, np.nan)
            epv[idx] = ep_final
            ep_loso = np.full(n, np.nan)
            ep_loso[idx] = np.where(evm, ep.expected_points(P), np.nan)
            epa = ep.game_ep_after(R, epv) - epv
            ppa = load_ppa(R["play_espn"])
            rep["ppa"] = ppa_report(epa, ppa, R["season"], R["is_ep"])
            rep["epa_summary"] = {"mean_epa_ep_rows": float(np.nanmean(epa[idx])),
                                  "by_season_mean": {int(s): float(np.nanmean(epa[idx][S == s])) for s in SEASONS}}
            R["t_used"] = R["t_a"]
            try:
                free = disk.check_floor(BYTES_PER_ROW * n, "per-play EP files", paths=[self.out])
            except disk.DiskFloorReached as err:
                rep["plays_written"] = f"STOPPED at the disk floor: {err}"
            else:
                rep["plays_written"] = write_plays(self.out, R, epv, ep_loso, epa, ppa)
                rep["plays_written"]["free_before_gib"] = round(free / disk.GIB, 2)
                rep["plays_written"]["model"] = kept
        for m in rep["models"].values():
            m.pop("_final"), m.pop("_P")
        (self.out / "report_ep3.json").write_text(json.dumps(rep, indent=1, default=float))
        self.log("kept", kept, "|", rep["plays_written"] if isinstance(rep["plays_written"], str) else "per-play files written")

    # ── helpers ───────────────────────────────────────────────────────────────────────────────────────
    def refit_final(self, model, info):
        rows = np.flatnonzero(self.evm)
        if model == "M3":
            return self.fit_model("M3", rows, False, "final")[0]
        pick = info["picks"]["final"]
        X, y = self.features("M4", rows), self.Y[rows]
        return ep.gbm_fit(X, y, int(pick["depth"]), int(pick["rounds"]))

    @staticmethod
    def predict_ep(model, fitted, down, dist, ytg, t, era) -> np.ndarray:
        if model == "M3":
            P = fitted.proba(down, ep.design_m3(dist, ytg, t, era))
        else:
            P = fitted.predict_proba(ep.gbm_features(down, dist, ytg, t, era))
        return ep.expected_points(P)
