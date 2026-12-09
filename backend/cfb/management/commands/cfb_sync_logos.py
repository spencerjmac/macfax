"""
cfb_sync_logos: self-host the logos of a season's FBS teams under backend/static/logos/cfb/<ESPN id>.png.

    python manage.py cfb_sync_logos [--season 2026] [--offline]

Source is render_power30's logo cache (tools/assets/logos/<ESPN id>.png, ESPN's light-background logo; ESPN school
ids are the same across sports). Logos the cache lacks are fetched from ESPN and added to the cache, as the
renderers do; --offline uses the cache only. Each is written downscaled (cfb.logos.LOGO_SIZE). Teams ESPN has no
logo for are listed and stop the command with an error, never skipped silently. Commit what it writes
(backend/static/logos/cfb, tools/assets/logos). Reads the DB, writes files only.
"""

import io

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Max
from PIL import Image

from cfb.logos import LOGO_DIR, LOGO_SIZE, logo_path
from cfb.models import CFBTeamSeason
from ncaa.management.commands.render_power30 import AssetCache


class Command(BaseCommand):
    help = "Write self-hosted FBS team logos for the CFB pages"

    def add_arguments(self, parser):
        parser.add_argument("--season", type=int, default=None, help="default: the latest season with teams")
        parser.add_argument("--offline", action="store_true", help="use the cached logos only")

    def handle(self, *args, **opt):
        season = opt["season"] or CFBTeamSeason.objects.aggregate(m=Max("season"))["m"]
        teams = list(CFBTeamSeason.objects.filter(season=season, level="fbs").select_related("team")
                     .order_by("team__school"))
        if not teams:
            raise CommandError(f"no FBS teams for {season}")
        cache = AssetCache(offline=opt["offline"])
        LOGO_DIR.mkdir(parents=True, exist_ok=True)
        missing, written = [], 0
        for ts in teams:
            team = ts.team
            source = cache.logo(str(team.espn_id), team.slug, "default")
            if source is None:
                missing.append(f"{team.school} (ESPN {team.espn_id})")
                continue
            with Image.open(source) as im:
                im = im.convert("RGBA")
                im.thumbnail((LOGO_SIZE, LOGO_SIZE), Image.LANCZOS)
                buf = io.BytesIO()
                im.save(buf, "PNG", optimize=True)
            path = logo_path(team.espn_id)
            if not path.exists() or path.read_bytes() != buf.getvalue():
                path.write_bytes(buf.getvalue())
                written += 1
        self.stdout.write(cache.report())
        self.stdout.write(f"{season}: {len(teams)} FBS teams, {written} logos written to {LOGO_DIR}")
        if missing:
            raise CommandError("ESPN has no logo for: " + ", ".join(missing))
