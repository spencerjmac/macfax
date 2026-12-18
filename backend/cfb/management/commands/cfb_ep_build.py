"""
cfb_ep_build: fit and evaluate the CR-4a EP model, then write per-play EP / EPA (prereg C4_ep.md).

    python manage.py cfb_ep_build --enable [--out ~/macfax-runs/cfb-ep] [--no-plays]

OFF BY DEFAULT: refuses without --enable or settings.CFB_EP_ENABLED. Read-only on the DB. Writes report.json and
model.json to --out, and one gzipped CSV of per-play EP / EPA per season unless --no-plays, after a disk-floor
check (cfb.disk; stops when free space would fall under the floor). CFBD's PPA is read here only as a
cross-check column and for the agreement correlation; the model never sees it.
"""

import csv
import gzip
import json
import time
from pathlib import Path

import numpy as np
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from cfb import disk, ep
from cfb.models import CFBTeam

SEASONS = list(range(2014, 2027))
EVAL = list(range(2014, 2026))
FINAL_SEASON = 2026
CLOSURE_MIN = 500
CLOSURE_TOL = 0.25
TIE = 1e-5
BYTES_PER_ROW = 120  # gzipped CSV, generous


class Command(BaseCommand):
    help = "Fit / evaluate the CR-4a EP model and write per-play EP and EPA (off by default)."

    def add_arguments(self, parser):
        parser.add_argument("--enable", action="store_true", help="Run although CFB_EP_ENABLED is off")
        parser.add_argument("--out", default=str(Path.home() / "macfax-runs" / "cfb-ep"))
        parser.add_argument("--no-plays", action="store_true", help="Skip the per-play files")

    def log(self, *a):
        self.stdout.write(f"[{time.time() - self.t0:6.0f}s] " + " ".join(str(x) for x in a))
        self.stdout.flush()

    def handle(self, *args, **o):
        if not (o["enable"] or getattr(settings, "CFB_EP_ENABLED", False)):
            raise CommandError("cfb.ep is off by default: pass --enable (or set CFB_EP_ENABLED)")
        self.t0 = time.time()
        out = Path(o["out"]).expanduser()
        out.mkdir(parents=True, exist_ok=True)
        R = ep.load_rows(SEASONS)
        self.log("loaded", len(R["game"]), "rows,", R["n_games"], "games")
        rep = {"rules": rules_report(R)}
        m = R["is_ep"]
        idx = np.flatnonzero(m)
        S, Y = R["season"][idx], R["y"][idx].astype(int)
        D, DI, YT = R["down"][idx], R["distance"][idx], R["ytg"][idx]
        E, F, CELL = R["era"][idx], R["frozen"][idx], R["cell"][idx]
        T = {"A": R["t_a"][idx], "B": R["t_raw"][idx]}
        evm = np.isin(S, EVAL)

        def X(spec, option, rows=slice(None)):
            return ep.design(D[rows], DI[rows], YT[rows], T[option][rows], E[rows], F[rows], option, spec)

        def loso(spec, option):
            P = np.zeros((len(idx), len(ep.CLASSES)), np.float32)
            for s in EVAL:
                tr, te = evm & (S != s), S == s
                model = ep.EPModel.fit(X(spec, option, tr), Y[tr])
                P[te] = model.proba(X(spec, option, te))
                self.log(f"{spec}/{option} fold {s} done")
            return P

        PB = np.zeros((len(idx), len(ep.CLASSES)))
        for s in EVAL:
            tr, te = evm & (S != s), S == s
            PB[te] = ep.BinnedBaseline.fit(CELL[tr], Y[tr]).proba(CELL[te])
        P = {("M1", "A"): loso("M1", "A"), ("M1", "B"): loso("M1", "B")}
        ll = {k: ep.log_loss(v[evm], Y[evm]) for k, v in P.items()}
        option = "A" if ll[("M1", "A")] < ll[("M1", "B")] - TIE else "B"
        rep["option"] = {"pooled_loso_log_loss": {"A": ll[("M1", "A")], "B": ll[("M1", "B")]}, "kept": option,
                         "frozen_rows_log_loss": {k[1]: ep.log_loss(v[evm & F], Y[evm & F]) for k, v in P.items()}}
        self.log("option", option, rep["option"])

        evals = {"M1": evaluate(P[("M1", option)], PB, S, Y, D, DI, YT, T[option], E, F, CELL, evm)}
        spec = "M1"
        if not evals["M1"]["pass"]:
            P[("M2", option)] = loso("M2", option)
            evals["M2"] = evaluate(P[("M2", option)], PB, S, Y, D, DI, YT, T[option], E, F, CELL, evm)
            failed = [c for c in ("log_loss", "closure") if not evals["M1"]["clauses"][c]]
            if evals["M2"]["pass"]:
                spec = "M2"
            rep["m2_rule"] = {"m1_failed": failed, "m2_pass": evals["M2"]["pass"], "kept": spec}
        rep["evaluation"] = evals
        rep["kept"] = {"spec": spec, "option": option}
        R["t_used"] = R["t_a"] if option == "A" else R["t_raw"]
        self.log("kept", spec, option, "M1 pass", evals["M1"]["pass"])

        # final fit on all of 2014-2025, applied to 2014-2026
        model = ep.EPModel.fit(X(spec, option, evm), Y[evm])
        Pall = model.proba(X(spec, option))
        base = ep.BinnedBaseline.fit(CELL[evm], Y[evm])
        m26 = S == FINAL_SEASON
        rep["season_2026"] = {"rows": int(m26.sum()), "log_loss": ep.log_loss(Pall[m26], Y[m26]),
                              "baseline_log_loss": ep.log_loss(base.proba(CELL[m26]), Y[m26]),
                              "closure": closure(ep.expected_points(Pall[m26]), ep.VALUES[Y[m26]], CELL[m26])}
        (out / "model.json").write_text(json.dumps(
            {"spec": spec, "option": option, "classes": ep.CLASSES, "values": ep.VALUES.tolist(),
             "fit_seasons": EVAL, "mean": model.mean.tolist(), "scale": model.scale.tolist(),
             "coef": model.coef.tolist(), "intercept": model.intercept.tolist()}, indent=1))

        epv = np.full(len(R["game"]), np.nan)
        epv[idx] = ep.expected_points(Pall)
        ep_loso = np.full(len(R["game"]), np.nan)
        ep_loso[idx] = np.where(evm, ep.expected_points(P[(spec, option)]), np.nan)
        after = ep.game_ep_after(R, epv)
        epa = after - epv
        ppa = load_ppa(R["play_espn"])
        rep["ppa"] = ppa_report(epa, ppa, R["season"], R["is_ep"])
        rep["epa_summary"] = {"mean_epa_ep_rows": float(np.nanmean(epa[idx])),
                              "by_season_mean": {int(s): float(np.nanmean(epa[idx][S == s])) for s in SEASONS}}
        self.log("PPA", rep["ppa"]["pooled"])

        if o["no_plays"]:
            rep["plays_written"] = "skipped (--no-plays)"
        else:
            need = BYTES_PER_ROW * len(R["game"])
            try:
                free = disk.check_floor(need, "per-play EP files", paths=[out])
            except disk.DiskFloorReached as e:
                rep["plays_written"] = f"STOPPED at the disk floor: {e}"
                self.log(rep["plays_written"])
            else:
                rep["plays_written"] = write_plays(out, R, epv, ep_loso, epa, ppa)
                rep["plays_written"]["free_before_gib"] = round(free / disk.GIB, 2)
        (out / "report.json").write_text(json.dumps(rep, indent=1, default=float))
        self.log("wrote", out / "report.json")


def rules_report(R) -> dict:
    s, n = R["season"], len(R["game"])
    reasons = {}
    for r in np.unique(R["reason"]):
        reasons[r or "ep_row"] = int((R["reason"] == r).sum())
    pen = R["play_type"] == "Penalty"
    rush = np.isin(R["play_type"], ["Rush", "Rushing Touchdown"])
    passes = np.isin(R["play_type"], list(ep.PASS_TYPES) + ["Sack"])
    by = {}
    for y in SEASONS:
        m = s == y
        by[y] = {"rows": int(m.sum()), "ep_rows": int((m & R["is_ep"]).sum()),
                 "frozen_rows": int((m & R["frozen"]).sum()),
                 "frozen_ep_rows": int((m & R["frozen"] & R["is_ep"]).sum()),
                 "penalty_rows": int((m & pen).sum()), "penalty_ep_rows": int((m & pen & R["is_ep"]).sum()),
                 "no_play_penalty_rows": int((m & R["no_play"]).sum()),
                 "scramble_text_rows": int((m & R["scramble"]).sum()),
                 "scramble_text_rush_or_pass_rows": int((m & R["scramble"] & (rush | passes)).sum()),
                 "rush_plus_pass_rows": int((m & (rush | passes)).sum()),
                 "kneels": int((m & (R["reason"] == "kneel")).sum()),
                 "spikes": int((m & (R["reason"] == "spike")).sum()),
                 "classes": np.bincount(R["y"][m & R["is_ep"]], minlength=7).tolist()}
    score = R["kind"] != ""
    return {"rows": n, "games": R["n_games"], "reasons": reasons, "by_season": by,
            "frozen_drives": R["frozen_drives"], "frozen_fallback_drives": R["frozen_fallback_drives"],
            "score_rows": int(score.sum()), "score_rows_without_team": int((score & (R["score_team"] < 0)).sum()),
            "score_kinds": {k: int((R["kind"] == k).sum()) for k in ("td", "fg", "safety")}}


def closure(pred, obs, keys, min_n=CLOSURE_MIN) -> dict:
    cells = []
    for k in np.unique(keys):
        m = keys == k
        if m.sum() >= min_n:
            cells.append({"key": int(k), "n": int(m.sum()), "pred": float(pred[m].mean()),
                          "obs": float(obs[m].mean()), "diff": float(pred[m].mean() - obs[m].mean())})
    worst = max((abs(c["diff"]) for c in cells), default=0.0)
    return {"cells": cells, "n_cells": len(cells), "max_abs_diff": worst,
            "n_fail": sum(abs(c["diff"]) > CLOSURE_TOL for c in cells), "pass": worst <= CLOSURE_TOL}


def evaluate(P, PB, S, Y, D, DI, YT, T, E, F, CELL, evm) -> dict:
    by = {}
    for s in EVAL:
        m = S == s
        by[s] = {"rows": int(m.sum()), "model": ep.log_loss(P[m], Y[m]), "baseline": ep.log_loss(PB[m], Y[m])}
        by[s]["beats"] = by[s]["model"] < by[s]["baseline"]
    pred, obs = ep.expected_points(P[evm]), ep.VALUES[Y[evm]]
    joint = closure(pred, obs, CELL[evm])
    tb = np.minimum((T[evm] * 10).astype(int), 9)
    one_way = {"ytg_bucket": closure(pred, obs, ep.ytg_bucket(YT[evm])), "down": closure(pred, obs, D[evm]),
               "dist_bucket": closure(pred, obs, ep.dist_bucket(DI[evm])), "t_decile_of_half": closure(pred, obs, tb)}
    calib = {}
    Pe = P[evm]
    for k, name in enumerate(ep.CLASSES):
        p = Pe[:, k].astype(float)
        hit = (Y[evm] == k).astype(float)
        order = np.argsort(p, kind="stable")
        bins = np.array_split(order, 10)
        calib[name] = [{"pred": float(p[b].mean()), "obs": float(hit[b].mean())} for b in bins]
    clauses = {"log_loss": all(v["beats"] for v in by.values()), "closure": joint["pass"]}
    return {"by_season": by, "seasons_beating_baseline": sum(v["beats"] for v in by.values()),
            "pooled": {"model": ep.log_loss(P[evm], Y[evm]), "baseline": ep.log_loss(PB[evm], Y[evm])},
            "by_era": {int(e): {"model": ep.log_loss(P[evm & (E == e)], Y[evm & (E == e)]),
                                "baseline": ep.log_loss(PB[evm & (E == e)], Y[evm & (E == e)])} for e in (1, 2, 3)},
            "frozen_rows": {"model": ep.log_loss(P[evm & F], Y[evm & F]),
                            "baseline": ep.log_loss(PB[evm & F], Y[evm & F]), "rows": int((evm & F).sum())},
            "closure_joint": joint, "closure_one_way": one_way, "calibration": calib,
            "clauses": clauses, "pass": all(clauses.values())}


def load_ppa(play_espn) -> np.ndarray:
    ids = play_espn.tolist()
    found = {}
    with connection.cursor() as cur:
        for i in range(0, len(ids), 200000):
            cur.execute("select espn_id, cfbd_ppa from cfb_cfbplay where espn_id = any(%s) and cfbd_ppa is not null",
                        [ids[i:i + 200000]])
            found.update(cur.fetchall())
    return np.array([found.get(i, np.nan) for i in ids], dtype=float)


def ppa_report(epa, ppa, season, is_ep) -> dict:
    from scipy.stats import pearsonr, spearmanr

    def corr(m):
        m = m & is_ep & np.isfinite(epa) & np.isfinite(ppa)
        if m.sum() < 3:
            return {"n": int(m.sum())}
        return {"n": int(m.sum()), "pearson": float(pearsonr(epa[m], ppa[m])[0]),
                "spearman": float(spearmanr(epa[m], ppa[m])[0]),
                "mean_epa": float(epa[m].mean()), "mean_ppa": float(ppa[m].mean())}

    every = np.ones(len(epa), bool)
    return {"pooled": corr(every), "by_season": {int(s): corr(season == s) for s in SEASONS},
            "ep_rows_with_ppa": int((is_ep & np.isfinite(ppa)).sum()), "ep_rows": int(is_ep.sum())}


def write_plays(out: Path, R, epv, ep_loso, epa, ppa) -> dict:
    team_espn = dict(CFBTeam.objects.values_list("id", "espn_id"))
    cls = np.array(ep.CLASSES, dtype=object)
    files = {}
    for s in SEASONS:
        rows = np.flatnonzero(R["season"] == s)
        path = out / f"ep_{s}.csv.gz"
        with gzip.open(path, "wt", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["game_espn_id", "play_espn_id", "period", "clock", "seconds_left_half_used", "down",
                        "distance", "yards_to_goal", "offense_espn_id", "defense_espn_id", "play_type", "ep_row",
                        "excluded_reason", "frozen_drive", "next_score", "ep", "ep_loso", "epa", "cfbd_ppa"])
            for i in rows:
                is_ep = bool(R["is_ep"][i])
                w.writerow([R["game_espn"][i], R["play_espn"][i], R["period"][i], R["clock"][i],
                            "" if not is_ep else round(float(R["t_used"][i]) * ep.HALF_SECONDS, 1),
                            R["down"][i], R["distance"][i], R["ytg"][i], team_espn.get(R["offense"][i], ""),
                            team_espn.get(R["defense"][i], ""), R["play_type"][i], int(is_ep), R["reason"][i],
                            int(R["frozen"][i]), cls[R["y"][i]] if is_ep else "",
                            fmt(epv[i]), fmt(ep_loso[i]), fmt(epa[i]), fmt(ppa[i])])
        files[s] = {"rows": int(len(rows)), "bytes": path.stat().st_size}
    return {"dir": str(out), "files": files, "total_bytes": sum(f["bytes"] for f in files.values())}


def fmt(x) -> str:
    return "" if not np.isfinite(x) else f"{x:.4f}"
