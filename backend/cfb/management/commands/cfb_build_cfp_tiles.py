"""
cfb_build_cfp_tiles: freeze the team tiles of a season's CFP bracket for the web page, styled like the slides.

    python manage.py cfb_build_cfp_tiles [--season 2026] [--offline]

For each seeded team, render_power30's pick_style chooses the tile colour, the logo variant and whether it needs
a white outline (as cfb_render_cfp does). Writes backend/static/logos/cfb/tiles/<ESPN id>.png (the chosen logo,
downscaled) and cfb/data/cfp/<season>_tiles.json ({id: {bg, outline}}). Commit both. Reads the DB, writes files.
"""

import io
import json

from django.core.management.base import BaseCommand, CommandError
from PIL import Image

from cfb.bracket import seeds_of, tiles_path
from cfb.cfp import load_bracket
from cfb.logos import LOGO_DIR, LOGO_SIZE
from cfb.models import CFBTeam
from ncaa.management.commands.render_power30 import AssetCache, pick_style


class Command(BaseCommand):
    help = "Write the CFP bracket's team tiles (logo variant and colour) for the web page"

    def add_arguments(self, parser):
        parser.add_argument("--season", type=int, default=2026)
        parser.add_argument("--offline", action="store_true", help="use the cached logos only")

    def handle(self, *args, **opt):
        season = opt["season"]
        seeds = seeds_of(load_bracket(season))
        teams = {t.espn_id: t for t in CFBTeam.objects.filter(espn_id__in=seeds.values())}
        cache = AssetCache(offline=opt["offline"])
        out = LOGO_DIR / "tiles"
        out.mkdir(parents=True, exist_ok=True)
        styles = {}
        for tid in sorted(seeds.values()):
            team, eid = teams[tid], str(tid)
            default = cache.logo(eid, team.slug, "default")
            if default is None:
                raise CommandError(f"ESPN has no logo for {team.school} ({eid})")
            dark = cache.logo(eid, team.slug, "dark")
            with Image.open(default) as first:
                style = pick_style(team.color.lstrip("#"), (team.alt_color or "").lstrip("#") or None, first,
                                   Image.open(dark) if dark else None)
            if style is None:
                raise CommandError(f"no usable colour for {team.school}")
            with Image.open(cache.logo(eid, team.slug, style["variant"])) as im:
                im = im.convert("RGBA")
                im.thumbnail((LOGO_SIZE, LOGO_SIZE), Image.LANCZOS)
                buf = io.BytesIO()
                im.save(buf, "PNG", optimize=True)
            (out / f"{tid}.png").write_bytes(buf.getvalue())
            styles[eid] = {"bg": f"#{style['bg'].lstrip('#')}", "outline": style["outline"]}
        tiles_path(season).write_text(json.dumps(styles, indent=1) + "\n")
        self.stdout.write(cache.report())
        self.stdout.write(f"{season}: {len(styles)} tiles written to {out}")
