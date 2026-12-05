"""
Update all NCAA player data for a season.

Dependency:
  NCAA team data must already be computed for the season before this runs.
  In particular, compute_national_averages and compute_adjusted_ratings must
  have completed successfully.

Usage:
  python manage.py update_ncaa_players --season 2026
  python manage.py update_ncaa_players --season 2026 --skip-ingest
  python manage.py update_ncaa_players --season 2026 --workers 4
  python manage.py update_ncaa_players --season 2026 --rapm-years 2024 2025 2026
  python manage.py update_ncaa_players --season 2021  # backfill example
  python manage.py update_ncaa_players --season 2026 --no-em-calibrate  # skip EM box BPR calibration

Step 3a (compute_team_metrics --kill-shots-only) rewrites the team kill-shot columns after the
play-by-play sync, which the team pipeline's metrics run did not yet have.

Step 6 (compute_market_values) turns the new BPR into PlayerMarketValue rows; the
player tables show W.Add to date from them (marginal_wins × GP / 30).

BPR step (step 5) uses Evan Miya historical ratings (evan_miya_reference.RAW_DATA) as
box BPR training targets by default.  Add new seasons to RAW_DATA to automatically
improve calibration on future runs.  Use --no-em-calibrate to disable.
"""

import sys

import time

from django.core.management.base import CommandError
from django.utils import timezone

from ncaa.management.commands._pipeline_base import BasePipelineCommand
from ncaa.seasons import resolve_season_year

TOTAL_STEPS = 12


class Command(BasePipelineCommand):
    help = "Update all NCAA player data for a season (ingest + compute)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--season", type=int, default=None,
            help='Season ending year (default: the season in play, e.g. 2027 for 2026-27)',
        )
        parser.add_argument(
            "--skip-ingest",
            action="store_true",
            help="Skip player gamelog + PBP ingestion",
        )
        parser.add_argument(
            "--workers",
            type=int,
            default=1,
            help="Parallel workers for sync_ncaa_player_gamelogs and sync_ncaa_pbp",
        )
        parser.add_argument(
            "--rapm-years",
            nargs="+",
            type=int,
            default=None,
            help="Years to pool for RAPM; omitted means single-season mode",
        )
        parser.add_argument(
            "--no-em-calibrate",
            dest="no_em_calibrate",
            action="store_true",
            default=False,
            help="Disable EM calibration for Box BPR (falls back to multi-year RAPM targets).",
        )

    def _lineup_integrity_step(self, season_year: int, steps: list):
        """Run-log line: team-games whose stints can't give 5v5 lineups (never fails the run)."""
        from ncaa.analytics.player_value.lineup_integrity import integrity_note, lineup_integrity

        name = "Lineup integrity (stints)"
        self.stdout.write(f"[--] {name}...")
        t0 = time.monotonic()
        try:
            note = integrity_note(lineup_integrity(season_year))
            steps.append((name, True, note))
            self.stdout.write(f"     {note}")
        except Exception as e:  # noqa: BLE001
            steps.append((name, False, str(e)))
            self.stderr.write(self.style.ERROR(f"[FAIL] {name}: {e}"))
        self._time_step(steps, t0)

    def handle(self, *args, **options):
        start_time = timezone.now()
        season_year = resolve_season_year(options["season"])
        skip_ingest = options["skip_ingest"]
        workers = int(options.get("workers", 1))

        if workers < 1:
            raise CommandError("--workers must be 1 or greater")

        self._header("NCAA PLAYER DATA", season_year)
        self._run_setup(ncaa=True, nba=False)
        self._ensure_season(season_year)
        steps = []

        if not skip_ingest:
            self._run_step(
                "Sync NCAA player gamelogs",
                "sync_ncaa_player_gamelogs",
                {"season": season_year, "workers": workers, "skip_done": True},
                steps,
                fatal=False,
                label=f"[1/{TOTAL_STEPS}]",
            )
        else:
            self._skip_step(
                "Sync NCAA player gamelogs",
                steps,
                "Skipped (--skip-ingest)",
            )

        if not self._season_has_final_games(season_year):
            self._finish_without_games("NCAA PLAYER DATA UPDATE", season_year, steps, start_time)
            return

        self._run_step(
            "Compute NCAA player season stats",
            "compute_ncaa_player_season_stats",
            {"season": season_year},
            steps,
            fatal=True,
            label=f"[2/{TOTAL_STEPS}]",
        )

        if not skip_ingest:
            self._run_step(
                "Sync NCAA PBP stints",
                "sync_ncaa_pbp",
                {"season": season_year, "workers": workers},
                steps,
                fatal=False,
                label=f"[3/{TOTAL_STEPS}]",
            )
        else:
            self._skip_step(
                "Sync NCAA PBP stints",
                steps,
                "Skipped (--skip-ingest)",
            )

        # Team kill shots were computed in the team pipeline, before this night's play-by-play: rewrite
        # just those columns now that the new games have scoring events
        self._run_step(
            "Refresh team kill shots",
            "compute_team_metrics",
            {"season": season_year, "kill_shots_only": True},
            steps,
            fatal=False,
            label=f"[3a/{TOTAL_STEPS}]",
        )

        self._lineup_integrity_step(season_year, steps)

        self._run_step(
            "Compute NCAA player impact",
            "compute_ncaa_player_impact",
            {"season": season_year},
            steps,
            fatal=False,
            label=f"[4/{TOTAL_STEPS}]",
        )

        bpr_kwargs = {"season": season_year}
        if options["rapm_years"]:
            bpr_kwargs["rapm_years"] = options["rapm_years"]
        if options["no_em_calibrate"]:
            bpr_kwargs["no_em_calibrate"] = True

        self._run_step(
            "Compute NCAA BPR",
            "compute_ncaa_bpr",
            bpr_kwargs,
            steps,
            fatal=False,
            label=f"[5/{TOTAL_STEPS}]",
        )
        # Player W.Add (PlayerMarketValue) reads the BPR the previous step just wrote
        self._run_step(
            "Compute NCAA player market values (W.Add)",
            "compute_market_values",
            {"season": season_year},
            steps,
            fatal=False,
            label=f"[6/{TOTAL_STEPS}]",
        )
        self._run_step(
            "Compute NCAA player FFI",
            "compute_player_ffi",
            {"season": season_year},
            steps,
            fatal=False,
            label=f"[7/{TOTAL_STEPS}]",
        )
        self._run_step(
            "Compute player projections (Phase 1)",
            "compute_player_projections",
            {"season": season_year},
            steps,
            fatal=False,
            label=f"[8/{TOTAL_STEPS}]",
        )
        self._run_step(
            "Compute player minutes (Phase 2)",
            "compute_player_minutes",
            {"season": season_year},
            steps,
            fatal=False,
            label=f"[9/{TOTAL_STEPS}]",
        )
        self._run_step(
            "Compute roster fit (Phase 3+4)",
            "compute_roster_fit",
            {"season": season_year},
            steps,
            fatal=False,
            label=f"[10/{TOTAL_STEPS}]",
        )
        self._run_step(
            "Compute team projections (Phase 5)",
            "compute_team_projections",
            {"season": season_year},
            steps,
            fatal=False,
            label=f"[11/{TOTAL_STEPS}]",
        )
        self._run_step(
            "Build placeholder archetypes",
            "build_placeholder_archetypes",
            {"season": season_year},
            steps,
            fatal=False,
            label=f"[12/{TOTAL_STEPS}]",
        )

        end_time = timezone.now()
        duration = (end_time - start_time).total_seconds()
        self._print_summary(
            start_time,
            end_time,
            duration,
            steps,
            title="NCAA PLAYER DATA UPDATE",
        )
        if any(not s[1] for s in steps):
            sys.exit(1)
