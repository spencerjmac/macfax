"""
As-of rating solve, vectorised: the same arithmetic as compute_adjusted_ratings (the production solve) on
arrays, so a season can be solved at every daily cutoff and for every grid point in reasonable time.

Line references are to ncaa/management/commands/compute_adjusted_ratings.py at 86144e5. The closure check
(walkforward_ratings closure) compares this solve with that command's own --as-of output and with the stored
final ratings; nothing here is trusted without it.

A SeasonData holds one season's D-I v D-I team-game rows (both sides) sorted by date. solve(data, cutoff,
inputs) uses the rows dated on or before the cutoff, exactly as the command's --as-of path does.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date

import numpy as np

# Hard-coded in the production solve (not tuned; listed in the pre-registration)
IMP_C, IMP_FLOOR, CLOSE_M, BOOST_MAX = 40.0, 0.35, 12.0, 1.40          # :221-225
HOME_OFF, HOME_DEF = 0.9862, 1.0140                                     # :553-555
ELEV_PER_1000 = 0.001                                                   # :566-570
TIME_SCALE_CLIP = (0.80, 1.25)                                          # recency rescale clip
IMP_SCALE_CLIP = (0.85, 1.30)                                           # importance rescale clip


@dataclass
class SeasonData:
    year: int
    team_ids: np.ndarray            # team id per index (the solve's team set)
    team_elev: np.ndarray
    # team-game rows, sorted by date
    date: np.ndarray                # ordinal
    game: np.ndarray                # game id
    team: np.ndarray                # index into team_ids, -1 if not in the team set
    opp: np.ndarray                 # index, -1 if not in the team set
    fga: np.ndarray
    oreb: np.ndarray
    tov: np.ndarray
    fta: np.ndarray
    pts: np.ndarray
    opp_pts: np.ndarray             # NaN when the opponent row is missing
    opp_fga: np.ndarray
    opp_poss: np.ndarray
    minutes: np.ndarray             # stored minutes, else 40 + 5 per OT
    home_away: np.ndarray           # 'H' / 'A' / 'N'
    neutral: np.ndarray             # Game.neutral_site
    game_elev: np.ndarray
    opp_elev: np.ndarray            # Team.elevation of the opponent (0 if unset)
    # all final games of the season (any division), for the recency reference date and weights
    all_game_ids: np.ndarray = field(default_factory=lambda: np.zeros(0, np.int64))
    all_game_dates: np.ndarray = field(default_factory=lambda: np.zeros(0, np.int64))
    row_gidx: np.ndarray | None = None   # per team-game row, its index in all_game_ids (None: look up by id)
    # shooting box (P2d); the opponent's from its own row of the game (0 when missing)
    ftm: np.ndarray | None = None
    fg3m: np.ndarray | None = None
    fg3a: np.ndarray | None = None
    opp_ftm: np.ndarray | None = None
    opp_fta: np.ndarray | None = None
    opp_fg3m: np.ndarray | None = None
    opp_fg3a: np.ndarray | None = None

    @property
    def n_teams(self) -> int:
        return len(self.team_ids)


@dataclass
class SolveInputs:
    avg_ortg: float
    avg_pace: float
    shrink_floor: float
    shrink_ceiling: float
    shrink_decay: float
    recency_lambda: float
    importance: bool = True
    iterations: int = 150
    convergence: float = 0.001
    prior: dict | None = None         # team index -> (adj_o, adj_d); None = flat prior
    prior_decay_games: float = 30.0
    prior_min_coverage: float = 0.95
    init: str = "raw"                 # "raw" (as-of path) or an (n_teams, 3) array (stored-metrics path)
    # P1 options (N1_P1_prior.md); all None = the production solve above, unchanged.
    target_dev: np.ndarray | None = None   # (n_teams, 3) prior deviations (o, d, pace) from the league average;
                                           # NaN row = league average. Replaces `prior` (projection).
    target_fade: float | None = None       # fade the deviations by max(0, 1 - n/fade); None = no fade
    k_games: tuple | None = None           # (K0, G, F): per-team k = avg_pace * max(F, K0 * max(0, 1 - n/G))
    # P2a0 option (N1_P2a0_hca.md): the home team's offence factor f (its defence factor is 1/f; the away team's
    # are 1/f and f). None = the hard-coded HOME_OFF / HOME_DEF.
    site_factor: float | None = None
    # P2a option (N1_P2a_natavg.md): per-date national average efficiency. date_avg[ordinal - date_avg_base] is
    # A(E) for games dated E; each row's raw efficiencies are rescaled by avg_ortg / A(E) before the opponent
    # adjustment. None = one average (avg_ortg) for every row, the production solve.
    date_avg: np.ndarray | None = None
    date_avg_base: int = 0
    # P2d option (N1_P2d_luck.md): (variant, r, k_ft, k_3). Points rescored before the solve: free throws at the
    # shooter's as-of FT%, threes pulled toward its as-of 3P% by r; "d1" defence only, "d2" offence and defence.
    luck: tuple | None = None
    # P2b option (N1_P2b_recency.md): ("pw", D, F) replaces the exponential recency weight by 1 up to age D days,
    # linear to F at 2D, F beyond; ("none",) = every weight 1 (no recency, no rescale). None = exp(-lambda a).
    recency: tuple | None = None
    # P2e option (N1_P2e_weights.md): game weight base g = avg_pace (poss / avg_pace) ** e in place of poss
    # (e = 1 is the live rule, 0 equal weights, 0.5 square root). None = poss.
    weight_exp: float | None = None


@dataclass
class Solved:
    aor: np.ndarray
    adr: np.ndarray
    pace: np.ndarray
    games: np.ndarray                 # valid rating games per team at the cutoff
    iterations: int
    converged: bool
    shrinkage_k: float
    prior_used: bool


def recency_weight(x: "SolveInputs", age: np.ndarray) -> np.ndarray:
    """Game weight by age in days (the live exponential unless x.recency is set)."""
    age = np.maximum(0, age)
    if x.recency is None:
        return np.exp(-x.recency_lambda * age)
    if x.recency[0] == "none":
        return np.ones(len(age))
    _, D, F = x.recency
    return np.where(age <= D, 1.0, np.where(age >= 2 * D, F, 1.0 - (1.0 - F) * (age - D) / D))


def game_weight(poss: np.ndarray, avg_pace: float, e: float) -> np.ndarray:
    """P2e game weight base: avg_pace * (poss / avg_pace) ** e where poss > 0, else 0."""
    pos = poss > 0
    return np.where(pos, avg_pace * (np.where(pos, poss, 1.0) / avg_pace) ** e, 0.0)


def _use_recency(x: "SolveInputs") -> bool:
    return x.recency_lambda > 0 if x.recency is None else x.recency[0] != "none"


def _poss(fga, oreb, tov, fta):
    return fga - oreb + tov + 0.44 * fta


def raw_init(d: SeasonData, n: int, avg_ortg: float, avg_pace: float) -> np.ndarray:
    """_raw_ratings (:939-958): per team over rows where both teams have a box; game possessions = mean."""
    m = slice(0, n)
    ok = (d.team[m] >= 0) & (d.fga[m] > 0) & ~np.isnan(d.opp_pts[m]) & (d.opp_fga[m] > 0)
    t = d.team[m][ok]
    poss = 0.5 * (_poss(d.fga[m], d.oreb[m], d.tov[m], d.fta[m])[ok] + d.opp_poss[m][ok])
    k = d.n_teams
    pts = np.bincount(t, d.pts[m][ok], k)
    allowed = np.bincount(t, d.opp_pts[m][ok], k)
    p = np.bincount(t, poss, k)
    mins = np.bincount(t, d.minutes[m][ok], k)
    out = np.empty((k, 3))
    out[:] = (avg_ortg, avg_ortg, avg_pace)
    has = (p > 0) & (mins > 0)
    out[has, 0] = 100 * pts[has] / p[has]
    out[has, 1] = 100 * allowed[has] / p[has]
    out[has, 2] = 40 * p[has] / mins[has]
    return out


def solve(d: SeasonData, cutoff: date, x: SolveInputs) -> Solved:
    n = int(np.searchsorted(d.date, cutoff.toordinal(), side="right"))
    k_teams = d.n_teams
    sl = slice(0, n)
    team_all, opp_all = d.team[sl], d.opp[sl]

    # dynamic shrinkage (:316-341): team-games over D-I teams (all rows, any team in the solve's D-I set)
    avg_games = n / k_teams if k_teams else 0.0
    k = min(x.shrink_ceiling, max(x.shrink_floor, x.shrink_ceiling - avg_games * x.shrink_decay))
    freeze = max(4, min(20, int(avg_games / 2.0)))                     # :349

    # recency (:362-421)
    use_rec = _use_recency(x)
    if use_rec:
        gm = d.all_game_dates <= cutoff.toordinal()
        if gm.any():
            today = min(int(d.all_game_dates[gm].max()), cutoff.toordinal())
        else:
            today = cutoff.toordinal()
        if d.row_gidx is not None:
            # every loaded row's game is a final game dated on or before the cutoff, so it has a weight
            w_full = recency_weight(x, today - d.all_game_dates)
        else:
            gw_ids = d.all_game_ids[gm]
            gw_val = recency_weight(x, today - d.all_game_dates[gm])
            gw = dict(zip(gw_ids.tolist(), gw_val.tolist()))
    poss_all = _poss(d.fga[sl], d.oreb[sl], d.tov[sl], d.fta[sl])
    gw_all = poss_all if x.weight_exp is None else game_weight(poss_all, x.avg_pace, x.weight_exp)
    if use_rec:
        if d.row_gidx is not None:
            w_game_all = w_full[d.row_gidx[sl]]
        else:
            w_game_all = np.array([gw.get(g, 1.0) for g in d.game[sl].tolist()])
        in_set = team_all >= 0
        sp = np.bincount(team_all[in_set], gw_all[in_set], k_teams)
        spw = np.bincount(team_all[in_set], (gw_all * w_game_all)[in_set], k_teams)
        has_rows = np.bincount(team_all[in_set], minlength=k_teams) > 0
        scale = np.ones(k_teams)
        pos = spw > 0
        scale[pos] = sp[pos] / spw[pos]
        scale = np.where(has_rows, np.clip(scale, *TIME_SCALE_CLIP), 1.0)
    else:
        w_game_all = np.ones(n)
        scale = np.ones(k_teams)

    # valid rating rows (:520-545)
    valid = (team_all >= 0) & (opp_all >= 0) & (poss_all > 0) & ~np.isnan(d.opp_pts[sl])
    vi = np.flatnonzero(valid)
    t, o = team_all[vi], opp_all[vi]
    poss = poss_all[vi]
    gwv = gw_all[vi]
    raw_oe = 100 * d.pts[sl][vi] / poss
    raw_de = 100 * d.opp_pts[sl][vi] / poss
    if x.luck is not None:
        d_own, d_opp = luck_deltas(d, n, vi, x.luck)
        if x.luck[0] == "d2":
            raw_oe = 100 * (d.pts[sl][vi] + d_own) / poss
        raw_de = 100 * (d.opp_pts[sl][vi] + d_opp) / poss
    if x.date_avg is not None:
        rescale = x.avg_ortg / x.date_avg[d.date[sl][vi] - x.date_avg_base]
        raw_oe, raw_de = raw_oe * rescale, raw_de * rescale
    raw_pace = 40 * poss / d.minutes[sl][vi]
    ha, neu = d.home_away[sl][vi], d.neutral[sl][vi]
    site_neutral = neu | (ha == "N")
    home_off, home_def = (HOME_OFF, HOME_DEF) if x.site_factor is None else (x.site_factor, 1.0 / x.site_factor)
    off_sf = np.where(site_neutral, 1.0, np.where(ha == "H", home_off, home_def))
    def_sf = np.where(site_neutral, 1.0, np.where(ha == "H", home_def, home_off))
    ge = d.game_elev[sl][vi]
    e_team = np.maximum(0, ge - d.team_elev[t]) / 1000.0
    e_opp = np.maximum(0, ge - d.team_elev[o]) / 1000.0
    not_neu = ~neu
    off_sf = off_sf + np.where(not_neu & (e_team > 0), ELEV_PER_1000 * e_team, 0) \
        - np.where(not_neu & (e_opp > 0), ELEV_PER_1000 * e_opp, 0)
    def_sf = def_sf - np.where(not_neu & (e_team > 0), ELEV_PER_1000 * e_team, 0) \
        + np.where(not_neu & (e_opp > 0), ELEV_PER_1000 * e_opp, 0)
    w_time = (w_game_all[vi] * scale[t]) if use_rec else np.ones(len(vi))
    n_valid = np.bincount(t, minlength=k_teams)

    # prior (:268-310, :619-627)
    prior_used = False
    p_o = np.full(k_teams, x.avg_ortg)
    p_d = np.full(k_teams, x.avg_ortg)
    p_p = np.full(k_teams, x.avg_pace)
    if x.target_dev is not None:
        # P1: centred deviations, for tempo too; the projection prior is not used
        if x.prior:
            raise ValueError("target_dev and prior are exclusive")
        dev = np.nan_to_num(np.asarray(x.target_dev, float), nan=0.0)
        a = np.ones(k_teams) if x.target_fade is None else np.maximum(0.0, 1.0 - n_valid / x.target_fade)
        p_o = x.avg_ortg + a * dev[:, 0]
        p_d = x.avg_ortg + a * dev[:, 1]
        p_p = x.avg_pace + a * dev[:, 2]
        prior_used = True
    elif x.prior:
        coverage = len(x.prior) / k_teams if k_teams else 0
        if coverage >= x.prior_min_coverage:
            prior_used = True
            idx = np.array(list(x.prior), int)
            vals = np.array([x.prior[i] for i in idx])
            alpha = np.maximum(0.0, 1.0 - n_valid[idx] / x.prior_decay_games)
            p_o[idx] = alpha * vals[:, 0] + (1 - alpha) * x.avg_ortg
            p_d[idx] = alpha * vals[:, 1] + (1 - alpha) * x.avg_ortg

    if x.k_games is not None:
        K0, G, F = x.k_games
        decay = np.ones(k_teams) if math.isinf(G) else np.maximum(0.0, 1.0 - n_valid / G)
        kv = x.avg_pace * np.maximum(F, K0 * decay)
    else:
        kv = k

    # initial ratings (:468-485)
    if isinstance(x.init, str):
        r = raw_init(d, n, x.avg_ortg, x.avg_pace)
    else:
        r = np.array(x.init, float)
    aor, adr, pace = r[:, 0].copy(), r[:, 1].copy(), r[:, 2].copy()

    imp_scale = np.ones(k_teams)
    w_imp_frozen = None
    converged = False
    it = 0
    for it in range(1, x.iterations + 1):
        oa, od, op = aor[o], adr[o], pace[o]
        aor_g = np.where(od > 0, raw_oe * (x.avg_ortg / np.where(od > 0, od, 1)) * off_sf, raw_oe)
        adr_g = np.where(oa > 0, raw_de * (x.avg_ortg / np.where(oa > 0, oa, 1)) * def_sf, raw_de)
        pace_g = np.where(op > 0, raw_pace * (x.avg_pace / np.where(op > 0, op, 1)), raw_pace)
        if not x.importance:
            w_imp = np.ones(len(vi))
        elif it <= freeze:
            team_aem = aor[t] - adr[t]
            opp_aem = oa - od
            gap = np.abs(team_aem - opp_aem)
            base = np.maximum(IMP_FLOOR, 1.0 / (1.0 + (gap / IMP_C) ** 2))
            closer = np.maximum(0.0, np.abs(team_aem - opp_aem) - np.abs(aor_g - adr_g))
            boost = 1.0 + (BOOST_MAX - 1.0) * (1.0 - np.exp(-closer / CLOSE_M))
            w_imp = np.minimum(1.0, base * boost)
        else:
            w_imp = w_imp_frozen
        w = gwv * w_time * w_imp * imp_scale[t]
        sw = np.bincount(t, w, k_teams)
        so = np.bincount(t, w * aor_g, k_teams)
        sd = np.bincount(t, w * adr_g, k_teams)
        spc = np.bincount(t, w * pace_g, k_teams)
        has = sw > 0
        new_o = np.where(has, (so + kv * p_o) / np.where(has, sw + kv, 1), p_o)
        new_d = np.where(has, (sd + kv * p_d) / np.where(has, sw + kv, 1), p_d)
        new_p = np.where(has, (spc + kv * p_p) / np.where(has, sw + kv, 1), p_p)

        if x.importance and it == freeze:
            w_imp_frozen = w_imp.copy()
            # rescale over every loaded row with poss > 0; rows that never got a weight count 1.0 (:660-690)
            m = (team_all >= 0) & (poss_all > 0)
            wi_full = np.ones(n)
            wi_full[vi] = w_imp_frozen
            wt_full = (w_game_all * scale[np.where(team_all >= 0, team_all, 0)]) if use_rec else np.ones(n)
            base_ = gw_all * wt_full
            sb = np.bincount(team_all[m], base_[m], k_teams)
            swi = np.bincount(team_all[m], (base_ * wi_full)[m], k_teams)
            seen = np.bincount(team_all[m], minlength=k_teams) > 0
            sc = np.ones(k_teams)
            pos = swi > 0
            sc[pos] = sb[pos] / swi[pos]
            imp_scale = np.where(seen, np.clip(sc, *IMP_SCALE_CLIP), 1.0)

        change = np.abs((new_o - new_d) - (aor - adr)).max() if k_teams else 0.0
        aor, adr, pace = new_o, new_d, new_p
        if change < x.convergence:
            converged = True
            break
    return Solved(aor=aor, adr=adr, pace=pace, games=n_valid, iterations=it, converged=converged,
                  shrinkage_k=k, prior_used=prior_used)


def nat_avg_asof(d: SeasonData, cutoff: date) -> tuple[float, float, int]:
    """compute_national_averages over rows dated on or before the cutoff: (avg_ortg, avg_pace, games).
    Rows of games where both teams have a box (fga > 0); possessions = mean of both teams'."""
    n = int(np.searchsorted(d.date, cutoff.toordinal(), side="right"))
    sl = slice(0, n)
    ok = (d.fga[sl] > 0) & ~np.isnan(d.opp_pts[sl]) & (d.opp_fga[sl] > 0)
    poss = 0.5 * (_poss(d.fga[sl], d.oreb[sl], d.tov[sl], d.fta[sl]) + d.opp_poss[sl])
    ok &= poss != 0
    tp, tposs, tmin = d.pts[sl][ok].sum(), poss[ok].sum(), d.minutes[sl][ok].sum()
    games = len(np.unique(d.game[sl][ok]))
    if tposs <= 0 or tmin <= 0:
        return math.nan, math.nan, 0
    return 100 * tp / tposs, 40 * tposs / tmin, games


def _shrunk_rate(made, att, k_teams, team, k):
    lg = made.sum() / att.sum() if att.sum() > 0 else 0.0
    m = np.bincount(team, made, k_teams)
    a = np.bincount(team, att, k_teams)
    if math.isinf(k):
        return np.full(k_teams, lg)
    return np.where(a + k > 0, (m + k * lg) / np.where(a + k > 0, a + k, 1), lg)


def as_of_rates(d: SeasonData, n: int, k_ft: float, k_3: float):
    """Per team: shrunk FT% and 3P% over its own rows among the first n with a consistent box (P2d)."""
    sl = slice(0, n)
    ok = box_ok(d, n, own=True) & (d.team[sl] >= 0)
    t = d.team[sl][ok]
    p_ft = _shrunk_rate(d.ftm[sl][ok], d.fta[sl][ok], d.n_teams, t, k_ft)
    p_3 = _shrunk_rate(d.fg3m[sl][ok], d.fg3a[sl][ok], d.n_teams, t, k_3)
    return p_ft, p_3


def box_ok(d: SeasonData, n: int, own: bool) -> np.ndarray:
    sl = slice(0, n)
    if own:
        fga, ftm, fta, m3, a3 = d.fga[sl], d.ftm[sl], d.fta[sl], d.fg3m[sl], d.fg3a[sl]
    else:
        fga, ftm, fta, m3, a3 = d.opp_fga[sl], d.opp_ftm[sl], d.opp_fta[sl], d.opp_fg3m[sl], d.opp_fg3a[sl]
    return (fga > 0) & (ftm >= 0) & (ftm <= fta) & (m3 >= 0) & (m3 <= a3)


def luck_deltas(d: SeasonData, n: int, vi: np.ndarray, luck: tuple):
    """Points changes for the rows vi (indices into the first n): (own shooting, opponent's shooting)."""
    _, r, k_ft, k_3 = luck
    p_ft, p_3 = as_of_rates(d, n, k_ft, k_3)
    sl = slice(0, n)
    t, o = d.team[sl][vi], d.opp[sl][vi]
    own_ok = box_ok(d, n, own=True)[vi]
    opp_ok = box_ok(d, n, own=False)[vi]
    own = (d.fta[sl][vi] * p_ft[t] - d.ftm[sl][vi]) + 3 * r * (d.fg3a[sl][vi] * p_3[t] - d.fg3m[sl][vi])
    opp = (d.opp_fta[sl][vi] * p_ft[o] - d.opp_ftm[sl][vi]) + 3 * r * (d.opp_fg3a[sl][vi] * p_3[o] - d.opp_fg3m[sl][vi])
    return np.where(own_ok, own, 0.0), np.where(opp_ok, opp, 0.0)


def eb_k(made: np.ndarray, att: np.ndarray) -> float:
    """Empirical-Bayes prior strength in attempts from team totals: p(1-p) / tau^2; inf if tau^2 <= 0."""
    keep = att > 0
    made, att = made[keep], att[keep]
    p = made.sum() / att.sum()
    pi = made / att
    tau2 = float(np.var(pi, ddof=1) - np.mean(p * (1 - p) / att))
    return p * (1 - p) / tau2 if tau2 > 0 else math.inf


def date_averages(d: SeasonData, prev_avg_ortg: float, window: int | None, blend_games: float = 1000.0):
    """A(E) for every ordinal date E from the season's first row to its last: the national average efficiency
    (nat_avg_asof's rows and possessions) over games dated on or before E (window None: season to date) or in
    E-window+1 ... E, blended with the previous season's final average by min(1, games / blend_games), the 1b-3
    rule for the day's average. Returns (base ordinal, array)."""
    base = int(d.date.min())
    span = int(d.date.max()) - base + 1
    ok = (d.fga > 0) & ~np.isnan(d.opp_pts) & (d.opp_fga > 0)
    poss = 0.5 * (_poss(d.fga, d.oreb, d.tov, d.fta) + d.opp_poss)
    ok &= poss != 0
    di = (d.date - base)[ok]
    pts = np.bincount(di, d.pts[ok], span)
    pos = np.bincount(di, poss[ok], span)
    gid, first = np.unique(d.game[ok], return_index=True)
    games = np.bincount(di[first], minlength=span).astype(float)

    def cum(v):
        c = np.cumsum(v)
        if window is None:
            return c
        out = c.copy()
        out[window:] = c[window:] - c[:-window]
        return out

    cp, cq, cg = cum(pts), cum(pos), cum(games)
    cur = np.where(cq > 0, 100 * cp / np.where(cq > 0, cq, 1), prev_avg_ortg)
    w = np.minimum(1.0, cg / blend_games)
    return base, np.where(cg > 0, w * cur + (1 - w) * prev_avg_ortg, prev_avg_ortg)


def hca_asof(d: SeasonData, cutoff: date, s: Solved) -> tuple[float, int]:
    """compute_hca's strength-adjusted estimate (:104-152) over home rows dated on or before the cutoff,
    against the as-of ratings: mean of margin - (em_h - em_a) * mean tempo / 100. Returns (estimate, n)."""
    n = int(np.searchsorted(d.date, cutoff.toordinal(), side="right"))
    sl = slice(0, n)
    t, o = d.team[sl], d.opp[sl]
    m = (d.home_away[sl] == "H") & ~d.neutral[sl] & (t >= 0) & (o >= 0) & ~np.isnan(d.opp_pts[sl])
    if not m.any():
        return math.nan, 0
    played = s.games > 0
    t, o = t[m], o[m]
    keep = played[t] & played[o]
    t, o = t[keep], o[keep]
    if not len(t):
        return math.nan, 0
    em = s.aor - s.adr
    margin = d.pts[sl][m][keep] - d.opp_pts[sl][m][keep]
    expected = (em[t] - em[o]) * (s.pace[t] + s.pace[o]) / 2 / 100
    return float(np.mean(margin - expected)), int(len(t))
