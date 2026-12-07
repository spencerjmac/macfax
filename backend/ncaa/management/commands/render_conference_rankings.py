"""
Management command: render_conference_rankings

Renders the D-I conferences ranked by average AdjEM as a 1080x1350 PNG: black header band ("CONFERENCE
RANKINGS", "through <date>"), then a grid of tiles, one per conference: rank top-left, the conference logo
centred, the average net rating small beneath it. No other text.

Metric: the mean AdjEM of the conference's D-I teams that season (that season's membership; the rankings
API lists exactly that season's D-I teams, each with its conference). Independents are left out. Everything
is read from a site's API (default https://macfax.org): /api/rankings/, /api/conferences/ and /api/games/
(the date of the latest final game, which is what the ratings run through).

Logos: ESPN's conference logos (a.espncdn.com/i/teamlogos/ncaa_conf/500/<name>.png), cached under
tools/assets/logos/conf/<code>.png. A conference with no logo gets its code in Oswald instead; they are listed.

Writes <out>/conference_rankings_<through>.html, .png and .csv. Prints each conference's team count and its
best and worst team. Self-checks: every conference the API lists for the season appears exactly once, ranks
match the tie rule (T-n shares), each conference's teams are exactly the season's membership file (ncaa/data/conferences), and
every tile's logo or fallback renders, nothing is cut off, and no text but the title, date, ranks and ratings.

Usage:
  python manage.py render_conference_rankings --out ~/macfax-runs/conf --api-url https://macfax.org
"""

import asyncio
import csv
import shutil
from datetime import date
from math import ceil
from pathlib import Path

import requests
from django.core.management.base import BaseCommand, CommandError
from PIL import Image

from ncaa.conferences import season_conference_map
from ncaa.management.commands.render_games_to_watch import logo_size
from ncaa.management.commands.render_power30 import (FONT_FILE, LOGO_DIR, Command as Power30Command, _data_uri,
                                                     _export_slides)
from ncaa.management.commands.render_viz import trimmed_png

TITLE = "CONFERENCE RANKINGS"
CONF_LOGO_DIR = LOGO_DIR / "conf"
CONF_LOGO_URL = "https://a.espncdn.com/i/teamlogos/ncaa_conf/500/{}.png"
# Our conference code -> ESPN file names to try, in order (ESPN names some files by its group id instead)
ESPN_LOGO_NAMES = {
    "A10": ["atlantic_10"], "ACC": ["acc"], "AE": ["america_east", "1"], "Amer": ["aac", "american", "62"],
    "ASun": ["atlantic_sun"], "B10": ["big_ten"], "B12": ["big_12", "8"], "BE": ["big_east", "4"],
    "BSky": ["big_sky", "5"], "BSth": ["big_south"], "BW": ["big_west", "9"], "CAA": ["caa"],
    "CUSA": ["conference_usa"], "Horz": ["horizon", "horizon_league"], "Ivy": ["ivy", "12"],
    "MAC": ["mac", "mid_american"], "MEAC": ["meac"], "Metro": ["metro", "maac"],
    "MVC": ["missouri_valley", "18"], "MWC": ["mountain_west"], "NEC": ["nec", "northeast"],
    "OVC": ["ohio_valley", "20"], "P12": ["pac_12", "21"], "Pat": ["patriot", "22"], "SB": ["sun_belt", "27"],
    "SC": ["southern", "24"], "SEC": ["sec"], "SWAC": ["swac", "26"], "Slnd": ["southland", "25"],
    "Sum": ["summit", "summit_league"], "UAC": ["uac", "30"], "WCC": ["west_coast", "29"],
}
NOT_CONFERENCES = {"", "ind", "independent", "independents", "none"}

WIDTH, HEIGHT = 1080, 1350
GRID_TOP, GRID_BOTTOM, MARGIN, GAP = 200, 1326, 40, 14
MAX_ROWS = 8
INK_AREA = 4300          # visible logo area in px², equal across tiles
MAX_LOGO = (146, 66)     # px, the box a logo must fit
MAX_LOGO_TIED = (108, 66)  # narrower in tied tiles: a "T-15" label reaches further into the tile


def api_json(session, url: str, params: dict = None):
    try:
        response = session.get(url, params=params, timeout=60)
    except requests.RequestException as err:
        raise CommandError(f"API request failed ({url}): {err}")
    if response.status_code != 200:
        raise CommandError(f"{response.status_code} from {response.url}")
    return response.json()


def make_get(api_url: str = None):
    """get(path, params) -> JSON from a site's API (api_url) or, with none, from this database through Django's
    test client."""
    if api_url:
        base, session = api_url.rstrip("/"), requests.Session()
        return lambda path, params=None: api_json(session, base + path, params)
    from django.test import Client
    client = Client(SERVER_NAME="localhost")

    def get(path, params=None):
        response = client.get(path, params or {})
        if response.status_code != 200:
            raise CommandError(f"{response.status_code} from {path}")
        return response.json()
    return get


def season_year_of(display: str) -> int:
    """2027 for '2026-27'."""
    return int(display.split("-")[0]) + 1


def through_label(day: date) -> str:
    return f"through {day:%B} {day.day}, {day.year}"


def rate_label(value: float) -> str:
    """'+18.4' / '−3.2' (a real minus sign)."""
    return f"{value:+.1f}".replace("-", "−")


def displayed(value: float) -> float:
    """The average as shown on the slide (one decimal): conferences that show the same value tie."""
    return float(f"{value:.1f}")


def rank_label(conf: dict) -> str:
    """'7' or, for a conference that shares its displayed average, 'T-7' (the shared best rank)."""
    return f"T-{conf['rank']}" if conf["tied"] else str(conf["rank"])


def assign_ranks(table: list) -> None:
    """Competition ranks on the displayed average, best first: conferences showing the same value share the
    best rank of their group, and the next rank skips the group's size (9, 9, 11). table must be sorted."""
    for i, conf in enumerate(table):
        same_as_above = i > 0 and displayed(table[i - 1]["avg"]) == displayed(conf["avg"])
        conf["rank"] = table[i - 1]["rank"] if same_as_above else i + 1
    for conf in table:
        conf["tied"] = sum(displayed(c["avg"]) == displayed(conf["avg"]) for c in table) > 1


def conference_table(rows: list) -> tuple:
    """(ranked conference dicts, number of independents left out) from the rankings rows (conference code,
    team_slug, team_name, adj_em). Ranked by mean AdjEM, best first; ties on the displayed average share a rank."""
    by_code, independents = {}, 0
    for row in rows:
        code = (row.get("conference") or "").strip()
        if code.lower() in NOT_CONFERENCES:
            independents += 1
            continue
        by_code.setdefault(code, []).append(row)
    table = []
    for code, teams in by_code.items():
        teams = sorted(teams, key=lambda t: -t["adj_em"])
        table.append({"code": code, "teams": teams, "n": len(teams),
                      "avg": sum(t["adj_em"] for t in teams) / len(teams),
                      "best": teams[0], "worst": teams[-1]})
    table.sort(key=lambda c: (-c["avg"], c["code"]))
    assign_ranks(table)
    return table, independents


def grid_shape(count: int) -> tuple:
    """(columns, rows): at most MAX_ROWS rows, so 32 conferences are 4 x 8."""
    columns = max(1, ceil(count / MAX_ROWS))
    return columns, ceil(count / columns)


def cached_logo(code: str, offline: bool = False):
    """Path of the conference's cached logo, fetched from ESPN when absent; None when ESPN has none."""
    path = CONF_LOGO_DIR / f"{code}.png"
    if path.exists():
        return path
    if offline:
        return None
    for name in ESPN_LOGO_NAMES.get(code, []):
        try:
            response = requests.get(CONF_LOGO_URL.format(name), timeout=30)
        except requests.RequestException:
            continue
        if response.status_code == 200 and response.headers.get("content-type", "").startswith("image"):
            CONF_LOGO_DIR.mkdir(parents=True, exist_ok=True)
            path.write_bytes(response.content)
            return path
    return None


def base_css(font_ttf: bytes) -> str:
    """Font, reset, the slide frame and the black header band (shared with render_conference_carousel)."""
    return f"""@font-face {{ font-family: 'OswaldLocal'; font-weight: 200 700;
  src: url({_data_uri(font_ttf, "font/ttf")}) format('truetype'); }}
* {{ margin: 0; padding: 0; box-sizing: border-box; }}
body {{ background: #fff; }}
.slide {{ position: relative; width: {WIDTH}px; height: {HEIGHT}px; overflow: hidden; background: #fff;
  font-family: 'OswaldLocal'; color: #111827; }}
.head {{ position: absolute; top: 0; left: 0; width: 100%; height: 176px; background: #000; color: #fff; }}
.brand {{ position: absolute; top: 36px; left: 40px; width: 96px; }}
h1 {{ position: absolute; top: 20px; left: 150px; right: 150px; text-align: center; font-size: 68px;
  line-height: 110px; font-weight: 700; letter-spacing: 3px; white-space: nowrap; }}
.range {{ position: absolute; top: 128px; width: 100%; text-align: center; font-size: 26px; font-weight: 400;
  letter-spacing: 2px; color: #9aa0a6; }}
"""


def rankings_css(table: list) -> str:
    columns, rows = grid_shape(len(table))
    tile_w = (WIDTH - 2 * MARGIN - (columns - 1) * GAP) / columns
    tile_h = (GRID_BOTTOM - GRID_TOP - (rows - 1) * GAP) / rows
    return f"""
.grid {{ position: absolute; top: {GRID_TOP}px; left: {MARGIN}px; width: {WIDTH - 2 * MARGIN}px;
  height: {GRID_BOTTOM - GRID_TOP}px; display: grid; gap: {GAP}px;
  grid-template-columns: repeat({columns}, {tile_w:.2f}px); grid-template-rows: repeat({rows}, {tile_h:.2f}px); }}
.tile {{ position: relative; background: #f4f5f7; border: 1px solid #e5e7eb; border-radius: 10px;
  display: flex; align-items: center; justify-content: center; overflow: hidden; }}
.logo {{ display: block; margin-bottom: 16px; }}
.fallback {{ display: block; margin-bottom: 16px; font-size: 44px; line-height: 52px; font-weight: 700;
  letter-spacing: 1px; color: #111827; white-space: nowrap; }}
.rank {{ position: absolute; top: 5px; left: 11px; font-size: 27px; line-height: 32px; font-weight: 700;
  color: #111827; }}
.avg {{ position: absolute; bottom: 5px; left: 0; width: 100%; text-align: center; font-size: 19px;
  line-height: 24px; font-weight: 500; color: #6b7280; letter-spacing: 0.5px; }}
"""


def rankings_slide(table: list, through: date, brand_png: bytes) -> str:
    """The `.slide` element. table: ranked conferences, each with a 'logo' (trimmed PNG bytes or None) and
    'size' (w, h)."""
    def tile(conf):
        if conf["logo"]:
            width, height = conf["size"]
            mark = f'<img class="logo" width="{width}" height="{height}" src="{_data_uri(conf["logo"])}" alt="">'
        else:
            mark = f'<span class="fallback">{conf["code"]}</span>'
        return (f'<div class="tile"><span class="rank">{rank_label(conf)}</span>{mark}'
                f'<span class="avg">{rate_label(conf["avg"])}</span></div>')

    tiles = "\n".join(tile(c) for c in table)
    return f"""<div class="slide">
<div class="head">
<img class="brand" src="{_data_uri(brand_png)}" alt="">
<h1>{TITLE}</h1>
<div class="range">{through_label(through)}</div>
</div>
<div class="grid">
{tiles}
</div>
</div>"""


def build_html(table: list, through: date, brand_png: bytes, font_ttf: bytes) -> str:
    return f"""<!DOCTYPE html>
<!-- slides: .slide -->
<html><head><meta charset="utf-8"><style>
{base_css(font_ttf)}{rankings_css(table)}</style></head><body>
{rankings_slide(table, through, brand_png)}
</body></html>
"""


async def check_page(html_path: Path) -> dict:
    """What the browser actually loaded."""
    from playwright.async_api import async_playwright

    async with async_playwright() as p:
        browser = await _export_slides().launch(p)
        page = await browser.new_page(viewport={"width": WIDTH, "height": HEIGHT})
        await page.goto(html_path.resolve().as_uri(), wait_until="networkidle")
        found = await page.evaluate("""async () => {
          await document.fonts.ready;
          const images = [...document.querySelectorAll('img')];
          await Promise.all(images.map(i => i.decode().catch(() => null)));
          const frame = document.querySelector('.slide').getBoundingClientRect();
          const tiles = [...document.querySelectorAll('.tile')];
          const inside = (box, outer) => box.left >= outer.left - 0.5 && box.right <= outer.right + 0.5
            && box.top >= outer.top - 0.5 && box.bottom <= outer.bottom + 0.5;
          return {
            tiles: tiles.length,
            logos: document.querySelectorAll('.tile img.logo').length,
            fallbacks: [...document.querySelectorAll('.tile .fallback')].map(e => e.textContent),
            broken: images.filter(i => !(i.complete && i.naturalWidth > 0)).length,
            outside: [...document.querySelectorAll('.head *, .tile *')].filter(e => {
              const box = e.getBoundingClientRect();
              return !inside(box, frame) || e.scrollWidth > e.clientWidth + 1 && e.clientWidth > 0;
            }).map(e => e.className + ':' + (e.textContent || '').slice(0, 20)),
            clipped: tiles.filter(t => [...t.children].some(c => !inside(c.getBoundingClientRect(),
              t.getBoundingClientRect()))).length,
            overlap: tiles.filter(t => {
              const rank = t.querySelector('.rank').getBoundingClientRect();
              const mark = (t.querySelector('.logo') || t.querySelector('.fallback')).getBoundingClientRect();
              const avg = t.querySelector('.avg').getBoundingClientRect();
              const hit = (a, b) => a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top;
              return hit(rank, mark) || hit(avg, mark);
            }).map(t => t.querySelector('.rank').textContent),
            font: [...document.fonts].some(f => f.family.includes('OswaldLocal') && f.status === 'loaded'),
            text: document.body.innerText.split(/\\s+/).filter(Boolean),
          };
        }""")
        await browser.close()
    return found


def check_data(table: list, listed_codes: set, membership: dict, rows: list) -> list:
    """Failed data self-checks as messages. listed_codes: the conferences /api/conferences/ lists for the
    season; membership: {slug: code} from the season file (None when the season has no file)."""
    bad = []
    codes = [c["code"] for c in table]
    if len(codes) != len(set(codes)):
        bad.append(f"a conference appears twice: {sorted({c for c in codes if codes.count(c) > 1})}")
    if set(codes) != listed_codes:
        bad.append(f"ranked conferences differ from the API's list: only ranked {sorted(set(codes) - listed_codes)}, "
                   f"only listed {sorted(listed_codes - set(codes))}")
    for c in table:
        # independent check: 1 + conferences showing a higher average; tied iff another shows the same
        higher = sum(displayed(o["avg"]) > displayed(c["avg"]) for o in table)
        tied = sum(displayed(o["avg"]) == displayed(c["avg"]) for o in table) > 1
        if c["rank"] != higher + 1 or c["tied"] != tied:
            bad.append(f"{c['code']}: rank {c['rank']} tied {c['tied']}, expected rank {higher + 1} tied {tied}")
    if any(a["avg"] < b["avg"] for a, b in zip(table, table[1:])):
        bad.append("not ordered by average rating")
    if membership is not None:
        by_slug = {r["team_slug"]: (r.get("conference") or "").strip() for r in rows
                   if (r.get("conference") or "").strip().lower() not in NOT_CONFERENCES}
        expected = {slug: code for slug, code in membership.items() if code.lower() not in NOT_CONFERENCES}
        for code in sorted({*by_slug.values(), *expected.values()}):
            have = {s for s, c in by_slug.items() if c == code}
            want = {s for s, c in expected.items() if c == code}
            if have != want:
                bad.append(f"{code}: {len(have)} teams in the rankings, {len(want)} in the membership file "
                           f"(only rankings: {sorted(have - want)}; only file: {sorted(want - have)})")
    if sum(c["n"] for c in table) != len({s for c in table for s in (t["team_slug"] for t in c["teams"])}):
        bad.append("a team is counted in two conferences")
    return bad


def check_result(found: dict, table: list, through: date) -> list:
    """Failed self-checks on the rendered slide as messages."""
    bad = []
    fallbacks = sorted(c["code"] for c in table if not c["logo"])
    if found["tiles"] != len(table):
        bad.append(f"{found['tiles']} tiles, expected {len(table)}")
    if found["logos"] != len(table) - len(fallbacks) or found["broken"]:
        bad.append(f"{found['logos']} logos loaded, expected {len(table) - len(fallbacks)}; "
                   f"{found['broken']} images failed to load")
    if sorted(found["fallbacks"]) != fallbacks:
        bad.append(f"fallback labels {sorted(found['fallbacks'])}, expected {fallbacks}")
    if found["outside"] or found["clipped"]:
        bad.append(f"elements cut off: {found['outside']}; {found['clipped']} tiles with contents outside the tile")
    if found["overlap"]:
        bad.append(f"tiles (by rank) where the rank or rating overlaps the logo: {found['overlap']}")
    if not found["font"]:
        bad.append("Oswald did not load")
    wanted = f"{TITLE} {through_label(through)} " + " ".join(
        f"{rank_label(c)} " + (c["code"] + " " if not c["logo"] else "") + rate_label(c["avg"]) for c in table)
    if [w.lower() for w in found["text"]] != [w.lower() for w in wanted.split()]:
        bad.append(f"unexpected text on the slide: {found['text']}")
    return bad


def load_table(get, offline_logos: bool = False) -> tuple:
    """(ranked conference table with logos, independents left out, through date, season year, newly cached
    logo codes) from a get(path, params) -> JSON reader; CommandError when the data self-check fails."""
    data = get("/api/rankings/", {"limit": 1000})
    rows = data["results"]
    if len(rows) != data["count"]:
        raise CommandError(f"/api/rankings/ returned {len(rows)} of {data['count']} teams")
    season_year = season_year_of(rows[0]["season_display"])
    games = get("/api/games/", {"season": season_year, "status": "final"})["results"]
    if not games:
        raise CommandError(f"no final games for {season_year}")
    through = date.fromisoformat(max(g["game_date"] for g in games))

    table, independents, new_logos = ranked_table(get, rows, season_year, offline_logos)
    return table, independents, through, season_year, new_logos


def ranked_table(get, rows: list, season_year: int, offline_logos: bool = False) -> tuple:
    """(ranked conference table with logos, independents left out, newly cached logo codes) from rating rows
    (conference, team_slug, team_name, adj_em); CommandError when the data self-check fails."""
    listed = {c["code"] for c in get("/api/conferences/", {"season": season_year})}
    table, independents = conference_table(rows)
    failed = check_data(table, listed, season_conference_map(season_year), rows)
    if failed:
        raise CommandError("Data check failed: " + "; ".join(failed))

    new_logos = []
    for conf in table:
        existed = (CONF_LOGO_DIR / f"{conf['code']}.png").exists()
        path = cached_logo(conf["code"], offline_logos)
        conf["logo"] = trimmed_png(path) if path else None
        conf["size"] = logo_size(conf["logo"], INK_AREA,
                                 MAX_LOGO_TIED if conf["tied"] else MAX_LOGO) if conf["logo"] else None
        if path and not existed:
            new_logos.append(conf["code"])
    return table, independents, new_logos


class Command(BaseCommand):
    help = "Render the D-I conferences ranked by average AdjEM as a 1080x1350 PNG"

    def add_arguments(self, parser):
        parser.add_argument("--out", type=Path, required=True, help="Output directory")
        parser.add_argument("--api-url", default="https://macfax.org",
                            help="Site whose API supplies the ratings (default: https://macfax.org)")
        parser.add_argument("--offline-logos", action="store_true",
                            help="Use only the logos already cached under tools/assets/logos/conf/")

    def handle(self, *args, **opt):
        base = opt["api_url"].rstrip("/")
        table, independents, through, season_year, new_logos = load_table(make_get(base), opt["offline_logos"])
        out = Path(opt["out"]).expanduser().resolve()
        out.mkdir(parents=True, exist_ok=True)

        stem = f"conference_rankings_{through}"
        html_path = out / f"{stem}.html"
        html_path.write_text(build_html(table, through, Power30Command()._brand(), FONT_FILE.read_bytes()),
                             encoding="utf-8")
        failed = check_result(asyncio.run(check_page(html_path)), table, through)
        if failed:
            raise CommandError("Self-check failed: " + "; ".join(failed))
        asyncio.run(_export_slides().export_format(html_path, "instagram"))
        png = out / f"{stem}.png"
        export_dir = out / "export-instagram"
        shutil.move(str(export_dir / "slide-01.png"), png)
        export_dir.rmdir()
        with Image.open(png) as image:
            if image.size != (WIDTH, HEIGHT):
                raise CommandError(f"{png} is {image.size}, expected {WIDTH}x{HEIGHT}")

        with open(out / f"{stem}.csv", "w", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow(["rank", "tied", "code", "teams", "avg_adj_em", "best_team", "best_adj_em", "worst_team",
                             "worst_adj_em"])
            for c in table:
                writer.writerow([c["rank"], "yes" if c["tied"] else "no", c["code"], c["n"], f"{c['avg']:.2f}",
                                 c["best"]["team_name"],
                                 f"{c['best']['adj_em']:.1f}", c["worst"]["team_name"], f"{c['worst']['adj_em']:.1f}"])

        self.stdout.write(f"ratings: {base}; season {season_year}; through {through}; {len(table)} conferences "
                          f"({sum(c['n'] for c in table)} teams, {independents} independents left out); "
                          f"grid {'x'.join(map(str, grid_shape(len(table))))}")
        self.stdout.write(f"{'#':>2} {'conf':<6}{'n':>3} {'avg':>7}  best  /  worst")
        for c in table:
            self.stdout.write(f"{rank_label(c):>4} {c['code']:<6}{c['n']:>3} {rate_label(c['avg']):>7}  "
                              f"{c['best']['team_name']} {c['best']['adj_em']:+.1f}  /  "
                              f"{c['worst']['team_name']} {c['worst']['adj_em']:+.1f}")
        fallbacks = [c["code"] for c in table if not c["logo"]]
        self.stdout.write("logos: " + (f"fallback name for {', '.join(fallbacks)}" if fallbacks else
                                       "every conference has an ESPN logo"))
        if new_logos:
            self.stdout.write(f"newly cached: {', '.join(new_logos)} — commit tools/assets/logos/conf")
        self.stdout.write(f"self-checks passed; wrote {png}")
