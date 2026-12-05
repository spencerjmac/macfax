"""
Management command: render_power30
One 1080x1350 slide of the stored Power 30 for a Sunday: a 5x6 grid of team tiles.

Usage (laptop only; needs playwright in the venv and Google Chrome or playwright's Chromium):
    python manage.py render_power30 --as-of 2026-11-29 --out ~/macfax-runs/s1

Rankings come from GET /api/ncaa/power30/ through Django's test client. Logos are cached in
tools/assets/logos/<espn_id>.png and team colours in tools/assets/team_colors.json; anything missing is
fetched from ESPN once (commit the new files). Nothing is invented: a team without an ESPN id, a logo or a
colour stops the render and is listed.

Writes <out>/power30_<date>.html and <out>/power30_<date>.png (tools/export_slides.py does the export).
Self-checks: 30 tiles, ranks 1-30 once each, every logo and the font load, no text besides title, date and
ranks, and the served as-of date equals --as-of.
"""

import asyncio
import base64
import io
import json
import shutil
import sys
from datetime import date
from pathlib import Path

import numpy as np
import requests
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.test import Client
from PIL import Image

from ncaa.models import TeamExternalId

ROOT = Path(settings.BASE_DIR).parent
TOOLS = ROOT / "tools"
LOGO_DIR = TOOLS / "assets" / "logos"
COLORS_FILE = TOOLS / "assets" / "team_colors.json"
FONT_FILE = TOOLS / "assets" / "fonts" / "Oswald.ttf"
BRAND_LOGO = ROOT / "web" / "public" / "brand" / "macfax-logo-v4.png"

LOGO_URL = "https://a.espncdn.com/i/teamlogos/ncaa/500/{}.png"
TEAM_URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/teams/{}"

SIZE = 30
UP_COLOR, DOWN_COLOR = "#2dd4bf", "#c25b5b"
# A logo "shows up" on a colour when at least this share of its opaque pixels differs clearly from it.
MIN_VISIBLE, MIN_DELTA_E = 0.5, 30.0


def season_of(as_of: date) -> int:
    return as_of.year + 1 if as_of.month >= 7 else as_of.year


def movement(rank: int, prev_rank, has_previous: bool) -> str:
    """'up', 'down' or '' (unchanged, or no earlier ranking at all). New to the 30 is 'up'."""
    if not has_previous:
        return ""
    if prev_rank is None or prev_rank > SIZE or prev_rank > rank:
        return "up"
    return "down" if prev_rank < rank else ""


def _lab(rgb: np.ndarray) -> np.ndarray:
    c = rgb / 255.0
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    m = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
    xyz = c @ m.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], axis=-1)


def visible_share(logo: Image.Image, hex_color: str) -> float:
    px = np.asarray(logo.convert("RGBA").resize((200, 200)), dtype=float)
    opaque = px[..., :3][px[..., 3] > 128]
    if not len(opaque):
        return 0.0
    bg = np.array([int(hex_color[i:i + 2], 16) for i in (0, 2, 4)], dtype=float)
    delta = np.linalg.norm(_lab(opaque) - _lab(bg), axis=-1)
    return float((delta > MIN_DELTA_E).mean())


def pick_background(logo: Image.Image, color: str, alternate) -> tuple:
    """(hex, 'color' | 'alternate', visible share). The alternate only when the team colour hides the logo."""
    primary = visible_share(logo, color)
    if primary >= MIN_VISIBLE or not alternate:
        return color, "color", primary
    second = visible_share(logo, alternate)
    return (alternate, "alternate", second) if second > primary else (color, "color", primary)


def _data_uri(data: bytes, mime: str = "image/png") -> str:
    return f"data:{mime};base64,{base64.b64encode(data).decode()}"


def _arrow(direction: str) -> str:
    if not direction:
        return ""
    points, fill = ("12,4 21,19 3,19", UP_COLOR) if direction == "up" else ("3,5 21,5 12,20", DOWN_COLOR)
    return (f'<span class="chip move" data-move="{direction}"><svg viewBox="0 0 24 24">'
            f'<polygon points="{points}" fill="{fill}"/></svg></span>')


def build_html(tiles: list, as_of: date, brand_png: bytes, font_ttf: bytes) -> str:
    """tiles: dicts with rank, move, bg (hex without '#'), logo (PNG bytes)."""
    cells = "\n".join(
        f'<div class="tile" data-rank="{t["rank"]}" style="background:#{t["bg"]}">'
        f'<span class="chip rank">{t["rank"]}</span>{_arrow(t["move"])}'
        f'<img class="logo" src="{_data_uri(t["logo"])}" alt=""></div>'
        for t in tiles)
    through = f"through {as_of:%B} {as_of.day}, {as_of.year}"
    return f"""<!DOCTYPE html>
<!-- slides: .slide -->
<html><head><meta charset="utf-8"><style>
@font-face {{ font-family: 'OswaldLocal'; font-weight: 200 700;
  src: url({_data_uri(font_ttf, "font/ttf")}) format('truetype'); }}
* {{ margin: 0; padding: 0; box-sizing: border-box; }}
body {{ background: #000; }}
.slide {{ position: relative; width: 1080px; height: 1350px; overflow: hidden; background: #000;
  font-family: 'OswaldLocal'; color: #fff; }}
.brand {{ position: absolute; top: 36px; left: 40px; width: 96px; }}
h1 {{ position: absolute; top: 30px; width: 100%; text-align: center; font-size: 96px; line-height: 1.15;
  font-weight: 700; letter-spacing: 4px; }}
.through {{ position: absolute; top: 146px; width: 100%; text-align: center; font-size: 26px; font-weight: 300;
  letter-spacing: 2px; color: #9aa0a6; }}
.grid {{ position: absolute; top: 204px; left: 80px; display: grid; grid-template-columns: repeat(5, 176px);
  grid-auto-rows: 176px; gap: 10px; }}
.tile {{ position: relative; border-radius: 10px; box-shadow: inset 0 0 0 1px rgba(255,255,255,0.16); }}
.logo {{ position: absolute; left: 28px; top: 32px; width: 120px; height: 120px; object-fit: contain; }}
.chip {{ position: absolute; top: 8px; height: 30px; min-width: 30px; border-radius: 6px; z-index: 1;
  background: rgba(0,0,0,0.72); display: flex; align-items: center; justify-content: center; }}
.rank {{ left: 8px; padding: 0 6px; font-size: 20px; font-weight: 500; }}
.move {{ right: 8px; }}
.move svg {{ width: 20px; height: 20px; }}
</style></head><body>
<div class="slide" data-as-of="{as_of.isoformat()}">
<img class="brand" src="{_data_uri(brand_png)}" alt="">
<h1>POWER 30</h1>
<div class="through">{through}</div>
<div class="grid">
{cells}
</div>
</div>
</body></html>
"""


async def check_page(html_path: Path) -> dict:
    """What the browser actually loaded."""
    from playwright.async_api import async_playwright

    export_slides = _export_slides()
    async with async_playwright() as p:
        browser = await export_slides.launch(p)
        page = await browser.new_page(viewport={"width": 1080, "height": 1350})
        await page.goto(html_path.resolve().as_uri(), wait_until="networkidle")
        found = await page.evaluate("""async () => {
          await document.fonts.ready;
          const images = [...document.querySelectorAll('img')];
          await Promise.all(images.map(i => i.decode().catch(() => null)));
          return {
            tiles: document.querySelectorAll('.tile').length,
            ranks: [...document.querySelectorAll('.tile')].map(t => Number(t.dataset.rank)),
            broken: images.filter(i => !(i.complete && i.naturalWidth > 0)).length,
            logos: document.querySelectorAll('.tile img.logo').length,
            font: [...document.fonts].some(f => f.family.includes('OswaldLocal') && f.status === 'loaded'),
            asOf: document.querySelector('.slide').dataset.asOf,
            text: document.body.innerText.split(/\\s+/).filter(Boolean),
          };
        }""")
        await browser.close()
    return found


def check_result(found: dict, as_of: date) -> list:
    """Failed self-checks as messages ([] when the slide is good)."""
    bad = []
    expected = list(range(1, SIZE + 1))
    if found["tiles"] != SIZE:
        bad.append(f"{found['tiles']} tiles, expected {SIZE}")
    if found["ranks"] != expected:
        bad.append(f"ranks are not 1..{SIZE} once each, in order: {found['ranks']}")
    if found["logos"] != SIZE or found["broken"]:
        bad.append(f"{found['logos']} logos, {found['broken']} images failed to load")
    if not found["font"]:
        bad.append("Oswald did not load")
    if found["asOf"] != as_of.isoformat():
        bad.append(f"slide is as of {found['asOf']}, --as-of is {as_of}")
    through = ["through", f"{as_of:%B}", f"{as_of.day},", str(as_of.year)]
    wanted = ["POWER", "30", *through, *map(str, expected)]
    if [w.lower() for w in found["text"]] != [w.lower() for w in wanted]:
        bad.append(f"unexpected text on the slide: {found['text']}")
    return bad


def _export_slides():
    if str(TOOLS) not in sys.path:
        sys.path.insert(0, str(TOOLS))
    import export_slides
    return export_slides


class Command(BaseCommand):
    help = "Render the stored Power 30 for a Sunday as a 1080x1350 PNG"

    def add_arguments(self, parser):
        parser.add_argument("--as-of", type=date.fromisoformat, required=True, metavar="YYYY-MM-DD")
        parser.add_argument("--out", type=Path, required=True, help="Output directory")

    def handle(self, *args, **opt):
        as_of, out = opt["as_of"], Path(opt["out"]).expanduser().resolve()
        if as_of.weekday() != 6:
            raise CommandError(f"--as-of {as_of} is a {as_of:%A}; give the Sunday")
        data = self._rankings(as_of)
        tiles, notes = self._tiles(data)
        out.mkdir(parents=True, exist_ok=True)
        html_path = out / f"power30_{as_of}.html"
        html_path.write_text(build_html(tiles, as_of, self._brand(), FONT_FILE.read_bytes()), encoding="utf-8")

        failed = check_result(asyncio.run(check_page(html_path)), as_of)
        if failed:
            raise CommandError("Self-check failed: " + "; ".join(failed))
        asyncio.run(_export_slides().export_format(html_path, "instagram"))
        png = out / f"power30_{as_of}.png"
        export_dir = out / "export-instagram"
        shutil.move(str(export_dir / "slide-01.png"), png)
        export_dir.rmdir()
        with Image.open(png) as im:
            if im.size != (1080, 1350):
                raise CommandError(f"{png} is {im.size}, expected 1080x1350")

        for line in notes:
            self.stdout.write(line)
        self.stdout.write(f"brand logo: {BRAND_LOGO.relative_to(ROOT)}")
        self.stdout.write(f"self-checks passed; wrote {png}")

    def _rankings(self, as_of: date) -> dict:
        response = Client(SERVER_NAME="localhost").get(
            "/api/ncaa/power30/", {"season": season_of(as_of), "date": as_of.isoformat(), "limit": SIZE})
        if response.status_code != 200:
            raise CommandError(f"/api/ncaa/power30/ {response.status_code}: {response.json().get('detail')}")
        data = response.json()
        if data["as_of_date"] != as_of.isoformat():
            raise CommandError(f"API served {data['as_of_date']}, --as-of is {as_of}")
        ranks = [r["rank"] for r in data["rankings"]]
        if ranks != list(range(1, SIZE + 1)):
            raise CommandError(f"API ranks are not 1..{SIZE}: {ranks}")
        return data

    def _brand(self) -> bytes:
        """The site's navigation logo, cropped to its mark."""
        with Image.open(BRAND_LOGO) as im:
            im = im.convert("RGBA")
            box = im.getchannel("A").point(lambda a: 255 if a > 40 else 0).getbbox()
            buf = io.BytesIO()
            im.crop(box).save(buf, "PNG")
        return buf.getvalue()

    def _tiles(self, data: dict) -> tuple:
        rows = data["rankings"]
        espn = dict(TeamExternalId.objects.filter(source="espn", team_id__in=[r["team"]["id"] for r in rows])
                    .values_list("team_id", "external_id"))
        colors = json.loads(COLORS_FILE.read_text()) if COLORS_FILE.exists() else {}
        LOGO_DIR.mkdir(parents=True, exist_ok=True)
        tiles, notes, missing, fetched = [], [], [], False
        for r in rows:
            name, eid = r["team"]["name"], espn.get(r["team"]["id"])
            if not eid:
                missing.append(f"{name}: no ESPN id")
                continue
            logo_path = LOGO_DIR / f"{eid}.png"
            if not logo_path.exists():
                self._fetch_logo(eid, logo_path)
            if eid not in colors:
                found = self._fetch_colors(eid)
                if found:
                    colors[eid] = {"team": r["team"]["slug"], **found}
                    fetched = True
            if not logo_path.exists():
                missing.append(f"{name} (ESPN {eid}): no logo")
            color = colors.get(eid, {}).get("color")
            alternate = colors.get(eid, {}).get("alternateColor")
            if not color:
                missing.append(f"{name} (ESPN {eid}): no colour")
            if not logo_path.exists() or not color:
                continue
            with Image.open(logo_path) as logo:
                bg, which, share = pick_background(logo, color, alternate)
            if which == "alternate":
                notes.append(f"{name}: logo hidden on #{color}, using alternate #{bg}")
            if not alternate:
                notes.append(f"{name}: ESPN has no alternate colour")
            if share < MIN_VISIBLE:
                notes.append(f"{name}: logo is faint on #{bg} ({share:.0%} of it stands out); check by eye")
            tiles.append({"rank": r["rank"], "bg": bg, "logo": logo_path.read_bytes(),
                          "move": movement(r["rank"], r["prev_rank"], data["prev_date"] is not None)})
        if fetched:
            COLORS_FILE.write_text(json.dumps(dict(sorted(colors.items(), key=lambda kv: int(kv[0]))), indent=1) + "\n")
        if missing:
            raise CommandError("Not rendering; missing:\n  " + "\n  ".join(missing))
        return tiles, notes

    def _fetch_logo(self, eid: str, path: Path) -> None:
        response = requests.get(LOGO_URL.format(int(eid)), timeout=30)
        if response.status_code == 200 and response.content.startswith(b"\x89PNG"):
            path.write_bytes(response.content)
            self.stdout.write(f"fetched logo {path.relative_to(ROOT)}")

    def _fetch_colors(self, eid: str):
        response = requests.get(TEAM_URL.format(int(eid)), timeout=30)
        if response.status_code != 200:
            return None
        team = response.json().get("team") or {}
        if not team.get("color"):
            return None
        return {"color": team["color"], "alternateColor": team.get("alternateColor")}
