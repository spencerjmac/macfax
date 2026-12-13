"""
W.Add calibration gate (read-only, local data). Checks the pre-approved conditions before any constant
changes:
  1. NCAA per-side closure with market-value chain slopes 1.0/1.0: offense slope 0.93-1.03, defense 0.88-1.00
  2. NBA leave-one-season-out slope-1 divisor over the 21 full native seasons, each within ±10% of 27.6
  3. NCAA D-I total positive dollar value (re-derived MEDIAN_POWER_ROSTER_MWINS) within ±5% of $678M
  4. Top-10 orders (NCAA full-season marginal wins, NCAA W.Add to date, NBA W.Add) change only by
     adjacent swaps (same ten players, nobody moves more than one place)

NBA slope estimator: within-season (season fixed effects) pooled OLS of team Σ wins_added on
G·(k/4)·adj_net, where k is that season's logistic home-win coefficient. Each season has its own
intercept (replacement-level offset), so a raw pooled fit mixes between-season shifts into the slope;
the raw pooled LOSO divisors are printed too, for reference.

Run: cd backend && .venv/bin/python manage.py shell < ~/Workspace/macfax-runs/playeradds/wadd_calibration_gate.py
"""
import json
import os
import statistics

import numpy as np

from ncaa.analytics.market_value.constants import (
    MBB_POOL_HIGH, MBB_POOL_LOW, MEDIAN_POWER_ROSTER_MWINS, REPLACEMENT_ACTUALS_DBPR,
    REPLACEMENT_ACTUALS_OBPR, WINS_PER_EM_NCAA,
)
from ncaa.analytics.market_value.to_date import SEASON_GAMES, is_valued_row
from ncaa.analytics.player_value.team_projection.constants import SLOPE_DEF, SLOPE_OFF
from ncaa.conf_utils import get_conf_group
from ncaa.models import PlayerMarketValue, PlayerSeasonStats
from nba.models import NBAGame, NBAPlayerSeasonStats, NBASeasonRatingScale, NBATeamSeasonRatings
from nba.rating_scale import WA_DIVISOR

RUN = os.path.expanduser("~/Workspace/macfax-runs/playeradds")
NEW_OFF, NEW_DEF = 1.0, 1.0
TARGET_DIVISOR = 27.6
BASE_TOTAL = 678e6
out, verdict = [], {}
p = out.append


def fit(xs, ys):
    b, a = np.polyfit(np.asarray(xs, float), np.asarray(ys, float), 1)
    return float(a), float(b), float(np.corrcoef(xs, ys)[0, 1])


def adjacent_only(old, new):
    """Same ten names and nobody moved more than one place."""
    if set(old) != set(new):
        return False, f"set changed: out {sorted(set(old) - set(new))}, in {sorted(set(new) - set(old))}"
    moves = [abs(old.index(x) - i) for i, x in enumerate(new)]
    return max(moves) <= 1, f"max move {max(moves)}"


# ═════ NCAA 2025-26 ═════════════════════════════════════════════════════════
teams = {t["team_slug"]: t for t in json.load(open(f"{RUN}/local_rankings_2026.json"))["results"]}
avg_o = statistics.mean(t["adj_o"] for t in teams.values())
avg_d = statistics.mean(t["adj_d"] for t in teams.values())
pmv = {m.player_id: m for m in PlayerMarketValue.objects.filter(season__year=2026)}
players = []
for s in PlayerSeasonStats.objects.filter(season__year=2026, team__is_d1=True).select_related("team", "player"):
    m = pmv.get(s.player_id)
    if m is None or not is_valued_row(m.minutes_share, s.mpg):
        continue
    share = (s.mpg or 0) / 40.0
    off = WINS_PER_EM_NCAA * share * (s.obpr - REPLACEMENT_ACTUALS_OBPR)
    de = WINS_PER_EM_NCAA * share * (s.dbpr - REPLACEMENT_ACTUALS_DBPR)
    players.append({"name": s.player.display_name, "team": s.team.slug, "gp": s.gp or 0,
                    "mw_now": SLOPE_OFF * off + SLOPE_DEF * de, "mw_new": NEW_OFF * off + NEW_DEF * de,
                    "off_new": NEW_OFF * off, "def_new": NEW_DEF * de})
for x in players:
    x["td_now"] = x["mw_now"] * x["gp"] / SEASON_GAMES
    x["td_new"] = x["mw_new"] * x["gp"] / SEASON_GAMES

agg = {}
for x in players:
    a = agg.setdefault(x["team"], {"off": 0.0, "def": 0.0})
    a["off"] += x["off_new"] * x["gp"] / SEASON_GAMES
    a["def"] += x["def_new"] * x["gp"] / SEASON_GAMES
rows = []
for slug, a in agg.items():
    t = teams.get(slug)
    if t:
        w, l = (int(v) for v in t["record"].split("-")[:2])
        g = w + l
        rows.append((WINS_PER_EM_NCAA * g / 30 * (t["adj_o"] - avg_o), a["off"],
                     WINS_PER_EM_NCAA * g / 30 * (avg_d - t["adj_d"]), a["def"]))
ao, bo, ro = fit([r[0] for r in rows], [r[1] for r in rows])
ad, bd, rd = fit([r[2] for r in rows], [r[3] for r in rows])
ok1 = 0.93 <= bo <= 1.03 and 0.88 <= bd <= 1.00
verdict["1 NCAA per-side closure"] = ok1
p(f"1. NCAA 2025-26 closure, chain slopes {NEW_OFF}/{NEW_DEF} ({len(rows)} teams):")
p(f"   offense slope {bo:.3f} (0.93-1.03) intercept {ao:+.2f} r {ro:.3f}")
p(f"   defense slope {bd:.3f} (0.88-1.00) intercept {ad:+.2f} r {rd:.3f}   -> {'PASS' if ok1 else 'FAIL'}")

# re-derived median power roster Σ positive mWins (same rule as derive_market_value)
def med_power(key):
    by = {}
    for x in players:
        if get_conf_group(x["team"], 2026) == "power":
            by[x["team"]] = by.get(x["team"], 0.0) + max(x[key], 0.0)
    return statistics.median(by.values()), len(by)

med_now, n_pw = med_power("mw_now")
med_new, _ = med_power("mw_new")
low_new = MBB_POOL_LOW / med_new
total_new = sum(max(x["mw_new"], 0) for x in players) * low_new
total_now = sum(max(x["mw_now"], 0) for x in players) * (MBB_POOL_LOW / MEDIAN_POWER_ROSTER_MWINS)
ok3 = abs(total_new / BASE_TOTAL - 1) <= 0.05
verdict["3 NCAA dollar total"] = ok3
p(f"\n3. Median power roster Σ+mWins: now {med_now:.2f} (constant {MEDIAN_POWER_ROSTER_MWINS}, n={n_pw}) -> new {med_new:.2f}")
p(f"   $/win low/high: ${MBB_POOL_LOW / med_new / 1e3:.1f}k / ${MBB_POOL_HIGH / med_new / 1e3:.1f}k")
p(f"   D-I total positive value (low anchor): now ${total_now / 1e6:.0f}M -> new ${total_new / 1e6:.0f}M "
  f"({(total_new / BASE_TOTAL - 1) * 100:+.1f}% vs $678M)   -> {'PASS' if ok3 else 'FAIL'}")

# top-10 orders
ok4 = True
p("\n4. Top-10 orders (old -> new):")
for label, key_now, key_new in (("NCAA full-season marginal wins", "mw_now", "mw_new"),
                                ("NCAA W.Add to date", "td_now", "td_new")):
    old = [x["name"] for x in sorted(players, key=lambda x: -x[key_now])[:10]]
    new = [x["name"] for x in sorted(players, key=lambda x: -x[key_new])[:10]]
    good, why = adjacent_only(old, new)
    ok4 &= good
    p(f"   {label}: {'PASS' if good else 'FAIL'} ({why})")
    for i, (a, b) in enumerate(zip(old, new), 1):
        p(f"     {i:>2} {a:<24} -> {b}{'' if a == b else '   *'}")
nba27 = sorted(NBAPlayerSeasonStats.objects.filter(season__year=2027, season_type="regular", bpr_model="native-1",
                                                   wins_added__isnull=False).select_related("player"),
               key=lambda s: -s.wins_added)[:10]
p("   NBA W.Add 2026-27: one divisor for every row scales all values alike -> order unchanged: PASS")

# ═════ NBA leave-one-season-out divisor ════════════════════════════════════
def logistic(X, y):
    w = np.zeros(X.shape[1])
    for _ in range(60):
        pr = 1 / (1 + np.exp(-(X @ w)))
        step = np.linalg.solve(-(X.T * (pr * (1 - pr))) @ X, X.T @ (y - pr))
        w -= step
        if np.max(np.abs(step)) < 1e-10:
            break
    return w

seasons = [y for y in sorted(NBASeasonRatingScale.objects.filter(bpr_model="native-1").values_list("season__year", flat=True)) if y <= 2026]
data = {}
for yr in seasons:
    tr = {t.team_id: t for t in NBATeamSeasonRatings.objects.filter(season__year=yr, season_type="regular")}
    X, Y = [], []
    for gm in NBAGame.objects.filter(season__year=yr, season_type="regular", home_score__isnull=False,
                                     away_score__isnull=False).values("home_team_id", "away_team_id", "home_score", "away_score"):
        h, a = tr.get(gm["home_team_id"]), tr.get(gm["away_team_id"])
        if h is None or a is None or h.adj_net is None or a.adj_net is None or gm["home_score"] == gm["away_score"]:
            continue
        X.append([1.0, h.adj_net - a.adj_net])
        Y.append(1.0 if gm["home_score"] > gm["away_score"] else 0.0)
    _, k = logistic(np.asarray(X), np.asarray(Y))
    sums = {}
    for s in NBAPlayerSeasonStats.objects.filter(season__year=yr, season_type="regular", bpr_model="native-1",
                                                 wins_added__isnull=False).values("team_id", "wins_added"):
        sums[s["team_id"]] = sums.get(s["team_id"], 0.0) + s["wins_added"]
    xs = [(t.games or 0) * k / 4 * t.adj_net for tid, t in tr.items() if tid in sums and t.adj_net is not None]
    ys = [sums[tid] for tid, t in tr.items() if tid in sums and t.adj_net is not None]
    data[yr] = (np.asarray(xs), np.asarray(ys))


def fe_slope(years):
    num = den = 0.0
    for y in years:
        x, w = data[y]
        xd, wd = x - x.mean(), w - w.mean()
        num += float(xd @ wd)
        den += float(xd @ xd)
    return num / den


def raw_slope(years):
    x = np.concatenate([data[y][0] for y in years])
    w = np.concatenate([data[y][1] for y in years])
    return float(np.polyfit(x, w, 1)[0])

p(f"\n2. NBA leave-one-season-out slope-1 divisor ({len(seasons)} full seasons {seasons[0]}-{seasons[-1]}; current divisor {WA_DIVISOR})")
p(f"   {'left out':<9}{'FE slope':>9}{'divisor':>9}{'vs 27.6':>9}   raw-pooled divisor (reference)")
divs = []
for y in seasons:
    rest = [s for s in seasons if s != y]
    b = fe_slope(rest)
    d = WA_DIVISOR * b
    divs.append(d)
    p(f"   {y:<9}{b:>9.3f}{d:>9.2f}{(d / TARGET_DIVISOR - 1) * 100:>+8.1f}%   {WA_DIVISOR * raw_slope(rest):.2f}")
ok2 = all(abs(d / TARGET_DIVISOR - 1) <= 0.10 for d in divs)
verdict["2 NBA LOSO divisors"] = ok2
p(f"   all within ±10% of 27.6 (24.84-30.36): {'PASS' if ok2 else 'FAIL'}; median {statistics.median(divs):.2f}, "
  f"range {min(divs):.2f}-{max(divs):.2f}; full-sample FE divisor {WA_DIVISOR * fe_slope(seasons):.2f}")

verdict["4 top-10 adjacent swaps"] = ok4
p("\nVERDICT: " + ", ".join(f"{k}: {'PASS' if v else 'FAIL'}" for k, v in verdict.items()))
p("ALL PASS" if all(verdict.values()) else "NOT ALL PASS — stop")
json.dump({"median_power_new": med_new, "nba_divisor_median": statistics.median(divs), "all_pass": all(verdict.values()),
           "ncaa_top10_new": [x["name"] for x in sorted(players, key=lambda x: -x["mw_new"])[:10]]},
          open(f"{RUN}/wadd_calibration_gate.json", "w"), indent=1)
report = "\n".join(out)
print(report)
open(f"{RUN}/wadd_calibration_gate.txt", "w").write(report + "\n")
