# R2-prep: diff of the dry run's 2.1 state against its 2.0 state (capture_21.py JSONs). Plain python, no Django.
# python3 diff_21.py cap_20.json cap_21.json > diff_21.json
import json
import statistics as st
import sys

a, b = (json.load(open(p)) for p in sys.argv[1:3])
ra, rb = a["ratings"], b["ratings"]
teams = sorted(set(ra) & set(rb))


def order(r):
    return sorted(r, key=lambda t: (-r[t]["adj_em"], t))


oa, ob = order(ra), order(rb)
rank_a = {t: i + 1 for i, t in enumerate(oa)}
rank_b = {t: i + 1 for i, t in enumerate(ob)}
dem = {t: rb[t]["adj_em"] - ra[t]["adj_em"] for t in teams}
fa = {f["game_id"]: f for f in a["forecasts"]}
fb = {f["game_id"]: f for f in b["forecasts"]}
gs = sorted(set(fa) & set(fb))
dm = [fb[g]["margin"] - fa[g]["margin"] for g in gs]
dp = [fb[g]["prob_home"] - fa[g]["prob_home"] for g in gs]
dt = [fb[g]["total"] - fa[g]["total"] for g in gs]
flips = [g for g in gs if (fa[g]["margin"] > 0) != (fb[g]["margin"] > 0)]
big_a = [abs(fa[g]["margin"]) for g in gs]
big_b = [abs(fb[g]["margin"]) for g in gs]


def ident(r):
    return max(abs(v["adj_em"] - (v["adj_o"] - v["adj_d"])) for v in r.values())


out = {
    "versions": [a["model_version"], b["model_version"]], "weights": [a["weights_2027"], b["weights_2027"]],
    "weights_2026": [a["weights_2026"], b["weights_2026"]],
    "natavg": [a["natavg_2027"], b["natavg_2027"]],
    "teams": len(teams),
    "mean_adj_em": [st.fmean(v["adj_em"] for v in ra.values()), st.fmean(v["adj_em"] for v in rb.values())],
    "max_identity_err": [ident(ra), ident(rb)],
    "mean_abs_d_adj_em": st.fmean(abs(x) for x in dem.values()), "max_abs_d_adj_em": max(abs(x) for x in dem.values()),
    "max_team": max(dem, key=lambda t: abs(dem[t])),
    "sd_adj_em": [st.pstdev(v["adj_em"] for v in ra.values()), st.pstdev(v["adj_em"] for v in rb.values())],
    "top25_overlap": len(set(oa[:25]) & set(ob[:25])),
    "top25": [{"team": t, "rank_20": rank_a[t], "rank_21": rank_b[t], "em_20": ra[t]["adj_em"], "em_21": rb[t]["adj_em"],
               "wab_20": ra[t]["wab"], "wab_21": rb[t]["wab"]} for t in ob[:25]],
    "out_of_top25": [{"team": t, "rank_20": rank_a[t], "rank_21": rank_b[t]} for t in oa[:25] if rank_b[t] > 25],
    "biggest_moves": sorted(({"team": t, "rank_20": rank_a[t], "rank_21": rank_b[t], "d_em": dem[t]} for t in teams),
                            key=lambda x: -abs(x["d_em"]))[:10],
    "rank_moves_top100": {"mean_abs": st.fmean(abs(rank_b[t] - rank_a[t]) for t in oa[:100]),
                          "max": max(abs(rank_b[t] - rank_a[t]) for t in oa[:100])},
    "wab_mean_abs_d": st.fmean(abs(rb[t]["wab"] - ra[t]["wab"]) for t in teams if ra[t]["wab"] is not None and rb[t]["wab"] is not None),
    "forecasts": {"games": len(gs), "mean_d_margin": st.fmean(dm), "mean_abs_d_margin": st.fmean(abs(x) for x in dm),
                  "max_abs_d_margin": max(abs(x) for x in dm), "mean_abs_d_prob": st.fmean(abs(x) for x in dp),
                  "max_abs_d_prob": max(abs(x) for x in dp), "mean_d_total": st.fmean(dt),
                  "mean_abs_margin": [st.fmean(big_a), st.fmean(big_b)], "favourite_flips": len(flips),
                  "dates": [min(fa[g]["date"] for g in gs), max(fa[g]["date"] for g in gs)]},
    "api": [a["api"], b["api"]],
}
print(json.dumps(out, indent=1))
