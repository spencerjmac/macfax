"""
Team on/off: a team's ratings per 100 possessions with each player on and off the floor, from the stored plays
(ncaa/lineups.py, possessions counted from the plays).

Games: the team's D-I v D-I games of the season that have plays (the same opponent rule as the on-court fields).
Off the floor means every one of those games' minutes without the player, including games he did not play, so
for every player on + off equals the team totals exactly.
"""
from collections import defaultdict

from django.db.models import Exists, OuterRef, Q

from ncaa.analytics.player_value.d1_games import d1_vs_d1_games_q
from ncaa.lineups import lineup_intervals, on_off
from ncaa.models import Game, GamePlay, Player

# The on/off difference is shown only when both sides have at least this many offensive possessions
MIN_ON_OFF_POSSESSIONS = 100

PLAY_FIELDS = ("game_id", "event", "period", "clock_secs", "team_id", "player_id", "points")


def team_intervals(team_id: int, season_year: int) -> tuple[int, list[dict]]:
    """(games covered, lineup intervals of all of them) for one team and season."""
    games = dict(
        (g[0], (g[1], g[2])) for g in
        Game.objects.filter(d1_vs_d1_games_q([season_year]))
        .filter(Q(home_team_id=team_id) | Q(away_team_id=team_id))
        .filter(Exists(GamePlay.objects.filter(game_id=OuterRef("pk"))))
        .values_list("id", "home_team_id", "away_team_id")
    )
    plays = defaultdict(list)
    for row in (GamePlay.objects.filter(game_id__in=games).order_by("game_id", "seq").values(*PLAY_FIELDS)):
        plays[row["game_id"]].append(row)
    intervals = []
    for game_id, rows in plays.items():
        home, away = games[game_id]
        for iv in lineup_intervals(rows, home, away):
            iv["game_id"] = game_id
            intervals.append(iv)
    return len(plays), intervals


def _side(c) -> dict:
    """Totals of one side (on or off) with its ratings per 100 possessions (None without possessions)."""
    ortg = 100 * c["pts"] / c["poss"] if c["poss"] else None
    drtg = 100 * c["opp_pts"] / c["opp_poss"] if c["opp_poss"] else None
    return {
        "secs": c["secs"], "poss": c["poss"], "opp_poss": c["opp_poss"], "pts": c["pts"], "opp_pts": c["opp_pts"],
        "ortg": ortg, "drtg": drtg, "net": None if ortg is None or drtg is None else ortg - drtg,
    }


def team_on_off(team_id: int, season_year: int) -> dict:
    """{"games", "team": totals, "rows": one per player who played, most minutes first}."""
    games, intervals = team_intervals(team_id, season_year)
    player_ids = {p for iv in intervals for p in iv["lineup"].get(team_id, ())}
    players = Player.objects.in_bulk(player_ids)
    rows, team_totals = [], None
    for pid in player_ids:
        split = on_off(intervals, team_id, pid)
        player = players.get(pid)
        if player is None or not split["on"]["secs"]:
            continue
        on, off = _side(split["on"]), _side(split["off"])
        team_totals = team_totals or _side(split["team"])
        enough = min(on["poss"], off["poss"]) >= MIN_ON_OFF_POSSESSIONS
        diff = on["net"] - off["net"] if enough and on["net"] is not None and off["net"] is not None else None
        rows.append({
            "player_id": player.espn_athlete_id,
            "player_name": player.display_name,
            "position": player.position,
            "headshot_url": player.headshot_url,
            "games": len({iv["game_id"] for iv in intervals if pid in iv["lineup"].get(team_id, ())}),
            "minutes": split["on"]["secs"] / 60,
            "on": on,
            "off": off,
            "on_off_net": diff,
        })
    rows.sort(key=lambda r: (-r["minutes"], r["player_name"]))
    return {"games": games, "team": team_totals, "rows": rows}
