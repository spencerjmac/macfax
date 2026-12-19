"""
Management command: compute_wab
Computes WAB (Wins Above Bubble) for all teams in a season

WAB Definition:
  WAB_T = Σ_over_games_g ( Result_g - pBubble_g )
  where:
  - Result_g = 1 if team T won game g, else 0
  - pBubble_g = probability that the "Bubble Team" (#45 ranked) would win that same game

Usage:
    python manage.py compute_wab --season 2026
"""

import logging
from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import Q

from ncaa.models import Season, TeamSeasonRatings, TeamSeasonStats, TeamGameStats, NationalAverages
from api.matchup_engine import compute_wab_for_team
from ncaa.seasons import resolve_season_year
from ncaa.utils.d1 import d1_q

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = 'Compute WAB (Wins Above Bubble) for all teams'
    
    def add_arguments(self, parser):
        parser.add_argument(
            '--season', type=int, default=None,
            help='Season year (ending year, e.g., 2026 for 2025-26 season) (default: the season in play)',
        )
        parser.add_argument(
            '--pre_tournament',
            action='store_true',
            help='If set, computes WAB using only games up to Selection Sunday'
        )
    
    def handle(self, *args, **options):
        from ncaa.models import PipelineConfig
        cfg = PipelineConfig.get_config()

        season_year = resolve_season_year(options['season'])

        # Get season
        try:
            season = Season.objects.get(year=season_year)
        except Season.DoesNotExist:
            self.stderr.write(f"❌ Season {season_year} not found")
            return

        is_pre_tournament = options.get('pre_tournament', False)

        self.stdout.write(f"\n{'='*80}")
        mode_str = "(Pre-Tournament)" if is_pre_tournament else "(Full Season)"
        self.stdout.write(f"Computing WAB for {season.display_name} {mode_str}")
        self.stdout.write(f"{'='*80}\n")

        # Get national averages
        try:
            nat_avg = NationalAverages.objects.get(season=season)
            nat_avg_ortg = nat_avg.avg_ortg
            hca_points = nat_avg.hca_points if nat_avg.hca_points else cfg.fallback_hca
            sigma = nat_avg.prediction_sigma if nat_avg.prediction_sigma else cfg.fallback_sigma
        except NationalAverages.DoesNotExist:
            self.stderr.write(f"❌ National averages not found for {season.display_name}")
            self.stderr.write("   Run 'compute_national_averages' first")
            return

        # Get all teams with ratings (sorted by adj_em descending)
        # IMPORTANT: Use ALL D1 teams (membership that season), never filtered by conference
        all_teams = TeamSeasonRatings.all_objects.filter(
            d1_q(season, "team"),
            season=season,
            is_pre_tournament=is_pre_tournament
        ).select_related('team').order_by('-adj_em')

        total_teams = all_teams.count()
        bubble_rank = cfg.wab_bubble_rank

        if total_teams < bubble_rank:
            self.stderr.write(
                f"❌ Need at least {bubble_rank} teams to define Bubble Team, found {total_teams}"
            )
            return

        # Identify Bubble Team (configured rank, 0-indexed)
        bubble_team_rating = all_teams[bubble_rank - 1]
        bubble_team = bubble_team_rating.team

        self.stdout.write(f"📊 Bubble Team (#{bubble_rank}): {bubble_team.name}")
        self.stdout.write(f"   • Adj EM: {bubble_team_rating.adj_em:.2f}")
        self.stdout.write(f"   • Adj O: {bubble_team_rating.adj_o:.2f}")
        self.stdout.write(f"   • Adj D: {bubble_team_rating.adj_d:.2f}\n")
        
        self.stdout.write(f"Computing WAB for {total_teams} teams...\n")
        
        wab_results = []
        teams_updated = 0
        teams_skipped = 0
        
        with transaction.atomic():
            for i, team_rating in enumerate(all_teams, 1):
                team = team_rating.team
                
                # Get team's completed games
                team_games = TeamGameStats.objects.filter(
                    d1_q(season, "opponent"),   # D1-vs-D1 games only (membership that season)
                    team=team,
                    game__season_year=season_year,
                    game__status='final'
                ).filter(
                    # Exclude canceled games stored as 'final' with a 0-0 score (same filter
                    # as compute_adjusted_ratings); otherwise they are scored as losses.
                    ~Q(game__home_score=0, game__away_score=0)
                ).select_related('game', 'opponent')

                if is_pre_tournament and season.selection_sunday_date:
                    team_games = team_games.filter(game__game_date__lte=season.selection_sunday_date)
                
                games_count = team_games.count()
                
                if games_count == 0:
                    teams_skipped += 1
                    continue
                
                # Compute WAB
                try:
                    wab = compute_wab_for_team(
                        team_ratings=team_rating,
                        bubble_ratings=bubble_team_rating,
                        team_games=team_games,
                        nat_avg_ortg=nat_avg_ortg,
                        hca_points=hca_points,
                        sigma=sigma,
                        eff_weights=cfg.eff_weights(season.year),
                    )
                    
                    # Update TeamSeasonRatings with WAB
                    team_rating.wab = wab
                    team_rating.save(update_fields=['wab'])
                    
                    # Also update TeamSeasonStats with WAB (for checklist) if doing full season
                    if not is_pre_tournament:
                        try:
                            team_stats = TeamSeasonStats.objects.get(team=team, season=season)
                            team_stats.wab = wab
                            team_stats.save(update_fields=['wab'])
                        except TeamSeasonStats.DoesNotExist:
                            pass
                    
                    teams_updated += 1
                    
                    wab_results.append({
                        'team': team.name,
                        'wab': wab,
                        'games': games_count
                    })
                    
                except Exception as e:
                    self.stderr.write(f"❌ Error computing WAB for {team.name}: {e}")
                    teams_skipped += 1
                
                # Progress indicator
                if i % 50 == 0:
                    self.stdout.write(f"  Processed {i}/{total_teams} teams...")
        
        self.stdout.write(f"\n{'='*80}")
        self.stdout.write(f"✅ WAB Computation Complete")
        self.stdout.write(f"{'='*80}")
        self.stdout.write(f"  • Teams updated: {teams_updated}")
        self.stdout.write(f"  • Teams skipped: {teams_skipped}")
        
        # Show top 10 and bottom 10 WAB values
        if wab_results:
            wab_results.sort(key=lambda x: x['wab'], reverse=True)
            
            self.stdout.write(f"\n📈 TOP 10 WAB TEAMS:")
            for i, result in enumerate(wab_results[:10], 1):
                self.stdout.write(f"  {i:2d}. {result['team']:<30} WAB: {result['wab']:>6.2f} ({result['games']} games)")
            
            self.stdout.write(f"\n📉 BOTTOM 10 WAB TEAMS:")
            for i, result in enumerate(wab_results[-10:], 1):
                self.stdout.write(f"  {i:2d}. {result['team']:<30} WAB: {result['wab']:>6.2f} ({result['games']} games)")
        
        self.stdout.write(f"\n{'='*80}\n")
