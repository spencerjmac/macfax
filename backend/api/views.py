"""
DRF Views for CBB Analytics API
"""

from datetime import date

from ncaa.analytics.conference_record import season_records as conference_season_records
from ncaa.analytics.team_schedule import team_schedule
from ncaa.constants import has_lineup_data, is_box_mpr_season
from ncaa.seasons import get_current_season
from api.on_off import MIN_ON_OFF_POSSESSIONS, team_on_off
from ncaa.utils.d1 import d1_q
from ncaa.utils.played_games import played_games_q
from django.core.cache import cache
from django.views.decorators.cache import cache_page
from django.utils.decorators import method_decorator
from rest_framework import viewsets, status, generics
from rest_framework.decorators import action
from rest_framework.permissions import IsAdminUser
from rest_framework.response import Response
from rest_framework.views import APIView
from django.shortcuts import get_object_or_404
from django.db.models import F, Q, Subquery, OuterRef

from ncaa.models import (
    Season,
    Conference,
    Team,
    TeamSeasonStats,
    Game,
    TeamGameStats,
    TeamSeasonMetrics,
    TeamSeasonRatings,
    NationalAverages,
    PipelineConfig,
    PlayerSeasonStats,
    PlayerMarketValue,
)
from .player_percentiles import PercentileLookup
from .pre_lineup_mpr import BOX_MPR_FIELDS, served_mpr_field
from .serializers import (
    RosterPlayerSeasonStatsSerializer,
    SeasonSerializer,
    ConferenceSerializer,
    TeamSerializer,
    TeamSeasonStatsSerializer,
    RankingsSerializer,
    TeamDetailSerializer,
    # Game log serializers
    GameSerializer,
    TeamGameStatsSerializer,
    GameLogSerializer,
    TeamSeasonMetricsSerializer,
    TeamSeasonRatingsSerializer,
    GameDetailSerializer,
    PipelineConfigSerializer,
    PlayerSeasonStatsSerializer,
)
from .matchup_engine import (
    forecast_game,
    compute_matchup_four_factors,
    compute_points_from_four_factors,
    identify_top_drivers,
    compute_shot_profile_edges,
    compute_volatility_ranges,
    compute_volatility_score,
    format_recent_form,
)


def with_market_value(qs):
    """Annotate PlayerSeasonStats rows with their PlayerMarketValue (for W.Add to date)."""
    pmv = PlayerMarketValue.objects.filter(player=OuterRef("player"), season=OuterRef("season"))
    return qs.annotate(
        pmv_marginal_wins=Subquery(pmv.values("marginal_wins")[:1]),
        pmv_minutes_share=Subquery(pmv.values("minutes_share")[:1]),
    )


class SeasonViewSet(viewsets.ReadOnlyModelViewSet):
    """
    GET /api/seasons
    Returns list of all available seasons

    Query Params:
    - has_ratings: if 'true', only return seasons that have TeamSeasonRatings data and final games
    """

    serializer_class = SeasonSerializer
    pagination_class = None  # Disable pagination for seasons

    def get_queryset(self):
        from ncaa.models import TeamSeasonRatings
        qs = Season.objects.all()
        if self.request.query_params.get('has_ratings') == 'true':
            seasons_with_ratings = (
                TeamSeasonRatings.objects.values_list('season_id', flat=True).distinct()
            )
            # ...and real games: a pipeline run before tip-off can leave all-zero ratings
            # rows that would list an empty season in the picker.
            seasons_with_games = Game.objects.filter(status='final').values_list('season_year', flat=True)
            qs = qs.filter(id__in=seasons_with_ratings, year__in=seasons_with_games)
        return qs


class ConferenceViewSet(viewsets.ReadOnlyModelViewSet):
    """
    GET /api/conferences/?season=2027

    Conferences that have teams in a season (default: the current season), so a
    realigned league does not list conferences that no longer exist (WAC, MAAC)
    or have not started yet (P12). Falls back to every conference when the season
    has none assigned yet. ?all=true returns every conference ever stored.
    """

    serializer_class = ConferenceSerializer
    pagination_class = None  # Disable pagination for conferences

    def get_queryset(self):
        qs = Conference.objects.all()
        params = self.request.query_params
        if params.get("all") == "true":
            return qs

        season_year = None
        if params.get("season"):
            try:
                season_year = int(params["season"])
            except ValueError:
                return qs
        else:
            current = Season.objects.filter(is_current=True).first()
            season_year = current.year if current else None
        if season_year is None:
            return qs

        in_season = qs.filter(
            id__in=TeamSeasonMetrics.objects.filter(
                season__year=season_year, conference__isnull=False
            ).values("conference_id")
        )
        return in_season if in_season.exists() else qs


def game_score_totals(season, is_pre_tournament):
    """{team_id: (games, points, opponent points)} from Game final scores.

    Covers the same games as TeamSeasonMetrics (metrics_game_stats_q), including
    games whose box score is missing, so PTS / OPP PTS per game need no box.
    """
    from django.db.models import Case, Count, F, IntegerField, Sum, When
    from django.db.models.functions import Coalesce
    from ncaa.utils.metrics_scope import metrics_game_stats_q

    is_home = When(game__home_team_id=F("team_id"), then=Coalesce("game__home_score", 0))
    is_home_opp = When(game__home_team_id=F("team_id"), then=Coalesce("game__away_score", 0))
    rows = (
        TeamGameStats.objects.filter(metrics_game_stats_q(season, is_pre_tournament))
        .values("team_id")
        .annotate(
            n=Count("id"),
            pts=Sum(Case(is_home, default=Coalesce("game__away_score", 0), output_field=IntegerField())),
            opp=Sum(Case(is_home_opp, default=Coalesce("game__home_score", 0), output_field=IntegerField())),
        )
    )
    return {r["team_id"]: (r["n"], r["pts"], r["opp"]) for r in rows}


@method_decorator(cache_page(60 * 5), name="list")  # Cache for 5 minutes
class RankingsViewSet(viewsets.ReadOnlyModelViewSet):
    """
    GET /api/rankings?season=2026&sort=adj_em&dir=desc&conference=B10&search=mich

    Returns sortable/filterable rankings table

    Query Params:
    - season: year (default: current season)
    - sort: field to sort by (default: rank)
    - dir: asc or desc (default: asc)
    - conference: conference code filter
    - search: team name search
    """

    serializer_class = RankingsSerializer
    # pagination_class uses default settings (PAGE_SIZE: 500, enough for all 365 D1 teams)

    def get_queryset(self):
        from django.db.models import Prefetch, Window, F
        from django.db.models.functions import RowNumber

        # Get season (default to current)
        season_year = self.request.query_params.get("season")
        if season_year:
            season = get_object_or_404(Season, year=season_year)
        else:
            season = Season.objects.filter(is_current=True).first()

        is_pre_tournament = self.request.query_params.get("pre_tournament") == "true"
        # For get_serializer_context (PTS / OPP PTS from final scores)
        self._rankings_scope = (season, is_pre_tournament)
        
        base_qs = TeamSeasonRatings.all_objects.filter(is_pre_tournament=is_pre_tournament)

        # Filter to D1 teams only, then immediately annotate with a live sequential
        # rank (d1_rank) using a window function over AdjEM descending.  This
        # guarantees ranks are always 1…N with no gaps, regardless of what is
        # stored in rank_adj_em (which may have been computed before non-D1 teams
        # were purged and therefore contains gaps when filtered to D1 only).
        queryset = (
            base_qs.filter(d1_q(season, "team"), season=season, games_played__gt=0)
            .select_related("team", "season")
            .prefetch_related(
                Prefetch(
                    "team__season_metrics",
                    queryset=TeamSeasonMetrics.all_objects.filter(season=season, is_pre_tournament=is_pre_tournament),
                    to_attr="_metrics_for_season",
                )
            )
            .annotate(
                d1_rank=Window(
                    expression=RowNumber(),
                    order_by=F("adj_em").desc(),
                )
            )
        )

        # Search by team name
        search = self.request.query_params.get("search")
        if search:
            queryset = queryset.filter(
                Q(team__name__icontains=search) | Q(team__slug__icontains=search)
            )

        # Sorting
        sort_field = self.request.query_params.get("sort", "rank")
        sort_dir = self.request.query_params.get("dir", "asc")

        # Map frontend field names to model field names
        field_mapping = {
            "rank": "d1_rank",
            "adj_em": "adj_em",
            "adj_o": "adj_o",
            "adj_d": "adj_d",
            "adj_tempo": "adj_tempo",
            "aor_100": "adj_o",
            "adr_100": "adj_d",
            "net_100": "adj_em",
            # Adjusted Four Factors - Offense
            "efg_pct": "adj_efg_pct",
            "tov_pct": "adj_tov_pct",
            "orb_pct": "adj_orb_pct",
            "ftr": "adj_ftr",
            # Adjusted Four Factors - Defense
            "efg_pct_d": "adj_opp_efg_pct",
            "tov_pct_d": "adj_opp_tov_pct",
            "orb_pct_d": "adj_opp_orb_pct",
            "ftr_d": "adj_opp_ftr",
            # Adjusted Four Factor Margins
            "efg_margin": "adj_efg_margin",
            "tov_edge": "adj_tov_edge",
            "reb_edge": "adj_reb_edge",
            "ftr_margin": "adj_ftr_margin",
            # Four Factor Index
            "four_factor_index_100": "ffi_adj",
            "raw_four_factor_index_100": "ffi_raw",
            # Other
            "team__name": "team__name",
        }

        # Get the actual field name to sort by
        actual_field = field_mapping.get(sort_field, "rank_adj_em")

        # Apply sort direction
        order_prefix = "-" if sort_dir == "desc" else ""
        queryset = queryset.order_by(f"{order_prefix}{actual_field}")

        return queryset

    def get_serializer_context(self):
        context = super().get_serializer_context()
        season, is_pre_tournament = getattr(self, "_rankings_scope", (None, False))
        if season is not None:
            context["game_score_totals"] = game_score_totals(season, is_pre_tournament)
            context["conference_records"] = self._conference_records(season, is_pre_tournament)
        return context

    def _conference_records(self, season, is_pre_tournament):
        """Built once per request: all finals to date; pre-tournament rows stop at Selection Sunday."""
        if not hasattr(self, "_conf_records"):
            as_of = season.selection_sunday_date if is_pre_tournament else date.max
            self._conf_records = conference_season_records(season.year, as_of) if as_of else None
        return self._conf_records

    def list(self, request, *args, **kwargs):
        """Override list to add conference filtering after serialization"""
        queryset = self.filter_queryset(self.get_queryset())

        # Get conference filter
        conference_filter = request.query_params.get("conference")

        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            data = serializer.data

            # Apply conference filter on serialized data
            if conference_filter:
                data = [
                    item for item in data if item.get("conference") == conference_filter
                ]

            return self.get_paginated_response(data)

        serializer = self.get_serializer(queryset, many=True)
        data = serializer.data

        # Apply conference filter on serialized data
        if conference_filter:
            data = [
                item for item in data if item.get("conference") == conference_filter
            ]

        return Response(data)


class TeamViewSet(viewsets.ReadOnlyModelViewSet):
    """
    GET /api/teams?season=2026&search=michigan
    GET /api/teams/{slug}?season=2026

    Returns team information and stats
    """

    queryset = Team.objects.filter(is_d1=True)
    serializer_class = TeamSerializer
    lookup_field = "slug"

    @action(detail=True, methods=["get"])
    def stats(self, request, slug=None):
        """
        GET /api/teams/{slug}/stats?season=2026

        Returns detailed stats for a team in a specific season
        """
        team = self.get_object()

        # Get season
        season_year = request.query_params.get("season")
        if season_year:
            season = get_object_or_404(Season, year=season_year)
        else:
            season = Season.objects.filter(is_current=True).first()

        # Get stats
        stats = get_object_or_404(TeamSeasonStats, team=team, season=season)

        serializer = TeamSeasonStatsSerializer(stats)
        return Response(serializer.data)

    @action(detail=True, methods=["get"])
    def profile(self, request, slug=None):
        """
        GET /api/teams/{slug}/profile?season=2026

        Returns complete team profile with historical data
        """
        team = self.get_object()

        # Get requested season or current
        season_year = request.query_params.get("season")
        if season_year:
            season = get_object_or_404(Season, year=season_year)
        else:
            season = Season.objects.filter(is_current=True).first()

        # Get current season stats
        current_stats = (
            TeamSeasonStats.objects.filter(team=team, season=season)
            .select_related("conference")
            .first()
        )

        # Get all historical stats
        all_stats = (
            TeamSeasonStats.objects.filter(team=team)
            .select_related("season", "conference")
            .order_by("-season__year")
        )

        response_data = {
            "team": TeamSerializer(team).data,
            "current_season_stats": (
                TeamSeasonStatsSerializer(current_stats).data if current_stats else None
            ),
            "seasons": TeamSeasonStatsSerializer(all_stats, many=True).data,
        }

        return Response(response_data)

    @action(detail=True, methods=["get"])
    def games(self, request, slug=None):
        """
        GET /api/teams/{slug}/games?season=2026

        Returns list of all games for a team in a season
        """
        team = self.get_object()

        # Get season
        season_year = request.query_params.get("season")
        if season_year:
            season = get_object_or_404(Season, year=season_year)
        else:
            season = Season.objects.filter(is_current=True).first()

        # Get all games (home and away)
        games = (
            Game.objects.filter(
                Q(home_team=team) | Q(away_team=team), season_year=season.year
            )
            .select_related("home_team", "away_team")
            .order_by("game_date")
        )

        serializer = GameSerializer(games, many=True)
        return Response(
            {
                "team": TeamSerializer(team).data,
                "season_year": season.year,
                "games": serializer.data,
                "last_updated": (
                    games.latest("updated_at").updated_at if games.exists() else None
                ),
            }
        )

    @action(detail=True, methods=["get"])
    def schedule(self, request, slug=None):
        """
        GET /api/teams/{slug}/schedule/?season=2027

        Remaining games with forecasts, the projected record and the remaining SOS
        (ncaa.analytics.team_schedule). A finished season has no remaining games.
        """
        team = self.get_object()
        season_year = request.query_params.get("season")
        if season_year:
            if not season_year.isdigit():
                return Response({"error": "season must be a year"}, status=status.HTTP_400_BAD_REQUEST)
            season = get_object_or_404(Season, year=season_year)
        else:
            season = get_current_season()
        return Response(team_schedule(team, season))

    @action(detail=True, methods=["get"])
    def gamelog(self, request, slug=None):
        """
        GET /api/teams/{slug}/gamelog?season=2026

        Returns game log with derived metrics (ORtg, Four Factors, etc.)
        """
        team = self.get_object()

        # Get season
        season_year = request.query_params.get("season")
        if season_year:
            season = get_object_or_404(Season, year=season_year)
        else:
            season = Season.objects.filter(is_current=True).first()

        # Get game stats; canceled games (stored 'final' 0-0) are not games: the web's Game Log and
        # Résumé read this, and counted their "-" result as a loss
        game_stats = (
            TeamGameStats.objects.filter(played_games_q("game__"), team=team, game__season_year=season.year)
            .select_related("game", "team", "opponent")
            .order_by("game__game_date")
        )

        # Opponent ranks loaded once (live rows), not per serialized game
        opponent_ratings = {
            team_id: (rank_adj_em, net_rank)
            for team_id, rank_adj_em, net_rank in TeamSeasonRatings.objects.filter(
                season=season,
                team_id__in=game_stats.values_list("opponent_id", flat=True),
            ).values_list("team_id", "rank_adj_em", "net_rank")
        }
        serializer = GameLogSerializer(
            game_stats, many=True, context={"opponent_ratings": opponent_ratings}
        )

        return Response(
            {
                "team": TeamSerializer(team).data,
                "season_year": season.year,
                "game_log": serializer.data,
                "total_games": game_stats.count(),
                "last_updated": (
                    game_stats.latest("updated_at").updated_at
                    if game_stats.exists()
                    else None
                ),
            }
        )

    @action(detail=True, methods=["get"], url_path="season-stats")
    def season_stats_combined(self, request, slug=None):
        """
        GET /api/teams/{slug}/season-stats?season=2026

        Returns combined season stats (metrics + ratings + kill shots)
        """
        team = self.get_object()

        # Get season
        season_year = request.query_params.get("season")
        if season_year:
            season = get_object_or_404(Season, year=season_year)
        else:
            season = Season.objects.filter(is_current=True).first()

        # Get computed metrics
        metrics = TeamSeasonMetrics.objects.filter(team=team, season=season).first()

        # Get adjusted ratings
        ratings = TeamSeasonRatings.objects.filter(team=team, season=season).first()

        return Response(
            {
                "team": TeamSerializer(team).data,
                "season_year": season.year,
                "metrics": (
                    TeamSeasonMetricsSerializer(metrics).data if metrics else None
                ),
                "ratings": (
                    TeamSeasonRatingsSerializer(ratings).data if ratings else None
                ),
            }
        )


def compute_adjusted_variance(team, season, recent_games, nat_avg_ortg, hca_points):
    """
    Compute variance of (actual margin - expected margin) for recent games.

    This adjusts for opponent strength and site, giving a true measure of
    "swinginess" rather than schedule-dependent variance.

    Args:
        team: Team object
        season: Season object
        recent_games: QuerySet of TeamGameStats (most recent first)
        nat_avg_ortg: National average offensive rating
        hca_points: Home court advantage in points

    Returns:
        float: Standard deviation of margin residuals, or None if insufficient data
    """
    if len(recent_games) < 2:
        return None

    import statistics

    residuals = []

    for game_stat in recent_games:
        # Get actual margin
        try:
            opp_stat = TeamGameStats.objects.get(
                game=game_stat.game, team=game_stat.opponent
            )
            actual_margin = game_stat.pts - opp_stat.pts
        except TeamGameStats.DoesNotExist:
            continue

        # Get team and opponent ratings
        try:
            team_ratings = TeamSeasonRatings.objects.get(team=team, season=season)
            opp_ratings = TeamSeasonRatings.objects.get(
                team=game_stat.opponent, season=season
            )
        except TeamSeasonRatings.DoesNotExist:
            # If ratings not available, skip this game
            continue

        # Determine site from team's perspective
        site = game_stat.site  # game_site: the Game's neutral flag wins

        # Predict expected margin using forecast_game
        from .matchup_engine import forecast_game

        forecast = forecast_game(
            adj_o_a=team_ratings.adj_o,
            adj_d_a=team_ratings.adj_d,
            adj_em_a=team_ratings.adj_em,
            tempo_a=team_ratings.adj_tempo,
            adj_o_b=opp_ratings.adj_o,
            adj_d_b=opp_ratings.adj_d,
            adj_em_b=opp_ratings.adj_em,
            tempo_b=opp_ratings.adj_tempo,
            nat_avg_ortg=nat_avg_ortg,
            hca_points=hca_points,
            sigma=11.08,  # Default sigma
            site=site,
            eff_weights=PipelineConfig.forecast_weights(season.year),
        )

        expected_margin = forecast["margin"]

        # Calculate residual (how much team over/under-performed expectation)
        residual = actual_margin - expected_margin
        residuals.append(residual)

    # Need at least 2 residuals to calculate variance
    if len(residuals) < 2:
        return None

    # Return standard deviation of residuals
    return statistics.stdev(residuals)


class MatchupViewSet(viewsets.ViewSet):
    """
    GET /api/matchup?season=2026&teamA=michigan&teamB=duke&site=neutral

    Returns comprehensive head-to-head matchup analysis using our forecast engine.

    Query Parameters:
        - teamA: Team A slug (required)
        - teamB: Team B slug (required)
        - site: 'neutral', 'home' (A home), or 'away' (B home) - default: neutral
        - season: Season year (default: current season)

    Returns:
        - teamA, teamB: Full team data
        - forecast: Projected score, spread, total, win%, pace
        - four_factor_edges: Matchup-specific four factor analysis
        - Overall FFI edge
    """

    def list(self, request):
        team_a_slug = request.query_params.get("teamA")
        team_b_slug = request.query_params.get("teamB")
        site = request.query_params.get("site", "neutral")  # neutral, home, away

        if not team_a_slug or not team_b_slug:
            return Response(
                {"error": "teamA and teamB required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Validate site parameter
        if site not in ["neutral", "home", "away"]:
            return Response(
                {"error": "site must be neutral, home, or away"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Get season
        season_year = request.query_params.get("season")

        # Cache check — key encodes all inputs that affect the result
        _cache_key = f"matchup:{team_a_slug}:{team_b_slug}:{site}:{season_year or 'current'}"
        _cached = cache.get(_cache_key)
        if _cached is not None:
            return Response(_cached)
        if season_year:
            season = get_object_or_404(Season, year=season_year)
        else:
            season = Season.objects.filter(is_current=True).first()

        if not season:
            return Response(
                {"error": "No current season found"}, status=status.HTTP_404_NOT_FOUND
            )

        # Get teams
        team_a = get_object_or_404(Team, slug=team_a_slug.lower())
        team_b = get_object_or_404(Team, slug=team_b_slug.lower())

        # Get team ratings (using TeamSeasonRatings which has our computed data)
        try:
            ratings_a = TeamSeasonRatings.objects.get(team=team_a, season=season)
            ratings_b = TeamSeasonRatings.objects.get(team=team_b, season=season)
        except TeamSeasonRatings.DoesNotExist:
            return Response(
                {"error": "Team ratings not found for this season"},
                status=status.HTTP_404_NOT_FOUND,
            )

        # TeamSeasonStats holds the shot-profile fallback; the conference is on TeamSeasonMetrics
        stats_a = TeamSeasonStats.objects.filter(team=team_a, season=season).first()
        stats_b = TeamSeasonStats.objects.filter(team=team_b, season=season).first()
        conference_names = dict(
            TeamSeasonMetrics.objects.filter(
                team__in=[team_a, team_b], season=season, conference__isnull=False
            ).values_list("team_id", "conference__name")
        )
        conference_a_name = conference_names.get(team_a.id)
        conference_b_name = conference_names.get(team_b.id)

        # Get national averages
        try:
            nat_avg = NationalAverages.objects.get(season=season)
        except NationalAverages.DoesNotExist:
            return Response(
                {"error": "National averages not computed for this season"},
                status=status.HTTP_404_NOT_FOUND,
            )

        # Use HCA and sigma from national averages, with fallbacks
        hca_points = nat_avg.hca_points if nat_avg.hca_points else 3.20
        sigma = nat_avg.prediction_sigma if nat_avg.prediction_sigma else 11.08

        # ===== FORECAST =====
        forecast = forecast_game(
            adj_o_a=ratings_a.adj_o,
            adj_d_a=ratings_a.adj_d,
            adj_em_a=ratings_a.adj_em,
            tempo_a=ratings_a.adj_tempo,
            adj_o_b=ratings_b.adj_o,
            adj_d_b=ratings_b.adj_d,
            adj_em_b=ratings_b.adj_em,
            tempo_b=ratings_b.adj_tempo,
            nat_avg_ortg=nat_avg.avg_ortg,
            hca_points=hca_points,
            sigma=sigma,
            site=site,
            eff_weights=PipelineConfig.forecast_weights(season.year),
        )

        # ===== FOUR FACTOR EDGES =====
        ff_edges = compute_matchup_four_factors(
            # Team A offense
            efg_a=ratings_a.adj_efg_pct,
            tov_a=ratings_a.adj_tov_pct,
            orb_a=ratings_a.adj_orb_pct,
            ftr_a=ratings_a.adj_ftr,
            # Team A defense
            efg_d_a=ratings_a.adj_opp_efg_pct,
            tov_d_a=ratings_a.adj_opp_tov_pct,
            orb_d_a=ratings_a.adj_opp_orb_pct,
            ftr_d_a=ratings_a.adj_opp_ftr,
            # Team B offense
            efg_b=ratings_b.adj_efg_pct,
            tov_b=ratings_b.adj_tov_pct,
            orb_b=ratings_b.adj_orb_pct,
            ftr_b=ratings_b.adj_ftr,
            # Team B defense
            efg_d_b=ratings_b.adj_opp_efg_pct,
            tov_d_b=ratings_b.adj_opp_tov_pct,
            orb_d_b=ratings_b.adj_opp_orb_pct,
            ftr_d_b=ratings_b.adj_opp_ftr,
            # National averages
            nat_efg=nat_avg.avg_efg,
            nat_tov=nat_avg.avg_tov,
            nat_orb=nat_avg.avg_orb,
            nat_ftr=nat_avg.avg_ftr,
        )

        # ===== OVERALL FFI EDGE =====
        # Use adjusted FFI if available, otherwise raw
        ffi_a = (
            ratings_a.ffi_adj
            if ratings_a.ffi_adj
            else (ratings_a.ffi_raw if ratings_a.ffi_raw else 50.0)
        )
        ffi_b = (
            ratings_b.ffi_adj
            if ratings_b.ffi_adj
            else (ratings_b.ffi_raw if ratings_b.ffi_raw else 50.0)
        )
        ffi_edge = ffi_a - ffi_b

        # ===== POINTS FROM FOUR FACTORS =====
        # Use regression coefficients if available
        pts_breakdown = None
        top_drivers = None

        if all(
            [
                nat_avg.coef_efg is not None,
                nat_avg.coef_tov is not None,
                nat_avg.coef_orb is not None,
                nat_avg.coef_ftr is not None,
                nat_avg.coef_intercept is not None,
            ]
        ):
            pts_breakdown = compute_points_from_four_factors(
                efg_edge=ff_edges["efg_edge"],
                tov_edge=ff_edges["tov_edge"],
                orb_edge=ff_edges["orb_edge"],
                ftr_edge=ff_edges["ftr_edge"],
                coef_efg=nat_avg.coef_efg,
                coef_tov=nat_avg.coef_tov,
                coef_orb=nat_avg.coef_orb,
                coef_ftr=nat_avg.coef_ftr,
                coef_intercept=nat_avg.coef_intercept,
                pace=forecast["pace"],
            )

            top_drivers = identify_top_drivers(
                efg_edge=ff_edges["efg_edge"],
                tov_edge=ff_edges["tov_edge"],
                orb_edge=ff_edges["orb_edge"],
                ftr_edge=ff_edges["ftr_edge"],
                coef_efg=nat_avg.coef_efg,
                coef_tov=nat_avg.coef_tov,
                coef_orb=nat_avg.coef_orb,
                coef_ftr=nat_avg.coef_ftr,
                pace=forecast["pace"],
            )

        # ===== SHOT PROFILE EDGES =====
        shot_profile = None
        if stats_a and stats_b:
            # Use TeamSeasonStats for shot profile data
            shot_profile = compute_shot_profile_edges(
                fg3_rate_a=stats_a.fg3_rate if stats_a.fg3_rate else 35.0,
                fg3_pct_a=stats_a.fg3_pct if stats_a.fg3_pct else 33.0,
                fg2_pct_a=stats_a.fg2_pct if stats_a.fg2_pct else 50.0,
                fg3_rate_b=stats_b.fg3_rate if stats_b.fg3_rate else 35.0,
                fg3_pct_b=stats_b.fg3_pct if stats_b.fg3_pct else 33.0,
                fg2_pct_b=stats_b.fg2_pct if stats_b.fg2_pct else 50.0,
            )

        # ===== RECENT FORM =====
        # Get last 10 games for each team
        recent_games_a = (
            TeamGameStats.objects.filter(
                team=team_a, game__season_year=season.year, game__status="final"
            )
            .select_related("game", "opponent")
            .order_by("-game__game_date")[:10]
        )

        recent_games_b = (
            TeamGameStats.objects.filter(
                team=team_b, game__season_year=season.year, game__status="final"
            )
            .select_related("game", "opponent")
            .order_by("-game__game_date")[:10]
        )

        # Format recent form with opponent scores
        recent_form_a_data = []
        margins_a = []
        for game_stat in recent_games_a:
            # Get opponent's score from same game
            try:
                opp_stat = TeamGameStats.objects.get(
                    game=game_stat.game, team=game_stat.opponent
                )
                opp_pts = opp_stat.pts
            except TeamGameStats.DoesNotExist:
                opp_pts = 0

            margin = game_stat.pts - opp_pts
            margins_a.append(margin)

            recent_form_a_data.append(
                {
                    "date": game_stat.game.game_date.isoformat(),
                    "opponent": game_stat.opponent.name,
                    "result": "W" if margin > 0 else "L",
                    "score": f"{game_stat.pts}-{opp_pts}",
                    "margin": margin,
                }
            )

        recent_form_b_data = []
        margins_b = []
        for game_stat in recent_games_b:
            try:
                opp_stat = TeamGameStats.objects.get(
                    game=game_stat.game, team=game_stat.opponent
                )
                opp_pts = opp_stat.pts
            except TeamGameStats.DoesNotExist:
                opp_pts = 0

            margin = game_stat.pts - opp_pts
            margins_b.append(margin)

            recent_form_b_data.append(
                {
                    "date": game_stat.game.game_date.isoformat(),
                    "opponent": game_stat.opponent.name,
                    "result": "W" if margin > 0 else "L",
                    "score": f"{game_stat.pts}-{opp_pts}",
                    "margin": margin,
                }
            )

        # Calculate variance for volatility
        # Use adjusted variance (residuals from expected margin) instead of raw margin variance
        # This accounts for opponent strength and site, measuring "genuine swinginess"
        import statistics

        # Try to compute adjusted variance (opponent-adjusted residuals)
        variance_a = compute_adjusted_variance(
            team=team_a,
            season=season,
            recent_games=recent_games_a,
            nat_avg_ortg=nat_avg.avg_ortg,
            hca_points=hca_points,
        )

        variance_b = compute_adjusted_variance(
            team=team_b,
            season=season,
            recent_games=recent_games_b,
            nat_avg_ortg=nat_avg.avg_ortg,
            hca_points=hca_points,
        )

        # Fallback to raw margin variance if adjusted variance couldn't be computed
        # (e.g., if opponent ratings not available for some games)
        if variance_a is None:
            variance_a = statistics.stdev(margins_a) if len(margins_a) >= 2 else None
        if variance_b is None:
            variance_b = statistics.stdev(margins_b) if len(margins_b) >= 2 else None

        # Calculate average fg3_rate from recent games (for volatility score)
        # This ensures we use actual team data even if TeamSeasonStats is not populated
        fg3_rates_a = [g.fg3_rate for g in recent_games_a if g.fg3_rate is not None]
        fg3_rates_b = [g.fg3_rate for g in recent_games_b if g.fg3_rate is not None]

        avg_fg3_rate_a = statistics.mean(fg3_rates_a) if fg3_rates_a else None
        avg_fg3_rate_b = statistics.mean(fg3_rates_b) if fg3_rates_b else None

        recent_form_a = {
            "games_analyzed": len(recent_games_a),
            "record": f"{sum(1 for m in margins_a if m > 0)}-{sum(1 for m in margins_a if m <= 0)}",
            "avg_margin": round(statistics.mean(margins_a), 1) if margins_a else 0.0,
            "variance": round(variance_a, 1) if variance_a else 0.0,
            "games": recent_form_a_data[:5],  # Return only last 5 for display
        }

        recent_form_b = {
            "games_analyzed": len(recent_games_b),
            "record": f"{sum(1 for m in margins_b if m > 0)}-{sum(1 for m in margins_b if m <= 0)}",
            "avg_margin": round(statistics.mean(margins_b), 1) if margins_b else 0.0,
            "variance": round(variance_b, 1) if variance_b else 0.0,
            "games": recent_form_b_data[:5],
        }

        # ===== VOLATILITY SCORE =====
        # Compute dynamic ranges from current season distribution (P5 to P95)
        # Query all teams in the season for tempo and fg3_rate
        season_ratings = TeamSeasonRatings.objects.filter(season=season).values_list(
            "adj_tempo", flat=True
        )
        season_stats = TeamSeasonStats.objects.filter(
            season=season, fg3_rate__isnull=False
        ).values_list("fg3_rate", flat=True)

        # Calculate dynamic ranges if we have enough data, otherwise use defaults
        if len(season_ratings) >= 10 and len(season_stats) >= 10:
            vol_ranges = compute_volatility_ranges(
                tempo_values=list(season_ratings),
                fg3_rate_values=list(season_stats),
                variance_values=None,  # Could add recent variance from games if desired
            )
            tempo_range = vol_ranges["tempo_range"]
            fg3_range = vol_ranges["fg3_rate_range"]
            var_range = vol_ranges["variance_range"]
        else:
            # Not enough data, use defaults
            tempo_range = None
            fg3_range = None
            var_range = None

        # Determine fg3_rate for each team with three-tier fallback:
        # 1. Average from recent games (most current)
        # 2. Season stats (if available)
        # 3. Default to 35.0
        if avg_fg3_rate_a is not None:
            fg3_rate_a = avg_fg3_rate_a
        elif stats_a and stats_a.fg3_rate:
            fg3_rate_a = stats_a.fg3_rate
        else:
            fg3_rate_a = 35.0

        if avg_fg3_rate_b is not None:
            fg3_rate_b = avg_fg3_rate_b
        elif stats_b and stats_b.fg3_rate:
            fg3_rate_b = stats_b.fg3_rate
        else:
            fg3_rate_b = 35.0

        volatility = compute_volatility_score(
            tempo_a=ratings_a.adj_tempo,
            tempo_b=ratings_b.adj_tempo,
            fg3_rate_a=fg3_rate_a,
            fg3_rate_b=fg3_rate_b,
            recent_variance_a=variance_a,
            recent_variance_b=variance_b,
            tempo_range=tempo_range,
            fg3_rate_range=fg3_range,
            variance_range=var_range,
        )

        # Build response
        _response_data = {
                "season": season.display_name,
                "site": site,
                "teamA": {
                    "id": team_a.id,
                    "name": team_a.name,
                    "slug": team_a.slug,
                    "logo_url": team_a.logo_url,
                    "conference": conference_a_name,
                    "rank": ratings_a.rank_adj_em,
                    "record": f"{ratings_a.wins}-{ratings_a.losses}",
                    "adj_em": round(ratings_a.adj_em, 1),
                    "adj_o": round(ratings_a.adj_o, 1),
                    "adj_d": round(ratings_a.adj_d, 1),
                    "adj_tempo": round(ratings_a.adj_tempo, 1),
                    "ffi": round(ffi_a, 1),
                },
                "teamB": {
                    "id": team_b.id,
                    "name": team_b.name,
                    "slug": team_b.slug,
                    "logo_url": team_b.logo_url,
                    "conference": conference_b_name,
                    "rank": ratings_b.rank_adj_em,
                    "record": f"{ratings_b.wins}-{ratings_b.losses}",
                    "adj_em": round(ratings_b.adj_em, 1),
                    "adj_o": round(ratings_b.adj_o, 1),
                    "adj_d": round(ratings_b.adj_d, 1),
                    "adj_tempo": round(ratings_b.adj_tempo, 1),
                    "ffi": round(ffi_b, 1),
                },
                "forecast": forecast,
                "four_factor_edges": ff_edges,
                "ffi_edge": round(ffi_edge, 1),
                "points_breakdown": pts_breakdown,
                "top_drivers": top_drivers,
                "shot_profile": shot_profile,
                "volatility": volatility,
                "recent_form_a": recent_form_a,
                "recent_form_b": recent_form_b,
                "metadata": {
                    "hca_points": round(hca_points, 2),
                    "prediction_sigma": round(sigma, 2),
                    "nat_avg_ortg": round(nat_avg.avg_ortg, 1),
                    "coefficients": {
                        "efg": round(nat_avg.coef_efg, 3) if nat_avg.coef_efg else None,
                        "tov": round(nat_avg.coef_tov, 3) if nat_avg.coef_tov else None,
                        "orb": round(nat_avg.coef_orb, 3) if nat_avg.coef_orb else None,
                        "ftr": round(nat_avg.coef_ftr, 3) if nat_avg.coef_ftr else None,
                        "r_squared": (
                            round(nat_avg.coef_r_squared, 3)
                            if nat_avg.coef_r_squared
                            else None
                        ),
                    },
                },
            }
        cache.set(_cache_key, _response_data, 60 * 30)  # 30 min TTL
        return Response(_response_data)


class GameViewSet(viewsets.ReadOnlyModelViewSet):
    """
    GET /api/games?season=2026&team=michigan&date=2025-12-01
    GET /api/games/{id}

    Returns game details with box scores
    """

    queryset = Game.objects.all().select_related("home_team", "away_team")
    serializer_class = GameSerializer

    def get_queryset(self):
        queryset = super().get_queryset()

        # Filter by season
        season_year = self.request.query_params.get("season")
        if season_year:
            queryset = queryset.filter(season_year=season_year)

        # Filter by team (either home or away)
        team_slug = self.request.query_params.get("team")
        if team_slug:
            team = get_object_or_404(Team, slug=team_slug)
            queryset = queryset.filter(Q(home_team=team) | Q(away_team=team))

        # Filter by date
        game_date = self.request.query_params.get("date")
        if game_date:
            queryset = queryset.filter(game_date=game_date)

        # Filter by status
        status_filter = self.request.query_params.get("status")
        if status_filter:
            queryset = queryset.filter(status=status_filter)

        # id breaks ties: without a unique order, pages repeat some games and drop others
        return queryset.order_by("-game_date", "-start_time_utc", "-id")

    def retrieve(self, request, pk=None):
        """
        GET /api/games/{id}

        Returns full game details including team stats
        """
        game = self.get_object()
        serializer = GameDetailSerializer(game)
        return Response(serializer.data)


class PipelineConfigView(generics.RetrieveUpdateAPIView):
    """
    GET  /api/pipeline-config/  — return the singleton config row
    PATCH /api/pipeline-config/ — partial-update one or more fields

    Restricted to Django admin users (is_staff=True).
    """

    permission_classes = [IsAdminUser]
    serializer_class = PipelineConfigSerializer

    def get_object(self):
        return PipelineConfig.get_config()


class LeaguePlayersView(generics.ListAPIView):
    """
    GET /api/players/?season=YYYY&ordering=-pts&min_gp=5

    League-wide NCAA player season stats, ordered by pts (or any allowed field).
    Filter by minimum games played via min_gp (default 5).
    """
    serializer_class = PlayerSeasonStatsSerializer
    pagination_class = None

    _ALLOWED_ORDERINGS = {
        # Traditional
        "pts", "-pts", "reb", "-reb", "ast", "-ast",
        "stl", "-stl", "blk", "-blk", "tov", "-tov",
        "mpg", "-mpg", "gp", "-gp", "pf", "-pf",
        "fg_pct", "-fg_pct", "fg3_pct", "-fg3_pct", "ft_pct", "-ft_pct",
        "fga_pg", "-fga_pg", "fg3a_pg", "-fg3a_pg",
        "ftm_pg", "-ftm_pg", "fta_pg", "-fta_pg",
        "oreb_pg", "-oreb_pg", "dreb_pg", "-dreb_pg",
        "efg_pct", "-efg_pct", "ts_pct", "-ts_pct",
        "ast_to", "-ast_to",
        # On-court ratings
        "on_court_ortg", "-on_court_ortg",
        "on_court_drtg", "-on_court_drtg",
        "on_court_net", "-on_court_net",
        "on_court_net_pg", "-on_court_net_pg",
        "on_court_secs_pg", "-on_court_secs_pg",
        # On-court Four Factors
        "on_court_efg_pct", "-on_court_efg_pct",
        "on_court_tov_pct", "-on_court_tov_pct",
        "on_court_orb_pct", "-on_court_orb_pct",
        "on_court_ftr", "-on_court_ftr",
        "on_court_opp_efg_pct", "-on_court_opp_efg_pct",
        "on_court_opp_tov_pct", "-on_court_opp_tov_pct",
        "on_court_drb_pct", "-on_court_drb_pct",
        "on_court_opp_ftr", "-on_court_opp_ftr",
        "on_court_efg_margin", "-on_court_efg_margin",
        "on_court_tov_edge", "-on_court_tov_edge",
        "on_court_reb_edge", "-on_court_reb_edge",
        "on_court_ftr_margin", "-on_court_ftr_margin",
        "on_court_ffi", "-on_court_ffi",
        "mpir", "-mpir", "o_mpir", "-o_mpir", "d_mpir", "-d_mpir",
        # BPR (Bayesian Performance Rating)
        "bpr", "-bpr", "obpr", "-obpr", "dbpr", "-dbpr",
        "box_bpr", "-box_bpr", "box_obpr", "-box_obpr", "box_dbpr", "-box_dbpr",
        "off_poss", "-off_poss", "def_poss", "-def_poss",
    }

    def get_queryset(self):
        season_param = self.request.query_params.get("season")
        ordering = self.request.query_params.get("ordering", "-pts")
        if ordering not in self._ALLOWED_ORDERINGS:
            ordering = "-pts"

        min_gp = max(1, int(self.request.query_params.get("min_gp", "5")))
        conf_param = self.request.query_params.get("conference")

        if season_param:
            try:
                season = Season.objects.get(year=int(season_param))
            except (Season.DoesNotExist, ValueError):
                return PlayerSeasonStats.objects.none()
        else:
            season = (
                Season.objects.filter(is_current=True).first()
                or Season.objects.order_by("-year").first()
            )
            if season is None:
                return PlayerSeasonStats.objects.none()

        qs = with_market_value(
            PlayerSeasonStats.objects
            # D-I players only: rows on non-D-I teams (their games against D-I opponents) never list
            .filter(d1_q(season, "team"), season=season, gp__gte=min_gp)
            .select_related("player", "team", "season")
            .annotate(
                conference_name=Subquery(
                    TeamSeasonMetrics.objects
                    .filter(team=OuterRef('team'), season=OuterRef('season'))
                    .values('conference__name')[:1]
                )
            )
        )
        if conf_param:
            qs = qs.filter(
                team_id__in=TeamSeasonMetrics.objects
                .filter(season=season, conference__code=conf_param)
                .values("team_id")
            )

        # BPR leaderboard mode filtering (Task 1 — v1.3)
        # strict_bpr    → only players whose BPR came entirely from RAPM on both sides
        # full_two_sided → both sides non-null, no partial-only players
        # all_players   → current behaviour (no filter)  [default]
        # 2020-24 serve the box-score MPR (api/pre_lineup_mpr.py): there the modes and the MPR orderings
        # read the box columns, the values the rows carry, and a player with no box MPR sorts last.
        box_season = is_box_mpr_season(season.year)
        bpr_mode = self.request.query_params.get("bpr_mode", "all_players")
        if box_season:
            if bpr_mode == "strict_bpr":
                qs = qs.filter(box_bpr__isnull=False)
            elif bpr_mode == "full_two_sided":
                qs = qs.filter(box_obpr__isnull=False, box_dbpr__isnull=False)
        elif bpr_mode == "strict_bpr":
            qs = qs.filter(bpr_source="rapm")
        elif bpr_mode == "full_two_sided":
            qs = qs.filter(obpr__isnull=False, dbpr__isnull=False).exclude(
                bpr_source="partial"
            )

        field = ordering.lstrip("-")
        if box_season and field in BOX_MPR_FIELDS:
            stored = F(served_mpr_field(field, season.year))
            return qs.order_by(stored.desc(nulls_last=True) if ordering.startswith("-") else stored.asc(nulls_last=True))
        return qs.order_by(ordering)


class TeamOnOffView(APIView):
    """
    GET /api/team/<slug>/on-off/?season=YYYY

    Per player: offensive, defensive and net rating per 100 possessions with him on and off the floor,
    possessions counted from the plays, the on-off net difference (null unless both sides have 100 or more
    possessions) and the possessions themselves. Seasons before 2024-25 have no lineup data:
    available false and no rows. See api/on_off.py for which games count.
    """

    def get(self, request, slug):
        team = get_object_or_404(Team, slug=slug)
        raw = request.query_params.get("season")
        if raw is None:
            year = get_current_season().year
        else:
            try:
                year = int(raw)
            except ValueError:
                return Response({"detail": "season must be a year"}, status=status.HTTP_400_BAD_REQUEST)
        body = {"season": year, "team_slug": team.slug, "available": has_lineup_data(year),
                "min_possessions": MIN_ON_OFF_POSSESSIONS, "games": 0, "team": None, "rows": []}
        if body["available"]:
            body.update(team_on_off(team.id, year))
        return Response(body)


class TeamRosterView(generics.ListAPIView):
    """
    GET /api/team/<slug>/players/?season=YYYY

    Returns per-season averages for all players on the given team, each with the league percentile of
    MPR / O-MPR / D-MPR (bpr_percentile, obpr_percentile, dbpr_percentile; 0-1, 1 = best) over the pool
    /ncaa/players opens on, null for a player outside it.
    """
    serializer_class = RosterPlayerSeasonStatsSerializer
    pagination_class = None  # Roster is small; return plain array

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["percentiles"] = PercentileLookup()
        return context

    def get_queryset(self):
        slug = self.kwargs.get("slug")
        season_year = self.request.query_params.get("season")

        team = get_object_or_404(Team, slug=slug)

        qs = with_market_value(PlayerSeasonStats.objects.filter(team=team).select_related(
            "player", "team", "season"
        ))
        if season_year:
            qs = qs.filter(season__year=season_year)

        return qs.order_by("-pts")
