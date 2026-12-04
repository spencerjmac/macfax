"""
Which stored games were actually played.

Canceled and postponed games have status 'canceled' / 'postponed'. Older ingests stored them as
'final' with a 0-0 score, and 120 games played in 2011-13 are also stored 'final' 0-0 because ESPN
has no score for them. A game with no result is not a loss for anyone: leave it out of anything that
lists or counts games.
"""

from django.db.models import Q

NOT_PLAYED_STATUSES = ("canceled", "postponed")


def played_games_q(prefix: str = "") -> Q:
    """Q dropping canceled and postponed games, and games stored as 'final' with 0-0.

    On Game: Game.objects.filter(played_games_q()). Through a foreign key to Game:
    TeamGameStats.objects.filter(played_games_q("game__")). Other games that are not final
    (scheduled, in progress) and games with a missing score are kept.
    """
    return (~Q(**{f"{prefix}status__in": NOT_PLAYED_STATUSES})
            & ~Q(**{f"{prefix}status": "final", f"{prefix}home_score": 0, f"{prefix}away_score": 0}))
