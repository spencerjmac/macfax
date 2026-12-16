"""
P1-0b: the NCAA preseason projection (TeamSeasonProjection). Read-only on the local database. Writes the result
tables (markdown fragments and one JSON) to <work-dir>; P1_0b_projection.md is assembled from them.

Run from backend/ with the backend venv, after the 1b-3 run1 (games_tuned.npz) and the S1 Torvik bundles exist:

    python P1_0b_projection.py <work-dir>

Torvik enters only as game-level and team-level statistics of the comparison (no rating or team row is written).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from scipy.stats import norm, pearsonr, spearmanr

import django

django.setup()
from django.db import connection  # noqa: E402

with connection.cursor() as cur:
    cur.execute("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY")

from backtesting.adj0 import buckets as bk  # noqa: E402
from backtesting.scorecard import s1, torvik as tv  # noqa: E402
from backtesting.scorecard.s1 import losses, paired, summarise  # noqa: E402
from backtesting.walkforward import data as wd  # noqa: E402
from backtesting.walkforward.run import COUNTED  # noqa: E402
from ncaa.models import PlayerSeasonProjection, PlayerSeasonStats, TeamSeasonProjection  # noqa: E402

RUNS = Path("~/Workspace/macfax-runs").expanduser()
RUN1 = RUNS / "n1-walkforward" / "run1"
TORVIK = RUNS / "scorecard-s1" / "torvik_raw"
PROJ_YEARS = (2020, 2022, 2023, 2024, 2025, 2026)
POOLS = {"2022-26": (2022, 2023, 2024, 2025, 2026), "2020": (2020,), "2020, 2022-26": PROJ_YEARS}
SETS = {"both teams at game 1": lambda gp: gp.max(axis=1) == 0, "either team at game 1 (ADJ-0 '0' bucket)": lambda gp: gp.min(axis=1) == 0}


def f(v, nd=3, signed=False):
    if v is None or (isinstance(v, float) and v != v):
        return "—"
    return f"{v:+.{nd}f}" if signed else f"{v:.{nd}f}"


def table(head, rows):
    return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]


# ── item 1 numbers from the database ──────────────────────────────────────────────────────────────────────────

def stored_rows() -> list[dict]:
    out = []
    for py in (2020, 2022, 2023, 2024, 2025, 2026, 2027):
        ids = wd.d1_team_set(py)
        rows = list(TeamSeasonProjection.objects.filter(projected_season_year=py, projected_adj_em__isnull=False)
                    .values("team_id", "projected_adj_o", "projected_adj_d", "projected_adj_em", "computed_at",
                            "returner_minutes_fraction", "from_season__year"))
        d1 = [r for r in rows if r["team_id"] in set(ids)]
        em = np.array([r["projected_adj_em"] for r in d1])
        out.append({"projected": py, "from": sorted({r["from_season__year"] for r in rows}), "rows": len(rows), "d1_teams": len(ids), "d1_rows": len(d1),
                    "em_mean": float(em.mean()), "em_sd": float(em.std(ddof=1)), "em_min": float(em.min()), "em_max": float(em.max()),
                    "o_mean": float(np.mean([r["projected_adj_o"] for r in d1])), "d_mean": float(np.mean([r["projected_adj_d"] for r in d1])),
                    "first": min(r["computed_at"] for r in rows).isoformat(timespec="minutes"),
                    "last": max(r["computed_at"] for r in rows).isoformat(timespec="minutes"),
                    "ret_mean": float(np.mean([r["returner_minutes_fraction"] for r in d1 if r["returner_minutes_fraction"] is not None]))})
    return out


def player_rows() -> list[dict]:
    out = []
    for fy in (2019, 2021, 2022, 2023, 2024, 2025, 2026):
        q = PlayerSeasonProjection.objects.filter(from_season__year=fy)
        n = q.count()
        out.append({"from": fy, "rows": n, "first": q.order_by("computed_at").values_list("computed_at", flat=True).first().isoformat(timespec="minutes"),
                    "last": q.order_by("-computed_at").values_list("computed_at", flat=True).first().isoformat(timespec="minutes"),
                    "newcomer": q.filter(recruitment_type="newcomer").count(), "returner": q.filter(recruitment_type="returner").count(),
                    "transfer": q.filter(recruitment_type="transfer").count(),
                    "recruit_prior": q.filter(recruiting_prior_used=True).count(), "prior_rapm": q.filter(prior_rapm_used=True).count()})
    return out


def pss_quality() -> list[dict]:
    out = []
    for y in range(2015, 2027):
        q = PlayerSeasonStats.objects.filter(season__year=y)
        n = q.count()
        out.append({"season": y, "rows": n, "obpr": q.filter(obpr__isnull=False).count(), "box": q.filter(box_obpr__isnull=False).count()})
    return out


def turnover(py: int) -> dict:
    """How much of the roster the projection carries (source season S-1) is still on the team in S. Diagnostic only:
    it reads season S player rows, which the projection itself never does."""
    ids = set(wd.d1_team_set(py))
    proj = list(PlayerSeasonProjection.objects.filter(from_season__year=py - 1).values_list("player_id", "team_id", "minutes_share_p2"))
    proj = [(p, t, m) for p, t, m in proj if t in ids and m is not None]
    cur = list(PlayerSeasonStats.objects.filter(season__year=py).values_list("player_id", "team_id", "mpg", "gp"))
    cur_pairs = {(p, t) for p, t, mpg, gp in cur if (gp or 0) > 0}
    tot = sum(m for _, _, m in proj)
    kept = sum(m for p, t, m in proj if (p, t) in cur_pairs)
    proj_pairs = {(p, t) for p, t, m in proj}
    cur_min = sum((mpg or 0) * (gp or 0) for p, t, mpg, gp in cur if t in ids)
    cur_known = sum((mpg or 0) * (gp or 0) for p, t, mpg, gp in cur if t in ids and (p, t) in proj_pairs)
    return {"season": py, "proj_minutes_kept": kept / tot, "actual_minutes_known": cur_known / cur_min, "players": len(proj)}


# ── item 3 ────────────────────────────────────────────────────────────────────────────────────────────────────

def load():
    S = bk.load_all(RUN1, TORVIK, log=lambda m: None)
    z = np.load(RUN1 / "games_tuned.npz")
    for y in bk.SEASONS:
        p = z[f"{y}_proj"] - z[f"{y}_hca"]
        S[y]["m0"]["proj"] = p
        S[y]["m0"]["home_only"] = np.zeros(len(p))
    return S


def fold_train(y: int, f_: str) -> list[int]:
    if f_ in ("proj", "proj_reg"):
        return [t for t in PROJ_YEARS if t != y and t != 2020]      # the 2020 projection is not used to fit constants
    return [t for t in COUNTED if t != y]


def fit_fold(S, y, f_, setfn):
    """H and sigma (and the regression factor c for *_reg) from the training seasons' first-game games."""
    base = f_[:-4] if f_.endswith("_reg") else f_
    res, X, hm, ys = [], [], [], []
    for t in fold_train(y, f_):
        s = S[t]
        k = s["covered"] & ~np.isnan(s["m0"]["proj"]) & setfn(s["gp_all"])
        if t == y or not k.any():
            continue
        res.append(s["act"][k]); X.append(s["m0"][base][k]); hm.append(s["home"][k].astype(float))
    act, m0, home = np.concatenate(res), np.concatenate(X), np.concatenate(hm)
    if f_.endswith("_reg"):
        A = np.column_stack([m0, home])
        (c, H), *_ = np.linalg.lstsq(A, act, rcond=None)
        r = act - A @ np.array([c, H])
    else:
        c = 1.0
        r0 = act - m0
        H = float(r0[home > 0].sum() / home.sum())
        r = r0 - H * home
    return {"c": float(c), "H": float(H), "sigma": float(np.std(r, ddof=1)), "n": int(len(act))}


FORE = ("proj", "last", "last_reg", "proj_reg", "torvik", "model", "home_only")
LABEL = {"proj": "projection only", "last": "last season, raw", "last_reg": "last season, regressed (LOSO factor)",
         "proj_reg": "projection, rescaled (LOSO factor; extra)", "torvik": "Torvik preseason",
         "model": "our solver at the game (run1; extra)", "home_only": "home advantage only (no ratings; extra)"}


def evaluate(S, setfn):
    """season -> forecaster -> (margin, p, act) on the first-game games all of proj / last / torvik cover."""
    out, consts = {}, {}
    for y in PROJ_YEARS:
        s = S[y]
        k = s["covered"] & ~np.isnan(s["m0"]["proj"]) & setfn(s["gp_all"])
        out[y], consts[y] = {"_n": int(k.sum())}, {}
        act = s["act"][k]
        for f_ in FORE:
            base = f_[:-4] if f_.endswith("_reg") else f_
            fit = fit_fold(S, y, f_, setfn)
            consts[y][f_] = fit
            margin = fit["c"] * s["m0"][base][k] + fit["H"] * s["home"][k]
            out[y][f_] = (margin, norm.cdf(margin / fit["sigma"]), act)
    return out, consts


def pool_table(recs, years):
    rows = []
    act = np.concatenate([recs[y]["proj"][2] for y in years])
    for f_ in FORE:
        m = np.concatenate([recs[y][f_][0] for y in years])
        p = np.concatenate([recs[y][f_][1] for y in years])
        s = summarise(m, p, act)
        rows.append((f_, s))
    return rows, int(len(act))


def deltas(recs, years, a, b):
    out = {}
    for key in ("abs", "brier"):
        per = [(y, losses(*recs[y][a])[key] - losses(*recs[y][b])[key]) for y in years]
        p = paired(per)
        out[key] = p
    return out


def team_corr(S):
    """Per season: Pearson / Spearman of each preseason rating with the final AdjEM (our stored final, and
    Torvik's last file), over the D-I teams that every one of the ratings covers."""
    rows = []
    for y in PROJ_YEARS:
        ids = S[y]["ids"]
        index = {t: i for i, t in enumerate(ids)}
        n = len(ids)
        proj, _ = wd.load_frozen_projection(y, ids)
        P = np.full(n, np.nan)
        for i, (o, d) in proj.items():
            P[i] = o - d
        L = np.full(n, np.nan)
        for t, (o, d, tp) in wd.stored_final_ratings(y - 1).items():
            if t in index:
                L[index[t]] = o - d
        F = np.full(n, np.nan)
        for t, (o, d, tp) in wd.stored_final_ratings(y).items():
            if t in index:
                F[index[t]] = o - d
        ts = tv.load_season(TORVIK, y, ids)
        d0 = int(S[y]["ev"].date.min())
        k0 = tv.file_for_day(ts, d0)
        T = (ts.values["adjoe"][k0] - ts.values["adjde"][k0]) if k0 is not None else np.full(n, np.nan)
        TF = ts.values["adjoe"][-1] - ts.values["adjde"][-1]
        ok = ~(np.isnan(P) | np.isnan(L) | np.isnan(F) | np.isnan(T) | np.isnan(TF))
        row = {"season": y, "teams": int(ok.sum()), "d1": n, "torvik_file_days_before_first_game": (d0 - int(ts.dates[k0])) if k0 is not None else None}
        for name, v in (("proj", P), ("last", L), ("torvik", T)):
            row[name] = {"r_ours": float(pearsonr(v[ok], F[ok])[0]), "rho_ours": float(spearmanr(v[ok], F[ok])[0]),
                         "r_torvik": float(pearsonr(v[ok], TF[ok])[0]),
                         "sd": float(np.std(v[ok], ddof=1)), "mean": float(np.mean(v[ok]))}
        row["final_sd"] = float(np.std(F[ok], ddof=1))
        row["r_proj_last"] = float(pearsonr(P[ok], L[ok])[0])
        row["r_proj_torvik"] = float(pearsonr(P[ok], T[ok])[0])
        row["r_last_torvik"] = float(pearsonr(L[ok], T[ok])[0])
        # same set for every season: ratings known to all four; the team count differs by season
        rows.append(row)
    return rows


def main(work: Path):
    work.mkdir(parents=True, exist_ok=True)
    log = lambda m: print(m, flush=True)   # noqa: E731
    res = {}
    log("item 1 tables")
    res["team_rows"] = stored_rows()
    res["player_rows"] = player_rows()
    res["pss"] = pss_quality()
    res["turnover"] = [turnover(py) for py in (2020, 2022, 2023, 2024, 2025, 2026)]
    log("item 3: load")
    S = load()
    res["eval"] = {}
    for setname, setfn in SETS.items():
        log(f"  set: {setname}")
        recs, consts = evaluate(S, setfn)
        block = {"n_by_season": {y: recs[y]["_n"] for y in PROJ_YEARS}, "consts": {y: consts[y] for y in PROJ_YEARS}, "pools": {}}
        for pname, years in POOLS.items():
            rows, n = pool_table(recs, years)
            comp = {}
            for a, b in (("proj", "last"), ("proj", "last_reg"), ("proj", "torvik"), ("last_reg", "last"), ("last_reg", "torvik"), ("last", "torvik")):
                d = deltas(recs, years, a, b)
                comp[f"{a}|{b}"] = {k: {kk: vv for kk, vv in v.items() if kk != "seasons"} for k, v in d.items()}
            per = {y: {f_: summarise(*recs[y][f_]) for f_ in ("proj", "last", "last_reg", "torvik")} for y in years}
            block["pools"][pname] = {"n": n, "summary": {f_: s for f_, s in rows}, "comp": comp, "per_season": per}
        res["eval"][setname] = block
    log("team correlations")
    res["corr"] = team_corr(S)
    (work / "p1_0b.json").write_text(json.dumps(res, indent=1, default=str))
    print("wrote", work / "p1_0b.json")


if __name__ == "__main__":
    main(Path(sys.argv[1]).expanduser())
