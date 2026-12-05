"""
Watchability of an unplayed D-I v D-I game, computed on the fly (nothing is stored).

  quality       the weaker team's AdjEM percentile among D-I teams: the share of the other D-I teams
                rated below it (best team 1, worst 0)
  closeness     1 - |2p - 1|, p the home team's win probability
  watchability  quality x closeness
"""

from bisect import bisect_left

TOP_N = 8
MAX_PER_TEAM = 2


def percentiles(adj_em: dict) -> dict:
    """{team: percentile 0-1} from {team: AdjEM} of every D-I team."""
    if len(adj_em) < 2:
        raise ValueError("percentiles need at least two teams")
    ordered = sorted(adj_em.values())
    return {team: bisect_left(ordered, value) / (len(ordered) - 1) for team, value in adj_em.items()}


def watchability(home_percentile: float, away_percentile: float, home_prob: float) -> tuple:
    """(quality, closeness, watchability)."""
    if not 0.0 <= home_prob <= 1.0:
        raise ValueError(f"win probability {home_prob} is not between 0 and 1")
    quality = min(home_percentile, away_percentile)
    closeness = 1.0 - abs(2.0 * home_prob - 1.0)
    return quality, closeness, quality * closeness


def rank_games(games: list, adj_em: dict) -> list:
    """The games with quality, closeness and score added, best first (ties: earlier tip, then home team).

    games: dicts with home, away (keys of adj_em), home_prob and tip. A game with a team that is not in
    adj_em (not D-I, or no rating) is left out.
    """
    share = percentiles(adj_em)
    scored = []
    for game in games:
        if game["home"] not in share or game["away"] not in share:
            continue
        quality, closeness, score = watchability(share[game["home"]], share[game["away"]], game["home_prob"])
        scored.append({**game, "quality": quality, "closeness": closeness, "score": score})
    return sorted(scored, key=lambda g: (-g["score"], g["tip"], g["home"]))


def pick_games(ranked: list, count: int = TOP_N, per_team: int = MAX_PER_TEAM) -> list:
    """The best `count` games taken in order, skipping any that would give a team more than `per_team`."""
    seen, picked = {}, []
    for game in ranked:
        teams = (game["home"], game["away"])
        if any(seen.get(team, 0) >= per_team for team in teams):
            continue
        for team in teams:
            seen[team] = seen.get(team, 0) + 1
        picked.append(game)
        if len(picked) == count:
            break
    return picked
