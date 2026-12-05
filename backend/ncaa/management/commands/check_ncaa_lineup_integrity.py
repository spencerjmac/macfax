"""
Lineup integrity of a season's stints (read-only): team-games where a stint player has no box row, or the valid
5v5 segments hold under half the box-score possessions (ncaa/analytics/player_value/lineup_integrity.py).

    python manage.py check_ncaa_lineup_integrity --season 2026 [--list]
"""
from django.core.management.base import BaseCommand

from ncaa.analytics.player_value.lineup_integrity import integrity_note, lineup_integrity


class Command(BaseCommand):
    help = "Report team-games whose stints can't give 5v5 lineups (read-only)."

    def add_arguments(self, parser):
        parser.add_argument("--season", type=int, required=True)
        parser.add_argument("--list", action="store_true", help="Also list every flagged (game id, team id)")

    def handle(self, *args, **options):
        r = lineup_integrity(options["season"])
        self.stdout.write(f"{options['season']}: {integrity_note(r, top=20)}")
        if options["list"]:
            for g, t in r["flagged_keys"]:
                self.stdout.write(f"  game {g} team {t}")
