"""
Lineup intervals from a game's stored plays (GamePlay), with possessions counted from the plays.

An interval is a stretch of one period with the same ten players on the floor. Each holds, per team: the five
(or however many the plays put on), the possessions counted, the points and the box events.

Possessions are counted, not estimated: a team's possession starts at its first box event (a field-goal or free
throw attempt, a turnover, an offensive rebound) or defensive rebound after the other team's, or at its first
one in a period, and belongs to the interval it starts in. Over a game the two teams' counts differ by at most
the periods played. Task 3.1: time x game pace missed counted possessions per lineup-game by 24% at 2-5
possessions and 11% at 10-20; the box formula over the interval's plays by about half that.

Every possession and point lands in exactly one interval, so for any player a team's totals split exactly into
on court (intervals with the player) and off court (the rest).
"""
from __future__ import annotations

from collections import Counter

from ncaa.models import GamePlay

E = GamePlay.Event
HALF_SECS = 1200
OT_SECS = 300

# Box events that show which team has the ball (a defensive rebound gives it to the rebounding team)
OFFENSE_EVENTS = frozenset({E.MADE_2, E.MISSED_2, E.MADE_3, E.MISSED_3, E.MADE_FT, E.MISSED_FT,
                            E.TURNOVER, E.OFF_REBOUND, E.DEF_REBOUND})
BOX_KEYS = ("fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "tov", "oreb", "dreb")
_BOX = {
    E.MADE_2: ("fgm", "fga"), E.MISSED_2: ("fga",),
    E.MADE_3: ("fgm", "fga", "fg3m", "fg3a"), E.MISSED_3: ("fga", "fg3a"),
    E.MADE_FT: ("ftm", "fta"), E.MISSED_FT: ("fta",),
    E.TURNOVER: ("tov",), E.OFF_REBOUND: ("oreb",), E.DEF_REBOUND: ("dreb",),
}


def period_secs(period: int) -> int:
    return HALF_SECS if period <= 2 else OT_SECS


def _val(row, key):
    return row[key] if isinstance(row, dict) else getattr(row, key)


def lineup_intervals(plays, home_team_id: int, away_team_id: int) -> list[dict]:
    """Intervals for one game from its plays in seq order (GamePlay rows, or dicts with GamePlay's fields and
    team_id / player_id). Starter rows seed the floor; lineups carry over between periods as the stints do.

    Each interval: period, clock_start, clock_end, secs, and per team id: lineup (sorted player ids; a player
    the plays name without a Player row is left out), poss, pts and box (BOX_KEYS counts). An interval with no
    time and no events (substitutions at one clock) is not returned."""
    teams = (home_team_id, away_team_id)
    floor: dict[int, set] = {t: set() for t in teams}
    out: list[dict] = []
    cur: dict | None = None
    period = None
    offense = None

    def open_(p, clock):
        return {"period": p, "clock_start": clock, "events": 0,
                "lineup": {t: tuple(sorted(floor[t])) for t in teams},
                "poss": {t: 0 for t in teams}, "pts": {t: 0 for t in teams},
                "box": {t: Counter() for t in teams}}

    def close(clock):
        if cur is None:
            return
        secs = max(0, cur["clock_start"] - clock)
        if secs or cur["events"]:
            iv = dict(cur, clock_end=clock, secs=secs)
            iv["box"] = {t: {k: iv["box"][t][k] for k in BOX_KEYS} for t in teams}
            del iv["events"]
            out.append(iv)

    for row in plays:
        ev = _val(row, "event")
        p = _val(row, "period")
        clock = _val(row, "clock_secs")
        team = _val(row, "team_id")
        player = _val(row, "player_id")
        if ev == E.STARTER:
            if team in floor and player is not None:
                floor[team].add(player)
            continue
        if p != period:
            close(0)
            period, offense = p, None
            cur = open_(p, period_secs(p))
        if ev in (E.SUB_IN, E.SUB_OUT):
            close(clock)
            if team in floor and player is not None:
                (floor[team].add if ev == E.SUB_IN else floor[team].discard)(player)
            cur = open_(p, clock)
            continue
        if ev in (E.END_PERIOD, E.END_GAME):
            close(0)
            cur = open_(p, 0)
            continue
        if team in floor:
            if ev in OFFENSE_EVENTS:
                cur["events"] += 1
                if team != offense:
                    cur["poss"][team] += 1
                    offense = team
                for k in _BOX.get(ev, ()):
                    cur["box"][team][k] += 1
            pts = _val(row, "points")
            if pts:
                cur["events"] += 1
                cur["pts"][team] += pts
    close(0)
    return out


def game_intervals(game) -> list[dict]:
    """lineup_intervals for a Game from its stored plays."""
    rows = list(GamePlay.objects.filter(game=game).order_by("seq")
                .values("event", "period", "clock_secs", "team_id", "player_id", "points"))
    return lineup_intervals(rows, game.home_team_id, game.away_team_id)


def on_off(intervals: list[dict], team_id: int, player_id: int) -> dict:
    """{"on": totals, "off": totals, "team": totals} for one player's team: secs, poss, opp_poss, pts,
    opp_pts over the intervals with the player on the floor, without, and all of them."""
    out = {k: Counter() for k in ("on", "off", "team")}
    for iv in intervals:
        if team_id not in iv["lineup"]:
            continue
        opp = next(t for t in iv["lineup"] if t != team_id)
        add = {"secs": iv["secs"], "poss": iv["poss"][team_id], "opp_poss": iv["poss"][opp],
               "pts": iv["pts"][team_id], "opp_pts": iv["pts"][opp]}
        for k in ("on" if player_id in iv["lineup"][team_id] else "off", "team"):
            out[k].update(add)
    return out
