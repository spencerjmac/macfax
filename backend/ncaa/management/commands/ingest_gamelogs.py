"""
Management command: ingest_gamelogs
Fetches and stores game-level data for Division I men's basketball

Usage:
    python manage.py ingest_gamelogs --season 2026
    python manage.py ingest_gamelogs --season 2026 --start 2025-11-01 --end 2025-11-07
    python manage.py ingest_gamelogs --season 2026 --refresh
    # Re-fetch only some games (scoreboard dates still scanned; other games untouched):
    python manage.py ingest_gamelogs --season 2017 --source espn --start 2016-11-14 --end 2016-11-15 \
        --refresh --game-ids 400915129
    # Add games by ESPN event id (one summary request each; no scoreboard). Both teams must resolve by
    # ESPN id (TeamExternalId or an ESPN-id override); games that don't are reported, never name-matched:
    python manage.py ingest_gamelogs --season 2010 --source espn --espn-event-file ids.txt --report out.json
"""

import logging
import requests
import os
from datetime import datetime, date, timedelta
from typing import List, Dict, Optional
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor, as_completed

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction, connection
from django.utils import timezone

from ncaa.models import Season, Team, Game, TeamGameStats, TeamExternalId
from ncaa.utils.team_mapping import TeamMapper
from ncaa.utils.game_time import eastern_date
from ncaa.utils.played_games import NOT_PLAYED_STATUSES
from ncaa.utils.ncaa_api import NCAAAPIClient, ESPNAPIClient, NCAAAPIError, espn_game_status
from ncaa.seasons import resolve_season_year

logger = logging.getLogger(__name__)

# Scoreboard statuses with no box score to fetch yet
NO_BOXSCORE_STATUSES = frozenset({"scheduled", "canceled", "postponed"})

# A stored final this recent is re-processed when its scoreboard row no longer agrees with it.
RECHECK_FINAL_DAYS = 14

# Source game ids the feed lists as final games but the school counts as exhibitions: never stored.
EXHIBITION_GAME_IDS = frozenset({
    "6653175",  # 2026-11-02 Wayne St. (MI) 82, Detroit Mercy 75 ("Exh." on detroittitans.com)
})


def _init_worker():
    """Run once per worker process: ensure Django is set up (spawn) and do not reuse parent DB connection."""
    import os
    if os.environ.get("DJANGO_SETTINGS_MODULE"):
        import django
        django.setup()
    connection.close()


def process_game_job(
    game_data: Dict,
    season_year: int,
    source: str = "ncaa",
    refresh: bool = False,
    dry_run: bool = False,
) -> Dict:
    """
    Standalone job function for processing a single game in the job queue.
    This allows games to be processed in parallel by multiple workers.
    """
    try:
        # Get season
        season = Season.objects.get(year=season_year)

        # Initialize API client
        if source == "ncaa":
            api_client = NCAAAPIClient()
        else:
            api_client = ESPNAPIClient()

        # Build team mapper
        mapper = TeamMapper(source=source)

        # Create command instance to access _process_game method
        cmd = Command()

        # Process the game
        result = cmd._process_game(
            game_data=game_data,
            season=season,
            api_client=api_client,
            mapper=mapper,
            refresh=refresh,
            dry_run=dry_run,
            source=source,
        )

        return result

    except Exception as e:
        logger.error(f"Error in process_game_job: {e}", exc_info=True)
        return {
            "created": False,
            "updated": False,
            "team_stats": 0,
            "error": str(e),
        }


class Command(BaseCommand):
    help = "Ingest game logs from NCAA API for a season"

    def add_arguments(self, parser):
        parser.add_argument(
            "--season", type=int, default=None,
            help="Season year (ending year, e.g., 2026 for 2025-26 season) (default: the season in play)",
        )
        parser.add_argument(
            "--start", type=str, help="Start date (YYYY-MM-DD). Default: season start"
        )
        parser.add_argument(
            "--end", type=str, help="End date (YYYY-MM-DD). Default: yesterday (skip today; games may be unplayed)"
        )
        parser.add_argument(
            "--refresh", action="store_true", help="Force refresh existing games"
        )
        parser.add_argument(
            "--dry-run", action="store_true", help="Dry run mode (no DB writes)"
        )
        parser.add_argument(
            "--rebuild-mappings",
            action="store_true",
            help="Rebuild team mappings before ingesting",
        )
        parser.add_argument(
            "--source",
            type=str,
            default="ncaa",
            choices=["espn", "ncaa"],
            help="Data source (default: ncaa)",
        )
        parser.add_argument(
            "--workers",
            type=int,
            default=1,
            metavar="N",
            help="In-process parallel workers for game ingestion (default: 1). Use 2+ for multiprocessing.",
        )
        parser.add_argument(
            "--game-ids",
            type=str,
            default=None,
            help="Comma-separated source game ids: process only these games from the scanned dates "
                 "(other games on those dates are left untouched). Fails if any id is not found.",
        )
        parser.add_argument(
            "--espn-event-ids",
            type=str,
            default=None,
            help="Comma-separated ESPN event ids to add (summary per event, no scoreboard scan). "
                 "Teams resolve by ESPN id only; existing ids and the same pair tipping < 12 h apart are skipped.",
        )
        parser.add_argument(
            "--espn-event-file",
            type=str,
            default=None,
            help="File with ESPN event ids, one per line (same as --espn-event-ids)",
        )
        parser.add_argument(
            "--report",
            type=str,
            default=None,
            help="With --espn-event-ids/--espn-event-file: write a JSON report (created, skipped, unresolved, blanked players)",
        )
        parser.add_argument(
            "--create-season",
            action="store_true",
            help="Auto-create Season object if it doesn't exist (useful for historical seasons)",
        )

    def handle(self, *args, **options):
        season_year = resolve_season_year(options["season"])
        refresh = options["refresh"]
        dry_run = options["dry_run"]
        rebuild_mappings = options["rebuild_mappings"]
        source = options.get("source", "ncaa")
        workers = max(1, int(options.get("workers", 1)))

        create_season = options.get("create_season", False)
        only_ids = (
            {x.strip() for x in options["game_ids"].split(",") if x.strip()}
            if options.get("game_ids") else None
        )

        # Get or create season
        try:
            season = Season.objects.get(year=season_year)
        except Season.DoesNotExist:
            if create_season:
                prev_year = season_year - 1
                display_name = f"{prev_year}-{str(season_year)[2:]}"
                # Never born current; ncaa.seasons.activate_latest_season() flips it
                # once the season has a final game.
                season = Season.objects.create(
                    year=season_year,
                    display_name=display_name,
                    is_current=False,
                )
                self.stdout.write(
                    self.style.SUCCESS(f"Created season: {display_name}")
                )
            else:
                raise CommandError(
                    f"Season {season_year} not found. "
                    f"Run with --create-season to auto-create it."
                )

        event_ids = []
        if options.get("espn_event_ids"):
            event_ids += [x.strip() for x in options["espn_event_ids"].split(",") if x.strip()]
        if options.get("espn_event_file"):
            event_ids += [x.strip() for x in Path(options["espn_event_file"]).read_text().split() if x.strip()]
        if event_ids:
            if source != "espn":
                raise CommandError("--espn-event-ids/--espn-event-file need --source espn")
            report = self._ingest_espn_events(event_ids, season, refresh=refresh, dry_run=dry_run)
            if options.get("report"):
                import json
                Path(options["report"]).write_text(json.dumps(report, indent=1, default=str))
            self.stdout.write(
                f"ESPN events: {len(event_ids)} | created {len(report['created'])} | updated {len(report['updated'])} | "
                f"skipped existing {len(report['skipped_existing'])} | skipped same pair/day {len(report['skipped_same_pair'])} | "
                f"unresolved team {len(report['unresolved'])} | no summary {len(report['no_summary'])}"
            )
            return

        # Determine date range
        start_date = self._parse_date(options.get("start"))
        end_date = self._parse_date(options.get("end"))

        if not start_date:
            # Default: start of season (November 1 of the prior calendar year)
            start_date = date(season_year - 1, 11, 1)

        if not end_date:
            # For past (completed) seasons default to April 15 of the ending year
            # so we don't loop through years of empty dates.
            # For the current/upcoming season default to yesterday.
            if season_year < date.today().year or (
                season_year == date.today().year and date.today().month > 8
            ):
                end_date = date(season_year, 4, 15)
            else:
                end_date = date.today() - timedelta(days=1)

        if start_date > end_date:
            raise CommandError("Start date must be before end date")

        self.stdout.write(
            self.style.SUCCESS(
                f"\n{'='*60}\n"
                f"INGESTING GAME LOGS: {season.display_name}\n"
                f"Date Range: {start_date} to {end_date}\n"
                f"Source: {source.upper()} | Refresh: {refresh} | Dry Run: {dry_run}\n"
                f"{'='*60}\n"
            )
        )

        # Initialize API client based on source
        if source == "ncaa":
            api_client = NCAAAPIClient()
        else:
            api_client = ESPNAPIClient()

        # Step 1: Build/refresh team mappings
        mapper = self._build_team_mappings(
            source=source, rebuild=rebuild_mappings, dry_run=dry_run
        )

        # Step 2: Fetch and process games
        stats = self._ingest_games(
            season=season,
            start_date=start_date,
            end_date=end_date,
            api_client=api_client,
            mapper=mapper,
            refresh=refresh,
            dry_run=dry_run,
            source=source,
            workers=workers,
            only_ids=only_ids,
        )

        # Step 3: Summary
        self._print_summary(stats)

        # One failed date is normal (the API answers 403 for a day with no games). Every date
        # failing is an outage or a block: say so, so the daily run reports it instead of "success".
        if stats["dates_processed"] and stats["date_errors"] == stats["dates_processed"]:
            raise CommandError(
                f"NCAA API failed for all {stats['date_errors']} dates in {start_date}..{end_date}; nothing ingested"
            )

    def _ingest_espn_events(self, event_ids, season: Season, refresh: bool = False, dry_run: bool = False) -> Dict:
        """Add games by ESPN event id from one summary request each (see --espn-event-ids).

        Both teams resolve by ESPN id only (TeamExternalId, then ESPN-id overrides). Writes the Game,
        both TeamGameStats rows (via _upsert_game / _extract_team_stats), period_count / went_to_ot from
        the event's status.period, and for 2015+ the player rows (sync_ncaa_player_gamelogs.write_player_rows).
        """
        from django.db.models import Q
        from ncaa.management.commands.sync_ncaa_player_gamelogs import write_player_rows
        from ncaa.management.commands.sync_team_season_membership import espn_team_map

        client = ESPNAPIClient()
        emap = espn_team_map()
        report = {"created": [], "updated": [], "skipped_existing": [], "skipped_same_pair": [],
                  "unresolved": [], "no_summary": [], "blanked_players": {}, "player_rows": 0}
        for eid in event_ids:
            if not refresh and Game.objects.filter(source_game_id=eid).exists():
                report["skipped_existing"].append(eid)
                continue
            data = client.get_summary(eid)
            game_data = client.event_from_summary(data) if data else None
            if not game_data:
                report["no_summary"].append(eid)
                continue
            ids = (str(game_data["home"]["id"]), str(game_data["away"]["id"]))
            home_id, away_id = emap.get(ids[0]), emap.get(ids[1])
            if not home_id or not away_id:
                report["unresolved"].append({"event": eid, "date": game_data.get("date"),
                    "home": [ids[0], game_data["home"].get("name"), home_id], "away": [ids[1], game_data["away"].get("name"), away_id]})
                continue
            tip = datetime.fromisoformat(game_data["date"].replace("Z", "+00:00"))
            gdate = eastern_date(tip)   # game_date = US Eastern date of tip-off
            # The same game stored under another id: same two teams, tips < 12 h apart (same date when a time is
            # missing). A day window alone is wrong: 2021 conferences played two-game series on consecutive days.
            dupes = []
            for gid, sid, other_date, raw_date in Game.objects.filter(
                game_date__range=(gdate - timedelta(days=1), gdate + timedelta(days=1))
            ).filter(
                Q(home_team_id=home_id, away_team_id=away_id) | Q(home_team_id=away_id, away_team_id=home_id)
            ).exclude(source_game_id=eid).values_list("id", "source_game_id", "game_date", "raw_json__date"):
                try:
                    other = datetime.fromisoformat(str(raw_date).replace("Z", "+00:00"))
                    close = abs((other - tip).total_seconds()) < 12 * 3600
                except (TypeError, ValueError):
                    close = other_date == gdate
                if close:
                    dupes.append((gid, sid))
            if dupes:
                report["skipped_same_pair"].append({"event": eid, "existing": dupes})
                continue
            details = client._normalize_game_details(data)
            for side in ("home", "away"):
                if side in details and "stats" in details[side]:
                    game_data[side]["stats"] = details[side]["stats"]
            blanked = client.blanked_athletes(data)
            if blanked:
                report["blanked_players"][eid] = blanked
            if dry_run:
                continue
            existed = Game.objects.filter(source_game_id=eid).exists()
            with transaction.atomic():
                game = self._upsert_game(game_id=eid, game_data=game_data, season=season,
                                         home_team=Team.objects.get(pk=home_id), away_team=Team.objects.get(pk=away_id),
                                         source="espn")
                period = ((game_data["_raw"]["competitions"][0].get("status") or {}).get("period"))
                if game.status == "final" and isinstance(period, int) and period >= 2:
                    Game.objects.filter(pk=game.pk).update(period_count=period, went_to_ot=period > 2)
                if (game.status not in NOT_PLAYED_STATUSES
                        and game.home_score is not None and game.away_score is not None):
                    self._extract_team_stats(game=game, game_data=game_data)
                if season.year >= 2015 and game.status == "final":
                    rows = client.parse_player_box_score(data)
                    if rows:
                        report["player_rows"] += write_player_rows(game.pk, rows, emap)[1]
            report["updated" if existed else "created"].append(eid)
        return report

    def _parse_date(self, date_str: Optional[str]) -> Optional[date]:
        """Parse date string to date object"""
        if not date_str:
            return None
        try:
            return datetime.strptime(date_str, "%Y-%m-%d").date()
        except ValueError:
            raise CommandError(f"Invalid date format: {date_str}. Use YYYY-MM-DD")

    def _build_team_mappings(
        self, source: str = "ncaa", rebuild: bool = False, dry_run: bool = False
    ) -> TeamMapper:
        """Build TeamExternalId mappings"""
        self.stdout.write(f"\n[1/3] Building {source.upper()} team mappings...")

        mapper = TeamMapper(source=source)

        if rebuild:
            self.stdout.write("  Rebuilding all mappings from scratch...")
            # In a real scenario, we'd fetch all teams from NCAA API first
            # For now, we'll rely on incremental mapping during game ingestion

        existing_count = TeamExternalId.objects.filter(source=source).count()
        self.stdout.write(
            self.style.SUCCESS(
                f"  OK - {existing_count} {source.upper()} team mappings loaded"
            )
        )

        return mapper

    def _ingest_games(
        self,
        season: Season,
        start_date: date,
        end_date: date,
        api_client,
        mapper: TeamMapper,
        refresh: bool,
        dry_run: bool,
        source: str = "ncaa",
        workers: int = 1,
        only_ids: Optional[set] = None,
    ) -> Dict[str, int]:
        """Main ingestion loop. only_ids: process only games with these source ids."""
        self.stdout.write("\n[2/3] Fetching games...")

        stats = {
            "dates_processed": 0,
            "games_found": 0,
            "games_created": 0,
            "games_updated": 0,
            "games_skipped": 0,
            "games_unlisted": 0,
            "team_stats_created": 0,
            "errors": 0,
            "date_errors": 0,
            "jobs_queued": 0,
        }

        if workers > 1:
            self.stdout.write(
                self.style.SUCCESS(
                    f"MULTIPROCESSING MODE - {workers} workers (no Redis required)\n"
                )
            )

        current_date = start_date
        seen_ids: set = set()
        listed: Dict[date, set] = {}   # date -> every game id its scoreboard listed (fetch succeeded)

        while current_date <= end_date:
            self.stdout.write(f"\n  Processing {current_date}...")
            stats["dates_processed"] += 1

            try:
                # Fetch scoreboard for this date
                games = api_client.get_scoreboard(current_date)
                if games:
                    listed[current_date] = {str(g.get("id") or g.get("gameID")) for g in games}
                if only_ids is not None:
                    games = [g for g in games if str(g.get("id") or g.get("gameID")) in only_ids]
                    seen_ids.update(str(g.get("id") or g.get("gameID")) for g in games)
                stats["games_found"] += len(games)

                self.stdout.write(f"    Found {len(games)} games")

                # Process each game (multiprocessing or serial)
                if workers > 1:
                    # In-process multiprocessing (no Redis)
                    with ProcessPoolExecutor(
                        max_workers=workers,
                        initializer=_init_worker,
                    ) as executor:
                        future_to_info = {
                            executor.submit(
                                process_game_job,
                                game_data=g,
                                season_year=season.year,
                                source=source,
                                refresh=refresh,
                                dry_run=dry_run,
                            ): (i, g)
                            for i, g in enumerate(games, 1)
                        }
                        for future in as_completed(future_to_info):
                            i, game_data = future_to_info[future]
                            game_id = str(
                                game_data.get("id")
                                or game_data.get("gameID", "unknown")
                            )
                            try:
                                result = future.result()
                                if result.get("error"):
                                    stats["errors"] += 1
                                    self.stdout.write(
                                        self.style.ERROR(
                                            f"    ✗ [{i}/{len(games)}] {game_id}: {result['error']}"
                                        )
                                    )
                                elif result["created"]:
                                    stats["games_created"] += 1
                                    stats["team_stats_created"] += result[
                                        "team_stats"
                                    ]
                                    self.stdout.write(
                                        f"    ✓ [{i}/{len(games)}] Created game {game_id}"
                                    )
                                elif result["updated"]:
                                    stats["games_updated"] += 1
                                    self.stdout.write(
                                        f"    ↻ [{i}/{len(games)}] Updated game {game_id}"
                                    )
                                else:
                                    stats["games_skipped"] += 1
                            except Exception as e:
                                stats["errors"] += 1
                                logger.error(
                                    f"Error processing game {game_id}: {e}",
                                    exc_info=True,
                                )
                                self.stdout.write(
                                    self.style.ERROR(
                                        f"    ✗ [{i}/{len(games)}] {game_id}: {e}"
                                    )
                                )
                else:
                    # Synchronous processing (original behavior)
                    for i, game_data in enumerate(games, 1):
                        game_id = str(
                            game_data.get("id")
                            or game_data.get("gameID", "unknown")
                        )
                        try:
                            result = self._process_game(
                                game_data=game_data,
                                season=season,
                                api_client=api_client,
                                mapper=mapper,
                                refresh=refresh,
                                dry_run=dry_run,
                                source=source,
                            )
                            if result["created"]:
                                stats["games_created"] += 1
                                stats["team_stats_created"] += result["team_stats"]
                                self.stdout.write(
                                    f"    ✓ [{i}/{len(games)}] Created game {game_id}"
                                )
                            elif result["updated"]:
                                stats["games_updated"] += 1
                                self.stdout.write(
                                    f"    ↻ [{i}/{len(games)}] Updated game {game_id}"
                                )
                            else:
                                stats["games_skipped"] += 1
                        except Exception as e:
                            stats["errors"] += 1
                            logger.error(
                                f"Error processing game {game_id}: {e}",
                                exc_info=True,
                            )
                            self.stdout.write(
                                self.style.ERROR(
                                    f"    ✗ [{i}/{len(games)}] Error processing game {game_id}: {e}"
                                )
                            )

            except NCAAAPIError as e:
                logger.error(f"NCAA API error for {current_date}: {e}")
                stats["date_errors"] += 1
                self.stdout.write(
                    self.style.WARNING(f"    ⚠ NCAA API error, skipping date")
                )

            # Move to next date
            current_date += timedelta(days=1)

        if only_ids is not None and only_ids - seen_ids:
            raise CommandError(
                f"--game-ids not found on the scoreboard for {start_date}..{end_date}: "
                f"{', '.join(sorted(only_ids - seen_ids))}"
            )
        if only_ids is None and source == "ncaa":
            stats["games_unlisted"] = self._cancel_unlisted(season, listed, dry_run)
        return stats

    def _cancel_unlisted(self, season: Season, listed: Dict[date, set], dry_run: bool) -> int:
        """Mark canceled the stored scheduled NCAA games that their date's scoreboard no longer lists.

        A canceled game drops off the NCAA scoreboard (the feed has no canceled state so far), so the
        row would otherwise stay 'scheduled' forever. A moved game keeps its id and the upsert has
        already moved it to its new date; one moved out of the window, or listed again later, is
        re-listed by a later run and the upsert sets its status back from the feed. Only dates whose
        fetch succeeded with at least one game are checked, and a date where more than half the
        stored scheduled games are missing is left alone (a partial or broken feed, not cancellations).
        Returns the number of games marked."""
        every_id = set().union(*listed.values()) if listed else set()
        marked = 0
        for day, ids in sorted(listed.items()):
            stored = Game.objects.filter(season_year=season.year, source="ncaa", status="scheduled", game_date=day)
            missing = stored.exclude(source_game_id__in=every_id)
            n_stored, n_missing = stored.count(), missing.count()
            if not n_missing:
                continue
            if n_missing * 2 > n_stored:
                self.stdout.write(self.style.WARNING(
                    f"  {day}: {n_missing} of {n_stored} stored scheduled games not on the scoreboard; "
                    f"left as scheduled (feed looks incomplete)"))
                continue
            for game in missing.select_related("home_team", "away_team"):
                self.stdout.write(
                    f"  {day}: {game.away_team} @ {game.home_team} ({game.source_game_id}) no longer listed"
                    + (" [dry run]" if dry_run else " -> canceled"))
            if not dry_run:
                missing.update(status="canceled", updated_at=timezone.now())
            marked += n_missing
        return marked

    def _process_game(
        self,
        game_data: Dict,
        season: Season,
        api_client,
        mapper: TeamMapper,
        refresh: bool,
        dry_run: bool,
        source: str = "ncaa",
    ) -> Dict[str, any]:
        """Process a single game"""
        # Extract basic game info
        game_id = str(game_data.get("id") or game_data.get("gameID"))
        if game_id in EXHIBITION_GAME_IDS:
            logger.info(f"Skipping exhibition game {game_id}")
            return {"created": False, "updated": False, "team_stats": 0}
        home_team_data = game_data.get("home", {})
        away_team_data = game_data.get("away", {})

        home_name = home_team_data.get("name") or home_team_data.get("team", {}).get(
            "displayName"
        )
        away_name = away_team_data.get("name") or away_team_data.get("team", {}).get(
            "displayName"
        )
        home_id = str(
            home_team_data.get("id") or home_team_data.get("team", {}).get("id", "")
        )
        away_id = str(
            away_team_data.get("id") or away_team_data.get("team", {}).get("id", "")
        )

        # Map teams
        home_team = self._map_team(mapper, home_name, home_id, dry_run)
        away_team = self._map_team(mapper, away_name, away_id, dry_run)

        if not home_team or not away_team:
            logger.warning(f"Skipping game {game_id}: Unable to map teams")
            return {
                "created": False,
                "updated": False,
                "team_stats": 0,
            }

        # Check if game exists
        existing_game = Game.objects.filter(source_game_id=game_id).first()

        if existing_game and not refresh:
            # Smart skip: only skip if game is already final. This allows in-progress and scheduled
            # games to be updated on subsequent runs. A recent final is skipped only while the
            # scoreboard still agrees with it (same teams on the same sides, same score), so a final
            # the source has since corrected (a swapped side, a score posted before overtime) is
            # re-processed. Older finals are left alone (hand-corrected games, data_fixes/); use
            # --refresh to re-fetch them.
            recent = existing_game.game_date >= date.today() - timedelta(days=RECHECK_FINAL_DAYS)
            if existing_game.status == "final" and not (
                recent and not self._matches_scoreboard(existing_game, home_team, away_team, game_data)
            ):
                return {
                    "created": False,
                    "updated": False,
                    "team_stats": 0,
                }
            # Game exists but isn't final - re-process it to get updated data

        if dry_run:
            self.stdout.write(f"    [DRY RUN] Would process: {away_name} @ {home_name}")
            return {
                "created": True,
                "updated": False,
                "team_stats": 2,
            }

        # Fetch full game details (box scores) -- only for games that have been played.
        # A scheduled game has no box score: the API answers 428 and the client retries each such
        # request for about a minute. The daily window includes today, whose games have not been
        # played when the job runs, so fetching them cost ~1 minute per game (150+ games = hours).
        # The scoreboard row alone is enough to create/update the scheduled game.
        if game_data.get("status") in NO_BOXSCORE_STATUSES:
            full_game_data = game_data
        else:
            try:
                game_details = api_client.get_game_details(game_id)
                # Merge carefully - preserve scores from scoreboard, add stats from details
                full_game_data = {**game_data}
                if "home" in game_details and "stats" in game_details["home"]:
                    full_game_data["home"]["stats"] = game_details["home"]["stats"]
                if "away" in game_details and "stats" in game_details["away"]:
                    full_game_data["away"]["stats"] = game_details["away"]["stats"]
                if "scoringPlays" in game_details:
                    full_game_data["scoringPlays"] = game_details["scoringPlays"]
            except (TimeoutError, ConnectionError) as e:
                # Network/timeout errors - log and continue with scoreboard data only
                logger.warning(f"Timeout fetching details for game {game_id}: {e}")
                self.stdout.write(
                    self.style.WARNING(
                        f"      ⏱ Timeout for game {game_id}, using scoreboard data only"
                    )
                )
                full_game_data = game_data
            except requests.exceptions.Timeout as e:
                # Explicit timeout from requests library
                logger.warning(f"Requests timeout for game {game_id}: {e}")
                self.stdout.write(
                    self.style.WARNING(
                        f"      ⏱ Timeout for game {game_id}, using scoreboard data only"
                    )
                )
                full_game_data = game_data
            except requests.exceptions.RequestException as e:
                # Other requests errors
                logger.warning(f"Request error for game {game_id}: {e}")
                self.stdout.write(
                    self.style.WARNING(
                        f"      ⚠ Network error for game {game_id}, using scoreboard data only"
                    )
                )
                full_game_data = game_data
            except NCAAAPIError as e:
                # NCAA API specific errors (data not available, etc.)
                logger.warning(f"NCAA API error for game {game_id}: {e}")
                self.stdout.write(
                    self.style.WARNING(
                        f"      ⚠ Data unavailable for game {game_id}, using scoreboard data only"
                    )
                )
                full_game_data = game_data
            except Exception as e:
                # If details unavailable for any other reason, store what we have from scoreboard
                logger.warning(f"Could not fetch details for game {game_id}: {e}")
                full_game_data = game_data

        # Parse game metadata
        game_obj = self._upsert_game(
            game_id=game_id,
            game_data=full_game_data,
            season=season,
            home_team=home_team,
            away_team=away_team,
            source=source,
        )

        # Skip stat extraction without final scores, and for canceled / postponed games: there is no
        # box, and extraction would delete the rows already stored
        if (game_obj.status in NOT_PLAYED_STATUSES
                or game_obj.home_score is None or game_obj.away_score is None):
            logger.info(f"Skipping stats for incomplete game: {game_id}")
            # The game row was still written (created or updated from the scoreboard): count it so,
            # not as skipped (the summary counted every re-listed scheduled game as "Skipped")
            return {
                "created": existing_game is None,
                "updated": existing_game is not None,
                "team_stats": 0,
            }

        # Extract and store team stats
        team_stats_count = self._extract_team_stats(
            game=game_obj,
            game_data=full_game_data,
        )

        is_new = existing_game is None

        return {
            "created": is_new,
            "updated": not is_new,
            "team_stats": team_stats_count,
        }

    def _map_team(
        self, mapper: TeamMapper, team_name: str, team_id: str, dry_run: bool
    ) -> Optional[Team]:
        """Map external team to canonical Team"""
        # Filter out known non-D1 schools
        non_d1_indicators = ["NAIA", "NCAA D2", "NCAA DIII"]
        if team_name and any(
            indicator.lower() in team_name.lower() for indicator in non_d1_indicators
        ):
            if not dry_run:
                print(f"Filtering out non-D1 school: '{team_name}'")
            return None

        # Check if already mapped. Not for the NCAA source: its team ids are per game and per side
        # ("<gameID>_home"), so a cached id names whichever team held that side when the game was
        # first seen. The NCAA API swaps home/away on some neutral-site games between the scheduled
        # and the final listing; trusting the cached id then put each team on the other's side and
        # gave the loser the winner's score (Kansas-Kentucky, 2026-11-10). Map NCAA games by name.
        if mapper.source != "ncaa":
            existing = mapper.get_team_by_external_id(team_id)
            if existing:
                return existing

        # Create new mapping (allow non-D1 teams to be created as opponents)
        mapping = mapper.map_and_save(
            external_name=team_name,
            external_id=team_id,
            dry_run=dry_run,
            allow_non_d1=True,  # Allow creating non-D1 teams for opponents
        )

        return mapping.team if mapping else None

    def _upsert_game(
        self,
        game_id: str,
        game_data: Dict,
        season: Season,
        home_team: Team,
        away_team: Team,
        source: str = "ncaa",
    ) -> Game:
        """Create or update Game record"""
        # Parse game data
        status_map = {
            "final": "final",
            "completed": "final",
            "in_progress": "in_progress",
            "in progress": "in_progress",
            "scheduled": "scheduled",
            "postponed": "postponed",
            "canceled": "canceled",
        }

        # Handle both string status (NCAA normalized) and nested object (ESPN)
        status_raw = game_data.get("status", "scheduled")
        if isinstance(status_raw, dict):
            status_str = espn_game_status(status_raw)
        else:
            status_str = status_raw.lower() if status_raw else "scheduled"

        status = status_map.get(status_str, "scheduled")

        # Parse game date (handle multiple formats)
        game_date_str = (
            game_data.get("date")
            or game_data.get("gameDate")
            or game_data.get("startDate")
        )
        if game_date_str:
            try:
                # Try MM/DD/YYYY format (NCAA with slashes)
                if "/" in game_date_str:
                    game_date = datetime.strptime(game_date_str, "%m/%d/%Y").date()
                # ISO timestamp (ESPN, UTC): game_date is the US Eastern date of tip-off, so a 9 PM ET
                # tip (01:00Z) stays on its Eastern day. Until 2026-12-03 this took the UTC date.
                elif "T" in game_date_str or "Z" in game_date_str:
                    game_date = eastern_date(datetime.fromisoformat(
                        game_date_str.replace("Z", "+00:00")
                    ))
                # Try YYYY-MM-DD
                elif game_date_str[4:5] == "-":
                    game_date = datetime.strptime(game_date_str, "%Y-%m-%d").date()
                # Try MM-DD-YYYY (NCAA historical API returns dashes not slashes)
                else:
                    game_date = datetime.strptime(game_date_str, "%m-%d-%Y").date()
            except Exception as e:
                logger.warning(f"Could not parse date '{game_date_str}': {e}")
                game_date = date.today()
        else:
            game_date = date.today()

        home_score = self._parse_score(game_data.get("home", {}).get("score"))
        away_score = self._parse_score(game_data.get("away", {}).get("score"))

        # A basketball game cannot end tied. The NCAA scoreboard has marked a game final at the end of
        # regulation before overtime was played (Northwestern St. @ Little Rock, 2026-11-14: stored 70-70,
        # final 83-84); stored as final, the smart skip never fetched it again. Keep it in progress so the
        # next run re-fetches it. 0-0 "finals" are a known placeholder (excluded downstream), left as is.
        if status == "final" and home_score is not None and home_score == away_score and home_score > 0:
            logger.warning(
                f"Game {game_id}: source says final but the score is tied {home_score}-{away_score}; "
                f"storing as in_progress until the source posts a final score"
            )
            status = "in_progress"

        neutral = game_data.get("neutralSite", False) or game_data.get(
            "neutral_site", False
        )

        defaults = {
            "season_year": season.year,
            "game_date": game_date,
            "home_team": home_team,
            "away_team": away_team,
            "status": status,
            "home_score": home_score,
            "away_score": away_score,
            "source": source,
            "raw_json": game_data,
        }
        # The NCAA scoreboard has no neutral-site field (the client always says False); neutral_site
        # comes from ESPN (backfill_neutral_flags, a step of update_ncaa_teams). Set it only when the
        # game is created, so re-processing a game (scheduled -> final) never clears ESPN's flag.
        create_defaults = None
        if source == "ncaa":
            create_defaults = {**defaults, "neutral_site": neutral}
        else:
            defaults["neutral_site"] = neutral

        # Upsert
        game, created = Game.objects.update_or_create(
            source_game_id=game_id,
            defaults=defaults,
            create_defaults=create_defaults,
        )

        return game

    @staticmethod
    def _parse_score(value) -> Optional[int]:
        """Scoreboard score as int; None when missing or blank."""
        if value in (None, "", " "):
            return None
        try:
            return int(value)
        except (ValueError, TypeError):
            return None

    def _matches_scoreboard(self, game: Game, home_team: Team, away_team: Team, game_data: Dict) -> bool:
        """True when a stored game still agrees with its scoreboard row: same teams on the same sides and,
        when the scoreboard has both scores, the same score."""
        if game.home_team_id != home_team.id or game.away_team_id != away_team.id:
            return False
        home_score = self._parse_score(game_data.get("home", {}).get("score"))
        away_score = self._parse_score(game_data.get("away", {}).get("score"))
        if home_score is None or away_score is None:
            return True
        return (game.home_score, game.away_score) == (home_score, away_score)

    def _extract_team_stats(self, game: Game, game_data: Dict) -> int:
        """Extract and store TeamGameStats for both teams"""
        # Delete existing stats if re-processing
        TeamGameStats.objects.filter(game=game).delete()

        # Extract stats from merged game data
        # Check if we have detailed stats from get_game_details()
        home_stats = game_data.get("home", {}).get("stats", {})
        away_stats = game_data.get("away", {}).get("stats", {})

        # If no stats, skip (game might not have box score yet)
        if not home_stats and not away_stats:
            return 0

        stats_created = 0

        for team_data, team, opponent, location in [
            (
                home_stats,
                game.home_team,
                game.away_team,
                "H" if not game.neutral_site else "N",
            ),
            (
                away_stats,
                game.away_team,
                game.home_team,
                "A" if not game.neutral_site else "N",
            ),
        ]:
            if not team_data:
                continue

            TeamGameStats.objects.create(
                game=game,
                team=team,
                opponent=opponent,
                home_away=location,
                pts=self._safe_int(team_data.get("points", 0)),
                fgm=self._safe_int(team_data.get("fieldGoalsMade", 0)),
                fga=self._safe_int(team_data.get("fieldGoalsAttempted", 0)),
                fg3m=self._safe_int(team_data.get("threePointFieldGoalsMade", 0)),
                fg3a=self._safe_int(team_data.get("threePointFieldGoalsAttempted", 0)),
                ftm=self._safe_int(team_data.get("freeThrowsMade", 0)),
                fta=self._safe_int(team_data.get("freeThrowsAttempted", 0)),
                oreb=self._safe_int(team_data.get("offensiveRebounds", 0)),
                dreb=self._safe_int(team_data.get("defensiveRebounds", 0)),
                reb=self._safe_int(team_data.get("totalRebounds", 0)),
                ast=self._safe_int(team_data.get("assists", 0)),
                stl=self._safe_int(team_data.get("steals", 0)),
                blk=self._safe_int(team_data.get("blocks", 0)),
                tov=self._safe_int(team_data.get("turnovers", 0)),
                pf=self._safe_int(team_data.get("fouls", 0)),
                raw_json=team_data,
            )
            stats_created += 1

        return stats_created

    @staticmethod
    def _safe_int(value, default=0) -> int:
        """Safely convert value to int"""
        try:
            return int(value) if value is not None else default
        except (ValueError, TypeError):
            return default

    def _print_summary(self, stats: Dict[str, int]):
        """Print ingestion summary"""
        summary_lines = [
            f"\n[3/3] Ingestion Complete!\n",
            f"{'='*60}\n",
            f"SUMMARY\n",
            f"{'='*60}\n",
            f"Dates Processed:      {stats['dates_processed']}\n",
            f"Games Found:          {stats['games_found']}\n",
        ]

        # Show jobs queued if in parallel mode
        if stats.get("jobs_queued", 0) > 0:
            summary_lines.append(f"Games Queued:         {stats['jobs_queued']}\n")
            summary_lines.append(f"(Waiting for workers to process...)\n")
        else:
            summary_lines.extend(
                [
                    f"Games Created:        {stats['games_created']}\n",
                    f"Games Updated:        {stats['games_updated']}\n",
                    f"Games Skipped:        {stats['games_skipped']}  (already final, exhibition, or teams not mapped)\n",
                    f"Games Unlisted:       {stats.get('games_unlisted', 0)}  (scheduled, dropped off the scoreboard: canceled)\n",
                    f"Team Stats Created:   {stats['team_stats_created']}\n",
                ]
            )

        summary_lines.extend(
            [f"Errors:               {stats['errors']}\n", f"{'='*60}\n"]
        )

        self.stdout.write(self.style.SUCCESS("".join(summary_lines)))
