"""
Lineup integrity of a season's stints (nightly run-log line; check_ncaa_lineup_integrity).

Two signs that a team-game's stints can't give MPR its lineups:
- unboxed: a stint player has no box row in that game. 2025-26: ESPN had given some players a second athlete
  id, the play-by-play named one and our box rows the other, so the box row's starter never subbed out and a
  sixth player came on (High Point, Oakland, Stetson, DePaul; fixed by merge_ncaa_players + PlayerEspnAlias);
- low: the RAPM dataset's valid 5v5 segments (datasets.extract_lineup_segments: exactly five a side) hold under
  half the team's box-score possessions (FGA + 0.44 FTA + TOV - ORB) in a D-I v D-I game that has stints.
"""
from __future__ import annotations

from collections import Counter, defaultdict

LOW_RATIO = 0.5


def lineup_integrity(season_year: int, dataset: dict | None = None) -> dict:
    """{"team_games", "unboxed", "low", "flagged", "teams": [(slug, flagged team-games)], "flagged_keys"}."""
    from django.db.models import Exists, OuterRef

    from ncaa.analytics.player_value.bpr.datasets import build_rapm_dataset
    from ncaa.analytics.player_value.d1_games import d1_vs_d1_games_q
    from ncaa.models import PlayerGameStats, PlayerGameStint, TeamGameStats

    stints = PlayerGameStint.objects.filter(game__season_year=season_year)
    with_stints = set(stints.values_list("game_id", "team_id").distinct())
    unboxed = set(stints.filter(~Exists(PlayerGameStats.objects.filter(
        game_id=OuterRef("game_id"), player_id=OuterRef("player_id")))).values_list("game_id", "team_id").distinct())

    ds = dataset if dataset is not None else build_rapm_dataset([season_year], verbose=False)
    seg: dict[tuple, float] = defaultdict(float)          # (game, "home"/"away") -> 5v5 possessions
    for o in ds["observations"]:
        seg[(o["game_id"], "home")] += o["home_poss"]
        seg[(o["game_id"], "away")] += o["away_poss"]
    low, slugs = set(), {}
    for t in (TeamGameStats.objects.filter(d1_vs_d1_games_q([season_year], "game__"), game__status="final", fga__gt=0)
              .values("game_id", "team_id", "team__slug", "game__home_team_id", "fga", "fta", "tov", "oreb")):
        key = (t["game_id"], t["team_id"])
        slugs[key] = t["team__slug"]
        if key not in with_stints:
            continue
        box = t["fga"] + 0.44 * (t["fta"] or 0) + t["tov"] - t["oreb"]
        side = "home" if t["team_id"] == t["game__home_team_id"] else "away"
        if box > 0 and seg.get((t["game_id"], side), 0.0) < LOW_RATIO * box:
            low.add(key)
    flagged = unboxed | low
    if flagged - set(slugs):
        from ncaa.models import Team
        names = dict(Team.objects.filter(pk__in={t for _, t in flagged - set(slugs)}).values_list("pk", "slug"))
        slugs.update({k: names.get(k[1], str(k[1])) for k in flagged - set(slugs)})
    teams = Counter(slugs[k] for k in flagged).most_common()
    return {"team_games": len(with_stints), "unboxed": len(unboxed), "low": len(low), "flagged": len(flagged),
            "teams": teams, "flagged_keys": sorted(flagged)}


def integrity_note(r: dict, top: int = 5) -> str:
    """One run-log line, e.g. 'team-games with stints 5873: stint player without box row 0, 5v5 < 0.5x box 2 (high-point 1, ...)'."""
    teams = ", ".join(f"{s} {n}" for s, n in r["teams"][:top]) + (" ..." if len(r["teams"]) > top else "")
    return (f"team-games with stints {r['team_games']}: stint player without box row {r['unboxed']}, "
            f"5v5 poss < {LOW_RATIO}x box {r['low']}" + (f" ({teams})" if teams else ""))
