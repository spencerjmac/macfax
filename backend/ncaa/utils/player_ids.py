"""
ESPN athlete id -> Player, through PlayerEspnAlias.

A Player's canonical ESPN id is Player.espn_athlete_id; ids ESPN has also used for him (a duplicate Player folded
in by merge_ncaa_players) live in PlayerEspnAlias. Every sync that reads ESPN athlete ids resolves them here, so
an alias never creates a second Player again and the play-by-play's ids land on the player with the box rows.
"""
from __future__ import annotations

import re
import unicodedata

_SUFFIX = re.compile(r"\b(jr|sr|ii|iii|iv|v)\b")


def canonical_espn_ids(ids) -> dict[str, str]:
    """{alias ESPN id: the canonical ESPN id of its player} for the given ids that are aliases."""
    from ncaa.models import PlayerEspnAlias

    ids = {str(i) for i in ids if i}
    if not ids:
        return {}
    return {a: c for a, c in PlayerEspnAlias.objects.filter(espn_athlete_id__in=ids)
            .values_list("espn_athlete_id", "player__espn_athlete_id")}


def espn_player_map() -> dict:
    """{ESPN athlete id: Player} for every canonical id and every alias."""
    from ncaa.models import Player, PlayerEspnAlias

    players = list(Player.objects.all())
    by_pk = {p.pk: p for p in players}
    out = {p.espn_athlete_id: p for p in players}
    for alias, pid in PlayerEspnAlias.objects.values_list("espn_athlete_id", "player_id"):
        out[alias] = by_pk[pid]
    return out


def normalize_name(name: str) -> str:
    """Lower-case ASCII letters, no punctuation or Jr./Sr./II-V suffix: 'Ilija Milijaševic' == 'Ilija Milijasevic'."""
    s = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z ]", " ", s.replace("'", "").replace(".", ""))
    return " ".join(_SUFFIX.sub(" ", s).split())
