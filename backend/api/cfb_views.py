"""
CFB ratings API (read-only): the stored L1 v0 ratings as a table of FBS teams.

GET /api/cfb/ratings/?season=&as_of=
    season: start year (default: the latest season with stored ratings)
    as_of:  YYYY-MM-DD stored ratings date (default: the latest stored date of the season)
    -> {model, season, season_display, as_of, hfa, games, available: [{season, as_of}], teams: [...]}
Each team: rank (FBS), team_id (ESPN), slug, name, logo_url, conference, wins, losses, record, games, rating,
adj_points_for, adj_points_against, sos_played (cfb/ratings_table.py defines them). Margins and scores only:
L1 v0 failed the win-probability bar, so there are no probabilities anywhere in this API.
404 when no ratings are stored for the request, 400 on a bad parameter.
"""

from datetime import date

from rest_framework.response import Response
from rest_framework.views import APIView

from cfb.bracket import build_bracket
from cfb.ratings_table import MODEL, available_runs, build_table, latest_run


def _bad(msg):
    return Response({"detail": msg}, status=400)


class CFBRatingsView(APIView):
    def get(self, request):
        raw_season, raw_as_of = request.query_params.get("season"), request.query_params.get("as_of")
        try:
            season = int(raw_season) if raw_season not in (None, "") else None
        except ValueError:
            return _bad("season must be an integer year")
        try:
            as_of = date.fromisoformat(raw_as_of) if raw_as_of not in (None, "") else None
        except ValueError:
            return _bad("as_of must be YYYY-MM-DD")
        run = latest_run(MODEL, season, as_of)
        if run is None:
            return Response({"detail": "No CFB ratings stored for this request"}, status=404)
        season, as_of = run
        return Response({
            "model": MODEL, "season": season, "season_display": str(season), "as_of": as_of.isoformat(),
            **build_table(season, as_of), "available": available_runs(),
        })


class CFBPlayoffView(APIView):
    """GET /api/cfb/cfp/<season>/: the CFP bracket, completed results, our picks and the projected score of
    every pairing at every slot (cfb/bracket.py). Scores and picks only, never a probability. 404 without a
    bracket config or stored ratings for the season."""

    def get(self, request, season):
        data = build_bracket(season)
        if data is None:
            return Response({"detail": "No CFB playoff bracket for this season"}, status=404)
        return Response(data)
