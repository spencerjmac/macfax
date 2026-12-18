"""CFP-V1: L1 v1 ratings for one season as of a date, written to cfb_cfbteamrating as model "l1-v1".

Run from backend/ with OMP_NUM_THREADS=1:
    python ../docs/model_status/evidence/C1/cfpv1/rate_l1v1.py OUT_DIR [--season 2026] [--as-of 2026-12-18]

L1 v1 = v0 + HFA prior (a) + FCS (b-held) + MC prior + recruiting term R, uncapped (evidence/C1/l1v1; constants as the
L1-V1 prereg: k 4, f 0, kappa 1.0, lam_fcs 2, MC weights/c from CR-2a, gamma from CR-2b-3). Runs the CR-2a harness head
(data, baseline chain from 2005, batched solver) and takes the solve at the season's LAST cut: every completed game through
the latest game stored. DB: reads games, writes only model "l1-v1" rows for the season/as-of (never touches l1-v0).
CFBD cache only (no network). The final-cut path is the solver's own eval path at index -1; checks below.
"""
import json
import os
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
EVC1 = HERE.parent
_args = [a for a in sys.argv[1:] if not a.startswith("--")]
_opt = dict(zip(sys.argv[1:], sys.argv[2:]))
SEASON = int(_opt.get("--season", 2026))
AS_OF = date.fromisoformat(_opt.get("--as-of", str(date.today())))
sys.argv = [sys.argv[0], _args[0]]
__file__ = str(EVC1 / "l1v1" / "l1v1_run.py")  # the CR-2a head locates its inputs from here
_src = (EVC1 / "cr2a" / "cr2a_run.py").read_text()
exec(compile(_src[:_src.index("# ── grids")], str(EVC1 / "cr2a" / "cr2a_run.py"), "exec"))   # noqa: S102  (CR-2a harness, as committed)
from django.db import connection, transaction  # noqa: E402

from cfb.l1 import ET  # noqa: E402
from cfb.models import CFBTeam, CFBTeamRating  # noqa: E402

CR2A = json.loads((EVC1 / "cr2a" / "cr2a_report.json").read_text())
CR3 = json.loads((EVC1 / "cr2b3" / "cr2b3_report.json").read_text())
ZB = np.load(EVC1 / "cr3b" / "cr3b_preds.npz")
MCF = CR2A["selection"]["MC"]["picks"]["full"]
GAM = CR3["fit"]["rec"]["full"]["gamma"]
V1 = {"k": float(MCF["k"]), "f": 0.0, "kappa": float(MCF["kappa"]), "lam_fcs": float(L1_V0["lam_fcs"])}
assert V1 == {"k": 4.0, "f": 0.0, "kappa": 1.0, "lam_fcs": 2.0} and L1_V0["lam_fcs"] == 2.0, V1
log("v1 constants", V1, "gamma", GAM, "MC w", MCF["w"], "c", MCF["c"])

with connection.cursor() as cur:
    cur.execute("select id, espn_id from cfb_cfbteam")
    PK_OF = {e: p for p, e in cur.fetchall()}
    cur.execute("select team_id, year, rating from cfb_cfbrecruit where team_id is not null and rating is not null")
    rec = {}
    for team, yr, rt in cur.fetchall():
        rec.setdefault(team, {}).setdefault(yr, []).append(rt)


def zscore(x):
    x = np.asarray(x, float)
    ok = ~np.isnan(x)
    z = np.zeros(len(x))
    if ok.sum() > 1 and x[ok].std() > 0:
        z[ok] = (x[ok] - x[ok].mean()) / x[ok].std()
    return z


def zrec(pp, y):
    tms = [PK_OF[e] for e in pp.tfbs]
    return zscore([np.mean([r for yy in range(y - 3, y + 1) for r in rec.get(t, {}).get(yy, [])])
                   if any(rec.get(t, {}).get(yy) for yy in range(y - 3, y + 1)) else np.nan for t in tms])


def mixc(pp):
    Wv = np.array(MCF["w"])
    pres = ~np.isnan(pp.lags)
    den = pres.astype(float) @ Wv
    mix = np.where(den > 0, (np.nan_to_num(pp.lags) @ Wv) / np.where(den > 0, den, 1), 0.0)
    return mix * np.where(pp.newhc, MCF["c"], 1.0)


def v1_final(y, kappa=V1["kappa"]):
    """(effective centred ratings by s.team_ids, held HFA, eval preds) at the last cut"""
    pp = PREP[y]
    mu = (kappa * mixc(pp) + GAM * zrec(pp, y))[:, None]
    pred, beta = pp.solve(pp.penalties(V1["k"], V1["f"]), mu, final=True)
    return pp.finals(beta)[:, 0], float(beta[0, 0]), pred[:, 0]


# ── checks ────────────────────────────────────────────────────────────────────────────────────
# (1) eval predictions of every game that also existed in the L1-V1 run reproduce CR-3b pred_base (v1 = its baseline).
pv1 = np.zeros(N)
for y in ALLY:
    pv1[SL[y]] = v1_final(y)[2]
n_old = len(ZB["pred_base"])
log(f"eval rows now {N}, at CR-3b time {n_old}")
if N >= n_old:
    old = np.arange(N) < n_old
    dd = float(np.abs(pv1[old] - ZB["pred_base"]).max())
    log(f"v1 eval predictions vs CR-3b pred_base on the {n_old} shared rows: max {dd:.1e}")
    assert dd < 1e-4
s = SBY[SEASON]
pp = PREP[SEASON]
log(f"{SEASON}: last cut {s.cuts[-1]} of {len(s.games)} games; FBS teams {len(pp.fbs)}")
assert s.cuts[-1] == len(s.games)
# (2) last game date and the as-of: no game after the as-of may be in the fit
latest = max(g["start_date"].astimezone(ET).date() for g in s.games)
log(f"latest game in the fit: {latest}; as-of {AS_OF}")
assert latest <= AS_OF

rating, hfa, _ = v1_final(SEASON)
level = ["fcs" if f else "fbs" for f in s.is_fcs]
fbs_order = sorted((i for i, l in enumerate(level) if l == "fbs"), key=lambda i: -rating[i])
rank = {s.team_ids[i]: n + 1 for n, i in enumerate(fbs_order)}
played = {}
for g in s.games:
    for t in (g["home_id"], g["away_id"]):
        played[t] = played.get(t, 0) + 1
params = {"model": "l1-v1", **V1, "gamma": GAM, "mc_weights": MCF["w"], "mc_new_coach_c": MCF["c"], "cap": L1_V0["cap"],
          "hfa_prior": "held at last season's final free HFA", "fcs": "b-held", "uncapped": True,
          # points model for projected totals: unchanged from v0 (cfb.ratings_table.fit_season_points reads these two)
          "lam": float(L1_V0["lam"]), "lam_fcs": float(L1_V0["lam_fcs"])}
team_pk = dict(CFBTeam.objects.values_list("espn_id", "id"))
with transaction.atomic():
    CFBTeamRating.objects.filter(model="l1-v1", season=SEASON, as_of=AS_OF).delete()
    CFBTeamRating.objects.bulk_create([
        CFBTeamRating(model="l1-v1", season=SEASON, as_of=AS_OF, team_id=team_pk[t], rating=float(rating[i]),
                      rank=rank.get(t), games=played.get(t, 0), level=level[i], hfa=hfa, params=params)
        for i, t in enumerate(s.team_ids)])
names = dict(CFBTeam.objects.values_list("espn_id", "school"))
print(f"{SEASON} as of {AS_OF}: {len(s.games)} games, {len(s.team_ids)} teams written (l1-v1); held HFA {hfa:.2f}")
for i in fbs_order[:25]:
    print(f"  {rank[s.team_ids[i]]:3d}. {names[s.team_ids[i]]:22s} {rating[i]:+6.1f}  ({played.get(s.team_ids[i], 0)} g)")
(OUT / "l1v1_rating_meta.json").write_text(json.dumps({"season": SEASON, "as_of": str(AS_OF), "games": len(s.games), "hfa": hfa, "params": params}, indent=2))
