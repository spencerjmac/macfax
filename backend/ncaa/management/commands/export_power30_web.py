"""
Management command: export_power30_web
Web copies of the Power 30 slide's team tiles, for /ncaa/power-30 (the web build cannot read tools/).

For every team cached in tools/assets, applies render_power30's tile rules and overrides and writes
web/public/power30/<slug>.png (96 px, the chosen logo variant) and web/src/lib/power30Tiles.json
({slug: {bg, outline}}). Run after caching new teams or editing overrides, and commit the output.
Teams not listed fall back to the site's normal logo.

Usage:
    python manage.py export_power30_web
"""

import json
from pathlib import Path

from django.core.management.base import BaseCommand
from PIL import Image

from ncaa.management.commands.render_power30 import (COLORS_FILE, LOGO_DIR, OVERRIDES_FILE, ROOT, apply_override,
                                                     pick_style)

WEB = ROOT / "web"
SIZE_PX = 96


def _cached(eid: str, variant: str):
    path = (LOGO_DIR if variant == "default" else LOGO_DIR / variant) / f"{eid}.png"
    return path if path.exists() else None


def web_tiles() -> dict:
    """{slug: (style, logo path)} for every cached team that has a usable style."""
    colors = json.loads(COLORS_FILE.read_text())
    overrides = json.loads(OVERRIDES_FILE.read_text()) if OVERRIDES_FILE.exists() else {}
    out = {}
    for eid, entry in colors.items():
        slug, override = entry["team"], overrides.get(entry["team"], {})
        default, dark = _cached(eid, "default"), _cached(eid, "dark")
        style = None
        if default:
            with Image.open(default) as first:
                style = pick_style(entry["color"], entry.get("alternateColor"), first,
                                   Image.open(dark) if dark else None)
        if override:
            style = apply_override(style, override)
        logo = _cached(eid, style["variant"]) if style else None
        if logo:
            out[slug] = (style, logo)
    return out


class Command(BaseCommand):
    help = "Write the web copies of the Power 30 team tiles"

    def add_arguments(self, parser):
        parser.add_argument("--web-dir", type=Path, default=WEB)

    def handle(self, *args, **opt):
        web = Path(opt["web_dir"])
        public, manifest = web / "public" / "power30", web / "src" / "lib" / "power30Tiles.json"
        public.mkdir(parents=True, exist_ok=True)
        manifest.parent.mkdir(parents=True, exist_ok=True)
        tiles = web_tiles()
        for slug, (_, logo) in tiles.items():
            with Image.open(logo) as im:
                im = im.convert("RGBA")
                im.thumbnail((SIZE_PX, SIZE_PX), Image.LANCZOS)
                im.save(public / f"{slug}.png", "PNG", optimize=True)
        manifest.write_text(json.dumps({slug: {"bg": s["bg"], "outline": s["outline"]}
                                        for slug, (s, _) in sorted(tiles.items())}, indent=1) + "\n")
        self.stdout.write(f"{len(tiles)} team tiles -> {public} and {manifest}")
