"""
Update all NCAA team data for a season.

Usage:
  python manage.py update_ncaa_teams --season 2026
  python manage.py update_ncaa_teams --season 2026 --skip-ingest
  python manage.py update_ncaa_teams --season 2026 --days 3
  python manage.py update_ncaa_teams --season 2021  # backfill example
"""

import sys
from datetime import datetime, timedelta

from django.core.management.base import CommandError
from django.db import connection
from django.utils import timezone

from ncaa.management.commands._pipeline_base import BasePipelineCommand
from ncaa.models import PipelineConfig
from ncaa.seasons import resolve_season_year

TOTAL_STEPS = 14
# The daily ingest also loads the schedule this many days ahead (scheduled games, from the NCAA scoreboard),
# and backfill_neutral_flags gives those games ESPN's neutral flag and tip time
SCHEDULE_LOOKAHEAD_DAYS = 7
# The nightly that reloads the rest of the season's schedule (date.weekday(): 0 = Monday)
SCHEDULE_REFRESH_WEEKDAY = 0
# The forecast log: every game tipping in the next this-many hours is forecast before tip-off
FORECAST_HOURS = 24


class Command(BasePipelineCommand):
    help = "Update all NCAA team data for a season (ingest + compute)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--season", type=int, default=None,
            help='Season ending year (default: the season in play, e.g. 2027 for 2026-27)',
        )
        parser.add_argument(
            "--skip-ingest",
            action="store_true",
            help="Skip game log ingestion, only recompute",
        )
        parser.add_argument(
            "--days",
            type=int,
            help="Ingest only the last N days of games",
        )
        parser.add_argument(
            "--workers",
            type=int,
            default=1,
            help="Parallel workers for ingest_gamelogs",
        )
        parser.add_argument(
            "--iterations",
            type=int,
            default=None,
            help="Override adj-ratings solver iterations",
        )
        parser.add_argument(
            "--sor-trials",
            type=int,
            default=None,
            help="Override Monte Carlo trials for SOR",
        )

    def handle(self, *args, **options):
        start_time = timezone.now()
        season_year = resolve_season_year(options["season"])
        skip_ingest = options["skip_ingest"]
        days = options.get("days")
        workers = max(1, int(options.get("workers", 1)))

        if days is not None and days < 1:
            raise CommandError("--days must be 1 or greater")

        cfg = PipelineConfig.get_config()
        iterations = options["iterations"] or cfg.adj_ratings_iterations
        sor_trials = options["sor_trials"] or cfg.sor_trials

        self._header("NCAA TEAM DATA", season_year)
        self._run_setup(ncaa=True, nba=False)
        self._ensure_season(season_year)
        steps = []

        if not skip_ingest:
            ingest_kwargs = {"season": season_year, "workers": workers}
            if days is not None:
                today = datetime.now().date()
                start_date = today - timedelta(days=days - 1)
                ingest_kwargs["start"] = start_date.strftime("%Y-%m-%d")
                # Through the week ahead: scheduled games carry no box score, so each future date is
                # one scoreboard request. Moved games update in place (same id); games that drop off
                # their date's scoreboard are marked canceled (ingest_gamelogs._cancel_unlisted).
                ingest_kwargs["end"] = (today + timedelta(days=SCHEDULE_LOOKAHEAD_DAYS)).strftime("%Y-%m-%d")

            self._run_step(
                "Ingest game logs",
                "ingest_gamelogs",
                ingest_kwargs,
                steps,
                fatal=False,
                label=f"[1/{TOTAL_STEPS}]",
            )
            # Neutral sites from ESPN: the NCAA scoreboard has none, so without this every
            # NCAA-sourced game counts as a home game in ratings (HCA). Same window as the ingest,
            # so the week's scheduled games carry it too, with ESPN's tip-off times.
            neutral_kwargs = {"season": season_year}
            if days is not None:
                neutral_kwargs["start"] = ingest_kwargs["start"]
                neutral_kwargs["end"] = ingest_kwargs["end"]
            self._run_step(
                "Neutral-site flags (ESPN)",
                "backfill_neutral_flags",
                neutral_kwargs,
                steps,
                fatal=False,
                label=f"[1a/{TOTAL_STEPS}]",
            )
            # Nightly runs only (--days): a manual full-season run leaves the schedule alone.
            if days is not None:
                self._run_step(
                    "Close stale scheduled games",
                    "close_stale_games",
                    {"season": season_year},
                    steps,
                    fatal=False,
                    label=f"[1b/{TOTAL_STEPS}]",
                )
                if today.weekday() == SCHEDULE_REFRESH_WEEKDAY:
                    self._run_step(
                        "Weekly full-schedule refresh",
                        "refresh_ncaa_schedule",
                        {"season": season_year},
                        steps,
                        fatal=False,
                        label=f"[1c/{TOTAL_STEPS}]",
                    )
        else:
            self._skip_step(
                "Ingest game logs",
                steps,
                "Skipped (--skip-ingest)",
            )

        connection.close()

        if not self._season_has_final_games(season_year):
            self._finish_without_games("NCAA TEAM DATA UPDATE", season_year, steps, start_time)
            return

        self._run_step(
            "Compute team metrics",
            "compute_team_metrics",
            {"season": season_year},
            steps,
            fatal=True,
            label=f"[2/{TOTAL_STEPS}]",
        )
        # Conferences for the season (data file / frozen map). Needs the metrics rows
        # from the step above; not fatal -- ratings can still compute without it.
        self._run_step(
            "Seed conferences",
            "seed_conferences",
            {"season": season_year},
            steps,
            fatal=False,
            label=f"[2a/{TOTAL_STEPS}]",
        )
        self._run_step(
            "Compute national averages",
            "compute_national_averages",
            {"season": season_year},
            steps,
            fatal=True,
            label=f"[3/{TOTAL_STEPS}]",
        )
        self._run_step(
            "Compute adjusted ratings",
            "compute_adjusted_ratings",
            {"season": season_year, "iterations": iterations},
            steps,
            fatal=True,
            label=f"[4/{TOTAL_STEPS}]",
        )
        self._run_step(
            "Compute home-court advantage",
            "compute_hca",
            {"season": season_year},
            steps,
            fatal=False,
            label=f"[5/{TOTAL_STEPS}]",
        )
        self._run_step(
            "Compute prediction sigma",
            "compute_sigma",
            {"season": season_year},
            steps,
            fatal=False,
            label=f"[6/{TOTAL_STEPS}]",
        )
        self._run_step(
            "Compute adjusted four factors",
            "compute_adjusted_four_factors",
            {"season": season_year},
            steps,
            fatal=False,
            label=f"[7/{TOTAL_STEPS}]",
        )
        self._run_step(
            "Compute four factor index",
            "compute_four_factor_index",
            {"season": season_year},
            steps,
            fatal=False,
            label=f"[8/{TOTAL_STEPS}]",
        )
        self._run_step(
            "Train four factor regression",
            "train_four_factor_regression",
            {"season": season_year},
            steps,
            fatal=False,
            label=f"[9/{TOTAL_STEPS}]",
        )
        self._run_step(
            "Fetch NET rankings",
            "fetch_net_rankings",
            {"season": season_year},
            steps,
            fatal=False,
            label=f"[10/{TOTAL_STEPS}]",
        )
        self._run_step(
            "Compute Strength of Record",
            "compute_sor",
            {"season": season_year, "trials": sor_trials},
            steps,
            fatal=False,
            label=f"[11/{TOTAL_STEPS}]",
        )
        self._run_step(
            "Compute game values",
            "compute_game_value",
            {"season": season_year},
            steps,
            fatal=False,
            label=f"[12/{TOTAL_STEPS}]",
        )
        self._run_step(
            "Compute Strength of Schedule",
            "compute_sos",
            {"season": season_year},
            steps,
            fatal=False,
            label=f"[13/{TOTAL_STEPS}]",
        )
        self._run_step(
            "Compute Wins Above Bubble",
            "compute_wab",
            {"season": season_year},
            steps,
            fatal=False,
            label=f"[14/{TOTAL_STEPS}]",
        )

        # March: pre-tournament snapshot + tournament seeds (no-op before Selection Sunday)
        self._run_tournament_steps(season_year, steps)

        # Forecast log: score the logged forecasts of games now final, then log the forecasts of
        # the games tipping in the next FORECAST_HOURS from the ratings just computed (before tip-off;
        # a saved forecast is never replaced). Summaries feed /api/validation/summary/.
        self._run_step(
            "Score forecasts",
            "compute_validation_results",
            {"season": season_year},
            steps,
            fatal=False,
            label="[fc1]",
        )
        self._run_step(
            "Forecast summaries",
            "compute_validation_summaries",
            {"season": season_year},
            steps,
            fatal=False,
            label="[fc2]",
        )
        self._run_step(
            "Log forecasts (next 24 h)",
            "snapshot_predictions",
            {"season": season_year, "next_hours": FORECAST_HOURS},
            steps,
            fatal=False,
            label="[fc3]",
        )

        # AP Week 6: fetch until the poll exists, then locked; also fills the snapshot rows
        # created above (after ratings, so every rating row of the season exists by now)
        self._run_step(
            "AP Poll Week 6",
            "update_ap_week6",
            {"season": season_year},
            steps,
            fatal=False,
            label="[ap]",
        )

        # Show the new season once it has a final game (ratings exist by now)
        self._activate_latest_season(steps)

        end_time = timezone.now()
        duration = (end_time - start_time).total_seconds()
        self._print_summary(
            start_time,
            end_time,
            duration,
            steps,
            title="NCAA TEAM DATA UPDATE",
        )
        if any(not s[1] for s in steps):
            sys.exit(1)
