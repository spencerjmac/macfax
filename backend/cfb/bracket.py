"""
The interactive CFP bracket behind /api/cfb/cfp/<season>/ (V0-9): the bracket config, completed results, our
picks, and the projected score of every pairing that can happen at every slot, so the page never re-implements
the model. Ratings are the latest stored L1 v0 ratings; campus games get the season's HFA, neutral games none
(cfb.cfp.project_game). Projected scores and picks only: nothing here is a win probability.
"""

import json
import logging

from django.core.cache import cache

from cfb.cfp import CONFIG_DIR, LABEL, is_lean, load_bracket, project_game, run_bracket
from cfb.logos import URL_PREFIX
from cfb.models import CFBGame, CFBTeam, CFBTeamRating
from cfb.ratings_table import CACHE_SECONDS, MODEL, fit_season_points, games_through, latest_run

logger = logging.getLogger(__name__)


def tiles_path(season: int):
    return CONFIG_DIR / f"{season}_tiles.json"


def load_tiles(season: int) -> dict:
    """{espn id (str): {bg, outline}}, written by cfb_build_cfp_tiles; {} before it has run."""
    path = tiles_path(season)
    return json.loads(path.read_text()) if path.exists() else {}


def seeds_of(cfg: dict) -> dict[int, int]:
    return {int(k): v for k, v in cfg["seeds"].items()}


def reachable(cfg: dict) -> dict[str, tuple[list[int], list[int]]]:
    """{slot: (teams that can be on the home side, teams that can be on the away side)}."""
    seeds, out, field = seeds_of(cfg), {}, {}
    for g in cfg["games"]:
        sides = []
        for s in ("home", "away"):
            kind, ref = g[s].split(":")
            sides.append([seeds[int(ref)]] if kind == "seed" else field[ref])
        out[g["slot"]] = (sides[0], sides[1])
        field[g["slot"]] = sides[0] + sides[1]
    return out


def completed_results(cfg: dict) -> dict[str, dict]:
    """{slot: {winner_id, scores: {team id: points}}} for the bracket games already played. A slot's stored game
    is its configured ESPN id; a semifinal without one is whichever semifinal event has the two teams that won
    the feeder games. A completed game whose teams aren't the slot's teams is logged and left out."""
    seeds = seeds_of(cfg)
    ids = [g["espn_id"] for g in cfg["games"] if g["espn_id"]] + list(cfg.get("semifinal_events", {}).values())
    stored = {
        g.espn_id: g
        for g in CFBGame.objects.filter(espn_id__in=ids, completed=True, home_points__isnull=False,
                                        away_points__isnull=False).select_related("home_team", "away_team")
    }
    out: dict[str, dict] = {}
    for slot in cfg["games"]:
        expected = []
        for s in ("home", "away"):
            kind, ref = slot[s].split(":")
            expected.append(seeds[int(ref)] if kind == "seed" else out.get(ref, {}).get("winner_id"))
        if None in expected:
            continue
        candidates = [slot["espn_id"]] if slot["espn_id"] else list(cfg.get("semifinal_events", {}).values())
        for espn_id in candidates:
            game = stored.get(espn_id)
            if game is None:
                continue
            scores = {game.home_team.espn_id: game.home_points, game.away_team.espn_id: game.away_points}
            if set(scores) != set(expected):
                if slot["espn_id"]:
                    logger.error("CFP %s: stored game %s has teams %s, bracket expects %s", slot["slot"],
                                 espn_id, sorted(scores), sorted(expected))
                continue
            out[slot["slot"]] = {"winner_id": max(scores, key=scores.get),
                                 "scores": {str(t): p for t, p in scores.items()}}
            break
    return out


def pairing(home: int, away: int, neutral: bool, rating: dict, hfa: float, points) -> dict:
    p = project_game(home, away, neutral, rating, hfa, points)
    return {"home_id": home, "away_id": away, "home_score": p["score_home_int"], "away_score": p["score_away_int"],
            "pick_id": p["pick"], "lean": is_lean(p["margin_home"])}


def build_bracket(season: int, model: str = MODEL) -> dict | None:
    """The API payload, or None without a bracket config or stored ratings for the season."""
    if not (CONFIG_DIR / f"{season}.json").exists():
        return None
    run = latest_run(model, season)
    if run is None:
        return None
    _, as_of = run
    cfg = load_bracket(season)
    rows = list(CFBTeamRating.objects.filter(model=model, season=season, as_of=as_of).select_related("team"))
    rating = {r.team.espn_id: r.rating for r in rows}
    hfa, params = rows[0].hfa, rows[0].params
    games = games_through(season, as_of)
    results = completed_results(cfg)

    key = f"cfb:cfp:{model}:{season}:{as_of}:{len(games)}"
    points = cache.get(key)
    if points is None:
        points, _ = fit_season_points(games, params)
        cache.set(key, points, CACHE_SECONDS)

    seeds = seeds_of(cfg)
    teams_by_id = {t.espn_id: t for t in CFBTeam.objects.filter(espn_id__in=seeds.values())}
    tiles = load_tiles(season)
    record = {t: [0, 0] for t in seeds.values()}
    for g in games:
        home_won = g.home_points > g.away_points
        for team, won in ((g.home_team.espn_id, home_won), (g.away_team.espn_id, not home_won)):
            if team in record:
                record[team][0 if won else 1] += 1

    teams = []
    for seed, tid in sorted(seeds.items()):
        t, tile = teams_by_id[tid], tiles.get(str(tid))
        teams.append({
            "team_id": tid, "seed": seed, "name": t.school, "slug": t.slug, "abbreviation": t.abbreviation,
            "record": f"{record[tid][0]}-{record[tid][1]}",
            "tile": None if tile is None else
            {"bg": tile["bg"], "outline": tile["outline"], "logo_url": f"{URL_PREFIX}tiles/{tid}.png"},
        })

    sides = reachable(cfg)
    slots = [{
        "slot": g["slot"], "round": g["round"], "bowl": g.get("bowl"), "site": g["site"], "date": g["date"],
        "neutral": g["neutral"], "home_from": g["home"], "away_from": g["away"], "result": results.get(g["slot"]),
        "pairings": [pairing(h, a, g["neutral"], rating, hfa, points)
                     for h in sides[g["slot"]][0] for a in sides[g["slot"]][1]],
    } for g in cfg["games"]]

    # Our picks: the model's pick at every slot, with played games' real winners in their place
    by_event = {g["slot"]: g["espn_id"] or g["slot"] for g in cfg["games"]}
    keyed = {**cfg, "games": [{**g, "espn_id": by_event[g["slot"]]} for g in cfg["games"]]}
    ours = run_bracket(keyed, rating, hfa, points,
                       {by_event[slot]: r["winner_id"] for slot, r in results.items()})
    picks = {b["slot"]: b["advances"] for b in ours}

    return {"season": season, "title": cfg["label"], "label": LABEL, "model": model,
            "ratings_as_of": as_of.isoformat(), "teams": teams, "slots": slots, "picks": picks,
            "champion_id": picks[cfg["games"][-1]["slot"]]}
