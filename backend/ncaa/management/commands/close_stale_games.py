"""
Management command: close_stale_games

A game still 'scheduled' more than STALE_DAYS after its date will not be fixed by the nightly ingest, which
only looks back a few days, and a canceled game drops off the NCAA scoreboard. The game's own page still has
its state, so each stale NCAA row follows it:

  cancelled / deleted  -> canceled
  postponed            -> postponed  (a new date comes back through the schedule refresh under the same id)
  final                -> ingested now, with its box score (a result the nightly missed)
  anything else        -> left as it is, and listed

Runs in the nightly (update_ncaa_teams --days).

Usage:
  python manage.py close_stale_games --dry-run
  python manage.py close_stale_games --season 2027
"""

from collections import defaultdict
from datetime import timedelta

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from ncaa.models import Game
from ncaa.seasons import resolve_season_year
from ncaa.utils.game_time import eastern_date
from ncaa.utils.ncaa_api import NCAAAPIClient

STALE_DAYS = 3


def status_for(state: str | None) -> str | None:
    """'canceled', 'postponed' or 'final' for a game page state; None when it settles nothing."""
    state = state or ""
    if "cancel" in state or "delet" in state:
        return "canceled"
    if "postpon" in state:
        return "postponed"
    return "final" if state == "final" else None


class Command(BaseCommand):
    help = "Settle NCAA games still 'scheduled' more than a few days after their date."

    def add_arguments(self, parser):
        parser.add_argument("--season", type=int, default=None, help="Default: the season in play")
        parser.add_argument("--dry-run", action="store_true", help="Report only")

    def handle(self, *args, **opts):
        year = resolve_season_year(opts["season"])
        dry = opts["dry_run"]
        cutoff = eastern_date(timezone.now()) - timedelta(days=STALE_DAYS)
        stale = list(Game.objects.filter(season_year=year, source="ncaa", status="scheduled", game_date__lt=cutoff)
                     .select_related("home_team", "away_team").order_by("game_date", "id"))
        if not stale:
            self.stdout.write(f"No scheduled games dated before {cutoff}")
            return

        client = NCAAAPIClient()
        marked, left, played = 0, 0, defaultdict(list)
        for game in stale:
            state = client.get_game_state(game.source_game_id)
            status = status_for(state)
            action = {None: "left scheduled", "final": "played: ingest"}.get(status, f"-> {status}")
            self.stdout.write(f"  {game.game_date}: {game.away_team} @ {game.home_team} ({game.source_game_id}) "
                              f"page says {state or 'nothing'}: {action}" + (" [dry run]" if dry else ""))
            if status is None:
                left += 1
            elif status == "final":
                played[game.game_date].append(game.source_game_id)
            else:
                marked += 1
                if not dry:
                    Game.objects.filter(pk=game.pk, status="scheduled").update(status=status, updated_at=timezone.now())

        failed = []
        if not dry:
            for day, ids in played.items():
                try:
                    call_command("ingest_gamelogs", season=year, start=day.isoformat(), end=day.isoformat(),
                                 game_ids=",".join(ids), stdout=self.stdout)
                except CommandError as e:
                    failed.append(f"{day}: {e}")
        self.stdout.write(f"Stale games {len(stale)}: marked {marked} | played "
                          f"{sum(map(len, played.values()))} | left {left}" + (" [dry run]" if dry else ""))
        if failed:
            raise CommandError("Could not ingest played games: " + "; ".join(failed))
