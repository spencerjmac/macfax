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

Teams: the Trapezoid shows the top 35 by AdjEM; the Landscape those on or above Hit or Miss, at least
25 and at most 40, best first. While a logo is more than 30% covered by better-ranked teams' logos, or
drawn under 40px (longer side), one team is dropped from the bottom and the slide drawn again; the final
count is reported.

Logos are render_power30's cache (tools/assets/logos), ESPN's standard light-background variant, trimmed
to their ink. ESPN ids come from the local database by team slug. Missing logos are fetched, cached and
listed.

Writes <out>/<page>_<date>.png. Self-checks: every expected team drawn and its logo loaded, nothing
over the slide's edges, no logo on a tier label, Oswald loaded, no text besides title, date, axis titles,
tick numbers, tier-line labels and credit.
"""

import asyncio
import io
from datetime import date
from pathlib import Path
from urllib.parse import urlencode, urlparse

import requests
from django.core.management.base import BaseCommand, CommandError
from PIL import Image

from ncaa.management.commands.render_power30 import ROOT, AssetCache, _export_slides, espn_ids

PAGES = {
    "trapezoid": {"path": "/ncaa/viz/trapezoid", "api": "/api/viz/trapezoid/", "params": {"top": 35},
                  "title": "THE TRAPEZOID", "credit": "Trapezoid concept: Ryan Hammer",
                  "axes": ["Tempo (possessions per 40 min)", "Net rating (AdjEM)"], "tiers": []},
    "landscape": {"path": "/ncaa/viz/landscape", "api": "/api/viz/landscape/", "params": {},
                  "title": "THE LANDSCAPE", "credit": "",
                  "axes": ["Adjusted offense (pts per 100 poss.)", "Adjusted defense (pts allowed per 100 poss.)"],
                  "tiers": ["Title Favorites", "Final 4", "Hit or Miss"]},
}
DEFAULT_BASE_URL = "http://localhost:3000"
LOCAL_API_URL = "http://127.0.0.1:8000"
WIDTH, HEIGHT = 1080, 1350
CROWDED = 0.30
MIN_LOGO = 40
TRAPEZOID_TEAMS = 35
LANDSCAPE_MIN, LANDSCAPE_MAX = 25, 40


def api_url_for(base_url: str, api_url: str = None) -> str:
    if api_url:
        return api_url.rstrip("/")
    return LOCAL_API_URL if urlparse(base_url).hostname in ("localhost", "127.0.0.1") else base_url.rstrip("/")


def default_count(page: str, data: dict) -> int:
    if page == "trapezoid":
        return min(TRAPEZOID_TEAMS, len(data["teams"]))
    above = sum(t["net"] >= data["lines"]["hit_miss"] for t in data["teams"])
    return min(LANDSCAPE_MAX, max(LANDSCAPE_MIN, above), len(data["teams"]))


def subtitle(page: str, data: dict, through: date = None) -> str:
    meta = data["meta"] if page == "trapezoid" else data
    if meta.get("is_pre_tournament"):
        return f"Selection Sunday {meta['season']}"
    day = through or (date.fromisoformat(meta["through_date"]) if meta.get("through_date") else None)
    if day is None:
        raise CommandError("The API serves no through_date (older than render_viz?); pass --through YYYY-MM-DD")
    return f"through {day:%B} {day.day}, {day.year}"


def covered_shares(logos: list) -> dict:
    """{slug: share of its box covered by logos drawn above it}. Logos are {slug, x, y, w, h} boxes of the
    trimmed logos as drawn, best first (best on top)."""
    steps = [(i + 0.5) / 40 for i in range(40)]
    shares = {}
    for index, logo in enumerate(logos):
        above = [a for a in logos[:index]
                 if a["x"] < logo["x"] + logo["w"] and logo["x"] < a["x"] + a["w"]
                 and a["y"] < logo["y"] + logo["h"] and logo["y"] < a["y"] + a["h"]]
        hidden = 0
        for u in steps:
            for v in steps:
                x, y = logo["x"] + u * logo["w"], logo["y"] + v * logo["h"]
                hidden += any(a["x"] <= x <= a["x"] + a["w"] and a["y"] <= y <= a["y"] + a["h"] for a in above)
        shares[logo["slug"]] = hidden / len(steps) ** 2
    return shares


def unreadable(logos: list) -> list:
    """Slugs more than 30% covered, or drawn under 40px on their longer side."""
    return [logo["slug"] for logo, share in zip(logos, covered_shares(logos).values())
            if share > CROWDED or max(logo["w"], logo["h"]) < MIN_LOGO - 0.5]


def trimmed_png(path: Path) -> bytes:
    """The logo without its transparent margin, so it fills the space it is given."""
    with Image.open(path) as image:
        image = image.convert("RGBA")
        image = image.crop(image.getchannel("A").point(lambda a: 255 if a > 40 else 0).getbbox())
        buffer = io.BytesIO()
        image.save(buffer, "PNG")
    return buffer.getvalue()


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
    if found["onLabel"]:
        bad.append(f"logos over a tier label: {found['onLabel']}")
    if not found["font"]:
        bad.append("Oswald did not load")
    if found["covered"]:
        bad.append("something is drawn over the slide")
    by_kind = {}
    for kind, text in found["text"]:
        by_kind.setdefault(kind, []).append(text)
    exact = {"title": [spec["title"]], "date": [sub], "axis": spec["axes"],
             "credit": [spec["credit"]] if spec["credit"] else []}
    for kind, wanted in exact.items():
        if by_kind.get(kind, []) != wanted:
            bad.append(f"{kind} text is {by_kind.get(kind, [])}, expected {wanted}")
    tiers = by_kind.get("tier", [])
    if len(set(tiers)) != len(tiers) or not set(tiers) <= set(spec["tiers"]) or (spec["tiers"] and not tiers):
        bad.append(f"tier labels: {tiers}")
    ticks = by_kind.get("tick", [])
    if not ticks or any(not t.lstrip("-").replace(".", "", 1).isdigit() for t in ticks):
        bad.append(f"tick numbers: {ticks}")
    other = [text for kind, texts in by_kind.items() if kind not in {*exact, "tier", "tick"} for text in texts]
    if other:
        bad.append(f"unexpected text on the slide: {other}")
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
          const sizes = new Map();
          await Promise.all(images.map(async el => {
            const image = new Image();
            image.src = el.getAttribute('href');
            try { await image.decode(); sizes.set(el, [image.naturalWidth, image.naturalHeight]); }
            catch { broken.push(el.getAttribute('href')); }
          }));
          const frame = slide.getBoundingClientRect();
          // each logo's drawn box: the picture centred and contained in its square
          const logos = images.filter(el => el.dataset.team).map(el => {
            const [nw, nh] = sizes.get(el) || [1, 1];
            const side = Number(el.getAttribute('width'));
            const k = side / Math.max(nw, nh);
            return {slug: el.dataset.team, rank: Number(el.dataset.rank), w: nw * k, h: nh * k,
              x: Number(el.getAttribute('x')) + (side - nw * k) / 2,
              y: Number(el.getAttribute('y')) + (side - nh * k) / 2};
          }).sort((a, b) => a.rank - b.rank);
          const offSlide = logos.filter(l => l.x < 0 || l.y < 0 || l.x + l.w > frame.width
            || l.y + l.h > frame.height).map(l => l.slug);
          const steps = [0, 0.2, 0.4, 0.6, 0.8, 1];
          const onLabel = [...slide.querySelectorAll('[data-text="tier"]')].flatMap(label => {
            const box = label.getBBox();
            const toLabel = label.getScreenCTM().inverse();
            return logos.filter(l => steps.some(u => steps.some(v => {
              const p = new DOMPoint(frame.left + l.x + u * l.w, frame.top + l.y + v * l.h).matrixTransform(toLabel);
              return p.x > box.x && p.x < box.x + box.width && p.y > box.y && p.y < box.y + box.height;
            }))).map(l => `${l.slug} on ${label.textContent}`);
          });
          const text = [];
          const walker = document.createTreeWalker(slide, NodeFilter.SHOW_TEXT);
          while (walker.nextNode()) {
            const value = walker.currentNode.textContent.trim();
            const owner = walker.currentNode.parentElement.closest('[data-text]');
            if (value) text.push([owner ? owner.dataset.text : 'other', value]);
          }
          const corners = [[5, 5], [540, 5], [1075, 5], [5, 1345], [540, 1345], [1075, 1345]];
          const family = getComputedStyle(slide.querySelector('h1')).fontFamily.split(',')[0].replace(/["']/g, '');
          return {
            broken, offSlide, onLabel, text, logos,
            covered: corners.some(([x, y]) => !slide.contains(document.elementFromPoint(x, y))),
            font: family.toLowerCase().includes('oswald')
              && [...document.fonts].some(f => f.family.replace(/["']/g, '') === family && f.status === 'loaded'),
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
        count = default_count(page, data)
        if not count:
            raise CommandError("No teams to show")
        sub = subtitle(page, data, through)
        logos, notes = self._logos(data["teams"][:count])

        out = Path(opt["out"]).expanduser().resolve()
        out.mkdir(parents=True, exist_ok=True)
        meta = data["meta"] if page == "trapezoid" else data
        day = through.isoformat() if through else meta.get("through_date") or f"selection-sunday-{meta['season']}"
        png = out / f"{page}_{day}.png"
        data["_api_path"] = spec["api"]
        names = {t["team_slug"]: t["team_name"] for t in data["teams"]}
        first, dropped_for = count, []
        while True:
            query = {"social": 1, "count": count, **({"through": through.isoformat()} if through else {})}
            found = asyncio.run(capture(f"{base_url}{spec['path']}?{urlencode(query)}", data, logos, png))
            if "error" in found:
                raise CommandError(f"The page failed: {found['error']}")
            crowded = unreadable(found["logos"])
            if not crowded or count == 1:
                break
            dropped_for.append(f"{count} teams: {', '.join(names[slug] for slug in crowded)}")
            count -= 1
        failed = check_result(found, [t["team_slug"] for t in data["teams"][:count]], spec, sub)
        if crowded:
            failed.append(f"unreadable logos: {crowded}")
        with Image.open(png) as image:
            if image.size != (WIDTH, HEIGHT):
                failed.append(f"PNG is {image.size}, expected {WIDTH}x{HEIGHT}")
        if failed:
            png.unlink()
            raise CommandError("Self-check failed: " + "; ".join(failed))

        self.stdout.write(f"page: {base_url}  data: {api_url}  {sub}")
        for line in notes:
            self.stdout.write(line)
        for line in dropped_for:
            self.stdout.write(f"unreadable at {line}")
        covered = max(covered_shares(found["logos"]).values())
        self.stdout.write(f"teams: {count} (started with {first}); most covered logo: {covered:.0%}")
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
        logos, missing = {}, []
        try:
            for team in teams:
                name, slug = team["team_name"], team["team_slug"]
                local_name, eid = espn.get(slug, (None, None))
                if not eid or local_name != name:
                    missing.append(f"{name} ({slug}): no ESPN id for this slug and name in the local database")
                    continue
                path = cache.logo(eid, slug, "default")
                if path is None:
                    missing.append(f"{name} (ESPN {eid}): ESPN has no logo")
                    continue
                logos[urlparse(team["logo_url"] or f"/social-logo/{slug}.png").path] = trimmed_png(path)
        finally:
            cache.save()
            self.stdout.write(cache.report())
        if missing:
            raise CommandError("Not rendering; missing:\n  " + "\n  ".join(missing))
        notes = [f"logos: {(ROOT / 'tools' / 'assets' / 'logos').relative_to(ROOT)}"]
        return logos, notes
