"""
Which stored games were actually played.

Canceled games are stored as 'final' with a 0-0 score (2005-2025: 1,794 games, 933 in 2020-21). A
game with no result is not a loss for anyone: leave it out of anything that lists or counts games.
"""

from django.db.models import Q


def played_games_q(prefix: str = "") -> Q:
    """Q keeping every game except those stored as 'final' with 0-0.

    On Game: Game.objects.filter(played_games_q()). Through a foreign key to Game:
    TeamGameStats.objects.filter(played_games_q("game__")). Games that are not final (scheduled,
    in progress) and games with a missing score are kept.
    """
    return ~Q(**{f"{prefix}status": "final", f"{prefix}home_score": 0, f"{prefix}away_score": 0})
