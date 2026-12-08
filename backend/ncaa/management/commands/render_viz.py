"""
Management command: render_viz
Capture the ?social=1 slide of the Trapezoid, Efficiency Landscape (NCAA or NBA) or Matchup page as a
1080x1350 PNG.

Usage (laptop only; needs backend/requirements-dev.txt and Google Chrome or playwright's Chromium):
    python manage.py render_viz --page trapezoid --out ~/macfax-runs/viz
    python manage.py render_viz --page landscape --out ~/macfax-runs/viz --base-url https://macfax.org

The page comes from --base-url (default: the local web dev server). Its data comes from --api-url,
by default the local Django server for a local page and the page's own site otherwise;
`--api-url https://macfax.org` puts production data on the local page. The data is fetched once and
handed to the page, so the checks and the picture see the same numbers. --through replaces the API's
through_date, for an API that does not serve one yet.

Matchup (--page matchup): one scheduled D-I game, from --game <local Game id>, or --from-gtw <start date>:
the highest-scoring Saturday game among that week's Games to Watch (the slide's 8; same ESPN-first tip
times). The slide shows both logos with records, win probability in whole percents (sum 100), the projected
score in whole points, and six head-to-head rows (adjusted offense and defense, the four factors) with each
team's season value and rank among the D-I teams in the rankings; the side with the better rank is
highlighted. The forecast is the matchup API's; the away team is Team A and the home team Team B (site
`away` = Team B home; `neutral` for a neutral site). Self-checks: probabilities sum to 100, the game is
still in the future, every logo loads, no text overflows its cell or the slide, and every number on the
slide equals the one recomputed here from the API. Game ids are the local database's.

Teams: the Trapezoid shows the top 35 by AdjEM; the Landscape those on or above Hit or Miss, at least
25 and at most 40, best first. While a logo is more than 30% covered by better-ranked teams' logos, or
drawn under 40px (longer side), one team is dropped from the bottom and the slide drawn again; the final
count is reported.

Logos are render_power30's cache (tools/assets/logos), ESPN's standard light-background variant, trimmed
to their ink. ESPN ids come from the local database by team slug. Missing logos are fetched, cached and
listed.

NBA Landscape (--page nba-landscape): all 30 teams, each axis the team's adjusted rating minus the
season's unweighted mean of the 30; the tier lines move by the same means. Logos are ESPN's NBA logos,
cached in tools/assets/logos/nba/. No local database is read. The date is the API's through_date, or,
from an API without one, the last game that counts toward the regular season (/api/nba/games/). No team
is dropped: a logo more than 30% covered fails the render, as does an axis whose 30 plotted values do
not average 0 (+/-0.05). Prints the top and bottom 5 by net rating against the league mean.

Writes <out>/<page>_<date>.png. Self-checks: every expected team drawn and its logo loaded, nothing
over the slide's edges, no logo on a tier label, Oswald loaded, no text besides title, date, axis titles,
tick numbers, tier-line labels and credit.
"""

import asyncio
import io
import math
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlencode, urlparse

import requests
from django.core.management.base import BaseCommand, CommandError
from PIL import Image

from ncaa.management.commands.render_power30 import LOGO_DIR, ROOT, AssetCache, _export_slides, _get, espn_ids
from ncaa.utils.game_time import ET

PAGES = {
    "trapezoid": {"path": "/ncaa/viz/trapezoid", "api": "/api/viz/trapezoid/", "params": {"top": 35},
                  "title": "THE TRAPEZOID", "credit": "Trapezoid concept: Ryan Hammer",
                  "axes": ["Tempo (possessions per 40 min)", "Net rating (AdjEM)"], "tiers": []},
    "landscape": {"path": "/ncaa/viz/landscape", "api": "/api/viz/landscape/", "params": {},
                  "title": "THE LANDSCAPE", "credit": "",
                  "axes": ["Adjusted offense (pts per 100 poss.)", "Adjusted defense (pts allowed per 100 poss.)"],
                  "tiers": ["Title Favorites", "Final 4", "Hit or Miss"]},
    "nba-landscape": {"path": "/nba/viz/landscape", "api": "/api/viz/nba-landscape/", "params": {},
                      "title": "NBA LANDSCAPE", "credit": "",
                      "axes": ["Offense vs. league average (pts per 100 poss.)",
                               "Defense vs. league average (pts per 100 poss., + = better)"],
                      "tiers": ["Champion", "Contender", "Playoff"]},
    "matchup": {"path": "/ncaa/matchup", "title": "MATCHUP"},
}
DEFAULT_BASE_URL = "http://localhost:3000"
LOCAL_API_URL = "http://127.0.0.1:8000"
WIDTH, HEIGHT = 1080, 1350
CROWDED = 0.30
MIN_LOGO = 40
TRAPEZOID_TEAMS = 35
LANDSCAPE_MIN, LANDSCAPE_MAX = 25, 40
NBA_TEAMS = 30
NBA_MEAN_TOLERANCE = 0.05
NBA_LOGO_URL = "https://a.espncdn.com/i/teamlogos/nba/500/{}.png"
# our abbreviation -> ESPN's, where they differ
NBA_ESPN_ABBR = {"GSW": "gs", "NOP": "no", "NYK": "ny", "SAS": "sa", "UTA": "utah", "WAS": "wsh"}
# (rankings key, label on the slide, higher is better, decimals, suffix); mirrors web/src/lib/matchupSlide.ts
MATCHUP_STATS = [
    ("adj_o", "Adjusted offense", True, 1, ""),
    ("adj_d", "Adjusted defense", False, 1, ""),
    ("efg_pct", "Effective FG%", True, 1, "%"),
    ("tov_pct", "Turnover rate", False, 1, "%"),
    ("orb_pct", "Offensive reb%", True, 1, "%"),
    ("ftr", "Free throw rate", True, 1, "%"),
]


def api_url_for(base_url: str, api_url: str = None) -> str:
    if api_url:
        return api_url.rstrip("/")
    return LOCAL_API_URL if urlparse(base_url).hostname in ("localhost", "127.0.0.1") else base_url.rstrip("/")


def nba_relative(teams: list) -> dict:
    """{slug: (offense, defense)} against the unweighted league mean: offense is the team's adjusted offense
    minus the mean; defense is the mean minus the team's adjusted defense, so + is better on both."""
    mean_o = sum(t["o_rate"] for t in teams) / len(teams)
    mean_d = sum(t["d_rate"] for t in teams) / len(teams)
    return {t["team_slug"]: (t["o_rate"] - mean_o, mean_d - t["d_rate"]) for t in teams}


def check_nba(logos: list, expected: dict) -> list:
    """Failed NBA-only self-checks. logos carry the values the page plotted (vx, vy); expected is
    nba_relative()."""
    bad = []
    if len(logos) != NBA_TEAMS:
        bad.append(f"{len(logos)} teams, expected {NBA_TEAMS}")
    if not logos or any(logo.get("vx") is None or logo.get("vy") is None for logo in logos):
        return bad + ["the page reports no plotted values"]
    for axis, key in (("offense", "vx"), ("defense", "vy")):
        mean = sum(logo[key] for logo in logos) / len(logos)
        if abs(mean) > NBA_MEAN_TOLERANCE:
            bad.append(f"{axis} values average {mean:.3f}, not 0")
    wrong = [logo["slug"] for logo in logos
             if logo["slug"] not in expected
             or max(abs(logo["vx"] - expected[logo["slug"]][0]), abs(logo["vy"] - expected[logo["slug"]][1])) > 1e-6]
    if wrong:
        bad.append(f"plotted values are not rating minus league mean: {wrong}")
    return bad


def default_count(page: str, data: dict) -> int:
    if page == "nba-landscape":
        return len(data["teams"])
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


def half_up(x: float) -> int:
    """Round like JavaScript's Math.round (halves go up), which the page uses."""
    return math.floor(x + 0.5)


def whole_percents(prob_a: float) -> tuple:
    a = half_up(prob_a * 100)
    return a, 100 - a


def whole_scores(pts_a: float, pts_b: float, margin: float) -> tuple:
    a, b = half_up(pts_a), half_up(pts_b)
    if a == b:
        a, b = (a + 1, b) if margin >= 0 else (a, b + 1)
    return a, b


def stat_lines(rows: list, slug_a: str, slug_b: str) -> list:
    """[(label, text A, rank A, text B, rank B, better 'a'|'b'|None)] from the rankings rows; CommandError
    when a team or a value is missing."""
    by_slug = {r["team_slug"]: r for r in rows}
    lines = []
    for key, label, higher, digits, suffix in MATCHUP_STATS:
        values = [r[key] for r in rows if isinstance(r.get(key), (int, float))]
        sides = []
        for slug in (slug_a, slug_b):
            value = by_slug.get(slug, {}).get(key)
            if not isinstance(value, (int, float)):
                raise CommandError(f"{slug} has no {key} in the rankings")
            rank = 1 + sum(v > value if higher else v < value for v in values)
            sides.append((f"{value:.{digits}f}{suffix}", rank))
        (text_a, rank_a), (text_b, rank_b) = sides
        better = None if rank_a == rank_b else "a" if rank_a < rank_b else "b"
        lines.append((label, text_a, rank_a, text_b, rank_b, better))
    return lines


def when_label(tip: datetime) -> str:
    """The line under MATCHUP: "Saturday, December 12 · 5:30 PM ET"."""
    return f"{tip:%A}, {tip:%B} {tip.day} · {tip.hour % 12 or 12}:{tip:%M} {tip:%p} ET"


def check_matchup(found: dict, expected: dict) -> list:
    """Failed self-checks of a matchup slide as messages ([] when good). expected: when, site ('vs'|'@'),
    records [A, B], percents (a, b), scores (a, b), stats (stat_lines)."""
    bad = []
    if found["broken"]:
        bad.append(f"images failed to load: {found['broken']}")
    if len(found["images"]) != 2:
        bad.append(f"{len(found['images'])} logos on the slide, expected 2")
    if found["overflow"]:
        bad.append(f"text overflows: {found['overflow']}")
    if not found["font"]:
        bad.append("Oswald did not load")
    if found["covered"]:
        bad.append("something is drawn over the slide")
    by_kind = {}
    for kind, text in found["text"]:
        by_kind.setdefault(kind, []).append(text)
    percents = expected["percents"]
    if sum(percents) != 100:
        bad.append(f"probabilities {percents} do not sum to 100")
    stats = expected["stats"]
    exact = {
        "title": ["MATCHUP"], "date": [expected["when"]], "site": [expected["site"]],
        "record": expected["records"], "prob": [f"{p}%" for p in percents],
        "score": [str(v) for v in expected["scores"]],
        "label": ["Win probability", "Projected score"] + [line[0] for line in stats],
        "stat": [t for line in stats for t in (line[1], line[3])],
        "rank": [f"#{r}" for line in stats for r in (line[2], line[4])],
    }
    for kind, wanted in exact.items():
        if by_kind.get(kind, []) != wanted:
            bad.append(f"{kind} text is {by_kind.get(kind, [])}, expected {wanted}")
    other = [t for kind, texts in by_kind.items() if kind not in exact for t in texts]
    if other:
        bad.append(f"unexpected text on the slide: {other}")
    shown = found["highlighted"]
    wanted_shown = [line[5] for line in stats]
    if shown != wanted_shown:
        bad.append(f"highlighted sides {shown}, expected {wanted_shown}")
    return bad


async def capture_matchup(url: str, routes: dict, logos: dict, png: Path) -> dict:
    """Open the matchup slide with the API answered from `routes` ({path: JSON body}); screenshot it."""
    from playwright.async_api import async_playwright

    async def serve_api(route):
        path = urlparse(route.request.url).path.rstrip("/")
        await route.fulfill(status=200, body=routes[path], content_type="application/json",
                            headers={"Access-Control-Allow-Origin": "*"})

    async def serve_logo(route):
        await route.fulfill(status=200, body=logos[urlparse(route.request.url).path], content_type="image/png")

    async with async_playwright() as p:
        browser = await _export_slides().launch(p)
        page = await browser.new_page(viewport={"width": WIDTH, "height": HEIGHT})
        await page.route(lambda u: urlparse(u).path.rstrip("/") in routes, serve_api)
        await page.route(lambda u: urlparse(u).path in logos, serve_logo)
        await page.goto(url, wait_until="networkidle", timeout=180_000)
        await page.wait_for_selector("[data-social-slide][data-ready], [data-social-slide][data-error]",
                                     timeout=60_000)
        await page.add_style_tag(content="nextjs-portal { display: none !important; }")
        found = await page.evaluate("""async () => {
          const slide = document.querySelector('[data-social-slide]');
          if (slide.dataset.error) return {error: slide.dataset.error};
          await document.fonts.ready;
          const images = [...slide.querySelectorAll('img')];
          const broken = [];
          await Promise.all(images.map(i => i.decode().catch(() => broken.push(i.getAttribute('src')))));
          const frame = slide.getBoundingClientRect();
          const overflow = [];
          for (const el of slide.querySelectorAll('[data-text]')) {
            const box = el.getBoundingClientRect();
            const cell = el.closest('[data-cell]');
            const limit = cell ? cell.getBoundingClientRect() : frame;
            if (box.left < frame.left - 1 || box.right > frame.right + 1 || box.top < frame.top - 1
              || box.bottom > frame.bottom + 1 || box.left < limit.left - 1 || box.right > limit.right + 1)
              overflow.push(el.dataset.text + ': ' + el.textContent);
            if (el.scrollWidth > el.clientWidth + 1 && el.clientWidth > 0) overflow.push('wider than itself: ' + el.textContent);
          }
          for (const cell of slide.querySelectorAll('[data-cell]'))
            if (cell.scrollWidth > cell.clientWidth + 1) overflow.push('cell: ' + cell.textContent);
          if (slide.scrollHeight > slide.clientHeight + 1) overflow.push('slide taller than 1350px');
          const text = [];
          const walker = document.createTreeWalker(slide, NodeFilter.SHOW_TEXT);
          while (walker.nextNode()) {
            const value = walker.currentNode.textContent.trim();
            const owner = walker.currentNode.parentElement.closest('[data-text]');
            if (value) text.push([owner ? owner.dataset.text : 'other', value]);
          }
          // the side drawn as a dark pill, per stat row: stat values come in pairs (A, B)
          const stats = [...slide.querySelectorAll('[data-text="stat"]')];
          const dark = el => getComputedStyle(el).backgroundColor !== 'rgba(0, 0, 0, 0)';
          const highlighted = [];
          for (let i = 0; i < stats.length; i += 2)
            highlighted.push(dark(stats[i]) ? 'a' : dark(stats[i + 1]) ? 'b' : null);
          const corners = [[5, 5], [540, 5], [1075, 5], [5, 1345], [540, 1345], [1075, 1345]];
          const family = getComputedStyle(slide.querySelector('h1')).fontFamily.split(',')[0].replace(/["']/g, '');
          return {
            broken, overflow, text, highlighted,
            images: images.map(i => ({w: i.naturalWidth, h: i.naturalHeight})),
            covered: corners.some(([x, y]) => !slide.contains(document.elementFromPoint(x, y))),
            font: family.toLowerCase().includes('oswald')
              && [...document.fonts].some(f => f.family.replace(/["']/g, '') === family && f.status === 'loaded'),
          };
        }""")
        if "error" not in found:
            await page.screenshot(path=str(png))
        await browser.close()
    return found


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
              vx: el.dataset.x === undefined ? null : Number(el.dataset.x),
              vy: el.dataset.y === undefined ? null : Number(el.dataset.y),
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
    help = "Capture the social slide of a visualization or the Matchup page as a 1080x1350 PNG"

    def add_arguments(self, parser):
        parser.add_argument("--page", choices=sorted(PAGES), required=True)
        parser.add_argument("--out", type=Path, required=True, help="Output directory")
        parser.add_argument("--base-url", default=DEFAULT_BASE_URL, help="Site the page comes from")
        parser.add_argument("--api-url", help="Site the data comes from (default: see the module docstring)")
        parser.add_argument("--game", type=int, help="matchup: local database id of a scheduled D-I game")
        parser.add_argument("--from-gtw", type=date.fromisoformat, metavar="YYYY-MM-DD",
                            help="matchup: the highest-scoring Saturday game of the Games to Watch week "
                                 "starting this day")
        parser.add_argument("--through", type=date.fromisoformat, metavar="YYYY-MM-DD",
                            help="Date under the title, for an API that serves no through_date")

    def handle(self, *args, **opt):
        page, spec = opt["page"], PAGES[opt["page"]]
        base_url = opt["base_url"].rstrip("/")
        api_url = api_url_for(base_url, opt.get("api_url"))
        through = opt.get("through")
        if page == "matchup":
            return self._matchup(opt, base_url, api_url)
        if opt.get("game") or opt.get("from_gtw"):
            raise CommandError("--game and --from-gtw are for --page matchup")

        data = self._data(api_url + spec["api"], spec["params"])
        nba = page == "nba-landscape"
        if nba:
            if len(data["teams"]) != NBA_TEAMS:
                raise CommandError(f"{len(data['teams'])} NBA teams from the API, expected {NBA_TEAMS}")
            if not through and not data.get("through_date"):
                through = self._nba_through(api_url, data["season"])
        count = default_count(page, data)
        if not count:
            raise CommandError("No teams to show")
        sub = subtitle(page, data, through)
        logos, notes = (self._nba_logos if nba else self._logos)(data["teams"][:count])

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
            if nba or not crowded or count == 1:
                break
            dropped_for.append(f"{count} teams: {', '.join(names[slug] for slug in crowded)}")
            count -= 1
        failed = check_result(found, [t["team_slug"] for t in data["teams"][:count]], spec, sub)
        if crowded:
            failed.append(f"unreadable logos: {crowded}")
        if nba:
            failed += check_nba(found["logos"], nba_relative(data["teams"]))
            tiers = [text for kind, text in found["text"] if kind == "tier"]
            drawn = [name for name, key in zip(spec["tiers"], ("champion", "contender", "playoff"))
                     if data["lines"][key]["net"] is not None]
            if tiers != drawn:
                failed.append(f"tier labels {tiers}, expected {drawn}")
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
        if nba:
            self._nba_report(data)
        self.stdout.write(f"self-checks passed; wrote {png}")

    def _matchup(self, opt: dict, base_url: str, api_url: str) -> None:
        from ncaa.management.commands.render_games_to_watch import single_game, week_games

        if bool(opt.get("game")) == bool(opt.get("from_gtw")):
            raise CommandError("--page matchup needs exactly one of --game <id> and --from-gtw <start-date>")
        if opt.get("game"):
            game = single_game(opt["game"])
            picked_from = f"game {game['id']}"
        else:
            week = week_games(opt["from_gtw"], 7, opt.get("api_url"))
            saturdays = [g for g in week["picked"] if g["tip"].weekday() == 5]
            if not saturdays:
                raise CommandError("None of that week's Games to Watch is on a Saturday")
            game = max(saturdays, key=lambda g: g["score"])
            picked_from = (f"Games to Watch {opt['from_gtw']}..{week['end']}: highest-scoring "
                           f"Saturday game, score {game['score']:.3f}")
        tip = game["tip"]
        if tip <= datetime.now(ET):
            raise CommandError(f"The game tips {tip:%Y-%m-%d %H:%M} ET, which is not in the future")

        # the away team is Team A and the home team Team B (site "away" = Team B home)
        site = "neutral" if game["neutral"] else "away"
        params = {"teamA": game["away"], "teamB": game["home"], "site": site}
        forecast_data = self._data(api_url + "/api/matchup/", params)
        rankings = self._data(api_url + "/api/rankings/", {})
        result = forecast_data
        if (result["teamA"]["slug"], result["teamB"]["slug"]) != (game["away"], game["home"]):
            raise CommandError("The matchup API returned other teams than the game's")
        logos, notes = self._logos([{"team_slug": t["slug"], "team_name": t["name"], "logo_url": t["logo_url"]}
                                    for t in (result["teamA"], result["teamB"])])

        fc = result["forecast"]
        expected = {
            "when": when_label(tip), "site": "vs" if game["neutral"] else "@",
            "records": [result["teamA"]["record"], result["teamB"]["record"]],
            "percents": whole_percents(fc["prob_a"]), "scores": whole_scores(fc["pts_a"], fc["pts_b"], fc["margin"]),
            "stats": stat_lines(rankings["results"], game["away"], game["home"]),
        }
        out = Path(opt["out"]).expanduser().resolve()
        out.mkdir(parents=True, exist_ok=True)
        png = out / f"matchup_{game['away']}_{game['home']}_{tip:%Y-%m-%d}.png"
        query = {"social": 1, **params, "when": expected["when"]}
        routes = {"/api/matchup": forecast_data["_body"], "/api/rankings": rankings["_body"]}
        found = asyncio.run(capture_matchup(f"{base_url}{PAGES['matchup']['path']}?{urlencode(query)}",
                                            routes, logos, png))
        if "error" in found:
            raise CommandError(f"The page failed: {found['error']}")
        failed = check_matchup(found, expected)
        if expected["scores"][0] == expected["scores"][1]:
            failed.append("projected scores tie")
        if (expected["scores"][0] > expected["scores"][1]) != (fc["margin"] >= 0):
            failed.append("projected scores disagree with the margin")
        with Image.open(png) as image:
            if image.size != (WIDTH, HEIGHT):
                failed.append(f"PNG is {image.size}, expected {WIDTH}x{HEIGHT}")
        if failed:
            png.unlink()
            raise CommandError("Self-check failed: " + "; ".join(failed))

        self.stdout.write(f"page: {base_url}  data: {api_url}  from {picked_from}")
        for line in notes:
            self.stdout.write(line)
        self.stdout.write(f"{game['away_name']} {expected['site']} {game['home_name']}  {expected['when']} "
                          f"(tip from {game['tip_source']})  win {expected['percents'][0]}/{expected['percents'][1]}"
                          f"  score {expected['scores'][0]}-{expected['scores'][1]}")
        self.stdout.write(f"self-checks passed; wrote {png}")

    def _data(self, url: str, params: dict) -> dict:
        response = requests.get(url, params=params, timeout=60)
        if response.status_code != 200:
            raise CommandError(f"{response.status_code} from {url}")
        data = response.json()
        data["_body"] = response.text
        return data

    def _nba_through(self, api_url: str, season: int) -> date:
        """The last game counting toward the regular season, for an API that serves no through_date."""
        params = {"season": season, "season_type": "regular", "page_size": 100}
        for number in range(1, 15):  # games come newest first
            body = self._data(api_url + "/api/nba/games/", {**params, "page": number})
            for game in body["results"]:
                if game["status"] == "Final" and game["counts_toward_regular_season"]:
                    return date.fromisoformat(game["date"])
            if not body.get("next"):
                break
        raise CommandError(f"No finished regular-season game found for {season}; pass --through YYYY-MM-DD")

    def _nba_report(self, data: dict) -> None:
        relative = nba_relative(data["teams"])
        ranked = sorted(((o + d, o, d, t["team_name"]) for t in data["teams"]
                         for o, d in [relative[t["team_slug"]]]), reverse=True)
        for title, rows in (("top 5", ranked[:5]), ("bottom 5", ranked[-5:])):
            self.stdout.write(f"{title} by net vs. league average (offense, defense; + is better for both):")
            for net, o, d, name in rows:
                self.stdout.write(f"  {ranked.index((net, o, d, name)) + 1:>2}. {name}: {net:+.1f} ({o:+.1f}, {d:+.1f})")

    def _nba_logos(self, teams: list) -> tuple:
        """As _logos, from ESPN's NBA logos (tools/assets/logos/nba/<ESPN abbreviation>.png)."""
        folder = LOGO_DIR / "nba"
        logos, fetched, missing = {}, [], []
        for team in teams:
            abbr = team["team_abbreviation"]
            espn = NBA_ESPN_ABBR.get(abbr, abbr.lower())
            path = folder / f"{espn}.png"
            if not path.exists():
                response = _get(NBA_LOGO_URL.format(espn))
                if response is None or not response.content.startswith(b"\x89PNG"):
                    missing.append(f"{team['team_name']} (ESPN {espn}): ESPN has no logo")
                    continue
                folder.mkdir(parents=True, exist_ok=True)
                path.write_bytes(response.content)
                fetched.append(espn)
            logos[urlparse(team["logo_url"] or f"/social-logo/{team['team_slug']}.png").path] = trimmed_png(path)
        if missing:
            raise CommandError("Not rendering; missing:\n  " + "\n  ".join(missing))
        return logos, [f"logos: {folder.relative_to(ROOT)} ({len(fetched)} fetched)"]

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
