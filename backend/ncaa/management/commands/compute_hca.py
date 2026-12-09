"""
Management command to compute Home Court Advantage (HCA) from game logs

Estimates HCA by comparing actual home margins vs neutral expected margins.

The season in progress is blended toward the last three completed seasons
(ncaa/analytics/hca.py). A completed season that already has a value keeps it, unless
--recompute is given: then it is recomputed from its own games (a completed season is never blended).
"""
from django.core.management.base import BaseCommand
from django.db.models import Avg, Count, F, Q
from ncaa.models import TeamGameStats, NationalAverages, Season, TeamSeasonRatings
import statistics
from ncaa.analytics.hca import PRIOR_GAMES, blend_hca, prior_hca
from ncaa.seasons import resolve_season_year, season_completed
from ncaa.utils.d1 import d1_q
from ncaa.utils.played_games import played_games_q


class Command(BaseCommand):
    help = 'Compute Home Court Advantage from game logs and store in NationalAverages'

    def add_arguments(self, parser):
        parser.add_argument(
            '--season', type=int, default=None,
            help='Season year (default: the season in play)',
        )
        parser.add_argument(
            '--recompute', action='store_true', default=False,
            help='Recompute a completed season from its games and replace its stored value '
                 '(for a data repair; the nightly never passes it)',
        )

    def handle(self, *args, **options):
        from ncaa.models import PipelineConfig
        cfg = PipelineConfig.get_config()

        season_year = resolve_season_year(options['season'])

        self.stdout.write(f'\n{"="*80}')
        self.stdout.write(f'COMPUTING HOME COURT ADVANTAGE (HCA)')
        self.stdout.write(f'{"="*80}\n')
        
        # Get season
        try:
            season = Season.objects.get(year=season_year)
        except Season.DoesNotExist:
            self.stdout.write(self.style.ERROR(f'Season {season_year} not found!'))
            return
        
        self.stdout.write(f'Season: {season.display_name}')
        
        # Get national averages (must already exist from compute_national_averages)
        try:
            nat_avg = NationalAverages.objects.get(season=season)
        except NationalAverages.DoesNotExist:
            self.stdout.write(self.style.ERROR('National averages not computed yet! Run compute_national_averages first.'))
            return
        completed = season_completed(season_year)
        if completed and nat_avg.hca_points is not None and not options.get('recompute'):
            self.stdout.write(
                f'Season {season_year} is complete: stored HCA {nat_avg.hca_points:.2f} kept, nothing changed.'
            )
            return
        if nat_avg.avg_ortg is None:
            self.stdout.write(self.style.ERROR('National averages have null values! Run compute_national_averages first.'))
            return
        
        # Get all home games with valid team stats
        # True home games only: a neutral-flagged game stays out even when its rows say H (game_site)
        home_games = TeamGameStats.objects.filter(
            played_games_q("game__"),   # canceled games' empty rows have a zero margin
            game__season_year=season_year,
            home_away='H',
            game__neutral_site=False,
        ).select_related('team', 'opponent', 'game').prefetch_related('team__season_stats', 'opponent__season_stats')
        
        total_games = home_games.count()
        self.stdout.write(f'Total home games: {total_games}')
        
        if total_games == 0:
            self.stdout.write(self.style.ERROR('No home games found!'))
            return
        
        # Calculate HCA using multiple methods
        self.stdout.write(f'\n{"-"*80}')
        self.stdout.write('Method 1: Simple home margin average')
        self.stdout.write(f'{"-"*80}')
        
        home_margins = []
        for game_stat in home_games:
            # Get opponent stats from same game
            opp_stat = game_stat.game.team_stats.exclude(team=game_stat.team).first()
            if opp_stat:
                margin = game_stat.pts - opp_stat.pts
                home_margins.append(margin)
        
        if home_margins:
            simple_hca = statistics.mean(home_margins)
            self.stdout.write(f'  Average home margin: {simple_hca:.2f} points')
            self.stdout.write(f'  Median home margin: {statistics.median(home_margins):.2f} points')
            self.stdout.write(f'  Std dev: {statistics.stdev(home_margins) if len(home_margins) > 1 else 0:.2f} points')
        
        # Method 2: Adjusted for team strength (better estimate)
        self.stdout.write(f'\n{"-"*80}')
        self.stdout.write('Method 2: Strength-adjusted HCA')
        self.stdout.write(f'{"-"*80}')
        
        # Create team stats cache for faster lookup
        team_stats_cache = {}
        for ts in TeamSeasonRatings.objects.filter(d1_q(season, "team"), season=season, games_played__gt=0).select_related('team'):
            team_stats_cache[ts.team.id] = ts
        
        self.stdout.write(f'  Team stats available: {len(team_stats_cache)} teams')
        
        adjusted_hca_values = []
        games_with_stats = 0
        
        for game_stat in home_games:
            # Get team season stats from cache
            home_team_stats = team_stats_cache.get(game_stat.team.id)
            away_team_stats = team_stats_cache.get(game_stat.opponent.id)
            
            if not home_team_stats or not away_team_stats:
                continue
            
            # Get opponent stats from same game
            opp_stat = game_stat.game.team_stats.exclude(team=game_stat.team).first()
            if not opp_stat:
                continue
            
            games_with_stats += 1
            
            # Actual margin
            actual_margin = game_stat.pts - opp_stat.pts
            
            # Expected margin on neutral court: convert adj_em (pts/100 poss) to per-game points
            avg_tempo = (home_team_stats.adj_tempo + away_team_stats.adj_tempo) / 2
            neutral_expected = (home_team_stats.adj_em - away_team_stats.adj_em) * avg_tempo / 100
            
            # HCA contribution = actual - neutral_expected
            hca_contribution = actual_margin - neutral_expected
            adjusted_hca_values.append(hca_contribution)
        
        if adjusted_hca_values:
            adjusted_hca = statistics.mean(adjusted_hca_values)
            median_hca = statistics.median(adjusted_hca_values)
            std_hca = statistics.stdev(adjusted_hca_values) if len(adjusted_hca_values) > 1 else 0
            
            self.stdout.write(f'  Games with team stats: {games_with_stats}')
            self.stdout.write(f'  Strength-adjusted HCA: {adjusted_hca:.2f} points')
            self.stdout.write(f'  Median HCA: {median_hca:.2f} points')
            self.stdout.write(f'  Std dev: {std_hca:.2f} points')
            
            # Use the adjusted HCA as our final estimate
            final_hca = adjusted_hca
        else:
            self.stdout.write(self.style.WARNING('  Not enough data for strength-adjusted HCA'))
            final_hca = simple_hca if home_margins else cfg.fallback_hca
        
        if not completed:
            prior = prior_hca(season_year)
            if prior is None:
                self.stdout.write(self.style.WARNING('  No earlier season has an HCA: not blended'))
            else:
                this_season, n_games = final_hca, len(adjusted_hca_values)
                final_hca = blend_hca(this_season, n_games, prior)
                self.stdout.write(
                    f'\n  Blend: this season {this_season:.2f} ({n_games} home games) with prior '
                    f'{prior:.2f} ({PRIOR_GAMES} games) -> {final_hca:.2f}'
                )

        # Store in database
        nat_avg.hca_points = final_hca
        nat_avg.save()
        
        self.stdout.write(f'\n{"-"*80}')
        self.stdout.write(self.style.SUCCESS(f'✓ HCA stored: {final_hca:.2f} points'))
        self.stdout.write(f'{"-"*80}\n')
        
        # Summary statistics
        self.stdout.write(f'\n{"="*80}')
        self.stdout.write('SUMMARY')
        self.stdout.write(f'{"="*80}')
        self.stdout.write(f'  Home Court Advantage: {final_hca:.2f} points')
        self.stdout.write(f'  (applies {final_hca/2:.2f} to home team, -{final_hca/2:.2f} to away team)')
        self.stdout.write(f'  Based on {len(adjusted_hca_values)} home games with team ratings')
        self.stdout.write(f'{"="*80}\n')
