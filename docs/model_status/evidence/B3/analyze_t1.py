"""T.1 holdout analysis (read-only): stint_mse_next gains for candidates (1)-(4), pooled and per
season, (1)-(2) and (1)-(3) MSE differences with game-clustered SEs, PASS/FAIL as pre-registered."""
import csv, json, math, os
from pathlib import Path
import numpy as np
from nba.analytics.eval_stints import _baseline, stint_rows
from nba.analytics.rapm import MIN_OBS_POSS, build_nba_observations

T = Path(os.environ["RUNS"]) / "t1"; SEASONS = list(range(2007, 2015))
RUNS = {"(1) recipe": T / "out/c1_recipe", "(2) old native": T / "out/c2_old_native",
        "(3) recipe x1": T / "out/c3_recipe_x1"}
BOX = {"(4) recipe box": T / "box_recipe"}

def load_od(d, y):
    od = json.load(open(d / f"ratings_od_{y}.json"))
    return ({int(k): v for k, v in od["o"].items()}, {int(k): v for k, v in od["d"].items()})
sets = {c: {y: load_od(d, y) for y in SEASONS} for c, d in RUNS.items()}
for c, d in BOX.items():
    sets[c] = {}
    for y in SEASONS:
        raw = json.load(open(d / f"box_{y}.json"))
        sets[c][y] = ({int(k): v[0] for k, v in raw.items()}, {int(k): v[1] for k, v in raw.items()})
harness = {c: {int(r["source"]): r for r in csv.DictReader(open(d / "results.csv"))} for c, d in RUNS.items()}

sq = {c: {} for c in sets}; sq0, wg = {}, {}
for y in SEASONS:
    tgt = y + 1; obs = build_nba_observations(tgt); rows = stint_rows(obs)
    gids = [ob["game_id"] for ob in obs for side in ("home_poss", "away_poss") if ob[side] >= MIN_OBS_POSS]
    assert len(gids) == len(rows)
    yv = np.array([r[0] for r in rows]); w = np.array([r[1] for r in rows]); s = np.array([r[2] for r in rows])
    codes, idx = np.unique(np.array(gids), return_inverse=True); keys = [(tgt, g) for g in codes]
    pg = lambda e: dict(zip(keys, np.bincount(idx, weights=w * e ** 2, minlength=len(codes))))
    m0, h0 = _baseline(yv, w, s); sq0.update(pg(yv - m0 - h0 * s))
    wg.update(dict(zip(keys, np.bincount(idx, weights=w, minlength=len(codes)))))
    for c in sets:
        o, d = sets[c][y]
        pl = np.array([sum(o.get(p, 0.0) for p in off) - sum(d.get(p, 0.0) for p in dfn) for _, _, _, off, dfn in rows])
        mu, hca = _baseline(yv - pl, w, s); sq[c].update(pg(yv - pl - mu - hca * s))
    print(f"scored target {tgt}: {len(rows)} stint rows, {len(codes)} games")

def gain(c, ks): return (sum(sq0[k] for k in ks) - sum(sq[c][k] for k in ks)) / sum(wg[k] for k in ks)
def diff(a, b, ks):
    W = sum(wg[k] for k in ks); G = len(ks)
    dg = np.array([sq[a][k] - sq[b][k] for k in ks]); Wg = np.array([wg[k] for k in ks]); D = dg.sum() / W
    return D, math.sqrt(G / (G - 1) * float(((dg - D * Wg) ** 2).sum())) / W

ALL = sorted(sq0); by = {y: [k for k in ALL if k[0] == y + 1] for y in SEASONS}
C = list(sets)
print("\n## Gains (stint_mse_next zero - mse), source Y scored on Y+1\n")
print("| Source | " + " | ".join(C) + " | (1)-(2) MSE (SE) | (1)-(3) MSE (SE) |")
print("|---|" + "---|" * (len(C) + 2))
for y in SEASONS:
    d2 = diff("(1) recipe", "(2) old native", by[y]); d3 = diff("(1) recipe", "(3) recipe x1", by[y])
    print(f"| {y} | " + " | ".join(f"{gain(c, by[y]):.2f}" for c in C)
          + f" | {d2[0]:+.2f} ({d2[1]:.2f}) | {d3[0]:+.2f} ({d3[1]:.2f}) |")
D2 = diff("(1) recipe", "(2) old native", ALL); D3 = diff("(1) recipe", "(3) recipe x1", ALL)
print("| **Pooled** | " + " | ".join(f"**{gain(c, ALL):.2f}**" for c in C)
      + f" | **{D2[0]:+.2f} ({D2[1]:.2f})** | **{D3[0]:+.2f} ({D3[1]:.2f})** |")

print("\nHarness cross-check (per-season zero - mse from results.csv):")
for c in RUNS:
    print(" ", c, " ".join(f"{y}:{float(harness[c][y]['stint_mse_next_zero']) - float(harness[c][y]['stint_mse_next']):.2f}" for y in SEASONS))

beat2 = D2[0] < -2 * D2[1]; beat3 = D3[0] < -2 * D3[1]; g1 = gain("(1) recipe", ALL)
print(f"\n(1) beats (2) by > 2 SE: {beat2}  (D {D2[0]:+.3f}, 2 SE {2 * D2[1]:.3f}, z {D2[0] / D2[1]:+.2f})")
print(f"(1) beats (3) by > 2 SE: {beat3}  (D {D3[0]:+.3f}, 2 SE {2 * D3[1]:.3f}, z {D3[0] / D3[1]:+.2f})")
print(f"RESULT: {'PASS' if beat2 and beat3 else 'FAIL'}")
print(f"Informational: (1) pooled gain {g1:.2f} in 24.75-40.05: {24.75 <= g1 <= 40.05}")
print(f"Games {len(ALL)}, total weight {sum(wg.values()):.0f}")
