"""
Management command: render_viz
Capture the ?social=1 slide of the Trapezoid or Efficiency Landscape page as a 1080x1350 PNG.

Usage (laptop only; needs backend/requirements-dev.txt and Google Chrome or playwright's Chromium):
    python manage.py render_viz --page trapezoid --out ~/macfax-runs/viz
    python manage.py render_viz --page landscape --out ~/macfax-runs/viz --base-url https://macfax.org

The page comes from --base-url (default: the local web dev server). Its data comes from --api-url,
by default the local Django server for a local page and the page's own site otherwise;
`--api-url https://macfax.org` puts production data on the local page. The data is fetched once and
handed to the page, so the checks and the picture see the same numbers. --through replaces the API's
through_date, for an API that does not serve one yet.

Logos are render_power30's cache (tools/assets/logos), ESPN's dark-background variant, which the
command also hands to the page; one that still does not stand out on black gets a white outline.
ESPN ids come from the local database by team slug. Missing logos are fetched, cached and listed.

Writes <out>/<page>_<date>.png. Self-checks: every expected team drawn and its logo loaded, nothing
over the slide's edges, Oswald loaded, no text besides title, date and credit. Teams whose logo is
more than 30% covered by better-ranked teams' logos are listed as crowded (not a failure).
"""

import asyncio
import io
from datetime import date
from pathlib import Path
from urllib.parse import urlencode, urlparse

import requests
from django.core.management.base import BaseCommand, CommandError
from PIL import Image, ImageFilter

from ncaa.management.commands.render_power30 import (MIN_VISIBLE, ROOT, AssetCache, _export_slides, espn_ids,
                                                     visible_share)

PAGES = {
    "trapezoid": {"path": "/ncaa/viz/trapezoid", "api": "/api/viz/trapezoid/", "params": {"top": 50},
                  "title": "THE TRAPEZOID", "credit": "Trapezoid concept: Ryan Hammer"},
    "landscape": {"path": "/ncaa/viz/landscape", "api": "/api/viz/landscape/", "params": {},
                  "title": "THE LANDSCAPE", "credit": ""},
}
DEFAULT_BASE_URL = "http://localhost:3000"
LOCAL_API_URL = "http://127.0.0.1:8000"
WIDTH, HEIGHT = 1080, 1350
CROWDED = 0.30
# Logos are drawn contained in a square; their ink is roughly this circle (share of the square's side).
INK = 0.85


def api_url_for(base_url: str, api_url: str = None) -> str:
    if api_url:
        return api_url.rstrip("/")
    return LOCAL_API_URL if urlparse(base_url).hostname in ("localhost", "127.0.0.1") else base_url.rstrip("/")


def contenders(page: str, data: dict) -> list:
    """The teams the slide must show, best first."""
    if page == "trapezoid":
        return data["teams"]
    return [t for t in data["teams"] if t["net"] >= data["lines"]["hit_miss"]]


def subtitle(page: str, data: dict, through: date = None) -> str:
    meta = data["meta"] if page == "trapezoid" else data
    if meta.get("is_pre_tournament"):
        return f"Selection Sunday {meta['season']}"
    day = through or (date.fromisoformat(meta["through_date"]) if meta.get("through_date") else None)
    if day is None:
        raise CommandError("The API serves no through_date (older than render_viz?); pass --through YYYY-MM-DD")
    return f"through {day:%B} {day.day}, {day.year}"


def covered_shares(logos: list, size: float) -> dict:
    """{slug: share of its ink covered by logos drawn above it}; logos are best first, best on top."""
    radius = size * INK / 2
    step = radius / 20
    offsets = [(i * step, j * step) for i in range(-20, 21) for j in range(-20, 21)
               if (i * step) ** 2 + (j * step) ** 2 <= radius ** 2]
    shares = {}
    for index, logo in enumerate(logos):
        above = [a for a in logos[:index] if (a["x"] - logo["x"]) ** 2 + (a["y"] - logo["y"]) ** 2 < size ** 2]
        hidden = sum(any((logo["x"] + dx - a["x"]) ** 2 + (logo["y"] + dy - a["y"]) ** 2 <= radius ** 2 + 1e-6
                         for a in above) for dx, dy in offsets)
        shares[logo["slug"]] = hidden / len(offsets)
    return shares


def outlined(logo: Image.Image) -> Image.Image:
    """The logo with a thin white edge."""
    logo = logo.convert("RGBA")
    logo.thumbnail((500, 500))
    pad = 24
    canvas = Image.new("RGBA", (logo.width + 2 * pad, logo.height + 2 * pad))
    canvas.paste(logo, (pad, pad))
    edge = canvas.getchannel("A").point(lambda a: 255 if a > 128 else 0).filter(ImageFilter.MaxFilter(17))
    white = Image.new("RGBA", canvas.size, "white")
    white.putalpha(edge)
    white.alpha_composite(canvas)
    return white


def logo_png(path: Path) -> tuple:
    """(PNG bytes, whether it needed the outline) for a black background."""
    with Image.open(path) as image:
        if visible_share(image, "000000") >= MIN_VISIBLE:
            return path.read_bytes(), False
        buffer = io.BytesIO()
        outlined(image).save(buffer, "PNG")
    return buffer.getvalue(), True


def check_result(found: dict, slugs: list, spec: dict, sub: str) -> list:
    """Failed self-checks as messages ([] when the slide is good)."""
    bad = []
    drawn = [logo["slug"] for logo in found["logos"]]
    if drawn != slugs:
        bad.append(f"{len(drawn)} logos drawn, expected {len(slugs)} (or wrong teams/order)")
    if found["broken"]:
        bad.append(f"images failed to load: {found['broken']}")
    if found["offSlide"]:
        bad.append(f"cut off at the edges: {found['offSlide']}")
    if not found["font"]:
        bad.append("Oswald did not load")
    if found["covered"]:
        bad.append("something is drawn over the slide")
    wanted = " ".join([spec["title"], sub, spec["credit"]]).split()
    if [w.lower() for w in found["text"]] != [w.lower() for w in wanted]:
        bad.append(f"unexpected text on the slide: {found['text']}")
    return bad


async def capture(url: str, data: dict, logos: dict, png: Path) -> dict:
    from playwright.async_api import async_playwright

    api_path = data["_api_path"]
    body = data["_body"]

    async def serve_api(route):
        await route.fulfill(status=200, body=body, content_type="application/json",
                            headers={"Access-Control-Allow-Origin": "*"})

    async def serve_logo(route):
        await route.fulfill(status=200, body=logos[urlparse(route.request.url).path], content_type="image/png")

    async with async_playwright() as p:
        browser = await _export_slides().launch(p)
        page = await browser.new_page(viewport={"width": WIDTH, "height": HEIGHT})
        await page.route(lambda u: urlparse(u).path.rstrip("/") == api_path.rstrip("/"), serve_api)
        await page.route(lambda u: urlparse(u).path in logos, serve_logo)
        await page.goto(url, wait_until="networkidle", timeout=180_000)
        await page.wait_for_selector("[data-social-slide][data-ready], [data-social-slide][data-error]",
                                     timeout=60_000)
        # the dev server's floating indicator is not part of the page
        await page.add_style_tag(content="nextjs-portal { display: none !important; }")
        found = await page.evaluate("""async () => {
          const slide = document.querySelector('[data-social-slide]');
          if (slide.dataset.error) return {error: slide.dataset.error};
          await document.fonts.ready;
          const images = [...slide.querySelectorAll('image')];
          const broken = [];
          await Promise.all(images.map(async el => {
            const image = new Image();
            image.src = el.getAttribute('href');
            try { await image.decode(); } catch { broken.push(el.getAttribute('href')); }
          }));
          const frame = slide.getBoundingClientRect();
          const logos = [...slide.querySelectorAll('image[data-team]')];
          const offSlide = logos.filter(el => {
            const box = el.getBoundingClientRect();
            return box.left < frame.left || box.top < frame.top || box.right > frame.right
              || box.bottom > frame.bottom;
          }).map(el => el.dataset.team);
          const corners = [[5, 5], [540, 5], [1075, 5], [5, 1345], [540, 1345], [1075, 1345]];
          const family = getComputedStyle(slide.querySelector('h1')).fontFamily.split(',')[0].replace(/["']/g, '');
          return {
            broken, offSlide,
            covered: corners.some(([x, y]) => !slide.contains(document.elementFromPoint(x, y))),
            font: family.toLowerCase().includes('oswald')
              && [...document.fonts].some(f => f.family.replace(/["']/g, '') === family && f.status === 'loaded'),
            text: slide.innerText.split(/\\s+/).filter(Boolean),
            size: logos.length ? Number(logos[0].getAttribute('width')) : 0,
            logos: logos.map(el => ({slug: el.dataset.team, rank: Number(el.dataset.rank),
              x: Number(el.dataset.x), y: Number(el.dataset.y)})).sort((a, b) => a.rank - b.rank),
          };
        }""")
        if "error" not in found:
            await page.screenshot(path=str(png))
        await browser.close()
    return found


class Command(BaseCommand):
    help = "Capture the social slide of the Trapezoid or Efficiency Landscape page as a 1080x1350 PNG"

    def add_arguments(self, parser):
        parser.add_argument("--page", choices=sorted(PAGES), required=True)
        parser.add_argument("--out", type=Path, required=True, help="Output directory")
        parser.add_argument("--base-url", default=DEFAULT_BASE_URL, help="Site the page comes from")
        parser.add_argument("--api-url", help="Site the data comes from (default: see the module docstring)")
        parser.add_argument("--through", type=date.fromisoformat, metavar="YYYY-MM-DD",
                            help="Date under the title, for an API that serves no through_date")

    def handle(self, *args, **opt):
        page, spec = opt["page"], PAGES[opt["page"]]
        base_url = opt["base_url"].rstrip("/")
        api_url = api_url_for(base_url, opt.get("api_url"))
        through = opt.get("through")

        data = self._data(api_url + spec["api"], spec["params"])
        teams = contenders(page, data)
        if not teams:
            raise CommandError("No teams to show")
        sub = subtitle(page, data, through)
        logos, notes = self._logos(teams)

        out = Path(opt["out"]).expanduser().resolve()
        out.mkdir(parents=True, exist_ok=True)
        meta = data["meta"] if page == "trapezoid" else data
        day = through.isoformat() if through else meta.get("through_date") or f"selection-sunday-{meta['season']}"
        png = out / f"{page}_{day}.png"
        query = {"social": 1, **({"through": through.isoformat()} if through else {})}
        data["_api_path"] = spec["api"]
        found = asyncio.run(capture(f"{base_url}{spec['path']}?{urlencode(query)}", data, logos, png))
        if "error" in found:
            raise CommandError(f"The page failed: {found['error']}")
        failed = check_result(found, [t["team_slug"] for t in teams], spec, sub)
        with Image.open(png) as image:
            if image.size != (WIDTH, HEIGHT):
                failed.append(f"PNG is {image.size}, expected {WIDTH}x{HEIGHT}")
        if failed:
            png.unlink()
            raise CommandError("Self-check failed: " + "; ".join(failed))

        self.stdout.write(f"page: {base_url}  data: {api_url}  teams: {len(teams)}  {sub}")
        for line in notes:
            self.stdout.write(line)
        names = {t["team_slug"]: t["team_name"] for t in teams}
        crowded = [(names[slug], share) for slug, share in covered_shares(found["logos"], found["size"]).items()
                   if share > CROWDED]
        self.stdout.write("crowded: " + (", ".join(f"{n} ({s:.0%} covered)" for n, s in crowded) or "none"))
        self.stdout.write(f"self-checks passed; wrote {png}")

    def _data(self, url: str, params: dict) -> dict:
        response = requests.get(url, params=params, timeout=60)
        if response.status_code != 200:
            raise CommandError(f"{response.status_code} from {url}")
        data = response.json()
        data["_body"] = response.text
        return data

    def _logos(self, teams: list) -> tuple:
        """{URL path the page asks for: PNG bytes} and report lines."""
        espn = espn_ids(t["team_slug"] for t in teams)
        cache = AssetCache()
        logos, missing, outlines = {}, [], []
        try:
            for team in teams:
                name, slug = team["team_name"], team["team_slug"]
                local_name, eid = espn.get(slug, (None, None))
                if not eid or local_name != name:
                    missing.append(f"{name} ({slug}): no ESPN id for this slug and name in the local database")
                    continue
                path = cache.logo(eid, slug, "dark") or cache.logo(eid, slug, "default")
                if path is None:
                    missing.append(f"{name} (ESPN {eid}): ESPN has no logo")
                    continue
                png, needed = logo_png(path)
                if needed:
                    outlines.append(name)
                logos[urlparse(team["logo_url"] or f"/social-logo/{slug}.png").path] = png
        finally:
            cache.save()
            self.stdout.write(cache.report())
        if missing:
            raise CommandError("Not rendering; missing:\n  " + "\n  ".join(missing))
        notes = [f"white outline: {len(outlines)}" + (f" ({', '.join(outlines)})" if outlines else ""),
                 f"logos: {(ROOT / 'tools' / 'assets' / 'logos').relative_to(ROOT)}"]
        return logos, notes
