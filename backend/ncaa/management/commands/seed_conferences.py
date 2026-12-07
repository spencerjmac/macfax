"""
Seed the Conference table and assign each TeamSeasonMetrics to its conference.

Conference rows come from the registry in ncaa/conferences.py. A team's conference
for a season comes from that season's data file (ncaa/data/conferences/<season>.csv).
A past season needs its own file; the command refuses without it. The season in play
and later may reuse the newest file. Run after compute_team_metrics --
update_ncaa_teams does this automatically.

Usage:
    python manage.py seed_conferences                 # season in play
    python manage.py seed_conferences --season 2027
    python manage.py seed_conferences --season 2027 --dry-run
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from ncaa.conferences import CONFERENCES, ConferenceDataError, seeding_map
from ncaa.models import Conference, Season, Team, TeamSeasonMetrics
from ncaa.seasons import resolve_season_year, season_in_play
from ncaa.utils.d1 import d1_q


class Command(BaseCommand):
    help = "Seed Conference table and set TeamSeasonMetrics.conference for a season"

    def add_arguments(self, parser):
        parser.add_argument(
            "--season",
            type=int,
            default=None,
            help="Season year (e.g. 2027 for 2026-27) (default: the season in play)",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Report the changes, then roll them back",
        )

    def handle(self, *args, **options):
        season_year = resolve_season_year(options["season"])
        dry_run = options["dry_run"]

        try:
            season = Season.objects.get(year=season_year)
        except Season.DoesNotExist:
            self.stderr.write(self.style.ERROR(f"Season {season_year} not found."))
            return

        try:
            file_year, by_slug = seeding_map(season_year, season_in_play())
        except ConferenceDataError as exc:
            raise CommandError(str(exc))
        self.stdout.write(f"Season {season_year}: conference source = {file_year}.csv")

        metrics_qs = TeamSeasonMetrics.objects.filter(season=season).select_related("team", "conference")

        with transaction.atomic():
            created = 0
            conf_by_code: dict[str, Conference] = {}
            for c in CONFERENCES:
                conf, was_created = Conference.objects.get_or_create(code=c.code, defaults={"name": c.name})
                conf_by_code[c.code] = conf
                created += was_created
            self.stdout.write(
                self.style.SUCCESS(f"Conferences: {created} created, {Conference.objects.count()} total")
            )

            relabelled = filled = unchanged = 0
            unknown: list[str] = []
            for metrics in metrics_qs:
                conf = conf_by_code.get(by_slug.get(metrics.team.slug))
                if conf is None:
                    unknown.append(metrics.team.slug)
                    continue
                if metrics.conference_id == conf.id:
                    unchanged += 1
                    continue
                if metrics.conference_id is None:
                    filled += 1
                else:
                    relabelled += 1
                metrics.conference = conf
                metrics.save(update_fields=["conference"])

            self.stdout.write(
                self.style.SUCCESS(
                    f"TeamSeasonMetrics: {relabelled + filled} updated "
                    f"({relabelled} relabelled, {filled} blanks filled), {unchanged} already correct"
                )
            )
            if unknown:
                self.stdout.write(
                    self.style.WARNING(
                        f"{len(unknown)} team(s) not in {file_year}.csv, left as they are: {sorted(unknown)}"
                    )
                )
            if dry_run:
                transaction.set_rollback(True)

        self._report_coverage(season_year, by_slug)
        self.stdout.write(self.style.SUCCESS("[DRY RUN] nothing saved." if dry_run else "Done."))

    def _report_coverage(self, season_year: int, by_slug: dict[str, str]):
        """Flag mismatches between the season's data file and the teams in the DB."""
        db_slugs = set(Team.objects.filter(d1_q(season_year, "")).values_list("slug", flat=True))
        in_file_not_db = sorted(set(by_slug) - set(Team.objects.values_list("slug", flat=True)))
        d1_not_in_file = sorted(db_slugs - set(by_slug))
        if in_file_not_db:
            self.stdout.write(
                self.style.WARNING(
                    f"In the data file but no Team in the DB (run ensure_ncaa_teams / add to "
                    f"mappings/ncaa_team_name_mappings.yml): {in_file_not_db}"
                )
            )
        if d1_not_in_file:
            self.stdout.write(f"D1 teams in the DB not in the data file (no {season_year} conference): {d1_not_in_file}")
