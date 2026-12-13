"""
Box-possession denominator gate on PROD data (local, no DB).
Inputs: extract_prod.json (after), tsr_before.psv / tsr_after.psv, view_after.json (view_summary.py),
../stintdiag/q7.json (Q7 box_poss), live.json (cdp_all.mjs).
  G1 AdjO/AdjD/AdjEM unchanged, 2015-2027 (every row)
  G2 minutes-weighted D-I means, 2015-2027: final (obpr, dbpr, bpr) within +-0.001, raw within +-0.07
  G3 LOYO closure slopes 0.95-1.05 for 2024-25 (constants from 2025-26) and 2025-26 (from 2024-25)
  G4 per-season Wooden ranks and top 10s (live default view) match Q7, 2015 to 2025-26
  G5 no live top-100 row under 200 stint possessions (DB view 2015-2027 + live site)
  G6 2025-26 dollars within +-10% of $651M with the re-derived (c)
(c) re-derived from 2024-25 + 2025-26 (Nov 26 procedure); writes gate.json.
"""
import json
import statistics
from pathlib import Path

import numpy as np

D = Path(__file__).parent
X = {int(k): v for k, v in json.load(open(D / "extract_prod.json"))["seasons"].items()}
WPE, POOL_LOW = 1.007, 21_300_000 * 0.17
FINAL = ["obpr", "dbpr", "bpr"]
RAW = ["baseline_obpr", "baseline_dbpr", "box_obpr", "box_dbpr", "prior_mean_obpr", "prior_mean_dbpr", "preseason_obpr", "preseason_dbpr"]


def d1_rows(y):
    d1 = set(X[y]["d1"])
    return [r for r in X[y]["rows"] if r["team_id"] in d1]


def val_rows(y):
    return [dict(r, o=r["obpr"], d=r["dbpr"]) for r in d1_rows(y) if None not in (r["obpr"], r["dbpr"], r["mpg"], r["gp"])]


def conf_of(y, tid):
    c = X[y]["conf"]
    return c.get(str(tid), c.get(tid))


def derive(years):
    pool = []
    for y in years:
        by = {}
        for r in val_rows(y):
            by.setdefault(r["team_id"], []).append(r)
        for rs in by.values():
            rs.sort(key=lambda r: -(r["mpg"] or 0))
            pool.extend(rs[8:])
    tm = sum(r["mpg"] * r["gp"] for r in pool)
    ro = sum(r["o"] * r["mpg"] * r["gp"] for r in pool) / tm
    rd = sum(r["d"] * r["mpg"] * r["gp"] for r in pool) / tm
    tots = []
    for y in years:
        by = {}
        for r in val_rows(y):
            mw = WPE * (r["mpg"] / 40) * ((r["o"] - ro) + (r["d"] - rd))
            by[r["team_id"]] = by.get(r["team_id"], 0.0) + max(mw, 0.0)
        tots += [v for t, v in by.items() if conf_of(y, t) == "power"]
    return ro, rd, statistics.median(tots), len(pool), len(tots)


def evaluate(y, ro, rd, med):
    keep = {}
    for r in val_rows(y):
        c = keep.get(r["player_id"])
        if c is None or r["mpg"] * r["gp"] > c["mpg"] * c["gp"]:
            keep[r["player_id"]] = r
    ps = [dict(r, mw=WPE * (r["mpg"] / 40) * ((r["o"] - ro) + (r["d"] - rd))) for r in keep.values()]
    ps.sort(key=lambda p: -p["mw"])
    d1 = set(X[y]["d1"])
    rat = {t["team_id"]: t for t in X[y]["tsr"] if t["team_id"] in d1 and t["adj_em"] is not None}
    agg = {}
    for p in ps:
        agg[p["team_id"]] = agg.get(p["team_id"], 0.0) + p["mw"] * p["gp"] / 30
    xs, ys = [], []
    for tid, s in agg.items():
        t = rat.get(tid)
        if t and t["wins"] is not None and t["losses"] is not None:
            xs.append(WPE * (t["wins"] + t["losses"]) / 30 * t["adj_em"]); ys.append(s)
    slope, icpt = np.polyfit(xs, ys, 1)
    return dict(slope=float(slope), intercept=float(icpt), dollars=sum(max(p["mw"], 0) for p in ps) * POOL_LOW / med,
                top10=[(p["player__display_name"], p["team__slug"], round(p["mw"], 2)) for p in ps[:10]])


res = []


def gate(name, ok, detail):
    res.append((name, bool(ok), detail))


YEARS = range(2015, 2028)


def tsr(f):
    out = {}
    for line in open(D / f):
        y, t, pre, o, dd, em = line.strip().split("|")
        out[(y, t, pre)] = tuple(float(v) if v else None for v in (o, dd, em))
    return out
tb, ta = tsr("tsr_before.psv"), tsr("tsr_after.psv")
diffs = [max(abs((a or 0) - (b or 0)) for a, b in zip(tb[k], ta[k])) for k in tb if k in ta]
gate("G1 AdjO/AdjD/AdjEM unchanged 2015-2027", set(tb) == set(ta) and max(diffs) < 1e-9,
     f"{len(diffs)} rows, max |diff| {max(diffs):.1e}")

worst_f, worst_r, means = 0.0, 0.0, {}
for y in YEARS:
    rows = d1_rows(y)
    def wm(k):
        num = sum(r[k] * (r["mpg"] or 0) * (r["gp"] or 0) for r in rows if r.get(k) is not None)
        den = sum((r["mpg"] or 0) * (r["gp"] or 0) for r in rows if r.get(k) is not None)
        return num / den if den else None
    m = {k: wm(k) for k in FINAL + RAW}
    means[y] = m
    worst_f = max(worst_f, max(abs(v) for k, v in m.items() if k in FINAL and v is not None))
    worst_r = max(worst_r, max((abs(v) for k, v in m.items() if k in RAW and v is not None), default=0.0))
gate("G2 D-I means 2015-2027 (final ±0.001, raw ±0.07)", worst_f <= 0.001 and worst_r <= 0.07,
     f"{len(means)} seasons; max |final| {worst_f:.4f}, max |raw| {worst_r:.4f}")

c = derive([2025, 2026])
e25 = evaluate(2025, *derive([2026])[:3])
e26 = evaluate(2026, *derive([2025])[:3])
gate("G3 LOYO slopes 0.95-1.05", 0.95 <= e25["slope"] <= 1.05 and 0.95 <= e26["slope"] <= 1.05,
     f"2024-25 {e25['slope']:.3f} (from 2025-26), 2025-26 {e26['slope']:.3f} (from 2024-25)")

q7 = json.load(open(D.parent / "stintdiag" / "q7.json"))["box_poss"]
va = json.load(open(D / "view_after.json"))
bad, maxd = [], 0.0
for y in range(2015, 2027):
    a, q = va[str(y)], q7[str(y)]
    na, nq = [n for n, _, _ in a["top10"]], [n for n, _, _ in q["top10"]]
    if a["wooden_rank"] != q["wooden_rank"] or na != nq:
        bad.append(f"{y}: wooden {q['wooden_rank']}->{a['wooden_rank']}, top10 " +
                   ("same" if na == nq else f"Q7 {nq} vs {na}"))
    if na == nq:
        maxd = max(maxd, max(abs(x[2] - z[2]) for x, z in zip(a["top10"], q["top10"])))
gate("G4 Wooden ranks + top 10s match Q7 (2015-2026)", not bad,
     ("all 12 seasons identical" if not bad else "; ".join(bad)) + f"; max |MPR diff| in matching top 10s {maxd:.3f}")

db_bad = {y: va[str(y)]["top100_under200"] for y in YEARS if va[str(y)]["top100_under200"]}
live = json.load(open(D / "live.json")) if (D / "live.json").exists() else None
live_bad = {s["season"]: s["under200"] for s in (live or []) if s["under200"]}
gate("G5 no live top-100 row under 200 stint possessions", live is not None and not db_bad and not live_bad,
     f"DB view 2015-2027 offenders {db_bad or 'none'} (min poss {min(va[str(y)]['top100_min_poss'] for y in YEARS):.0f}); "
     + ("live.json missing" if live is None else
        f"live {min(s['season'] for s in live)}-{max(s['season'] for s in live)} offenders {live_bad or 'none'} "
        f"(min poss {min(s['min_poss'] for s in live)})"))

final26 = evaluate(2026, *c[:3])
final27 = evaluate(2027, *c[:3])
gate("G6 2025-26 dollars ±10% of $651M", abs(final26["dollars"] / 651e6 - 1) <= 0.10,
     f"${final26['dollars'] / 1e6:.0f}M ({(final26['dollars'] / 651e6 - 1) * 100:+.1f}%) with the re-derived (c)")

for n, ok, d in res:
    print(f"{'PASS' if ok else 'FAIL'}  {n}: {d}")
print("ALL PASS" if all(ok for _, ok, _ in res) else "NOT ALL PASS")
print(f"(c): REPLACEMENT_ACTUALS_OBPR {c[0]:+.3f}  REPLACEMENT_ACTUALS_DBPR {c[1]:+.3f}  MEDIAN_POWER_ROSTER_MWINS {c[2]:.2f} "
      f"(pool N={c[3]}, power team-seasons {c[4]})")
print(f"with (c): 2025-26 slope {final26['slope']:.3f}, ${final26['dollars'] / 1e6:.0f}M; 2026-27 to date slope {final27['slope']:.3f}, ${final27['dollars'] / 1e6:.0f}M")
print("NEW 2025-26 TOP 10 (marginal wins, (c)):")
for i, (name, slug, mw) in enumerate(final26["top10"], 1):
    print(f"  {i:>2} {name:<24} {slug:<18} {mw:+.2f}")
json.dump(dict(gates=res, constants=c[:3], pool=c[3:], top10_2026=final26["top10"], slope_2026=final26["slope"],
               dollars_2026=final26["dollars"], slope_2027=final27["slope"], dollars_2027=final27["dollars"],
               loyo=dict(e25=e25, e26=e26), means=means), open(D / "gate.json", "w"), default=float, indent=1)
