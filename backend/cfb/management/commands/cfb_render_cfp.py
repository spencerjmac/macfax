"""
cfb_render_cfp: two Instagram carousels (1080x1350) from the V0-3 JSON. Render only: no DB reads or writes.

    python manage.py cfb_render_cfp --in ~/macfax-runs/cfb-v0/v0-3 --out ~/macfax-runs/cfb-v0/v0-4

(1) bracket_slide1: the full bracket with our picks.
(2) first_round_slide1..5: cover, then one slide per first-round game (projected score, winner marked).

Needs backend/requirements-dev.txt and Google Chrome or playwright's Chromium. Logos and the tile-colour rules
are render_power30's (tools/assets/logos, fetched from ESPN when missing: ESPN school ids are the same across
sports); team colours come from the input JSON. On the bracket, a pick by under LEAN_BELOW points is marked
"Lean". No percentages or probabilities anywhere (self-checked), because L1 v0 failed the probability bar.
"""

import asyncio
import json
import shutil
from datetime import date
from html import escape
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from PIL import Image

from cfb.cfp import LEAN_BELOW
from ncaa.management.commands.render_power30 import (FONT_FILE, AssetCache, Command as Power30Command,
                                                     _data_uri, _export_slides, pick_style)

TITLE_GAME = "Las Vegas, Jan 25"
BANNED = ("%", "percent", "probab", "odds", "chance")

# Layout of the bracket slide: four columns of game cards.
COL_X = (30, 298, 566, 834)
CARD_W, CARD_H, CARD_GAP = 216, 60, 4
POD_TOP, POD_H = 232, 230
QF_ORDER = ("QF-PEACH", "QF-ROSE", "QF-FIESTA", "QF-COTTON")


def is_lean(game: dict) -> bool:
    return game["favorite_by"] < LEAN_BELOW


def short_date(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d:%a}, {d:%b} {d.day}"


def champion_path(games: list, champion: str) -> set:
    return {g["slot"] for g in games if champion in (g["home"]["school"], g["away"]["school"])}


class Art:
    """Team tiles (colour + logo) and page chrome shared by every slide."""

    def __init__(self, teams: list):
        cache = AssetCache()
        self.tiles = {}
        for t in teams:
            eid, slug = str(t["espn_id"]), t["slug"]
            default = cache.logo(eid, slug, "default")
            if default is None:
                raise CommandError(f"ESPN has no logo for {t['school']} ({eid})")
            dark = cache.logo(eid, slug, "dark")
            with Image.open(default) as first:
                style = pick_style(t["color"].lstrip("#"), (t["alt_color"] or "").lstrip("#") or None, first,
                                   Image.open(dark) if dark else None)
            if style is None:
                raise CommandError(f"no usable colour for {t['school']}")
            logo = cache.logo(eid, slug, style["variant"])
            self.tiles[t["school"]] = (style, _data_uri(logo.read_bytes()))
        self.new = cache.new
        self.brand = _data_uri(Power30Command()._brand())

    def tile(self, team: dict, size: int, seed: bool = True) -> str:
        style, uri = self.tiles[team["school"]]
        pad = max(5, size // 9)
        chip = f'<span class="seed" style="font-size:{max(14, size // 9)}px">{team["seed"]}</span>' if seed else ""
        return (f'<span class="tile" style="width:{size}px;height:{size}px;background:#{style["bg"]}">'
                f'<img class="{"outline" if style["outline"] else ""}" src="{uri}" alt="" '
                f'style="left:{pad}px;top:{pad}px;width:{size - 2 * pad}px;height:{size - 2 * pad}px">{chip}</span>')

    def head(self, title: str, sub: str) -> str:
        return (f'<img class="brand" src="{self.brand}" alt=""><h1>{escape(title)}</h1>'
                f'<div class="sub">{escape(sub)}</div>')


def bracket_slide(art: Art, data: dict) -> str:
    games = {g["slot"]: g for g in data["games"]}
    path = champion_path(data["games"], data["champion_pick"])
    centers = {}
    for i, slot in enumerate(QF_ORDER):
        mid = POD_TOP + i * POD_H + POD_H // 2
        centers[slot] = mid - 14
        feeder = games[slot]["away"]["school"]  # the first-round winner sits in the quarterfinal's lower slot
        r1 = next(g for g in data["games"] if g["round"] == "first_round" and g["pick"] == feeder)
        centers[r1["slot"]] = centers[slot] + (CARD_H + CARD_GAP) // 2
    centers["SF-1"] = (centers["QF-PEACH"] + centers["QF-ROSE"]) // 2
    centers["SF-2"] = (centers["QF-FIESTA"] + centers["QF-COTTON"]) // 2
    centers["FINAL"] = (centers["SF-1"] + centers["SF-2"]) // 2
    column = {"first_round": 0, "quarterfinal": 1, "semifinal": 2, "championship": 3}

    def slot_center(game_slot: str, index: int) -> int:
        return centers[game_slot] + (-1 if index == 0 else 1) * (CARD_H + CARD_GAP) // 2

    cards, lines = [], []
    for g in data["games"]:
        x = COL_X[column[g["round"]]]
        for i, team in enumerate((g["home"], g["away"])):
            won = team["school"] == g["pick"]
            lean = '<span class="lean">LEAN</span>' if won and is_lean(g) else ""
            cards.append(f'<div class="card{" win" if won else " out"}" style="left:{x}px;'
                         f'top:{slot_center(g["slot"], i) - CARD_H // 2}px">{art.tile(team, CARD_H - 4)}'
                         f'<span class="name">{escape(team["school"])}</span>{lean}</div>')
        if g["round"] == "quarterfinal":
            cards.append(f'<div class="bowl" style="left:{x}px;top:{slot_center(g["slot"], 0) - CARD_H // 2 - 24}px">'
                         f'{escape(g["bowl"])}</div>')
    for g in data["games"]:
        for nxt in data["games"]:
            if column[nxt["round"]] != column[g["round"]] + 1:
                continue
            for i, team in enumerate((nxt["home"], nxt["away"])):
                if team["school"] == g["pick"]:
                    x1, x2 = COL_X[column[g["round"]]] + CARD_W, COL_X[column[nxt["round"]]]
                    y1 = slot_center(g["slot"], 0 if g["home"]["school"] == g["pick"] else 1)
                    y2, xm = slot_center(nxt["slot"], i), (x1 + x2) // 2
                    on_path = team["school"] == data["champion_pick"] and g["slot"] in path
                    lines.append(f'<path d="M{x1},{y1} H{xm} V{y2} H{x2}" class="{"hot" if on_path else ""}"/>')
    heads = "".join(f'<div class="col" style="left:{x}px">{label}</div>' for x, label in
                    zip(COL_X, ("FIRST ROUND", "QUARTERFINAL", "SEMIFINAL", "TITLE GAME")))
    where = f'<div class="bowl" style="left:{COL_X[3]}px;top:{centers["FINAL"] + CARD_H + 16}px">{TITLE_GAME}</div>'
    champ = next(t for t in data["teams"] if t["school"] == data["champion_pick"])
    return f"""<div class="slide">{art.head("THE MACFAX BRACKET", "2026-27 College Football Playoff · our picks")}
{heads}<svg class="wires" viewBox="0 0 1080 1350">{"".join(lines)}</svg>{"".join(cards)}{where}
<div class="champ">{art.tile(champ, 128)}<span class="champtext"><span class="kicker">OUR CHAMPION</span>
<span class="champname">{escape(champ["school"].upper())}</span></span></div></div>"""


def cover_slide(art: Art, data: dict) -> str:
    rows = "".join(
        f'<div class="match">{art.tile(g["away"], 240)}<span class="mid"><span class="at">at</span>'
        f'<span class="when">{short_date(g["date"])}</span></span>{art.tile(g["home"], 240)}</div>'
        for g in data["games"])
    return f"""<div class="slide">{art.head("CFP FIRST ROUND", "projected scores and our picks")}
<div class="matches">{rows}</div></div>"""


def game_slide(art: Art, g: dict) -> str:
    score = g["projected_score"]
    cols = ""
    for side in ("away", "home"):
        t = g[side]
        won = t["school"] == g["pick"]
        tag = '<span class="winner">WINNER</span>' if won else ""
        cols += (f'<div class="side{" win" if won else ""}">{tag}{art.tile(t, 430)}'
                 f'<div class="school">({t["seed"]}) {escape(t["school"])}</div>'
                 f'<div class="role">{"HOST" if side == "home" else "VISITOR"}</div>'
                 f'<div class="proj">PROJECTED SCORE</div><div class="score">{score[side]}</div></div>')
    return f"""<div class="slide">{art.head("FIRST ROUND", f"{short_date(g['date'])} · {g['site']}")}
<div class="sides">{cols}</div></div>"""


def build_html(slides: list, font_ttf: bytes) -> str:
    return f"""<!DOCTYPE html>
<!-- slides: .slide -->
<html><head><meta charset="utf-8"><style>
@font-face {{ font-family: 'OswaldLocal'; font-weight: 200 700;
  src: url({_data_uri(font_ttf, "font/ttf")}) format('truetype'); }}
* {{ margin: 0; padding: 0; box-sizing: border-box; }}
body {{ background: #0b1220; }}
.slide {{ position: relative; width: 1080px; height: 1350px; overflow: hidden; background: #0b1220;
  font-family: 'OswaldLocal'; color: #f8fafc; }}
.brand {{ position: absolute; top: 36px; left: 36px; width: 78px; }}
h1 {{ position: absolute; top: 28px; left: 130px; right: 130px; text-align: center; font-size: 68px;
  line-height: 92px; font-weight: 700; letter-spacing: 3px; white-space: nowrap; }}
.sub {{ position: absolute; top: 122px; width: 100%; text-align: center; font-size: 28px; font-weight: 300;
  letter-spacing: 2px; color: #8d9bb5; }}
.tile {{ position: relative; display: inline-block; flex: none; border-radius: 10px;
  box-shadow: inset 0 0 0 1px rgba(255,255,255,0.18); }}
.tile img {{ position: absolute; object-fit: contain; }}
.tile img.outline {{ filter: drop-shadow(2px 0 0 #fff) drop-shadow(-2px 0 0 #fff) drop-shadow(0 2px 0 #fff)
  drop-shadow(0 -2px 0 #fff); }}
.seed {{ position: absolute; left: 3px; top: 3px; min-width: 22px; padding: 0 4px; border-radius: 5px;
  background: rgba(0,0,0,0.75); text-align: center; font-weight: 500; line-height: 1.4; }}

.col {{ position: absolute; top: 184px; width: {CARD_W}px; text-align: center; font-size: 21px; font-weight: 500;
  letter-spacing: 2px; color: #409080; }}
.wires {{ position: absolute; top: 0; left: 0; width: 1080px; height: 1350px; fill: none; }}
.wires path {{ stroke: #243149; stroke-width: 3px; }}
.wires path.hot {{ stroke: #70c070; stroke-width: 4px; }}
.card {{ position: absolute; width: {CARD_W}px; height: {CARD_H}px; display: flex; align-items: center;
  gap: 10px; padding: 2px; border-radius: 12px; background: #131c2e; border: 1px solid #243149; }}
.card.win {{ background: #1b2740; border: 2px solid #409080; padding: 1px; }}
.card.out .tile {{ opacity: 0.45; }}
.card.out .name {{ color: #8d9bb5; font-weight: 400; }}
.name {{ font-size: 24px; font-weight: 600; white-space: nowrap; }}
.lean {{ position: absolute; right: 4px; top: -13px; padding: 0 6px; border-radius: 6px; background: #0b1220;
  border: 2px solid #70c070; color: #70c070; font-size: 13px; font-weight: 600; letter-spacing: 2px;
  line-height: 19px; }}
.bowl {{ position: absolute; width: {CARD_W}px; text-align: center; font-size: 17px; font-weight: 300;
  letter-spacing: 1px; color: #8d9bb5; }}
.champ {{ position: absolute; top: 1156px; left: 30px; right: 30px; height: 160px; display: flex;
  align-items: center; justify-content: center; gap: 36px; border-radius: 18px; background: #131c2e;
  border: 2px solid #70c070; }}
.champtext {{ display: flex; flex-direction: column; }}
.kicker {{ font-size: 24px; font-weight: 500; letter-spacing: 5px; color: #70c070; }}
.champname {{ font-size: 72px; font-weight: 700; letter-spacing: 3px; line-height: 90px; }}

.matches {{ position: absolute; top: 190px; width: 100%; }}
.match {{ display: flex; align-items: center; justify-content: center; gap: 50px; height: 285px; }}
.mid {{ width: 240px; display: flex; flex-direction: column; align-items: center; }}
.at {{ font-size: 64px; font-weight: 300; line-height: 84px; color: #c2cde0; }}
.when {{ font-size: 32px; color: #8d9bb5; }}

.sides {{ position: absolute; top: 214px; bottom: 36px; left: 30px; right: 30px; display: flex;
  justify-content: space-between; }}
.side {{ position: relative; width: 498px; display: flex; flex-direction: column; align-items: center;
  justify-content: center; border-radius: 22px; background: #131c2e; border: 4px solid #131c2e; }}
.side.win {{ border-color: #70c070; }}
.winner {{ position: absolute; top: -25px; left: 50%; transform: translateX(-50%); padding: 0 22px;
  border-radius: 8px; background: #70c070; color: #0b1220; font-size: 28px; font-weight: 700;
  letter-spacing: 4px; line-height: 46px; }}
.school {{ margin-top: 30px; font-size: 56px; font-weight: 600; line-height: 80px; white-space: nowrap; }}
.role {{ font-size: 26px; letter-spacing: 6px; line-height: 34px; color: #8d9bb5; }}
.proj {{ margin-top: 64px; font-size: 24px; letter-spacing: 5px; line-height: 32px; color: #409080; }}
.score {{ font-size: 250px; font-weight: 700; line-height: 300px; }}
.side:not(.win) .score {{ color: #8d9bb5; }}
</style></head><body>
{"".join(slides)}
</body></html>
"""


async def check_page(html_path: Path) -> list:
    """Per slide: visible text, broken images, text spilling outside the slide, and whether the font loaded."""
    from playwright.async_api import async_playwright

    export_slides = _export_slides()
    async with async_playwright() as p:
        browser = await export_slides.launch(p)
        page = await browser.new_page(viewport={"width": 1080, "height": 1350})
        await page.goto(html_path.resolve().as_uri(), wait_until="networkidle")
        found = await page.evaluate("""async () => {
          await document.fonts.ready;
          await Promise.all([...document.images].map(i => i.decode().catch(() => null)));
          const font = [...document.fonts].some(f => f.family.includes('OswaldLocal') && f.status === 'loaded');
          return [...document.querySelectorAll('.slide')].map(slide => {
            const box = slide.getBoundingClientRect();
            const spill = [...slide.querySelectorAll('span, div, h1')].filter(el => {
              const r = el.getBoundingClientRect();
              const outside = r.right > box.right + 1 || r.left < box.left - 1 || r.bottom > box.bottom + 1;
              const clipped = el.matches('.card, .name, .school, h1')
                && el.scrollWidth > el.clientWidth + 1 && el.clientWidth > 0;
              return outside || clipped;
            }).map(el => el.className || el.tagName);
            return {font, spill, text: slide.innerText,
                    broken: [...slide.querySelectorAll('img')].filter(i => !i.naturalWidth).length};
          });
        }""")
        await browser.close()
    return found


def check_result(found: list, expected: int) -> list:
    bad = [] if len(found) == expected else [f"{len(found)} slides, expected {expected}"]
    for i, slide in enumerate(found, 1):
        if not slide["font"]:
            bad.append(f"slide {i}: Oswald did not load")
        if slide["broken"]:
            bad.append(f"slide {i}: {slide['broken']} images failed to load")
        if slide["spill"]:
            bad.append(f"slide {i}: text overflows ({', '.join(slide['spill'])})")
        words = slide["text"].lower()
        if hit := [b for b in BANNED if b in words]:
            bad.append(f"slide {i}: banned text {hit}")
    return bad


class Command(BaseCommand):
    help = "Render the CFP bracket and first-round carousels as 1080x1350 PNGs"

    def add_arguments(self, parser):
        runs = Path.home() / "macfax-runs" / "cfb-v0"
        parser.add_argument("--in", dest="src", default=str(runs / "v0-3"))
        parser.add_argument("--out", default=str(runs / "v0-4"))

    def handle(self, *args, **opt):
        src, out = Path(opt["src"]).expanduser(), Path(opt["out"]).expanduser().resolve()
        bracket = json.loads((src / "bracket.json").read_text())
        first = json.loads((src / "matchups_first_round.json").read_text())
        out.mkdir(parents=True, exist_ok=True)
        art = Art(bracket["teams"])
        carousels = {
            "bracket": [bracket_slide(art, bracket)],
            "first_round": [cover_slide(art, first)] + [game_slide(art, g) for g in first["games"]],
        }
        written, failed = [], []
        for name, slides in carousels.items():
            html_path = out / f"{name}.html"
            html_path.write_text(build_html(slides, FONT_FILE.read_bytes()), encoding="utf-8")
            failed += [f"{name} {m}" for m in check_result(asyncio.run(check_page(html_path)), len(slides))]
            export_dir = out / "export-instagram"
            shutil.rmtree(export_dir, ignore_errors=True)
            asyncio.run(_export_slides().export_format(html_path, "instagram"))
            for i in range(1, len(slides) + 1):
                png = out / f"{name}_slide{i}.png"
                shutil.move(str(export_dir / f"slide-{i:02d}.png"), png)
                with Image.open(png) as im:
                    if im.size != (1080, 1350):
                        failed.append(f"{png.name} is {im.size}")
                written.append(png)
            export_dir.rmdir()
        if art.new:
            self.stdout.write(f"newly cached logos: {', '.join(sorted(art.new.values()))} (tools/assets)")
        for png in written:
            self.stdout.write(str(png))
        if failed:
            raise CommandError("Self-check failed (PNGs written for inspection): " + "; ".join(failed))
        self.stdout.write("self-checks passed")
