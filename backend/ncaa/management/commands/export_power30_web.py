"""
Management command: export_power30_web
Web copies of the Power 30 slide's team tiles, for /ncaa/power-30 (the web build cannot read tools/).

Covers every team cached in tools/assets plus the top 30 of the latest stored run (local database, or
--source prod), fetching and caching from ESPN whatever those teams are missing. Applies render_power30's tile
rules and overrides and writes web/public/power30/<slug>.png (96 px, the chosen logo variant) and
web/src/lib/power30Tiles.json ({slug: {bg, outline}}). Fails, listing the teams, when ESPN has no logo or colour
for one. Commit tools/assets and the web output. Teams not listed fall back to the site's normal logo.

Usage:
    python manage.py export_power30_web [--source prod] [--offline]
"""

import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from PIL import Image

from ncaa.management.commands.render_power30 import (ROOT, AssetCache, espn_ids, fetch_rankings, team_overrides,
                                                     team_tile)

WEB = ROOT / "web"
SIZE_PX = 96


def web_tiles(cache: AssetCache, ranked=()) -> tuple:
    """({slug: (style, logo path)}, [problems]) for the cached teams and the ranked slugs."""
    overrides = team_overrides()
    teams = {entry["team"]: eid for eid, entry in cache.colors.items()}
    missing = []
    local = espn_ids(slug for slug in ranked if slug not in teams)
    for slug in ranked:
        if slug not in teams:
            if slug in local:
                teams[slug] = local[slug][1]
            else:
                missing.append(f"{slug}: no ESPN id in the local database")
    out = {}
    for slug, eid in teams.items():
        try:
            out[slug] = team_tile(cache, eid, slug, overrides.get(slug, {}))
        except LookupError as err:
            missing.append(f"{slug} (ESPN {eid}): ESPN has {err}")
        except ValueError as err:
            missing.append(f"{slug}: {err}")
    return out, missing


class Command(BaseCommand):
    help = "Write the web copies of the Power 30 team tiles"

    def add_arguments(self, parser):
        parser.add_argument("--web-dir", type=Path, default=WEB)
        parser.add_argument("--source", choices=("local", "prod"), default="local",
                            help="Which latest run's top 30 to cover as well (default: local)")
        parser.add_argument("--offline", action="store_true", help="Cached teams only; no requests")

    def handle(self, *args, **opt):
        web = Path(opt["web_dir"])
        public, manifest = web / "public" / "power30", web / "src" / "lib" / "power30Tiles.json"
        cache = AssetCache(offline=bool(opt.get("offline")))
        ranked = [] if cache.offline else self._ranked(opt.get("source") or "local")
        try:
            tiles, missing = web_tiles(cache, ranked)
        finally:
            cache.save()
            self.stdout.write(cache.report())
        if missing:
            raise CommandError("Not exporting; missing:\n  " + "\n  ".join(missing))
        public.mkdir(parents=True, exist_ok=True)
        manifest.parent.mkdir(parents=True, exist_ok=True)
        for slug, (_, logo) in tiles.items():
            with Image.open(logo) as im:
                im = im.convert("RGBA")
                im.thumbnail((SIZE_PX, SIZE_PX), Image.LANCZOS)
                im.save(public / f"{slug}.png", "PNG", optimize=True)
        manifest.write_text(json.dumps({slug: {"bg": s["bg"], "outline": s["outline"]}
                                        for slug, (s, _) in sorted(tiles.items())}, indent=1) + "\n")
        self.stdout.write(f"{len(tiles)} team tiles -> {public} and {manifest}")

    def _ranked(self, source: str) -> list:
        response = fetch_rankings(source)
        if response.status_code == 404:
            self.stdout.write(f"no stored {source} run: cached teams only")
            return []
        if response.status_code != 200:
            raise CommandError(f"{source} /api/ncaa/power30/ {response.status_code}")
        return [r["team"]["slug"] for r in response.json()["rankings"]]
