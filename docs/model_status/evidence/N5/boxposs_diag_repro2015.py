"""
Read-only (persist=False, inside a rolled-back transaction): 2014-15 MPR under three box-denominator variants on
current prod data, to explain the box-poss run vs Q7 differences.
  q7a / q7b : Q7's monkeypatch (stint->box possessions map keyed by player id: one value per player per call)
  rowwise   : fbff51c as deployed (each row its own box possessions)
Also counts players with two D-I team rows in 2015 and in the EM training seasons. Prints one JSON object.
"""
import json
import time
from collections import defaultdict

from django.db import transaction
from django.db.models import Sum

from ncaa.analytics.player_value import d1_games
from ncaa.analytics.player_value.bpr import box_bpr, pipeline
from ncaa.models import PlayerGameStats, PlayerSeasonStats, TeamGameStats, TeamSeasonMembership

Y = 2015
T0 = time.time()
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


orig_overlay, orig_extract = d1_games.overlay_d1_box, box_bpr.extract_box_features
DUP = defaultdict(set)   # year -> player ids seen with 2+ rows in one extract call


def overlay_stamped(rows, year=None, year_key="season__year", replace_poss=False, **kw):
    out = orig_overlay(rows, year=year, year_key=year_key, replace_poss=replace_poss, **kw)
    for r in out:
        r["_year"] = int(year if year is not None else r[year_key])
    return out


def box_poss(p):
    y, t = p.get("_year"), p.get("team_id") or p.get("team")
    if y is None or t is None:
        return None
    poss, mins = team_box(y)
    if not mins.get(t) or t not in poss:
        return None
    share = (p.get("gp") or 0) * (p.get("mpg") or 0.0) / mins[t]
    return poss[t][0] * 5 * share, poss[t][1] * 5 * share


def extract_q7(rows, off_map, def_map, opp_quality_map=None, team_adj_em_map=None):      # q7.py, verbatim logic
    new_off, new_def = dict(off_map), dict(def_map)
    seen = defaultdict(int)
    for p in rows:
        pid = p["player_id"] if "player_id" in p else p.get("id")
        bp = box_poss(p)
        if pid is None or bp is None:
            continue
        seen[pid] += 1
        new_off[pid], new_def[pid] = bp
    for pid, n in seen.items():
        if n > 1:
            DUP[rows[0].get("_year")].add(pid)
    feats = orig_extract(rows, new_off, new_def, opp_quality_map=opp_quality_map, team_adj_em_map=team_adj_em_map)
    tam = team_adj_em_map or {}
    out = {}
    for p in rows:
        pid = p["player_id"] if "player_id" in p else p.get("id")
        f = feats.get(pid)
        if f is None or off_map.get(pid, 0.0) < 1.0 or def_map.get(pid, 0.0) < 1.0:
            continue
        raw = p.get("on_court_adj_em")
        if raw is not None:
            t = p.get("team_id") or p.get("team")
            d = (float(raw) - (tam.get(t, 0.0) if t else 0.0)) * min((off_map.get(pid, 0.0) / 2000.0) ** 1.5, 1.0)
            f["off"][16] = f["def"][10] = max(min(d, 6.0), -6.0)
        out[pid] = f
    return out


import importlib.util


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


FB_BOX = _load("fbff_box_bpr", "/tmp/fbff_box_bpr.py")          # fbff51c's box_bpr.py and d1_games.py, verbatim
FB_D1 = _load("fbff_d1_games", "/tmp/fbff_d1_games.py")


def patch(fn):
    if fn == "rowwise":                                   # fbff51c as deployed
        pipeline.overlay_d1_box = FB_D1.overlay_d1_box
        box_bpr.extract_box_features = pipeline.extract_box_features = FB_BOX.extract_box_features
        return
    on = fn is not None
    pipeline.overlay_d1_box = overlay_stamped if on else orig_overlay
    box_bpr.extract_box_features = fn if on else orig_extract
    pipeline.extract_box_features = fn if on else orig_extract


class Rollback(Exception):
    pass


d1 = set(TeamSeasonMembership.objects.filter(season__year=Y, is_d1=True).values_list("team_id", flat=True))
pss = [r for r in PlayerSeasonStats.objects.filter(season__year=Y).values(
    "player_id", "player__display_name", "team_id", "team__slug", "mpg", "gp") if r["team_id"] in d1]
floor = 10 * min(max([r["gp"] or 0 for r in pss] + [1]), 40)
result = {"floor": floor}


def summarize(m):
    w = defaultdict(float); so = sd = 0.0
    for r in pss:                                         # minutes-weighted D-I mean (centering.py)
        v = m.get(r["player_id"])
        wt = (r["mpg"] or 0) * (r["gp"] or 0)
        if v and v["obpr"] is not None and v["dbpr"] is not None and wt > 0:
            so += v["obpr"] * wt; sd += v["dbpr"] * wt; w[0] += wt
    shift = (so + sd) / w[0]
    rows = []
    for r in pss:
        v = m.get(r["player_id"])
        if v and v["off_poss"] >= 200 and (r["mpg"] or 0) * (r["gp"] or 0) >= floor:
            rows.append((r["player__display_name"], r["team__slug"], round(v["bpr"] - shift, 3)))
    rows.sort(key=lambda x: -x[2])
    return {"shift": shift, "top15": rows[:15]}


try:
    with transaction.atomic():
        for name, fn in (("q7a", extract_q7), ("rowwise", "rowwise"), ("q7b", extract_q7)):
            DUP.clear()
            patch(fn)
            try:
                s = pipeline.run_bpr_season(season_year=Y, rapm_window_size=4, em_calibrate=True, truthful_targets=True,
                                            center=True, verbose=False, persist=False)
            finally:
                patch(None)
            result[name] = summarize(s["player_bpr_map"])
            result[name]["box_alpha"] = (s["phases"].get("box_bpr") or {})
            result[name]["dup_players"] = {str(k): sorted(v) for k, v in DUP.items()}
            result[name]["t"] = round(time.time() - T0)
        raise Rollback
except Rollback:
    pass
print(json.dumps(result, default=str))
