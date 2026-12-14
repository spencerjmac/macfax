"""
Scorecard S2 (read-only, no network).

  (1) Matchup tool (N2's historical half): the 1b-3 walk-forward per-game records are the matchup formula
      (forecast_game_unrounded, no OLS scale for NCAA) on as-of ratings. Margin, Brier and totals against last
      season's rating (margin and total from S-1 final ratings) and home court only (constant total for totals).
  (2) Leave-one-champion-out for the Crystal Ball (15 checks), the Trapezoid and the Landscape title line.
      Each threshold is refit as the strictest value that every training champion (non-exempt, other seasons)
      still passes, which is how the shipped thresholds were set ("the weakest non-exempt champion"). One champion
      per season, so leaving a champion out = leaving its season out. Baselines flag the same number of teams per
      season: top-N pre-tournament AdjEM, and top-K offense and top-K defense with K set to flag N.
  (3) Non-D-I games per season in our DB vs Torvik's records.
"""

from __future__ import annotations

import math
from datetime import date
from pathlib import Path

import numpy as np

from backtesting.scorecard import torvik as tv
from backtesting.scorecard.s1 import losses, paired, summarise
from backtesting.walkforward import data as wd
from backtesting.walkforward.run import ALL_SEASONS, COUNTED, neutral_forecast

CB_SEASONS = [y for y in range(2005, 2027) if y != 2020]
EXEMPT = {(2011, "Connecticut"), (2014, "Connecticut")}
TRAP_GRID = [round(q, 4) for q in np.arange(0.900, 0.99751, 0.0025)]


# ── (1) matchup ──────────────────────────────────────────────────────────────────────────────────────────────

def matchup_season(y: int, z) -> dict:
    ids = wd.d1_team_set(y)
    ev = wd.load_eval_games(y, ids)
    act = ev.home_score - ev.away_score
    if not np.array_equal(act, z[f"{y}_actual"]):
        raise SystemExit(f"{y}: walk-forward games differ from games_tuned.npz")
    index = {t: i for i, t in enumerate(ids)}
    L = np.full((len(ids), 3), np.nan)
    for t, v in wd.stored_final_ratings(y - 1).items():
        if t in index:
            L[index[t]] = v
    prev_avg = wd.stored_nat_avg(y - 1)["avg_ortg"]
    h, a = ev.home, ev.away
    m0, tot = neutral_forecast(L[h, 0], L[h, 1], L[h, 2], L[a, 0], L[a, 1], L[a, 2], prev_avg)
    last = z[f"{y}_last"]
    ok = ~np.isnan(last)
    check = float(np.nanmax(np.abs(m0[ok] + z[f"{y}_hca"][ok] - last[ok]))) if ok.any() else 0.0
    return {"year": y, "act": act, "act_total": z[f"{y}_actual_total"], "month": z[f"{y}_month"],
            "model": z[f"{y}_model"], "model_p": z[f"{y}_model_p"], "last": last, "last_p": z[f"{y}_last_p"],
            "home": z[f"{y}_home"], "home_p": z[f"{y}_home_p"], "total": z[f"{y}_total"],
            "last_total": np.where(ok, tot, np.nan), "const_total": z[f"{y}_const_total"],
            "last_margin_check": check}


def matchup_tables(M: dict) -> dict:
    def tot_summary(pred, act):
        return {"n": int(len(act)), "mae": float(np.abs(pred - act).mean()), "bias": float((pred - act).mean())}

    per, dm = [], {"last": [], "home": []}
    db = {"last": [], "home": []}
    dt = {"last": [], "const": []}
    for y in ALL_SEASONS:
        s = M[y]
        row = {"season": y, "counted": y in COUNTED, "last_margin_check": s["last_margin_check"]}
        for f in ("model", "last", "home"):
            ok = ~np.isnan(s[f])
            row[f] = summarise(s[f][ok], s[f + "_p"][ok], s["act"][ok])
        ok = ~np.isnan(s["last"])
        row["model_on_last_games"] = summarise(s["model"][ok], s["model_p"][ok], s["act"][ok])
        for b in ("last", "home"):
            k = ~np.isnan(s[b])
            lm, lb = losses(s["model"][k], s["model_p"][k], s["act"][k]), losses(s[b][k], s[b + "_p"][k], s["act"][k])
            dmae, dbr = lm["abs"] - lb["abs"], lm["brier"] - lb["brier"]
            row[f"vs_{b}"] = {"mae": paired([(y, dmae)]), "brier": paired([(y, dbr)])}
            if y in COUNTED:
                dm[b].append((y, dmae)); db[b].append((y, dbr))
        kt = ~np.isnan(s["last_total"])
        row["totals"] = {"model": tot_summary(s["total"], s["act_total"]),
                         "last": tot_summary(s["last_total"][kt], s["act_total"][kt]),
                         "model_on_last_games": tot_summary(s["total"][kt], s["act_total"][kt]),
                         "const": tot_summary(s["const_total"], s["act_total"])}
        dlast = np.abs(s["total"][kt] - s["act_total"][kt]) - np.abs(s["last_total"][kt] - s["act_total"][kt])
        dconst = np.abs(s["total"] - s["act_total"]) - np.abs(s["const_total"] - s["act_total"])
        row["totals"]["vs_last"] = paired([(y, dlast)])
        row["totals"]["vs_const"] = paired([(y, dconst)])
        if y in COUNTED:
            dt["last"].append((y, dlast)); dt["const"].append((y, dconst))
        per.append(row)

    cat = lambda f: np.concatenate([M[y][f] for y in COUNTED])  # noqa: E731
    pooled = {}
    for f in ("model", "last", "home"):
        m, p, a = cat(f), cat(f + "_p"), cat("act")
        ok = ~np.isnan(m)
        pooled[f] = summarise(m[ok], p[ok], a[ok])
    pooled["vs"] = {b: {"mae": paired(dm[b]), "brier": paired(db[b])} for b in ("last", "home")}
    at, tt, lt, ct = cat("act_total"), cat("total"), cat("last_total"), cat("const_total")
    kt = ~np.isnan(lt)
    pooled["totals"] = {"model": tot_summary(tt, at), "last": tot_summary(lt[kt], at[kt]),
                        "model_on_last_games": tot_summary(tt[kt], at[kt]), "const": tot_summary(ct, at),
                        "vs_last": paired(dt["last"]), "vs_const": paired(dt["const"])}
    month = []
    for mo, name in ((11, "Nov"), (12, "Dec"), (1, "Jan"), (2, "Feb"), (3, "Mar")):
        k = cat("month") == mo
        ok = k & ~np.isnan(cat("last"))
        row = {"month": name}
        for f in ("model", "last", "home"):
            m = cat(f)
            kk = ok if f != "home" else k
            row[f] = summarise(m[kk], cat(f + "_p")[kk], cat("act")[kk])
        month.append(row)
    return {"per_season": per, "pooled": pooled, "by_month": month}


# ── (2) leave-one-champion-out ───────────────────────────────────────────────────────────────────────────────

def load_cb_seasons() -> dict:
    """season -> dict of pre-tournament rows and per-team check values (higher = better)."""
    from api.crystal_ball_views import _build_season_context
    from api.trapezoid_views import compute_trapezoid_boundaries, is_inside_trapezoid
    from backtesting.management.commands.backtest_checklist import load_season_data
    import api.trapezoid_config as tc
    import api.trapezoid_views as tvw

    out = {}
    for y, (ratings, metrics_map) in load_season_data().items():
        ctx = _build_season_context(ratings, metrics_map)
        st = ctx["stats"]
        z = lambda v, k: (v - st[k + "_mean"]) / st[k + "_std"] if (v is not None and st[k + "_std"]) else -math.inf  # noqa: E731
        teams = []
        for r in ratings:
            m = metrics_map.get(r.team_id)
            g = r.games_played or 0
            ft = (m.total_ftm / m.total_fta) if (m and m.total_fta) else None
            fg3 = (m.total_fg3m / m.total_fg3a) if (m and m.total_fg3a) else None
            teams.append({
                "team_id": r.team_id, "name": r.team.name, "finish": r.tournament_finish,
                "adj_em": r.adj_em, "adj_o": r.adj_o, "adj_d": r.adj_d, "adj_tempo": r.adj_tempo,
                "em_rank": ctx["em_ranks"][r.team_id], "off_rank": ctx["off_ranks"][r.team_id],
                "def_rank": ctx["def_ranks"][r.team_id],
                "v": {
                    "z_adjo": z(r.adj_o, "adjo"), "z_adjd_neg": -z(r.adj_d, "adjd"), "z_adjem": z(r.adj_em, "adjem"),
                    "title_favorite": -ctx["em_ranks"][r.team_id],
                    "win_pct": z((r.wins / g) if g else 0.0, "win_pct"),
                    "off_rank": -ctx["off_ranks"][r.team_id], "def_rank": -ctx["def_ranks"][r.team_id],
                    "three_point_pct": z(fg3, "fg3_pct") if fg3 is not None else -math.inf,
                    "elite_adjem": z(r.adj_em, "adjem"),
                    "ap_poll_week6": -r.ap_poll_week6 if r.ap_poll_week6 is not None else -math.inf,
                    "efg_margin": z(r.adj_efg_margin, "efg"), "ftr_margin": z(r.adj_ftr_margin, "ftr"),
                    "rebounding_edge": z(r.adj_reb_edge, "reb"), "turnover_edge": z(r.adj_tov_edge, "tov"),
                    "four_factor_index": z(r.ffi_adj, "ffi"),
                    "wab": (r.wab * 32 / min(g, 32)) if (r.wab is not None and g) else -math.inf,
                    "ft_pct": z(ft, "ft_pct") if ft is not None else -math.inf,
                },
            })
        # trapezoid membership at each bottom quantile on the grid (other shape constants fixed)
        tempo = np.array([r.adj_tempo for r in ratings]); em = np.array([r.adj_em for r in ratings])
        inside = {}
        saved = tvw.Q_BOT_EM
        try:
            for q in TRAP_GRID + [tc.Q_BOT_EM]:
                tvw.Q_BOT_EM = q
                trap = compute_trapezoid_boundaries(tempo, em)
                inside[q] = np.array([is_inside_trapezoid(t["adj_tempo"], t["adj_em"], trap) for t in teams])
        finally:
            tvw.Q_BOT_EM = saved
        champ = next((i for i, t in enumerate(teams) if t["finish"] == "Champ"), None)
        out[y] = {"teams": teams, "inside": inside, "champ": champ,
                  "exempt": champ is not None and (y, teams[champ]["name"]) in EXEMPT}
    return out


SCALAR = ["title_favorite", "win_pct", "off_rank", "def_rank", "three_point_pct", "elite_adjem", "ap_poll_week6",
          "efg_margin", "ftr_margin", "rebounding_edge", "turnover_edge", "four_factor_index", "wab", "ft_pct"]
BD_EM = 2.50          # balanced dominance: the AdjEM-z branch is a fixed proxy ("for 30.0"), not champion-set

CURRENT = {"title_favorite": -22, "win_pct": 1.31, "off_rank": -16, "def_rank": -45, "three_point_pct": -0.53,
           "elite_adjem": 1.76, "ap_poll_week6": -12, "efg_margin": 1.36, "ftr_margin": -0.58,
           "rebounding_edge": 0.20, "turnover_edge": 0.11, "four_factor_index": 2.01, "wab": 4.6 + 1e-9,
           "ft_pct": -0.50, "bd_o": 1.66, "bd_d": 1.23, "trap_q": 0.97}


def fit_thresholds(D: dict, train: list[int]) -> dict:
    champs = [D[y]["teams"][D[y]["champ"]] for y in train]
    th = {k: min(c["v"][k] for c in champs) for k in SCALAR}
    need = [c for c in champs if c["v"]["z_adjem"] < BD_EM]
    th["bd_o"] = min((c["v"]["z_adjo"] for c in need), default=-math.inf)
    th["bd_d"] = min((c["v"]["z_adjd_neg"] for c in need), default=-math.inf)
    ok_q = [q for q in TRAP_GRID if all(D[y]["inside"][q][D[y]["champ"]] for y in train)]
    th["trap_q"] = max(ok_q) if ok_q else min(TRAP_GRID)
    return th


def shift_thresholds(th_train: dict, full: dict) -> dict:
    """Variant B: keep the shipped thresholds' slack. Each shipped threshold moves by as much as the strict refit
    moves when the champion is left out (zero unless that champion set the weakest value)."""
    out = {k: CURRENT[k] + (th_train[k] - full[k]) for k in CURRENT}
    q = round(CURRENT["trap_q"] + (th_train["trap_q"] - full["trap_q"]), 4)
    out["trap_q"] = min(TRAP_GRID, key=lambda g: abs(g - q))
    return out


def crystal_pass(D: dict, y: int, th: dict) -> np.ndarray:
    T = D[y]["teams"]
    ins = D[y]["inside"][th["trap_q"]]
    out = np.zeros(len(T), bool)
    for i, t in enumerate(T):
        v = t["v"]
        bd = (v["z_adjo"] >= th["bd_o"] and v["z_adjd_neg"] >= th["bd_d"]) or v["z_adjem"] >= BD_EM
        out[i] = ins[i] and bd and all(v[k] >= th[k] for k in SCALAR)
    return out


def landscape_dist(D: dict, y: int) -> np.ndarray:
    """Distance below the reference (mean of the top-3 0.1-rounded AdjEM) of each team's 0.1-rounded AdjEM."""
    nets = np.array([round(t["adj_em"], 1) for t in D[y]["teams"]])
    ref = float(np.mean(sorted(nets, reverse=True)[:3]))
    return np.round(ref - nets, 6)


def baselines(D: dict, y: int, n: int) -> dict:
    T = D[y]["teams"]
    em_order = sorted(range(len(T)), key=lambda i: (-T[i]["adj_em"], T[i]["team_id"]))
    top_em = np.zeros(len(T), bool); top_em[em_order[:n]] = True
    od_order = sorted(range(len(T)), key=lambda i: (max(T[i]["off_rank"], T[i]["def_rank"]), -T[i]["adj_em"]))
    top_od = np.zeros(len(T), bool); top_od[od_order[:n]] = True
    lit = np.array([t["off_rank"] <= 25 and t["def_rank"] <= 25 for t in T])
    return {"top_adjem": top_em, "top_k_off_and_def": top_od, "top25_off_and_def_literal": lit}


def rates(D: dict, flags: dict) -> dict:
    """flags: season -> bool array. Champion recall, passers per season, title and Final Four rates."""
    champs = flagged = titles = ff = 0
    nonex = nonex_hit = 0
    per = []
    for y in CB_SEASONS:
        f = flags[y]
        T = D[y]["teams"]
        c = D[y]["champ"]
        hit = bool(f[c])
        champs += hit
        if not D[y]["exempt"]:
            nonex += 1; nonex_hit += hit
        n = int(f.sum()); flagged += n
        titles += hit
        ff += sum(1 for i in np.flatnonzero(f) if T[i]["finish"] in ("Champ", "Runner-Up", "Final Four"))
        per.append(n)
    return {"champions": champs, "seasons": len(CB_SEASONS), "nonexempt_champions": nonex_hit, "nonexempt": nonex,
            "flagged": flagged, "per_season_mean": flagged / len(CB_SEASONS), "per_season_min": min(per),
            "per_season_max": max(per), "per_season": dict(zip(CB_SEASONS, per)),
            "title_rate": titles / flagged if flagged else None, "final_four_rate": ff / flagged if flagged else None,
            "final_four_teams": ff}


def loco(D: dict) -> dict:
    nonex = [y for y in CB_SEASONS if not D[y]["exempt"]]
    full = fit_thresholds(D, nonex)
    full_delta = max(float(landscape_dist(D, t)[D[t]["champ"]]) for t in nonex)
    models = {"crystal_ball": {}, "trapezoid": {}, "landscape_title": {}}
    models_b = {"crystal_ball": {}, "trapezoid": {}, "landscape_title": {}}
    insample = {"crystal_ball": {}, "trapezoid": {}, "landscape_title": {}}
    per_champ = []
    folds = {}
    for y in CB_SEASONS:
        train = [t for t in nonex if t != y]
        th = fit_thresholds(D, train)
        folds[y] = th
        dist = landscape_dist(D, y)
        delta_tr = max(float(landscape_dist(D, t)[D[t]["champ"]]) for t in train)
        models["crystal_ball"][y] = crystal_pass(D, y, th)
        models["trapezoid"][y] = D[y]["inside"][th["trap_q"]]
        models["landscape_title"][y] = dist <= delta_tr + 1e-9
        thb = shift_thresholds(th, full)
        models_b["crystal_ball"][y] = crystal_pass(D, y, thb)
        models_b["trapezoid"][y] = D[y]["inside"][thb["trap_q"]]
        models_b["landscape_title"][y] = dist <= 4.6 + (delta_tr - full_delta) + 1e-9
        insample["crystal_ball"][y] = crystal_pass(D, y, CURRENT)
        insample["trapezoid"][y] = D[y]["inside"][CURRENT["trap_q"]]
        insample["landscape_title"][y] = dist <= 4.6 + 1e-9
        c = D[y]["champ"]
        failed = [k for k in SCALAR if D[y]["teams"][c]["v"][k] < th[k]]
        v = D[y]["teams"][c]["v"]
        if not ((v["z_adjo"] >= th["bd_o"] and v["z_adjd_neg"] >= th["bd_d"]) or v["z_adjem"] >= BD_EM):
            failed.append("balanced_dominance")
        if not D[y]["inside"][th["trap_q"]][c]:
            failed.append("trapezoid")
        per_champ.append({"season": y, "champion": D[y]["teams"][c]["name"], "exempt": D[y]["exempt"],
                          "crystal_ball": bool(models["crystal_ball"][y][c]), "failed_checks": failed,
                          "trapezoid": bool(models["trapezoid"][y][c]), "trap_q": th["trap_q"],
                          "landscape_title": bool(models["landscape_title"][y][c]),
                          "crystal_ball_b": bool(models_b["crystal_ball"][y][c]),
                          "failed_checks_b": [k for k in SCALAR if D[y]["teams"][c]["v"][k] < thb[k]]
                          + ([] if D[y]["inside"][thb["trap_q"]][c] else ["trapezoid"])
                          + ([] if ((v["z_adjo"] >= thb["bd_o"] and v["z_adjd_neg"] >= thb["bd_d"]) or v["z_adjem"] >= BD_EM)
                             else ["balanced_dominance"]),
                          "trapezoid_b": bool(models_b["trapezoid"][y][c]), "trap_q_b": thb["trap_q"],
                          "landscape_title_b": bool(models_b["landscape_title"][y][c]),
                          "landscape_delta": delta_tr, "champion_distance": float(dist[c])})
    res = {}
    for name in models:
        for mode, flags in (("loco", models[name]), ("loco_keep_slack", models_b[name]),
                            ("in_sample", insample[name])):
            r = {"model": rates(D, flags)}
            base = {k: {} for k in ("top_adjem", "top_k_off_and_def", "top25_off_and_def_literal")}
            for y in CB_SEASONS:
                b = baselines(D, y, int(flags[y].sum()))
                for k in base:
                    base[k][y] = b[k]
            for k in base:
                r[k] = rates(D, base[k])
            res.setdefault(name, {})[mode] = r
    return {"results": res, "per_champion": per_champ, "full_fit": full, "current": CURRENT,
            "landscape_full_delta": max(float(landscape_dist(D, t)[D[t]["champ"]]) for t in nonex),
            "fold_thresholds": folds}


# ── (3) non-D-I games ────────────────────────────────────────────────────────────────────────────────────────

def non_d1_counts(cache_dir: Path, years=range(2015, 2027)) -> list[dict]:
    from django.db.models import Q
    from ncaa.models import Game
    from ncaa.utils.played_games import played_games_q
    from ncaa.models import TeamSeasonRatings
    rows = []
    for y in years:
        ids = wd.d1_team_set(y)
        idx = {t: i for i, t in enumerate(ids)}
        games = list(Game.objects.filter(Q(season_year=y, status="final", home_score__isnull=False) & played_games_q())
                     .values_list("game_date", "home_team_id", "away_team_id"))
        last_day = max(g[0] for g in games if g[1] in idx and g[2] in idx).toordinal()
        d1_tg = np.zeros(len(ids)); nd1_tg = np.zeros(len(ids))
        nd1_games = 0
        for d, h, a in games:
            hi, ai = h in idx, a in idx
            if hi and ai:
                d1_tg[idx[h]] += 1; d1_tg[idx[a]] += 1
            elif hi or ai:
                nd1_games += 1
                nd1_tg[idx[h] if hi else idx[a]] += 1
        ts = tv.load_season(cache_dir, y, ids)
        k = tv.file_on_or_before(ts, last_day)
        tg = ts.games[k]
        ok = ~np.isnan(tg)
        excess = tg[ok] - d1_tg[ok]
        rec = dict(TeamSeasonRatings.all_objects.filter(season__year=y, is_pre_tournament=False)
                   .values_list("team_id", "games_played"))
        stored = np.array([rec.get(t, np.nan) for t in ids])
        rows.append({
            "season": y, "torvik_counts_non_d1": bool(y >= 2020), "torvik_file": date.fromordinal(int(ts.dates[k])).isoformat(),
            "our_non_d1_games": int(nd1_games), "our_teams_with_non_d1": int((nd1_tg > 0).sum()),
            "torvik_minus_our_d1": int(excess.sum()), "torvik_teams_with_excess": int((excess > 0).sum()),
            "torvik_teams_with_deficit": int((excess < 0).sum()),
            "teams": int(ok.sum()),
            "stored_games_played_minus_our_all": int(np.nansum(stored - (d1_tg + nd1_tg))),
        })
    return rows
