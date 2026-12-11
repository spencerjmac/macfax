"""
DRF Serializers for CBB Analytics API
"""

from django.db import models
from rest_framework import serializers
from ncaa.analytics.market_value.to_date import is_valued_row, wins_added_to_date
from ncaa.models import (
    Season,
    Conference,
    Team,
    TeamSeasonStats,
    Game,
    TeamGameStats,
    ScoringEvent,
    TeamSeasonMetrics,
    TeamSeasonRatings,
    DataProcessingJob,
    PipelineConfig,
    PlayerSeasonStats,
    PlaceholderArchetype,
)
from api.pre_lineup_mpr import serve_pre_lineup_mpr
from ncaa.conf_utils import get_team_conference
from ncaa.utils.d1 import d1_team_ids


class SeasonSerializer(serializers.ModelSerializer):
    class Meta:
        model = Season
        fields = ["id", "year", "display_name", "is_current"]


class ConferenceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Conference
        fields = ["id", "code", "name"]


class TeamSerializer(serializers.ModelSerializer):
    class Meta:
        model = Team
        fields = ["id", "slug", "name", "aliases", "logo_url"]


class TeamSeasonStatsSerializer(serializers.ModelSerializer):
    """Full stats for a team in a season"""

    team_name = serializers.CharField(source="team.name", read_only=True)
    team_slug = serializers.CharField(source="team.slug", read_only=True)
    team_logo = serializers.CharField(source="team.logo_url", read_only=True)
    conference_code = serializers.CharField(source="conference.code", read_only=True)
    conference_name = serializers.CharField(source="conference.name", read_only=True)
    season_year = serializers.IntegerField(source="season.year", read_only=True)
    record = serializers.CharField(read_only=True)

    class Meta:
        model = TeamSeasonStats
        fields = [
            # Identifiers
            "id",
            "team_name",
            "team_slug",
            "team_logo",
            "conference_code",
            "conference_name",
            "season_year",
            # Record
            "games",
            "wins",
            "losses",
            "record",
            # Rankings
            "rank",
            "rank_adj_em",
            "rank_adj_o",
            "rank_adj_d",
            "rank_aor",
            "rank_adr",
            "rank_aem",
            "rank_four_factor_index_100",
            "t_rank",
            "ap_poll_week6",
            # Core Metrics
            "adj_em",
            "adj_o",
            "adj_d",
            "adj_tempo",
            # Game-Level Adjusted Ratings (NEW)
            "aor",
            "adr",
            "aem",
            "aor_100",
            "adr_100",
            "net_100",
            # Four Factors - Offense
            "efg_pct",
            "tov_pct",
            "orb_pct",
            "ftr",
            # Four Factors - Defense
            "efg_pct_d",
            "tov_pct_d",
            "drb_pct",
            "ftr_d",
            # Margins
            "efg_margin",
            "tov_edge",
            "reb_edge",
            "ftr_margin",
            # Four Factor Index (Z-scores and composite metric)
            "efg_margin_z",
            "tov_edge_z",
            "reb_edge_z",
            "ftr_margin_z",
            "four_factor_index_wz",
            "four_factor_index_100",
            # Shooting Splits
            "fg2_pct",
            "fg2_pct_d",
            "fg3_pct",
            "fg3_pct_d",
            "fg3_rate",
            "fg3_rate_d",
            "ft_pct",
            # Resume
            "wab",
            "sor",
            "barthag",
            "luck",
            "sos_adj_em",
            "ncsos_adj_em",
            # Provenance
            "has_kenpom",
            "has_torvik",
            "has_cbb_analytics",
            "last_updated",
        ]


class RankingsSerializer(serializers.Serializer):
    """
    Simplified serializer for rankings table
    Combines data from TeamSeasonRatings and TeamSeasonMetrics
    """

    rank = serializers.IntegerField(source="d1_rank")
    team_name = serializers.CharField(source="team.name")
    team_slug = serializers.CharField(source="team.slug")
    team_logo = serializers.CharField(source="team.logo_url")
    season_display = serializers.CharField(source="season.display_name")
    conference = serializers.SerializerMethodField()
    record = serializers.SerializerMethodField()
    conference_record = serializers.SerializerMethodField()
    computed_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField(source="computed_at")

    # Adjusted ratings from TeamSeasonRatings
    adj_em = serializers.FloatField()
    adj_o = serializers.FloatField()
    adj_d = serializers.FloatField()
    adj_tempo = serializers.FloatField()

    # Four Factor Index - Adjusted
    four_factor_index_100 = serializers.FloatField(source="ffi_adj")
    rank_four_factor_index_100 = serializers.SerializerMethodField()

    # Four Factor Index - Raw
    raw_four_factor_index_100 = serializers.FloatField(source="ffi_raw")

    # Raw Four Factors (from TeamSeasonMetrics)
    raw_efg_pct = serializers.SerializerMethodField()
    raw_tov_pct = serializers.SerializerMethodField()
    raw_orb_pct = serializers.SerializerMethodField()
    raw_ftr = serializers.SerializerMethodField()
    raw_efg_pct_d = serializers.SerializerMethodField()
    raw_tov_pct_d = serializers.SerializerMethodField()
    raw_orb_pct_d = serializers.SerializerMethodField()  # Opponent ORB%
    raw_ftr_d = serializers.SerializerMethodField()
    raw_efg_margin = serializers.SerializerMethodField()
    raw_tov_edge = serializers.SerializerMethodField()
    raw_reb_edge = serializers.SerializerMethodField()
    raw_ftr_margin = serializers.SerializerMethodField()

    # Adjusted Four Factors (from TeamSeasonRatings)
    efg_pct = serializers.FloatField(source="adj_efg_pct")
    tov_pct = serializers.FloatField(source="adj_tov_pct")
    orb_pct = serializers.FloatField(source="adj_orb_pct")
    ftr = serializers.FloatField(source="adj_ftr")
    efg_pct_d = serializers.FloatField(source="adj_opp_efg_pct")
    tov_pct_d = serializers.FloatField(source="adj_opp_tov_pct")
    orb_pct_d = serializers.FloatField(source="adj_opp_orb_pct")  # Opponent ORB%
    ftr_d = serializers.FloatField(source="adj_opp_ftr")

    # Adjusted Four Factor Margins
    efg_margin = serializers.FloatField(source="adj_efg_margin")
    tov_edge = serializers.FloatField(source="adj_tov_edge")
    reb_edge = serializers.FloatField(source="adj_reb_edge")
    ftr_margin = serializers.FloatField(source="adj_ftr_margin")

    # Shooting Splits (from TeamSeasonMetrics)
    fg2_pct = serializers.SerializerMethodField()
    fg3_pct = serializers.SerializerMethodField()
    ft_pct = serializers.SerializerMethodField()
    fg3_rate = serializers.SerializerMethodField()
    # Opponents' shooting, from their box rows over the same games (TeamSeasonMetrics.total_opp_*)
    fg2_pct_d = serializers.SerializerMethodField()
    fg3_pct_d = serializers.SerializerMethodField()
    fg3_rate_d = serializers.SerializerMethodField()
    ft_pct_d = serializers.SerializerMethodField()

    # Kill shots for minus against, per covered game (TeamSeasonMetrics); null where there is no coverage
    kill_shot_margin_pg = serializers.SerializerMethodField()

    # D1 games: the games TeamSeasonMetrics (and so every per-game stat) covers
    d1_games_played = serializers.IntegerField(allow_null=True, required=False)

    # Traditional per-game stats. Box stats divide by box_games (games with a box score;
    # some seasons have final scores but no box), fouls drawn by opp_box_games, and
    # PTS / OPP PTS come from final scores over all games.
    ppg = serializers.SerializerMethodField()
    papg = serializers.SerializerMethodField()
    fg_pct = serializers.SerializerMethodField()
    rpg = serializers.SerializerMethodField()
    orpg = serializers.SerializerMethodField()
    drpg = serializers.SerializerMethodField()
    apg = serializers.SerializerMethodField()
    spg = serializers.SerializerMethodField()
    bpg = serializers.SerializerMethodField()
    topg = serializers.SerializerMethodField()
    pfpg = serializers.SerializerMethodField()
    pfdpg = serializers.SerializerMethodField()

    # Resume Metrics
    wab = serializers.FloatField()
    sor_rank = serializers.IntegerField()
    net_rank = serializers.IntegerField()
    sos_rank = serializers.IntegerField()
    sos_win_pct = serializers.FloatField()
    nc_sos_rank = serializers.IntegerField(allow_null=True, required=False)
    # Luck: (wins - expected wins) / D1 games; luck_wins = wins above expected (compute_sos)
    luck = serializers.FloatField(allow_null=True, required=False)
    luck_wins = serializers.SerializerMethodField()
    # Mean ratings of D1 opponents (compute_sos)
    opp_adj_em = serializers.FloatField(allow_null=True, required=False)
    opp_adj_o = serializers.FloatField(allow_null=True, required=False)
    opp_adj_d = serializers.FloatField(allow_null=True, required=False)
    ap_poll_week6 = serializers.IntegerField(allow_null=True, required=False)

    # NCAA Tournament
    tournament_seed = serializers.IntegerField(allow_null=True, required=False)
    tournament_region = serializers.CharField(allow_null=True, required=False)
    tournament_finish = serializers.CharField(allow_null=True, required=False)

    # Legacy fields for compatibility
    aor_100 = serializers.FloatField(source="adj_o")
    adr_100 = serializers.FloatField(source="adj_d")
    net_100 = serializers.FloatField(source="adj_em")

    def get_conference(self, obj):
        """Get conference - try multiple sources"""
        # Try TeamSeasonMetrics first (might have been set from past scrapers)
        # Use cached metrics if available (set in view with prefetch_related)
        try:
            if hasattr(obj, '_metrics_cache'):
                metrics = obj._metrics_cache
            else:
                metrics = TeamSeasonMetrics.objects.filter(
                    team=obj.team, season=obj.season
                ).first()
            if metrics and hasattr(metrics, "conference") and metrics.conference:
                return metrics.conference.code
        except:
            pass

        # Fallback when the season has no stored conference: the shared lookup,
        # season-aware (ncaa/conferences.py data files; frozen CONF_MAP before them).
        season = getattr(obj, "season", None)
        code = get_team_conference(obj.team.slug, getattr(season, "year", None))
        return code if code != "Unknown" else "Ind"

    def get_conference_record(self, obj):
        """Conference W-L from the map the view builds once per request; null for a season without it."""
        records = self.context.get("conference_records")
        return None if records is None else records.get(obj.team.slug)

    def get_record(self, obj):
        """Get W-L record from stored wins/losses fields"""
        try:
            # Use stored wins/losses from TeamSeasonRatings (includes all games: D1 + non-D1)
            return f"{obj.wins}-{obj.losses}"
        except Exception as e:
            # Fallback to games played
            return f"{obj.games_played}-0"

    def get_rank_four_factor_index_100(self, obj):
        """Compute FFI rank on the fly"""
        # Use cached rank if available (can be set in view)
        if hasattr(obj, '_ffi_rank_cache'):
            return obj._ffi_rank_cache
        
        try:
            better_count = TeamSeasonRatings.objects.filter(
                season=obj.season, ffi_adj__gt=obj.ffi_adj
            ).count()
            return better_count + 1
        except:
            return None

    def _get_metrics(self, obj):
        """Helper to get TeamSeasonMetrics for this rating (with caching)"""
        from ncaa.models import TeamSeasonMetrics
        
        # Cache metrics on the object to avoid multiple queries
        if not hasattr(obj, '_cached_metrics'):
            # Check if we have prefetched metrics
            if hasattr(obj.team, '_metrics_for_season') and obj.team._metrics_for_season:
                obj._cached_metrics = obj.team._metrics_for_season[0] if obj.team._metrics_for_season else None
            else:
                try:
                    obj._cached_metrics = TeamSeasonMetrics.objects.get(team=obj.team, season=obj.season)
                except TeamSeasonMetrics.DoesNotExist:
                    obj._cached_metrics = None
        
        return obj._cached_metrics

    def get_raw_efg_pct(self, obj):
        metrics = self._get_metrics(obj)
        return metrics.efg_pct if metrics else 0.0

    def get_raw_tov_pct(self, obj):
        metrics = self._get_metrics(obj)
        return metrics.tov_pct if metrics else 0.0

    def get_raw_orb_pct(self, obj):
        metrics = self._get_metrics(obj)
        return metrics.orb_pct if metrics else 0.0

    def get_raw_ftr(self, obj):
        metrics = self._get_metrics(obj)
        return metrics.ftr if metrics else 0.0

    def get_raw_efg_pct_d(self, obj):
        metrics = self._get_metrics(obj)
        return metrics.opp_efg_pct if metrics else 0.0

    def get_raw_tov_pct_d(self, obj):
        metrics = self._get_metrics(obj)
        return metrics.opp_tov_pct if metrics else 0.0

    def get_raw_orb_pct_d(self, obj):
        metrics = self._get_metrics(obj)
        return metrics.opp_orb_pct if metrics else 0.0

    def get_raw_ftr_d(self, obj):
        metrics = self._get_metrics(obj)
        return metrics.opp_ftr if metrics else 0.0

    def get_raw_efg_margin(self, obj):
        metrics = self._get_metrics(obj)
        return metrics.efg_margin if metrics else 0.0

    def get_raw_tov_edge(self, obj):
        metrics = self._get_metrics(obj)
        return metrics.tov_edge if metrics else 0.0

    def get_raw_reb_edge(self, obj):
        metrics = self._get_metrics(obj)
        return metrics.reb_edge if metrics else 0.0

    def get_raw_ftr_margin(self, obj):
        metrics = self._get_metrics(obj)
        return metrics.ftr_margin if metrics else 0.0

    # SHOOTING SPLITS - Calculated directly to avoid property caching issues
    def get_fg2_pct(self, obj):
        metrics = self._get_metrics(obj)
        if not metrics:
            return None
        fg2a = (metrics.total_fga or 0) - (metrics.total_fg3a or 0)
        fg2m = (metrics.total_fgm or 0) - (metrics.total_fg3m or 0)
        return round(fg2m / fg2a * 100, 1) if fg2a > 0 else None

    def get_fg3_pct(self, obj):
        metrics = self._get_metrics(obj)
        if not metrics:
            return None
        return (
            round((metrics.total_fg3m or 0) / (metrics.total_fg3a or 0) * 100, 1)
            if (metrics.total_fg3a or 0) > 0
            else None
        )

    def get_ft_pct(self, obj):
        metrics = self._get_metrics(obj)
        if not metrics:
            return None
        return (
            round((metrics.total_ftm or 0) / (metrics.total_fta or 0) * 100, 1)
            if (metrics.total_fta or 0) > 0
            else None
        )

    @staticmethod
    def _per_game(total, games):
        return round(total / games, 1) if games else None

    def _box_per_game(self, obj, field):
        metrics = self._get_metrics(obj)
        if not metrics:
            return None
        return self._per_game(getattr(metrics, field) or 0, metrics.box_games)

    def _game_scores(self, obj):
        """(games, points, opponent points) from final scores, or None outside the rankings view."""
        return self.context.get("game_score_totals", {}).get(obj.team_id)

    def get_kill_shot_margin_pg(self, obj):
        metrics = self._get_metrics(obj)
        return metrics.kill_shot_margin_pg if metrics else None

    def get_ppg(self, obj):
        scores = self._game_scores(obj)
        return self._per_game(scores[1], scores[0]) if scores else None

    def get_papg(self, obj):
        scores = self._game_scores(obj)
        return self._per_game(scores[2], scores[0]) if scores else None

    def get_fg_pct(self, obj):
        metrics = self._get_metrics(obj)
        if not metrics or not metrics.total_fga:
            return None
        return round((metrics.total_fgm or 0) / metrics.total_fga * 100, 1)

    def get_rpg(self, obj):
        return self._box_per_game(obj, "total_reb")

    def get_orpg(self, obj):
        return self._box_per_game(obj, "total_oreb")

    def get_drpg(self, obj):
        return self._box_per_game(obj, "total_dreb")

    def get_apg(self, obj):
        return self._box_per_game(obj, "total_ast")

    def get_spg(self, obj):
        return self._box_per_game(obj, "total_stl")

    def get_bpg(self, obj):
        return self._box_per_game(obj, "total_blk")

    def get_topg(self, obj):
        return self._box_per_game(obj, "total_tov")

    def get_pfpg(self, obj):
        return self._box_per_game(obj, "total_pf")

    def get_pfdpg(self, obj):
        metrics = self._get_metrics(obj)
        if not metrics:
            return None
        return self._per_game(metrics.total_opp_pf or 0, metrics.opp_box_games)

    def get_luck_wins(self, obj):
        """luck x D1 games: wins above (or below) the games' expected wins."""
        if obj.luck is None or not obj.d1_games_played:
            return None
        return round(obj.luck * obj.d1_games_played, 2)

    def get_fg3_rate(self, obj):
        metrics = self._get_metrics(obj)
        if not metrics:
            return None
        return (
            round((metrics.total_fg3a or 0) / (metrics.total_fga or 0) * 100, 1)
            if (metrics.total_fga or 0) > 0
            else None
        )

    @staticmethod
    def _pct(made, att):
        """made / att as a percentage to 1 decimal; None when there are no attempts."""
        made, att = made or 0, att or 0
        return round(made / att * 100, 1) if att > 0 else None

    def get_fg2_pct_d(self, obj):
        m = self._get_metrics(obj)
        if not m:
            return None
        return self._pct((m.total_opp_fgm or 0) - (m.total_opp_fg3m or 0), (m.total_opp_fga or 0) - (m.total_opp_fg3a or 0))

    def get_fg3_pct_d(self, obj):
        m = self._get_metrics(obj)
        return self._pct(m.total_opp_fg3m, m.total_opp_fg3a) if m else None

    def get_fg3_rate_d(self, obj):
        m = self._get_metrics(obj)
        return self._pct(m.total_opp_fg3a, m.total_opp_fga) if m else None

    def get_ft_pct_d(self, obj):
        m = self._get_metrics(obj)
        return self._pct(m.total_opp_ftm, m.total_opp_fta) if m else None


class TeamDetailSerializer(serializers.Serializer):
    """
    Combined serializer for team detail page
    Includes team info + stats across all available seasons
    """

    team = TeamSerializer()
    seasons = TeamSeasonStatsSerializer(many=True)
    current_season_stats = TeamSeasonStatsSerializer()


# ==================== GAME LOG PIPELINE SERIALIZERS ====================


class GameSerializer(serializers.ModelSerializer):
    """Game metadata serializer"""

    home_team_name = serializers.CharField(source="home_team.name", read_only=True)
    away_team_name = serializers.CharField(source="away_team.name", read_only=True)
    home_team_slug = serializers.CharField(source="home_team.slug", read_only=True)
    away_team_slug = serializers.CharField(source="away_team.slug", read_only=True)
    winner_name = serializers.SerializerMethodField()

    class Meta:
        model = Game
        fields = [
            "id",
            "source_game_id",
            "season_year",
            "game_date",
            "start_time_utc",
            "home_team_name",
            "away_team_name",
            "home_team_slug",
            "away_team_slug",
            "home_score",
            "away_score",
            "status",
            "neutral_site",
            "venue_name",
            "venue_city",
            "venue_state",
            "period_count",
            "went_to_ot",
            "winner_name",
            "created_at",
            "updated_at",
        ]

    def get_winner_name(self, obj):
        winner = obj.winner
        return winner.name if winner else None


class TeamGameStatsSerializer(serializers.ModelSerializer):
    """Team box score stats for one game"""

    team_name = serializers.CharField(source="team.name", read_only=True)
    team_slug = serializers.CharField(source="team.slug", read_only=True)
    opponent_name = serializers.CharField(source="opponent.name", read_only=True)
    opponent_slug = serializers.CharField(source="opponent.slug", read_only=True)
    game_date = serializers.DateField(source="game.game_date", read_only=True)
    game_status = serializers.CharField(source="game.status", read_only=True)

    # Computed fields
    possessions = serializers.SerializerMethodField()
    fg2m = serializers.SerializerMethodField()
    fg2a = serializers.SerializerMethodField()
    fg_pct = serializers.SerializerMethodField()
    fg3_pct = serializers.SerializerMethodField()
    ft_pct = serializers.SerializerMethodField()

    class Meta:
        model = TeamGameStats
        fields = [
            "id",
            "team_name",
            "team_slug",
            "opponent_name",
            "opponent_slug",
            "game_date",
            "game_status",
            "home_away",
            "pts",
            "fgm",
            "fga",
            "fg3m",
            "fg3a",
            "ftm",
            "fta",
            "fg2m",
            "fg2a",  # Computed
            "fg_pct",
            "fg3_pct",
            "ft_pct",  # Computed percentages
            "oreb",
            "dreb",
            "reb",
            "ast",
            "stl",
            "blk",
            "tov",
            "pf",
            "possessions",  # Computed
        ]

    def get_possessions(self, obj):
        return round(obj.possessions_est, 1)

    def get_fg2m(self, obj):
        return obj.fg2m

    def get_fg2a(self, obj):
        return obj.fg2a

    def get_fg_pct(self, obj):
        return round(100 * obj.fgm / obj.fga, 1) if obj.fga > 0 else 0.0

    def get_fg3_pct(self, obj):
        return round(100 * obj.fg3m / obj.fg3a, 1) if obj.fg3a > 0 else 0.0

    def get_ft_pct(self, obj):
        return round(100 * obj.ftm / obj.fta, 1) if obj.fta > 0 else 0.0


class GameLogSerializer(serializers.ModelSerializer):
    """
    Enhanced game log with comprehensive derived metrics
    """

    team_name = serializers.CharField(source="team.name", read_only=True)
    opponent_name = serializers.CharField(source="opponent.name", read_only=True)
    opponent_slug = serializers.CharField(source="opponent.slug", read_only=True)
    opponent_is_d1 = serializers.SerializerMethodField()
    opponent_rank = serializers.SerializerMethodField()
    opponent_net_rank = serializers.SerializerMethodField()
    quadrant = serializers.SerializerMethodField()
    game_date = serializers.DateField(source="game.game_date", read_only=True)
    went_to_ot = serializers.BooleanField(source="game.went_to_ot", read_only=True)
    game_id = serializers.IntegerField(source="game.id", read_only=True)

    # Possessions
    poss_team = serializers.FloatField(read_only=True)
    poss_opp = serializers.FloatField(read_only=True)
    poss_game = serializers.FloatField(read_only=True)

    # 2-point stats
    fg2m = serializers.IntegerField(read_only=True)
    fg2a = serializers.IntegerField(read_only=True)

    # Shooting percentages
    fg_pct = serializers.FloatField(read_only=True)
    fg2_pct = serializers.FloatField(read_only=True)
    fg3_pct = serializers.FloatField(read_only=True)
    ft_pct = serializers.FloatField(read_only=True)
    fg3_rate = serializers.FloatField(read_only=True)
    ts_pct = serializers.FloatField(read_only=True)

    # Four Factors (Offense)
    efg_pct = serializers.FloatField(read_only=True)
    orb_pct = serializers.FloatField(read_only=True)
    tov_pct = serializers.FloatField(read_only=True)
    ftr = serializers.FloatField(read_only=True)

    # Four Factors (Defense)
    opp_efg_pct = serializers.FloatField(read_only=True)
    opp_orb_pct = serializers.FloatField(read_only=True)
    opp_tov_pct = serializers.FloatField(read_only=True)
    opp_ftr = serializers.FloatField(read_only=True)

    # Margins / Edges
    efg_margin = serializers.FloatField(read_only=True)
    tov_edge = serializers.FloatField(read_only=True)
    reb_edge = serializers.FloatField(read_only=True)
    ftr_margin = serializers.FloatField(read_only=True)

    # Ratings
    ortg = serializers.FloatField(read_only=True)
    drtg = serializers.FloatField(read_only=True)
    net_rating = serializers.FloatField(read_only=True)

    # Assist metrics
    ast_pct = serializers.FloatField(read_only=True)
    ast_to_ratio = serializers.FloatField(read_only=True)
    ast_ratio = serializers.FloatField(read_only=True)

    # Pace
    pace = serializers.FloatField(read_only=True)

    # Defense metrics
    stl_pct = serializers.FloatField(read_only=True)
    blk_pct = serializers.FloatField(read_only=True)
    stl_to_ratio = serializers.FloatField(read_only=True)
    stocks_per_100 = serializers.FloatField(read_only=True)

    # Foul metrics
    pf_per_100 = serializers.FloatField(read_only=True)
    stl_per_pf = serializers.FloatField(read_only=True)
    blk_per_pf = serializers.FloatField(read_only=True)

    # Game result
    result = serializers.SerializerMethodField()
    margin = serializers.SerializerMethodField()

    # Resume metrics
    game_value = serializers.FloatField(read_only=True)
    # game_adj_o - game_adj_d from the ratings solve; null when the solve skipped the game (non-D1 opponent)
    game_score = serializers.FloatField(read_only=True)

    class Meta:
        model = TeamGameStats
        fields = [
            # Game info
            "id",
            "game_id",
            "game_date",
            "team_name",
            "opponent_name",
            "opponent_slug",
            "opponent_is_d1",
            "opponent_rank",
            "opponent_net_rank",
            "quadrant",
            "home_away",
            "went_to_ot",
            "result",
            "margin",
            "game_value",
            "game_score",
            # Scoring
            "pts",
            # Shooting stats (raw)
            "fgm",
            "fga",
            "fg2m",
            "fg2a",
            "fg3m",
            "fg3a",
            "ftm",
            "fta",
            # Shooting percentages
            "fg_pct",
            "fg2_pct",
            "fg3_pct",
            "ft_pct",
            "fg3_rate",
            "ts_pct",
            # Rebounding
            "oreb",
            "dreb",
            "reb",
            # Other box score
            "ast",
            "stl",
            "blk",
            "tov",
            "pf",
            # Possessions
            "poss_team",
            "poss_opp",
            "poss_game",
            # Four Factors - Offense
            "efg_pct",
            "orb_pct",
            "tov_pct",
            "ftr",
            # Four Factors - Defense
            "opp_efg_pct",
            "opp_orb_pct",
            "opp_tov_pct",
            "opp_ftr",
            # Margins / Edges
            "efg_margin",
            "tov_edge",
            "reb_edge",
            "ftr_margin",
            # Ratings
            "ortg",
            "drtg",
            "net_rating",
            # Assist metrics
            "ast_pct",
            "ast_to_ratio",
            "ast_ratio",
            # Pace
            "pace",
            # Defense metrics
            "stl_pct",
            "blk_pct",
            "stl_to_ratio",
            "stocks_per_100",
            # Foul metrics
            "pf_per_100",
            "stl_per_pf",
            "blk_per_pf",
        ]

    def get_result(self, obj):
        won = obj.won   # from the Game's scores, not the opponent's box row
        if won is None:
            return "-"
        return "W" if won else "L"

    def get_margin(self, obj):
        if obj.won is None:
            return 0
        return obj.score_for - obj.score_against

    def get_opponent_is_d1(self, obj):
        """Whether the opponent was D1 in the game's season (TeamSeasonMembership), not "D1 today"."""
        by_season = self.context.setdefault("d1_ids_by_season", {})   # one lookup per season per response
        year = obj.game.season_year
        if year not in by_season:
            by_season[year] = d1_team_ids(year)
        return obj.opponent_id in by_season[year]

    def _opponent_ratings(self, obj):
        """(rank_adj_em, net_rank) for the opponent's live rating row, or None.

        The gamelog view loads these once into context["opponent_ratings"]
        ({team_id: (rank_adj_em, net_rank)}); without it, one query per row.
        """
        ratings = self.context.get("opponent_ratings")
        if ratings is not None:
            return ratings.get(obj.opponent_id)
        from ncaa.models import TeamSeasonRatings

        return (
            TeamSeasonRatings.objects.filter(
                team_id=obj.opponent_id, season__year=obj.game.season_year
            )
            .values_list("rank_adj_em", "net_rank")
            .first()
        )

    def get_opponent_rank(self, obj):
        """Opponent's Macfax rank (rank_adj_em) for the season; quadrants use it."""
        r = self._opponent_ratings(obj)
        return r[0] if r else None

    def get_opponent_net_rank(self, obj):
        """Opponent's NCAA NET rank, or None. No fallback."""
        r = self._opponent_ratings(obj)
        return r[1] if r else None

    def get_quadrant(self, obj):
        """NCAA quadrant for this game from the opponent's Macfax rank."""
        from api.resume_utils import get_quadrant

        opponent_rank = self.get_opponent_rank(obj)
        if opponent_rank is None:
            return None
        return get_quadrant(opponent_rank, obj.site_code)  # neutral from the Game's flag too


class TeamSeasonMetricsSerializer(serializers.ModelSerializer):
    """Season aggregate metrics from game logs"""

    team_name = serializers.CharField(source="team.name", read_only=True)
    team_slug = serializers.CharField(source="team.slug", read_only=True)
    season_year = serializers.IntegerField(source="season.year", read_only=True)

    class Meta:
        model = TeamSeasonMetrics
        fields = [
            "team_name",
            "team_slug",
            "season_year",
            "games",
            "ppg",
            "papg",
            "pace",
            "ortg",
            "drtg",
            "net_rtg",
            "efg_pct",
            "tov_pct",
            "orb_pct",
            "ftr",
            "opp_efg_pct",
            "opp_tov_pct",
            "drb_pct",
            "opp_ftr",
            "efg_margin",
            "tov_edge",
            "reb_edge",
            "ftr_margin",
            "kill_shot_games",
            "kill_shots_for",
            "kill_shots_against",
            "kill_shots_pg",
            "kill_shots_conceded_pg",
            "kill_shot_margin_pg",
            "ast_g",
            "ast_pct",
            "blk_g",
            "blk_pct",
            "dpf_g",
            "last_updated",
        ]


class TeamSeasonRatingsSerializer(serializers.ModelSerializer):
    """Adjusted ratings from regression model"""

    team_name = serializers.CharField(source="team.name", read_only=True)
    team_slug = serializers.CharField(source="team.slug", read_only=True)
    season_year = serializers.IntegerField(source="season.year", read_only=True)

    class Meta:
        model = TeamSeasonRatings
        fields = [
            "team_name",
            "team_slug",
            "season_year",
            # Adjusted efficiency ratings
            "adj_o",
            "adj_d",
            "adj_em",
            "adj_tempo",
            "rank_adj_o",
            "rank_adj_d",
            "rank_adj_em",
            # Adjusted four factors - offense
            "adj_efg_pct",
            "adj_tov_pct",
            "adj_orb_pct",
            "adj_ftr",
            # Adjusted four factors - defense
            "adj_opp_efg_pct",
            "adj_opp_tov_pct",
            "adj_drb_pct",
            "adj_opp_ftr",
            # Adjusted margins
            "adj_efg_margin",
            "adj_tov_edge",
            "adj_reb_edge",
            "adj_ftr_margin",
            # Four Factor Index
            "ffi_raw",
            "ffi_adj",
            # Resume
            "wab",
            "sor_rank",
            "net_rank",
            "sos_rank",
            "sos_win_pct",
            # Metadata
            "games_played",
            "wins",
            "losses",
            "d1_games_played",
            "total_possessions",
            "hca_estimate",
            "computed_at",
        ]


class GameDetailSerializer(serializers.ModelSerializer):
    """Full game details with team stats"""

    home_team_name = serializers.CharField(source="home_team.name", read_only=True)
    away_team_name = serializers.CharField(source="away_team.name", read_only=True)
    home_team_slug = serializers.CharField(source="home_team.slug", read_only=True)
    away_team_slug = serializers.CharField(source="away_team.slug", read_only=True)
    home_stats = serializers.SerializerMethodField()
    away_stats = serializers.SerializerMethodField()

    class Meta:
        model = Game
        fields = [
            "id",
            "source_game_id",
            "season_year",
            "game_date",
            "start_time_utc",
            "home_team_name",
            "away_team_name",
            "home_team_slug",
            "away_team_slug",
            "home_score",
            "away_score",
            "status",
            "neutral_site",
            "venue_name",
            "venue_city",
            "venue_state",
            "period_count",
            "went_to_ot",
            "home_stats",
            "away_stats",
            "updated_at",
        ]

    def get_home_stats(self, obj):
        stats = TeamGameStats.objects.filter(game=obj, team=obj.home_team).first()
        return TeamGameStatsSerializer(stats).data if stats else None

    def get_away_stats(self, obj):
        stats = TeamGameStats.objects.filter(game=obj, team=obj.away_team).first()
        return TeamGameStatsSerializer(stats).data if stats else None


class DataProcessingJobSerializer(serializers.ModelSerializer):
    """Serializer for data processing job tracking"""

    season_display = serializers.CharField(source="season.display_name", read_only=True)

    class Meta:
        model = DataProcessingJob
        fields = [
            "id",
            "job_id",
            "job_type",
            "get_job_type_display",
            "status",
            "get_status_display",
            "progress_percent",
            "season",
            "season_display",
            "parameters",
            "started_at",
            "completed_at",
            "duration_seconds",
            "logs",
            "error_message",
            "created_by",
            "is_running",
            "is_complete",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "job_id",
            "started_at",
            "updated_at",
            "logs",
            "error_message",
            "duration_seconds",
            "is_running",
            "is_complete",
        ]

    def get_job_type_display(self, obj):
        return obj.get_job_type_display()

    def get_status_display(self, obj):
        return obj.get_status_display()


class PipelineConfigSerializer(serializers.ModelSerializer):
    """
    Serializer for the singleton PipelineConfig model.
    All fields are writable; the view restricts access to admin users.
    """

    class Meta:
        model = PipelineConfig
        fields = [
            # Adjusted Ratings
            "adj_ratings_iterations",
            "adj_ratings_convergence",
            "adj_ratings_shrinkage_floor",
            "adj_ratings_shrinkage_ceiling",
            "adj_ratings_shrinkage_decay",
            # Adjusted Four Factors
            "adj_ff_iterations",
            "adj_ff_convergence",
            "adj_ff_shrinkage_floor",
            "adj_ff_shrinkage_ceiling",
            "adj_ff_shrinkage_decay",
            # Four Factor Index
            "ffi_weight_efg",
            "ffi_weight_tov",
            "ffi_weight_reb",
            "ffi_weight_ftr",
            "ffi_scale_midpoint",
            "ffi_scale_multiplier",
            # Strength of Record
            "sor_trials",
            "sor_baseline_rank_min",
            "sor_baseline_rank_max",
            "sor_fallback_rank_min",
            "sor_fallback_rank_max",
            # WAB / Game Value
            "wab_bubble_rank",
            # Strength of Schedule
            "sos_baseline_adjem",
            "sos_logistic_sigma",
            "sos_home_advantage",
            "sos_away_penalty",
            # Shared Fallbacks
            "fallback_hca",
            "fallback_sigma",
            "fallback_avg_ortg",
        ]



class PlayerSeasonStatsSerializer(serializers.ModelSerializer):
    player_name = serializers.CharField(source="player.display_name", read_only=True)
    player_id = serializers.CharField(source="player.espn_athlete_id", read_only=True)
    position = serializers.CharField(source="player.position", read_only=True)
    jersey = serializers.CharField(source="player.jersey", read_only=True)
    headshot_url = serializers.CharField(source="player.headshot_url", read_only=True)
    team_name = serializers.SerializerMethodField()
    team_slug = serializers.SerializerMethodField()
    team_logo = serializers.SerializerMethodField()
    conference_name = serializers.CharField(allow_null=True, read_only=True)
    season_display = serializers.CharField(source="season.display_name", read_only=True)
    # W.Add to date from PlayerMarketValue (needs the with_market_value() annotation)
    wins_added = serializers.SerializerMethodField()

    class Meta:
        model = PlayerSeasonStats
        fields = [
            "player_name", "player_id", "position", "jersey", "headshot_url",
            "team_name", "team_slug", "team_logo", "conference_name", "season_display",
            "gp", "mpg", "pts", "reb", "ast", "stl", "blk", "tov", "pf",
            "fg_pct", "fg3_pct", "ft_pct", "fga_pg", "fg3a_pg",
            "ftm_pg", "fta_pg", "oreb_pg", "dreb_pg",
            "efg_pct", "ts_pct", "ast_to",
            "usg_pct", "fta_rate", "fg3_rate", "ast_usg",
            # Advanced rates (percentage points, from compute_ncaa_player_season_stats)
            "tov_pct", "orb_pct", "drb_pct", "stl_pct", "blk_pct",
            "wins_added",
            # On-court raw ratings (from ESPN PBP lineup reconstruction)
            "on_court_secs_pg", "on_court_pts_pg", "on_court_def_pg",
            "on_court_net_pg",
            "on_court_ortg", "on_court_drtg", "on_court_net",
            # On-court Four Factors (Phase D — populated after sync_ncaa_pbp --force)
            "on_court_efg_pct", "on_court_tov_pct", "on_court_orb_pct", "on_court_ftr",
            "on_court_opp_efg_pct", "on_court_opp_tov_pct", "on_court_drb_pct", "on_court_opp_ftr",
            "on_court_efg_margin", "on_court_tov_edge", "on_court_reb_edge", "on_court_ftr_margin",
            "on_court_ffi",
            "o_mpir", "d_mpir", "mpir",
            # BPR (Bayesian Performance Rating)
            "bpr", "obpr", "dbpr",
            "box_bpr", "box_obpr", "box_dbpr",
            "prior_mean_obpr", "prior_mean_dbpr", "prior_sd_obpr", "prior_sd_dbpr",
            "off_poss", "def_poss",
            "adj_team_off_eff_on", "adj_team_def_eff_on",
            # Phase E — possession-based adjusted on-court ratings
            "on_court_off_poss", "on_court_def_poss",
            "on_court_raw_oe", "on_court_raw_de",
            "on_court_adj_o", "on_court_adj_d", "on_court_adj_em",
            # Four Factor Impact (RAPM-based, player-specific)
            "off_efg_impact", "def_efg_impact",
            "off_tov_impact", "def_tov_impact",
            "off_orb_impact", "def_reb_impact",
            "off_ftr_impact", "def_ftr_impact",
            "efg_impact_margin", "tov_impact_margin",
            "reb_impact_margin", "ftr_impact_margin",
            "four_factor_impact_index",
            "baseline_obpr", "baseline_dbpr",
            "obpr_source", "dbpr_source", "bpr_source",
            "bpr_model_version",
        ]

    def to_representation(self, instance):
        # 2020-24: box-score MPR in place of the RAPM blend; lineup-derived fields null before 2025
        return serve_pre_lineup_mpr(super().to_representation(instance), instance.season.year)

    def get_team_name(self, obj):
        return obj.team.name if obj.team else ""

    def get_wins_added(self, obj):
        share = getattr(obj, "pmv_minutes_share", None)
        if not is_valued_row(share, obj.mpg):
            return None
        value = wins_added_to_date(getattr(obj, "pmv_marginal_wins", None), obj.gp)
        return round(value, 3) if value is not None else None

    def get_team_slug(self, obj):
        return obj.team.slug if obj.team else None

    def get_team_logo(self, obj):
        return (obj.team.logo_url or None) if obj.team else None


class RosterPlayerSeasonStatsSerializer(PlayerSeasonStatsSerializer):
    """
    The team roster rows plus each player's league percentile of MPR, O-MPR and D-MPR (0-1, 1 = best), over
    the pool /ncaa/players opens on (api/player_percentiles.py). Null for a player outside that pool.
    Needs context["percentiles"], a PercentileLookup.
    """

    bpr_percentile = serializers.SerializerMethodField()
    obpr_percentile = serializers.SerializerMethodField()
    dbpr_percentile = serializers.SerializerMethodField()

    class Meta(PlayerSeasonStatsSerializer.Meta):
        fields = PlayerSeasonStatsSerializer.Meta.fields + [
            "bpr_percentile", "obpr_percentile", "dbpr_percentile",
        ]

    def _percentile(self, obj, metric):
        lookup = self.context.get("percentiles")
        if lookup is None:
            return None
        p = lookup.get(obj.season.year, obj.pk).get(metric)
        return None if p is None else round(p, 4)

    def get_bpr_percentile(self, obj):
        return self._percentile(obj, "bpr")

    def get_obpr_percentile(self, obj):
        return self._percentile(obj, "obpr")

    def get_dbpr_percentile(self, obj):
        return self._percentile(obj, "dbpr")


class PlaceholderArchetypeSerializer(serializers.ModelSerializer):
    """
    Read-only serializer for PlaceholderArchetype.
    Returns all fields needed by the scenario editor.
    """

    class Meta:
        model = PlaceholderArchetype
        fields = [
            "key",
            "display_name",
            "conf_group",
            "conference",
            "role_bucket",
            "quality_tier",
            "projected_obpr",
            "projected_dbpr",
            "projected_bpr",
            "minutes_share",
            "mpg",
            "uncertainty",
            "efg_pct",
            "fg3_pct",
            "ts_pct",
            "ast_to",
            "oreb_pg",
            "dreb_pg",
            "tov",
            "sample_n",
            "source_season_year",
        ]
