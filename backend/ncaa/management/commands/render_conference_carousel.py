"""
Management command: render_conference_carousel

A 9-slide Instagram carousel (1080x1350): slide 1 is the conference rankings grid (render_conference_rankings),
then one slide per conference of ncaa/analytics/conference_carousel_config.py, in that order.

A conference slide: the black header band with the conference logo (tools/assets/logos/conf/, on a white tile so
black logos show), the conference name and "through <date>"; a white body with one row per team of the conference,
ordered by the Power 30 résumé score of the latest stored run (every team, not only the top 30): conference rank,
team logo, name, overall record, conference record. Rows are sized so the biggest of the conferences fits one slide.

Every slide is as of the same date, the stored run's as-of date. Slide 1's conference averages are the mean of the
run's stored as-of AdjEM (not today's ratings from /api/rankings/).

Data: the Power 30 API with ?limit=365&conference=1 (api/power30_views.py): as-of AdjEM, résumé score, overall record, and the
conference record (final games with Game.is_conference true, through the run's as-of date; ncaa/analytics/
conference_record.py), with conference membership from ncaa/data/conferences. Also read: /api/conferences/, and
/api/rankings/ only for the current season's year. --api-url names the site that serves them (https://macfax.org); without it the
local database answers through Django's test client. Team logos are render_power30's cache (tools/assets/logos).

Writes <out>/conference_carousel_<as-of>_NN_<code>.png (NN 01-09), the .html, a .csv of every row and, when
ESPN did not flag some conference games, conference_games_fallback_<as-of>.csv (those games, counted by the
membership + neutral-site rule).
Self-checks: every team of each conference appears exactly once, conference ranks run 1..n in score order, no
record is missing, every logo and the font load, nothing is cut off or overflows, no text but the expected;
every slide shows the same through-date, the run's as-of date; slide 1 passes render_conference_rankings' own checks.

Usage:
  python manage.py render_conference_carousel --out ~/macfax-runs/conf-carousel
  python manage.py render_conference_carousel --out DIR --api-url https://macfax.org --date 2026-11-29
"""

import asyncio
import csv
import re
import shutil
from datetime import date
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from ncaa.analytics.conference_carousel_config import CAROUSEL_CONFERENCES
from ncaa.conferences import season_conference_map
from ncaa.management.commands import render_conference_rankings as rankings
from ncaa.management.commands.render_games_to_watch import logo_size
from ncaa.management.commands.render_power30 import (AssetCache, Command as Power30Command, FONT_FILE,
                                                     _data_uri, _export_slides, espn_ids)
from ncaa.management.commands.render_viz import trimmed_png

WIDTH, HEIGHT = rankings.WIDTH, rankings.HEIGHT
COLS_TOP, ROWS_TOP, ROWS_BOTTOM_MARGIN = 190, 222, 18
SIDE = 40
TEAM_LOGO_AREA = 1700          # visible logo area in px², equal across rows
RECORD = re.compile(r"^\d+-\d+$")


def row_height(max_teams: int) -> int:
    """Height of every row: the biggest conference just fills the body."""
    return min(76, (HEIGHT - ROWS_TOP - ROWS_BOTTOM_MARGIN) // max_teams)


def conference_rows(rankings_rows: list, code: str) -> list:
    """The conference's teams from the Power 30 rows in résumé-score order, each with its conference rank."""
    teams = sorted((r for r in rankings_rows if r["conference"] == code), key=lambda r: (-r["score"], r["rank"]))
    return [{**r, "conf_rank": i} for i, r in enumerate(teams, 1)]


def grid_rows(rankings_rows: list) -> list:
    """Slide 1's rating rows (render_conference_rankings' shape) from the Power 30 rows: AdjEM as of the run."""
    missing = [r["team"]["name"] for r in rankings_rows if r.get("adj_em") is None]
    if missing:
        raise CommandError(f"Not rendering: the Power 30 API gives no as-of adj_em for {len(missing)} of "
                           f"{len(rankings_rows)} teams (e.g. {missing[0]}); the site may predate that field")
    return [{"conference": r["conference"], "team_slug": r["team"]["slug"], "team_name": r["team"]["name"],
             "adj_em": r["adj_em"]} for r in rankings_rows]


def check_dates(shown: list, n_slides: int, through: date) -> list:
    """Failed through-date checks. shown: the date line of every slide, in order."""
    want = rankings.through_label(through)
    if len(shown) != n_slides:
        return [f"{len(shown)} slides carry a through-date, expected {n_slides}"]
    wrong = [f"slide {i}: {text!r}" for i, text in enumerate(shown, 1) if text != want]
    return [f"through-date differs from {want!r} on " + ", ".join(wrong)] if wrong else []


def check_data(slides: list, rankings_rows: list, membership: dict) -> list:
    """Failed data self-checks as messages. slides: [{"code", "name", "rows"}]; membership: {slug: code}."""
    bad = []
    api_slugs = [r["team"]["slug"] for r in rankings_rows]
    if len(api_slugs) != len(set(api_slugs)):
        bad.append("a team appears twice in the Power 30 rows")
    for slide in slides:
        code, rows = slide["code"], slide["rows"]
        slugs = [r["team"]["slug"] for r in rows]
        want = {s for s, c in membership.items() if c == code}
        if len(slugs) != len(set(slugs)):
            bad.append(f"{code}: a team appears twice")
        if set(slugs) != want:
            bad.append(f"{code}: {len(slugs)} teams, {len(want)} in the membership file "
                       f"(missing: {sorted(want - set(slugs))}; extra: {sorted(set(slugs) - want)})")
        if [r["conf_rank"] for r in rows] != list(range(1, len(rows) + 1)):
            bad.append(f"{code}: conference ranks are not 1..{len(rows)}")
        if any(a["score"] < b["score"] for a, b in zip(rows, rows[1:])):
            bad.append(f"{code}: not in résumé-score order")
        for r in rows:
            for field in ("overall_record", "conference_record"):
                if not isinstance(r.get(field), str) or not RECORD.match(r[field]):
                    bad.append(f"{code} {r['team']['name']}: {field} is {r.get(field)!r}")
            if not r.get("logo"):
                bad.append(f"{code} {r['team']['name']}: no logo")
    return bad


def expected_text(slide: dict, through: date) -> list:
    words = f"{slide['name'].upper()} {rankings.through_label(through)} OVERALL CONF".split()
    for r in slide["rows"]:
        words += [str(r["conf_rank"]), *r["team"]["name"].split(), r["overall_record"], r["conference_record"]]
    return [w.lower() for w in words]


def css(row_h: int) -> str:
    return f"""
.cs-mark {{ position: absolute; top: 28px; left: {SIDE}px; width: 120px; height: 120px; background: #fff;
  border-radius: 14px; display: flex; align-items: center; justify-content: center; }}
.cs-head h1 {{ left: 190px; right: {SIDE}px; text-align: left; letter-spacing: 3px; }}
.cs-head .range {{ left: 190px; width: auto; text-align: left; }}
.cs-cols {{ position: absolute; top: {COLS_TOP}px; left: {SIDE}px; width: {WIDTH - 2 * SIDE}px; height: 26px;
  display: flex; font-size: 18px; line-height: 26px; letter-spacing: 1.5px; font-weight: 500; color: #6b7280;
  padding: 0 16px; }}
.cs-cols span:first-child {{ flex: 1; }}
.cs-rows {{ position: absolute; top: {ROWS_TOP}px; left: {SIDE}px; width: {WIDTH - 2 * SIDE}px; }}
.cs-row {{ height: {row_h}px; display: flex; align-items: center; padding: 0 16px; border-radius: 8px;
  font-size: 32px; font-weight: 500; color: #111827; }}
.cs-row:nth-child(even) {{ background: #f4f5f7; }}
.cs-rank {{ width: 58px; font-weight: 700; }}
.cs-logo {{ width: 76px; height: {row_h - 8}px; display: flex; align-items: center; justify-content: center;
  margin-right: 18px; }}
.cs-logo img {{ display: block; }}
.cs-name {{ flex: 1; white-space: nowrap; overflow: hidden; font-weight: 600; }}
.cs-rec, .cs-conf {{ text-align: right; white-space: nowrap; }}
.cs-rec {{ width: 150px; color: #4b5563; }}
.cs-conf {{ width: 120px; font-weight: 700; }}
.cs-cols .cs-rec, .cs-cols .cs-conf {{ font-weight: 500; color: #6b7280; }}
"""


def conference_slide(slide: dict, through: date) -> str:
    mark_w, mark_h = slide["mark_size"]
    rows = "\n".join(
        f'<div class="cs-row"><span class="cs-rank">{r["conf_rank"]}</span>'
        f'<span class="cs-logo"><img width="{r["logo_size"][0]}" height="{r["logo_size"][1]}" '
        f'src="{_data_uri(r["logo"])}" alt=""></span><span class="cs-name">{r["team"]["name"]}</span>'
        f'<span class="cs-rec">{r["overall_record"]}</span><span class="cs-conf">{r["conference_record"]}</span></div>'
        for r in slide["rows"])
    return f"""<div class="slide cs-slide" data-code="{slide['code']}">
<div class="head cs-head">
<span class="cs-mark"><img class="cs-markimg" width="{mark_w}" height="{mark_h}" src="{_data_uri(slide['mark'])}" alt=""></span>
<h1>{slide['name'].upper()}</h1>
<div class="range">{rankings.through_label(through)}</div>
</div>
<div class="cs-cols"><span></span><span class="cs-rec">OVERALL</span><span class="cs-conf">CONF</span></div>
<div class="cs-rows">
{rows}
</div>
</div>"""


def build_html(table: list, slides: list, through: date, brand_png: bytes, font_ttf: bytes, row_h: int) -> str:
    body = rankings.rankings_slide(table, through, brand_png) + "\n" + "\n".join(
        conference_slide(s, through) for s in slides)
    return f"""<!DOCTYPE html>
<!-- slides: .slide -->
<html><head><meta charset="utf-8"><style>
{rankings.base_css(font_ttf)}{rankings.rankings_css(table)}{css(row_h)}</style></head><body>
{body}
</body></html>
"""


async def check_page(html_path: Path) -> dict:
    """What the browser actually loaded: {"dates": every slide's date line, "slides": per conference slide
    {code, rows, logos, broken, outside, text, ...}}."""
    from playwright.async_api import async_playwright

    async with async_playwright() as p:
        browser = await _export_slides().launch(p)
        page = await browser.new_page(viewport={"width": WIDTH, "height": HEIGHT})
        await page.goto(html_path.resolve().as_uri(), wait_until="networkidle")
        found = await page.evaluate("""async () => {
          await document.fonts.ready;
          const images = [...document.querySelectorAll('img')];
          await Promise.all(images.map(i => i.decode().catch(() => null)));
          const dates = [...document.querySelectorAll('.slide')].map(
            s => (s.querySelector('.range') || {textContent: ''}).textContent.trim());
          return {dates, slides: [...document.querySelectorAll('.cs-slide')].map(slide => {
            const frame = slide.getBoundingClientRect();
            const inside = (box) => box.left >= frame.left - 0.5 && box.right <= frame.right + 0.5
              && box.top >= frame.top - 0.5 && box.bottom <= frame.bottom - 0.5;
            const rows = [...slide.querySelectorAll('.cs-row')];
            const last = rows.length ? rows[rows.length - 1].getBoundingClientRect() : null;
            return {
              code: slide.dataset.code, rows: rows.length,
              logos: slide.querySelectorAll('.cs-logo img').length,
              broken: [...slide.querySelectorAll('img')].filter(i => !(i.complete && i.naturalWidth > 0)).length,
              outside: [...slide.querySelectorAll('.cs-head *, .cs-cols *, .cs-row, .cs-row *')].filter(e => {
                const box = e.getBoundingClientRect();
                return !inside(box) || (e.scrollWidth > e.clientWidth + 1 && e.clientWidth > 0
                  && !e.classList.contains('cs-logo'));
              }).map(e => e.className + ':' + (e.textContent || '').slice(0, 24)),
              rowOverlap: rows.filter((r, i) => i && r.getBoundingClientRect().top
                < rows[i - 1].getBoundingClientRect().bottom - 0.5).length,
              lastBottom: last ? last.bottom - frame.top : 0,
              font: [...document.fonts].some(f => f.family.includes('OswaldLocal') && f.status === 'loaded'),
              text: slide.innerText.split(/\\s+/).filter(Boolean),
            };
          })};
        }""")
        await browser.close()
    return found


def check_result(found: list, slides: list, through: date) -> list:
    """Failed self-checks on the rendered conference slides as messages."""
    bad = []
    if [f["code"] for f in found] != [s["code"] for s in slides]:
        return [f"slides rendered {[f['code'] for f in found]}, expected {[s['code'] for s in slides]}"]
    for f, slide in zip(found, slides):
        code, n = slide["code"], len(slide["rows"])
        if f["rows"] != n or f["logos"] != n or f["broken"]:
            bad.append(f"{code}: {f['rows']} rows, {f['logos']} logos, {f['broken']} failed images; expected {n}")
        if f["outside"]:
            bad.append(f"{code}: elements cut off or overflowing: {f['outside']}")
        if f["rowOverlap"]:
            bad.append(f"{code}: {f['rowOverlap']} rows overlap")
        if not f["font"]:
            bad.append(f"{code}: Oswald did not load")
        if [w.lower() for w in f["text"]] != expected_text(slide, through):
            bad.append(f"{code}: unexpected text on the slide: {f['text'][:12]}...")
    return bad


class Command(BaseCommand):
    help = "Render the conference carousel: the conference rankings grid, then one slide per conference"

    def add_arguments(self, parser):
        parser.add_argument("--out", type=Path, required=True, help="Output directory")
        parser.add_argument("--api-url", default=None,
                            help="Site whose API supplies the data (https://macfax.org); default: this database")
        parser.add_argument("--date", type=date.fromisoformat, default=None, metavar="YYYY-MM-DD",
                            help="Stored Power 30 as-of date (default: the latest run)")
        parser.add_argument("--offline-logos", action="store_true", help="Use only logos already cached")

    def handle(self, *args, **opt):
        get = rankings.make_get(opt["api_url"])
        season_year = rankings.season_year_of(get("/api/rankings/", {"limit": 1})["results"][0]["season_display"])
        params = {"season": season_year, "limit": 365, "conference": 1}
        if opt["date"]:
            params["date"] = opt["date"].isoformat()
        power = get("/api/ncaa/power30/", params)
        rows_all = power["rankings"]
        if len(rows_all) != power["n_teams"]:
            raise CommandError(f"Power 30 API returned {len(rows_all)} of {power['n_teams']} teams")
        through = date.fromisoformat(power["as_of_date"])
        membership = season_conference_map(season_year)
        table, _, new_conf_logos = rankings.ranked_table(get, grid_rows(rows_all), season_year, opt["offline_logos"])

        slides = []
        for code, name in CAROUSEL_CONFERENCES:
            slides.append({"code": code, "name": name, "rows": conference_rows(rows_all, code)})

        # logos
        sides = [(r["team"]["slug"], r["team"]["name"]) for s in slides for r in s["rows"]]
        espn = espn_ids(slug for slug, _ in sides)
        cache, team_logos, missing = AssetCache(), {}, []
        try:
            for slug, name in sides:
                local_name, eid = espn.get(slug, (None, None))
                if not eid:
                    missing.append(f"{name} ({slug}): no ESPN id for this slug in the local database")
                    continue
                path = cache.logo(eid, slug, "default")
                if path is None:
                    missing.append(f"{name} (ESPN {eid}): ESPN has no logo")
                    continue
                team_logos[slug] = trimmed_png(path)
        finally:
            cache.save()
            self.stdout.write(cache.report())
        if missing:
            raise CommandError("Not rendering; missing:\n  " + "\n  ".join(sorted(set(missing))))
        for s in slides:
            path = rankings.cached_logo(s["code"], opt["offline_logos"])
            if path is None:
                raise CommandError(f"no conference logo for {s['code']}")
            s["mark"] = trimmed_png(path)
            s["mark_size"] = logo_size(s["mark"], 9000, (100, 88))
            for r in s["rows"]:
                r["logo"] = team_logos[r["team"]["slug"]]
                r["logo_size"] = logo_size(r["logo"], TEAM_LOGO_AREA, (70, 46))

        failed = check_data(slides, rows_all, membership)
        if failed:
            raise CommandError("Data check failed: " + "; ".join(failed))

        row_h = row_height(max(len(s["rows"]) for s in slides))
        out = Path(opt["out"]).expanduser().resolve()
        out.mkdir(parents=True, exist_ok=True)
        stem = f"conference_carousel_{through}"
        html_path = out / f"{stem}.html"
        brand, font = Power30Command()._brand(), FONT_FILE.read_bytes()
        html_path.write_text(build_html(table, slides, through, brand, font, row_h), encoding="utf-8")

        # slide 1: render_conference_rankings' own checks, on its own page
        solo = out / f"_slide1_{through}.html"
        solo.write_text(rankings.build_html(table, through, brand, font), encoding="utf-8")
        failed = rankings.check_result(asyncio.run(rankings.check_page(solo)), table, through)
        solo.unlink()
        found = asyncio.run(check_page(html_path))
        failed += check_dates(found["dates"], len(slides) + 1, through)
        failed += check_result(found["slides"], slides, through)
        if failed:
            raise CommandError("Self-check failed: " + "; ".join(failed))

        asyncio.run(_export_slides().export_format(html_path, "instagram"))
        export_dir = out / "export-instagram"
        names = ["conferences"] + [s["code"] for s in slides]
        paths = []
        for i, label in enumerate(names, 1):
            target = out / f"{stem}_{i:02d}_{label}.png"
            shutil.move(str(export_dir / f"slide-{i:02d}.png"), target)
            paths.append(target)
        export_dir.rmdir()
        from PIL import Image
        for path in paths:
            with Image.open(path) as image:
                if image.size != (WIDTH, HEIGHT):
                    raise CommandError(f"{path} is {image.size}, expected {WIDTH}x{HEIGHT}")

        with open(out / f"{stem}.csv", "w", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow(["conference", "conf_rank", "team", "power30_rank", "resume_score", "overall_record",
                             "conference_record"])
            for s in slides:
                for r in s["rows"]:
                    writer.writerow([s["code"], r["conf_rank"], r["team"]["name"], r["rank"], f"{r['score']:.3f}",
                                     r["overall_record"], r["conference_record"]])

        games = power["conference_games"]
        if games["fallback"]:
            with open(out / f"conference_games_fallback_{through}.csv", "w", newline="") as fh:
                writer = csv.writer(fh)
                writer.writerow(["id", "date", "home", "away", "neutral"])
                for g in games["fallback"]:
                    writer.writerow([g["id"], g["date"], g["home"], g["away"], g["neutral"]])

        source = opt["api_url"] or "local database"
        self.stdout.write(f"data: {source}; season {season_year}; all slides as of {through} (slide 1: the run's "
                          f"as-of AdjEM, {len(table)} conferences); rows {row_h}px")
        for s in slides:
            self.stdout.write(f"{s['code']:<5}{s['name']:<14}{len(s['rows']):>3} teams  top: "
                              f"{s['rows'][0]['team']['name']} {s['rows'][0]['conference_record']}")
        self.stdout.write(f"conference games with no ESPN flag counted by the membership+neutral rule: "
                          f"{len(games['fallback'])}; flagged conference but different conferences: "
                          f"{len(games['mismatch'])}; no usable score: {len(games['unscored'])}")
        for g in games["fallback"]:
            self.stdout.write(f"  fallback: {g['date']} {g['away']} @ {g['home']}")
        if new_conf_logos:
            self.stdout.write(f"newly cached conference logos: {', '.join(new_conf_logos)}")
        self.stdout.write(f"self-checks passed; wrote {len(paths)} slides to {out}")
