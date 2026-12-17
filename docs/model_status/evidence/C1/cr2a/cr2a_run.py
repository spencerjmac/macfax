"""CR-2a: preseason team prior for L1 (score-based part). Read-only DB; CFBD cache only (no network).

Run from backend/ with OMP_NUM_THREADS=1:
    python ../docs/model_status/evidence/C1/cr2a/cr2a_run.py OUT_DIR
Pre-registration: docs/model_status/prereg/C1_CR2a_prior.md.
Inputs (committed): evidence/C1/cr1/cr1_preds.npz (2014-2025 game order, phases, closing line), evidence/C1/cr3c2/cr3c2_preds.npz
(CR-3c-2 baseline predictions, replication check). Games 2005-2012 and 2014-2026 from the local DB, 2013 from the CFBD cache
(as CR-1..CR-3c-2), head coaches from CFBCoachSeason (DATA-1). No benchmark table is loaded.

Method note: with the HFA and the FCS level held (baseline), every as-of solve is affine in the FBS prior mean mu for a fixed
penalty L. So for each fade setting (k, f) and season, one batched solve gives pred = P0 + S @ mu_fbs for every eval game,
and the whole (weights, kappa, coach) grid is scored with one matrix product. Checked against l1.run_chain (1e-6).
"""
import itertools
import json
import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

BACKEND = Path(os.getcwd())
load_dotenv(BACKEND / ".env")
load_dotenv(BACKEND / ".env.local", override=True)
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
sys.path.insert(0, str(BACKEND))
import django  # noqa: E402

django.setup()
import numpy as np  # noqa: E402

from cfb.l1 import L1_V0, TINY, build_season, run_chain, win_prob  # noqa: E402
from cfb.management.commands.cfb_backtest_l1 import load_games  # noqa: E402
from cfb.models import CFBCoachSeason, CFBGame  # noqa: E402
from cfb.providers.cfbd import CFBDClient  # noqa: E402

OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
EV = Path(__file__).resolve().parents[1]
WARM = list(range(2005, 2014))
SEASONS = list(range(2014, 2026))
COUNTED = [y for y in SEASONS if y != 2020]
ALLY = SEASONS + [2026]
PH = ["wk0-2", "wk3-5", "wk6-9", "wk10+", "ccg", "bowl", "cfp"]
INF = float("inf")
T0 = time.time()


def log(*a):
    print(f"[{time.time() - T0:6.0f}s]", *a, flush=True)


# ── data ──────────────────────────────────────────────────────────────────────────────────────
cfbd = CFBDClient(max_calls=0, api_key="cache-only")
db_seasons = [y for y in WARM if y != 2013] + ALLY
games = load_games(cfbd, with_benchmarks=False, seasons=db_seasons)       # 2013 = cached CFBD seed (as CR-1..CR-3c-2)
ids13_db = set(CFBGame.objects.filter(season=2013, completed=True, home_points__isnull=False).values_list("espn_id", flat=True))
ids13_cache = {g["espn_id"] for g in games[2013]}
seasons = [build_season(y, games[y], (lambda g: True) if y in ALLY else None) for y in WARM + ALLY]
SBY = {s.year: s for s in seasons}
Z = np.load(EV / "cr1" / "cr1_preds.npz", allow_pickle=True)
Z2 = np.load(EV / "cr3c2" / "cr3c2_preds.npz", allow_pickle=True)
N0 = len(Z["margin"])
gid0 = np.concatenate([SBY[y].game_ids[SBY[y].eval_rows] for y in SEASONS])
assert (gid0 == Z["game"]).all()
s26 = SBY[2026]
g26 = [s26.games[r] for r in s26.eval_rows]
playoff26 = {int(r["id"]) for r in cfbd.games(2026) if r.get("playoff")}


def phase_of(g):
    return ("ccg" if g["is_conference_title"] else "cfp" if g["espn_id"] in playoff26 else "bowl" if g["season_type"] == "postseason" else
            "wk0-2" if g["week"] <= 2 else "wk3-5" if g["week"] <= 5 else "wk6-9" if g["week"] <= 9 else "wk10+")


season = np.concatenate([Z["season"], np.full(len(g26), 2026)])
margin = np.concatenate([Z["margin"].astype(float), [g["home_points"] - g["away_points"] for g in g26]])
fb = np.concatenate([Z["fbs_both"], [g["home_level"] == "fbs" and g["away_level"] == "fbs" for g in g26]])
phase = np.concatenate([Z["phase"].astype(str), [phase_of(g) for g in g26]])
week = np.concatenate([Z["week"], [g["week"] if g["season_type"] == "regular" else 99 for g in g26]])
line = {}
for row in cfbd.get("/lines", {"year": 2026, "seasonType": "both"}):
    sp = [float(ln["spread"]) for ln in row.get("lines") or [] if ln.get("spread") is not None]
    if sp:
        line[int(row["id"])] = float(np.median(sp))
spread = np.concatenate([Z["spread_med"].astype(float), [line.get(int(g["espn_id"]), np.nan) for g in g26]])
N = len(margin)
SL = {y: np.flatnonzero(season == y) for y in ALLY}
won = (margin > 0).astype(float)
cm = np.isin(season, COUNTED)
m26 = season == 2026
TRAIN = {y: [t for t in COUNTED if t != y] for y in ALLY}
log("loaded", N, "eval rows; 2026:", int(m26.sum()), "last", max(g["start_date"] for g in g26).date(),
    "| 2013 db", len(ids13_db), "cache", len(ids13_cache), "same ids", ids13_db == ids13_cache, "| requests", cfbd.requests_made)

# ── baseline chains ───────────────────────────────────────────────────────────────────────────
BASE_KW = dict(hfa_mode="last", hfa_k=INF, fcs_mode="last", fcs_k=INF, fcs_team=True)
chB = run_chain(seasons, L1_V0, **BASE_KW)                                         # start 2005
chB13 = run_chain([SBY[y] for y in [2013] + ALLY], L1_V0, **BASE_KW)              # start 2013 (CR-3c-2)
predB = np.concatenate([chB[y]["pred"] for y in ALLY])
predB13 = np.concatenate([chB13[y]["pred"] for y in ALLY])
rep = float(np.abs(predB13[:len(Z2["pred_bheld"])] - Z2["pred_bheld"]).max())
log(f"replication: 2013-start vs CR-3c-2 pred_bheld max {rep:.1e}")
assert rep < 1e-3
R = {y: chB[y]["ratings"] for y in WARM + ALLY}                                    # lags: baseline finals

# ── head coaches ──────────────────────────────────────────────────────────────────────────────
CO = {}
for r in CFBCoachSeason.objects.values("team_espn_id", "season", "coach_id", "games"):
    CO.setdefault((r["team_espn_id"], r["season"]), []).append((r["coach_id"], r["games"] or 0))


def new_coach(t, y):
    """True / False / None (unknown: no rows in y-1 or y)."""
    prev, cur = CO.get((t, y - 1)), CO.get((t, y))
    if not prev or not cur:
        return None
    primary = sorted(prev, key=lambda x: (-x[1], x[0]))[0][0]
    return primary not in {c for c, _ in cur}


# ── batched affine solver ─────────────────────────────────────────────────────────────────────
class Prep:
    """Per eval season: baseline priors (HFA, FCS level, FCS team deviations) and season-fixed arrays."""

    def __init__(self, s):
        self.s = s
        y = s.year
        self.fbs = np.flatnonzero(~s.is_fcs)
        self.fcs = np.flatnonzero(s.is_fcs)
        self.tfbs = [s.team_ids[i] for i in self.fbs]
        self.hp = chB[y]["hfa_prior"]
        self.lp = chB[y]["lvl_prior"]
        prev = SBY[y - 1]
        bf = chB[y - 1]["beta"][-1]
        dprev = {t: float(bf[2 + i]) for i, t in enumerate(prev.team_ids) if prev.is_fcs[i]}
        self.mu_fcs = np.array([L1_V0["kappa"] * dprev.get(s.team_ids[i], 0.0) for i in self.fcs])
        X = s._X
        yv = np.clip(s.margin, -L1_V0["cap"], L1_V0["cap"])
        self.b = np.stack([X[:k].T @ yv[:k] for k in s.cuts])
        self.games_before = np.stack([np.diagonal(G)[2:] for G in s.G])[:, self.fbs]     # (nc, nfbs)
        pos = {k: i for i, k in enumerate(s.cuts)}
        self.ci = np.array([pos[k] for k in s.eval_cut])
        self.h, self.a = s.home[s.eval_rows], s.away[s.eval_rows]
        self.nn = (~s.neutral[s.eval_rows]).astype(float)
        self.df = s.is_fcs[self.h].astype(float) - s.is_fcs[self.a].astype(float)
        self.lags = np.full((len(self.fbs), 4), np.nan)
        for j in range(4):
            Rj = R.get(y - 1 - j, {})
            self.lags[:, j] = [Rj.get(t, np.nan) for t in self.tfbs]
        nc = [new_coach(t, y) for t in self.tfbs]
        self.newhc = np.array([x is True for x in nc])
        self.unknown_hc = int(sum(x is None for x in nc))
        self.oracle = np.array([R[y].get(t, 0.0) for t in self.tfbs])

    def penalties(self, k, f):
        Lf = np.full(self.games_before.shape, float(k))
        if f > 0:
            Lf = np.maximum(Lf, f * self.games_before / (1 - f))
        return Lf

    def solve(self, Lfbs, MU, final=False):
        """Lfbs (nc, nfbs); MU (nfbs, K). Returns eval preds (n_eval, K) [and final-cut beta (p, K)]."""
        s = self.s
        p, K, nc = 2 + s.n_teams, MU.shape[1], len(s.cuts)
        L = np.full((nc, p), TINY)
        L[:, 2 + self.fbs] = Lfbs
        L[:, 2 + self.fcs] = L1_V0["lam_fcs"]
        mu = np.zeros((p, K))
        mu[2 + self.fbs] = MU
        mu[2 + self.fcs] = self.mu_fcs[:, None]
        A = s.G.copy()
        ii = np.arange(p)
        A[:, ii, ii] += L
        rhs = self.b[:, :, None] + L[:, :, None] * mu[None]
        free = np.linalg.solve(A, rhs)
        V1 = self.lp + free[:, 2 + self.fbs, :].mean(axis=1)                                # (nc, K)
        rJ = rhs[:, 2:, :] - s.G[:, 2:, 0][:, :, None] * self.hp - s.G[:, 2:, 1][:, :, None] * V1[:, None, :]
        rest = np.linalg.solve(A[:, 2:, 2:], rJ)                                            # (nc, p-2, K)
        ci = self.ci
        pred = (self.nn[:, None] * self.hp + self.df[:, None] * V1[ci]
                + rest[ci, self.h, :] - rest[ci, self.a, :])
        if not final:
            return pred
        beta = np.concatenate([np.full((1, K), self.hp), V1[-1:], rest[-1]], axis=0)
        return pred, beta

    def finals(self, beta):
        """centred effective ratings at the final cut, (n_teams, K)"""
        r = beta[2:] + beta[1][None, :] * self.s.is_fcs[:, None]
        return r - r[self.fbs].mean(axis=0, keepdims=True)

    def affine(self, Lfbs):
        nf = len(self.fbs)
        MU = np.concatenate([np.zeros((nf, 1)), np.eye(nf)], axis=1)
        P = self.solve(Lfbs, MU)
        return P[:, 0], P[:, 1:] - P[:, :1]


PREP = {y: Prep(SBY[y]) for y in ALLY}
# equivalence: batched solver at the baseline config reproduces run_chain
eq = 0.0
for y in ALLY:
    pp = PREP[y]
    mu = L1_V0["kappa"] * np.nan_to_num(pp.lags[:, 0])
    eq = max(eq, float(np.abs(pp.solve(pp.penalties(3.0, 0.0), mu[:, None])[:, 0] - chB[y]["pred"]).max()))
    P0, S = pp.affine(pp.penalties(3.0, 0.0))
    eq = max(eq, float(np.abs(P0 + S @ mu - chB[y]["pred"]).max()))
log(f"equivalence: batched/affine vs run_chain max {eq:.1e}")
assert eq < 1e-6

# ── grids ─────────────────────────────────────────────────────────────────────────────────────
KAP = [0.3, 0.4, 0.5, 0.6, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95, 1.0, 1.1, 1.2, 1.3]
KAP0 = [0.5, 0.6, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95, 1.0, 1.1]
KK = [0.5, 0.75, 1, 1.5, 2, 3, 4, 6, 8, 12, 16, 24, 32]
KK0 = [1, 1.5, 2, 3, 4, 6, 8, 12]
FF = [0, 0.05, 0.1, 0.15, 0.2, 0.3, 0.4, 0.5]
FF0 = [0, 0.05, 0.1, 0.15, 0.2, 0.3]
CC = [0, 0.2, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0]
WEX = {"kappa": ([0.3, 0.4], [1.2, 1.3]), "k": ([0.5, 0.75], [16, 24, 32]), "f": ([], [0.4, 0.5])}
W = np.array([w for w in itertools.product(range(11), repeat=4) if sum(w) == 10], float) / 10
NW, NC, NKA = len(W), len(CC), len(KAP)
W1 = int(np.flatnonzero((W == [1, 0, 0, 0]).all(axis=1))[0])


def mix_matrix(pp):
    """(nfbs, NW*NC): coach-scaled mixes, kappa applied later. Column = iw*NC + ic."""
    pres = ~np.isnan(pp.lags)
    num = np.nan_to_num(pp.lags) @ W.T
    den = pres.astype(float) @ W.T
    mix = np.where(den > 0, num / np.where(den > 0, den, 1), 0.0)
    sc = np.where(pp.newhc[:, None], np.array(CC)[None, :], 1.0)                            # (nfbs, NC)
    return (mix[:, :, None] * sc[:, None, :]).reshape(len(pp.fbs), NW * NC)


def config_mu(pp, iw, ic, ika):
    return KAP[ika] * mix_matrix(pp)[:, iw * NC + ic]


# sums of |error| over FBS-v-FBS eval games, per (k, f, season): array (NW, NC, NKA)
MIX = {y: mix_matrix(PREP[y]) for y in ALLY}
NFB = {y: int(fb[SL[y]].sum()) for y in ALLY}
SUM = np.zeros((len(KK), len(FF), len(SEASONS), NW, NC, NKA), np.float32)
kap = np.array(KAP)
for ik, k in enumerate(KK):
    for jf, f in enumerate(FF):
        for iy, y in enumerate(SEASONS):
            pp = PREP[y]
            P0, S = pp.affine(pp.penalties(k, f))
            fbm = fb[SL[y]]
            Q = (S[fbm] @ MIX[y]).astype(np.float32)                                          # (nfb, NW*NC)
            r0 = (margin[SL[y]][fbm] - P0[fbm]).astype(np.float32)
            for ia, ka in enumerate(KAP):
                SUM[ik, jf, iy, :, :, ia] = np.abs(r0[:, None] - np.float32(ka) * Q).sum(axis=0).reshape(NW, NC)
    log(f"grid k={k} done")
np.save(OUT / "cr2a_grid_sums.npy", SUM)


# ── nested selection ──────────────────────────────────────────────────────────────────────────
VARIANTS = {"M1": dict(w=[W1], f=[0], c=[CC.index(1.0)]), "M": dict(f=[0], c=[CC.index(1.0)]),
            "MF": dict(f="tune", c=[CC.index(1.0)]), "MC": dict(f=[0], c="tune"), "MFC": dict(f="tune", c="tune")}
IY = {y: i for i, y in enumerate(SEASONS)}


def pick(spec, grids, train):
    iw = spec.get("w", list(range(NW)))
    ik = [KK.index(v) for v in grids["k"]]
    jf = [FF.index(v) for v in grids["f"]] if spec["f"] == "tune" else spec["f"]
    ic = list(range(NC)) if spec["c"] == "tune" else spec["c"]
    ia = [KAP.index(v) for v in grids["kappa"]]
    rows = [IY[t] for t in train]
    sub = SUM[np.ix_(ik, jf, rows, iw, ic, ia)].astype(np.float64).sum(axis=2) / sum(NFB[t] for t in train)
    a = np.unravel_index(int(np.argmin(sub)), sub.shape)
    return {"k": KK[ik[a[0]]], "f": FF[jf[a[1]]], "w": W[iw[a[2]]].tolist(), "iw": int(iw[a[2]]), "c": CC[ic[a[3]]],
            "kappa": KAP[ia[a[4]]], "obj": float(sub[a])}


def select(spec):
    """Nested picks on the initial grids; each widenable outer edge is widened at most once (pre-set values)."""
    grids = {"k": list(KK0), "kappa": list(KAP0), "f": list(FF0)}
    done = set()
    while True:
        picks = {str(y): pick(spec, grids, TRAIN[y]) for y in ALLY}
        picks["full"] = pick(spec, grids, COUNTED)
        grew = False
        for cname in ("k", "kappa", "f"):
            if cname == "f" and spec["f"] != "tune":
                continue
            vals = [pk[cname] for pk in picks.values()]
            for side, ext, at in (("low", WEX[cname][0], min(vals) == min(grids[cname])),
                                  ("high", WEX[cname][1], max(vals) == max(grids[cname]))):
                if ext and at and (cname, side) not in done:
                    grids[cname] = sorted(set(grids[cname]) | set(ext))
                    done.add((cname, side))
                    grew = True
        if not grew:
            break
    widened = sorted(f"{c}-{s}" for c, s in done)
    edge = []
    for nm, pk in picks.items():
        for cname in ("k", "kappa"):
            if pk[cname] in (min(grids[cname]), max(grids[cname])):
                edge.append((nm, cname, pk[cname]))
        if spec["f"] == "tune" and pk["f"] in (0, max(grids["f"])):
            edge.append((nm, "f", pk["f"]))
        if spec["c"] == "tune" and pk["c"] in (0, 1.0):
            edge.append((nm, "c", pk["c"]))
    return {"picks": picks, "grids": grids, "widened": widened, "edge": edge, "interior": not edge}


SEL = {v: select(sp) for v, sp in VARIANTS.items()}
for v, sl in SEL.items():
    log(v, "full", {k: sl["picks"]["full"][k] for k in ("w", "kappa", "k", "f", "c", "obj")}, "widened", sl["widened"], "interior", sl["interior"])


# ── predictions (held-out, every game) ───────────────────────────────────────────────────────
def predict(y, pk):
    pp = PREP[y]
    mu = config_mu(pp, pk["iw"], CC.index(pk["c"]), KAP.index(pk["kappa"]))
    return pp.solve(pp.penalties(pk["k"], pk["f"]), mu[:, None])[:, 0]


PRED = {"line": -spread, "base": predB, "base13": predB13}
oracle = np.zeros(N)
for y in ALLY:
    pp = PREP[y]
    oracle[SL[y]] = pp.solve(pp.penalties(3.0, 0.0), pp.oracle[:, None])[:, 0]
PRED["oracle"] = oracle
for v, sl in SEL.items():
    p = np.zeros(N)
    for y in ALLY:
        p[SL[y]] = predict(y, sl["picks"][str(y)])
    PRED[v] = p
log("predictions done")

# sensitivity: own finals fed forward (full-sample constants), not in the rule
REC = {}
for v in ["M", "MF", "MC", "MFC"]:
    pk = SEL[v]["picks"]["full"]
    own = {}
    p = np.zeros(N)
    for y in ALLY:
        pp = PREP[y]
        lags = np.full((len(pp.fbs), 4), np.nan)
        for j in range(4):
            src = own.get(y - 1 - j, R.get(y - 1 - j, {}))
            lags[:, j] = [src.get(t, np.nan) for t in pp.tfbs]
        w = np.array(pk["w"])
        pres = ~np.isnan(lags)
        den = pres.astype(float) @ w
        mix = np.where(den > 0, (np.nan_to_num(lags) @ w) / np.where(den > 0, den, 1), 0.0)
        mu = pk["kappa"] * mix * np.where(pp.newhc, pk["c"], 1.0)
        pr, beta = pp.solve(pp.penalties(pk["k"], pk["f"]), mu[:, None], final=True)
        p[SL[y]] = pr[:, 0]
        own[y] = dict(zip(pp.s.team_ids, pp.finals(beta)[:, 0].tolist()))
    REC[v] = p
# the same constants with baseline lags (in-sample) for comparison
FIX = {}
for v in ["M", "MF", "MC", "MFC"]:
    p = np.zeros(N)
    for y in ALLY:
        p[SL[y]] = predict(y, SEL[v]["picks"]["full"])
    FIX[v] = p


# ── metrics ───────────────────────────────────────────────────────────────────────────────────
SIG = {}


def sigma(k):
    if k not in SIG:
        sg = np.zeros(N)
        for y in ALLY:
            tm = np.isin(season, TRAIN[y])
            sg[SL[y]] = np.where(fb[SL[y]], np.std(margin[tm & fb] - PRED[k][tm & fb]), np.std(margin[tm & ~fb] - PRED[k][tm & ~fb]))
        SIG[k] = sg
    return SIG[k]


def prob(k):
    return win_prob(PRED[k], sigma(k))


def met(mask, k):
    ok = mask & ~np.isnan(PRED[k])
    if ok.sum() == 0:
        return None
    e = margin[ok] - PRED[k][ok]
    out = {"n": int(ok.sum()), "mae": float(np.mean(np.abs(e))), "bias": float(np.mean(-e))}
    if k != "line":
        pr = np.clip(prob(k)[ok], 1e-6, 1 - 1e-6)
        out["brier"] = float(np.mean((pr - won[ok]) ** 2))
    return out


def paired(mask, a, b):
    ok = mask & ~np.isnan(PRED[a]) & ~np.isnan(PRED[b])
    n = int(ok.sum())
    if n < 3:
        return None
    d = np.abs(margin[ok] - PRED[a][ok]) - np.abs(margin[ok] - PRED[b][ok])
    out = {"n": n, "d_mae": float(d.mean()), "se": float(d.std(ddof=1) / np.sqrt(n))}
    if a != "line" and b != "line":
        db = (prob(a)[ok] - won[ok]) ** 2 - (prob(b)[ok] - won[ok]) ** 2
        out["d_brier"], out["se_brier"] = float(db.mean()), float(db.std(ddof=1) / np.sqrt(n))
    return out


def block(mask, a, b):
    ds = [float(np.mean(np.abs(margin[mask & (season == y)] - PRED[a][mask & (season == y)])
                        - np.abs(margin[mask & (season == y)] - PRED[b][mask & (season == y)]))) for y in COUNTED if (mask & (season == y)).sum()]
    return {"mean": float(np.mean(ds)), "se": float(np.std(ds, ddof=1) / np.sqrt(len(ds))), "better": int(sum(d < 0 for d in ds)), "seasons": len(ds)}


KS = ["base", "oracle", "M1", "M", "MF", "MC", "MFC", "line"]
CAND = ["M", "MF", "MC", "MFC"]
OUTR = {"requests": cfbd.requests_made, "replication_2013start_vs_cr3c2": rep, "equivalence": eq,
        "seed2013": {"db": len(ids13_db), "cache": len(ids13_cache), "same_ids": ids13_db == ids13_cache},
        "n2026": {"all": int(m26.sum()), "fb": int((m26 & fb).sum()), "last": str(max(g["start_date"] for g in g26).date())},
        "selection": {v: {"picks": sl["picks"], "grids": sl["grids"], "widened": sl["widened"], "edge": sl["edge"], "interior": sl["interior"]}
                      for v, sl in SEL.items()}}
OUTR["start_effect"] = {"fb": paired(cm & fb, "base", "base13"), "fcs": paired(cm & ~fb, "base", "base13"),
                        "season_fb": {str(y): paired((season == y) & fb, "base", "base13") for y in ALLY}}
for cls, mk in (("fb", fb), ("fcs", ~fb)):
    OUTR[f"pooled_{cls}"] = {k: met(cm & mk, k) for k in KS}
    OUTR[f"y2020_{cls}"] = {k: met((season == 2020) & mk, k) for k in KS}
    OUTR[f"phase_{cls}"] = {p: {k: met(cm & mk & (phase == p), k) for k in KS} for p in PH}
    OUTR[f"season_{cls}"] = {str(y): {k: met((season == y) & mk, k) for k in KS} for y in ALLY}
    OUTR[f"paired_{cls}"] = {v: {"pooled": paired(cm & mk, v, "base"), "block": block(cm & mk, v, "base"),
                                 "phase": {p: paired(cm & mk & (phase == p), v, "base") for p in PH},
                                 "season": {str(y): paired((season == y) & mk, v, "base") for y in ALLY}}
                             for v in ["oracle", "M1"] + CAND}
# rule
RULE = {}
for v in CAND:
    pw = OUTR["paired_fb"][v]
    pooled_ok = pw["pooled"]["d_mae"] < -2 * pw["pooled"]["se"]
    w02 = pw["phase"]["wk0-2"]
    worse = [p for p in PH if pw["phase"][p] and pw["phase"][p]["n"] >= 30 and pw["phase"][p]["d_mae"] > pw["phase"][p]["se"]]
    w02_ok = w02["d_mae"] < -2 * w02["se"] and not worse
    c26 = paired(m26 & fb, v, "base")
    conf = c26["d_mae"] <= c26["se"]
    RULE[v] = {"pooled_gt_2se": bool(pooled_ok), "wk02_gt_2se": bool(w02["d_mae"] < -2 * w02["se"]), "phases_worse_1se": worse,
               "wk02_clause": bool(w02_ok), "interior": SEL[v]["interior"], "c2026": c26, "c2026_ok": bool(conf),
               "pass": bool((pooled_ok or w02_ok) and SEL[v]["interior"] and conf)}
passing = [v for v in CAND if RULE[v]["pass"]]
cand = None
if passing:
    best = min(passing, key=lambda v: OUTR["pooled_fb"][v]["mae"])
    cand = best
    for v in CAND:                       # simpler first: a tie (within 1 paired SE of the best) goes to the simpler
        if v in passing:
            if v == best:
                break
            d = paired(cm & fb, v, best)
            if abs(d["d_mae"]) <= d["se"]:
                cand = v
                break
OUTR["rule"] = RULE
OUTR["passing"] = passing
OUTR["candidate"] = cand
log("rule", {v: (RULE[v]["pass"], RULE[v]["pooled_gt_2se"], RULE[v]["wk02_clause"], RULE[v]["interior"], RULE[v]["c2026_ok"]) for v in CAND}, "candidate", cand)


# gap closed
def gap(mask, v):
    b, o, x = (OUTR_m(mask, k) for k in ("base", "oracle", v))
    return (b - x) / (b - o) if b != o else None


def OUTR_m(mask, k):
    return float(np.mean(np.abs(margin[mask] - PRED[k][mask])))


OUTR["gap_closed"] = {v: {"pooled": gap(cm & fb, v), "wk0-2": gap(cm & fb & (phase == "wk0-2"), v), "wk3-5": gap(cm & fb & (phase == "wk3-5"), v),
                          "y2026": gap(m26 & fb, v)} for v in ["M1"] + CAND}
# 2026
OUTR["c2026"] = {cls: {"pooled": {k: met(m26 & mk, k) for k in KS},
                       "paired": {v: paired(m26 & mk, v, "base") for v in ["oracle", "M1"] + CAND},
                       "phase": {p: {k: met(m26 & mk & (phase == p), k) for k in KS} for p in PH[:5]},
                       "phase_paired": {v: {p: paired(m26 & mk & (phase == p), v, "base") for p in PH[:5]} for v in ["oracle", "M1"] + CAND}}
                 for cls, mk in (("fb", fb), ("fcs", ~fb))}
# line gap
hl = ~np.isnan(spread)
OUTR["gap_line"] = {k: {"fb": paired(cm & fb & hl, k, "line"), "fb_wk02": paired(cm & fb & hl & (phase == "wk0-2"), k, "line"),
                        "fb_2026": paired(m26 & fb & hl, k, "line")} for k in ["base", "oracle", "M1"] + CAND}
# sensitivity
for v in CAND:
    PRED[f"rec_{v}"] = REC[v]
    PRED[f"fix_{v}"] = FIX[v]
OUTR["sensitivity_own_finals"] = {v: {"fixed_lags_insample": met(cm & fb, f"fix_{v}"), "own_finals_insample": met(cm & fb, f"rec_{v}"),
                                      "own_vs_fixed": paired(cm & fb, f"rec_{v}", f"fix_{v}"),
                                      "own_vs_fixed_2026": paired(m26 & fb, f"rec_{v}", f"fix_{v}")} for v in CAND}
# week-level bias wk0-2 by week
OUTR["bias_by_week_fb"] = {k: {str(w): float(np.mean(PRED[k][cm & fb & (week == w)] - margin[cm & fb & (week == w)]))
                               for w in range(0, 6) if (cm & fb & (week == w)).any()} for k in ["base", "oracle", "M1"] + CAND}
# coaches
OUTR["new_coach"] = {str(y): {"fbs": len(PREP[y].fbs), "new": int(PREP[y].newhc.sum()), "unknown": PREP[y].unknown_hc} for y in ALLY}
# lag availability
OUTR["lags"] = {str(y): {f"lag{j + 1}": int((~np.isnan(PREP[y].lags[:, j])).sum()) for j in range(4)} for y in ALLY}
# objective surface around the full-sample M pick (k x kappa at its weights)
pkM = SEL["M"]["picks"]["full"]
rows = [IY[t] for t in COUNTED]
den = sum(NFB[t] for t in COUNTED)
OUTR["surface_M"] = {"k": KK, "kappa": KAP, "mae": (SUM[:, 0, rows, pkM["iw"], CC.index(1.0), :].astype(np.float64).sum(axis=1) / den).tolist()}
OUTR["surface_M1"] = {"k": KK, "kappa": KAP, "mae": (SUM[:, 0, rows, W1, CC.index(1.0), :].astype(np.float64).sum(axis=1) / den).tolist()}
# best objective by number of lags used (full sample, f 0, c 1, initial grids)
bylag = {}
for nl in range(1, 5):
    iw = [i for i in range(NW) if (W[i] > 0).sum() <= nl and (W[i][nl:] == 0).all()]
    sub = SUM[np.ix_([KK.index(v) for v in KK0], [0], rows, iw, [CC.index(1.0)], [KAP.index(v) for v in KAP0])].astype(np.float64).sum(axis=2) / den
    a = np.unravel_index(int(np.argmin(sub)), sub.shape)
    bylag[str(nl)] = {"obj": float(sub[a]), "w": W[iw[a[2]]].tolist(), "k": KK0[a[0]], "kappa": KAP0[a[4]]}
OUTR["best_by_lags"] = bylag

json.dump(OUTR, open(OUT / "cr2a_report.json", "w"), indent=1, default=str)
np.savez_compressed(OUT / "cr2a_preds.npz", season=season, phase=phase, week=week, fbs_both=fb, margin=margin, spread=spread,
                    game=np.concatenate([SBY[y].game_ids[SBY[y].eval_rows] for y in ALLY]),
                    **{f"pred_{k}": PRED[k].astype(np.float32) for k in PRED})
log("done; requests", cfbd.requests_made)
