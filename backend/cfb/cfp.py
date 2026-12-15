"""
CFP v0 projections (plan "Fast track"): bracket config, projected margins and scores. No win probabilities:
L1 v0 failed the probability bar (V0-2), so nothing here turns a margin into a probability.

Margin: L1 v0 ratings (cfb.l1), home - away + HFA on campus (first round), no HFA at neutral sites.
Score: a secondary points model. Each side's points = mu + off_team - def_opp + eta * location (+1 home,
-1 away, 0 neutral), ridge on the season's completed games up to the ratings' as-of date. Only its total is
used: the projected score splits that total around the L1 margin, so the two numbers always agree.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

CONFIG_DIR = Path(__file__).resolve().parent / "data" / "cfp"
LABEL = "MacFax CFB v0: margin-based; full model launches 2027."
TINY = 1e-6
LEAN_BELOW = 3.0   # a pick by under this many points is marked "Lean"


def is_lean(margin: float) -> bool:
    return abs(margin) < LEAN_BELOW


def load_bracket(season: int) -> dict:
    return json.loads((CONFIG_DIR / f"{season}.json").read_text())


def validate_bracket(cfg: dict) -> list[str]:
    """Structural checks: 12 unique seeds, every reference resolves to an earlier slot, every seed plays once."""
    errors = []
    seeds = {int(k): v for k, v in cfg["seeds"].items()}
    if sorted(seeds) != list(range(1, len(seeds) + 1)) or len(set(seeds.values())) != len(seeds):
        errors.append("seeds must be 1..N with distinct teams")
    seen, entered = set(), []
    for g in cfg["games"]:
        for side in ("home", "away"):
            kind, ref = g[side].split(":")
            if kind == "seed":
                entered.append(int(ref))
            elif kind == "winner" and ref not in seen:
                errors.append(f"{g['slot']}: {ref} is not an earlier slot")
        seen.add(g["slot"])
    if sorted(entered) != sorted(seeds):
        errors.append(f"each seed must enter exactly once (entered {sorted(entered)})")
    feeds = [g[s].split(":")[1] for g in cfg["games"] for s in ("home", "away") if g[s].startswith("winner:")]
    if len(feeds) != len(set(feeds)) or len(feeds) != len(cfg["games"]) - 1:
        errors.append("every game but the final must feed exactly one later game")
    return errors


@dataclass
class PointsModel:
    mu: float
    eta: float
    off: dict[int, float]
    dfn: dict[int, float]

    def points(self, team: int, opp: int, location: int) -> float:
        return self.mu + self.off[team] - self.dfn[opp] + self.eta * location

    def total(self, home: int, away: int, neutral: bool) -> float:
        loc = 0 if neutral else 1
        return self.points(home, away, loc) + self.points(away, home, -loc)


def fit_points(games: list[dict], fcs: set[int], lam: float, lam_fcs: float) -> PointsModel:
    """Ridge on points scored. FBS teams: off/def shrunk to 0 (lam). FCS teams: shared FCS off/def levels plus
    deviations shrunk with lam_fcs, as in L1. mu, eta and the FCS levels get a tiny ridge only."""
    teams = sorted({g["home_id"] for g in games} | {g["away_id"] for g in games})
    idx = {t: i for i, t in enumerate(teams)}
    n = len(teams)
    # columns: off[n], def[n], mu, eta, fcs_off, fcs_def
    p = 2 * n + 4
    rows, y = [], []
    for g in games:
        loc = 0 if g["is_neutral"] else 1
        for team, opp, pts, sign in ((g["home_id"], g["away_id"], g["home_points"], 1),
                                     (g["away_id"], g["home_id"], g["away_points"], -1)):
            x = np.zeros(p)
            x[idx[team]] = 1.0
            x[n + idx[opp]] = -1.0
            x[2 * n] = 1.0
            x[2 * n + 1] = sign * loc
            if team in fcs:
                x[2 * n + 2] = 1.0
            if opp in fcs:
                x[2 * n + 3] = -1.0
            rows.append(x)
            y.append(pts)
    X, y = np.array(rows), np.array(y, dtype=float)
    pen = np.full(p, TINY)
    for t, i in idx.items():
        pen[i] = pen[n + i] = lam_fcs if t in fcs else lam
    beta = np.linalg.solve(X.T @ X + np.diag(pen), X.T @ y)
    off = {t: beta[i] + (beta[2 * n + 2] if t in fcs else 0.0) for t, i in idx.items()}
    dfn = {t: beta[n + i] + (beta[2 * n + 3] if t in fcs else 0.0) for t, i in idx.items()}
    return PointsModel(mu=float(beta[2 * n]), eta=float(beta[2 * n + 1]), off=off, dfn=dfn)


def adjusted_points(points: PointsModel, fbs: list[int]) -> dict[int, tuple[float, float]]:
    """{team: (adjusted points for, adjusted points against)}: expected points per game against an average FBS
    defense / offense on a neutral field. The average is over `fbs` (the FBS teams the points model covers)."""
    mean_off = sum(points.off[t] for t in fbs) / len(fbs)
    mean_def = sum(points.dfn[t] for t in fbs) / len(fbs)
    return {t: (points.mu + points.off[t] - mean_def, points.mu + mean_off - points.dfn[t]) for t in points.off}


def project_game(home: int, away: int, neutral: bool, rating: dict[int, float], hfa: float,
                 points: PointsModel) -> dict:
    margin = rating[home] - rating[away] + (0.0 if neutral else hfa)
    total = points.total(home, away, neutral)
    home_pts, away_pts = (total + margin) / 2, (total - margin) / 2
    hi, ai = int(round(home_pts)), int(round(away_pts))
    if hi == ai:  # a rounded tie would contradict the pick: the favourite keeps its score, the other loses a point
        if margin >= 0:
            ai -= 1
        else:
            hi -= 1
    return {"margin_home": round(margin, 1), "total": round(total, 1),
            "score_home": round(home_pts, 1), "score_away": round(away_pts, 1),
            "score_home_int": hi, "score_away_int": ai,
            "pick": home if margin >= 0 else away}


def run_bracket(cfg: dict, rating: dict[int, float], hfa: float, points: PointsModel,
                results: dict[int, int] | None = None) -> list[dict]:
    """Pick every game by projected margin (ties to the home/higher seed). results: espn_id -> winner id for
    games already played, which override the pick."""
    results = results or {}
    seeds = {int(k): v for k, v in cfg["seeds"].items()}
    winner: dict[str, int] = {}
    out = []
    for g in cfg["games"]:
        side = {}
        for s in ("home", "away"):
            kind, ref = g[s].split(":")
            side[s] = seeds[int(ref)] if kind == "seed" else winner[ref]
        proj = project_game(side["home"], side["away"], g["neutral"], rating, hfa, points)
        actual = results.get(g["espn_id"]) if g["espn_id"] else None
        winner[g["slot"]] = actual or proj["pick"]
        out.append({**{k: g.get(k) for k in ("slot", "round", "espn_id", "bowl", "site", "date", "neutral")},
                    "home": side["home"], "away": side["away"], **proj, "played_winner": actual,
                    "advances": winner[g["slot"]]})
    return out
