"""DATA-EP follow-up: is the low value of kickoff-touchback openers at 75 a team-quality selection effect?

Descriptive only (no fits). For each drive-opening 1st & 10 play at ytg 60-90, compare observed next-score value for
kickoff-touchback-after-score openers vs punt openers vs start-of-half openers, within bins of
  d = receiving team's mean margin in its earlier games this season - kicking/punting team's (>=3 earlier games each).
Run from backend/: python ../docs/model_status/evidence/C5/data_ep_75_selection.py OUT.json
"""
import json
import os
import sys

sys.path.insert(0, os.getcwd())
from dotenv import load_dotenv

load_dotenv(".env"); load_dotenv(".env.local", override=True)
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django  # noqa: E402

django.setup()
import numpy as np  # noqa: E402
from django.db import connection  # noqa: E402

from cfb import ep  # noqa: E402

R = ep.load_rows(range(2014, 2027))
n = len(R["game"])
VAL = ep.VALUES[R["y"]]
ep_idx = np.flatnonzero(R["is_ep"])
d_, g_ = R["drive"][ep_idx], R["game"][ep_idx]
FIRST = np.zeros(n, bool)
FIRST[ep_idx] = np.r_[True, (d_[1:] != d_[:-1]) | (g_[1:] != g_[:-1])]
S1 = R["is_ep"] & (R["down"] == 1) & (R["distance"] == 10)
SEC = np.where(np.isin(R["period"], (1, 3)), R["clock"] + 900, R["clock"]).astype(float)

# running scores need the stored columns; re-read in load_rows order
with connection.cursor() as cur:
    cur.execute("select g.id, g.season, g.start_date, g.home_team_id, g.away_team_id, g.home_points, g.away_points "
                "from cfb_cfbgame g where g.season between 2014 and 2026 and g.home_points is not null")
    games = cur.fetchall()
# prior-games mean margin per (team, season) as of kickoff
hist = {}
for gid, s, dt, h, a, hp, ap in sorted(games, key=lambda r: r[2]):
    hist.setdefault((h, s), []).append((dt, hp - ap))
    hist.setdefault((a, s), []).append((dt, ap - hp))
gdate = {gid: (s, dt, h, a) for gid, s, dt, h, a, hp, ap in games}


def prior_margin(team, season, dt):
    xs = [m for t, m in hist.get((team, season), []) if t < dt]
    return (sum(xs) / len(xs), len(xs)) if len(xs) >= 3 else (None, len(xs))


def start_type(i):
    p = i - 1
    while p >= 0 and R["game"][p] == R["game"][i] and R["play_type"][p] in ("Timeout", "End Period"):
        p -= 1
    if p < 0 or R["game"][p] != R["game"][i]:
        return "game start"
    t = R["play_type"][p]
    if t == "Kickoff":
        if R["period"][p] in (1, 3) and R["clock"][p] >= 899:
            return "start of half"
        q = p - 1
        while q >= 0 and R["game"][q] == R["game"][i] and R["play_type"][q] in ("Timeout", "End Period"):
            q -= 1
        scored = q >= 0 and R["game"][q] == R["game"][i] and R["kind"][q] != ""
        return "kickoff after score" if scored else "kickoff, no score before"
    if t in ("Punt", "Punt Return", "Blocked Punt"):
        return "punt"
    return "other"


cand = np.flatnonzero(S1 & FIRST & (R["ytg"] == 75))
rows = []
for i in cand:
    st = start_type(i)
    if st not in ("kickoff after score", "start of half", "punt"):
        continue
    gi = gdate.get(int(R["game"][i]))
    if gi is None:
        continue
    s, dt, h, a = gi
    off_team, def_team = int(R["offense"][i]), int(R["defense"][i])
    mo, no = prior_margin(off_team, s, dt)
    md, nd = prior_margin(def_team, s, dt)
    if mo is None or md is None:
        continue
    rows.append((st, mo - md, VAL[i], SEC[i]))
st_ = np.array([r[0] for r in rows]); dd = np.array([r[1] for r in rows]); vv = np.array([r[2] for r in rows]); ss = np.array([r[3] for r in rows])
edges = [-1e9, -14, -7, -3, 3, 7, 14, 1e9]
labels = ["<-14", "-14..-7", "-7..-3", "-3..3", "3..7", "7..14", ">14"]
b = np.digitize(dd, edges[1:-1])
out = {"n_openers_with_strength": len(rows), "groups": {}}
for g in ("kickoff after score", "start of half", "punt"):
    m = st_ == g
    out["groups"][g] = {"n": int(m.sum()), "mean_value": float(vv[m].mean()), "mean_d": float(dd[m].mean()),
                        "by_d": {labels[k]: {"n": int((m & (b == k)).sum()), "mean": float(vv[m & (b == k)].mean()) if (m & (b == k)).sum() else None} for k in range(7)}}
# same-time-bucket compare (first 5 minutes of the half): start of half vs kickoff after score
early = ss >= 1500
out["early_half_1500plus"] = {g: {"n": int((early & (st_ == g)).sum()), "mean_value": float(vv[early & (st_ == g)].mean()), "mean_d": float(dd[early & (st_ == g)].mean())}
                              for g in ("kickoff after score", "start of half", "punt")}
# pooled gap after standardising d: weight each d bin by the punt group's d distribution
w = np.array([(st_ == "punt")[b == k].sum() for k in range(7)], float)
for g in ("kickoff after score", "start of half"):
    num = den = 0.0
    for k in range(7):
        m = (st_ == g) & (b == k)
        if m.sum() >= 30:
            num += w[k] * vv[m].mean(); den += w[k]
    out[f"{g}_standardised_to_punt_d_mix"] = num / den
out["punt_mean"] = out["groups"]["punt"]["mean_value"]
json.dump(out, open(sys.argv[1], "w"), indent=1)
print(json.dumps(out, indent=1))
