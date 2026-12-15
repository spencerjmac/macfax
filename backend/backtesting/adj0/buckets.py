"""
ADJ-0 check 3: MacFax as-of AdjEM, Barttorvik as-of AdjEM and last season's final rating on the same games,
2014-2026, by games played, by month and by predicted-margin bucket. Read-only on the database.

Games, per-game model margins and last-season margins are the 1b-3 walk-forward's (games_tuned.npz: the tuned run
at 3a5f082, constants chosen in leave-one-season-out folds). Torvik margins are S1's: his as-of daily file dated
D-1 for a game on D, put through the same forecast formula. For each forecaster the neutral-site margin is taken
from its own ratings, and HCA and sigma are fitted on the fold's training seasons (the 12 counted seasons less the
held-out one; 2021 and 2012-13 use all 12), exactly as S1 (1) does, so the three are compared on one footing.
Games are those all three forecasters cover.

Bias is favourite-side: sign(predicted margin) x (predicted - actual), so positive means the forecast overstates
the favourite's margin (too confident) and negative means it understates it.
"""

from __future__ import annotations

import math
from datetime import date

import numpy as np
from scipy.stats import norm

from backtesting.scorecard import s1
from backtesting.scorecard.s1 import losses, paired, summarise, train_seasons
from backtesting.walkforward import data as wd
from backtesting.walkforward.run import ALL_SEASONS, COUNTED

SEASONS = tuple(y for y in ALL_SEASONS if y >= 2014)     # 2014-2026, 2021 included
FORECASTERS = ("model", "torvik", "last")
GP_BINS = ((0, 0, "0"), (1, 3, "1-3"), (4, 6, "4-6"), (7, 10, "7-10"), (11, 15, "11-15"), (16, 20, "16-20"),
           (21, 999, "21+"))
MARGIN_BINS = ((0, 5, "0-5"), (5, 10, "5-10"), (10, 15, "10-15"), (15, 20, "15-20"), (20, 25, "20-25"),
               (25, 1e9, "25+"))


def games_before(year: int, ids: list[int], ev, d1_only: bool) -> np.ndarray:
    """Per eval game: the number of games each team has played (final, played, dated before the game), as
    (home, away). d1_only counts D-I v D-I games only, the games the solve uses."""
    from django.db.models import Q
    from ncaa.models import Game, Season
    from ncaa.utils.d1 import d1_q
    from ncaa.utils.played_games import played_games_q
    index = {t: i for i, t in enumerate(ids)}
    q = Q(season_year=year, status="final", home_score__isnull=False) & played_games_q()
    if d1_only:
        s = Season.objects.get(year=year)
        q &= d1_q(s, "home_team") & d1_q(s, "away_team")
    rows = Game.objects.filter(q).values_list("game_date", "home_team_id", "away_team_id")
    d0 = int(ev.date.min()) - 200
    d1 = int(ev.date.max()) + 1
    cnt = np.zeros((d1 - d0 + 1, len(ids)))
    for d, h, a in rows:
        o = d.toordinal() - d0
        if 0 <= o < len(cnt):
            for t in (h, a):
                if t in index:
                    cnt[o, index[t]] += 1
    cum = np.cumsum(cnt, axis=0)
    # games dated strictly before the day: cumulative at day - 1 (days before d0 hold none of the window's games;
    # the season's first game is after d0 for every season)
    before = np.vstack([np.zeros((1, len(ids))), cum[:-1]])
    pos = (ev.date - d0).astype(int)
    return np.stack([before[pos, ev.home], before[pos, ev.away]], axis=1)


def load_all(run_dir, torvik_dir, log=print) -> dict:
    """Per season: actuals, neutral margins of the three forecasters, home flag, month, games played."""
    z = np.load(run_dir / "games_tuned.npz")
    S = {}
    for y in SEASONS:
        s = s1.load_adjem_season(y, run_dir, torvik_dir, z)
        hca = s["hca_asof"]
        last = z[f"{y}_last"] - hca
        s["m0"]["last"] = last
        common = s["covered"] & ~np.isnan(last) & ~np.isnan(s["m0"]["model"])
        s["covered_torvik"] = s["covered"].copy()
        s["covered"] = common
        ids, ev = s["ids"], s["ev"]
        s["gp_all"] = games_before(y, ids, ev, d1_only=False)
        s["gp_d1"] = games_before(y, ids, ev, d1_only=True)
        S[y] = s
        log(f"{y}: {len(s['act'])} games, {int(common.sum())} covered by all three "
            f"(torvik {int(s['covered_torvik'].sum())}, last {int((~np.isnan(last)).sum())})")
    return S


def fit_records(S: dict) -> dict:
    """season -> forecaster -> (margin, p) on the common games, HCA and sigma fitted per forecaster per fold."""
    out, consts = {}, {}
    for y, s in S.items():
        train = [S[t] for t in train_seasons(y)]
        m = s["covered"]
        out[y], consts[y] = {}, {}
        for f in FORECASTERS:
            H, sig = s1.fit_hca_sigma(train, f, "fit")
            margin = s["m0"][f][m] + H * s["home"][m]
            out[y][f] = (margin, norm.cdf(margin / sig))
            consts[y][f] = {"hca": H, "sigma": sig}
    return {"recs": out, "consts": consts}


def _pool(S, R, years, select):
    """Concatenate, over years, each forecaster's (margin, p), the actual margin and the per-year index masks
    chosen by select(season_dict, mask-of-common-games) -> boolean over the common games."""
    parts = {f: ([], []) for f in FORECASTERS}
    act, yrs = [], []
    for y in years:
        s = S[y]
        k = select(s)[s["covered"]] if select else np.ones(s["covered"].sum(), bool)
        for f in FORECASTERS:
            parts[f][0].append(R["recs"][y][f][0][k])
            parts[f][1].append(R["recs"][y][f][1][k])
        act.append(s["act"][s["covered"]][k])
        yrs.append(np.full(int(k.sum()), y))
    return ({f: (np.concatenate(v[0]), np.concatenate(v[1])) for f, v in parts.items()},
            np.concatenate(act), np.concatenate(yrs))


def _row(recs, act, yrs) -> dict:
    row = {"n": int(len(act))}
    if not len(act):
        return row
    for f in FORECASTERS:
        row[f] = summarise(*recs[f], act)
    L = {f: losses(*recs[f], act) for f in FORECASTERS}
    for a, b in (("model", "torvik"), ("model", "last"), ("torvik", "last")):
        for key in ("abs", "brier"):
            d = L[a][key] - L[b][key]
            per = [(y, d[yrs == y]) for y in sorted(set(yrs.tolist()))]
            p = paired(per)
            row[f"d_{key}_{a}_{b}"] = {"delta": p["delta"], "se_game": p["se_game"], "se_block": p["se_block"],
                                       "season_wins": p["season_wins"], "of": p["of"]}
    return row


def by_bins(S, R, years, key: str, bins) -> list[dict]:
    """key: 'gp_all' / 'gp_d1' (min of the two teams' games played) or 'month' (bins are (month, month, name))."""
    out = []
    for lo, hi, name in bins:
        def sel(s, lo=lo, hi=hi):
            v = s["month"] if key == "month" else s[key].min(axis=1)
            return (v >= lo) & (v <= hi)
        recs, act, yrs = _pool(S, R, years, sel)
        out.append({"bin": name, **_row(recs, act, yrs)})
    return out


def by_margin(S, R, years) -> list[dict]:
    """Each forecaster bucketed by its own predicted margin; MAE and favourite-side bias per bucket."""
    recs, act, yrs = _pool(S, R, years, None)
    out = []
    for lo, hi, name in MARGIN_BINS:
        row = {"bin": name}
        for f in FORECASTERS:
            m, p = recs[f]
            k = (np.abs(m) >= lo) & (np.abs(m) < hi)
            a = act[k]
            fav_bias = np.sign(m[k]) * (m[k] - a)
            # favourite wins: the forecast favourite's side won; observed rate against mean forecast probability
            fav_p = np.where(m[k] >= 0, p[k], 1 - p[k])
            fav_won = np.where(m[k] >= 0, a > 0, a < 0).astype(float)
            row[f] = {"n": int(k.sum()), "mae": float(np.abs(m[k] - a).mean()) if k.any() else None,
                      "bias_fav": float(fav_bias.mean()) if k.any() else None,
                      "mean_abs_pred": float(np.abs(m[k]).mean()) if k.any() else None,
                      "mean_abs_actual_fav": float((np.sign(m[k]) * a).mean()) if k.any() else None,
                      "fav_win_forecast": float(fav_p.mean()) if k.any() else None,
                      "fav_win_observed": float(fav_won.mean()) if k.any() else None}
        out.append(row)
    return out


def run(run_dir, torvik_dir, log=print) -> dict:
    S = load_all(run_dir, torvik_dir, log)
    R = fit_records(S)
    res = {"seasons": list(SEASONS), "counted": list(COUNTED),
           "consts": {y: R["consts"][y] for y in SEASONS},
           "coverage": {y: {"games": int(len(S[y]["act"])), "all_three": int(S[y]["covered"].sum()),
                            "torvik": int(S[y]["covered_torvik"].sum())} for y in SEASONS}}
    for label, years in (("all13", SEASONS), ("counted12", COUNTED)):
        recs, act, yrs = _pool(S, R, years, None)
        res[label] = {"pooled": _row(recs, act, yrs),
                      "by_gp": by_bins(S, R, years, "gp_all", GP_BINS),
                      "by_gp_d1": by_bins(S, R, years, "gp_d1", GP_BINS),
                      "by_month": by_bins(S, R, years, "month",
                                          [(m, m, n) for m, n in s1.MONTHS]),
                      "by_margin": by_margin(S, R, years)}
    res["per_season"] = []
    for y in SEASONS:
        recs, act, yrs = _pool(S, R, (y,), None)
        res["per_season"].append({"season": y, **_row(recs, act, yrs)})
    # games-played bin by month: how much of each bin is early season, so the two cuts are read together
    cross = {}
    for lo, hi, name in GP_BINS:
        cross[name] = {}
        for mo, mn in s1.MONTHS:
            n = 0
            for y in SEASONS:
                s = S[y]
                gp = s["gp_all"].min(axis=1)[s["covered"]]
                n += int(((gp >= lo) & (gp <= hi) & (s["month"][s["covered"]] == mo)).sum())
            cross[name][mn] = n
    res["gp_by_month_counts"] = cross
    return res
