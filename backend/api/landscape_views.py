"""
Efficiency Landscape API View

Provides data for the Efficiency Landscape visualization showing team positioning
by our computed Adjusted Offensive (Adj O), Adjusted Defensive (Adj D), and 
Adjusted Efficiency Margin (Adj EM) ratings.
Tier lines sit a fixed distance below the average Adj EM of the top 3 teams; see
api/landscape_lines.py for the calibration.
"""

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from django.shortcuts import get_object_or_404

from ncaa.models import Season, TeamSeasonRatings
from ncaa.utils.d1 import d1_q
from .viz_snapshot import through_date, use_pre_tournament_rows
from .landscape_lines import (
    FINAL_FOUR_DELTA,
    HIT_OR_MISS_DELTA,
    TITLE_FAVORITES_DELTA,
    landscape_lines,
)


class EfficiencyLandscapeView(APIView):
    """
    GET /api/viz/landscape?season=2026&conference=ALL&top=365
    
    Returns efficiency landscape visualization data.
    
    Query Parameters:
    - season: year (default: current season)
    - conference: conference code or "ALL" (default: "ALL")
    - top: number of top teams to include by net rating (default: 365)
    
    Response:
    {
        "season": 2026,
        "season_display": "2025-26",
        "conference": "ALL",
        "top": 365,
        "max_net": 25.5,
        "is_pre_tournament": true,
        "reference_net": 24.13,
        "lines": {
            "title": 19.6,
            "final4": 15.8,
            "hit_miss": 8.9
        },
        "defaults": {
            "title_delta": 4.6,
            "final4_delta": 8.4,
            "hit_miss_delta": 15.3
        },
        "teams": [
            {
                "team_name": "Duke",
                "team_slug": "duke",
                "conference": "ACC",
                "conference_name": "Atlantic Coast Conference",
                "o_rate": 122.5,
                "d_rate": 97.2,
                "net": 25.3,
                "logo_url": "...",
                "rank": 1,
                "record": "25-2"
            },
            ...
        ]
    }
    """
    
    def get(self, request):
        # Parse query parameters
        season_year = request.query_params.get('season')
        conference_filter = request.query_params.get('conference', 'ALL')
        top_n = int(request.query_params.get('top', 365))
        
        # Get season
        if season_year:
            season = get_object_or_404(Season, year=season_year)
        else:
            season = Season.objects.filter(is_current=True).first()
            if not season:
                return Response(
                    {'error': 'No current season found'},
                    status=status.HTTP_404_NOT_FOUND
                )
        
        # Selection Sunday snapshot if the season has one, else live full-season rows
        is_pre = use_pre_tournament_rows(season)

        # Build base queryset - use our computed ratings from TeamSeasonRatings
        # CRITICAL: Only include D1 teams
        queryset = TeamSeasonRatings.all_objects.filter(
            d1_q(season, "team"),  # Only teams that were D1 that season
            season=season,
            games_played__gt=0,  # Exclude stubs (teams not D1 in this season)
            is_pre_tournament=is_pre,
        ).select_related('team')
        
        # Order by Adj EM descending
        queryset = queryset.order_by('-adj_em')
        
        # Get all teams for conference filtering
        all_ratings = list(queryset)
        
        if not all_ratings:
            return Response(
                {'error': 'No teams found with computed ratings for this season'},
                status=status.HTTP_404_NOT_FOUND
            )
        
        # Use RankingsSerializer for conference lookup (same as trapezoid)
        from .serializers import RankingsSerializer
        serializer = RankingsSerializer()
        
        # Build team data with conference info
        all_teams_data = []
        for rating in all_ratings:
            conference_code = serializer.get_conference(rating)
            # Get conference name from code
            from ncaa.models import Conference as ConfModel
            try:
                conf_obj = ConfModel.objects.get(code=conference_code)
                conference_name = conf_obj.name
            except ConfModel.DoesNotExist:
                conference_name = conference_code
            
            all_teams_data.append({
                'rating': rating,
                'conference_code': conference_code,
                'conference_name': conference_name,
            })
        
        # NATIONAL BASELINE: max_net and the tier lines come from ALL D1 teams (before the
        # conference / tournament / top-N filters), so the lines stay put when filters change
        max_net = max(t['rating'].adj_em for t in all_teams_data)
        tiers = landscape_lines(t['rating'].adj_em for t in all_teams_data)
        
        # The season has a bracket once seeds load (day after Selection Sunday);
        # the frontend shows its tournament filters only then.
        has_tournament = any(t['rating'].tournament_seed is not None for t in all_teams_data)

        # Filter by conference / tournament AFTER computing national baseline
        _TOURNAMENT_REGIONS = {'SOUTH', 'EAST', 'WEST', 'MIDWEST'}
        if not conference_filter or conference_filter.upper() == 'ALL':
            teams_data = all_teams_data
        elif conference_filter == 'NCAA_TOURNAMENT':
            teams_data = [t for t in all_teams_data if t['rating'].tournament_seed is not None]
        elif conference_filter.upper() in _TOURNAMENT_REGIONS:
            teams_data = [
                t for t in all_teams_data
                if t['rating'].tournament_region and
                t['rating'].tournament_region.upper() == conference_filter.upper()
            ]
        else:
            teams_data = [t for t in all_teams_data if t['conference_code'] == conference_filter]
        
        # Take top N teams
        teams_data = teams_data[:top_n]
        
        # If no teams match the conference/tournament filter, just return empty list
        # rather than 404 to avoid crashing the frontend
        if not teams_data:
            teams_data = []
            
        teams_list = []
        for team_data in teams_data:
            rating = team_data['rating']
            teams_list.append({
                'team_name': rating.team.name,
                'team_slug': rating.team.slug,
                'conference': team_data['conference_code'],
                'conference_name': team_data['conference_name'],
                'o_rate': round(rating.adj_o, 1),
                'd_rate': round(rating.adj_d, 1),
                'net': round(rating.adj_em, 1),
                'logo_url': rating.team.logo_url,
                'rank': rating.rank_adj_em,
                'record': f"{rating.wins}-{rating.losses}",
                'tournament_finish': rating.tournament_finish,
            })
        
        response_data = {
            'season': season.year,
            'season_display': season.display_name,
            'conference': conference_filter,
            'top': top_n,
            'max_net': round(max_net, 1),
            'has_tournament': has_tournament,
            # False before Selection Sunday: full-season rows, which the lines weren't calibrated on
            'is_pre_tournament': is_pre,
            'through_date': through_date(season, is_pre),
            'reference_net': round(tiers['reference'], 2),
            'lines': tiers['lines'],
            'defaults': {
                'title_delta': TITLE_FAVORITES_DELTA,
                'final4_delta': FINAL_FOUR_DELTA,
                'hit_miss_delta': HIT_OR_MISS_DELTA,
            },
            'teams': teams_list,
        }
        
        return Response(response_data, status=status.HTTP_200_OK)
