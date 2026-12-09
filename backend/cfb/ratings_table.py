"""
The FBS ratings table behind /api/cfb/ratings/: stored L1 ratings (CFBTeamRating) plus what the page shows
beside them, all computed from the games the ratings were fitted on (completed, Eastern date <= as_of).

    rating           stored L1 v0 rating: points vs an average FBS team, neutral field
    adj_points_for   expected points against an average FBS defense, neutral field (points model, cfb.cfp)
    adj_points_against   likewise against an average FBS offense; lower is better
    sos_played       average opponent rating over the games played, road games harder and home games easier by
                     the home-field edge: how many points an average FBS team would be expected to lose by,
                     per game, against this schedule (so higher = harder; FCS opponents count at their rating)

Margins only: nothing here is a win probability (L1 v0 failed the probability bar).
"""

from collections import defaultdict

from django.core.cache import cache
from django.db.models import Max

from cfb.cfp import adjusted_points, fit_points, PointsModel
from cfb.l1 import ET
from cfb.logos import logo_url
from cfb.models import CFBGame, CFBTeamRating, CFBTeamSeason

MODEL = "l1-v0"
CACHE_SECONDS = 600


def games_through(season: int, as_of) -> list:
    """Completed, scored games of the season dated (US Eastern) on or before as_of, with both teams loaded."""
    qs = CFBGame.objects.filter(season=season, completed=True, home_points__isnull=False,
                                away_points__isnull=False).select_related("home_team", "away_team")
    return [g for g in qs if g.start_date.astimezone(ET).date() <= as_of]


def fit_season_points(games: list, params: dict) -> tuple[PointsModel, set[int]]:
    """The points model on these games with the rating's lam / lam_fcs; also the FCS team ids."""
    fcs = {g.home_team.espn_id for g in games if g.home_level == "fcs"} | \
          {g.away_team.espn_id for g in games if g.away_level == "fcs"}
    rows = [{"home_id": g.home_team.espn_id, "away_id": g.away_team.espn_id, "is_neutral": g.is_neutral,
             "home_points": g.home_points, "away_points": g.away_points} for g in games]
    return fit_points(rows, fcs, lam=params["lam"], lam_fcs=params["lam_fcs"]), fcs


def latest_run(model: str = MODEL, season: int | None = None, as_of=None):
    """(season, as_of) of the requested stored ratings; defaults to the latest season, then its latest date.
    None when nothing is stored for the request."""
    rows = CFBTeamRating.objects.filter(model=model)
    if season is None:
        season = rows.aggregate(m=Max("season"))["m"]
    if season is None:
        return None
    rows = rows.filter(season=season)
    if as_of is None:
        as_of = rows.aggregate(m=Max("as_of"))["m"]
    if as_of is None or not rows.filter(as_of=as_of).exists():
        return None
    return season, as_of


def available_runs(model: str = MODEL) -> list[dict]:
    pairs = CFBTeamRating.objects.filter(model=model).values_list("season", "as_of").distinct()
    return [{"season": s, "as_of": a.isoformat()} for s, a in sorted(pairs, reverse=True)]


def build_table(season: int, as_of, model: str = MODEL) -> dict:
    """{"hfa", "games", "teams": [row, ...]} for the FBS teams, best rating first (stored rank)."""
    ratings = list(CFBTeamRating.objects.filter(model=model, season=season, as_of=as_of).select_related("team"))
    rating = {r.team.espn_id: r.rating for r in ratings}
    hfa, params = ratings[0].hfa, ratings[0].params
    games = games_through(season, as_of)
    key = f"cfb:ratings-table:{model}:{season}:{as_of}:{len(games)}"
    cached = cache.get(key)
    if cached is None:
        points, fcs = fit_season_points(games, params)
        fbs = [t for t in rating if t not in fcs and t in points.off]
        cached = adjusted_points(points, fbs)
        cache.set(key, cached, CACHE_SECONDS)
    adjusted = cached

    wins, losses, difficulty = defaultdict(int), defaultdict(int), defaultdict(list)
    for g in games:
        home, away = g.home_team.espn_id, g.away_team.espn_id
        home_won = g.home_points > g.away_points
        wins[home] += home_won
        losses[home] += not home_won
        wins[away] += not home_won
        losses[away] += home_won
        site = 0.0 if g.is_neutral else hfa
        if away in rating:
            difficulty[home].append(rating[away] - site)   # home team: its opponent plays on the road
        if home in rating:
            difficulty[away].append(rating[home] + site)
    conference = dict(CFBTeamSeason.objects.filter(season=season).values_list("team__espn_id", "conference"))

    teams = []
    for r in sorted((r for r in ratings if r.level == "fbs"), key=lambda r: (r.rank is None, r.rank)):
        t = r.team
        pf, pa = adjusted.get(t.espn_id, (None, None))
        faced = difficulty[t.espn_id]
        teams.append({
            "rank": r.rank, "team_id": t.espn_id, "slug": t.slug, "name": t.school, "logo_url": logo_url(t.espn_id),
            "conference": conference.get(t.espn_id, ""), "wins": wins[t.espn_id], "losses": losses[t.espn_id],
            "record": f"{wins[t.espn_id]}-{losses[t.espn_id]}", "games": r.games,
            "rating": round(r.rating, 1),
            "adj_points_for": None if pf is None else round(pf, 1),
            "adj_points_against": None if pa is None else round(pa, 1),
            "sos_played": round(sum(faced) / len(faced), 1) if faced else None,
        })
    return {"hfa": round(hfa, 2), "games": len(games), "teams": teams}
