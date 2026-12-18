"""ERA-1: how team strength carries over between seasons, by era. Descriptive; read-only DB; CFBD cache only (no network).

Run from backend/ with OMP_NUM_THREADS=1:
    python ../docs/model_status/evidence/C1/era1/era1_run.py OUT_DIR

Runs the CR-2a harness unchanged up to its grid section (data, baseline chain from 2005, the batched affine solver), then:
 1. working-model ratings: the chain with prior = MC + R (CR-2a MC full-sample constants, CR-2b-3 gamma 1.5 on the 4-class recruiting
    z), the model's OWN final ratings fed forward from 2014 (baseline finals before 2014, as the harness's lags);
 2. check ratings: season-only fits (no carry-over prior: kappa 0, lam 0.5 shrink to 0), the same solver family, to separate real
    carry-over from the prior's mechanical contribution to the working model's finals;
 3. regressions Q1-Q4 by era (OLS, team-clustered SEs), features from evidence/C1/cr2b/roster_features.csv + a transfer-QB flag
    from the player box scores / rosters;
 4. Q5: walk-forward 2023-2026 with the MC + R prior constants fit on 2021+ seasons only vs all earlier counted seasons.
No constants or models are changed.
"""
import csv
import json
import sys
import time
from pathlib import Path

import numpy as np
import statsmodels.api as sm

HERE = Path(__file__).resolve().parent
EVC1 = HERE.parent
_src = (EVC1 / "cr2a" / "cr2a_run.py").read_text()
exec(compile(_src[:_src.index("# ── grids")], str(EVC1 / "cr2a" / "cr2a_run.py"), "exec"))   # noqa: S102  (CR-2a harness, as committed)
from django.db import connection  # noqa: E402

from cfb.l1 import final_ratings, solve_season  # noqa: E402

OUT_DIR = OUT
CR2A = json.loads((EVC1 / "cr2a" / "cr2a_report.json").read_text())
CR3 = json.loads((EVC1 / "cr2b3" / "cr2b3_report.json").read_text())
ZA = np.load(EVC1 / "cr2a" / "cr2a_preds.npz")
Z3 = np.load(EVC1 / "cr2b3" / "cr2b3_preds.npz")
MCF = CR2A["selection"]["MC"]["picks"]["full"]
GAM = CR3["fit"]["rec"]["full"]["gamma"]
log("working model: MC", {k: MCF[k] for k in ("w", "kappa", "k", "c")}, "gamma", GAM)
ERAS = {"A": (2015, 2020), "B": (2021, 2023), "C": (2024, 2026)}
ERA_NAME = {"A": "2015-2020 (pre-portal)", "B": "2021-2023 (portal + NIL)", "C": "2024-2026"}


def q(sql, params=None):
    with connection.cursor() as cur:
        cur.execute(sql, params or [])
        return cur.fetchall()


# ── recruiting z (as CR-2b-3) ────────────────────────────────────────────────────────────────
ESPN_OF = dict(q("select id, espn_id from cfb_cfbteam"))
PK_OF = {e: p for p, e in ESPN_OF.items()}
rec = {}
for team, yr, rt in q("select team_id, year, rating from cfb_cfbrecruit where team_id is not null and rating is not null"):
    rec.setdefault(team, {}).setdefault(yr, []).append(rt)


def zscore(x):
    x = np.asarray(x, float)
    ok = ~np.isnan(x)
    z = np.zeros(len(x))
    if ok.sum() > 1 and x[ok].std() > 0:
        z[ok] = (x[ok] - x[ok].mean()) / x[ok].std()
    return z


ZREC = {}
for y in ALLY:
    tms = [PK_OF[e] for e in PREP[y].tfbs]
    ZREC[y] = zscore([np.mean([r for yy in range(y - 3, y + 1) for r in rec.get(t, {}).get(yy, [])])
                      if any(rec.get(t, {}).get(yy) for yy in range(y - 3, y + 1)) else np.nan for t in tms])

# ── 1. working-model chain (own finals fed forward) ──────────────────────────────────────────


def mc_mu(y, own):
    pp = PREP[y]
    lags = np.full((len(pp.fbs), 4), np.nan)
    for j in range(4):
        src = own.get(y - 1 - j, R.get(y - 1 - j, {}))
        lags[:, j] = [src.get(t, np.nan) for t in pp.tfbs]
    w = np.array(MCF["w"])
    pres = ~np.isnan(lags)
    den = pres.astype(float) @ w
    mix = np.where(den > 0, (np.nan_to_num(lags) @ w) / np.where(den > 0, den, 1), 0.0)
    return MCF["kappa"] * mix * np.where(pp.newhc, MCF["c"], 1.0)


OWN = {}
for y in range(2014, 2027):
    pp = PREP[y]
    mu = mc_mu(y, OWN) + GAM * ZREC[y]
    pr, beta = pp.solve(pp.penalties(MCF["k"], 0.0), mu[:, None], final=True)
    OWN[y] = dict(zip(pp.s.team_ids, pp.finals(beta)[:, 0].tolist()))
# season-only check ratings
SONLY = {}
for y in range(2014, 2027):
    s = SBY[y]
    sol = solve_season(s, {"cap": 100.0, "lam": 0.5, "kappa": 0.0, "lam_fcs": 2.0}, {})
    SONLY[y] = final_ratings(s, sol)[0]
fbs_set = {y: set(PREP[y].tfbs) for y in range(2014, 2027)}
ngames = {y: len(SBY[y].home) for y in range(2014, 2027)}
log("chains done; 2026 games", ngames[2026])
sd = {str(y): {"working": float(np.std([OWN[y][t] for t in fbs_set[y]])), "season_only": float(np.std([SONLY[y][t] for t in fbs_set[y]]))} for y in range(2014, 2027)}
corr_ws = {str(y): float(np.corrcoef([OWN[y][t] for t in sorted(fbs_set[y])], [SONLY[y][t] for t in sorted(fbs_set[y])])[0, 1]) for y in range(2014, 2027)}

# ── features ─────────────────────────────────────────────────────────────────────────────────
FEAT = {}
with open(EVC1 / "cr2b" / "roster_features.csv") as fh:
    for r in csv.DictReader(fh):
        FEAT[(int(r["season"]), int(r["team_espn_id"]))] = {k: (v if k in ("school", "conference", "prev_level") else (float(v) if v not in ("", None) else np.nan)) for k, v in r.items()}
OFF = ["pass_yds", "rush_yds", "rec_yds"]
DEF = ["tackles", "tfl_sacks", "pbu_int"]


def mean_of(r, pre, post, cats):
    v = [r.get(f"{pre}{c}{post}") for c in cats]
    return float(np.mean(v)) if all(isinstance(x, float) and not np.isnan(x) for x in v) else np.nan


# transfer QB with starting experience: S roster member who led (pass attempts, >= 50) another team's S-1 passers
att = {}
for season_, team, pid, stats in q("""select g.season, p.team_id, pl.espn_id, p.stats from cfb_cfbplayergamestats p
                                       join cfb_cfbgame g on g.id = p.game_id join cfb_cfbplayer pl on pl.id = p.player_id
                                       where g.season between 2014 and 2026 and p.stats::jsonb ? 'passing'"""):
    st = stats if isinstance(stats, dict) else json.loads(stats)
    ca = str((st.get("passing") or {}).get("C/ATT") or "")
    a = float(ca.split("/")[1]) if "/" in ca and ca.split("/")[1].strip().isdigit() else 0.0
    yds = float((st.get("passing") or {}).get("YDS") or 0)
    d = att.setdefault((season_, team), {}).setdefault(pid, [0.0, 0.0])
    d[0] += a
    d[1] += yds
LEADER = {}
for (season_, team), pl in att.items():
    pid, (a, _) = max(pl.items(), key=lambda kv: (kv[1][0], kv[1][1]))
    if a >= 50:
        LEADER[(season_, team)] = (pid, a)
ROSTER = {}
for season_, team, pid in q("select r.season, r.team_id, pl.espn_id from cfb_cfbrosterentry r join cfb_cfbplayer pl on pl.id = r.player_id where r.season >= 2021"):
    ROSTER.setdefault((season_, team), set()).add(pid)
LEAD_BY_PLAYER = {}
for (season_, team), (pid, a) in LEADER.items():
    LEAD_BY_PLAYER.setdefault((season_, pid), []).append((team, a))
TQB = {}
for S in range(2021, 2027):
    for e in fbs_set[S]:
        T = PK_OF[e]
        hit = [(pid, LEAD_BY_PLAYER[(S - 1, pid)][0]) for pid in ROSTER.get((S, T), set()) if (S - 1, pid) in LEAD_BY_PLAYER and all(t != T for t, _ in LEAD_BY_PLAYER[(S - 1, pid)])]
        TQB[(S, e)] = len(hit) > 0

rows = []
for S in range(2015, 2027):
    for e in sorted(fbs_set[S]):
        f = FEAT.get((S, e))
        if f is None or f["prev_level"] != "fbs" or e not in OWN[S - 1] or e not in fbs_set[S - 1]:
            continue
        i = PREP[S].tfbs.index(e)
        era = next(k for k, (a, b) in ERAS.items() if a <= S <= b)
        rows.append({"season": S, "era": era, "team": e, "school": f["school"],
                     "r": OWN[S][e], "rp": OWN[S - 1][e], "s": SONLY[S][e], "sp": SONLY[S - 1][e],
                     "ret_off": mean_of(f, "ret_", "", OFF), "ret_def": mean_of(f, "ret_", "", DEF),
                     "ret_all": mean_of(f, "ret_", "", OFF + DEF), "ret_qb": f["ret_qb"], "qb_share": f["qb_prev_att_share"],
                     "tin_off": mean_of(f, "tin_", "_share", OFF), "tin_def": mean_of(f, "tin_", "_share", DEF), "tin_all": mean_of(f, "tin_", "_share", OFF + DEF),
                     "tout_off": mean_of(f, "tout_", "_share", OFF), "tout_def": mean_of(f, "tout_", "_share", DEF), "tout_all": mean_of(f, "tout_", "_share", OFF + DEF),
                     "tin_n": f["tin_n"], "tout_n": f["tout_n"], "zrec": float(ZREC[S][i]), "multi": f.get("ret_multi_yds_share", 0.0) or 0.0,
                     "tqb": (1.0 if TQB[(S, e)] else 0.0) if S >= 2021 else np.nan})
for r in rows:
    r["d"] = r["r"] - r["rp"]
    r["ds"] = r["s"] - r["sp"]
log("unit rows", len(rows), {e: sum(r["era"] == e for r in rows) for e in ERAS})
flag21 = {r["team"] for r in rows if r["season"] == 2021 and r["multi"] >= 0.05}


def cols(rs, keys):
    return {k: np.array([r[k] for r in rs], float) for k in keys}


def ols(rs, y, xs, extra_mask=None):
    """OLS of y on xs (+ const), team-clustered SEs. Returns dict or None."""
    d = cols(rs, [y] + xs + ["team"])
    ok = ~np.isnan(d[y])
    for x in xs:
        ok &= ~np.isnan(d[x])
    if extra_mask is not None:
        ok &= extra_mask
    n = int(ok.sum())
    if n < 20:
        return {"n": n, "note": "n < 20"}
    X = sm.add_constant(np.column_stack([d[x][ok] for x in xs]))
    m = sm.OLS(d[y][ok], X).fit(cov_type="cluster", cov_kwds={"groups": d["team"][ok].astype(int)})
    return {"n": n, "teams": int(len(set(d["team"][ok]))), "names": ["const"] + xs, "b": m.params.tolist(), "se": m.bse.tolist(), "r2": float(m.rsquared), "resid_sd": float(np.sqrt(m.scale)),
            "sd_x": [float(np.std(d[x][ok])) for x in xs], "mean_x": [float(np.mean(d[x][ok])) for x in xs]}


def sel(era=None, seasons=None, drop21=False, drop_flag21=False):
    out = []
    for r in rows:
        if era and r["era"] != era:
            continue
        if seasons and r["season"] not in seasons:
            continue
        if drop21 and r["season"] == 2021:
            continue
        if drop_flag21 and r["season"] == 2021 and r["team"] in flag21:
            continue
        out.append(r)
    return out


RES = {"working_model": {"mc": {k: MCF[k] for k in ("w", "kappa", "k", "c")}, "gamma": GAM}, "sd": sd, "corr_working_vs_season_only": corr_ws,
       "n": {e: sum(r["era"] == e for r in rows) for e in ERAS}, "flag21": len(flag21), "games": ngames,
       "n_by_season": {str(s): sum(r["season"] == s for r in rows) for s in range(2015, 2027)}}
# ── Q1 carry-over ────────────────────────────────────────────────────────────────────────────
Q1 = {}
for tag, (yv, xv) in {"working": ("r", "rp"), "season_only": ("s", "sp")}.items():
    Q1[tag] = {"era": {e: ols(sel(era=e), yv, [xv]) for e in ERAS},
               "A_ex2020": ols(sel(era="A", seasons=set(range(2015, 2020))), yv, [xv]), "B_ex2021": ols(sel(era="B", drop21=True), yv, [xv]),
               "season": {str(s): ols(sel(seasons={s}), yv, [xv]) for s in range(2015, 2027)}}
    # era differences: pooled regression with era interactions (team clusters)
    for pair, (e1, e2) in {"B-A": ("B", "A"), "C-A": ("C", "A"), "C-B": ("C", "B")}.items():
        rs = [dict(r, ind=1.0 if r["era"] == e1 else 0.0, inter=(r[xv] if r["era"] == e1 else 0.0)) for r in sel() if r["era"] in (e1, e2)]
        m = ols(rs, yv, [xv, "ind", "inter"])
        Q1.setdefault("diff", {}).setdefault(tag, {})[pair] = {"slope_diff": m["b"][3], "se": m["se"][3], "n": m["n"]}
RES["Q1"] = Q1
# ── Q2 retention ─────────────────────────────────────────────────────────────────────────────
Q2 = {}
for tag, (yv, xv) in {"working": ("d", "rp"), "season_only": ("ds", "sp")}.items():
    Q2[tag] = {}
    for e in ERAS:
        rs = sel(era=e, drop_flag21=True)
        Q2[tag][e] = {"base": ols(rs, yv, [xv]),
                      "ret_off": ols(rs, yv, [xv, "ret_off"]), "ret_def": ols(rs, yv, [xv, "ret_def"]), "ret_all": ols(rs, yv, [xv, "ret_all"]),
                      "off_def": ols(rs, yv, [xv, "ret_off", "ret_def"]),
                      "qb": ols(rs, yv, [xv, "ret_qb"]), "qb_ret_all": ols(rs, yv, [xv, "ret_qb", "ret_all"]),
                      "tqb": ols(rs, yv, [xv, "ret_qb", "tqb"]) if e != "A" else None,
                      "ret_all_ex2021": ols(sel(era=e, drop21=True), yv, [xv, "ret_all"]) if e == "B" else None,
                      "ret_off_ex2021": ols(sel(era=e, drop21=True), yv, [xv, "ret_off"]) if e == "B" else None}
    # era A split where defense exists
    Q2[tag]["A_1720"] = {"ret_all": ols(sel(era="A", seasons=set(range(2017, 2021))), yv, [xv, "ret_all"]), "ret_def": ols(sel(era="A", seasons=set(range(2017, 2021))), yv, [xv, "ret_def"]),
                         "ret_off": ols(sel(era="A", seasons=set(range(2017, 2021))), yv, [xv, "ret_off"])}
# QB cells (2021+)
cells = {}
for e in ("B", "C"):
    rs = [r for r in sel(era=e, drop_flag21=True) if not np.isnan(r["ret_qb"])]
    base = ols(rs, "d", ["rp"])
    out = {}
    for rq in (1.0, 0.0):
        for tq in (0.0, 1.0):
            c = [r for r in rs if r["ret_qb"] == rq and r["tqb"] == tq]
            if c:
                resid = [r["d"] - (base["b"][0] + base["b"][1] * r["rp"]) for r in c]
                out[f"ret{int(rq)}_tqb{int(tq)}"] = {"n": len(c), "mean_d": float(np.mean([r["d"] for r in c])), "mean_resid": float(np.mean(resid)),
                                                      "se_resid": float(np.std(resid, ddof=1) / np.sqrt(len(c))) if len(c) > 1 else None, "mean_rp": float(np.mean([r["rp"] for r in c]))}
    cells[e] = out
Q2["qb_cells"] = cells
RES["Q2"] = Q2
# ── Q3 portal ────────────────────────────────────────────────────────────────────────────────
Q3 = {}
for tag, (yv, xv) in {"working": ("d", "rp"), "season_only": ("ds", "sp")}.items():
    Q3[tag] = {}
    for e in ("B", "C"):
        rs = sel(era=e, drop_flag21=True)
        Q3[tag][e] = {"tin_all": ols(rs, yv, [xv, "tin_all"]), "tout_all": ols(rs, yv, [xv, "tout_all"]), "both": ols(rs, yv, [xv, "tin_all", "tout_all"]),
                      "both_ret": ols(rs, yv, [xv, "tin_all", "tout_all", "ret_all"]), "both_off_def": ols(rs, yv, [xv, "tin_off", "tin_def", "tout_off", "tout_def"]),
                      "both_ex2021": ols(sel(era=e, drop21=True), yv, [xv, "tin_all", "tout_all"]) if e == "B" else None}
    Q3[tag]["BC"] = {"both": ols(sel(drop_flag21=True, seasons=set(range(2021, 2027))), yv, [xv, "tin_all", "tout_all"])}
Q3["means"] = {e: {k: float(np.nanmean([r[k] for r in sel(era=e, drop_flag21=True)])) for k in ("tin_all", "tout_all", "ret_all", "tin_n", "tout_n")} for e in ("B", "C")}
RES["Q3"] = Q3
RES["vol"] = {e: {"sd_d": float(np.std([r["d"] for r in sel(era=e)])), "sd_ds": float(np.std([r["ds"] for r in sel(era=e)])), "mean_abs_d": float(np.mean(np.abs([r["d"] for r in sel(era=e)]))),
                  "mean_abs_ds": float(np.mean(np.abs([r["ds"] for r in sel(era=e)])))} for e in ERAS}
# ── Q4 recruiting ────────────────────────────────────────────────────────────────────────────
Q4 = {}
for tag, (yv, xv) in {"working": ("d", "rp"), "season_only": ("ds", "sp")}.items():
    Q4[tag] = {}
    for e in ERAS:
        rs = sel(era=e, drop_flag21=True)
        Q4[tag][e] = {"zrec": ols(rs, yv, [xv, "zrec"]), "zrec_ret": ols(rs, yv, [xv, "zrec", "ret_all"]) if e != "A" else ols(sel(era="A", seasons=set(range(2017, 2021))), yv, [xv, "zrec", "ret_all"]),
                      "zrec_ex2021": ols(sel(era="B", drop21=True), yv, [xv, "zrec"]) if e == "B" else None}
    Q4[tag]["season"] = {str(s): ols(sel(seasons={s}, drop_flag21=True), yv, [xv, "zrec"]) for s in range(2015, 2027)}
RES["Q4"] = Q4
RES["means"] = {e: {k: float(np.nanmean([r[k] for r in sel(era=e, drop_flag21=True)])) for k in ("ret_off", "ret_def", "ret_all", "ret_qb", "tqb", "zrec", "d", "ds", "rp")} for e in ERAS}
RES["means_season"] = {str(s): {k: float(np.nanmean([r[k] for r in sel(seasons={s}, drop_flag21=True)])) for k in ("ret_off", "ret_def", "ret_all", "ret_qb", "tqb", "d", "ds")} for s in range(2015, 2027)}


def diff_test(e1, e2, yv, xv, feat, seasons1=None, seasons2=None, drop21=True):
    """coefficient on `feat` in era e1 minus era e2 (team-clustered), same controls (xv), interaction regression."""
    r1 = [dict(r, ind=1.0, ix=r[xv], ifeat=r[feat]) for r in sel(era=e1, seasons=seasons1, drop_flag21=drop21)]
    r2 = [dict(r, ind=0.0, ix=0.0, ifeat=0.0) for r in sel(era=e2, seasons=seasons2, drop_flag21=drop21)]
    m = ols(r1 + r2, yv, [xv, feat, "ind", "ix", "ifeat"])
    return {"diff": m["b"][5], "se": m["se"][5], "n": m["n"], "b_e2": m["b"][2], "b_e1": m["b"][2] + m["b"][5]}


A1720 = set(range(2017, 2021))
A1719 = {2017, 2018, 2019}
DT = {}
for tag, (yv, xv) in {"working": ("d", "rp"), "season_only": ("ds", "sp")}.items():
    DT[tag] = {
        "ret_all": {"B-A": diff_test("B", "A", yv, xv, "ret_all", seasons2=A1720), "C-A": diff_test("C", "A", yv, xv, "ret_all", seasons2=A1720), "C-B": diff_test("C", "B", yv, xv, "ret_all")},
        "ret_off": {"B-A": diff_test("B", "A", yv, xv, "ret_off"), "C-A": diff_test("C", "A", yv, xv, "ret_off"), "C-B": diff_test("C", "B", yv, xv, "ret_off")},
        "ret_def": {"B-A": diff_test("B", "A", yv, xv, "ret_def", seasons2=A1720), "C-A": diff_test("C", "A", yv, xv, "ret_def", seasons2=A1720), "C-B": diff_test("C", "B", yv, xv, "ret_def")},
        "zrec": {"B-A": diff_test("B", "A", yv, xv, "zrec"), "C-A": diff_test("C", "A", yv, xv, "zrec"), "C-B": diff_test("C", "B", yv, xv, "zrec")},
        "ret_all_ex2020_ex2021": {"B-A": diff_test("B", "A", yv, xv, "ret_all", seasons1={2022, 2023}, seasons2=A1719), "C-A": diff_test("C", "A", yv, xv, "ret_all", seasons2=A1719)}}
    DT[tag]["A_ex2020"] = {"ret_all": ols(sel(era="A", seasons=A1719), yv, [xv, "ret_all"]), "ret_off": ols(sel(era="A", seasons=set(range(2015, 2020))), yv, [xv, "ret_off"]),
                           "zrec": ols(sel(era="A", seasons=set(range(2015, 2020))), yv, [xv, "zrec"])}
    DT[tag]["B_ex2021"] = {"zrec": ols(sel(era="B", drop21=True), yv, [xv, "zrec"]), "ret_all": ols(sel(era="B", drop21=True), yv, [xv, "ret_all"])}
    DT[tag]["BC_tin_tout"] = {"B-C": {k: None for k in ()}}
    # portal terms: era C minus era B
    for feat in ("tin_all", "tout_all"):
        DT[tag]["BC_tin_tout"][feat] = diff_test("C", "B", yv, xv, feat)
RES["era_diff"] = DT
log("Q1-Q4 done")

# ── Q5: walk-forward 2023-2026, constants on 2021+ vs all earlier counted seasons ────────────
KG = [2, 3, 4, 6, 8]
KAPG = [0.5, 0.6, 0.7, 0.85, 1.0, 1.15]
CCG = [0.5, 0.7, 0.9, 1.0]
GAMG = [0.0, 0.5, 1.0, 1.5, 2.0, 3.0, 4.0, 5.0, 6.0]
W5 = np.array([w for w in itertools.product(range(6), repeat=4) if sum(w) == 5], float) / 5          # step 0.2 simplex (56)
NWQ = len(W5)


def mixq(pp):
    pres = ~np.isnan(pp.lags)
    num = np.nan_to_num(pp.lags) @ W5.T
    den = pres.astype(float) @ W5.T
    mix = np.where(den > 0, num / np.where(den > 0, den, 1), 0.0)
    sc = np.where(pp.newhc[:, None], np.array(CCG)[None, :], 1.0)
    return (mix[:, :, None] * sc[:, None, :]).reshape(len(pp.fbs), NWQ * len(CCG))


# lags for Q5 come from the baseline chain finals (as CR-2a / CR-2b-3)
SUMQ = np.zeros((len(KG), len(ALLY), NWQ * len(CCG), len(KAPG), len(GAMG)), np.float32)
NFBQ = {}
for iy, y in enumerate(ALLY):
    pp = PREP[y]
    M = mixq(pp)
    fbm = fb[SL[y]]
    NFBQ[y] = int(fbm.sum())
    for ik, k in enumerate(KG):
        P0z, S = pp.affine(pp.penalties(k, 0.0))
        r0 = (margin[SL[y]][fbm] - P0z[fbm]).astype(np.float32)
        Q = (S[fbm] @ M).astype(np.float32)
        qz = (S[fbm] @ ZREC[y]).astype(np.float32)
        for ia, ka in enumerate(KAPG):
            for ig, gm in enumerate(GAMG):
                SUMQ[ik, iy, :, ia, ig] = np.abs(r0[:, None] - np.float32(ka) * Q - np.float32(gm) * qz[:, None]).sum(axis=0)
log("Q5 grid done")
IYQ = {y: i for i, y in enumerate(ALLY)}


def pick5(train):
    rows_ = [IYQ[t] for t in train]
    sub = SUMQ[:, rows_].astype(np.float64).sum(axis=1) / sum(NFBQ[t] for t in train)
    a = np.unravel_index(int(np.argmin(sub)), sub.shape)
    ik, ic, ia, ig = a
    iw, icc = divmod(ic, len(CCG))
    return {"k": KG[ik], "w": W5[iw].tolist(), "c": CCG[icc], "kappa": KAPG[ia], "gamma": GAMG[ig], "obj": float(sub[a]), "train": train,
            "ia": int(ia), "iw": int(iw), "icc": int(icc), "ik": int(ik), "ig": int(ig)}


def pred5(y, pk):
    pp = PREP[y]
    w = np.array(pk["w"])
    pres = ~np.isnan(pp.lags)
    den = pres.astype(float) @ w
    mix = np.where(den > 0, (np.nan_to_num(pp.lags) @ w) / np.where(den > 0, den, 1), 0.0)
    mu = pk["kappa"] * mix * np.where(pp.newhc, pk["c"], 1.0) + pk["gamma"] * ZREC[y]
    return pp.solve(pp.penalties(pk["k"], 0.0), mu[:, None])[:, 0]


TESTQ = [2023, 2024, 2025, 2026]
P5 = {"all": np.full(N, np.nan), "since21": np.full(N, np.nan)}
PK5 = {"all": {}, "since21": {}}
for y in TESTQ:
    tr_all = [t for t in COUNTED if t < y]
    tr_21 = [t for t in COUNTED if 2021 <= t < y]
    for nm, tr in (("all", tr_all), ("since21", tr_21)):
        pk = pick5(tr)
        PK5[nm][y] = pk
        P5[nm][SL[y]] = pred5(y, pk)
PRED5 = {"all": P5["all"], "since21": P5["since21"], "MC": ZA["pred_MC"].astype(float), "R_cr2b3": Z3["pred_R"].astype(float), "base": ZA["pred_base"].astype(float)}
# equivalence of the grid's evaluation with the solver: pick any config on the grid and compare
OUT5 = {"picks": {nm: {str(y): {k: v for k, v in pk.items() if k not in ("ia", "iw", "icc", "ik", "ig")} for y, pk in d.items()} for nm, d in PK5.items()}}
# verify grid objective equals solver MAE for the chosen config on its training set
ver = []
for y in (2024,):
    pk = PK5["all"][y]
    tr = pk["train"]
    mae_tr = np.sum([np.abs(margin[SL[t]][fb[SL[t]]] - pred5(t, pk)[fb[SL[t]]]).sum() for t in tr]) / sum(NFBQ[t] for t in tr)
    ver.append(float(abs(mae_tr - pk["obj"])))
OUT5["grid_vs_solver"] = max(ver)
assert max(ver) < 1e-3, ver


def mae_of(k, mask):
    return float(np.mean(np.abs(margin[mask] - PRED5[k][mask])))


def paired5(mask, a, b):
    d = np.abs(margin[mask] - PRED5[a][mask]) - np.abs(margin[mask] - PRED5[b][mask])
    n = int(mask.sum())
    return {"n": n, "d_mae": float(d.mean()), "se": float(d.std(ddof=1) / np.sqrt(n))}


def bias5(k, mask):
    return float(np.mean(PRED5[k][mask] - margin[mask]))


groups = {"2023": [2023], "2024": [2024], "2025": [2025], "2026 (partial)": [2026], "2023-2025": [2023, 2024, 2025], "2023-2026": TESTQ}
OUT5["mae"] = {}
for gname, ys in groups.items():
    mk = np.isin(season, ys) & fb
    wk02 = mk & (phase == "wk0-2")
    OUT5["mae"][gname] = {"n": int(mk.sum()), **{k: mae_of(k, mk) for k in PRED5}, "wk02_n": int(wk02.sum()), **{f"wk02_{k}": mae_of(k, wk02) for k in PRED5},
                          "bias_all": bias5("all", mk), "bias_since21": bias5("since21", mk), "bias_wk02_all": bias5("all", wk02), "bias_wk02_since21": bias5("since21", wk02),
                          "since21_vs_all": paired5(mk, "since21", "all"), "since21_vs_all_wk02": paired5(wk02, "since21", "all"),
                          "all_vs_MC": paired5(mk, "all", "MC"), "since21_vs_MC": paired5(mk, "since21", "MC"), "R_vs_MC": paired5(mk, "R_cr2b3", "MC")}
RES["Q5"] = OUT5
json.dump(RES, open(OUT_DIR / "era1_report.json", "w"), indent=1, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o))
with open(OUT_DIR / "era1_units.csv", "w", newline="") as fh:
    wr = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
    wr.writeheader()
    for r in rows:
        wr.writerow({k: ("" if isinstance(v, float) and np.isnan(v) else round(v, 5) if isinstance(v, float) else v) for k, v in r.items()})
log("done; requests", cfbd.requests_made)
