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

Y = 2026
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



import numpy as np
from ncaa.models import Player
res = {"y": Y}
arrs = {}
for name in ("q7", "rowwise"):
    patch(extract_q7 if name == "q7" else "rowwise")
    DUP.clear()
    try:
        pids_per_year = []
        orig_ex = box_bpr.extract_box_features
        def spy(rows, *a, **k):
            out = orig_ex(rows, *a, **k)
            pids_per_year.append(([r.get("_year") or r.get("season__year") for r in rows[:1]], out))
            return out
        pipeline.extract_box_features = spy
        d = pipeline._load_em_box_training_data(Y)
        pipeline.extract_box_features = orig_ex
    finally:
        patch(None)
    arrs[name] = (d, pids_per_year)
    res[name] = {"years": d["prior_years"], "n_off": len(d["off_y"]), "dups": {str(k): sorted(v) for k, v in DUP.items()}}
fa, fb = arrs["q7"][1], arrs["rowwise"][1]
diff_pids = defaultdict(list)
for (ya, A), (yb, B) in zip(fa, fb):
    for pid in set(A) | set(B):
        if pid not in A or pid not in B or any(abs(x - y) > 1e-9 for x, y in zip(A[pid]["off"] + A[pid]["def"], B[pid]["off"] + B[pid]["def"])):
            diff_pids[str(ya[0] if ya else None)].append(pid)
res["training_feature_diffs"] = {y: len(v) for y, v in diff_pids.items()}
dupset = {(y, p) for y, v in res["q7"]["dups"].items() for p in v}
res["diffs_not_dup"] = {y: [p for p in v if (y, p) not in dupset] for y, v in diff_pids.items()}
# current season 2026 rows: two-row D-I players
rows = d1_games.overlay_d1_box(list(PlayerSeasonStats.objects.filter(season__year=Y).values("player_id", "team_id", "gp", "mpg")), year=Y)
cnt = defaultdict(int)
for r in rows:
    cnt[r["player_id"]] += 1
two = [p for p, n in cnt.items() if n > 1]
res["cur_two_row"] = len(two)
names = dict(Player.objects.filter(pk__in=list(two)[:40] + [24166]).values_list("pk", "display_name"))
res["names"] = names
print(json.dumps(res, default=str))
