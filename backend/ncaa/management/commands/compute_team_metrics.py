"""
Management command: compute_team_metrics
Computes aggregated season metrics from game logs

Features:
- Per-game derived metrics (possessions, ORtg, DRtg, eFG%, etc.)
- Season aggregates (totals, per-game, per-possession)
- Four Factors and margins
- Kill Shots analysis from scoring sequences

Usage:
    python manage.py compute_team_metrics --season 2026
"""

import logging
from collections import defaultdict
from typing import Dict, List, Tuple

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q, Count, Sum, Avg
from django.db import transaction

from ncaa.models import (
    Season,
    Team,
    Game,
    TeamGameStats,
    ScoringEvent,
    TeamSeasonMetrics,
)
from ncaa.seasons import resolve_season_year
from ncaa.utils.d1 import d1_q
from ncaa.utils.metrics_scope import metrics_game_stats_q

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Compute team season metrics from game logs"

    def add_arguments(self, parser):
        parser.add_argument(
            "--season", type=int, default=None,
            help="Season year (ending year, e.g., 2026) (default: the season in play)",
        )
        parser.add_argument(
            "--teams", nargs="+", help="Specific team slugs to process (default: all)"
        )
        parser.add_argument(
            "--pre-tournament",
            action="store_true",
            help="If set, only compute metrics for games on or before Selection Sunday.",
        )
        parser.add_argument(
            "--kill-shots-only",
            action="store_true",
            help="Rewrite only the kill-shot columns of the season's existing rows (season and, if present, "
                 "pre-tournament; with --pre-tournament only the latter). For the nightly, after the "
                 "play-by-play sync adds scoring events.",
        )

    def handle(self, *args, **options):
        season_year = resolve_season_year(options["season"])
        team_slugs = options.get("teams")
        is_pre_tournament = options["pre_tournament"]

        # Get season
        try:
            season = Season.objects.get(year=season_year)
        except Season.DoesNotExist:
            raise CommandError(f"Season {season_year} not found")

        # Get teams to process (D1 that season: TeamSeasonMembership)
        teams_qs = Team.objects.filter(d1_q(season, ""))
        if team_slugs:
            teams_qs = teams_qs.filter(slug__in=team_slugs)

        teams = list(teams_qs)

        if not teams:
            raise CommandError("No teams found to process")

        if options["kill_shots_only"]:
            self._refresh_kill_shots(season, teams, only_pre_tournament=is_pre_tournament)
            return

        self.stdout.write(
            self.style.SUCCESS(
                f"\n{'='*60}\n"
                f"COMPUTING TEAM METRICS: {season.display_name}\n"
                f"Teams: {len(teams)}\n"
                f"{'='*60}\n"
            )
        )

        # Process each team
        processed = 0
        errors = 0

        for team in teams:
            try:
                self._compute_team_season_metrics(team, season, is_pre_tournament)
                processed += 1
                self.stdout.write(f"  OK - {team.name}")
            except Exception as e:
                errors += 1
                logger.error(f"Error processing {team.name}: {e}", exc_info=True)
                self.stdout.write(self.style.ERROR(f"  ERROR - {team.name}: {e}"))

        # Summary
        self.stdout.write(
            self.style.SUCCESS(
                f"\n{'='*60}\n"
                f"COMPLETE\n"
                f"Processed: {processed}\n"
                f"Errors: {errors}\n"
                f"{'='*60}\n"
            )
        )

    def _refresh_kill_shots(self, season: Season, teams: List[Team], only_pre_tournament: bool):
        """--kill-shots-only: rewrite just the kill-shot columns of the season's existing rows.

        The full compute runs in the nightly team pipeline, before that night's play-by-play, so the
        newest games have no scoring events yet; this runs after sync_ncaa_pbp. Pre-tournament rows are
        refreshed too (their Selection Sunday cutoff applies): the March snapshot is frozen in the team
        pipeline as well, before Sunday's play-by-play. Written with queryset update(), so no other
        column changes, last_updated included. A team with no metrics games keeps its row, as in the
        full compute.
        """
        scopes = [True] if only_pre_tournament else [False, True]
        rows = TeamSeasonMetrics.all_objects.filter(
            season=season, team__in=teams, is_pre_tournament__in=scopes
        ).select_related("team")
        updated = {False: 0, True: 0}
        errors = 0
        for row in rows:
            try:
                games = TeamGameStats.objects.filter(
                    Q(team=row.team) & metrics_game_stats_q(season, row.is_pre_tournament)
                )
                if not games.exists():
                    continue
                data = self._compute_kill_shots(row.team, season, row.is_pre_tournament)
                TeamSeasonMetrics.all_objects.filter(pk=row.pk).update(**self._kill_shot_fields(data))
                updated[row.is_pre_tournament] += 1
            except Exception as e:
                errors += 1
                logger.error(f"Error refreshing kill shots for {row.team.name}: {e}", exc_info=True)
                self.stdout.write(self.style.ERROR(f"  ERROR - {row.team.name}: {e}"))
        self.stdout.write(
            f"Kill shots refreshed: {updated[False]} season rows, {updated[True]} pre-tournament rows; "
            f"errors {errors}"
        )
        if errors:
            raise CommandError(f"kill-shot refresh failed for {errors} rows")

    def _compute_team_season_metrics(self, team: Team, season: Season, is_pre_tournament: bool):
        """Compute all metrics for a team-season"""
        # Base filter
        # Final games vs opponents that were D1 that season; canceled 0-0 games and,
        # for the pre-tournament snapshot, games after Selection Sunday excluded
        filters = Q(team=team) & metrics_game_stats_q(season, is_pre_tournament)

        # Get all games for this team (D1 vs D1 only for metrics)
        game_stats = (
            TeamGameStats.objects.filter(filters)
            .select_related("game", "opponent")
            .order_by("game__game_date")
        )

        if not game_stats.exists():
            logger.warning(f"No game stats found for {team.name} in {season.year}")
            return

        # Compute aggregates
        totals = self._compute_totals(game_stats)

        # Compute kill shots
        kill_shots_data = self._compute_kill_shots(team, season, is_pre_tournament)

        # Compute derived metrics
        metrics = self._compute_derived_metrics(totals, kill_shots_data)

        # Save to DB
        metrics["is_pre_tournament"] = is_pre_tournament
        TeamSeasonMetrics.all_objects.update_or_create(
            team=team, season=season, is_pre_tournament=is_pre_tournament, defaults=metrics
        )

    def _compute_totals(self, game_stats) -> Dict:
        """Compute season totals from game stats"""
        totals = {
            "games": 0,
            "total_pts": 0,
            "total_pts_allowed": 0,
            "total_possessions": 0.0,
            "total_opp_possessions": 0.0,
            "total_fgm": 0,
            "total_fga": 0,
            "total_fg3m": 0,
            "total_fg3a": 0,
            "total_ftm": 0,
            "total_fta": 0,
            "total_oreb": 0,
            "total_dreb": 0,
            "total_reb": 0,
            "total_opp_dreb": 0,
            "total_opp_oreb": 0,
            # Opponent offensive stats: opp_efg_pct, opp_tov_pct, opp_ftr, and the stored
            # opponent shooting totals (opponent 2P%, 3P%, 3PA rate, FT%)
            "total_opp_fgm": 0,
            "total_opp_fga": 0,
            "total_opp_fg3m": 0,
            "total_opp_fg3a": 0,
            "total_opp_ftm": 0,
            "total_opp_fta": 0,
            "total_opp_tov": 0,
            "total_ast": 0,
            "total_stl": 0,
            "total_blk": 0,
            "total_tov": 0,
            "total_pf": 0,
            "total_opp_pf": 0,
            # Games with a box score (fga > 0); some seasons have final scores but no box,
            # so per-game box averages divide by these instead of games
            "box_games": 0,
            "opp_box_games": 0,
            # Pace and raw efficiency use only games where both teams have a box score, so points,
            # possessions and minutes cover the same games (see _add_efficiency_game)
            "eff_pts": 0,
            "eff_pts_allowed": 0,
            "eff_possessions": 0.0,
            "eff_opp_possessions": 0.0,
            "eff_minutes": 0,
            "eff_tov": 0,
            "eff_opp_tov": 0,
            "eff_oreb": 0,
            "eff_dreb": 0,
            "eff_opp_oreb": 0,
            "eff_opp_dreb": 0,
        }

        for gs in game_stats:
            totals["games"] += 1
            totals["total_pts"] += gs.pts
            totals["total_fgm"] += gs.fgm
            totals["total_fga"] += gs.fga
            totals["total_fg3m"] += gs.fg3m
            totals["total_fg3a"] += gs.fg3a
            totals["total_ftm"] += gs.ftm
            totals["total_fta"] += gs.fta
            totals["total_oreb"] += gs.oreb
            totals["total_dreb"] += gs.dreb
            totals["total_reb"] += gs.reb
            totals["total_ast"] += gs.ast
            totals["total_stl"] += gs.stl
            totals["total_blk"] += gs.blk
            totals["total_tov"] += gs.tov
            totals["total_pf"] += gs.pf
            if gs.fga > 0:
                totals["box_games"] += 1

            # Possessions (team)
            poss = gs.possessions_est
            totals["total_possessions"] += poss

            # Get opponent stats for defensive metrics
            opp_stats = TeamGameStats.objects.filter(
                game=gs.game, team=gs.opponent
            ).first()

            if opp_stats:
                totals["total_pts_allowed"] += opp_stats.pts
                totals["total_opp_dreb"] += opp_stats.dreb
                totals["total_opp_oreb"] += opp_stats.oreb
                totals["total_opp_possessions"] += opp_stats.possessions_est
                # Track opponent offensive stats
                totals["total_opp_fgm"] += opp_stats.fgm
                totals["total_opp_fga"] += opp_stats.fga
                totals["total_opp_fg3m"] += opp_stats.fg3m
                totals["total_opp_fg3a"] += opp_stats.fg3a
                totals["total_opp_ftm"] += opp_stats.ftm
                totals["total_opp_fta"] += opp_stats.fta
                totals["total_opp_tov"] += opp_stats.tov
                totals["total_opp_pf"] += opp_stats.pf
                if opp_stats.fga > 0:
                    totals["opp_box_games"] += 1
                    if gs.fga > 0:
                        self._add_efficiency_game(totals, gs, opp_stats)

        return totals

    @staticmethod
    def _add_efficiency_game(totals: Dict, gs, opp_stats) -> None:
        """A game where both teams have a box score: count it for pace, ORtg / DRtg, TOV% and the
        rebound rates.

        A final score without a box (2,471 games in 2005-2025, 2,327 of them in 2005-07 and 2012-13) has
        no possessions, and possessions_est averages both teams' rows, so a game with one box only gets
        half-possessions. Points, possessions and minutes all come from these games, so each ratio
        covers one set of games.
        """
        totals["eff_pts"] += gs.pts
        totals["eff_pts_allowed"] += opp_stats.pts
        totals["eff_possessions"] += gs.possessions_est
        totals["eff_opp_possessions"] += opp_stats.possessions_est
        totals["eff_minutes"] += gs.game_minutes
        totals["eff_tov"] += gs.tov
        totals["eff_opp_tov"] += opp_stats.tov
        totals["eff_oreb"] += gs.oreb
        totals["eff_dreb"] += gs.dreb
        totals["eff_opp_oreb"] += opp_stats.oreb
        totals["eff_opp_dreb"] += opp_stats.dreb

    def _compute_kill_shots(self, team: Team, season: Season, is_pre_tournament: bool) -> Dict:
        """
        Compute Kill Shots from scoring events

        Over the same games as every other metric in the row (metrics_game_stats_q: final games vs
        D1 opponents, canceled 0-0 games out, Selection Sunday cutoff for the snapshot), and of those
        only the games that have scoring events: kill_shot_games is their number (the per-game rates'
        denominator). With none, the totals are None (unknown), not 0.

        Kill Shot: When a team goes on a run of 10+ points before opponent scores
        Algorithm:
        - Iterate through scoring events in order
        - Track current run for each team
        - When run first reaches >=10, count 1 kill shot
        - Reset run when opponent scores
        """
        opponent_of = dict(
            TeamGameStats.objects.filter(Q(team=team) & metrics_game_stats_q(season, is_pre_tournament))
            .values_list("game_id", "opponent_id")
        )
        events_by_game: Dict[int, List[Tuple[int, int]]] = defaultdict(list)
        for game_id, scorer, points in (
            ScoringEvent.objects.filter(game_id__in=list(opponent_of))
            .order_by("game_id", "seq")
            .values_list("game_id", "scoring_team_id", "points")
        ):
            events_by_game[game_id].append((scorer, points))

        kill_shots_for = 0
        kill_shots_against = 0
        for game_id, events in events_by_game.items():
            opponent_id = opponent_of[game_id]

            # Track runs
            team_run = 0
            opp_run = 0
            team_kill_shot_awarded = False
            opp_kill_shot_awarded = False

            for scorer, points in events:
                if scorer == team.pk:
                    # Team scores
                    team_run += points
                    opp_run = 0  # Reset opponent run
                    opp_kill_shot_awarded = False  # Reset opponent flag

                    # Check for kill shot
                    if team_run >= 10 and not team_kill_shot_awarded:
                        kill_shots_for += 1
                        team_kill_shot_awarded = True

                elif scorer == opponent_id:
                    # Opponent scores
                    opp_run += points
                    team_run = 0  # Reset team run
                    team_kill_shot_awarded = False  # Reset team flag

                    # Check for opponent kill shot
                    if opp_run >= 10 and not opp_kill_shot_awarded:
                        kill_shots_against += 1
                        opp_kill_shot_awarded = True

        covered_games = len(events_by_game)
        if covered_games == 0:
            return {"kill_shot_games": 0, "kill_shots_for": None, "kill_shots_against": None}
        return {
            "kill_shot_games": covered_games,
            "kill_shots_for": kill_shots_for,
            "kill_shots_against": kill_shots_against,
        }

    @staticmethod
    def _kill_shot_fields(kill_shots_data: Dict) -> Dict:
        """The six kill-shot columns from _compute_kill_shots' counts. Rates are per covered game (games
        with scoring events); none covered -> None, not 0."""
        ks_games = kill_shots_data["kill_shot_games"]
        if ks_games:
            pg = kill_shots_data["kill_shots_for"] / ks_games
            conceded_pg = kill_shots_data["kill_shots_against"] / ks_games
            margin_pg = pg - conceded_pg
        else:
            pg = conceded_pg = margin_pg = None
        return {
            **kill_shots_data,
            "kill_shots_pg": pg,
            "kill_shots_conceded_pg": conceded_pg,
            "kill_shot_margin_pg": margin_pg,
        }

    def _compute_derived_metrics(self, totals: Dict, kill_shots_data: Dict) -> Dict:
        """Compute all derived metrics"""
        games = totals["games"]

        if games == 0:
            return {}

        # Per-game averages
        ppg = totals["total_pts"] / games
        papg = totals["total_pts_allowed"] / games
        # Possessions per 40 minutes (overtime games last longer), like compute_national_averages' avg_pace,
        # over games where both teams have a box score
        pace = (40 * totals["eff_possessions"] / totals["eff_minutes"]) if totals["eff_minutes"] else 0

        # Per-possession metrics (per 100 possessions)
        total_poss = totals["total_possessions"]
        total_opp_poss = totals["total_opp_possessions"]

        # Raw ORtg / DRtg over the same games (a final score without a box has points but no possessions)
        ortg = 100 * (totals["eff_pts"] / totals["eff_possessions"]) if totals["eff_possessions"] > 0 else 0
        drtg = (
            100 * (totals["eff_pts_allowed"] / totals["eff_opp_possessions"])
            if totals["eff_opp_possessions"] > 0
            else 0
        )
        net_rtg = ortg - drtg

        # Four Factors - Offense
        fga = totals["total_fga"]
        fgm = totals["total_fgm"]
        fg3m = totals["total_fg3m"]
        fta = totals["total_fta"]
        oreb = totals["total_oreb"]
        dreb = totals["total_dreb"]
        opp_dreb = totals["total_opp_dreb"]
        opp_oreb = totals["total_opp_oreb"]
        tov = totals["total_tov"]

        efg_pct = ((fgm + 0.5 * fg3m) / fga * 100) if fga > 0 else 0
        # TOV% and rebound rates over games where both teams have a box (see _add_efficiency_game):
        # a game with one box would pair this team's counts with an empty opponent row
        e_poss, e_opp_poss = totals["eff_possessions"], totals["eff_opp_possessions"]
        e_tov, e_opp_tov = totals["eff_tov"], totals["eff_opp_tov"]
        e_oreb, e_dreb = totals["eff_oreb"], totals["eff_dreb"]
        e_opp_oreb, e_opp_dreb = totals["eff_opp_oreb"], totals["eff_opp_dreb"]
        tov_pct = (e_tov / e_poss * 100) if e_poss > 0 else 0
        orb_pct = (e_oreb / (e_oreb + e_opp_dreb) * 100) if (e_oreb + e_opp_dreb) > 0 else 0
        ftr = (fta / fga * 100) if fga > 0 else 0

        # Opponent Four Factors
        # Opponent ORB% = Opponent OREB / (Opponent OREB + Team DREB)
        opp_orb_pct = (
            (e_opp_oreb / (e_opp_oreb + e_dreb) * 100) if (e_opp_oreb + e_dreb) > 0 else 0
        )

        # Opponent offensive stats
        opp_fgm = totals["total_opp_fgm"]
        opp_fga = totals["total_opp_fga"]
        opp_fg3m = totals["total_opp_fg3m"]
        opp_fta = totals["total_opp_fta"]
        opp_tov = totals["total_opp_tov"]

        opp_efg_pct = ((opp_fgm + 0.5 * opp_fg3m) / opp_fga * 100) if opp_fga > 0 else 0
        opp_tov_pct = (e_opp_tov / e_opp_poss * 100) if e_opp_poss > 0 else 0
        drb_pct = (e_dreb / (e_dreb + e_opp_oreb) * 100) if (e_dreb + e_opp_oreb) > 0 else 0
        opp_ftr = (opp_fta / opp_fga * 100) if opp_fga > 0 else 0

        # Four Factor Margins
        efg_margin = efg_pct - opp_efg_pct
        tov_edge = opp_tov_pct - tov_pct
        reb_edge = orb_pct - opp_orb_pct  # Correct: ORB% - Opponent ORB%
        ftr_margin = ftr - opp_ftr

        # CBB Analytics stats
        # Box counts per game with a box (a final score without a box has no assists or blocks)
        box_games = totals["box_games"]
        ast_g = totals["total_ast"] / box_games if box_games else 0
        blk_g = totals["total_blk"] / box_games if box_games else 0
        # AST% = AST / FGM (simplified)
        ast_pct = (totals["total_ast"] / fgm * 100) if fgm > 0 else 0
        # BLK% = placeholder (needs opponent FGA)
        blk_pct = None
        # DPF = defensive personal fouls (simplified as opponent FTA)
        dpf_g = totals["total_pf"] / box_games if box_games else 0  # Placeholder

        return {
            "games": games,
            # Team totals (only fields that exist in model)
            "total_pts": totals["total_pts"],
            "total_pts_allowed": totals["total_pts_allowed"],
            "total_possessions": totals["total_possessions"],
            "total_opp_possessions": totals["total_opp_possessions"],
            "total_fgm": totals["total_fgm"],
            "total_fga": totals["total_fga"],
            "total_fg3m": totals["total_fg3m"],
            "total_fg3a": totals["total_fg3a"],
            "total_ftm": totals["total_ftm"],
            "total_fta": totals["total_fta"],
            "total_oreb": totals["total_oreb"],
            "total_dreb": totals["total_dreb"],
            "total_reb": totals["total_reb"],
            "total_opp_dreb": totals["total_opp_dreb"],
            "total_ast": totals["total_ast"],
            "total_stl": totals["total_stl"],
            "total_blk": totals["total_blk"],
            "total_tov": totals["total_tov"],
            "total_pf": totals["total_pf"],
            "total_opp_pf": totals["total_opp_pf"],
            "total_opp_fgm": totals["total_opp_fgm"],
            "total_opp_fga": totals["total_opp_fga"],
            "total_opp_fg3m": totals["total_opp_fg3m"],
            "total_opp_fg3a": totals["total_opp_fg3a"],
            "total_opp_ftm": totals["total_opp_ftm"],
            "total_opp_fta": totals["total_opp_fta"],
            "box_games": totals["box_games"],
            "opp_box_games": totals["opp_box_games"],
            # Per-game averages
            "ppg": ppg,
            "papg": papg,
            "pace": pace,
            # Ratings
            "ortg": ortg,
            "drtg": drtg,
            "net_rtg": net_rtg,
            # Four Factors - Offense
            "efg_pct": efg_pct,
            "tov_pct": tov_pct,
            "orb_pct": orb_pct,
            "ftr": ftr,
            # Four Factors - Defense
            "opp_efg_pct": opp_efg_pct,
            "opp_tov_pct": opp_tov_pct,
            "opp_orb_pct": opp_orb_pct,
            "drb_pct": drb_pct,
            "opp_ftr": opp_ftr,
            # Margins
            "efg_margin": efg_margin,
            "tov_edge": tov_edge,
            "reb_edge": reb_edge,
            "ftr_margin": ftr_margin,
            # Kill Shots
            **self._kill_shot_fields(kill_shots_data),
            # CBB Analytics
            "ast_g": ast_g,
            "ast_pct": ast_pct,
            "blk_g": blk_g,
            "blk_pct": blk_pct,
            "dpf_g": dpf_g,
        }
