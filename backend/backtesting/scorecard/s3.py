"""
S3 scorecard: NCAA player metrics against benchmarks and closures. Local DB read-only.

(1) MPR, next-season lineup prediction: season S ratings predict season S+1 lineup segments (5 v 5 intervals rebuilt
    from stints, the RAPM dataset builder), against EvanMiya BPR (the committed leaderboard dump) on the same players
    and segments. MPR is the current code run on the local DB, captured in memory (no write reaches the database).
(2) Wins Added: team sums of W.Add to date vs team wins, replacement level held out.
(3) Player Four Factor Impact (factor RAPM): team closure against team four-factor margins on the same segments, and
    next-season lineup prediction (as (1)).
(4) 2027 non-D-I games in our DB vs Torvik's records on the same date (s2.non_d1_counts).
"""
from __future__ import annotations

import difflib
import logging
import math
import re
import unicodedata
from collections import defaultdict

import numpy as np

PAIRS = [(2021, 2022), (2022, 2023), (2023, 2024), (2024, 2025), (2025, 2026)]
WADD_SEASONS = [2021, 2022, 2023, 2024, 2025, 2026]
FFI_SEASONS = [2021, 2022, 2023, 2024, 2025, 2026]
REAL_SUB_SEASONS = (2025, 2026)          # seasons with substitutions in the stints (ncaa/constants.py)
WINS_PER_EM = 1.007                      # market_value/constants.py
SEASON_GAMES = 30                        # market_value/to_date.py
SHIPPED_REPL = (-1.666, -0.379)          # REPLACEMENT_ACTUALS_OBPR / _DBPR (pooled 2025 + 2026)
FACTORS = ("efg", "tov", "reb", "ftr")
FFI_W = {"efg": 0.47, "tov": 0.24, "reb": 0.21, "ftr": 0.08}  # ncaa.constants.FOUR_FACTOR_WEIGHTS


def read_only():
    from django.db import connection
    with connection.cursor() as c:
        c.execute("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY")


# ── Current-model MPR, captured in memory ────────────────────────────────────────────────────────────────────────

RATING_FIELDS = ("obpr", "dbpr", "bpr", "box_obpr", "box_dbpr", "box_bpr", "baseline_obpr", "baseline_dbpr",
                 "prior_mean_obpr", "prior_mean_dbpr", "preseason_obpr", "preseason_dbpr", "obpr_source",
                 "dbpr_source", "bpr_source", "off_poss", "def_poss")
CENTER_PAIRS = (("obpr", "dbpr"), ("baseline_obpr", "baseline_dbpr"), ("box_obpr", "box_dbpr"),
                ("prior_mean_obpr", "prior_mean_dbpr"), ("preseason_obpr", "preseason_dbpr"))


def mpr_capture(y: int) -> dict:
    """Run compute_ncaa_bpr's path (run_bpr_season, persist=True, truthful targets, centred) with every
    PlayerSeasonStats bulk_update captured instead of written, centring done on the captured rows, and the model
    artifact save skipped. The session is READ ONLY, so any write this misses fails instead of landing.
    Returns {"rows": [per PlayerSeasonStats row of season y: ids, mpg, gp, d1, rating fields], "means": ...}."""
    from ncaa.analytics.player_value.bpr import pipeline as pl
    from ncaa.models import PlayerSeasonStats
    from ncaa.utils.d1 import d1_q

    read_only()
    mgr = PlayerSeasonStats.objects
    captured: dict[int, dict] = defaultdict(dict)

    def fake_bulk_update(objs, fields, batch_size=None):
        for o in objs:
            captured[o.id].update({f: getattr(o, f) for f in fields})
        return len(objs)

    out = {}

    def fake_center(season_year):
        rows = list(PlayerSeasonStats.objects.filter(season__year=season_year)
                    .values("id", "player_id", "team_id", "mpg", "gp", *RATING_FIELDS))
        d1_ids = set(PlayerSeasonStats.objects.filter(d1_q(season_year, "team"), season__year=season_year)
                     .values_list("id", flat=True))
        for r in rows:
            r.update(captured.get(r["id"], {}))
            r["d1"] = r["id"] in d1_ids
            r["updated"] = r["id"] in captured
        means = {}
        for pair in CENTER_PAIRS:
            for f in pair:
                num = den = 0.0
                for r in rows:
                    v, w = r.get(f), (r["mpg"] or 0.0) * (r["gp"] or 0)
                    if r["d1"] and v is not None and w > 0:
                        num += v * w; den += w
                if den:
                    means[f] = num / den
        for r in rows:
            for f, m in means.items():
                if r.get(f) is not None:
                    r[f] = round(r[f] - m, 4)
            if r.get("obpr") is not None and r.get("dbpr") is not None:
                r["bpr"] = round(r["obpr"] + r["dbpr"], 4)
            if r.get("box_obpr") is not None and r.get("box_dbpr") is not None:
                r["box_bpr"] = round(r["box_obpr"] + r["box_dbpr"], 4)
        out["rows"], out["means"] = rows, means
        return {k: round(v, 4) for k, v in means.items()}

    saved = (mgr.bulk_update, pl.center_season, pl._save_model_artifact)
    mgr.bulk_update = fake_bulk_update
    pl.center_season = fake_center
    pl._save_model_artifact = lambda **kw: None
    try:
        summary = pl.run_bpr_season(y, persist=True, verbose=False, truthful_targets=True, center=True)
    finally:
        mgr.bulk_update, pl.center_season, pl._save_model_artifact = saved
        try:
            del mgr.bulk_update   # back to the class attribute
        except AttributeError:
            pass
    out["phases"] = {k: v for k, v in summary.get("phases", {}).items() if k != "write"}
    out["truthful"] = summary.get("truthful_targets")
    return out


def player_ratings(rows: list[dict], field: str) -> dict[int, float]:
    """One value per player: the D-I row with the most minutes (mpg x gp), as compute_market_values picks it."""
    best: dict[int, tuple[float, float]] = {}
    for r in rows:
        v = r.get(field)
        if v is None or not r["d1"]:
            continue
        w = (r["mpg"] or 0.0) * (r["gp"] or 0)
        if r["player_id"] not in best or w > best[r["player_id"]][0]:
            best[r["player_id"]] = (w, float(v))
    return {p: v for p, (_, v) in best.items()}


# ── Player FFI (factor RAPM), in memory ─────────────────────────────────────────────────────────────────────────

def ffi_capture(y: int) -> dict:
    """run_ffi_pipeline([y]) as compute_player_ffi runs it (target season only, per-factor λ by CV). Adds wz, the
    weighted z the index is built from (index = clamp(50 + 20 wz)), for qualified players."""
    from ncaa.analytics.player_value.ffi.pipeline import run_ffi_pipeline
    read_only()
    res = run_ffi_pipeline([y], verbose=False)
    q = [p for p, d in res.items() if d.get("four_factor_impact_index") is not None]
    keys = {"efg": "efg_impact_margin", "tov": "tov_impact_margin", "reb": "reb_impact_margin",
            "ftr": "ftr_impact_margin"}
    mu = {f: float(np.mean([res[p][k] for p in q])) for f, k in keys.items()}
    sd = {f: float(np.std([res[p][k] for p in q])) for f, k in keys.items()}
    for p in q:
        res[p]["wz"] = sum(FFI_W[f] * ((res[p][k] - mu[f]) / sd[f] if sd[f] else 0.0) for f, k in keys.items())
    return {"players": res, "qualified": q}


# ── EvanMiya, matched to our players ─────────────────────────────────────────────────────────────────────────────

def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9 ]", "", s.lower()).strip()


def em_ratings(y: int) -> dict:
    """EvanMiya adj BPR for season y matched to player ids by the box-training matcher's rule
    (pipeline._load_em_box_training_data: name 0.65 + team 0.35 similarity, accept >= 0.58), over every D-I
    PlayerSeasonStats row of the season. Exact normalised names skip the difflib candidate search."""
    from ncaa.analytics.player_value.bpr.evan_miya_reference import RAW_DATA, load_em_ratings, normalize_team_name
    from ncaa.models import PlayerSeasonStats
    from ncaa.utils.d1 import d1_q
    if y not in RAW_DATA:
        return {"ratings": {}, "n_em": 0, "n_matched": 0}
    em = load_em_ratings(y)
    rows = list(PlayerSeasonStats.objects.filter(d1_q(y, "team"), season__year=y)
                .values("player_id", "player__display_name", "team__name"))
    lookup: dict[str, list] = defaultdict(list)
    for r in rows:
        lookup[_norm(r["player__display_name"])].append(r)
    keys = list(lookup)
    best: dict[int, tuple[float, float]] = {}
    for e in em:
        n = _norm(e["name"])
        cands = [n] if n in lookup else difflib.get_close_matches(n, keys, n=3, cutoff=0.65)
        top, score = None, 0.0
        tn = _norm(normalize_team_name(e["team"]))
        for ck in cands:
            ns = 1.0 if ck == n else difflib.SequenceMatcher(None, n, ck).ratio()
            for rec in lookup[ck]:
                s = ns * 0.65 + difflib.SequenceMatcher(None, tn, _norm(rec["team__name"])).ratio() * 0.35
                if s > score:
                    top, score = rec, s
        if top is None or score < 0.58:
            continue
        pid = top["player_id"]
        if pid not in best or score > best[pid][0]:
            best[pid] = (score, e["adj_bpr"])
    return {"ratings": {p: v for p, (_, v) in best.items()}, "n_em": len(em), "n_matched": len(best)}


# ── Lineup segments ──────────────────────────────────────────────────────────────────────────────────────────────

def segments(y: int) -> dict:
    """Season y's 5 v 5 segments (D-I v D-I games), as RAPM sees them. z = home margin per 100 possessions,
    w = possessions (mean of the two sides' estimates)."""
    from ncaa.analytics.player_value.bpr.datasets import build_rapm_dataset
    read_only()
    obs = build_rapm_dataset([y], verbose=False)["observations"]
    keep = [o for o in obs if (o["home_poss"] + o["away_poss"]) / 2 >= 1.0]
    w = np.array([(o["home_poss"] + o["away_poss"]) / 2 for o in keep])
    return {
        "game": np.array([o["game_id"] for o in keep]),
        "home": np.array([sorted(o["home_player_ids"]) for o in keep]),
        "away": np.array([sorted(o["away_player_ids"]) for o in keep]),
        "z": 100.0 * np.array([o["home_pts"] - o["away_pts"] for o in keep]) / w,
        "w": w,
        "H": np.array([0.0 if o["is_neutral"] else 1.0 for o in keep]),
        "n_raw": len(obs),
    }


def lineup_share(y: int) -> float:
    """Share of team-games whose stints hold more than 5 players (substitutions present)."""
    from django.db import connection
    with connection.cursor() as c:
        c.execute("""select avg(case when np > 5 then 1.0 else 0.0 end) from (
                       select t.game_id, t.team_id, count(distinct t.player_id) np from core_playergamestint t
                       join core_game g on g.id = t.game_id where g.season_year = %s group by 1, 2) x""", [y])
        v = c.fetchone()[0]
    return float(v) if v is not None else math.nan


def side_sum(lineups: np.ndarray, vals: dict, covered: set) -> tuple[np.ndarray, np.ndarray]:
    """(sum of covered players' values, count of uncovered players) per row of 5 player ids."""
    s = np.zeros(len(lineups)); u = np.zeros(len(lineups))
    for j in range(lineups.shape[1]):
        col = lineups[:, j]
        cov = np.array([p in covered for p in col])
        s += np.where(cov, np.array([vals.get(p, 0.0) if p in covered else 0.0 for p in col]), 0.0)
        u += ~cov
    return s, u


def design(seg: dict, vals: dict[str, dict] | None, covered: set) -> np.ndarray:
    """Columns: one per rating in vals (home sum minus away sum over covered players), the uncovered-count
    difference, and home court. vals=None gives the null forecaster (coverage and home court only)."""
    cols = []
    for v in (vals or {}).values():
        hs, hu = side_sum(seg["home"], v, covered)
        as_, au = side_sum(seg["away"], v, covered)
        cols.append(hs - as_)
    _, hu = side_sum(seg["home"], {}, covered)
    _, au = side_sum(seg["away"], {}, covered)
    cols += [hu - au, seg["H"]]
    return np.column_stack(cols)


def crossfit(seg: dict, X: np.ndarray) -> tuple[np.ndarray, list]:
    """Weighted least squares fitted on one parity of game id, scored on the other. Returns predictions and the
    two folds' coefficients."""
    pred = np.zeros(len(seg["z"])); coefs = []
    sw = np.sqrt(seg["w"])
    for par in (0, 1):
        tr = seg["game"] % 2 != par
        b, *_ = np.linalg.lstsq(X[tr] * sw[tr, None], seg["z"][tr] * sw[tr], rcond=None)
        te = ~tr
        pred[te] = X[te] @ b
        coefs.append(b.tolist())
    return pred, coefs


def game_losses(seg: dict, pred: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Per game: sum of w (z - pred)^2, sum of w; plus game ids (sorted)."""
    g, inv = np.unique(seg["game"], return_inverse=True)
    L = np.bincount(inv, weights=seg["w"] * (seg["z"] - pred) ** 2, minlength=len(g))
    W = np.bincount(inv, weights=seg["w"], minlength=len(g))
    return L, W, g


def ratio_delta(LA: np.ndarray, LB: np.ndarray, W: np.ndarray) -> dict:
    """Weighted MSE difference A - B (per 100 possessions, squared) with a game-cluster SE."""
    D = LA - LB
    tw = W.sum()
    d = D.sum() / tw
    G = len(D)
    se = math.sqrt(G / (G - 1) * float(((D - d * W) ** 2).sum())) / tw if G > 1 else math.nan
    return {"delta": float(d), "se": float(se), "games": int(G)}


def lineup_pair(seg: dict, forecasters: dict[str, dict | None], covered: set, ref: str) -> dict:
    """Score each forecaster on one target season. forecasters: name -> {label: {pid: value}} (None = null)."""
    out = {"segments": int(len(seg["z"])), "games": int(len(np.unique(seg["game"]))),
           "possessions": float(seg["w"].sum())}
    cov_w = sum(float((seg["w"][:, None] * np.isin(seg[s], list(covered))).sum()) for s in ("home", "away"))
    out["covered_share"] = cov_w / (float(seg["w"].sum()) * 10)
    out["covered_players"] = len(covered)
    L = {}
    fits = {}
    for name, vals in forecasters.items():
        pred, coefs = crossfit(seg, design(seg, vals, covered))
        L[name], W, _ = game_losses(seg, pred)
        fits[name] = {"rmse": math.sqrt(L[name].sum() / W.sum()), "coefs": coefs,
                      "labels": list((vals or {}).keys()) + ["uncovered", "home"]}
    out["fits"] = fits
    out["vs_ref"] = {n: ratio_delta(L[n], L[ref], W) for n in forecasters if n != ref}
    out["vs_null"] = {n: ratio_delta(L[n], L["null"], W) for n in forecasters if n != "null"}
    out["null_mse"] = float(L["null"].sum() / W.sum())
    out["_L"] = {n: (L[n], W) for n in L}
    return out


def pool_pairs(results: dict[int, dict], a: str, b: str) -> dict:
    """Pooled weighted MSE difference a - b over target seasons; game-cluster SE and season-block SE."""
    Ds, Ws = [], []
    per = []
    for t, r in sorted(results.items()):
        LA, W = r["_L"][a]; LB, _ = r["_L"][b]
        Ds.append(LA - LB); Ws.append(W)
        per.append((t, float((LA - LB).sum()), float(W.sum())))
    D = np.concatenate(Ds); W = np.concatenate(Ws)
    tw = W.sum(); d = float(D.sum() / tw); G = len(D)
    se_g = math.sqrt(G / (G - 1) * float(((D - d * W) ** 2).sum())) / tw
    S = len(per)
    se_b = (math.sqrt(S / (S - 1) * sum((ds - d * ws) ** 2 for _, ds, ws in per)) / tw) if S > 1 else math.nan
    return {"delta": d, "se_game": se_g, "se_block": se_b, "season_wins": sum(1 for _, ds, _ in per if ds < 0),
            "of": S}


# ── (2) Wins Added closure ───────────────────────────────────────────────────────────────────────────────────────

def replacement(rows: list[dict]) -> tuple[float, float, int, float]:
    """derive_market_value._step2_replacement: D-I rows outside each team's top 8 by mpg, minutes-weighted mean
    obpr/dbpr. Returns (o, d, n, total minutes) so seasons can be pooled by minutes."""
    by_team = defaultdict(list)
    for r in rows:
        if r["d1"] and r["mpg"] is not None and r["gp"] is not None and r["obpr"] is not None \
                and r["dbpr"] is not None:
            by_team[r["team_id"]].append(r)
    pool = []
    for rs in by_team.values():
        rs.sort(key=lambda r: -(r["mpg"] or 0))
        pool.extend(rs[8:])
    tm = sum((r["mpg"] or 0) * (r["gp"] or 0) for r in pool)
    o = sum(r["obpr"] * (r["mpg"] or 0) * (r["gp"] or 0) for r in pool) / tm
    d = sum(r["dbpr"] * (r["mpg"] or 0) * (r["gp"] or 0) for r in pool) / tm
    return o, d, len(pool), tm


def pooled_repl(parts: list[tuple[float, float, int, float]]) -> tuple[float, float]:
    tm = sum(p[3] for p in parts)
    return sum(p[0] * p[3] for p in parts) / tm, sum(p[1] * p[3] for p in parts) / tm


def team_wadd(rows: list[dict], repl: tuple[float, float]) -> dict[int, float]:
    """Team sums of W.Add to date (compute_market_values + wins_added_to_date): one valued row per player
    (D-I, highest mpg x gp), marginal wins = 1.007 (mpg/40)((O - rO) + (D - rD)), times gp/30."""
    keep: dict[int, dict] = {}
    for r in rows:
        if not r["d1"] or r["mpg"] is None or r["obpr"] is None or r["dbpr"] is None:
            continue
        cur = keep.get(r["player_id"])
        if cur is None or (r["mpg"] or 0) * (r["gp"] or 0) > (cur["mpg"] or 0) * (cur["gp"] or 0):
            keep[r["player_id"]] = r
    tot: dict[int, float] = defaultdict(float)
    for r in keep.values():
        mw = WINS_PER_EM * (r["mpg"] / 40.0) * ((r["obpr"] - repl[0]) + (r["dbpr"] - repl[1]))
        tot[r["team_id"]] += mw * (r["gp"] or 0) / SEASON_GAMES
    return dict(tot)


LOGIT_EM, LOGIT_HOME = 0.1343, 0.544     # market_value/constants.py: P(win) = σ(0.1343·ΔEM + 0.544·home)


def team_results(y: int) -> dict[int, dict]:
    """Each D-I team's final, played games in our DB: wins and games, all opponents and D-I only; AdjEM; and over
    D-I games the wins an average D-I team (AdjEM 0) would expect against the same opponents and sites, by the
    W.Add chain's own logistic (home +1, away -1, neutral 0) on final AdjEM."""
    from django.db.models import Q
    from ncaa.models import Game, TeamSeasonRatings
    from ncaa.utils.played_games import played_games_q
    from backtesting.walkforward import data as wd
    ids = set(wd.d1_team_set(y))
    em = dict(TeamSeasonRatings.all_objects.filter(season__year=y, is_pre_tournament=False, team_id__in=ids)
              .values_list("team_id", "adj_em"))
    out = {t: {"w": 0, "g": 0, "w_d1": 0, "g_d1": 0, "exp_avg_d1": 0.0} for t in ids}
    for h, a, hs, as_, neu in Game.objects.filter(Q(season_year=y, status="final", home_score__isnull=False)
                                                  & played_games_q()).values_list(
            "home_team_id", "away_team_id", "home_score", "away_score", "neutral_site"):
        both = h in ids and a in ids
        for t, o, win, site in ((h, a, hs > as_, 1), (a, h, as_ > hs, -1)):
            if t in ids:
                out[t]["g"] += 1; out[t]["w"] += int(win)
                if both:
                    out[t]["g_d1"] += 1; out[t]["w_d1"] += int(win)
                    loc = 0 if neu else site
                    out[t]["exp_avg_d1"] += 1 / (1 + math.exp(-(LOGIT_EM * (0 - (em.get(o) or 0.0))
                                                                 + LOGIT_HOME * loc)))
    for t, v in em.items():
        out[t]["adj_em"] = v
    return out


def closure_fit(x: np.ndarray, y: np.ndarray) -> dict:
    A = np.column_stack([x, np.ones_like(x)])
    b, *_ = np.linalg.lstsq(A, y, rcond=None)
    res = y - A @ b
    return {"n": int(len(x)), "slope": float(b[0]), "intercept": float(b[1]), "r": float(np.corrcoef(x, y)[0, 1]),
            "rmse": float(math.sqrt((res ** 2).mean())), "mean_x": float(x.mean()), "mean_y": float(y.mean()),
            "mean_gap": float((y - x).mean())}


def wadd_closure(y: int, rows: list[dict], repl: tuple[float, float]) -> dict:
    """Per 30 games, x = team W.Add sum. Targets: wins above .500 (all games; D-I games only), and D-I wins above
    an average D-I team's expectation on the same schedule (schedule-adjusted). Each also against the team AdjEM
    reference x = 1.007 AdjEM. W.Add gp counts every game in our box scores."""
    tw = team_wadd(rows, repl)
    tr = team_results(y)
    out = {}
    teams = [t for t in tr if t in tw and tr[t]["g_d1"] >= 10 and tr[t].get("adj_em") is not None]
    x = np.array([tw[t] * SEASON_GAMES / tr[t]["g"] for t in teams])
    xr = WINS_PER_EM * np.array([tr[t]["adj_em"] for t in teams])
    targets = {
        "all_games": np.array([(tr[t]["w"] - tr[t]["g"] / 2) * SEASON_GAMES / tr[t]["g"] for t in teams]),
        "d1_games": np.array([(tr[t]["w_d1"] - tr[t]["g_d1"] / 2) * SEASON_GAMES / tr[t]["g_d1"] for t in teams]),
        "schedule_adjusted": np.array([(tr[t]["w_d1"] - tr[t]["exp_avg_d1"]) * SEASON_GAMES / tr[t]["g_d1"]
                                       for t in teams]),
    }
    for key, yv in targets.items():
        out[key] = closure_fit(x, yv)
        out[key + "_adjem_reference"] = closure_fit(xr, yv)
    return out


# ── (3) Player FFI team closure ──────────────────────────────────────────────────────────────────────────────────

def ffi_team_closure(y: int, ffi: dict) -> dict:
    """Same segments the factor RAPM fits on (ffi.datasets). Per D-I team: raw four-factor margins over its
    segments (positive good, percentage points) vs the possession-weighted average over its segments of its five
    players' impact margins (own), and of own minus the opponents' five (the model's in-sample fit). Index level:
    team weighted z (the index formula over teams) vs the average lineup sum of players' wz (unqualified = 0)."""
    from ncaa.analytics.player_value.ffi.datasets import build_ffi_dataset
    from ncaa.models import Game
    from backtesting.walkforward import data as wd
    read_only()
    obs = build_ffi_dataset([y], verbose=False)["observations"]
    gm = {g: (h, a) for g, h, a in Game.objects.filter(season_year=y).values_list("id", "home_team_id",
                                                                                    "away_team_id")}
    d1 = set(wd.d1_team_set(y))
    P = ffi["players"]
    mkey = {"efg": "efg_impact_margin", "tov": "tov_impact_margin", "reb": "reb_impact_margin",
            "ftr": "ftr_impact_margin"}
    C = defaultdict(lambda: defaultdict(float))
    for o in obs:
        h, a = gm[o["game_id"]]
        w = (o["home_poss"] + o["away_poss"]) / 2
        for team, me, op, mine, theirs in ((h, "home", "away", o["home_player_ids"], o["away_player_ids"]),
                                          (a, "away", "home", o["away_player_ids"], o["home_player_ids"])):
            if team not in d1:
                continue
            c = C[team]
            for f in ("fgm", "fga", "fg3m", "fta", "tov", "oreb", "dreb"):
                c["o_" + f] += o[f"{me}_{f}"]; c["d_" + f] += o[f"{op}_{f}"]
            c["w"] += w
            for f, k in mkey.items():
                own = sum((P.get(p) or {}).get(k) or 0.0 for p in mine)
                opp = sum((P.get(p) or {}).get(k) or 0.0 for p in theirs)
                c["own_" + f] += w * own; c["opp_" + f] += w * opp
            c["own_wz"] += w * sum((P.get(p) or {}).get("wz", 0.0) for p in mine)

    def rates(c, s):
        fga, fta, tov = c[s + "fga"], c[s + "fta"], c[s + "tov"]
        other = "d_" if s == "o_" else "o_"
        return {"efg": 100 * (c[s + "fgm"] + 0.5 * c[s + "fg3m"]) / fga, "tov": 100 * tov / (fga + 0.44 * fta + tov),
                "orb": 100 * c[s + "oreb"] / (c[s + "oreb"] + c[other + "dreb"]), "ftr": 100 * fta / fga}
    teams = [t for t, c in C.items() if c["w"] >= 500 and c["o_fga"] > 0 and c["d_fga"] > 0]
    marg = {}
    for t in teams:
        ro, rd = rates(C[t], "o_"), rates(C[t], "d_")
        marg[t] = {"efg": ro["efg"] - rd["efg"], "tov": rd["tov"] - ro["tov"], "reb": ro["orb"] - rd["orb"],
                   "ftr": ro["ftr"] - rd["ftr"]}
    out = {"teams": len(teams), "segments": len(obs)}
    for f in FACTORS:
        yv = np.array([marg[t][f] for t in teams])
        own = np.array([C[t]["own_" + f] / C[t]["w"] for t in teams])
        opp = np.array([C[t]["opp_" + f] / C[t]["w"] for t in teams])
        out[f] = {"own": closure_fit(own, yv), "own_minus_opp": closure_fit(own - opp, yv)}
    Z = np.column_stack([(lambda v: (v - v.mean()) / v.std())(np.array([marg[t][f] for t in teams]))
                         for f in FACTORS])
    team_wz = Z @ np.array([FFI_W[f] for f in FACTORS])
    own_wz = np.array([C[t]["own_wz"] / C[t]["w"] for t in teams])
    out["index"] = closure_fit(own_wz, team_wz)
    out["qualified_players"] = len(ffi["qualified"])
    return out


# ── (4) 2027 non-D-I games vs Torvik ─────────────────────────────────────────────────────────────────────────────

def non_d1_2027(cache_dir) -> dict:
    """Our 2027 final, played games through the last fully synced day vs Torvik's file of that date (W+L counts
    every opponent from 2020). Per D-I team: Torvik W+L vs our all-opponent games, and Torvik W+L minus our D-I
    games (Torvik's non-D-I count plus any D-I game we lack). Counts only."""
    from datetime import date
    from django.db.models import Count, Q
    from ncaa.models import Game, Team, TeamSeasonRatings
    from ncaa.utils.played_games import played_games_q
    from backtesting.scorecard import torvik as tv
    from backtesting.walkforward import data as wd
    y = 2027
    ids = wd.d1_team_set(y)
    idx = {t: i for i, t in enumerate(ids)}
    by_day = {d: (fin, tot) for d, fin, tot in Game.objects.filter(season_year=y).values("game_date")
              .annotate(fin=Count("id", filter=Q(status="final")), tot=Count("id")).values_list("game_date", "fin", "tot")}
    complete = [d for d, (fin, tot) in by_day.items() if fin > 0 and fin >= 0.9 * tot]
    cutoff = max(complete)
    not_final_before = sum(tot - fin for d, (fin, tot) in by_day.items() if d <= cutoff)
    ts = tv.load_season(cache_dir, y, ids)
    k = tv.file_on_or_before(ts, cutoff.toordinal())
    fdate = date.fromordinal(int(ts.dates[k]))
    games = list(Game.objects.filter(Q(season_year=y, status="final", home_score__isnull=False, game_date__lte=fdate)
                                     & played_games_q()).values_list("home_team_id", "away_team_id"))
    d1g = np.zeros(len(ids)); allg = np.zeros(len(ids)); nd1 = 0
    for h, a in games:
        hi, ai = h in idx, a in idx
        if hi and ai:
            d1g[idx[h]] += 1; d1g[idx[a]] += 1
        elif hi or ai:
            nd1 += 1
        for t in (h, a):
            if t in idx:
                allg[idx[t]] += 1
    tg = ts.games[k]
    ok = ~np.isnan(tg)
    diff_all = tg[ok] - allg[ok]
    excess = tg[ok] - d1g[ok]
    stored = dict(TeamSeasonRatings.all_objects.filter(season__year=y, is_pre_tournament=False)
                  .values_list("team_id", "games_played"))
    st = np.array([stored.get(t, np.nan) for t in ids])
    return {
        "cutoff": cutoff.isoformat(), "torvik_file": fdate.isoformat(), "our_last_game_day": max(by_day).isoformat(),
        "games_not_final_through_cutoff": int(not_final_before),
        "teams": int(ok.sum()), "unmatched_torvik": ts.unmatched_torvik, "unmatched_ours": len(ts.unmatched_ours),
        "our_games": len(games), "our_non_d1_games": int(nd1),
        "torvik_minus_our_d1": int(excess.sum()),
        "torvik_minus_our_all": int(diff_all.sum()),
        "teams_torvik_more": int((diff_all > 0).sum()), "teams_torvik_fewer": int((diff_all < 0).sum()),
        "teams_equal": int((diff_all == 0).sum()),
        "diff_distribution": {str(int(v)): int((diff_all == v).sum()) for v in np.unique(diff_all)},
        "mismatched": [{"team": n, "torvik_minus_ours": int(dv)} for n, dv in sorted(
            (Team.objects.get(id=t).name, dv) for t, dv in zip(np.array(ids)[ok], diff_all) if dv != 0)],
        "stored_games_played_minus_ours": int(np.nansum(st - allg)),
        "stored_rows": int((~np.isnan(st)).sum()),
    }
