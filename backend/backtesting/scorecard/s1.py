"""
Scorecard S1: MacFax NCAA metrics against external benchmarks. Read-only on the database; outputs go outside the
repo, and only summaries (no Torvik values) are copied into docs/model_status/evidence/.

  (1) AdjEM vs Torvik: the 1b-3 walk-forward games and per-game model margins (games_tuned.npz), against Torvik's
      as-of daily ratings (file dated D-1 for a game on D), with the same forecast formula. HCA and sigma are
      fitted per forecaster per leave-one-season-out fold; the shared as-of HCA of 1b-3 is reported as a check.
  (2) Team Four Factor Index weights (0.47/0.24/0.21/0.08) vs Dean Oliver's 0.40/0.25/0.20/0.15, on the same games:
      as-of raw four-factor margins through D-1, z-scored across D-I that day, weighted; margin = beta * index
      difference + HCA, both fitted per fold; sigma per forecaster per fold.
  (3) WAB vs Torvik WAB, 2019-2026: agreement at season's end and at Selection Sunday; at-large prediction
      (top N of the at-large pool, N = that season's at-large count) against the committee's seed list.
"""

from __future__ import annotations

import csv
import math
from datetime import date
from pathlib import Path

import numpy as np
from scipy.stats import norm, pearsonr, spearmanr

from backtesting.scorecard import torvik as tv
from backtesting.walkforward import data as wd
from backtesting.walkforward.run import ALL_SEASONS, APART, COUNTED, neutral_forecast

CLIP = 1e-15
MONTHS = ((11, "Nov"), (12, "Dec"), (1, "Jan"), (2, "Feb"), (3, "Mar"), (4, "Apr"))
W_OURS = (0.47, 0.24, 0.21, 0.08)          # ncaa.constants.FOUR_FACTOR_WEIGHTS (efg, tov, reb, ftr)
W_OLIVER = (0.40, 0.25, 0.20, 0.15)
WAB_SEASONS = (2019, 2020, 2021, 2022, 2023, 2024, 2025, 2026)
COMMITTEE = Path(__file__).resolve().parents[2] / "ncaa" / "data" / "committee"


# ── shared statistics ─────────────────────────────────────────────────────────────────────────────────────────

def losses(margin, p, act) -> dict:
    y = (act > 0).astype(float)
    pc = np.clip(p, CLIP, 1 - CLIP)
    return {"abs": np.abs(margin - act), "sq": (margin - act) ** 2, "err": margin - act,
            "su": np.where(margin == 0, 0.5, ((margin > 0) == (act > 0)).astype(float)),
            "brier": (p - y) ** 2, "logloss": -(y * np.log(pc) + (1 - y) * np.log(1 - pc))}


def summarise(margin, p, act) -> dict:
    if not len(act):
        return {"n": 0}
    L = losses(margin, p, act)
    return {"n": int(len(act)), "mae": float(L["abs"].mean()), "rmse": float(math.sqrt(L["sq"].mean())),
            "bias": float(L["err"].mean()), "su": float(L["su"].mean()), "brier": float(L["brier"].mean()),
            "logloss": float(L["logloss"].mean())}


def paired(per_season: list[tuple[int, np.ndarray]]) -> dict:
    """per_season: (season, per-game loss difference A - B). Pooled delta, paired game SE, season-block SE
    (cluster-robust, seasons as clusters; as the N1 pre-registration defines it), season wins for A."""
    per = [(y, d) for y, d in per_season if len(d)]
    if not per:
        return {"n": 0}
    allv = np.concatenate([d for _, d in per])
    N, delta = len(allv), float(allv.mean())
    G = len(per)
    se_block = (math.sqrt(G / (G - 1)) * math.sqrt(sum(len(d) ** 2 * (d.mean() - delta) ** 2 for _, d in per)) / N
                if G > 1 else math.nan)
    return {"n": N, "delta": delta, "se_game": float(allv.std(ddof=1) / math.sqrt(N)), "se_block": float(se_block),
            "season_wins": sum(1 for _, d in per if d.mean() < 0), "of": G,
            "seasons": [{"season": y, "n": len(d), "delta": float(d.mean()),
                         "se": float(d.std(ddof=1) / math.sqrt(len(d))) if len(d) > 1 else math.nan}
                        for y, d in per]}


def train_seasons(y: int) -> list[int]:
    return [t for t in COUNTED if t != y]


def months_of(ords: np.ndarray) -> np.ndarray:
    return np.array([date.fromordinal(int(d)).month for d in ords])


# ── (1) AdjEM vs Torvik ──────────────────────────────────────────────────────────────────────────────────────

def all_games_through(y: int, ids: list[int], days: np.ndarray) -> np.ndarray:
    """(len(days), teams): each D-I team's final, played games (any opponent) dated on or before each day."""
    from django.db.models import Q
    from ncaa.models import Game
    from ncaa.utils.played_games import played_games_q
    index = {t: i for i, t in enumerate(ids)}
    rows = Game.objects.filter(Q(season_year=y, status="final", home_score__isnull=False) & played_games_q()
                               ).values_list("game_date", "home_team_id", "away_team_id")
    per_day = {}
    for d, h, a in rows:
        for t in (h, a):
            if t in index:
                per_day.setdefault(d.toordinal(), []).append(index[t])
    out = np.zeros((len(days), len(ids)))
    for k, d in enumerate(days):
        for dd, tl in per_day.items():
            if dd <= d:
                np.add.at(out[k], tl, 1)
    return out


def record_check(y: int, ids: list[int], ts, used: np.ndarray) -> dict:
    """Torvik's W+L in each file used against our final, played games dated on or before that file's date.
    excess = Torvik - ours (all opponents). Games our DB lacks (non-D-I opponents, real games stored 0-0) give a
    positive excess that persists; a file that knew later games would give an excess that later falls back as our
    count catches up. `excess_falls` is the share of (team, consecutive file) steps where the excess drops."""
    if not len(used):
        return {"team_days": 0}
    days = ts.dates[used]
    ours = all_games_through(y, ids, days)
    tg = ts.games[used]
    ok = ~np.isnan(tg)
    ex = tg - ours
    steps = ok[1:] & ok[:-1]
    falls = (ex[1:] < ex[:-1]) & steps
    return {"team_days": int(ok.sum()), "equal": float((ex[ok] == 0).mean()),
            "torvik_more": float((ex[ok] > 0).mean()), "torvik_more_by_2plus": float((ex[ok] >= 2).mean()),
            "torvik_fewer": float((ex[ok] < 0).mean()),
            "excess_falls": float(falls.sum() / max(steps.sum(), 1)), "steps": int(steps.sum())}


def load_adjem_season(y: int, run_dir: Path, cache_dir: Path, z) -> dict:
    ids = wd.d1_team_set(y)
    ev = wd.load_eval_games(y, ids)
    act = ev.home_score - ev.away_score
    if len(act) != len(z[f"{y}_actual"]) or not np.array_equal(act, z[f"{y}_actual"]):
        raise SystemExit(f"{y}: the walk-forward games differ from games_tuned.npz (DB changed since 1b-3?)")
    ts = tv.load_season(cache_dir, y, ids)
    h, a = ev.home, ev.away
    tor = np.full(len(act), np.nan)
    file_idx = np.full(len(act), -1)
    for day in np.unique(ev.date):
        k = tv.file_for_day(ts, int(day))
        if k is None:
            continue
        g = ev.date == day
        O, D, T = ts.values["adjoe"][k], ts.values["adjde"][k], ts.values["adjt"][k]
        m0, _ = neutral_forecast(O[h[g]], D[h[g]], T[h[g]], O[a[g]], D[a[g]], T[a[g]], ts.avg_eff[k])
        tor[g] = m0
        file_idx[g] = k
    rec = record_check(y, ids, ts, np.unique(file_idx[file_idx >= 0]))
    hca = z[f"{y}_hca"]
    return {"year": y, "act": act, "home": ~ev.neutral, "date": ev.date, "month": months_of(ev.date),
            "m0": {"model": z[f"{y}_model"] - hca, "torvik": tor}, "hca_asof": hca,
            "model_published": z[f"{y}_model"], "model_published_p": z[f"{y}_model_p"],
            "covered": ~np.isnan(tor),
            "coverage": {"games": int(len(act)), "covered": int((~np.isnan(tor)).sum()),
                         "first_file": date.fromordinal(int(ts.dates[0])).isoformat(),
                         "last_file": date.fromordinal(int(ts.dates[-1])).isoformat(),
                         "files": int(len(ts.dates)),
                         "torvik_names_not_in_our_d1": len(ts.unmatched_torvik),
                         "our_d1_teams_not_in_torvik": len(ts.unmatched_ours)},
            "record_check": rec, "ids": ids, "ev": ev}


def fit_hca_sigma(seasons: list[dict], f: str, treatment: str, mask_key: str = "covered") -> tuple[float, float]:
    res, home = [], []
    for s in seasons:
        m = s[mask_key]
        r = s["act"][m] - s["m0"][f][m]
        if treatment == "asof":
            r = r - s["hca_asof"][m]
        res.append(r)
        home.append(s["home"][m])
    r, hm = np.concatenate(res), np.concatenate(home)
    if treatment == "asof":
        return math.nan, float(np.std(r, ddof=1))
    H = float(r[hm].sum() / hm.sum())
    return H, float(np.std(r - H * hm, ddof=1))


def adjem_records(S: dict, forecasters=("model", "torvik"), treatment: str = "fit") -> dict:
    """season -> forecaster -> (margin, p) on covered games, constants fitted on the fold's training seasons."""
    out, consts = {}, {}
    for y, s in S.items():
        train = [S[t] for t in train_seasons(y)]
        m = s["covered"]
        out[y], consts[y] = {}, {}
        for f in forecasters:
            H, sig = fit_hca_sigma(train, f, treatment)
            hca = s["hca_asof"][m] if treatment == "asof" else H * s["home"][m]
            margin = s["m0"][f][m] + hca
            out[y][f] = (margin, norm.cdf(margin / sig))
            consts[y][f] = {"hca": H, "sigma": sig}
    return {"recs": out, "consts": consts}


def adjem_tables(S: dict, R: dict, forecasters=("model", "torvik"), a="model", b="torvik") -> dict:
    recs = R["recs"]
    per = []
    for y in ALL_SEASONS:
        act = S[y]["act"][S[y]["covered"]]
        row = {"season": y, "counted": y in COUNTED, **{f: summarise(*recs[y][f], act) for f in forecasters}}
        la, lb = losses(*recs[y][a], act), losses(*recs[y][b], act)
        row["d_mae"] = paired([(y, la["abs"] - lb["abs"])])
        row["d_brier"] = paired([(y, la["brier"] - lb["brier"])])
        row["consts"] = R["consts"][y]
        per.append(row)
    pooled = {}
    acts = np.concatenate([S[y]["act"][S[y]["covered"]] for y in COUNTED])
    for f in forecasters:
        pooled[f] = summarise(np.concatenate([recs[y][f][0] for y in COUNTED]),
                              np.concatenate([recs[y][f][1] for y in COUNTED]), acts)
    dm, db = [], []
    for y in COUNTED:
        act = S[y]["act"][S[y]["covered"]]
        la, lb = losses(*recs[y][a], act), losses(*recs[y][b], act)
        dm.append((y, la["abs"] - lb["abs"]))
        db.append((y, la["brier"] - lb["brier"]))
    pooled["d_mae"], pooled["d_brier"] = paired(dm), paired(db)
    month = []
    for mo, name in MONTHS:
        row = {"month": name}
        parts = {f: ([], [], []) for f in forecasters}
        for y in COUNTED:
            k = S[y]["month"][S[y]["covered"]] == mo
            act = S[y]["act"][S[y]["covered"]][k]
            for f in forecasters:
                parts[f][0].append(recs[y][f][0][k]); parts[f][1].append(recs[y][f][1][k]); parts[f][2].append(act)
        for f in forecasters:
            row[f] = summarise(*(np.concatenate(v) for v in parts[f]))
        dd = [(y, np.abs(recs[y][a][0] - S[y]["act"][S[y]["covered"]]) - np.abs(recs[y][b][0] - S[y]["act"][S[y]["covered"]]))
              for y in COUNTED]
        dd = [(y, d[S[y]["month"][S[y]["covered"]] == mo]) for y, d in dd]
        row["d_mae"] = {k: v for k, v in paired(dd).items() if k != "seasons"}
        month.append(row)
    return {"per_season": per, "pooled": pooled, "by_month": month}


# ── (2) Four Factor Index weights ────────────────────────────────────────────────────────────────────────────

BOX = ("fgm", "fg3m", "fga", "fta", "oreb", "dreb", "tov")


def four_factor_asof(y: int, ids: list[int], ev) -> tuple[np.ndarray, np.ndarray]:
    """Per eval game: (z_home - z_away) for (eFG margin, TOV edge, REB edge, FTR margin), each z-scored across
    D-I teams with a both-box game through D-1 (population SD, as compute_four_factor_index), and a mask of games
    where both teams have one. Margins follow compute_team_metrics, over games where both teams have a box."""
    from django.db.models import Q
    from ncaa.models import Season, TeamGameStats
    from ncaa.utils.d1 import d1_q
    from ncaa.utils.played_games import played_games_q
    season = Season.objects.get(year=y)
    index = {t: i for i, t in enumerate(ids)}
    q = (Q(game__season_year=y, game__status="final") & d1_q(season, "team") & d1_q(season, "opponent")
         & played_games_q("game__"))
    rows = list(TeamGameStats.objects.filter(q).values_list("game_id", "team_id", "opponent_id", "game__game_date",
                                                            *BOX))
    by = {(r[0], r[1]): r for r in rows}
    days = np.unique(ev.date)
    all_days = np.unique(np.concatenate([days, np.array([r[3].toordinal() for r in rows], np.int64)]))
    pos = {d: i for i, d in enumerate(all_days)}
    nb = len(BOX)
    agg = np.zeros((len(all_days), len(ids), 2 * nb + 1))
    for r in rows:
        o = by.get((r[0], r[2]))
        if o is None or r[1] not in index:
            continue
        t, ov = np.array(r[4:], float), np.array(o[4:], float)
        if t[2] <= 0 or ov[2] <= 0:          # both teams need a box
            continue
        agg[pos[r[3].toordinal()], index[r[1]]] += np.concatenate([t, ov, [1.0]])
    cum = np.cumsum(agg, axis=0)
    zd = np.full((len(ev.game), 4), np.nan)
    for d in days:
        p = pos[d]
        if p == 0:
            continue
        c = cum[p - 1]
        fgm, fg3m, fga, fta, oreb, dreb, tov = (c[:, i] for i in range(nb))
        ofgm, ofg3m, ofga, ofta, ooreb, odreb, otov = (c[:, nb + i] for i in range(nb))
        n = c[:, 2 * nb]
        with np.errstate(divide="ignore", invalid="ignore"):
            poss = fga - oreb + tov + 0.44 * fta
            oposs = ofga - ooreb + otov + 0.44 * ofta
            efg = 100 * ((fgm + 0.5 * fg3m) / fga - (ofgm + 0.5 * ofg3m) / ofga)
            tovm = 100 * (otov / oposs - tov / poss)
            reb = 100 * (oreb / (oreb + odreb) - ooreb / (ooreb + dreb))
            ftr = 100 * (fta / fga - ofta / ofga)
        F = np.stack([efg, tovm, reb, ftr], axis=1)
        ok = (n > 0) & np.all(np.isfinite(F), axis=1)
        if ok.sum() < 30:
            continue
        mu, sd = F[ok].mean(axis=0), F[ok].std(axis=0)
        Z = np.where(ok[:, None], (F - mu) / np.where(sd > 0, sd, 1), np.nan)
        g = ev.date == d
        zd[g] = Z[ev.home[g]] - Z[ev.away[g]]
    return zd, ~np.isnan(zd).any(axis=1)


def ffi_records(S: dict) -> dict:
    """Held-out forecasts on the games both teams have four-factor data for. Linear in the neutral part:
    ours / oliver: margin = beta * (w . zdiff) + H * home; fitted: margin = b . zdiff + H * home; adjem: model's
    neutral margin + H * home. All coefficients and sigma fitted on the fold's training seasons."""
    def design(s, f):
        m = s["ffi_ok"]
        Zd = s["zd"][m]
        hm = s["home"][m].astype(float)[:, None]
        if f == "ours":
            X = np.hstack([Zd @ np.array(W_OURS)[:, None], hm])
        elif f == "oliver":
            X = np.hstack([Zd @ np.array(W_OLIVER)[:, None], hm])
        elif f == "fitted":
            X = np.hstack([Zd, hm])
        else:   # adjem: offset the model's neutral margin, fit H only
            X = hm
        off = s["m0"]["model"][m] if f == "adjem" else np.zeros(m.sum())
        return X, off, s["act"][m]

    recs, coefs = {}, {}
    for y, s in S.items():
        recs[y], coefs[y] = {}, {}
        for f in ("ours", "oliver", "fitted", "adjem"):
            Xs, ys = [], []
            for t in train_seasons(y):
                X, off, act = design(S[t], f)
                Xs.append(X); ys.append(act - off)
            X, Y = np.vstack(Xs), np.concatenate(ys)
            b, *_ = np.linalg.lstsq(X, Y, rcond=None)
            sig = float(np.std(Y - X @ b, ddof=X.shape[1]))
            Xh, offh, _ = design(s, f)
            margin = Xh @ b + offh
            recs[y][f] = (margin, norm.cdf(margin / sig))
            coefs[y][f] = {"coef": [float(v) for v in b], "sigma": sig}
    return {"recs": recs, "consts": coefs}


# ── (3) WAB ──────────────────────────────────────────────────────────────────────────────────────────────────

def read_committee(name: str) -> list[dict]:
    with open(COMMITTEE / name) as fh:
        return list(csv.DictReader(fh))


def stored_wab(y: int, pre: bool) -> dict[int, float]:
    from ncaa.models import TeamSeasonRatings
    return {t: w for t, w in TeamSeasonRatings.all_objects.filter(
        season__year=y, is_pre_tournament=pre, wab__isnull=False).values_list("team_id", "wab")}


def agreement(a: dict[int, float], b: dict[int, float]) -> dict:
    ks = sorted(set(a) & set(b))
    x, y = np.array([a[k] for k in ks]), np.array([b[k] for k in ks])
    ra = {k: i for i, k in enumerate(sorted(ks, key=lambda k: (-a[k], k)))}
    rb = {k: i for i, k in enumerate(sorted(ks, key=lambda k: (-b[k], k)))}
    top = lambda r, n: {k for k, i in r.items() if i < n}  # noqa: E731
    top60 = top(ra, 60) | top(rb, 60)
    return {"n": len(ks), "pearson": float(pearsonr(x, y)[0]), "spearman": float(spearmanr(x, y)[0]),
            "mean_abs_diff": float(np.abs(x - y).mean()), "mean_diff_ours_minus_torvik": float((x - y).mean()),
            "sd_ratio_ours_over_torvik": float(x.std() / y.std()),
            "top25_overlap": len(top(ra, 25) & top(rb, 25)), "top50_overlap": len(top(ra, 50) & top(rb, 50)),
            "top68_overlap": len(top(ra, 68) & top(rb, 68)),
            "rank_mad_top60_either": float(np.mean([abs(ra[k] - rb[k]) for k in top60]))}


def at_large(y: int, metrics: dict[str, dict[int, float]], d1: set[int]) -> dict:
    seeds = [r for r in read_committee("seed_lists.csv") if int(r["season"]) == y]
    if not seeds:
        return {"season": y, "tournament": False}
    auto = {int(r["team_id"]) for r in seeds if r["auto_bid"] == "1"}
    picked = {int(r["team_id"]) for r in seeds if r["auto_bid"] == "0"}
    inel = {int(r["team_id"]) for r in read_committee("ineligible.csv") if int(r["season"]) == y}
    pool = d1 - auto - inel
    out = {"season": y, "tournament": True, "pool": len(pool), "at_large": len(picked),
           "at_large_outside_pool": sorted(picked - pool)}
    for name, vals in metrics.items():
        have = [t for t in pool if t in vals]
        order = sorted(have, key=lambda t: (-vals[t], t))
        pred = set(order[:len(picked)])
        pos = [i for i, t in enumerate(order) if t in picked]
        neg = len(have) - len(pos)
        # AUC: share of (selected, not selected) pairs where the selected team ranks higher
        auc = (sum(neg - (i - k) for k, i in enumerate(pos)) / (len(pos) * neg)) if pos and neg else None
        out[name] = {"covered": len(have), "missing_selected": len(picked - set(have)),
                     "hits": len(pred & picked), "auc": auc,
                     "lowest_selected_rank": (max(pos) + 1) if pos else None}
    return out


def wab_part(cache_dir: Path) -> dict:
    from ncaa.models import Season
    net = {}
    for r in read_committee("net_selection_sunday.csv"):
        if r["net_rank"]:
            net.setdefault(int(r["season"]), {})[int(r["team_id"])] = -float(r["net_rank"])   # higher = better
    rows = []
    for y in WAB_SEASONS:
        ids = wd.d1_team_set(y)
        ts = tv.load_season(cache_dir, y, ids)
        ss = Season.objects.get(year=y).selection_sunday_date
        k_ss = tv.file_on_or_before(ts, ss.toordinal())
        ev = wd.load_eval_games(y, ids)
        k_end = tv.file_on_or_before(ts, int(ev.date.max()))
        tw = lambda k: {t: float(v) for t, v in zip(ids, ts.values["wab"][k]) if not np.isnan(v)}  # noqa: E731
        t_end, t_ss = tw(k_end), tw(k_ss)
        o_end, o_pre = stored_wab(y, pre=False), stored_wab(y, pre=True)
        # record check at Selection Sunday and at the final file
        rc = record_check(y, ids, ts, np.array([k_ss, k_end]))
        row = {"season": y, "selection_sunday": ss.isoformat(),
               "torvik_ss_file": date.fromordinal(int(ts.dates[k_ss])).isoformat(),
               "torvik_last_file": date.fromordinal(int(ts.dates[k_end])).isoformat(),
               "final": agreement(o_end, t_end), "selection_sunday_agreement": agreement(o_pre, t_ss),
               "record_check": rc,
               "at_large": at_large(y, {"ours_wab": o_pre, "torvik_wab": t_ss, "net": net.get(y, {})}, set(ids))}
        rows.append(row)
    tour = [r["at_large"] for r in rows if r["at_large"]["tournament"]]
    pooled = {}
    for name in ("ours_wab", "torvik_wab", "net"):
        got = [t for t in tour if t[name]["covered"]]
        pooled[name] = {"seasons": len(got), "hits": sum(t[name]["hits"] for t in got),
                        "of": sum(t["at_large"] for t in got),
                        "mean_auc": float(np.mean([t[name]["auc"] for t in got])) if got else None}
    diff = [t["ours_wab"]["hits"] - t["torvik_wab"]["hits"] for t in tour]
    pooled["ours_minus_torvik_hits_by_season"] = diff
    return {"seasons": rows, "pooled": pooled}
