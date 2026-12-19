"""
cfb_ep2_build: CR-4a-2 EP models M1-M4, held-out evaluation and the kept model (prereg C5_ep2.md).

    # fit stage (one process per model, or M4 split by outer folds across processes)
    python manage.py cfb_ep2_build --enable fit --models M1,M2,M3
    python manage.py cfb_ep2_build --enable fit --models M4 --folds 2014-2019 --final
    python manage.py cfb_ep2_build --enable fit --models M4 --folds 2020-2025
    # assemble: evaluate, pick the kept model, write per-play EP / EPA only if it passes (disk floor checked)
    python manage.py cfb_ep2_build --enable assemble

OFF BY DEFAULT (needs --enable or settings.CFB_EP_ENABLED). Read-only on the DB. Fit parts are written to
<out>/ep2/ as npz + json: held-out class probabilities for the part's folds, and the final fit's EP for every EP row
(2014-2026) and class probabilities for 2026. Data, play rules and stalled-clock option A are CR-4a's.
"""

import json
import time
from pathlib import Path

import numpy as np
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from cfb import disk, ep
from cfb.management.commands.cfb_ep_build import (EVAL, SEASONS, BYTES_PER_ROW, closure, evaluate, load_ppa,
                                                  ppa_report, rules_report, write_plays)

MODELS = ("M1", "M2", "M3", "M4")
FINAL_SEASON = 2026
TIE = 0.001
CR4A_POOLED = {"M1": 1.2620826959609985, "M2": 1.2507010698318481}  # evidence/C5/ep_report.json


def parse_folds(text):
    if not text:
        return list(EVAL)
    a, b = (int(x) for x in text.split("-"))
    return [s for s in EVAL if a <= s <= b]


class Command(BaseCommand):
    help = "CR-4a-2: fit / assemble the EP models M1-M4 (off by default)."

    def add_arguments(self, parser):
        parser.add_argument("stage", choices=["fit", "assemble"])
        parser.add_argument("--enable", action="store_true")
        parser.add_argument("--out", default=str(Path.home() / "macfax-runs" / "cfb-ep"))
        parser.add_argument("--models", default="M1,M2,M3,M4")
        parser.add_argument("--folds", default="", help="Outer folds for this part, e.g. 2014-2019 (default all)")
        parser.add_argument("--final", action="store_true", help="Also fit on all of 2014-2025 (default when all folds)")
        parser.add_argument("--widen", action="store_true", help="M4 grid widened once (depth +10, rounds 500)")

    def log(self, *a):
        self.stdout.write(f"[{time.time() - self.t0:6.0f}s] " + " ".join(str(x) for x in a))
        self.stdout.flush()

    def handle(self, *args, **o):
        if not (o["enable"] or getattr(settings, "CFB_EP_ENABLED", False)):
            raise CommandError("cfb.ep is off by default: pass --enable (or set CFB_EP_ENABLED)")
        self.t0 = time.time()
        self.out = Path(o["out"]).expanduser()
        self.parts = self.out / "ep2"
        self.parts.mkdir(parents=True, exist_ok=True)
        self.R = ep.load_rows(SEASONS)
        R = self.R
        idx = np.flatnonzero(R["is_ep"])
        self.idx = idx
        self.S, self.Y = R["season"][idx], R["y"][idx].astype(int)
        self.D, self.DI, self.YT = R["down"][idx], R["distance"][idx], R["ytg"][idx]
        self.E, self.F, self.CELL = R["era"][idx], R["frozen"][idx], R["cell"][idx]
        self.T = R["t_a"][idx]  # stalled-clock option A (CR-4a)
        self.evm = np.isin(self.S, EVAL)
        self.log("loaded", len(R["game"]), "rows,", len(idx), "EP rows")
        if o["stage"] == "fit":
            folds = parse_folds(o["folds"])
            final = o["final"] or not o["folds"]
            for model in o["models"].split(","):
                self.fit_part(model, folds, final, o["widen"])
        else:
            self.assemble()

    # ── fit stage ───────────────────────────────────────────────────────────────────────────────────────
    def features(self, model, rows):
        D, DI, YT, T, E, F = (a[rows] for a in (self.D, self.DI, self.YT, self.T, self.E, self.F))
        if model in ("M1", "M2"):
            return ep.design(D, DI, YT, T, E, F, "A", model)
        if model == "M3":
            return ep.design_m3(DI, YT, T, E)
        return ep.gbm_features(D, DI, YT, T, E)

    def fit_model(self, model, rows, widen, tag):
        X, y = self.features(model, rows), self.Y[rows]
        if model in ("M1", "M2"):
            return ep.EPModel.fit(X, y), {}
        if model == "M3":
            return ep.PerDownModel.fit(self.D[rows], X, y), {}
        depths = ep.GBM_DEPTHS + ((10,) if widen else ())
        rounds = 500 if widen else ep.GBM_ROUNDS
        pick = ep.gbm_tune(X, y, self.S[rows], depths, rounds)
        self.log(f"M4 {tag}: depth {pick['depth']} rounds {pick['rounds']} inner {pick['inner_log_loss']:.5f}")
        pick["edge"] = pick["depth"] == depths[-1] or pick["rounds"] == rounds
        return ep.gbm_fit(X, y, pick["depth"], pick["rounds"]), pick

    def proba(self, model, fitted, rows):
        X = self.features(model, rows)
        if model == "M3":
            return fitted.proba(self.D[rows], X)
        return fitted.predict_proba(X) if model == "M4" else fitted.proba(X)

    def fit_part(self, model, folds, final, widen):
        if model not in MODELS:
            raise CommandError(f"unknown model {model}")
        P = {}
        info = {"model": model, "folds": folds, "final": final, "widen": widen, "picks": {}}
        for s in folds:
            tr = np.flatnonzero(self.evm & (self.S != s))
            te = np.flatnonzero(self.S == s)
            fitted, pick = self.fit_model(model, tr, widen, f"fold {s}")
            P[s] = self.proba(model, fitted, te).astype(np.float32)
            if pick:
                info["picks"][s] = pick
            self.log(f"{model} fold {s}: held-out log loss {ep.log_loss(P[s], self.Y[te]):.5f}")
        arrays = {f"P_{s}": v for s, v in P.items()}
        if final:
            fitted, pick = self.fit_model(model, np.flatnonzero(self.evm), widen, "final")
            if pick:
                info["picks"]["final"] = pick
            Pall = self.proba(model, fitted, np.arange(len(self.idx)))
            arrays["EP_final"] = ep.expected_points(Pall).astype(np.float32)
            arrays["P_final_2026"] = Pall[self.S == FINAL_SEASON].astype(np.float32)
            self.log(f"{model} final fit done")
        name = f"{model}_{'all' if folds == list(EVAL) else f'{folds[0]}-{folds[-1]}'}{'_wide' if widen else ''}"
        disk.check_floor(sum(a.nbytes for a in arrays.values()), f"ep2 part {name}", paths=[self.parts])
        np.savez_compressed(self.parts / f"{name}.npz", play_espn=self.R["play_espn"][self.idx], **arrays)
        (self.parts / f"{name}.json").write_text(json.dumps(info, indent=1, default=float))
        self.log("wrote", self.parts / f"{name}.npz")

    # ── assemble ───────────────────────────────────────────────────────────────────────────────────────
    def load_model(self, model):
        wide = any(self.parts.glob(f"{model}_*_wide.json"))
        P = np.full((len(self.idx), len(ep.CLASSES)), np.nan, np.float32)
        info = {"picks": {}, "widened": wide}
        ep_final = p26 = None
        for js in sorted(self.parts.glob(f"{model}_*.json")):
            if wide != js.stem.endswith("_wide"):
                continue
            z = np.load(js.with_suffix(".npz"))
            if not np.array_equal(z["play_espn"], self.R["play_espn"][self.idx]):
                raise CommandError(f"{js.stem}: EP rows differ from this load")
            meta = json.loads(js.read_text())
            for s in meta["folds"]:
                P[self.S == s] = z[f"P_{s}"]
            info["picks"].update(meta["picks"])
            if "EP_final" in z:
                ep_final, p26 = z["EP_final"].astype(float), z["P_final_2026"].astype(float)
        missing = [s for s in EVAL if np.isnan(P[self.S == s]).any()]
        if missing or ep_final is None:
            raise CommandError(f"{model}: missing folds {missing} or final fit")
        return P.astype(float), ep_final, p26, info

    def assemble(self):
        S, Y, evm = self.S, self.Y, self.evm
        PB = np.zeros((len(self.idx), len(ep.CLASSES)))
        for s in EVAL:
            tr, te = evm & (S != s), S == s
            PB[te] = ep.BinnedBaseline.fit(self.CELL[tr], Y[tr]).proba(self.CELL[te])
        base26 = ep.BinnedBaseline.fit(self.CELL[evm], Y[evm])
        m26 = S == FINAL_SEASON
        rep = {"rules": rules_report(self.R), "models": {}, "baseline_2026_log_loss": ep.log_loss(base26.proba(self.CELL[m26]), Y[m26])}
        finals = {}
        for model in MODELS:
            P, ep_final, p26, info = self.load_model(model)
            e = evaluate(P, PB, S, Y, self.D, self.DI, self.YT, self.T, self.E, self.F, self.CELL, evm)
            cells = e["closure_joint"]["cells"]
            e["failing_cells_by_down"] = {d: sum(1 for c in cells if c["key"] // 60 + 1 == d and abs(c["diff"]) > 0.25)
                                          for d in (1, 2, 3, 4)}
            e["cells_by_down"] = {d: sum(1 for c in cells if c["key"] // 60 + 1 == d) for d in (1, 2, 3, 4)}
            e["season_2026"] = {"rows": int(m26.sum()), "log_loss": ep.log_loss(p26, Y[m26]),
                                "closure": closure(ep_final[m26], ep.VALUES[Y[m26]], self.CELL[m26])}
            if model in CR4A_POOLED:
                e["cr4a_pooled_diff"] = e["pooled"]["model"] - CR4A_POOLED[model]
            if model == "M4":
                folds = [info["picks"][str(s)] if str(s) in info["picks"] else info["picks"][s] for s in EVAL]
                e["m4"] = {"picks": info["picks"], "widened": info["widened"],
                           "edge_folds": sum(bool(p["edge"]) for p in folds)}
            rep["models"][model] = e
            finals[model] = (ep_final, P)
            self.log(model, "pass", e["pass"], "pooled", round(e["pooled"]["model"], 5), "closure fails",
                     e["closure_joint"]["n_fail"], "seasons", e["seasons_beating_baseline"])
        passing = [m for m in MODELS if rep["models"][m]["pass"]]
        kept = None
        if passing:
            best = min(rep["models"][m]["pooled"]["model"] for m in passing)
            kept = next(m for m in passing if rep["models"][m]["pooled"]["model"] <= best + TIE)
        rep["kept"] = kept
        rep["passing"] = passing
        if kept is None:
            rep["plays_written"] = "not written: no model passes the bar"
        else:
            ep_final, P = finals[kept]
            n = len(self.R["game"])
            epv = np.full(n, np.nan)
            epv[self.idx] = ep_final
            ep_loso = np.full(n, np.nan)
            ep_loso[self.idx] = np.where(evm, ep.expected_points(P), np.nan)
            epa = ep.game_ep_after(self.R, epv) - epv
            ppa = load_ppa(self.R["play_espn"])
            rep["ppa"] = ppa_report(epa, ppa, self.R["season"], self.R["is_ep"])
            rep["epa_summary"] = {"mean_epa_ep_rows": float(np.nanmean(epa[self.idx]))}
            self.R["t_used"] = self.R["t_a"]
            try:
                free = disk.check_floor(BYTES_PER_ROW * n, "per-play EP files", paths=[self.out])
            except disk.DiskFloorReached as err:
                rep["plays_written"] = f"STOPPED at the disk floor: {err}"
            else:
                rep["plays_written"] = write_plays(self.out, self.R, epv, ep_loso, epa, ppa)
                rep["plays_written"]["free_before_gib"] = round(free / disk.GIB, 2)
                rep["plays_written"]["model"] = kept
        (self.out / "report_ep2.json").write_text(json.dumps(rep, indent=1, default=float))
        self.log("kept", kept, "| plays:", rep["plays_written"] if isinstance(rep["plays_written"], str) else "written")
