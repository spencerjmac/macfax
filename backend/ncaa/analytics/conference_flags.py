"""
Game.is_conference for past seasons, from ESPN event data (Task 2.9).

A game is a conference game when ESPN's conferenceCompetition is true, the two teams are in the same conference
of the season's membership file, and it is not a conference tournament game. ESPN also sets
conferenceCompetition on conference tournament games, so those are stored False. ESPN marks a tournament game
by the competition type TRNMNT from 2010 on; a note headline that names a tournament round
(TOURNAMENT_NOTE) also counts in every season. Before 2010 ESPN marked neither the type nor most notes, so
BRACKET_RULE_THROUGH seasons also apply the bracket rule (bracket_games): a conference's tournament is the
run of its last dates whose conference games form a single-elimination bracket. On 2010-2025, where TRNMNT
is the truth, the bracket rule agrees on 99.6% of conference games (with the note rule, 99.8%).

ESPN's conferenceCompetition is sometimes true for two teams of different conferences (2005-2013, often a
non-D1 opponent): those games are stored False.

Never touches Game.neutral_site.
"""

from __future__ import annotations

import re
from collections import defaultdict
from datetime import date

# A note headline that names a conference tournament round ("SEC TOURNAMENT AT NASHVILLE TN",
# "AMERICA EAST PLAYOFFS - QUARTERFINAL", "BIG SOUTH CONF CHAMPIONSHIP"). Not "TOURNEY": the regular-season
# "JOURNEY TO THE TOURNEY" series would match.
TOURNAMENT_NOTE = re.compile(
    r"TOURNAMENT|CHAMPIONSHIP|PLAYOFF|QUARTERFINAL|SEMIFINAL|\bFINALS?\b|\b(1ST|2ND|FIRST|SECOND) ROUND\b", re.I)

# ESPN marks conference tournament games (competition type TRNMNT) from the 2009-10 season on
BRACKET_RULE_THROUGH = 2009


def event_flag(raw: dict | None) -> bool | None:
    """is_conference from one ESPN event (the scoreboard row's _raw) before the membership and bracket checks:
    conferenceCompetition, False for a tournament (type TRNMNT, a postseason event, or a tournament note). None
    when the event has no boolean conferenceCompetition."""
    if not raw:
        return None
    comp = (raw.get("competitions") or [{}])[0] or {}
    flag = comp.get("conferenceCompetition")
    if not isinstance(flag, bool):
        return None
    if not flag:
        return False
    if (comp.get("type") or {}).get("abbreviation") == "TRNMNT":
        return False
    if str((raw.get("season") or {}).get("type")) == "3":  # postseason
        return False
    if any(TOURNAMENT_NOTE.search((n or {}).get("headline") or "") for n in comp.get("notes") or []):
        return False
    return True


def bracket_games(games: list[tuple]) -> set:
    """Ids of one conference-season's tournament games by the bracket rule. games: (id, date, winner, loser) for
    the conference's decided conference games. Going back from the last date, a date belongs to the tournament
    while every loser on it plays no later conference game and every winner plays one, except in exactly one
    game (the final). No tournament (an empty set) when the run has no final, e.g. a season cut short."""
    last: dict = {}
    for _, d, w, l in games:
        last[w] = max(last.get(w, d), d)
        last[l] = max(last.get(l, d), d)
    by_date = defaultdict(list)
    for gid, d, w, l in games:
        by_date[d].append((gid, w, l))
    found, finals = [], 0
    for d in sorted(by_date, reverse=True):
        if any(last[l] > d for _, _, l in by_date[d]):
            break
        f = sum(1 for _, w, _ in by_date[d] if last[w] == d)
        if finals + f > 1:
            break
        finals += f
        found.extend(gid for gid, _, _ in by_date[d])
    return set(found) if finals == 1 else set()


def season_flags(season_year: int, events: dict, membership: dict, games: list[dict]) -> dict:
    """{game id: is_conference} for the games that have an ESPN event. events: {game id: ESPN _raw};
    membership: {team slug: conference}; games: dicts with id, date, home, away, home_score, away_score, status."""
    flags = {}
    by_conf = defaultdict(list)
    for g in games:
        raw = events.get(g["id"])
        if raw is None:
            continue
        flag = event_flag(raw)
        if flag is None:
            continue
        conf = membership.get(g["home"])
        same = conf is not None and membership.get(g["away"]) == conf
        if flag and not same:
            flag = False
        flags[g["id"]] = flag
        # The bracket sees every ESPN conference game of the conference, rounds already caught by a note too
        hs, as_ = g["home_score"], g["away_score"]
        espn_conference = ((raw.get("competitions") or [{}])[0] or {}).get("conferenceCompetition") is True
        if (espn_conference and same and season_year <= BRACKET_RULE_THROUGH and g["status"] == "final"
                and hs is not None and as_ is not None and hs != as_):
            winner, loser = (g["home"], g["away"]) if hs > as_ else (g["away"], g["home"])
            by_conf[conf].append((g["id"], g["date"], winner, loser))
    for conf_games in by_conf.values():
        for gid in bracket_games(conf_games):
            flags[gid] = False
    return flags
