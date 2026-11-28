"""
center_ncaa_mpr: final centering pass over NCAA seasons (ncaa/analytics/player_value/bpr/centering.py).

compute_ncaa_bpr already centers the season it computes, last; this command re-centers seasons after a full
recompute (or any manual edit) and prints each field's minutes-weighted D-I mean before and after. Idempotent.

    python manage.py center_ncaa_mpr --season 2026
    python manage.py center_ncaa_mpr --all            # every season with MPR
"""
from django.core.management.base import BaseCommand, CommandError

from ncaa.analytics.player_value.bpr.centering import FIELDS, center_season, season_means


class Command(BaseCommand):
    help = "Center stored NCAA MPR fields on each season's minutes-weighted D-I mean."

    def add_arguments(self, parser):
        parser.add_argument("--season", type=int, action="append", default=None, help="Season year (repeatable)")
        parser.add_argument("--all", action="store_true", help="Every season with MPR")

    def handle(self, *args, **options):
        from ncaa.models import PlayerSeasonStats

        if options["all"]:
            seasons = sorted(set(PlayerSeasonStats.objects.filter(bpr__isnull=False)
                                 .values_list("season__year", flat=True)))
        elif options["season"]:
            seasons = sorted(set(options["season"]))
        else:
            raise CommandError("pass --season YEAR (repeatable) or --all")
        fmt = lambda m: ", ".join(f"{k}={v:+.4f}" for k, v in m.items() if v is not None)  # noqa: E731
        for y in seasons:
            shift = center_season(y)
            after = season_means(y)
            worst = max((abs(v) for v in after.values() if v is not None), default=0.0)
            self.stdout.write(f"{y}: subtracted {fmt(shift) or 'nothing'}")
            self.stdout.write(f"{y}: minutes-weighted D-I means after: max |mean| {worst:.4f} over {len(FIELDS)} fields")
