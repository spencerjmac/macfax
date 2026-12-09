"""
Power 30 API (read-only), serving the rows compute_power_rankings stores.
"record" is the overall record (all final games, incl. non-D-I, as ESPN shows it); "di_record" is the D-I v
D-I record the model uses. "label" is "through <as_of_date>"; a non-empty "late_games_until" (HH:MM ET) means
next-day games that tipped before it are included.

GET /api/ncaa/power30/?season=&date=&limit=&version=
    season: ending year (default: the latest season with stored rankings of the version)
    date:   YYYY-MM-DD stored as-of date (default: the latest stored date of the season for the version)
    version: model version, v1 or v2 (default: the default version in ncaa/analytics/power30_config.py, v2);
            v1 and v2 runs of a date coexist, and the default never falls back to the other version
    limit:  rows from rank 1 (default 30, max 365)
    conference=1: each row also carries "conference" (the season's membership code, null when the team has none),
            "adj_em" (the run's stored AdjEM as of its date, BPR prior included) and "conference_record" ("W-L" of its conference games through the as-of date, "0-0" before any;
            ncaa/analytics/conference_record.py), and the response a "conference_games" summary: the games
            counted by the membership+neutral fallback (ESPN flag missing), games flagged conference whose
            teams are in different conferences, and games with no usable score
GET /api/ncaa/power30/dates/?season=&version=
    stored as-of dates of the season for the version, oldest first, with team counts and QA alert counts
"""

from datetime import date, time

from django.db.models import Max
from rest_framework.response import Response
from rest_framework.views import APIView

from ncaa.analytics import power30_config as cfg
from ncaa.analytics.conference_record import conference_membership, conference_records
from ncaa.models import PowerRanking, PowerRankingRun

DEFAULT_LIMIT = 30
MAX_LIMIT = 365


def _bad(msg):
    return Response({"detail": msg}, status=400)


def _version(request):
    """(version, error response). Default: the default model version."""
    version = request.query_params.get("version") or cfg.DEFAULT_VERSION
    if version not in cfg.VERSIONS:
        return None, _bad(f"version must be one of {', '.join(cfg.VERSIONS)}")
    return version, None


def _season_year(request, version):
    """(year, error response). Default: the latest season with a stored run of the version."""
    raw = request.query_params.get("season")
    if raw in (None, ""):
        year = PowerRankingRun.objects.filter(version=version).aggregate(y=Max("season__year"))["y"]
        if year is None:
            return None, Response({"detail": f"No Power 30 {version} rankings stored"}, status=404)
        return year, None
    try:
        return int(raw), None
    except ValueError:
        return None, _bad("season must be an integer year")


def _team(t):
    return {"id": t.id, "slug": t.slug, "name": t.name, "logo_url": t.logo_url}


class Power30View(APIView):
    def get(self, request):
        version, err = _version(request)
        if err:
            return err
        year, err = _season_year(request, version)
        if err:
            return err
        raw_limit = request.query_params.get("limit", DEFAULT_LIMIT)
        try:
            limit = int(raw_limit)
        except (TypeError, ValueError):
            return _bad("limit must be an integer")
        if not 1 <= limit <= MAX_LIMIT:
            return _bad(f"limit must be between 1 and {MAX_LIMIT}")
        runs = PowerRankingRun.objects.filter(season__year=year, version=version)
        raw_date = request.query_params.get("date")
        if raw_date:
            try:
                as_of = date.fromisoformat(raw_date)
            except ValueError:
                return _bad("date must be YYYY-MM-DD")
            run = runs.filter(as_of_date=as_of).first()
        else:
            run = runs.order_by("-as_of_date").first()
        if run is None:
            return Response({"detail": f"No Power 30 {version} rankings stored for season {year}"
                                       + (f" as of {raw_date}" if raw_date else "")}, status=404)

        rows = (PowerRanking.objects.filter(season=run.season, as_of_date=run.as_of_date, version=version,
                                            rank__lte=limit)
                .select_related("team").order_by("rank"))
        with_conference = request.query_params.get("conference") in ("1", "true")
        if with_conference:
            membership = conference_membership(year)
            late = time.fromisoformat(run.late_games_until) if run.late_games_until else None
            conf = conference_records(year, run.as_of_date, late, membership)
        data = []
        for r in rows:
            data.append({
                "rank": r.rank, "prev_rank": r.prev_rank, "team": _team(r.team),
                "record": f"{r.overall_wins}-{r.overall_losses}",
                "overall_record": f"{r.overall_wins}-{r.overall_losses}", "di_record": f"{r.di_wins}-{r.di_losses}",
                "q1_record": f"{r.q1_wins}-{r.q1_losses}", "score": r.score,
                "sor_rank": r.sor_rank, "wab_rank": r.wab_rank, "gv_rank": r.gv_rank,
                "sor": r.sor_value, "wab": r.wab_value, "game_value": r.gv_value,
                "power_rank": r.power_rank, "resume_rank": r.resume_rank,
                "power_pillar_rank": r.power_pillar_rank, "eligible": r.eligible, "ineligible_reason": r.ineligible_reason,
                "games_since_prev": r.games_since_prev, "series_vs_neighbors": r.series_vs_neighbors,
                **({"conference": membership.get(r.team.slug), "adj_em": r.adj_em,
                    "conference_record": "{}-{}".format(*conf["records"].get(r.team.slug, (0, 0)))}
                   if with_conference else {}),
            })
        return Response({
            "season": year, "as_of_date": run.as_of_date.isoformat(),
            "label": f"through {run.as_of_date.isoformat()}", "late_games_until": run.late_games_until,
            "prev_date": run.prev_date.isoformat() if run.prev_date else None,
            "version": run.version, "n_teams": run.n_teams, "limit": limit,
            "qa": {"flags": run.qa_flags, "metrics": run.qa_metrics},
            "rankings": data,
            **({"conference_games": {k: conf[k] for k in ("fallback", "mismatch", "unscored")}}
               if with_conference else {}),
        })


class Power30DatesView(APIView):
    def get(self, request):
        version, err = _version(request)
        if err:
            return err
        year, err = _season_year(request, version)
        if err:
            return err
        runs = PowerRankingRun.objects.filter(season__year=year, version=version).order_by("as_of_date")
        return Response({"season": year, "version": version, "dates": [
            {"as_of_date": r.as_of_date.isoformat(), "n_teams": r.n_teams, "qa_alerts": len(r.qa_flags or [])}
            for r in runs]})
