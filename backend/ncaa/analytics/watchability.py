"""
Watchability of an unplayed D-I v D-I game, computed on the fly (nothing is stored).

  quality       the weaker team's AdjEM percentile among D-I teams: the share of the other D-I teams
                rated below it (best team 1, worst 0)
  closeness     1 - |2p - 1|, p the home team's win probability
  watchability  quality x closeness

Games to Watch (select_games). A game qualifies when
  - both teams are AP-ranked,
  - or (a) one team is AP-ranked and the other's AdjEM rank is OPPONENT_RANK or better,
  - or (b) its watchability is SCORE_BAR or more.
AP rank is not part of the watchability score. Ranked-v-ranked games are all kept, are exempt from the
per-team maximum and do not count toward it. The others are taken by combined AdjEM rank (lowest first),
at most MAX_PER_TEAM per team, up to CAP games in all. Under FLOOR games, the best remaining by
watchability are added.
"""

from bisect import bisect_left

MAX_PER_TEAM = 2
CAP = 24
FLOOR = 3
PER_SLIDE = 8
SCORE_BAR = 0.72
OPPONENT_RANK = 75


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


def adj_ranks(adj_em: dict) -> dict:
    """{team: AdjEM rank}, 1 the best."""
    return {team: i for i, team in enumerate(sorted(adj_em, key=lambda t: (-adj_em[t], t)), 1)}


def ranked_matchup(game: dict, ap: dict) -> bool:
    return game["home"] in ap and game["away"] in ap


def reasons(game: dict, ranks: dict, ap: dict) -> str:
    """"a", "b", "ab" or "" (the rules in the module docstring)."""
    a = any(game[x] in ap and ranks[game[y]] <= OPPONENT_RANK for x, y in (("home", "away"), ("away", "home")))
    return ("a" if a else "") + ("b" if game["score"] >= SCORE_BAR else "")


def select_games(scored: list, ranks: dict, ap: dict) -> list:
    """The chosen games, each with `why`. scored: rank_games' output (best watchability first); ranks:
    adj_ranks; ap: {team: AP rank}."""
    picked, seen = [], {}

    def free(game):
        return all(seen.get(t, 0) < MAX_PER_TEAM for t in (game["home"], game["away"]))

    def take(game, why):
        picked.append({**game, "why": why})
        if not ranked_matchup(game, ap):
            for team in (game["home"], game["away"]):
                seen[team] = seen.get(team, 0) + 1

    others = []
    for game in scored:
        if ranked_matchup(game, ap):
            take(game, reasons(game, ranks, ap) or "ranked")
        elif reasons(game, ranks, ap):
            others.append(game)
    for game in sorted(others, key=lambda g: (ranks[g["home"]] + ranks[g["away"]], -g["score"], g["home"])):
        if len(picked) < CAP and free(game):
            take(game, reasons(game, ranks, ap))
    ids = {(g["home"], g["away"], g["tip"]) for g in picked}
    for game in scored:
        if len(picked) >= FLOOR:
            break
        if (game["home"], game["away"], game["tip"]) not in ids and free(game):
            take(game, "floor")
    return picked


def split_slides(games: list) -> list:
    """The games in order as slides of at most PER_SLIDE, sizes as even as possible."""
    count = max(1, -(-len(games) // PER_SLIDE))
    size, extra = divmod(len(games), count)
    slides, start = [], 0
    for i in range(count):
        end = start + size + (i < extra)
        slides.append(games[start:end])
        start = end
    return slides
