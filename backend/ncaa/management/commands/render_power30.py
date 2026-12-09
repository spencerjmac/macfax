"""
Management command: render_power30
One 1080x1350 slide of the stored Power 30 for a Sunday: a 5x6 grid of team tiles.

Usage (laptop only; needs backend/requirements-dev.txt and Google Chrome or playwright's Chromium):
    python manage.py render_power30 --as-of 2026-11-29 --out ~/macfax-runs/s1 [--source prod] [--no-movement]
        [--with-proof]

Rankings come from GET /api/ncaa/power30/: the local database through Django's test client (default), or
https://macfax.org with --source prod. ESPN ids always come from the local database, matched by team slug.
Logos are cached in tools/assets/logos/ (dark/ and white/ for the variants) and team colours in
tools/assets/team_colors.json; anything missing is fetched from ESPN and cached, and the newly cached teams are
listed (commit them). --no-movement draws no up/down arrows (a launch slide); without it, arrows show moves since the
previous stored date. Nothing is invented: a team without an ESPN id, or one ESPN has no logo or usable colour
for, stops the render and is listed. A failed request is an error of its own, never read as "ESPN has none".

Tile colour: the team's main colour. If the logo does not stand out on it, ESPN's dark-background logo; if
that does not either, a 2px white outline. The alternate colour only when the main colour cannot be used
(near-white), and no tile is ever white or near-white. Tiles darker than #1a1a1a are drawn #1c1c1c with a
border. tools/assets/power30_overrides.json hand-picks per team slug any of "color", "logo" (default / dark /
white) and "outline" (true / false); what an entry leaves out follows the rules above, except that picking a
colour or logo also turns the outline off unless the entry asks for it.

Writes <out>/power30_<date>.html and <out>/power30_<date>.png (tools/export_slides.py does the export).
Self-checks: 30 tiles, ranks 1-30 once each, every logo and the font load, no text besides title, date and
ranks, and the served as-of date equals --as-of.

--with-proof adds slide 2, <out>/power30_<date>_proof.html / .png: "HOW WE KNOW", one line, two stat bars
(MacFax teal, AP poll grey, bar length = share of 100%) and one footer line. Its numbers come only from
tools/assets/power30_proof.json (validated; MacFax must beat AP or the slide is refused). Self-checks: only
that text, the font and logo load, bar lengths match the numbers, nothing leaves the slide.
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
OVERRIDES_FILE = TOOLS / "assets" / "power30_overrides.json"
PROOF_FILE = TOOLS / "assets" / "power30_proof.json"
FONT_FILE = TOOLS / "assets" / "fonts" / "Oswald.ttf"
BRAND_LOGO = ROOT / "web" / "public" / "brand" / "macfax-logo-v4.png"

LOGO_URL = "https://a.espncdn.com/i/teamlogos/ncaa/500/{}.png"
DARK_LOGO_URL = "https://a.espncdn.com/i/teamlogos/ncaa/500-dark/{}.png"
TEAM_URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/teams/{}"
PROD_URL = "https://macfax.org/api/ncaa/power30/"
VARIANTS = ("default", "dark", "white")

SIZE = 30
UP_COLOR, DOWN_COLOR = "#2dd4bf", "#e5484d"
MACFAX_BAR, AP_BAR = "#2dd4bf", "#9aa0a6"          # the proof slide's bars: teal and grey
# A logo "shows up" on a colour when at least this share of its opaque pixels differs clearly from it.
MIN_VISIBLE, MIN_DELTA_E = 0.5, 30.0
BLACK_BELOW, BLACK_TILE = "1a1a1a", "1c1c1c"
NEAR_WHITE_L, NEAR_WHITE_CHROMA = 88.0, 15.0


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


def apply_override(auto, override: dict) -> dict:
    """The automatic style (None when there is none) with a hand-picked entry applied; ValueError if unusable."""
    unknown = set(override) - {"color", "logo", "outline"}
    style = dict(auto or {})
    if "color" in override:
        style["bg"] = tile_color(override["color"])
    if "logo" in override:
        style["variant"] = override["logo"]
    if "color" in override or "logo" in override:
        style["outline"] = False
    if "outline" in override:
        style["outline"] = bool(override["outline"])
    if unknown or not {"bg", "variant", "outline"} <= set(style) or style["variant"] not in VARIANTS \
            or near_white(style["bg"]):
        raise ValueError(f"bad override {override}")
    return style


def _hex_lab(hex_color: str) -> np.ndarray:
    return _lab(np.array([int(hex_color[i:i + 2], 16) for i in (0, 2, 4)], dtype=float))


def visible_share(logo: Image.Image, hex_color: str) -> float:
    px = np.asarray(logo.convert("RGBA").resize((200, 200)), dtype=float)
    opaque = px[..., :3][px[..., 3] > 128]
    if not len(opaque):
        return 0.0
    delta = np.linalg.norm(_lab(opaque) - _hex_lab(hex_color), axis=-1)
    return float((delta > MIN_DELTA_E).mean())


def near_white(hex_color: str) -> bool:
    lightness, a, b = _hex_lab(hex_color)
    return bool(lightness >= NEAR_WHITE_L and np.hypot(a, b) <= NEAR_WHITE_CHROMA)


def tile_color(hex_color: str) -> str:
    """Near-black colours (every channel below #1a1a1a's) would vanish into the black slide: draw them #1c1c1c.
    By channel, not brightness, so a deep navy keeps its colour."""
    channels = [int(hex_color[i:i + 2], 16) for i in (0, 2, 4)]
    return BLACK_TILE if max(channels) < int(BLACK_BELOW[:2], 16) else hex_color.lower()


def pick_style(color: str, alternate, default: Image.Image, dark) -> dict:
    """{bg, variant, outline, alternate} for a team, or None when neither colour can be used.

    Main colour with the default logo, else the dark-background logo, else whichever of the two stands out
    more with a white outline. The alternate colour only when the main one is near-white."""
    for hex_color, is_alternate in ((color, False), (alternate, True)):
        if not hex_color or near_white(hex_color):
            continue
        bg = tile_color(hex_color)
        shares = {"default": visible_share(default, bg)}
        if dark is not None:
            shares["dark"] = visible_share(dark, bg)
        variant = next((v for v, share in shares.items() if share >= MIN_VISIBLE), None)
        outline = variant is None
        if outline:
            variant = max(reversed(list(shares)), key=shares.get)
        return {"bg": bg, "variant": variant, "outline": outline, "alternate": is_alternate}
    return None


def _get(url: str):
    """An ESPN response, None for 404; any other failure stops the command."""
    try:
        response = requests.get(url, timeout=60)
    except requests.RequestException as err:
        raise CommandError(f"ESPN request failed ({url}): {err}")
    if response.status_code == 404:
        return None
    if response.status_code != 200:
        raise CommandError(f"ESPN returned {response.status_code} for {url}")
    return response


class AssetCache:
    """tools/assets: logos and team colours, fetched from ESPN when missing (offline=True: cached only)."""

    def __init__(self, offline: bool = False):
        self.offline = offline
        self.colors = json.loads(COLORS_FILE.read_text()) if COLORS_FILE.exists() else {}
        self.new = {}          # eid -> slug: teams that gained a logo or colours
        self._teams = {}
        self._new_colors = False

    def _team(self, eid: str) -> dict:
        if eid not in self._teams:
            response = _get(TEAM_URL.format(int(eid)))
            self._teams[eid] = (response.json().get("team") or {}) if response else {}
        return self._teams[eid]

    def color_entry(self, eid: str, slug: str) -> dict:
        """{team, color, alternateColor}; {} when ESPN has no colour."""
        if eid not in self.colors and not self.offline:
            team = self._team(eid)
            if team.get("color"):
                self.colors[eid] = {"team": slug, "color": team["color"],
                                    "alternateColor": team.get("alternateColor")}
                self.new[eid], self._new_colors = slug, True
        return self.colors.get(eid, {})

    def logo(self, eid: str, slug: str, variant: str):
        """Cached logo path for a variant, fetching it when absent; None when ESPN has none."""
        folder = LOGO_DIR if variant == "default" else LOGO_DIR / variant
        path = folder / f"{eid}.png"
        if path.exists():
            return path
        if self.offline:
            return None
        if variant == "white":
            url = next((l.get("href", "") for l in self._team(eid).get("logos", [])
                        if "primary_logo_white" in l.get("rel", [])
                        or l.get("href", "").endswith("/primary_logo_white.png")), "")
            url = url if url.startswith("https://a.espncdn.com/") else None
        else:
            url = (LOGO_URL if variant == "default" else DARK_LOGO_URL).format(int(eid))
        response = _get(url) if url else None
        if response is None:
            return None
        if not response.content.startswith(b"\x89PNG"):
            raise CommandError(f"ESPN returned something that is not a PNG for {url}")
        folder.mkdir(parents=True, exist_ok=True)
        with Image.open(io.BytesIO(response.content)) as im:
            if max(im.size) > 500:      # the white variants come at 4096 px
                im = im.convert("RGBA")
                im.thumbnail((500, 500))
                im.save(path, "PNG")
            else:
                path.write_bytes(response.content)
        self.new[eid] = slug
        return path

    def save(self) -> None:
        if self._new_colors:
            ordered = dict(sorted(self.colors.items(), key=lambda kv: int(kv[0])))
            COLORS_FILE.write_text(json.dumps(ordered, indent=1) + "\n")
            self._new_colors = False

    def report(self) -> str:
        if not self.new:
            return "newly cached: none"
        return f"newly cached: {len(self.new)} ({', '.join(sorted(self.new.values()))}) — commit tools/assets"


def team_tile(cache: AssetCache, eid: str, slug: str, override: dict) -> tuple:
    """(style, logo path) for a team; LookupError naming what ESPN has none of, ValueError for a bad override."""
    entry = cache.color_entry(eid, slug)
    color, alternate = entry.get("color"), entry.get("alternateColor")
    style = None
    if not ("color" in override and "logo" in override):
        default = cache.logo(eid, slug, "default")
        if default is None:
            raise LookupError("no logo")
        if not color:
            raise LookupError("no colour")
        dark = cache.logo(eid, slug, "dark")
        with Image.open(default) as first:
            style = pick_style(color, alternate, first, Image.open(dark) if dark else None)
        if style is None and "color" not in override:
            raise LookupError("no colour that is not near-white")
    if override:
        style = apply_override(style, override)
        if "color" in override:
            style["alternate"] = bool(alternate) and override["color"].lower() == alternate.lower()
    logo = cache.logo(eid, slug, style["variant"])
    if logo is None:
        raise LookupError(f"no {style['variant']} logo")
    return style, logo


def team_overrides() -> dict:
    return json.loads(OVERRIDES_FILE.read_text()) if OVERRIDES_FILE.exists() else {}


def espn_ids(slugs) -> dict:
    """{slug: (local team name, ESPN id)}. By slug: team ids differ between databases."""
    return {slug: (name, eid) for slug, name, eid in TeamExternalId.objects
            .filter(source="espn", team__slug__in=list(slugs))
            .values_list("team__slug", "team__name", "external_id")}


def fetch_rankings(source: str, as_of: date = None):
    """The /api/ncaa/power30/ response (local test client, or macfax.org); the latest run when as_of is None."""
    if source == "prod":
        return requests.get(PROD_URL, params={"date": as_of.isoformat()} if as_of else {}, timeout=60)
    params = {"season": season_of(as_of), "date": as_of.isoformat(), "limit": SIZE} if as_of else {}
    return Client(SERVER_NAME="localhost").get("/api/ncaa/power30/", params)


def _data_uri(data: bytes, mime: str = "image/png") -> str:
    return f"data:{mime};base64,{base64.b64encode(data).decode()}"


def _arrow(direction: str) -> str:
    if not direction:
        return ""
    points, fill = ("12,4 21,19 3,19", UP_COLOR) if direction == "up" else ("3,5 21,5 12,20", DOWN_COLOR)
    return (f'<span class="chip move" data-move="{direction}"><svg viewBox="0 0 24 24">'
            f'<polygon points="{points}" fill="{fill}"/></svg></span>')


def build_html(tiles: list, as_of: date, brand_png: bytes, font_ttf: bytes) -> str:
    """tiles: dicts with rank, move, bg (hex without '#'), logo (PNG bytes) and optionally outline."""
    cells = "\n".join(
        f'<div class="tile{" black" if t["bg"] == BLACK_TILE else ""}" data-rank="{t["rank"]}" '
        f'data-bg="{t["bg"]}" style="background:#{t["bg"]}">'
        f'<span class="chip rank">{t["rank"]}</span>{_arrow(t["move"])}'
        f'<img class="logo{" outline" if t.get("outline") else ""}" src="{_data_uri(t["logo"])}" alt=""></div>'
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
.tile.black {{ box-shadow: inset 0 0 0 1px #333; }}
.logo {{ position: absolute; left: 28px; top: 32px; width: 120px; height: 120px; object-fit: contain; }}
.logo.outline {{ filter: drop-shadow(2px 0 0 #fff) drop-shadow(-2px 0 0 #fff) drop-shadow(0 2px 0 #fff)
  drop-shadow(0 -2px 0 #fff); }}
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
            colors: [...document.querySelectorAll('.tile')].map(t => t.dataset.bg),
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
    white = [c for c in found["colors"] if near_white(c)]
    if white:
        bad.append(f"white or near-white tiles: {white}")
    if not found["font"]:
        bad.append("Oswald did not load")
    if found["asOf"] != as_of.isoformat():
        bad.append(f"slide is as of {found['asOf']}, --as-of is {as_of}")
    through = ["through", f"{as_of:%B}", f"{as_of.day},", str(as_of.year)]
    wanted = ["POWER", "30", *through, *map(str, expected)]
    if [w.lower() for w in found["text"]] != [w.lower() for w in wanted]:
        bad.append(f"unexpected text on the slide: {found['text']}")
    return bad


# --------------------------------------------------------------------------------------------- proof slide
PROOF_KEYS = ("macfax_pct", "ap_pct", "seasons_better", "seasons", "games", "first_season", "last_season")
PROOF_TITLE = "HOW WE KNOW"
PROOF_LINE = "When two ranked teams met, the higher-ranked team won:"


def load_proof(path: Path = None) -> dict:
    """The proof slide's numbers from tools/assets/power30_proof.json, validated (ValueError when unusable)."""
    path = Path(path or PROOF_FILE)
    try:
        raw = json.loads(path.read_text())
    except (OSError, ValueError) as err:
        raise ValueError(f"{path.name}: cannot read: {err}")
    missing = [k for k in PROOF_KEYS if k not in raw]
    if missing:
        raise ValueError(f"{path.name}: missing {missing}")
    stats = {k: raw[k] for k in PROOF_KEYS}
    for k in ("macfax_pct", "ap_pct"):
        v = stats[k]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 < v <= 100:
            raise ValueError(f"{path.name}: {k} must be a percentage above 0 and at most 100, got {v!r}")
    for k in ("seasons_better", "seasons", "games", "first_season", "last_season"):
        v = stats[k]
        if isinstance(v, bool) or not isinstance(v, int) or v <= 0:
            raise ValueError(f"{path.name}: {k} must be a positive integer, got {v!r}")
    if stats["macfax_pct"] <= stats["ap_pct"]:
        raise ValueError(f"{path.name}: macfax_pct {stats['macfax_pct']} is not above ap_pct {stats['ap_pct']}; "
                         "the slide says the higher-ranked MacFax team won more often")
    if not stats["seasons_better"] <= stats["seasons"]:
        raise ValueError(f"{path.name}: seasons_better {stats['seasons_better']} exceeds seasons {stats['seasons']}")
    if stats["first_season"] >= stats["last_season"]:
        raise ValueError(f"{path.name}: first_season must be before last_season")
    return stats


def proof_text(stats: dict) -> dict:
    """Every string the proof slide shows."""
    return {"title": PROOF_TITLE, "line": PROOF_LINE,
            "macfax_name": "MacFax", "macfax_value": f"{stats['macfax_pct']:.1f}%",
            "ap_name": "AP Poll", "ap_value": f"{stats['ap_pct']:.1f}%",
            "foot": f"Better in {stats['seasons_better']} of {stats['seasons']} seasons · {stats['games']:,} games · "
                    f"{stats['first_season']}–{stats['last_season']}"}


def build_proof_html(stats: dict, brand_png: bytes, font_ttf: bytes) -> str:
    t = proof_text(stats)

    def bar(cls, name, value, pct, color):
        return (f'<div class="stat"><div class="who">{name}</div>'
                f'<div class="track"><div class="bar {cls}" data-pct="{pct}" style="width:{pct}%;background:{color}">'
                f'<span class="val">{value}</span></div></div></div>')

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
.lead {{ position: absolute; top: 200px; left: 80px; width: 920px; text-align: center; font-size: 40px;
  line-height: 1.3; font-weight: 300; letter-spacing: 1px; color: #e8eaed; }}
.stats {{ position: absolute; top: 400px; left: 80px; width: 920px; }}
.stat {{ margin-bottom: 76px; }}
.who {{ font-size: 44px; font-weight: 500; letter-spacing: 2px; margin-bottom: 14px; }}
.track {{ width: 920px; height: 230px; border-radius: 14px; background: #111;
  box-shadow: inset 0 0 0 1px #2a2a2a; }}
.bar {{ height: 100%; border-radius: 14px; display: flex; align-items: center; justify-content: flex-end;
  padding-right: 36px; color: #000; }}
.val {{ font-size: 150px; font-weight: 700; line-height: 1; }}
.foot {{ position: absolute; top: 1130px; width: 100%; text-align: center; font-size: 38px; font-weight: 300;
  letter-spacing: 1px; color: #9aa0a6; }}
</style></head><body>
<div class="slide" data-slide="proof">
<img class="brand" src="{_data_uri(brand_png)}" alt="">
<h1>{t["title"]}</h1>
<div class="lead">{t["line"]}</div>
<div class="stats">
{bar("macfax", t["macfax_name"], t["macfax_value"], stats["macfax_pct"], MACFAX_BAR)}
{bar("ap", t["ap_name"], t["ap_value"], stats["ap_pct"], AP_BAR)}
</div>
<div class="foot">{t["foot"]}</div>
</div>
</body></html>
"""


async def check_proof_page(html_path: Path) -> dict:
    """What the browser actually loaded and laid out for the proof slide."""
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
          const slide = document.querySelector('.slide').getBoundingClientRect();
          const track = document.querySelector('.track').getBoundingClientRect();
          const out = [...document.querySelectorAll('.slide *')].filter(e => {
            const r = e.getBoundingClientRect();
            return r.width > 0 && (r.left < slide.left - 0.5 || r.right > slide.right + 0.5 ||
                                   r.top < slide.top - 0.5 || r.bottom > slide.bottom + 0.5);
          }).length;
          const bars = Object.fromEntries([...document.querySelectorAll('.bar')].map(b => {
            const r = b.getBoundingClientRect();
            const v = b.querySelector('.val').getBoundingClientRect();
            return [b.classList.contains('macfax') ? 'macfax' : 'ap',
                    {share: r.width / track.width, color: getComputedStyle(b).backgroundColor,
                     valueFits: v.left >= r.left - 0.5 && v.right <= r.right + 0.5}];
          }));
          return {
            broken: images.filter(i => !(i.complete && i.naturalWidth > 0)).length, images: images.length,
            font: [...document.fonts].some(f => f.family.includes('OswaldLocal') && f.status === 'loaded'),
            text: document.body.innerText.split(/\\s+/).filter(Boolean), bars, outside: out,
            slides: document.querySelectorAll('.slide').length,
          };
        }""")
        await browser.close()
    return found


def check_proof_result(found: dict, stats: dict) -> list:
    """Failed proof-slide self-checks as messages ([] when the slide is good)."""
    bad = []
    t = proof_text(stats)
    wanted = " ".join([t["title"], t["line"], t["macfax_name"], t["macfax_value"], t["ap_name"], t["ap_value"],
                       t["foot"]]).split()
    if [w.lower() for w in found["text"]] != [w.lower() for w in wanted]:
        bad.append(f"unexpected text on the slide: {found['text']}")
    if found["slides"] != 1:
        bad.append(f"{found['slides']} slides, expected 1")
    if found["images"] != 1 or found["broken"]:
        bad.append(f"{found['images']} images, {found['broken']} failed to load")
    if not found["font"]:
        bad.append("Oswald did not load")
    if found["outside"]:
        bad.append(f"{found['outside']} elements reach outside the slide")
    for key, pct in (("macfax", stats["macfax_pct"]), ("ap", stats["ap_pct"])):
        b = found["bars"].get(key)
        if not b:
            bad.append(f"no {key} bar")
            continue
        if abs(b["share"] * 100 - pct) > 0.2:
            bad.append(f"{key} bar is {b['share'] * 100:.2f}% of its track, expected {pct}%")
        if not b["valueFits"]:
            bad.append(f"the {key} value does not fit inside its bar")
    if found["bars"].get("macfax", {}).get("share", 0) <= found["bars"].get("ap", {}).get("share", 1):
        bad.append("the MacFax bar is not longer than the AP bar")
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
        parser.add_argument("--source", choices=("local", "prod"), default="local",
                            help="Where the rankings come from (default: the local database)")
        parser.add_argument("--no-movement", action="store_true",
                            help="Draw no up/down arrows, whatever the previous stored date")
        parser.add_argument("--with-proof", action="store_true",
                            help="Also render slide 2, HOW WE KNOW (numbers from tools/assets/power30_proof.json)")

    def handle(self, *args, **opt):
        as_of, out = opt["as_of"], Path(opt["out"]).expanduser().resolve()
        if as_of.weekday() != 6:
            raise CommandError(f"--as-of {as_of} is a {as_of:%A}; give the Sunday")
        source = opt.get("source") or "local"
        proof = None
        if opt.get("with_proof"):
            try:
                proof = load_proof()
            except ValueError as err:
                raise CommandError(str(err))
        data = self._rankings(as_of, source)
        tiles, notes = self._tiles(data, show_movement=not opt.get("no_movement"))
        out.mkdir(parents=True, exist_ok=True)
        html_path = out / f"power30_{as_of}.html"
        html_path.write_text(build_html(tiles, as_of, self._brand(), FONT_FILE.read_bytes()), encoding="utf-8")

        failed = check_result(asyncio.run(check_page(html_path)), as_of)
        if failed:
            raise CommandError("Self-check failed: " + "; ".join(failed))
        png = self._export_png(html_path, out, out / f"power30_{as_of}.png")
        proof_png = None
        if proof:
            proof_html = out / f"power30_{as_of}_proof.html"
            proof_html.write_text(build_proof_html(proof, self._brand(), FONT_FILE.read_bytes()), encoding="utf-8")
            failed = check_proof_result(asyncio.run(check_proof_page(proof_html)), proof)
            if failed:
                raise CommandError("Proof slide self-check failed: " + "; ".join(failed))
            proof_png = self._export_png(proof_html, out, out / f"power30_{as_of}_proof.png")

        self.stdout.write(f"rankings: {source}")
        self.stdout.write("movement arrows: " + ("off (--no-movement)" if opt.get("no_movement") else
                          f"since {data['prev_date']}" if data["prev_date"] else "none (no previous stored date)"))
        for line in notes:
            self.stdout.write(line)
        self.stdout.write(f"brand logo: {BRAND_LOGO.relative_to(ROOT)}")
        self.stdout.write(f"self-checks passed; wrote {png}")
        if proof_png:
            self.stdout.write(f"proof slide numbers: {PROOF_FILE.relative_to(ROOT)}")
            self.stdout.write(f"proof slide self-checks passed; wrote {proof_png}")

    @staticmethod
    def _export_png(html_path: Path, out: Path, png: Path) -> Path:
        """Export the page's single slide to `png` and check its size."""
        asyncio.run(_export_slides().export_format(html_path, "instagram"))
        export_dir = out / "export-instagram"
        shutil.move(str(export_dir / "slide-01.png"), png)
        export_dir.rmdir()
        with Image.open(png) as im:
            if im.size != (1080, 1350):
                raise CommandError(f"{png} is {im.size}, expected 1080x1350")
        return png

    def _rankings(self, as_of: date, source: str) -> dict:
        response = fetch_rankings(source, as_of)
        if response.status_code != 200:
            try:
                detail = response.json().get("detail")
            except ValueError:
                detail = "not JSON"
            raise CommandError(f"{source} /api/ncaa/power30/ {response.status_code}: {detail}")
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

    def _tiles(self, data: dict, show_movement: bool = True) -> tuple:
        rows = data["rankings"]
        has_previous = show_movement and data["prev_date"] is not None
        espn = espn_ids(r["team"]["slug"] for r in rows)
        overrides, cache = team_overrides(), AssetCache()
        tiles, notes, missing, alternates, outlined, dark_used = [], [], [], [], [], []
        try:
            for r in rows:
                name, slug = r["team"]["name"], r["team"]["slug"]
                local_name, eid = espn.get(slug, (None, None))
                if not eid or local_name != name:
                    missing.append(f"{name} ({slug}): no ESPN id for this slug and name in the local database")
                    continue
                try:
                    style, logo = team_tile(cache, eid, slug, overrides.get(slug, {}))
                except LookupError as err:
                    missing.append(f"{name} (ESPN {eid}): ESPN has {err}")
                    continue
                except ValueError as err:
                    raise CommandError(f"{OVERRIDES_FILE.name}: {slug}: {err}")
                if style.get("alternate"):
                    alternates.append(name)
                if style["outline"]:
                    outlined.append(name)
                if style["variant"] == "dark":
                    dark_used.append(name)
                tiles.append({"rank": r["rank"], "bg": style["bg"], "outline": style["outline"],
                              "logo": logo.read_bytes(),
                              "move": movement(r["rank"], r["prev_rank"], has_previous)})
        finally:
            cache.save()
            self.stdout.write(cache.report())
        if missing:
            raise CommandError("Not rendering; missing:\n  " + "\n  ".join(missing))
        for label, names in (("alternate colour", alternates), ("dark logo", dark_used),
                             ("white outline", outlined),
                             ("override", [r["team"]["name"] for r in rows if r["team"]["slug"] in overrides])):
            notes.append(f"{label}: {len(names)}" + (f" ({', '.join(names)})" if names else ""))
        return tiles, notes
