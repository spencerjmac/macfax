"""
Management command: refresh_ncaa_schedule

Loads the rest of the season's schedule from the NCAA scoreboard: one request per date from today (Eastern)
through Selection Sunday, no box scores. Runs weekly in the nightly; the nightly's own ingest keeps the week
ahead current in detail (box scores, tip times, neutral and conference flags).

Rows are matched by source_game_id (the NCAA game id):
  * not stored: created as a date-only scheduled row (no tip time, no scores). Not created when either team is
    not already in the database (this command writes no Team or mapping rows; the nightly ingest creates them
    within a week of the game), or when another live row has the same two teams on that date.
  * stored and not played: date, sides and status follow the feed. A moved game loses its tip time.
  * stored final or in progress: never touched.
Scheduled games that dropped off their date's scoreboard are marked canceled, with ingest_gamelogs' guard.

--dry-run does the whole run in a transaction and rolls it back, so its counts are the real ones.

Usage:
  python manage.py refresh_ncaa_schedule --dry-run
  python manage.py refresh_ncaa_schedule --season 2027 --start 2026-12-07 --end 2027-03-14
"""

from collections import Counter
from datetime import date, timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from ncaa.management.commands.ingest_gamelogs import EXHIBITION_GAME_IDS, Command as IngestCommand
from ncaa.models import Game, Season
from ncaa.seasons import resolve_season_year, selection_sunday_for
from ncaa.utils.game_time import eastern_date
from ncaa.utils.ncaa_api import NCAAAPIClient, NCAAAPIError
from ncaa.utils.played_games import NOT_PLAYED_STATUSES
from ncaa.utils.team_mapping import TeamMapper

# Feed statuses this command stores; a final or live game is the nightly ingest's (it needs the box score)
SCHEDULE_STATUSES = ("scheduled",) + NOT_PLAYED_STATUSES
TIME_KEYS = ("startTime", "startTimeEpoch")


def date_only(game_data: dict) -> dict:
    """The scoreboard row without its tip time, so a game weeks away shows a date and no time."""
    raw = {k: v for k, v in (game_data.get("_raw") or {}).items() if k not in TIME_KEYS}
    return {**game_data, "_raw": raw}


class Command(BaseCommand):
    help = "Load the rest of the season's NCAA schedule (dates only, no box scores)."

    def add_arguments(self, parser):
        parser.add_argument("--season", type=int, default=None, help="Default: the season in play")
        parser.add_argument("--start", type=date.fromisoformat, help="First date (default: today, Eastern)")
        parser.add_argument("--end", type=date.fromisoformat, help="Last date (default: Selection Sunday)")
        parser.add_argument("--dry-run", action="store_true", help="Run everything, then roll back")

    def handle(self, *args, **opts):
        year = resolve_season_year(opts["season"])
        season = Season.objects.filter(year=year).first()
        if season is None:
            raise CommandError(f"Season {year} not found")
        start = opts["start"] or eastern_date(timezone.now())
        end = opts["end"] or season.selection_sunday_date or selection_sunday_for(year)
        if start > end:
            self.stdout.write(f"Nothing to load: {start} is after {end}")
            return

        client = NCAAAPIClient()
        listed, failed = {}, []   # date -> its scoreboard rows
        day = start
        while day <= end:
            try:
                games = client.get_scoreboard(day)
                if games:
                    listed[day] = games
            except NCAAAPIError as e:
                failed.append(day)
                self.stdout.write(self.style.WARNING(f"  {day}: scoreboard failed ({e})"))
            day += timedelta(days=1)
        dates = (end - start).days + 1
        if len(failed) == dates:
            raise CommandError(f"NCAA API failed for all {dates} dates in {start}..{end}")

        with transaction.atomic():
            counts, unmapped, clashes = self._apply(season, listed)
            if opts["dry_run"]:
                transaction.set_rollback(True)

        self.stdout.write(
            f"Schedule {start}..{end}: {dates} dates ({len(failed)} failed) | feed games {counts['feed']} | "
            f"created {counts['created']} | updated {counts['updated']} (moved {counts['moved']}) | "
            f"unchanged {counts['unchanged']} | canceled (unlisted) {counts['canceled']} | "
            f"skipped: played or live {counts['played']}, team not in database {counts['unmapped']}, "
            f"same teams same date {counts['clash']}, exhibition {counts['exhibition']}"
        )
        if unmapped:
            self.stdout.write("  Teams not in the database (games): "
                              + ", ".join(f"{n} ({c})" for n, c in unmapped.most_common()))
        for line in clashes:
            self.stdout.write(f"  Same teams same date: {line}")
        if opts["dry_run"]:
            self.stdout.write("[dry-run] rolled back, nothing written")

    def _apply(self, season: Season, listed: dict):
        counts, unmapped, clashes = Counter(), Counter(), []
        # Cancellations first, so a game the feed re-issued under a new id is not blocked by its old row
        ingest = IngestCommand()
        ingest.stdout = self.stdout
        counts["canceled"] = ingest._cancel_unlisted(
            season, {d: {str(g.get("id")) for g in games} for d, games in listed.items()}, dry_run=False)

        mapper = TeamMapper(source="ncaa")
        teams = {}

        def resolve(name):
            if name not in teams:
                teams[name] = mapper.resolve_ncaa_name(name)
            return teams[name]

        for day, games in sorted(listed.items()):
            for data in games:
                counts["feed"] += 1
                game_id = str(data.get("id"))
                if game_id in EXHIBITION_GAME_IDS:
                    counts["exhibition"] += 1
                    continue
                status = data.get("status") or "scheduled"
                if status not in SCHEDULE_STATUSES:
                    counts["played"] += 1
                    continue
                home_name, away_name = (str(data[s].get("name") or "").strip() for s in ("home", "away"))
                home, away = resolve(home_name), resolve(away_name)
                existing = Game.objects.filter(source_game_id=game_id).first()
                if existing:
                    self._update(existing, day, status, home, away, data, counts)
                    continue
                if home is None or away is None:
                    counts["unmapped"] += 1
                    unmapped.update(n for n, t in ((home_name, home), (away_name, away)) if t is None)
                    continue
                other = (Game.objects.filter(season_year=season.year, game_date=day)
                         .filter(Q(home_team=home, away_team=away) | Q(home_team=away, away_team=home))
                         .exclude(status__in=NOT_PLAYED_STATUSES)
                         .values_list("source_game_id", flat=True).first())
                if other:
                    counts["clash"] += 1
                    clashes.append(f"{day} {away.name} @ {home.name}: feed id {game_id}, stored id {other}")
                    continue
                Game.objects.create(
                    source_game_id=game_id, source="ncaa", season_year=season.year, game_date=day,
                    home_team=home, away_team=away, status=status, neutral_site=False,
                    raw_json=date_only(data))
                counts["created"] += 1
        return counts, unmapped, clashes

    def _update(self, game: Game, day: date, status: str, home, away, data: dict, counts: Counter):
        """Follow the feed for a stored game that has not been played."""
        if game.source != "ncaa" or game.status in ("final", "in_progress"):
            counts["unchanged"] += 1
            return
        changed = []
        moved = game.game_date != day
        if moved:
            game.game_date, game.start_time_utc = day, None
            changed += ["game_date", "start_time_utc"]
        if home and away and (game.home_team_id, game.away_team_id) != (home.id, away.id):
            game.home_team, game.away_team = home, away
            changed += ["home_team", "away_team"]
        if game.status != status:
            game.status = status
            changed.append("status")
        if not changed:
            counts["unchanged"] += 1
            return
        game.raw_json = date_only(data) if moved else data
        game.save(update_fields=changed + ["raw_json", "updated_at"])
        counts["updated"] += 1
        counts["moved"] += moved
