"""
MacFax expected points (EP) for college football: CR-4a (pre-registration docs/model_status/prereg/C4_ep.md).

OFF BY DEFAULT: nothing in ingest, the nightly or the API imports this module. The only caller is the
`cfb_ep_build` command, which refuses to run without --enable or settings.CFB_EP_ENABLED.

Play rules (each has a known-answer test in cfb/tests/test_ep.py):
- Games: cfb.models.play_based_games (flagged games out, try-only games in; Dec 14 ruling).
- EP rows: periods 1-4, down 1-4, distance 1-99, yards to goal 1-99, clock present; not a kickoff, non-play or
  try type; not a 1-point row; not a kneel, a spike or a penalty on a kickoff. Penalties are states at their
  pre-snap down, distance and yard line whatever the outcome. Scrambles are not identifiable in the text.
- Score events (on any row, EP row or not) from the derived score points: 6-8 touchdown (valued 7), 3 field
  goal, 2 safety unless the row is a try type, 1 never.
- Next score: the first event at or after the row in the same game and half, from the row's offense: TD 7,
  FG 3, safety 2, none 0, and the opponent's -7, -3, -2.

Model: multinomial logit on down, log distance, yards to goal, seconds left in the half, goal-to-go and era
terms; frozen-clock drives by option A (interpolate within the drive) or B (drop the clock terms there).
Never reads CFBD's PPA (a static test checks): PPA is a cross-check in the build command only.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np

CLASSES = ("td", "fg", "safety", "none", "opp_td", "opp_fg", "opp_safety")
VALUES = np.array([7.0, 3.0, 2.0, 0.0, -7.0, -3.0, -2.0])
NONE = CLASSES.index("none")
KIND_INDEX = {"td": 0, "fg": 1, "safety": 2}
KIND_POINTS = {"td": 7.0, "fg": 3.0, "safety": 2.0}

KICKOFF_TYPES = frozenset({"Kickoff", "Kickoff Return (Offense)", "Kickoff Return Touchdown"})
NON_PLAY_TYPES = frozenset({"Timeout", "End Period", "End of Half", "End of Game", "End of Regulation",
                            "Coin Toss", "placeholder", "", "Uncategorized"})
TRY_TYPES = frozenset({"Two Point Pass", "Two Point Rush", "Defensive 2pt Conversion"})
PASS_TYPES = frozenset({"Pass Reception", "Pass Incompletion", "Passing Touchdown", "Pass Completion", "Pass",
                        "Interception", "Pass Interception Return", "Interception Return Touchdown"})
KNEEL_RE = re.compile(r"kneel|\b(?:takes|took) a knee", re.I)
SPIKE_RE = re.compile(r"spike", re.I)
KICKOFF_PENALTY_RE = re.compile(r"kickoff|kick-off", re.I)
SCRAMBLE_RE = re.compile(r"scrambl", re.I)
NO_PLAY_RE = re.compile(r"no play", re.I)

ERAS = {1: "2014-2017", 2: "2018-2022", 3: "2023+ (clock rule)"}
HALF_SECONDS = 1800.0

# Binned baseline cells
DIST_EDGES = (1, 2, 4, 7, 11, 16)            # buckets 1 | 2-3 | 4-6 | 7-10 | 11-15 | 16+
DIST_LABELS = ("1", "2-3", "4-6", "7-10", "11-15", "16+")
YTG_LABELS = ("1-10", "11-20", "21-30", "31-40", "41-50", "51-60", "61-70", "71-80", "81-90", "91-99")
N_CELLS = 4 * len(DIST_EDGES) * len(YTG_LABELS)

# M2 (pre-declared fallback) spline knots
YTG_KNOTS = (5.0, 15.0, 30.0, 50.0, 70.0, 90.0)
T_KNOTS = (0.05, 0.25, 0.5, 0.75, 0.95)


# ── play rules ──────────────────────────────────────────────────────────────────────────────────────────
def exclusion_reason(period, down, distance, yards_to_goal, clock, play_type: str, text: str,
                     score_points: int) -> str | None:
    """None for an EP row; otherwise the first rule that removes it."""
    if period is None or not 1 <= period <= 4:
        return "overtime"
    play_type = play_type or ""
    if play_type in KICKOFF_TYPES:
        return "kickoff"
    if play_type in NON_PLAY_TYPES:
        return "non_play"
    if play_type in TRY_TYPES or score_points == 1:
        return "try"
    text = text or ""
    if KNEEL_RE.search(text):
        return "kneel"
    if play_type in PASS_TYPES and SPIKE_RE.search(text):
        return "spike"
    if play_type == "Penalty" and KICKOFF_PENALTY_RE.search(text):
        return "kickoff_penalty"
    if (down is None or not 1 <= down <= 4 or distance is None or not 1 <= distance <= 99
            or yards_to_goal is None or not 1 <= yards_to_goal <= 99 or clock is None):
        return "bad_state"
    return None


def score_kind(score_points: int, play_type: str) -> str | None:
    """The scoring event on a row, from its derived points: td / fg / safety, or None."""
    if score_points in (6, 7, 8):
        return "td"
    if score_points == 3:
        return "fg"
    if score_points == 2 and (play_type or "") not in TRY_TYPES:
        return "safety"
    return None


def half_of(period) -> int | None:
    return 1 if period in (1, 2) else 2 if period in (3, 4) else None


def seconds_left_half(period: int, clock: int) -> int:
    return clock + 900 if period in (1, 3) else clock


def era_of(season: int) -> int:
    return 1 if season <= 2017 else 2 if season <= 2022 else 3


def event_class(kind: str | None, score_team, offense) -> int:
    if kind is None:
        return NONE
    return KIND_INDEX[kind] + (0 if score_team == offense else 4)


def event_value(kind: str | None, score_team, offense) -> float:
    if kind is None:
        return 0.0
    return KIND_POINTS[kind] * (1.0 if score_team == offense else -1.0)


def next_score_classes(period, offense, kind, score_team) -> np.ndarray:
    """Per row of ONE game in sequence order: the next-score class from that row's offense (the row's own event
    counts; only the same half; overtime rows get NONE and are not EP rows anyway)."""
    n = len(period)
    out = np.full(n, NONE, dtype=np.int8)
    nxt, cur_half = None, None
    for i in range(n - 1, -1, -1):
        h = half_of(period[i])
        if h != cur_half:
            nxt, cur_half = None, h
        if h is None:
            continue
        if kind[i] is not None:
            nxt = (kind[i], score_team[i])
        out[i] = NONE if nxt is None else event_class(nxt[0], nxt[1], offense[i])
    return out


def ep_after(period, offense, kind, score_team, is_ep, ep) -> np.ndarray:
    """Per row of ONE game: EP after the play, for EP rows (NaN elsewhere). Own event > an event on a non-EP
    row before the next EP row > the next EP row's EP (sign flipped on a change of offense) > 0 at half end."""
    n = len(period)
    out = np.full(n, np.nan)
    nxt_ep, pending, cur_half = None, None, None
    for i in range(n - 1, -1, -1):
        h = half_of(period[i])
        if h != cur_half:
            nxt_ep, pending, cur_half = None, None, h
        if h is None:
            continue
        if not is_ep[i]:
            if kind[i] is not None:
                pending = (kind[i], score_team[i])
            continue
        if kind[i] is not None:
            out[i] = event_value(kind[i], score_team[i], offense[i])
        elif pending is not None:
            out[i] = event_value(pending[0], pending[1], offense[i])
        elif nxt_ep is not None:
            out[i] = nxt_ep[0] if nxt_ep[1] == offense[i] else -nxt_ep[0]
        else:
            out[i] = 0.0
        nxt_ep, pending = (ep[i], offense[i]), None
    return out


def interpolate_drive(n: int, start_sec: float, end_sec: float) -> np.ndarray:
    """Option A: seconds left in the half for rows 0..n-1 of a frozen drive, linear from start to end."""
    k = np.arange(n, dtype=float)
    return start_sec - (start_sec - end_sec) * k / n


def drive_interpolation(start_period, start_clock, end_period, end_clock) -> tuple[float, float] | None:
    """(start, end) seconds left in the half for interpolation, or None when the drive cannot be used."""
    if None in (start_period, start_clock, end_period, end_clock):
        return None
    if half_of(start_period) is None or half_of(start_period) != half_of(end_period):
        return None
    s0, s1 = seconds_left_half(start_period, start_clock), seconds_left_half(end_period, end_clock)
    return (float(s0), float(s1)) if s0 >= s1 else None


# ── features ────────────────────────────────────────────────────────────────────────────────────────────
def dist_bucket(distance: np.ndarray) -> np.ndarray:
    return np.searchsorted(np.array(DIST_EDGES), np.asarray(distance), side="right") - 1


def ytg_bucket(ytg: np.ndarray) -> np.ndarray:
    return np.minimum((np.asarray(ytg) - 1) // 10, 9)


def cell_of(down, distance, ytg) -> np.ndarray:
    return (np.asarray(down) - 1) * 60 + dist_bucket(distance) * 10 + ytg_bucket(ytg)


def ncs_basis(x: np.ndarray, knots) -> np.ndarray:
    """Natural cubic spline basis (x plus K-2 truncated-power terms; linear beyond the boundary knots)."""
    k = np.asarray(knots, float)
    x = np.asarray(x, float)

    def d(j):
        return (np.maximum(x - k[j], 0) ** 3 - np.maximum(x - k[-1], 0) ** 3) / (k[-1] - k[j])

    cols = [x] + [d(j) - d(len(k) - 2) for j in range(len(k) - 2)]
    return np.column_stack(cols)


def design(down, distance, ytg, t, era, frozen, option: str, spec: str = "M1") -> np.ndarray:
    """Feature matrix. t = seconds left in the half / 1800 (already interpolated for option A). Option B zeroes
    every t term on frozen-drive rows and adds a frozen dummy."""
    down = np.asarray(down)
    distance = np.asarray(distance, float)
    ytg = np.asarray(ytg, float)
    t = np.asarray(t, float).copy()
    frozen = np.asarray(frozen, bool)
    era = np.asarray(era)
    if option == "B":
        t = np.where(frozen, 0.0, t)
    e2, e3 = (era == 2).astype(float), (era == 3).astype(float)
    cols = [(down == 2).astype(float), (down == 3).astype(float), (down == 4).astype(float),
            np.log(distance), (distance >= ytg).astype(float), e2, e3, e2 * t, e3 * t]
    if spec == "M1":
        cols += [ytg / 100.0, t]
    elif spec == "M2":
        ts = ncs_basis(t, T_KNOTS)
        if option == "B":
            ts[frozen] = 0.0
        cols += list(ncs_basis(ytg, YTG_KNOTS).T / 100.0) + list(ts.T)
        cols += [(down == d) * ytg / 100.0 for d in (2, 3, 4)] + [t * ytg / 100.0]
    else:
        raise ValueError(spec)
    if option == "B":
        cols.append(frozen.astype(float))
    return np.column_stack(cols)


# ── models ──────────────────────────────────────────────────────────────────────────────────────────────
@dataclass
class EPModel:
    """Unpenalised multinomial logit. The design is centred and whitened (eigenvectors of its covariance) before
    the fit, which leaves the unpenalised optimum unchanged but keeps lbfgs well conditioned for the spline terms;
    coefficients are mapped back to the original features (scale is 1)."""

    mean: np.ndarray
    scale: np.ndarray
    coef: np.ndarray       # (7, p)
    intercept: np.ndarray  # (7,)
    n_iter: int = 0

    @classmethod
    def fit(cls, X: np.ndarray, y: np.ndarray, max_iter: int = 3000) -> "EPModel":
        import warnings

        from sklearn.exceptions import ConvergenceWarning
        from sklearn.linear_model import LogisticRegression

        mean = X.mean(axis=0)
        Xc = X - mean
        lam, V = np.linalg.eigh(Xc.T @ Xc / len(Xc))
        if lam.min() <= 1e-12 * lam.max():
            raise ValueError("design is rank deficient")
        W = V / np.sqrt(lam)
        clf = LogisticRegression(penalty=None, solver="lbfgs", max_iter=max_iter, tol=1e-8)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", FutureWarning)
            warnings.simplefilter("error", ConvergenceWarning)
            clf.fit(Xc @ W, y)
        if list(clf.classes_) != list(range(len(CLASSES))):
            raise ValueError(f"training rows lack classes: {clf.classes_}")
        return cls(mean, np.ones_like(mean), clf.coef_ @ W.T, clf.intercept_.copy(), int(clf.n_iter_[0]))

    def proba(self, X: np.ndarray) -> np.ndarray:
        z = ((X - self.mean) / self.scale) @ self.coef.T + self.intercept
        z -= z.max(axis=1, keepdims=True)
        e = np.exp(z)
        return e / e.sum(axis=1, keepdims=True)


@dataclass
class BinnedBaseline:
    """Class shares by down x distance bucket x yard-line bucket, one pseudo-play spread by the overall share."""

    counts: np.ndarray  # (N_CELLS, 7)
    pi: np.ndarray      # (7,)

    @classmethod
    def fit(cls, cells: np.ndarray, y: np.ndarray) -> "BinnedBaseline":
        counts = np.zeros((N_CELLS, len(CLASSES)))
        np.add.at(counts, (cells, y), 1.0)
        return cls(counts, counts.sum(axis=0) / counts.sum())

    def proba(self, cells: np.ndarray) -> np.ndarray:
        c = self.counts[cells]
        return (c + self.pi) / (c.sum(axis=1, keepdims=True) + 1.0)


def expected_points(P: np.ndarray) -> np.ndarray:
    return P @ VALUES


def log_loss(P: np.ndarray, y: np.ndarray) -> float:
    return float(-np.mean(np.log(np.clip(P[np.arange(len(y)), y], 1e-15, None))))


# ── data ────────────────────────────────────────────────────────────────────────────────────────────────
ROW_SQL = """
select p.game_id, g.espn_id, g.season, p.espn_id, p.period, p.clock, p.down, p.distance, p.yards_to_goal,
       p.offense_id, p.defense_id, p.play_type, p.play_text, p.score_points, p.score_team_id, p.drive_id,
       d.frozen_clock, d.start_period, d.start_clock, d.end_period, d.end_clock
from cfb_cfbplay p join cfb_cfbgame g on g.id = p.game_id left join cfb_cfbdrive d on d.id = p.drive_id
where p.game_id = any(%s) order by p.game_id, p.sequence
"""


def load_rows(seasons) -> dict:
    """Every stored play of the play-based games of `seasons`, in game / sequence order, with the rules applied:
    reason (None = EP row), score kind, next-score class, raw and option-A seconds, frozen flag, era, cell."""
    from django.db import connection

    from cfb.models import play_based_games

    games = list(play_based_games(list(seasons)).values_list("id", flat=True))
    cols = {k: [] for k in ("game", "game_espn", "season", "play_espn", "period", "clock", "down", "distance",
                            "ytg", "offense", "defense", "play_type", "score_points", "score_team", "drive",
                            "frozen", "reason", "kind", "scramble", "no_play")}
    drives = {}
    with connection.chunked_cursor() as cur:
        cur.execute(ROW_SQL, [games])
        for (gid, gesp, season, pesp, period, clock, down, dist, ytg, off, dfn, ptype, text, pts, steam, drv,
             frozen, sp, sc, ep_, ec) in cur:
            ptype = ptype or ""
            text = text or ""
            for k, v in (("game", gid), ("game_espn", gesp), ("season", season), ("play_espn", pesp),
                         ("period", period), ("clock", clock), ("down", down), ("distance", dist), ("ytg", ytg),
                         ("offense", off), ("defense", dfn), ("play_type", ptype), ("score_points", pts),
                         ("score_team", steam), ("drive", drv), ("frozen", bool(frozen))):
                cols[k].append(v)
            cols["reason"].append(exclusion_reason(period, down, dist, ytg, clock, ptype, text, pts))
            cols["kind"].append(score_kind(pts, ptype))
            cols["scramble"].append(bool(SCRAMBLE_RE.search(text)))
            cols["no_play"].append(ptype == "Penalty" and bool(NO_PLAY_RE.search(text)))
            if frozen and drv not in drives:
                drives[drv] = (drive_interpolation(sp, sc, ep_, ec), sp)
    n = len(cols["game"])
    R = {"n_games": len(games)}
    for k in ("game", "game_espn", "season", "play_espn", "offense", "defense"):
        R[k] = np.array(cols[k], dtype=np.int64)
    R["period"] = np.array(cols["period"], dtype=np.int16)
    for k in ("clock", "down", "distance", "ytg", "score_team", "drive"):
        R[k] = np.array([-1 if v is None else v for v in cols[k]], dtype=np.int64)
    R["score_points"] = np.array(cols["score_points"], dtype=np.int16)
    for k in ("frozen", "scramble", "no_play"):
        R[k] = np.array(cols[k], dtype=bool)
    R["play_type"] = np.array(cols["play_type"], dtype=object)
    R["reason"] = np.array([r or "" for r in cols["reason"]], dtype=object)
    R["is_ep"] = R["reason"] == ""
    kind = cols["kind"]
    R["kind"] = np.array([k or "" for k in kind], dtype=object)

    # next-score class and EP-row seconds, game by game
    y = np.full(n, NONE, dtype=np.int8)
    bounds = np.flatnonzero(np.diff(R["game"])) + 1
    starts, ends = np.r_[0, bounds], np.r_[bounds, n]
    period, offense, steam = R["period"], R["offense"], R["score_team"]
    for a, b in zip(starts, ends):
        y[a:b] = next_score_classes(period[a:b], offense[a:b], kind[a:b], steam[a:b])
    R["y"] = y
    R["bounds"] = (starts, ends)
    sec = np.where(R["clock"] >= 0, R["clock"] + np.where(np.isin(period, (1, 3)), 900, 0), -1).astype(float)
    R["t_raw"] = sec / HALF_SECONDS
    t_a = R["t_raw"].copy()
    fallback = 0
    order = np.flatnonzero(R["frozen"])
    by_drive = {}
    for i in order:
        by_drive.setdefault(R["drive"][i], []).append(i)
    for drv, idx in by_drive.items():
        ends_, start_period = drives.get(drv, (None, None))
        if ends_ is None:
            fallback += start_period in (1, 2, 3, 4)  # overtime drives carry no EP rows
            continue
        t_a[idx] = interpolate_drive(len(idx), *ends_) / HALF_SECONDS
    R["t_a"] = t_a
    R["frozen_drives"] = len(by_drive)
    R["frozen_fallback_drives"] = fallback
    R["era"] = np.array([era_of(s) for s in R["season"]], dtype=np.int8)
    ok = R["is_ep"]
    cell = np.full(n, -1, dtype=np.int64)
    cell[ok] = cell_of(R["down"][ok], R["distance"][ok], R["ytg"][ok])
    R["cell"] = cell
    return R


def game_ep_after(R: dict, ep: np.ndarray) -> np.ndarray:
    """EP after each EP row, game by game (NaN on non-EP rows)."""
    out = np.full(len(ep), np.nan)
    kind = [k or None for k in R["kind"]]
    for a, b in zip(*R["bounds"]):
        out[a:b] = ep_after(R["period"][a:b], R["offense"][a:b], kind[a:b], R["score_team"][a:b],
                            R["is_ep"][a:b], ep[a:b])
    return out


# ── CR-4a-2 (prereg docs/model_status/prereg/C5_ep2.md): M3 per-down logit, M4 gradient-boosted trees ──────
LD_KNOTS = tuple(float(np.log(d)) for d in (1, 2, 4, 7, 10, 15))
GBM_DEPTHS = (3, 4, 5, 6, 8)
GBM_ROUNDS = 250
GBM_FIXED = dict(learning_rate=0.1, min_samples_leaf=100, l2_regularization=0.0, max_bins=255, max_leaf_nodes=None,
                 early_stopping=False, random_state=0)
GBM_CATEGORICAL = [0, 5]  # down, era
GBM_VAL_CAP = 200_000     # inner validation rows scored per direction (fixed random subset, seed 0)


def design_m3(distance, ytg, t, era) -> np.ndarray:
    """M3 features within one down: splines of yards to goal, log distance and t, the yards x log distance
    interaction, goal-to-go, era dummies and era x t."""
    distance = np.asarray(distance, float)
    ytg = np.asarray(ytg, float)
    t = np.asarray(t, float)
    era = np.asarray(era)
    ld = np.log(distance)
    e2, e3 = (era == 2).astype(float), (era == 3).astype(float)
    cols = (list(ncs_basis(ytg, YTG_KNOTS).T / 100.0) + list(ncs_basis(ld, LD_KNOTS).T) + [ytg / 100.0 * ld]
            + list(ncs_basis(t, T_KNOTS).T) + [(distance >= ytg).astype(float), e2, e3, e2 * t, e3 * t])
    return np.column_stack(cols)


@dataclass
class PerDownModel:
    """M3: one EPModel per down."""

    models: dict

    @classmethod
    def fit(cls, down, X, y) -> "PerDownModel":
        down = np.asarray(down)
        return cls({d: EPModel.fit(X[down == d], y[down == d]) for d in (1, 2, 3, 4)})

    def proba(self, down, X) -> np.ndarray:
        down = np.asarray(down)
        P = np.zeros((len(X), len(CLASSES)))
        for d, m in self.models.items():
            k = down == d
            if k.any():
                P[k] = m.proba(X[k])
        return P


def gbm_features(down, distance, ytg, t, era) -> np.ndarray:
    """M4 inputs: down (categorical), yards to goal, log distance, t, goal-to-go, era (categorical)."""
    distance = np.asarray(distance, float)
    ytg = np.asarray(ytg, float)
    return np.column_stack([np.asarray(down, float), ytg, np.log(distance), np.asarray(t, float),
                            (distance >= ytg).astype(float), np.asarray(era, float)])


def gbm_fit(X, y, depth: int, rounds: int):
    from sklearn.ensemble import HistGradientBoostingClassifier

    m = HistGradientBoostingClassifier(max_depth=depth, max_iter=rounds, categorical_features=GBM_CATEGORICAL,
                                       **GBM_FIXED)
    m.fit(X, y)
    if list(m.classes_) != list(range(len(CLASSES))):
        raise ValueError(f"training rows lack classes: {m.classes_}")
    return m


def gbm_curve(model, X, y) -> np.ndarray:
    """Summed -log p(observed class) after each boosting round."""
    out = []
    rows = np.arange(len(y))
    for P in model.staged_predict_proba(X):
        out.append(-np.log(np.clip(P[rows, y], 1e-15, None)).sum())
    return np.array(out)


def gbm_tune(X, y, seasons, depths=GBM_DEPTHS, rounds=GBM_ROUNDS, val_cap=GBM_VAL_CAP) -> dict:
    """Inner tuning for one outer fold: the training seasons (sorted) split by alternate position into two
    inner folds; each depth fitted on one and scored on the other, both ways; (depth, rounds) with the lowest
    pooled inner log loss."""
    seasons = np.asarray(seasons)
    order = sorted(set(seasons.tolist()))
    halves = (order[0::2], order[1::2])
    rng = np.random.default_rng(0)
    table = {}
    best = (np.inf, None, None)
    for depth in depths:
        total, n = np.zeros(rounds), 0
        for a, b in (halves, halves[::-1]):
            tr, va = np.flatnonzero(np.isin(seasons, a)), np.flatnonzero(np.isin(seasons, b))
            if len(va) > val_cap:
                va = np.sort(rng.choice(va, val_cap, replace=False))
            m = gbm_fit(X[tr], y[tr], depth, rounds)
            total += gbm_curve(m, X[va], y[va])
            n += len(va)
        ll = total / n
        r = int(np.argmin(ll))
        table[depth] = {"rounds": r + 1, "log_loss": float(ll[r]), "log_loss_at_max": float(ll[-1])}
        if ll[r] < best[0]:
            best = (float(ll[r]), depth, r + 1)
    return {"depth": best[1], "rounds": best[2], "inner_log_loss": best[0], "halves": [list(h) for h in halves],
            "by_depth": table}


# ── CR-4a-3 (prereg docs/model_status/prereg/C5_ep3_closure.md): cluster-robust closure z, smoothness ───────
Z_TAIL = 2.58          # |z| above this counts toward the "expected by chance + 3" allowance
Z_MAX = 3.5            # no cell may exceed this
Z_ALLOWANCE = 3.0
P_TAIL = 0.009882      # two-sided normal tail beyond 2.58
SMOOTH_UP_TOL = 0.05   # EP may not rise with yards to goal by more than this per yard
SMOOTH_JUMP = 0.3      # no adjacent-yard change larger than this
SMOOTH_STATES = ((1, 10), (3, 3), (3, 10))
SMOOTH_T, SMOOTH_ERA = 0.75, 3


def cluster_mean_se(d: np.ndarray, clusters: np.ndarray) -> tuple[float, float]:
    """Mean of d and its cluster-robust SE: sqrt(G/(G-1) * sum_c S_c^2) / n, S_c the cluster sums of (d - mean)."""
    n = len(d)
    mean = float(d.mean())
    _, inv = np.unique(clusters, return_inverse=True)
    sums = np.bincount(inv, weights=d - mean)
    g = len(sums)
    var = (g / (g - 1) if g > 1 else 1.0) * float((sums ** 2).sum()) / n ** 2
    return mean, float(np.sqrt(var))


def closure_z(pred: np.ndarray, obs: np.ndarray, cells: np.ndarray, clusters: np.ndarray, min_n: int = 500) -> dict:
    """Per joint cell with >= min_n rows: mean(pred - obs), its cluster SE and z; plus the acceptance counts."""
    out = []
    d = pred - obs
    for k in np.unique(cells):
        m = cells == k
        if m.sum() < min_n:
            continue
        mean, se = cluster_mean_se(d[m], clusters[m])
        out.append({"key": int(k), "n": int(m.sum()), "clusters": int(len(np.unique(clusters[m]))), "pred": float(pred[m].mean()),
                    "obs": float(obs[m].mean()), "diff": mean, "se": se, "z": mean / se if se > 0 else 0.0})
    n_cells = len(out)
    expected = n_cells * P_TAIL
    over_max = sum(abs(c["z"]) > Z_MAX for c in out)
    over_tail = sum(abs(c["z"]) > Z_TAIL for c in out)
    return {"cells": out, "n_cells": n_cells, "expected_over_2.58": expected, "n_over_3.5": over_max,
            "n_over_2.58": over_tail, "allowed_over_2.58": expected + Z_ALLOWANCE,
            "pass": over_max == 0 and over_tail <= expected + Z_ALLOWANCE}


def smoothness_check(ytg: np.ndarray, epv: np.ndarray) -> dict:
    """ytg ascending whole yards, epv the EP at each. Right way: no step up by more than SMOOTH_UP_TOL and the last
    EP below the first. Jump: no adjacent |step| above SMOOTH_JUMP."""
    step = np.diff(epv)
    up, jump = float(step.max()), float(np.abs(step).max())
    return {"ytg_min": int(ytg[0]), "ytg_max": int(ytg[-1]), "max_rise": up, "max_rise_at": int(ytg[int(step.argmax())]),
            "max_jump": jump, "max_jump_at": int(ytg[int(np.abs(step).argmax())]),
            "ep_first": float(epv[0]), "ep_last": float(epv[-1]),
            "right_way": bool(up <= SMOOTH_UP_TOL and epv[-1] < epv[0]), "no_jump": bool(jump <= SMOOTH_JUMP),
            "pass": bool(up <= SMOOTH_UP_TOL and epv[-1] < epv[0] and jump <= SMOOTH_JUMP)}


def smoothness_states():
    """[(down, distance, ytg array)]: whole yards from distance + 1 (not goal-to-go) to 99."""
    return [(d, dist, np.arange(dist + 1, 100)) for d, dist in SMOOTH_STATES]
