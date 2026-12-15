"""
Scorecard S5 (local DB read-only): NBA player metrics.

(1) NBA MPR (native-1) vs 538 RAPTOR / PREDATOR (fivethirtyeight/data nba-raptor, CC BY 4.0) and LEBRON (local
    data/nba/lebron-data-{year}.csv) on next-season stint prediction with the existing scorer
    (nba.analytics.eval_stints: rows from build_nba_observations, possession-weighted squared error per 100,
    intercept and home sign refit per candidate, unrated players 0). Source season Y's ratings score season Y+1's
    stints. Panels restrict every candidate to the same players (the intersection of the panel's sources for
    Y) so all candidates are scored on the same stints with the same rated players. Players are joined on NBA
    person id; RAPTOR carries Basketball-Reference ids, mapped to NBA ids by name within season and franchise
    (crosswalk below, match rates reported). DARKO is not used (no stated terms; see the S5 note).

    Also a scale-calibrated variant: each candidate's ratings times one slope fitted on the panel's other target
    seasons (leave-one-season-out), since the scorer fits no slope and the sources differ in spread.

(2) NBA Wins Added closure: team-season sums of stored wins_added (each player's split over teams by regular-season
    seconds) vs actual wins and schedule-adjusted wins (wins minus an average team's expected wins on the same
    schedule), per 82 games; and RAPTOR regular-season WAR team sums on the same team-seasons.
"""

from __future__ import annotations

import csv
import math
import pickle
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from scipy import sparse
from scipy.stats import norm

RUNS = Path.home() / "Workspace/macfax-runs/scorecard-s5"
RAPTOR_DIR = RUNS / "538"
LEBRON_DIR = Path(__file__).resolve().parents[3] / "data/nba"
CACHE = RUNS / "cache"

MPR_YEARS = list(range(2006, 2027))       # sources with a full next season of stints (2026 -> 2027 is partial)
PARTIAL_TARGET = 2027
RAPTOR_YEARS = list(range(2006, 2023))    # GitHub files end 2021-22; 2022-23 lives off GitHub (not used)
LEBRON_YEARS = list(range(2016, 2027))
SIGMA = 12.0

# Basketball-Reference team code -> our franchise abbreviation
FRANCHISE = {"BRK": "BKN", "NJN": "BKN", "NOH": "NOP", "NOK": "NOP", "SEA": "OKC", "PHO": "PHX", "CHO": "CHA"}


def franchise(code: str) -> str:
    return FRANCHISE.get(code, code)


# ── rating sources ───────────────────────────────────────────────────────────────────────────────────────────────

def mpr_ratings(y: int) -> dict[int, tuple[float, float]]:
    from nba.models import NBAPlayerSeasonStats
    return {pid: (o, d) for pid, o, d in NBAPlayerSeasonStats.objects.filter(
        season__year=y, season_type="regular", bpr_model="native-1", obpr__isnull=False, dbpr__isnull=False,
    ).values_list("player__player_id", "obpr", "dbpr")}


def season_minutes(y: int) -> dict[int, float]:
    from nba.models import NBAPlayerSeasonStats
    return {pid: (m or 0.0) * (g or 0) for pid, m, g in NBAPlayerSeasonStats.objects.filter(
        season__year=y, season_type="regular").values_list("player__player_id", "mpg", "gp")}


def lebron_ratings(y: int) -> dict[int, tuple[float, float]]:
    """{nba_id: (O-LEBRON, D-LEBRON)}; one row per player in these files (checked: duplicates raise)."""
    out = {}
    with open(LEBRON_DIR / f"lebron-data-{y}.csv", newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            pid = int(r.get("nba_id") or r.get("_id"))
            if pid in out:
                raise ValueError(f"LEBRON {y}: duplicate id {pid}")
            out[pid] = (float(r["O-LEBRON"]), float(r["D-LEBRON"]))
    return out


def _norm(name: str) -> str:
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[.'’`\-]", "", s)
    toks = [t for t in s.split() if t not in {"jr", "sr", "ii", "iii", "iv", "v"}]
    return " ".join(toks)


def db_rosters(years: list[int]) -> dict[tuple[int, str], dict[int, str]]:
    """(season, franchise abbreviation) -> {nba_id: name} from regular-season box scores with minutes."""
    from nba.models import NBAPlayerGameStats
    out = defaultdict(dict)
    for y, ab, pid, name in NBAPlayerGameStats.objects.filter(
            game__season__year__in=years, game__counts_toward_regular_season=True, seconds_played__gt=0,
    ).values_list("game__season__year", "team__abbreviation", "player__player_id", "player__name").distinct():
        out[(y, ab)][pid] = name
    return out


def raptor_crosswalk(years: list[int] = RAPTOR_YEARS) -> tuple[dict[str, int], dict]:
    """bbref id -> NBA person id. Each RAPTOR regular-season (player, season, team) row is matched inside our
    roster for that season and franchise: exact normalised name, else unique same last name and first initial;
    a bbref id takes the NBA id most of its rows matched. Returns (map, stats)."""
    rosters = db_rosters(years)
    by_season = defaultdict(dict)
    for (y, _), m in rosters.items():
        by_season[y].update(m)
    votes = defaultdict(Counter)
    rows = 0
    with open(RAPTOR_DIR / "historical_RAPTOR_by_team.csv", newline="") as f:
        for r in csv.DictReader(f):
            y = int(r["season"])
            if y not in years or r["season_type"] != "RS":
                continue
            rows += 1
            nm = _norm(r["player_name"])
            pid = None
            for pool in (rosters.get((y, franchise(r["team"])), {}), by_season[y]):
                exact = [p for p, n in pool.items() if _norm(n) == nm]
                if len(exact) == 1:
                    pid = exact[0]
                    break
                parts = nm.split()
                if parts:
                    loose = [p for p, n in pool.items()
                             if _norm(n).split()[-1:] == parts[-1:] and _norm(n)[:1] == nm[:1]]
                    if len(loose) == 1:
                        pid = loose[0]
                        break
            if pid is not None:
                votes[r["player_id"]][pid] += 1
    cw = {b: c.most_common(1)[0][0] for b, c in votes.items()}
    conflicts = sum(1 for c in votes.values() if len(c) > 1)
    dup_targets = sum(1 for _, n in Counter(cw.values()).items() if n > 1)
    return cw, {"rs_rows": rows, "ids_mapped": len(cw), "ids_with_conflicting_votes": conflicts,
                "nba_ids_claimed_twice": dup_targets}


def raptor_ratings(cw: dict[str, int]) -> tuple[dict, dict, dict]:
    """({year: {nba_id: (raptor_o, raptor_d)}}, same for PREDATOR, per-year mapping coverage by possessions)."""
    rap, pred, cov = defaultdict(dict), defaultdict(dict), {}
    tot, hit = Counter(), Counter()
    with open(RAPTOR_DIR / "historical_RAPTOR_by_player.csv", newline="") as f:
        for r in csv.DictReader(f):
            y = int(r["season"])
            if y not in RAPTOR_YEARS:
                continue
            poss = float(r["poss"] or 0)
            tot[y] += poss
            pid = cw.get(r["player_id"])
            if pid is None:
                continue
            hit[y] += poss
            rap[y][pid] = (float(r["raptor_offense"]), float(r["raptor_defense"]))
            pred[y][pid] = (float(r["predator_offense"]), float(r["predator_defense"]))
    for y in RAPTOR_YEARS:
        cov[y] = {"poss_share_mapped": hit[y] / tot[y] if tot[y] else None, "players": len(rap[y])}
    return dict(rap), dict(pred), cov


# ── stint scoring ────────────────────────────────────────────────────────────────────────────────────────────────

def stint_data(t: int) -> dict:
    """Season t's scorer rows as arrays: y, w, s, sparse offense/defense incidence, per-row game index."""
    from nba.analytics.eval_stints import stint_rows
    from nba.analytics.rapm import MIN_OBS_POSS, build_nba_observations
    CACHE.mkdir(parents=True, exist_ok=True)
    p = CACHE / f"stints_{t}.pkl"
    if p.exists():
        return pickle.load(open(p, "rb"))
    obs = build_nba_observations(t)
    rows = stint_rows(obs)
    gids = [ob["game_id"] for ob in obs for side in ("home_poss", "away_poss") if ob[side] >= MIN_OBS_POSS]
    assert len(gids) == len(rows)
    players = sorted({p for r in rows for p in r[3] + r[4]})
    col = {p: i for i, p in enumerate(players)}

    def inc(k):
        ri = [i for i, r in enumerate(rows) for _ in r[k]]
        ci = [col[p] for r in rows for p in r[k]]
        return sparse.csr_matrix((np.ones(len(ri)), (ri, ci)), shape=(len(rows), len(players)))
    codes, idx = np.unique(np.array(gids), return_inverse=True)
    d = {"y": np.array([r[0] for r in rows]), "w": np.array([r[1] for r in rows]),
         "s": np.array([r[2] for r in rows]), "XO": inc(3), "XD": inc(4), "players": players,
         "game_idx": idx, "n_games": len(codes)}
    pickle.dump(d, open(p, "wb"))
    return d


def _proj(v: np.ndarray, w: np.ndarray, s: np.ndarray) -> np.ndarray:
    """v minus its possession-weighted least-squares fit on [1, s] (the scorer's intercept and home sign)."""
    X = np.column_stack([np.ones_like(s), s])
    sw = np.sqrt(w)
    beta, *_ = np.linalg.lstsq(X * sw[:, None], v * sw, rcond=None)
    return v - X @ beta


def player_term(d: dict, ratings: dict[int, tuple[float, float]]) -> np.ndarray:
    o = np.array([ratings.get(p, (0.0, 0.0))[0] for p in d["players"]])
    de = np.array([ratings.get(p, (0.0, 0.0))[1] for p in d["players"]])
    return d["XO"] @ o - d["XD"] @ de


def game_sq(d: dict, pl: np.ndarray, k: float = 1.0) -> np.ndarray:
    """Per-game sum of w * residual^2 for prediction k * pl plus the refitted intercept and home term (k = 1 and
    pl = 0 reproduce eval_stints.score's mse and mse_zero once divided by total weight)."""
    e = _proj(d["y"] - k * pl, d["w"], d["s"])
    return np.bincount(d["game_idx"], weights=d["w"] * e ** 2, minlength=d["n_games"])


def game_w(d: dict) -> np.ndarray:
    return np.bincount(d["game_idx"], weights=d["w"], minlength=d["n_games"])


def wpaired(per: list[tuple[int, np.ndarray, np.ndarray]]) -> dict:
    """per: (season, per-game weighted squared-error difference A - B, per-game weight). Pooled possession-weighted
    MSE difference; game-clustered SE (as the T.1 analysis); season-block SE (seasons as clusters)."""
    per = [x for x in per if len(x[1])]
    d = np.concatenate([x[1] for x in per])
    w = np.concatenate([x[2] for x in per])
    W, G, S = w.sum(), len(d), len(per)
    D = d.sum() / W
    se_game = math.sqrt(G / (G - 1) * float(((d - D * w) ** 2).sum())) / W
    rs = np.array([x[1].sum() - D * x[2].sum() for x in per])
    se_block = math.sqrt(S / (S - 1) * float((rs ** 2).sum())) / W if S > 1 else math.nan
    seasons = []
    for y, dy, wy in per:
        Dy, g = dy.sum() / wy.sum(), len(dy)
        seasons.append({"season": y, "delta": float(Dy), "games": g,
                        "se": math.sqrt(g / (g - 1) * float(((dy - Dy * wy) ** 2).sum())) / wy.sum()})
    return {"delta": float(D), "se_game": se_game, "se_block": se_block, "games": G, "seasons_n": S,
            "season_wins": sum(1 for x in seasons if x["delta"] < 0), "seasons": seasons}


def panel(name: str, sources: dict[str, dict[int, dict]], years: list[int], common: bool, log=print,
          min_minutes: float = 0.0) -> dict:
    """sources: {label: {source year: ratings}}. Scores each source year's ratings on year+1 stints. common=True
    keeps only players every source rates that year; min_minutes > 0 also drops players under that many
    regular-season minutes in Y (our box scores). Returns per-season gains, MSEs and paired MPR - other."""
    labels = list(sources)
    res = {"name": name, "labels": labels, "common": common, "seasons": [], "pl": {}}
    sq, sq0, wg, pls, dd = {c: {} for c in labels}, {}, {}, {c: {} for c in labels}, {}
    for y in years:
        t = y + 1
        if not all(y in sources[c] for c in labels):
            continue
        d = stint_data(t)
        dd[y] = d
        keep = set.intersection(*(set(sources[c][y]) for c in labels)) if common else None
        if min_minutes:
            mins = season_minutes(y)
            keep = {p for p in keep if mins.get(p, 0.0) >= min_minutes}
        rated = {c: ({p: v for p, v in sources[c][y].items() if p in keep} if common else sources[c][y])
                 for c in labels}
        wg[y] = game_w(d)
        sq0[y] = game_sq(d, np.zeros_like(d["y"]))
        W = wg[y].sum()
        # possession share of stint player-slots covered by the rated set
        slots = np.asarray(d["XO"].multiply(d["w"][:, None]).sum(axis=0)).ravel()
        row = {"source": y, "target": t, "partial": t == PARTIAL_TARGET, "games": d["n_games"],
               "poss": float(W), "mse_zero": float(sq0[y].sum() / W)}
        for c in labels:
            pl = player_term(d, rated[c])
            pls[c][y] = pl
            sq[c][y] = game_sq(d, pl)
            row[c] = {"players": len(rated[c]), "mse": float(sq[c][y].sum() / W),
                      "gain": float((sq0[y].sum() - sq[c][y].sum()) / W),
                      "slot_share": float(sum(slots[i] for i, p in enumerate(d["players"]) if p in rated[c])
                                          / slots.sum())}
        res["seasons"].append(row)
        log(f"  {name}: {y}->{t} " + " ".join(f"{c} {row[c]['gain']:.2f}" for c in labels))
    full = [y for y in sq0 if y + 1 != PARTIAL_TARGET]
    # leave-one-season-out slope per candidate (fitted on the panel's other full target seasons)
    ab = {c: {y: (float((dd[y]["w"] * _proj(pls[c][y], dd[y]["w"], dd[y]["s"])
                         * _proj(dd[y]["y"], dd[y]["w"], dd[y]["s"])).sum()),
                  float((dd[y]["w"] * _proj(pls[c][y], dd[y]["w"], dd[y]["s"]) ** 2).sum()))
              for y in sq0} for c in labels}
    sqk, kk = {c: {} for c in labels}, {c: {} for c in labels}
    for c in labels:
        for y in sq0:
            oth = [x for x in full if x != y]
            k = sum(ab[c][x][0] for x in oth) / sum(ab[c][x][1] for x in oth)
            kk[c][y] = k
            sqk[c][y] = game_sq(dd[y], pls[c][y], k)
        res["pl"][c] = {"slope_full_sample": sum(ab[c][x][0] for x in full) / sum(ab[c][x][1] for x in full)}
    for row in res["seasons"]:
        y = row["source"]
        for c in labels:
            row[c]["slope_loso"] = kk[c][y]
            row[c]["gain_calibrated"] = float((sq0[y].sum() - sqk[c][y].sum()) / wg[y].sum())
    pooled = {}
    for c in labels:
        W = sum(wg[y].sum() for y in full)
        pooled[c] = {"gain": float(sum(sq0[y].sum() - sq[c][y].sum() for y in full) / W),
                     "gain_calibrated": float(sum(sq0[y].sum() - sqk[c][y].sum() for y in full) / W)}
    res["pooled"] = pooled
    res["full_seasons"] = full
    res["paired"] = {}
    a = labels[0]
    for b in labels[1:]:
        res["paired"][f"{a} - {b}"] = wpaired([(y, sq[a][y] - sq[b][y], wg[y]) for y in full])
        res["paired"][f"{a} - {b} (calibrated)"] = wpaired([(y, sqk[a][y] - sqk[b][y], wg[y]) for y in full])
        p = PARTIAL_TARGET - 1
        if p in sq0:
            res["paired"][f"{a} - {b} (partial {PARTIAL_TARGET})"] = _single(p, sq[a][p] - sq[b][p], wg[p])
    return res


def _single(y: int, d: np.ndarray, w: np.ndarray) -> dict:
    D, g = d.sum() / w.sum(), len(d)
    return {"season": y, "delta": float(D), "games": g,
            "se_game": math.sqrt(g / (g - 1) * float(((d - D * w) ** 2).sum())) / w.sum()}


def stints_part(log=print) -> dict:
    cw, cw_stats = raptor_crosswalk()
    rap, pred, cov = raptor_ratings(cw)
    mpr = {y: mpr_ratings(y) for y in MPR_YEARS}
    leb = {y: lebron_ratings(y) for y in LEBRON_YEARS}
    lebron_cov = {y: {"players": len(leb[y]), "in_db_season": len(set(leb[y]) & set(mpr[y]))} for y in LEBRON_YEARS}
    out = {"crosswalk": cw_stats, "raptor_coverage": cov, "lebron_coverage": lebron_cov}
    log("panel raptor")
    out["raptor"] = panel("raptor", {"MPR": mpr, "RAPTOR": rap, "PREDATOR": pred}, RAPTOR_YEARS, True, log)
    log("panel lebron")
    out["lebron"] = panel("lebron", {"MPR": mpr, "LEBRON": leb}, LEBRON_YEARS, True, log)
    log("panel all four")
    out["all"] = panel("all", {"MPR": mpr, "RAPTOR": rap, "PREDATOR": pred, "LEBRON": leb},
                       [y for y in LEBRON_YEARS if y in RAPTOR_YEARS], True, log)
    log("panel all four, >= 500 minutes")
    out["all_500"] = panel("all_500", {"MPR": mpr, "RAPTOR": rap, "PREDATOR": pred, "LEBRON": leb},
                           [y for y in LEBRON_YEARS if y in RAPTOR_YEARS], True, log, min_minutes=500)
    out["raptor_500"] = panel("raptor_500", {"MPR": mpr, "RAPTOR": rap, "PREDATOR": pred}, RAPTOR_YEARS, True, log,
                              min_minutes=500)
    log("panel own coverage")
    out["own_raptor"] = panel("own_raptor", {"MPR": mpr, "RAPTOR": rap}, RAPTOR_YEARS, False, log)
    out["own_lebron"] = panel("own_lebron", {"MPR": mpr, "LEBRON": leb}, LEBRON_YEARS, False, log)
    return out


# ── (2) Wins Added closure ───────────────────────────────────────────────────────────────────────────────────────

def team_results(y: int) -> dict[int, dict]:
    """Regular-season wins and games per team id; an average team's (net 0) expected wins on the same schedule:
    Φ((−opp adj_net · league pace / 100 + HCA · site) / 12), HCA = the season's mean home margin."""
    from nba.models import NBAGame, NBATeamSeasonRatings
    games = list(NBAGame.objects.filter(season__year=y, counts_toward_regular_season=True,
                                        home_score__isnull=False, away_score__isnull=False)
                 .values_list("home_team_id", "away_team_id", "home_score", "away_score"))
    tr = {t: (n, p) for t, n, p in NBATeamSeasonRatings.objects.filter(season__year=y, season_type="regular")
          .values_list("team_id", "adj_net", "pace")}
    pace = float(np.mean([p for _, p in tr.values() if p]))
    hca = float(np.mean([hs - as_ for _, _, hs, as_ in games]))
    out = defaultdict(lambda: {"w": 0, "g": 0, "exp_avg": 0.0})
    for h, a, hs, as_ in games:
        for t, o, win, site in ((h, a, hs > as_, 1), (a, h, as_ > hs, -1)):
            out[t]["g"] += 1
            out[t]["w"] += int(win)
            out[t]["exp_avg"] += float(norm.cdf((-(tr.get(o, (0.0, 0))[0] or 0.0) * pace / 100 + hca * site) / SIGMA))
    for t in out:
        out[t]["adj_net"] = tr.get(t, (None, 0))[0]
    return {"teams": dict(out), "hca": hca, "pace": pace}


def team_wadd(y: int) -> tuple[dict[int, float], dict]:
    """Team id -> Σ stored wins_added, each player's split by his regular-season seconds per team."""
    from django.db.models import Sum
    from nba.models import NBAPlayerGameStats, NBAPlayerSeasonStats
    secs = defaultdict(dict)
    for pid, tid, s in NBAPlayerGameStats.objects.filter(
            game__season__year=y, game__counts_toward_regular_season=True, seconds_played__gt=0,
    ).values("player_id", "team_id").annotate(s=Sum("seconds_played")).values_list("player_id", "team_id", "s"):
        secs[pid][tid] = s
    out, n, fallback, total = defaultdict(float), 0, 0, 0.0
    for pid, tid, wa in NBAPlayerSeasonStats.objects.filter(
            season__year=y, season_type="regular", wins_added__isnull=False).values_list(
            "player_id", "team_id", "wins_added"):
        n += 1
        total += wa
        sp = secs.get(pid)
        if sp:
            tot = sum(sp.values())
            for t, s in sp.items():
                out[t] += wa * s / tot
        elif tid is not None:
            fallback += 1
            out[tid] += wa
    return dict(out), {"players": n, "no_box_fallback": fallback, "league_sum": total}


def raptor_team_war() -> dict[int, dict[str, float]]:
    """{year: {franchise abbreviation: Σ RAPTOR war_reg_season}} from the by-team file, regular-season rows."""
    out = defaultdict(lambda: defaultdict(float))
    with open(RAPTOR_DIR / "historical_RAPTOR_by_team.csv", newline="") as f:
        for r in csv.DictReader(f):
            y = int(r["season"])
            if y in RAPTOR_YEARS and r["season_type"] == "RS":
                out[y][franchise(r["team"])] += float(r["war_reg_season"] or 0)
    return {y: dict(v) for y, v in out.items()}


def closure_fit(x: np.ndarray, yv: np.ndarray) -> dict:
    A = np.column_stack([x, np.ones_like(x)])
    b, *_ = np.linalg.lstsq(A, yv, rcond=None)
    res = yv - A @ b
    return {"n": int(len(x)), "slope": float(b[0]), "intercept": float(b[1]), "r": float(np.corrcoef(x, yv)[0, 1]),
            "rmse": float(math.sqrt((res ** 2).mean())), "mean_x": float(x.mean()), "mean_y": float(yv.mean())}


def within_fit(groups: list[tuple[np.ndarray, np.ndarray]]) -> dict:
    """Season fixed effects: pooled slope and r of season-demeaned y on season-demeaned x."""
    x = np.concatenate([g[0] - g[0].mean() for g in groups])
    yv = np.concatenate([g[1] - g[1].mean() for g in groups])
    b = float((x * yv).sum() / (x * x).sum())
    return {"n": int(len(x)), "slope": b, "r": float(np.corrcoef(x, yv)[0, 1]),
            "rmse": float(math.sqrt(((yv - b * x) ** 2).mean()))}


def wadd_part(log=print) -> dict:
    from nba.models import NBATeam
    abbr = dict(NBATeam.objects.values_list("id", "abbreviation"))
    war = raptor_team_war()
    seasons, groups = [], defaultdict(list)
    for y in MPR_YEARS + [PARTIAL_TARGET]:
        tw, info = team_wadd(y)
        TR = team_results(y)
        tr = TR["teams"]
        teams = sorted(t for t in tr if t in tw and tr[t]["g"] >= 10)
        g = np.array([tr[t]["g"] for t in teams], float)
        x = np.array([tw[t] for t in teams]) * 82 / g
        tgt = {"wins": np.array([tr[t]["w"] for t in teams]) * 82 / g,
               "schedule_adjusted": np.array([tr[t]["w"] - tr[t]["exp_avg"] for t in teams]) * 82 / g}
        net = np.array([tr[t]["adj_net"] or 0.0 for t in teams])
        row = {"season": y, "partial": y == PARTIAL_TARGET, "teams": len(teams), "games_mean": float(g.mean()),
               "hca": TR["hca"], **info}
        for k, v in tgt.items():
            row[k] = closure_fit(x, v)
            row[k + "_adj_net_reference"] = closure_fit(net, v)
            if y != PARTIAL_TARGET:
                groups[("wadd", k)].append((x, v))
                groups[("net", k)].append((net, v))
        if y in war:
            have = [i for i, t in enumerate(teams) if abbr[t] in war[y]]
            xr = np.array([war[y][abbr[teams[i]]] for i in have]) * 82 / g[have]
            row["raptor_teams"] = len(have)
            for k, v in tgt.items():
                row[k + "_raptor_war"] = closure_fit(xr, v[have])
                row[k + "_wadd_same_teams"] = closure_fit(x[have], v[have])
                groups[("raptor", k)].append((xr, v[have]))
                groups[("wadd_raptor_seasons", k)].append((x[have], v[have]))
        seasons.append(row)
        log(f"  W.Add {y}: r wins {row['wins']['r']:.3f} sched {row['schedule_adjusted']['r']:.3f}"
            + (f" | RAPTOR {row['wins_raptor_war']['r']:.3f}" if y in war else ""))
    pooled = {f"{a}|{k}": within_fit(v) for (a, k), v in groups.items()}
    return {"seasons": seasons, "pooled_within": pooled}
