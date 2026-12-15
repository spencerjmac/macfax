"""
S4 scorecard: NBA team metrics. Local DB read-only.

(1) Adjusted Net and the matchup forecast, weekly walk-forward 2005-2026 on the games and method of the
    2026-11-28 centring follow-up (macfax-runs/nba-centering/followup/walkforward.py): a snapshot 21 days after
    opening night, then weekly; ratings from counted regular-season games dated before the cutoff predict the next
    7 days through api.matchup_engine.forecast_game (the function the NBA matchup view calls); HCA = previous
    season's mean home margin; sigma 12; no OLS scale. Against home court only, raw net rating, last season's
    rating and FiveThirtyEight's pregame Elo (GitHub nbaallelo.csv, seasons through 2015).
(2) Four Factor Index vs Dean Oliver's 40/25/20/15 weights, held-out margins on the same games.
(3) Crystal Ball: leave-one-champion-out on the 10 criteria against same-size record and net-rating rules.
"""
from __future__ import annotations

import csv
import math
import statistics as st
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
from scipy.stats import norm

from backtesting.scorecard.s1 import paired, summarise

SEASONS = list(range(2005, 2027))
ELO_SEASONS = list(range(2005, 2016))          # nbaallelo.csv ends with the 2014-15 season
FFI_WEIGHTS_SPLIT = ("2005-2015", "2016-2026")  # the site's weights were derived on 2016-2026
SIGMA_DEFAULT = 12.0
W_OLIVER = (0.40, 0.25, 0.20, 0.15)
CLIP = 1e-15


# ── Season data and ratings ──────────────────────────────────────────────────────────────────────────────────────

def season_rows(year: int) -> list[dict]:
    """One dict per team-game (counted regular season, poss > 0), as the follow-up builds them, plus the box
    totals the Four Factor Index uses."""
    from nba.models import NBASeason, NBATeamGameStats
    from services.ratings_engine import GameRecord
    season = NBASeason.objects.get(year=year)
    stats = list(NBATeamGameStats.objects.filter(
        game__season=season, game__counts_toward_regular_season=True, poss__isnull=False, poss__gt=0,
    ).select_related("game"))
    by_game = defaultdict(dict)
    for s in stats:
        by_game[s.game_id][s.team_id] = s
    rows = []
    for s in stats:
        opp = next((o for t, o in by_game[s.game_id].items() if t != s.team_id), None)
        if opp is None or s.raw_ortg is None or s.raw_drtg is None or s.pts is None or opp.pts is None:
            continue
        g = s.game
        box = lambda t: (t.fgm or 0, t.fg3m or 0, t.fga or 0, t.fta or 0, t.oreb or 0, t.dreb or 0,  # noqa: E731
                         t.tov or 0)
        rows.append(dict(
            date=g.date, gid=s.game_id, team=s.team_id, opp=opp.team_id, pts=s.pts, opp_pts=opp.pts,
            box=box(s), obox=box(opp),
            rec=GameRecord(team_id=s.team_id, opp_id=opp.team_id, raw_ortg=s.raw_ortg, raw_drtg=s.raw_drtg,
                           poss=s.poss, is_home=s.is_home,
                           rest_days=g.rest_days_home if s.is_home else g.rest_days_away,
                           is_b2b=g.home_b2b if s.is_home else g.away_b2b, counts_toward_ratings=True)))
    return rows


def engine_config():
    from nba.ratings_config import NBA_RATINGS_CONFIG as C
    from services.ratings_engine import RatingsConfig
    return RatingsConfig(iterations=C["iterations"], convergence_threshold=C["convergence_threshold"],
                         prior_games=C["prior_games"], prior_ortg=C["prior_ortg"], prior_drtg=C["prior_drtg"],
                         home_court_adj=C["home_court_adj"], rest_adj_per_day=C["rest_adj_per_day"],
                         b2b_penalty=C["b2b_penalty"])


def pp100(rows: list[dict]) -> float:
    return 100 * sum(r["pts"] for r in rows) / sum(r["rec"].poss for r in rows)


def solve_both(rows: list[dict]) -> tuple[dict, dict]:
    """(prod, recentred) {team: (adj_o, adj_d)}. prod: iterative_adjust as on main. recentred: the rule of aa10c6f
    (feat/nba-ratings-recentre): shift all adj_off by one constant and all adj_def by another so both average the
    games' points per 100 possessions."""
    from services.ratings_engine import iterative_adjust
    res = iterative_adjust([r["rec"] for r in rows], engine_config())
    prod = {t: (v["adj_off"], v["adj_def"]) for t, v in res.items()}
    lg = pp100(rows)
    mo = st.mean(o for o, _ in prod.values()); md = st.mean(d for _, d in prod.values())
    return prod, {t: (o - mo + lg, d - md + lg) for t, (o, d) in prod.items()}


def raw_ratings(rows: list[dict]) -> dict:
    agg = defaultdict(lambda: [0.0, 0.0, 0.0])
    for r in rows:
        a = agg[r["team"]]
        a[0] += r["rec"].raw_ortg * r["rec"].poss
        a[1] += r["rec"].raw_drtg * r["rec"].poss
        a[2] += r["rec"].poss
    return {t: (o / p, d / p) for t, (o, d, p) in agg.items()}


def paces(rows: list[dict]) -> dict:
    p = defaultdict(list)
    for r in rows:
        p[r["team"]].append(r["rec"].poss)
    return {t: st.mean(v) for t, v in p.items()}


def four_factor_z(rows: list[dict]) -> dict:
    """{team: z-scored (eFG margin, TOV edge, OREB edge, FTr margin)} from the rows' box totals, as
    nba_compute_ratings (season totals per team, population SD)."""
    tot = defaultdict(lambda: np.zeros(14))
    for r in rows:
        tot[r["team"]] += np.array(r["box"] + r["obox"], float)
    teams = sorted(tot)
    F = []
    for t in teams:
        fgm, fg3m, fga, fta, oreb, dreb, tov, ofgm, ofg3m, ofga, ofta, ooreb, odreb, otov = tot[t]
        F.append(((fgm + 0.5 * fg3m) / fga - (ofgm + 0.5 * ofg3m) / ofga,
                  otov / (ofga + 0.44 * ofta + otov) - tov / (fga + 0.44 * fta + tov),
                  oreb / (oreb + odreb) - ooreb / (ooreb + dreb),
                  fta / fga - ofta / ofga))
    F = np.array(F)
    sd = F.std(axis=0)
    Z = (F - F.mean(axis=0)) / np.where(sd > 1e-9, sd, 1)
    return {t: Z[i] for i, t in enumerate(teams)}


# ── Walk-forward ─────────────────────────────────────────────────────────────────────────────────────────────────

FORECASTERS = ("prod", "adj", "raw", "last", "home")


def walk(log=print) -> list[dict]:
    from api.matchup_engine import forecast_game
    out = []
    prev_hca, prior = None, None   # prior: (ratings, pace, nat) of the previous season, recentred
    for y in SEASONS:
        rows = season_rows(y)
        home_rows = [r for r in rows if r["rec"].is_home]
        dates = sorted({r["date"] for r in rows})
        d = dates[0] + timedelta(days=21)
        while d <= dates[-1]:
            train = [r for r in rows if r["date"] < d]
            test = [r for r in home_rows if d <= r["date"] < d + timedelta(days=7)]
            if test:
                pace = paces(train)
                hca = prev_hca if prev_hca is not None else st.mean(
                    r["pts"] - r["opp_pts"] for r in train if r["rec"].is_home)
                prod, adj = solve_both(train)
                raw = raw_ratings(train)
                ff = four_factor_z(train)
                train_total = st.mean(r["pts"] + r["opp_pts"] for r in train if r["rec"].is_home)
                last_played = {}  # team -> most recent game date before d (for frozen Elo)
                for r in train:
                    last_played[r["team"]] = max(last_played.get(r["team"], r["date"]), r["date"])
                variants = {"prod": (prod, pace, st.mean(o for o, _ in prod.values())),
                            "adj": (adj, pace, st.mean(o for o, _ in adj.values())),
                            "raw": (raw, pace, st.mean(o for o, _ in raw.values()))}
                if prior:
                    variants["last"] = prior
                for r in test:
                    h, a = r["team"], r["opp"]
                    if any(h not in s or a not in s for k, (s, _, _) in variants.items() if k != "last") \
                            or h not in pace or a not in pace:
                        continue
                    rec = dict(season=y, date=r["date"], gid=r["gid"], home=h, away=a, hpts=r["pts"],
                               apts=r["opp_pts"], act=r["pts"] - r["opp_pts"], act_total=r["pts"] + r["opp_pts"],
                               hca=hca, cutoff=d, home_last=last_played.get(h), away_last=last_played.get(a))
                    for k, (s, pc, nat) in variants.items():
                        if h not in s or a not in s or h not in pc or a not in pc:
                            continue
                        fc = forecast_game(adj_o_a=s[h][0], adj_d_a=s[h][1], adj_em_a=s[h][0] - s[h][1],
                                           tempo_a=pc[h], adj_o_b=s[a][0], adj_d_b=s[a][1],
                                           adj_em_b=s[a][0] - s[a][1], tempo_b=pc[a], nat_avg_ortg=nat,
                                           hca_points=hca, sigma=SIGMA_DEFAULT, site="home")
                        rec[f"{k}_m"], rec[f"{k}_t"], rec[f"{k}_p12"] = fc["margin"], fc["total"], fc["prob_a"]
                    rec["home_m"], rec["home_t"] = hca, train_total
                    rec["home_p12"] = float(norm.cdf(hca / SIGMA_DEFAULT))
                    rec["ffz"] = ff[h] - ff[a]
                    rec["netd"] = (adj[h][0] - adj[h][1]) - (adj[a][0] - adj[a][1])
                    out.append(rec)
            d += timedelta(days=7)
        prev_hca = st.mean(r["pts"] - r["opp_pts"] for r in home_rows)
        _, full = solve_both(rows)
        prior = (full, paces(rows), st.mean(o for o, _ in full.values()))
        log(f"{y}: {sum(1 for r in out if r['season'] == y)} games")
    return out


# ── FiveThirtyEight Elo ──────────────────────────────────────────────────────────────────────────────────────────

def load_elo(path: Path) -> list[dict]:
    """Regular-season games 2005+ from nbaallelo.csv, home-team view (one row per game)."""
    games = []
    with open(path, newline="") as fh:
        for x in csv.DictReader(fh):
            y = int(x["year_id"])
            if y < 2005 or x["is_playoffs"] != "0" or x["_iscopy"] != "0":
                continue
            a_home = x["game_location"] == "H" or x["game_location"] == "N"
            me = dict(team=x["team_id"], pts=int(x["pts"]), elo=float(x["elo_i"]), elo_n=float(x["elo_n"]))
            op = dict(team=x["opp_id"], pts=int(x["opp_pts"]), elo=float(x["opp_elo_i"]),
                      elo_n=float(x["opp_elo_n"]))
            h, a = (me, op) if a_home else (op, me)
            fc = float(x["forecast"])
            games.append(dict(season=y, date=datetime.strptime(x["date_game"], "%m/%d/%Y").date(),
                              neutral=x["game_location"] == "N", home=h, away=a,
                              p_home=fc if a_home else 1 - fc))
    return games


def join_elo(recs: list[dict], elo: list[dict]) -> dict:
    """Match on (date, home points, away points), then fix ties and unmatched by the team-code map the unique
    matches define, allowing +-1 day. Adds elo_diff, neutral, p_elo and the cutoff-frozen ratings to recs."""
    idx = defaultdict(list)
    for g in elo:
        idx[(g["date"], g["home"]["pts"], g["away"]["pts"])].append(g)
    code = defaultdict(lambda: defaultdict(int))   # our team id -> elo code counts
    cand_recs = [r for r in recs if r["season"] in ELO_SEASONS]
    for r in cand_recs:
        c = idx.get((r["date"], r["hpts"], r["apts"]), [])
        if len(c) == 1:
            code[(r["season"], r["home"])][c[0]["home"]["team"]] += 1
            code[(r["season"], r["away"])][c[0]["away"]["team"]] += 1
    cmap = {k: max(v, key=v.get) for k, v in code.items()}
    by_code = defaultdict(list)     # (season, code) -> [(date, elo after)]
    for g in elo:
        for side in ("home", "away"):
            by_code[(g["season"], g[side]["team"])].append((g["date"], g[side]["elo_n"]))
    for k in by_code:
        by_code[k].sort()
    matched = shifted = unmatched = 0
    formula_err = []
    for r in cand_recs:
        hc, ac = cmap.get((r["season"], r["home"])), cmap.get((r["season"], r["away"]))
        hit = None
        for off in (0, -1, 1):
            c = [g for g in idx.get((r["date"] + timedelta(days=off), r["hpts"], r["apts"]), [])
                 if g["home"]["team"] == hc and g["away"]["team"] == ac]
            if c:
                hit, shifted = c[0], shifted + (off != 0)
                break
        if hit is None:
            unmatched += 1
            continue
        matched += 1
        hfa = 0.0 if hit["neutral"] else 100.0
        diff = hit["home"]["elo"] - hit["away"]["elo"] + hfa
        formula_err.append(abs(1 / (1 + 10 ** (-diff / 400)) - hit["p_home"]))

        def frozen(c, cutoff):
            prior = [e for dt, e in by_code[(r["season"], c)] if dt < cutoff]
            return prior[-1] if prior else None

        fh, fa = frozen(hc, r["cutoff"]), frozen(ac, r["cutoff"])
        r["elo_neutral"] = hit["neutral"]
        r["elo_diff_raw"] = hit["home"]["elo"] - hit["away"]["elo"]
        r["elo_m"] = diff / 28.0
        r["elo_p"] = hit["p_home"]
        if fh is not None and fa is not None:
            fdiff = fh - fa + hfa
            r["elof_m"] = fdiff / 28.0
            r["elof_p"] = 1 / (1 + 10 ** (-fdiff / 400))
    return {"candidates": len(cand_recs), "matched": matched, "unmatched": unmatched, "matched_off_by_a_day": shifted,
            "codes": len({v for v in cmap.values()}),
            "max_forecast_formula_error": max(formula_err) if formula_err else None}


# ── Scoring ──────────────────────────────────────────────────────────────────────────────────────────────────────

def _losso_sigma(recs: list[dict], key: str) -> dict[int, float]:
    """season -> RMS residual of the forecaster's margin over every other season it covers."""
    sq = defaultdict(float); n = defaultdict(int)
    for r in recs:
        if f"{key}_m" in r:
            sq[r["season"]] += (r[f"{key}_m"] - r["act"]) ** 2
            n[r["season"]] += 1
    tsq, tn = sum(sq.values()), sum(n.values())
    return {y: math.sqrt((tsq - sq[y]) / (tn - n[y])) for y in sq}


def fit_elo_scale(recs: list[dict]) -> None:
    """elofit: margin = k * (home Elo - away Elo) + h * home court, k and h fitted on the other overlap seasons."""
    use = [r for r in recs if "elo_diff_raw" in r]
    seasons = sorted({r["season"] for r in use})
    for y in seasons:
        tr = [r for r in use if r["season"] != y]
        X = np.array([[r["elo_diff_raw"], 0.0 if r["elo_neutral"] else 1.0] for r in tr])
        b, *_ = np.linalg.lstsq(X, np.array([r["act"] for r in tr]), rcond=None)
        for r in use:
            if r["season"] == y:
                r["elofit_m"] = float(b[0] * r["elo_diff_raw"] + b[1] * (0.0 if r["elo_neutral"] else 1.0))


def score(recs: list[dict], keys: tuple, ref: str = "adj") -> dict:
    """Margin metrics (fitted sigma, leave-one-season-out, per forecaster; Elo native probability separately),
    totals metrics, and paired differences ref - other on the games both cover."""
    sig = {k: _losso_sigma(recs, k) for k in keys}
    native = {"elo": "elo_p", "elof": "elof_p"}
    res = {"forecasters": {}, "per_season": defaultdict(dict), "paired": {}, "games": len(recs)}

    def probs(rs, k):
        return np.array([norm.cdf(r[f"{k}_m"] / sig[k][r["season"]]) for r in rs])

    for k in keys:
        rs = [r for r in recs if f"{k}_m" in r]
        act = np.array([r["act"] for r in rs], float)
        m = np.array([r[f"{k}_m"] for r in rs], float)
        s = summarise(m, probs(rs, k), act)
        if k in native:
            p = np.array([r[native[k]] for r in rs])
            y = (act > 0).astype(float)
            s["brier_native"] = float(((p - y) ** 2).mean())
            s["logloss_native"] = float(-(y * np.log(np.clip(p, CLIP, 1)) + (1 - y) * np.log(np.clip(1 - p, CLIP, 1))).mean())
        if k in FORECASTERS:
            y = (act > 0).astype(float)
            p = np.clip(np.array([r[f"{k}_p12"] for r in rs]), CLIP, 1 - CLIP)
            s["brier_sigma12"] = float(((p - y) ** 2).mean())
            s["logloss_sigma12"] = float(-(y * np.log(p) + (1 - y) * np.log(1 - p)).mean())
            tr = [r for r in rs if f"{k}_t" in r]
            t = np.array([r[f"{k}_t"] - r["act_total"] for r in tr])
            s["total_n"], s["total_mae"], s["total_bias"] = len(t), float(np.abs(t).mean()), float(t.mean())
        res["forecasters"][k] = s
        for y in sorted({r["season"] for r in rs}):
            ys = [r for r in rs if r["season"] == y]
            act_y = np.array([r["act"] for r in ys], float)
            mm = np.array([r[f"{k}_m"] for r in ys], float)
            py = probs(ys, k)
            rec = summarise(mm, py, act_y)
            if k in FORECASTERS:
                t = np.array([r[f"{k}_t"] - r["act_total"] for r in ys if f"{k}_t" in r])
                rec["total_mae"], rec["total_bias"] = float(np.abs(t).mean()), float(t.mean())
            res["per_season"][k][y] = rec
    for k in keys:
        if k == ref:
            continue
        both = [r for r in recs if f"{k}_m" in r and f"{ref}_m" in r]
        per_mae, per_br, per_tot = [], [], []
        for y in sorted({r["season"] for r in both}):
            ys = [r for r in both if r["season"] == y]
            act = np.array([r["act"] for r in ys], float)
            a = np.array([r[f"{ref}_m"] for r in ys]); b = np.array([r[f"{k}_m"] for r in ys])
            per_mae.append((y, np.abs(a - act) - np.abs(b - act)))
            won = (act > 0).astype(float)
            per_br.append((y, (probs(ys, ref) - won) ** 2 - (probs(ys, k) - won) ** 2))
            if k in FORECASTERS and ref in FORECASTERS:
                at = np.array([r["act_total"] for r in ys], float)
                per_tot.append((y, np.abs(np.array([r[f"{ref}_t"] for r in ys]) - at)
                                - np.abs(np.array([r[f"{k}_t"] for r in ys]) - at)))
        res["paired"][k] = {"mae": paired(per_mae), "brier": paired(per_br),
                            "total_mae": paired(per_tot) if per_tot else None}
    return res


def centring_check(recs: list[dict]) -> dict:
    d = np.array([r["adj_m"] - r["prod_m"] for r in recs])
    t = np.array([r["adj_t"] - r["prod_t"] for r in recs])
    return {"games": len(recs), "max_abs_margin_diff": float(np.abs(d).max()),
            "mean_abs_margin_diff": float(np.abs(d).mean()), "mean_total_diff": float(t.mean())}


# ── (2) Four Factor Index ────────────────────────────────────────────────────────────────────────────────────────

def ffi_part(recs: list[dict]) -> dict:
    from nba.ratings_config import NBA_FFI_WEIGHTS as W
    ours = np.array([W["efg_margin"], W["tov_edge"], W["oreb_edge"], W["fta_margin"]])
    oliver = np.array(W_OLIVER)
    season = np.array([r["season"] for r in recs])
    Z = np.array([r["ffz"] for r in recs])
    net = np.array([r["netd"] for r in recs])
    act = np.array([r["act"] for r in recs], float)
    X = {"ours": (Z @ ours)[:, None], "oliver": (Z @ oliver)[:, None], "fitted": Z, "adjnet": net[:, None]}
    pred = {k: np.zeros(len(recs)) for k in X}
    prob = {k: np.zeros(len(recs)) for k in X}
    coefs = defaultdict(list)
    for y in SEASONS:
        te = season == y
        for k, x in X.items():
            A = np.column_stack([x, np.ones(len(x))])
            b, *_ = np.linalg.lstsq(A[~te], act[~te], rcond=None)
            sig = float(np.std(act[~te] - A[~te] @ b, ddof=A.shape[1]))
            pred[k][te] = A[te] @ b
            prob[k][te] = norm.cdf(pred[k][te] / sig)
            coefs[k].append(b.tolist())
    out = {"weights_ours": ours.tolist(), "weights_oliver": oliver.tolist(), "splits": {}}
    splits = {"all": np.ones(len(recs), bool),
              FFI_WEIGHTS_SPLIT[0]: season <= 2015, FFI_WEIGHTS_SPLIT[1]: season >= 2016}
    for name, mask in splits.items():
        sp = {"n": int(mask.sum()), "forecasters": {}, "paired": {}}
        for k in X:
            sp["forecasters"][k] = summarise(pred[k][mask], prob[k][mask], act[mask])
        for a, b in (("ours", "oliver"), ("ours", "fitted"), ("ours", "adjnet"), ("oliver", "adjnet")):
            per_mae, per_br = [], []
            for y in SEASONS:
                m = mask & (season == y)
                if not m.any():
                    continue
                per_mae.append((y, np.abs(pred[a][m] - act[m]) - np.abs(pred[b][m] - act[m])))
                won = (act[m] > 0).astype(float)
                per_br.append((y, (prob[a][m] - won) ** 2 - (prob[b][m] - won) ** 2))
            sp["paired"][f"{a}-{b}"] = {"mae": paired(per_mae), "brier": paired(per_br)}
        out["splits"][name] = sp
    fit = np.array(coefs["fitted"])[:, :4]
    share = fit / fit.sum(axis=1, keepdims=True)
    out["fitted_share_mean"] = share.mean(axis=0).tolist()
    out["fitted_share_range"] = [share.min(axis=0).tolist(), share.max(axis=0).tolist()]
    return out


# ── (3) Crystal Ball ─────────────────────────────────────────────────────────────────────────────────────────────

CB_SEASONS = list(range(2016, 2027))
FINISH_ORDER = ("Champion", "Runner-Up", "Conf Finals")


def load_cb() -> dict:
    from nba.analytics.standings import compute_standings
    from nba.models import NBASeason, NBATeamSeasonRatings, NBAPlayerSeasonStats
    from api.nba_crystal_ball_views import _build_nba_season_context
    data = {}
    for y in CB_SEASONS:
        season = NBASeason.objects.get(year=y)
        ratings = list(NBATeamSeasonRatings.objects.filter(season=season, season_type="regular",
                                                           adj_net__isnull=False).select_related("team"))
        ps = (NBAPlayerSeasonStats.objects.filter(season=season, season_type="regular", bpr__isnull=False)
              if y >= 2022 else None)
        ctx = _build_nba_season_context(ratings, y, ps)
        champs = [r for r in ratings if r.playoff_finish == "Champion"]
        if len(champs) != 1:
            raise ValueError(f"{y}: {len(champs)} champions")
        rec = {r["team_id"]: (r["wins"] / max(r["wins"] + r["losses"], 1), r["wins"])
               for r in compute_standings(y, season_type="regular")}
        data[y] = {"ratings": ratings, "ctx": ctx, "champ": champs[0].team_id, "record": rec}
    return data


def select_thresholds(D: dict, train: list[int]) -> dict:
    """backtest_nba_checklist's rule on its own grids: maximise champions captured, then minimise the share of all
    team-seasons passing, first grid value on ties."""
    from backtesting.management.commands.backtest_nba_checklist import CRITERIA
    out = {}
    for key, _, factory, grid in CRITERIA:
        best = None
        for th in grid:
            fn = factory(th)
            champ = field = total = 0
            for y in train:
                for r in D[y]["ratings"]:
                    ok = fn(r, D[y]["ctx"])["pass"]
                    total += 1
                    field += ok
                    champ += ok and r.team_id == D[y]["champ"]
            cand = (champ, -field / total, th)
            if best is None or cand[:2] > best[:2]:
                best = cand
        out[key] = best[2]
    return out


def shipped_thresholds() -> dict:
    from api import nba_crystal_ball_config as c
    return {"net_rating_rank": c.NET_RATING_RANK, "net_rating_z": c.MIN_Z_NET,
            "top_conference_seed": c.TOP_CONFERENCE_SEED, "elite_offense": c.ELITE_OFFENSE_RANK,
            "elite_defense": c.ELITE_DEFENSE_RANK, "ffi_z": c.MIN_Z_FFI, "efg_margin_z": c.MIN_Z_EFG,
            "tov_edge_z": c.MIN_Z_TOV, "no_glaring_weakness": c.NO_GLARING_WEAKNESS_RANK,
            "star_player": c.MIN_STAR_BPR}


def evaluate(D: dict, y: int, th: dict) -> dict:
    """team_id -> list of failed criteria under thresholds th."""
    from backtesting.management.commands.backtest_nba_checklist import CRITERIA
    fns = [(k, f(th[k])) for k, _, f, _ in CRITERIA]
    return {r.team_id: [k for k, fn in fns if not fn(r, D[y]["ctx"])["pass"]] for r in D[y]["ratings"]}


def cb_part() -> dict:
    D = load_cb()
    shipped = shipped_thresholds()
    repro = select_thresholds(D, [y for y in CB_SEASONS if y <= 2025])
    modes = {}
    folds = {y: select_thresholds(D, [t for t in CB_SEASONS if t != y]) for y in CB_SEASONS}
    for mode, th_of in (("loco", lambda y: folds[y]), ("shipped", lambda y: shipped)):
        modes[mode] = {y: evaluate(D, y, th_of(y)) for y in CB_SEASONS}

    def abbr(y, tid):
        return next(r.team.abbreviation for r in D[y]["ratings"] if r.team_id == tid)

    champs = []
    for y in CB_SEASONS:
        c = D[y]["champ"]
        row = {"season": y, "champion": abbr(y, c), "record_pct": D[y]["record"][c][0],
               "net_rank": D[y]["ctx"]["net_ranks"][c], "best_mpr": D[y]["ctx"]["team_max_bpr"].get(c)}
        rec_order = sorted(D[y]["record"], key=lambda t: (-D[y]["record"][t][0], -D[y]["record"][t][1],
                                                          D[y]["ctx"]["net_ranks"][t]))
        row["record_rank"] = rec_order.index(c) + 1
        for mode, m in modes.items():
            failed = m[y]
            order = sorted(failed, key=lambda t: (len(failed[t]), D[y]["ctx"]["net_ranks"][t]))
            row[f"{mode}_passed"] = 10 - len(failed[c])
            row[f"{mode}_rank"] = order.index(c) + 1
            row[f"{mode}_failed"] = failed[c]
        champs.append(row)

    finish = {y: {r.team_id: r.playoff_finish for r in D[y]["ratings"]} for y in CB_SEASONS}
    rules = {}
    for mode, m in modes.items():
        for k in (10, 9, 8):
            flagged = {y: [t for t, f in m[y].items() if 10 - len(f) >= k] for y in CB_SEASONS}
            base = {"checklist": flagged}
            base["best_record"] = {y: sorted(D[y]["record"], key=lambda t: (
                -D[y]["record"][t][0], -D[y]["record"][t][1], D[y]["ctx"]["net_ranks"][t]))[:len(flagged[y])]
                                   for y in CB_SEASONS}
            base["top_net"] = {y: sorted(D[y]["ctx"]["net_ranks"], key=D[y]["ctx"]["net_ranks"].get)[:len(flagged[y])]
                               for y in CB_SEASONS}
            for rule, fl in base.items():
                n = sum(len(v) for v in fl.values())
                hit = sum(1 for y in CB_SEASONS if D[y]["champ"] in fl[y])
                deep = sum(1 for y in CB_SEASONS for t in fl[y] if finish[y][t] in FINISH_ORDER)
                finals = sum(1 for y in CB_SEASONS for t in fl[y] if finish[y][t] in FINISH_ORDER[:2])
                rules[f"{mode}|{k}|{rule}"] = {
                    "champions": hit, "of": len(CB_SEASONS), "flagged": n, "per_season": n / len(CB_SEASONS),
                    "min": min(len(v) for v in fl.values()), "max": max(len(v) for v in fl.values()),
                    "title_rate": hit / n if n else None, "finals_rate": finals / n if n else None,
                    "conf_finals_rate": deep / n if n else None}
    ranks = {}
    for label, key in (("best record", "record_rank"), ("top net rating", "net_rank"),
                       ("checklist (leave-one-out)", "loco_rank"), ("checklist (shipped)", "shipped_rank")):
        vals = [c[key] for c in champs]
        ranks[label] = {"mean": float(np.mean(vals)), "median": float(np.median(vals)),
                        "top1": sum(v <= 1 for v in vals), "top3": sum(v <= 3 for v in vals),
                        "top5": sum(v <= 5 for v in vals), "worst": int(max(vals))}
    return {"champions": champs, "rules": rules, "ranks": ranks, "shipped": shipped, "reproduced_2016_2025": repro,
            "folds": folds}
