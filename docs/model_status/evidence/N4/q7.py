"""
Stage 2 Q7, in memory (one transaction, always rolled back; nothing persists).

Box rates with box-score possessions as the denominator: a player's possessions = his team's D-I v D-I box
possessions (FGA + 0.44 FTA + TOV - ORB; defense: the opponents') x 5 x his share of the team's D-I v D-I player
minutes, for the current season's rows and every training row. The on-off delta keeps its stint-possession
dampening and the inference set is unchanged (players with stint possessions), so only the per-100 rates move.

1. LOYO fit of the box model to the Evan Miya targets (the EM training arrays of the 2026-27 run), today's
   denominators vs box-score ones: per held-out season, R^2 and RMSE, offense and defense.
2. Full MPR chain 2014-15..2026-27 with the box-score denominators (run_bpr_season as compute_ncaa_bpr calls it,
   persist + centering inside the transaction), then per season the live default view (D-I, bpr_source rapm,
   mpg x gp >= 10 x max gp): Wooden winner's rank and top 10, vs today's stored values; and D-I rows with
   box_bpr >= 10 / >= 12.
Prints one JSON object.
"""
import json
import time
from collections import defaultdict

import numpy as np
from django.db import transaction
from django.db.models import Sum

from ncaa.analytics.player_value import d1_games
from ncaa.analytics.player_value.bpr import box_bpr, pipeline
from ncaa.analytics.player_value.bpr.constants import BOX_BPR_ALPHAS_DEF, BOX_BPR_ALPHAS_OFF, BOX_BPR_CV_FOLDS
from ncaa.models import PlayerGameStats, PlayerSeasonStats, TeamGameStats, TeamSeasonMembership
from ncaa.utils.player_ids import normalize_name

T0 = time.time()
YEARS = list(range(2015, 2028))
WOODEN = {2015: "Frank Kaminsky", 2016: "Buddy Hield", 2017: "Frank Mason", 2018: "Jalen Brunson",
          2019: "Zion Williamson", 2020: "Obi Toppin", 2021: "Luka Garza", 2022: "Oscar Tshiebwe",
          2023: "Zach Edey", 2024: "Zach Edey"}


class Rollback(Exception):
    pass


# ── box-score denominators ────────────────────────────────────────────────────
_team = {}


def team_box(y):
    if y not in _team:
        q = d1_games.d1_vs_d1_games_q([y], "game__")
        poss = defaultdict(lambda: [0.0, 0.0])
        for t in TeamGameStats.objects.filter(q, game__status="final", fga__gt=0).values(
                "team_id", "opponent_id", "fga", "fta", "tov", "oreb"):
            p = t["fga"] + 0.44 * (t["fta"] or 0) + t["tov"] - t["oreb"]
            poss[t["team_id"]][0] += p
            poss[t["opponent_id"]][1] += p
        mins = dict(PlayerGameStats.objects.filter(q, did_not_play=False).values("team_id")
                    .annotate(m=Sum("minutes")).values_list("team_id", "m"))
        _team[y] = (poss, mins)
    return _team[y]


orig_overlay = d1_games.overlay_d1_box
orig_extract = box_bpr.extract_box_features


def overlay_stamped(rows, year=None, year_key="season__year", replace_poss=False, **kw):
    out = orig_overlay(rows, year=year, year_key=year_key, replace_poss=replace_poss, **kw)
    for r in out:
        r["_year"] = int(year if year is not None else r[year_key])
    return out


def extract_boxposs(rows, off_map, def_map, opp_quality_map=None, team_adj_em_map=None):
    new_off, new_def = dict(off_map), dict(def_map)
    for p in rows:
        y, t = p.get("_year"), p.get("team_id") or p.get("team")
        pid = p["player_id"] if "player_id" in p else p.get("id")
        if y is None or t is None or pid is None:
            continue
        poss, mins = team_box(y)
        if not mins.get(t) or t not in poss:
            continue
        share = (p.get("gp") or 0) * (p.get("mpg") or 0.0) / mins[t]
        new_off[pid], new_def[pid] = poss[t][0] * 5 * share, poss[t][1] * 5 * share
    feats = orig_extract(rows, new_off, new_def, opp_quality_map=opp_quality_map, team_adj_em_map=team_adj_em_map)
    tam = team_adj_em_map or {}
    out = {}
    for p in rows:
        pid = p["player_id"] if "player_id" in p else p.get("id")
        f = feats.get(pid)
        if f is None or off_map.get(pid, 0.0) < 1.0 or def_map.get(pid, 0.0) < 1.0:
            continue                                     # same inference set as today
        raw = p.get("on_court_adj_em")
        if raw is not None:                              # on-off delta: today's stint-possession dampening
            t = p.get("team_id") or p.get("team")
            d = (float(raw) - (tam.get(t, 0.0) if t else 0.0)) * min((off_map.get(pid, 0.0) / 2000.0) ** 1.5, 1.0)
            f["off"][16] = f["def"][10] = max(min(d, 6.0), -6.0)
        out[pid] = f
    return out


def patch(on):
    pipeline.overlay_d1_box = overlay_stamped if on else orig_overlay
    box_bpr.extract_box_features = extract_boxposs if on else orig_extract
    pipeline.extract_box_features = extract_boxposs if on else orig_extract


# ── 1. LOYO fit to Evan Miya targets ──────────────────────────────────────────
def em_arrays():
    sizes = []
    orig_dm = pipeline.demean_weighted

    def rec(values, weights):
        sizes.append(len(values))
        return orig_dm(values, weights)
    pipeline.demean_weighted = rec
    try:
        d = pipeline._load_em_box_training_data(2027)
    finally:
        pipeline.demean_weighted = orig_dm
    n_per_year = sizes[0::2]                             # called for offense then defense each season
    year_of = np.concatenate([[y] * n for y, n in zip(d["prior_years"], n_per_year)])
    return d, year_of


def loyo(d, year_of):
    out = {}
    for side, alphas in (("off", BOX_BPR_ALPHAS_OFF), ("def", BOX_BPR_ALPHAS_DEF)):
        X, y = d[f"{side}_X"], d[f"{side}_y"]
        per = {}
        for hy in sorted(set(year_of.tolist())):
            tr, te = year_of != hy, year_of == hy
            m = box_bpr._build_pipeline(alphas, BOX_BPR_CV_FOLDS).fit(X[tr], y[tr])
            pr = m.predict(X[te])
            ss = float(((y[te] - y[te].mean()) ** 2).sum())
            per[int(hy)] = {"n": int(te.sum()), "r2": 1 - float(((y[te] - pr) ** 2).sum()) / ss if ss else None,
                            "rmse": float(np.sqrt(((y[te] - pr) ** 2).mean()))}
        out[side] = per
    return out


result = {"loyo": {}}
for variant, on in (("today", False), ("box_poss", True)):
    patch(on)
    d, year_of = em_arrays()
    result["loyo"][variant] = loyo(d, year_of)
patch(False)
result["t_loyo"] = round(time.time() - T0)


# ── 2. MPR chain in memory ────────────────────────────────────────────────────
FIELDS = ("player_id", "player__display_name", "team_id", "team__slug", "mpg", "gp", "obpr", "dbpr", "bpr",
          "bpr_source", "box_bpr", "off_poss")


def season_rows(y):
    d1 = set(TeamSeasonMembership.objects.filter(season__year=y, is_d1=True).values_list("team_id", flat=True))
    return [r for r in PlayerSeasonStats.objects.filter(season__year=y).values(*FIELDS) if r["team_id"] in d1]


def view(rows):
    floor = 10 * min(max([r["gp"] or 0 for r in rows] + [1]), 40)
    v = [r for r in rows if r["bpr"] is not None and r["bpr_source"] == "rapm" and (r["mpg"] or 0) * (r["gp"] or 0) >= floor]
    return sorted(v, key=lambda r: -r["bpr"])


def summarize(y, rows):
    v = view(rows)
    w = normalize_name(WOODEN[y]) if y in WOODEN else None
    rank = next((i for i, r in enumerate(v, 1) if w and normalize_name(r["player__display_name"]) == w), None)
    return {"wooden_rank": rank, "top10": [(r["player__display_name"], r["team__slug"], round(r["bpr"], 2)) for r in v[:10]],
            "box_ge10": sum(1 for r in rows if r["box_bpr"] is not None and r["box_bpr"] >= 10),
            "box_ge12": sum(1 for r in rows if r["box_bpr"] is not None and r["box_bpr"] >= 12),
            "top100_under200": sum(1 for r in v[:100] if (r["off_poss"] or 0) < 200)}


result["today"] = {y: summarize(y, season_rows(y)) for y in YEARS}
result["box_poss"] = {}
patch(True)
try:
    with transaction.atomic():
        for y in YEARS:
            pipeline.run_bpr_season(season_year=y, rapm_window_size=4, em_calibrate=True, truthful_targets=True,
                                    center=True, verbose=False)
            result["box_poss"][y] = summarize(y, season_rows(y))
            result.setdefault("t_season", {})[y] = round(time.time() - T0)
        raise Rollback
except Rollback:
    pass
finally:
    patch(False)
result["t_total"] = round(time.time() - T0)
print(json.dumps(result, default=float))
