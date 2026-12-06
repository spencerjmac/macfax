"""
Week in Review scores: Team of the Week and Player of the Week over a Monday-Sunday week (D-I v D-I games).

Team score (game level): the AdjEM a team would need to expect this margin against this opponent at this venue,
the additive form of the ratings engine's per-game opponent and venue adjustment:

    level = opponent AdjEM + cap(margin - venue) x 100 / game possessions,   cap(m) = 30 * tanh(m / 30)

venue is +HCA/2 at home, -HCA/2 away, 0 neutral (HCA = the matchup engine's home-court points). The soft cap keeps
blowouts of weak teams from outscoring good wins over good teams (20 points count 17.5, 30 22.8, 50 27.9). The team
score is the mean level over the week's D-I games, at least MIN_GAMES; the Team of the Week is the best score among
teams with a winning record that week (all games, as the public record counts them).

Player score (box impact): MPR's box-score model applied to each game's box line. The model is the nightly's (ridge
on per-100 box rates, trained on Evan Miya targets of prior seasons, pipeline._load_em_box_training_data) refit in
memory; its coefficients, intercepts and clip ranges are saved with every run so a week can be reproduced. Per game:
rates per 100 of the player's possessions (team possessions x minutes / game length); opportunity input = that
game's opponent AdjEM; the on/off and on-court inputs are 0 (they come from play-by-play stints, not the box);
ratio inputs are clipped to the training data's 1st-99th percentile (one game swings them), counting rates are not.
Offense and defense ratings are centred on the week's minutes-weighted D-I mean (MPR's zero), and

    impact = O x off possessions / 100 + D x def possessions / 100   (points above an average D-I player, that game)

The player score is the mean impact over the week's D-I games, at least MIN_GAMES.
"""

from __future__ import annotations

import math
import statistics

MIN_GAMES = 2
MARGIN_CAP = 30.0

# box-model inputs that are ratios/shares of one game's line: clipped to the training range
RATIO_FEATURES = frozenset({"efg_pct", "ts_pct", "min_share", "fg3_rate", "ft_rate", "ast_tov_ratio", "ast_rate",
                            "fg3a_share", "oreb_share", "pf_per_min", "blk_to_fga_ratio"})
# inputs with no per-game value: neutral (0), as the pipeline does for players without stint data
STINT_FEATURES = frozenset({"on_off_adj_em_delta", "on_court_tov_edge", "on_court_reb_edge"})


# ── Team ──────────────────────────────────────────────────────────────────────────────────────────────────────

def soft_cap(margin: float, cap: float = MARGIN_CAP) -> float:
    return cap * math.tanh(margin / cap)


def venue_points(site: str, hca: float) -> float:
    """Expected margin from the venue alone: H +hca/2, A -hca/2, N 0."""
    return {"H": hca / 2, "A": -hca / 2}.get(site, 0.0)


def game_level(margin: float, poss: float, site: str, opp_adj_em: float, hca: float,
               cap: float = MARGIN_CAP) -> float:
    """The AdjEM level that expects this margin against this opponent here (per 100 possessions)."""
    return opp_adj_em + soft_cap(margin - venue_points(site, hca), cap) * 100.0 / poss


def team_table(games: dict, min_games: int = MIN_GAMES) -> list:
    """games: {slug: {"d1": [game dicts with level, result ...], "all": [results 'W'/'L' of every game]}}.
    Rows with at least min_games D-I games, best score first; each has eligible = winning record (all games)."""
    rows = []
    for slug, g in games.items():
        d1 = g["d1"]
        if len(d1) < min_games:
            continue
        wins, losses = g["all"].count("W"), g["all"].count("L")
        rows.append({"slug": slug, "n": len(d1), "score": statistics.mean(x["level"] for x in d1),
                     "wins": wins, "losses": losses, "eligible": wins > losses,
                     "key": max(d1, key=lambda x: x["level"]), "games": d1})
    return sorted(rows, key=lambda r: -r["score"])


def pick_team(rows: list):
    """The best-scoring team with a winning record (None when none qualifies)."""
    return next((r for r in rows if r["eligible"]), None)


# ── Player ────────────────────────────────────────────────────────────────────────────────────────────────────

def box_inputs(p: dict, model: dict) -> dict:
    """{"off": {feature: value}, "def": {...}} for one player's game line. p: ESPN box row (minutes, points,
    fg_made ...) plus off_poss, def_poss (the player's possessions) and opp_adj_em."""
    op, dp = max(p["off_poss"], 1.0), max(p["def_poss"], 1.0)
    fga, fta, pts = p["fg_attempted"], p["ft_attempted"], p["points"]

    def per(x, poss):
        return 100.0 * x / poss

    def mean_of(side, name):
        return model[side]["mean"][model[side]["features"].index(name)]

    usage = per(fga, op) + 0.44 * per(fta, op) + per(p["turnovers"], op)
    reb = p["offensive_rebounds"] + p["defensive_rebounds"]
    off = {
        "pts100": per(pts, op), "ast100": per(p["assists"], op), "tov100": per(p["turnovers"], op),
        "oreb100": per(p["offensive_rebounds"], op), "fga100": per(fga, op), "fg3a100": per(p["fg3_attempted"], op),
        "fta100": per(fta, op),
        # no shots: the training mean (no signal), as a season row would never have none
        "efg_pct": (p["fg_made"] + 0.5 * p["fg3_made"]) / fga if fga else mean_of("off", "efg_pct"),
        "ts_pct": pts / (2 * (fga + 0.44 * fta)) if fga + fta else mean_of("off", "ts_pct"),
        "min_share": min(p["minutes"] / 40.0, 1.0), "fg3_rate": p["fg3_attempted"] / max(fga, 0.01),
        "ft_rate": fta / max(fga, 0.01), "ast_tov_ratio": p["assists"] / max(p["turnovers"], 0.1),
        "opp_quality": p["opp_adj_em"], "usage_rate": usage, "ast_rate": per(p["assists"], op) / max(usage, 1.0),
    }
    dfn = {
        "stl100": per(p["steals"], dp), "blk100": per(p["blocks"], dp), "dreb100": per(p["defensive_rebounds"], dp),
        "pf100": per(p["fouls"], dp), "min_share": min(p["minutes"] / 40.0, 1.0),
        "fg3a_share": p["fg3_attempted"] / max(fga, 0.01), "oreb_share": p["offensive_rebounds"] / max(reb, 0.01),
        "pf_per_min": p["fouls"] * 40.0 / max(p["minutes"], 1.0), "blk_to_fga_ratio": p["blocks"] / max(fga, 0.1),
        "opp_quality": p["opp_adj_em"],
    }
    out = {}
    for side, values in (("off", off), ("def", dfn)):
        m = model[side]
        row = {}
        for i, name in enumerate(m["features"]):
            if name in STINT_FEATURES:
                row[name] = 0.0
            elif name in RATIO_FEATURES:
                row[name] = min(max(values[name], m["lo"][i]), m["hi"][i])
            else:
                row[name] = values[name]
        out[side] = row
    return out


def box_rating(p: dict, model: dict) -> tuple:
    """(offense, defense) per 100 possessions, uncentred."""
    inputs = box_inputs(p, model)
    return tuple(model[side]["intercept"] + sum(c * inputs[side][n] for n, c in zip(model[side]["features"],
                                                                                     model[side]["coef"]))
                 for side in ("off", "def"))


def player_table(player_games: list, model: dict, min_games: int = MIN_GAMES) -> tuple:
    """Rates every player-game (sets o, d, impact), centres on the minutes-weighted mean, and returns
    (rows with at least min_games games best first, {"off": centre, "def": centre})."""
    for p in player_games:
        p["o"], p["d"] = box_rating(p, model)
    total = sum(p["minutes"] for p in player_games) or 1.0
    centre = {"off": sum(p["o"] * p["minutes"] for p in player_games) / total,
              "def": sum(p["d"] * p["minutes"] for p in player_games) / total}
    for p in player_games:
        p["o"] -= centre["off"]
        p["d"] -= centre["def"]
        p["impact"] = p["o"] * p["off_poss"] / 100.0 + p["d"] * p["def_poss"] / 100.0
    by_player = {}
    for p in player_games:
        by_player.setdefault((p["athlete_id"], p["team"]), []).append(p)
    rows = []
    for (athlete, team), games in by_player.items():
        if len(games) < min_games:
            continue
        n = len(games)
        total_min = sum(g["minutes"] for g in games) or 1.0
        rows.append({
            "athlete_id": athlete, "name": games[0]["name"], "team": team, "n": n,
            "score": sum(g["impact"] for g in games) / n,
            "per100": sum((g["o"] + g["d"]) * g["minutes"] for g in games) / total_min,
            **{k: sum(g[k] for g in games) / n for k in ("minutes", "points", "rebounds", "assists", "steals",
                                                        "blocks", "turnovers")},
            **{k: sum(g[k] for g in games) for k in ("fg_made", "fg_attempted", "fg3_made", "fg3_attempted",
                                                    "ft_made", "ft_attempted")},
            "games": games,
        })
    return sorted(rows, key=lambda r: -r["score"]), centre


def fit_box_model(season_year: int) -> dict:
    """The nightly's box model for a season, refit in memory: per side the feature names, coefficients and
    intercept in the inputs' own units, the training mean and 1st/99th percentiles, alpha and R^2."""
    import numpy as np

    from ncaa.analytics.player_value.bpr.box_bpr import DEF_FEATURES, OFF_FEATURES, _build_pipeline
    from ncaa.analytics.player_value.bpr.constants import (BOX_BPR_ALPHAS_DEF, BOX_BPR_ALPHAS_OFF,
                                                           BOX_BPR_CV_FOLDS)
    from ncaa.analytics.player_value.bpr.pipeline import _load_em_box_training_data

    data = _load_em_box_training_data(season_year)
    if not data:
        raise ValueError(f"No box-model training data before {season_year}")
    model = {"season_year": season_year, "training": "Evan Miya targets (pipeline._load_em_box_training_data)",
             "training_years": data.get("prior_years", []), "n_train": len(data["off_y"])}
    for side, X, y, names, alphas in (("off", data["off_X"], data["off_y"], OFF_FEATURES, BOX_BPR_ALPHAS_OFF),
                                       ("def", data["def_X"], data["def_y"], DEF_FEATURES, BOX_BPR_ALPHAS_DEF)):
        X, y = np.asarray(X, dtype=float), np.asarray(y, dtype=float)
        pipe = _build_pipeline(alphas, BOX_BPR_CV_FOLDS).fit(X, y)
        scaler, ridge = pipe.named_steps["scaler"], pipe.named_steps["ridge"]
        coef = ridge.coef_ / scaler.scale_
        model[side] = {
            "features": list(names), "coef": coef.tolist(),
            "intercept": float(ridge.intercept_ - np.sum(ridge.coef_ * scaler.mean_ / scaler.scale_)),
            "mean": scaler.mean_.tolist(), "lo": np.percentile(X, 1, axis=0).tolist(),
            "hi": np.percentile(X, 99, axis=0).tolist(), "alpha": float(ridge.alpha_),
            "r2_train": float(pipe.score(X, y)),
        }
    return model
