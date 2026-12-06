"""
Management command: render_week_in_review
The Week in Review slide (1080x1350) for a Monday-Sunday week: Team of the Week, Player of the Week and the
model's record. Scores: ncaa/analytics/week_review.py.

Usage (laptop; needs playwright's Chromium, as render_games_to_watch):
    python manage.py render_week_in_review --start 2026-11-23 --out ~/macfax-runs/wir --api-url https://macfax.org

Data (read-only): --api-url's /api/rankings/ (AdjEM, records), every team's /api/teams/<slug>/gamelog/ (scores,
possessions, venue), one /api/matchup/ (the home-court points) and /api/validation/weekly/ (the forecast log);
ESPN scoreboards and game summaries for the box lines. Responses are cached under <out>/cache/ (prod responses per
fetch day, ESPN summaries for good). ESPN team ids and the box model's training seasons come from the local database
(read only). The week must be over (its Sunday before today, US Eastern).

The model's record comes from the forecast log (validation app: snapshot_predictions before tip-off,
compute_validation_results after). When the log has no games that week the command stops, unless
--skip-model-record, which leaves that panel off the slide.

Writes to --out:
  wir_<start>.png / .html     the slide
  wir_<start>_teams.csv       every team with at least 2 D-I games, best first, and each game's inputs
  wir_<start>_players.csv     the top 50 players and each game's inputs
  wir_<start>_box_model.json  the fitted box model (coefficients, intercepts, clip ranges) used for the run
Self-checks: the week is over and every D-I game matched an ESPN box (listed otherwise; more than 2% unmatched
fails), the winners have at least 2 D-I games and the team a winning record, Oswald and both logos load, no text
overflows, the slide's text is exactly what was computed.
"""

import asyncio
import csv
import html
import json
import shutil
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import requests
from django.core.management.base import BaseCommand, CommandError
from PIL import Image

from ncaa.analytics.week_review import (MIN_GAMES, fit_box_model, game_level, pick_team, player_table,
                                        team_table)
from ncaa.management.commands.render_games_to_watch import date_range_label, logo_size
from ncaa.management.commands.render_power30 import (FONT_FILE, ROOT, AssetCache, Command as Power30Command,
                                                     _data_uri, _export_slides, espn_ids, season_of)
from ncaa.management.commands.render_viz import trimmed_png
from ncaa.utils.game_time import ET
from ncaa.utils.ncaa_api import ESPNAPIClient

TITLE = "WEEK IN REVIEW"
MAX_UNMATCHED = 0.02
TEAM_LOGO = (34000, (290, 250))     # (visible area px^2, max box) for logo_size
PLAYER_LOGO = (24000, (250, 220))


# ── Prod API ──────────────────────────────────────────────────────────────────────────────────────────────────

class ProdApi:
    """GETs against --api-url, cached under cache_dir (one folder per fetch day)."""

    def __init__(self, api_url: str, cache_dir: Path):
        self.api_url, self.cache = api_url.rstrip("/"), cache_dir
        self.cache.mkdir(parents=True, exist_ok=True)
        self.session = requests.Session()

    def get(self, path: str, params: dict = None, name: str = None):
        file = self.cache / f"{name}.json" if name else None
        if file and file.exists():
            return json.loads(file.read_text())
        try:
            response = self.session.get(self.api_url + path, params=params or {}, timeout=60)
        except requests.RequestException as err:
            raise CommandError(f"API request failed ({path}): {err}")
        if response.status_code != 200:
            raise CommandError(f"{response.status_code} from {response.url}")
        data = response.json()
        if file:
            file.write_text(json.dumps(data))
        return data


def week_team_games(logs: dict, ratings: dict, start: date, end: date, hca: float) -> tuple:
    """({slug: {"d1": [game dicts], "all": ['W'/'L' ...]}}, {(date, pair): {slug: side}}) for the week."""
    teams, pairs = {}, {}
    for slug, log in logs.items():
        for g in log["game_log"]:
            day = date.fromisoformat(g["game_date"])
            if not start <= day <= end:
                continue
            entry = teams.setdefault(slug, {"d1": [], "all": []})
            entry["all"].append(g["result"])
            opp = ratings.get(g["opponent_slug"])
            if not g.get("opponent_is_d1") or opp is None or slug not in ratings:
                continue
            side = {"date": g["game_date"], "opp_slug": g["opponent_slug"], "opp": opp["team_name"],
                    "opp_rank": opp["rank"], "opp_adj_em": opp["adj_em"], "site": g["home_away"],
                    "result": g["result"], "pts": g["pts"], "opp_pts": g["pts"] - g["margin"],
                    "margin": g["margin"], "poss": g["poss_team"], "poss_game": g["poss_game"]}
            side["level"] = game_level(g["margin"], g["poss_game"], g["home_away"], opp["adj_em"], hca)
            entry["d1"].append(side)
            pairs.setdefault((g["game_date"], frozenset((slug, g["opponent_slug"]))), {})[slug] = side
    return teams, pairs


def model_record(weekly: dict, start: date):
    """(wins, losses, average miss on the margin) for the week from /api/validation/weekly/, None when absent."""
    for week in weekly.get("weeks", []):
        if week["week_start"] == start.isoformat() and week["games"]:
            wins = round(week["winner_accuracy"] * week["games"])
            return wins, week["games"] - wins, week["spread_mae"]
    return None


# ── ESPN ──────────────────────────────────────────────────────────────────────────────────────────────────────

class EspnBoxes:
    """ESPN box lines for D-I games, matched on both teams' ESPN ids, game date or a day either side (as
    render_games_to_watch matches tip times). Scoreboards and summaries are cached under cache_dir."""

    def __init__(self, cache_dir: Path):
        self.cache = cache_dir
        self.cache.mkdir(parents=True, exist_ok=True)
        self.client = ESPNAPIClient()
        self.boards = {}

    def _cached(self, name: str, fetch):
        file = self.cache / f"{name}.json"
        if not file.exists():
            file.write_text(json.dumps(fetch()))
            time.sleep(0.25)
        return json.loads(file.read_text())

    def board(self, day: date) -> list:
        if day not in self.boards:
            self.boards[day] = self._cached(f"board_{day}", lambda: self.client.get_scoreboard(day))
        return self.boards[day]

    def event_id(self, day: date, espn_pair: set):
        for offset in (0, -1, 1):
            for event in self.board(day + timedelta(days=offset)):
                raw = event.get("_raw") or {}
                comps = (raw.get("competitions") or [{}])[0].get("competitors", [])
                if {str(c.get("team", {}).get("id")) for c in comps} == espn_pair:
                    return str(raw.get("id"))
        return None

    def rows(self, event: str) -> list:
        data = self._cached(f"summary_{event}", lambda: self.client.get_summary(event))
        return self.client.parse_player_box_score(data or {})


def player_games(pairs: dict, espn: dict, boxes: EspnBoxes) -> tuple:
    """(player-game dicts for every matched D-I game, [unmatched (date, teams)])."""
    out, unmatched = [], []
    for (day, pair), sides in sorted(pairs.items(), key=lambda kv: kv[0][0]):
        ids = {espn.get(s) for s in pair}
        event = None if None in ids or len(sides) != 2 else boxes.event_id(date.fromisoformat(day), ids)
        rows = boxes.rows(event) if event else []
        if not rows:
            unmatched.append((day, sorted(pair)))
            continue
        for slug, side in sides.items():
            opp_side = sides[side["opp_slug"]]
            played = [r for r in rows if r["espn_team_id"] == espn[slug] and not r["did_not_play"] and r["minutes"] > 0]
            length = (sum(r["minutes"] for r in played) / 5) or 40.0
            for r in played:
                out.append({**r, "athlete_id": r["espn_athlete_id"], "name": r["display_name"], "team": slug,
                            "date": day, "opp": side["opp"], "opp_adj_em": side["opp_adj_em"], "site": side["site"],
                            "result": side["result"], "score": f"{side['pts']}-{side['opp_pts']}",
                            "off_poss": side["poss"] * r["minutes"] / length,
                            "def_poss": opp_side["poss"] * r["minutes"] / length})
    return out, unmatched


# ── Slide ─────────────────────────────────────────────────────────────────────────────────────────────────────

SITE_WORDS = {"H": "vs", "A": "at", "N": "vs"}


def key_result_label(game: dict) -> str:
    """'W 84-64 vs Tennessee (neutral)'."""
    where = " (neutral)" if game["site"] == "N" else ""
    return f"{game['result']} {game['pts']}-{game['opp_pts']} {SITE_WORDS.get(game['site'], 'vs')} {game['opp']}{where}"


def stat_cells(player: dict) -> list:
    """[(value, label)] of the per-game line."""
    fg = 100.0 * player["fg_made"] / player["fg_attempted"] if player["fg_attempted"] else 0.0
    return [(f"{player['points']:.1f}", "PTS"), (f"{player['rebounds']:.1f}", "REB"),
            (f"{player['assists']:.1f}", "AST"), (f"{fg:.1f}", "FG%")]


def name_size(name: str) -> int:
    return 84 if len(name) <= 15 else 72 if len(name) <= 18 else 60 if len(name) <= 22 else 50


def line_size(text: str) -> int:
    """Font size for the record and key-result lines (650px wide)."""
    return 38 if len(text) <= 30 else 32 if len(text) <= 36 else 27


def slide_text(start: date, end: date, team: dict, player: dict, record) -> list:
    """[(kind, text)] in page order: what the slide must show, for the self-check."""
    text = [("title", TITLE), ("range", date_range_label(start, end)),
            ("label", "Team of the Week"), ("team", team["name"]),
            ("team-record", f"{team['wins']}-{team['losses']} this week"),
            ("label", "Key result"), ("key", key_result_label(team["key"])),
            ("label", "Player of the Week"), ("player", player["name"]),
            ("player-team", f"{player['team_name']} · {player['n']} games")]
    for value, label in stat_cells(player):
        text += [("stat", value), ("stat-label", label)]
    if record:
        wins, losses, miss = record
        text += [("label", "The model this week"), ("figure", f"{wins}-{losses}"), ("figure-label", "Straight up"),
                 ("figure", f"{miss:.1f}"), ("figure-label", "Avg miss on the margin")]
    return text


def build_html(start, end, team, player, record, logos: dict, brand_png: bytes, font_ttf: bytes) -> str:
    def t(kind, value, style=""):
        return f'<div class="{kind}" data-text="{kind}"{style}>{html.escape(value)}</div>'

    def logo(which, png):
        width, height = logos[which + "_size"]
        return f'<img class="logo" width="{width}" height="{height}" src="{_data_uri(png)}" alt="">'

    cells = "".join(f'<div class="cell">{t("stat", v)}{t("stat-label", lab)}</div>' for v, lab in stat_cells(player))
    model = ""
    if record:
        wins, losses, miss = record
        model = (f'<section>{t("label", "The model this week")}<div class="figures">'
                 f'<div class="cell">{t("figure", f"{wins}-{losses}")}{t("figure-label", "Straight up")}</div>'
                 f'<div class="cell">{t("figure", f"{miss:.1f}")}{t("figure-label", "Avg miss on the margin")}</div>'
                 f'</div></section>')
    return f"""<!DOCTYPE html>
<!-- slides: .slide -->
<html><head><meta charset="utf-8"><style>
@font-face {{ font-family: 'OswaldLocal'; font-weight: 200 700;
  src: url({_data_uri(font_ttf, "font/ttf")}) format('truetype'); }}
* {{ margin: 0; padding: 0; box-sizing: border-box; }}
body {{ background: #fff; }}
.slide {{ position: relative; width: 1080px; height: 1350px; overflow: hidden; background: #fff;
  font-family: 'OswaldLocal'; color: #111827; }}
.head {{ position: absolute; top: 0; left: 0; width: 100%; height: 176px; background: #000; color: #fff; }}
.brand {{ position: absolute; top: 36px; left: 40px; width: 96px; }}
.title {{ position: absolute; top: 20px; left: 150px; right: 150px; text-align: center; font-size: 84px;
  line-height: 110px; font-weight: 700; letter-spacing: 3px; white-space: nowrap; }}
.range {{ position: absolute; top: 128px; width: 100%; text-align: center; font-size: 26px; font-weight: 400;
  letter-spacing: 2px; color: #9aa0a6; }}
.body {{ position: absolute; top: 176px; left: 0; width: 1080px; height: 1174px; display: flex;
  flex-direction: column; justify-content: space-evenly; padding: 10px 60px 20px; }}
.body.two {{ justify-content: center; gap: 70px; }}
section {{ border-top: 1px solid #e5e7eb; padding-top: 22px; }}
section:first-child {{ border-top: none; }}
.label {{ font-size: 26px; letter-spacing: 3px; text-transform: uppercase; color: #6b7280; font-weight: 500;
  white-space: nowrap; }}
.row {{ display: flex; align-items: center; margin-top: 16px; }}
.mark {{ width: 300px; flex: none; display: flex; justify-content: center; align-items: center; }}
.logo {{ display: block; }}
.info {{ flex: 1; min-width: 0; padding-left: 30px; }}
.team, .player {{ font-weight: 700; line-height: 1.1; white-space: nowrap; }}
.team-record, .player-team {{ color: #6b7280; margin-top: 6px; white-space: nowrap; }}
.info .label {{ margin-top: 26px; font-size: 22px; }}
.key {{ font-weight: 500; margin-top: 4px; white-space: nowrap; }}
.stats {{ display: flex; gap: 40px; margin-top: 24px; }}
.cell {{ text-align: center; }}
.stat {{ font-size: 66px; font-weight: 700; line-height: 1; white-space: nowrap; }}
.stat-label, .figure-label {{ font-size: 22px; letter-spacing: 2px; text-transform: uppercase; color: #6b7280;
  margin-top: 8px; white-space: nowrap; }}
.figures {{ display: flex; justify-content: space-around; margin-top: 18px; }}
.figure {{ font-size: 88px; font-weight: 700; line-height: 1; white-space: nowrap; }}
</style></head><body>
<div class="slide">
<div class="head">
<img class="brand" src="{_data_uri(brand_png)}" alt="">
{t("title", TITLE)}
{t("range", date_range_label(start, end))}
</div>
<div class="body{"" if record else " two"}">
<section>{t("label", "Team of the Week")}
<div class="row"><div class="mark">{logo("team", logos["team"])}</div><div class="info">
{t("team", team["name"], f' style="font-size: {name_size(team["name"])}px"')}
{t("team-record", rec := f"{team['wins']}-{team['losses']} this week", f' style="font-size: {line_size(rec)}px"')}
{t("label", "Key result")}{t("key", key := key_result_label(team["key"]), f' style="font-size: {line_size(key)}px"')}
</div></div></section>
<section>{t("label", "Player of the Week")}
<div class="row"><div class="mark">{logo("player", logos["player"])}</div><div class="info">
{t("player", player["name"], f' style="font-size: {name_size(player["name"])}px"')}
{t("player-team", pt := f"{player['team_name']} · {player['n']} games", f' style="font-size: {line_size(pt)}px"')}
<div class="stats">{cells}</div>
</div></div></section>
{model}
</div>
</div>
</body></html>
"""


async def check_page(html_path: Path) -> dict:
    from playwright.async_api import async_playwright

    async with async_playwright() as p:
        browser = await _export_slides().launch(p)
        page = await browser.new_page(viewport={"width": 1080, "height": 1350})
        await page.goto(html_path.resolve().as_uri(), wait_until="networkidle")
        found = await page.evaluate("""async () => {
          await document.fonts.ready;
          const images = [...document.querySelectorAll('img')];
          await Promise.all(images.map(i => i.decode().catch(() => null)));
          const slide = document.querySelector('.slide').getBoundingClientRect();
          const body = document.querySelector('.body');
          const overflow = [...document.querySelectorAll('[data-text]')].filter(e => {
            const box = e.getBoundingClientRect();
            const parent = e.parentElement.getBoundingClientRect();
            return e.scrollWidth > e.clientWidth + 1 || box.right > parent.right + 1 || box.left < slide.left
              || box.right > slide.right || box.bottom > slide.bottom;
          }).map(e => e.textContent);
          return {
            logos: images.filter(i => i.classList.contains('logo')).length,
            broken: images.filter(i => !(i.complete && i.naturalWidth > 0)).length,
            overflow, tall: body.scrollHeight > body.clientHeight + 1,
            font: [...document.fonts].some(f => f.family.includes('OswaldLocal') && f.status === 'loaded'),
            text: [...document.querySelectorAll('[data-text]')].map(e => [e.dataset.text, e.textContent]),
          };
        }""")
        await browser.close()
    return found


def check_result(found: dict, expected: list) -> list:
    bad = []
    if found["logos"] != 2 or found["broken"]:
        bad.append(f"{found['logos']} logos, {found['broken']} images failed to load")
    if found["overflow"]:
        bad.append(f"text overflows: {found['overflow']}")
    if found["tall"]:
        bad.append("the sections are taller than the slide")
    if not found["font"]:
        bad.append("Oswald did not load")
    if [tuple(x) for x in found["text"]] != [tuple(x) for x in expected]:
        bad.append(f"slide text {found['text']} differs from {expected}")
    return bad


# ── Command ───────────────────────────────────────────────────────────────────────────────────────────────────

class Command(BaseCommand):
    help = "Render the Week in Review slide (Team and Player of the Week, the model's record) as a 1080x1350 PNG"

    def add_arguments(self, parser):
        parser.add_argument("--start", type=date.fromisoformat, required=True, metavar="YYYY-MM-DD",
                            help="The week's Monday")
        parser.add_argument("--out", type=Path, required=True, help="Output directory")
        parser.add_argument("--api-url", default="https://macfax.org", help="Site the data comes from")
        parser.add_argument("--skip-model-record", action="store_true",
                            help="Leave the model's record off when the forecast log has no games that week")

    def handle(self, *args, **opt):
        start = opt["start"]
        if start.weekday() != 0:
            raise CommandError(f"--start {start} is a {start:%A}; a week starts on Monday")
        end = start + timedelta(days=6)
        if end >= datetime.now(ET).date():
            raise CommandError(f"The week {start}..{end} is not over yet (Sunday must be before today, ET)")
        season_year = season_of(start)
        out = Path(opt["out"]).expanduser().resolve()
        out.mkdir(parents=True, exist_ok=True)
        stem = f"wir_{start}"
        api = ProdApi(opt["api_url"], out / "cache" / f"prod-{datetime.now(ET).date()}")

        rankings = api.get("/api/rankings/", {"season": season_year}, "rankings")["results"]
        ratings = {r["team_slug"]: r for r in rankings}
        weekly = api.get("/api/validation/weekly/", {"season": season_year}, "validation_weekly")
        record = model_record(weekly, start)
        if record is None and not opt["skip_model_record"]:
            raise CommandError(f"The forecast log ({opt['api_url']}/api/validation/weekly/) has no games for the "
                               f"week of {start}; pass --skip-model-record to render without the model's record")
        top = [r["team_slug"] for r in rankings[:2]]
        hca = api.get("/api/matchup/", {"teamA": top[0], "teamB": top[1], "site": "home"},
                      "matchup_hca")["metadata"]["hca_points"]
        logs = {slug: api.get(f"/api/teams/{slug}/gamelog/", {"season": season_year}, f"gamelog_{slug}")
                for slug in ratings}

        team_games, pairs = week_team_games(logs, ratings, start, end, hca)
        teams = team_table(team_games)
        for row in teams:
            row["name"] = ratings[row["slug"]]["team_name"]
        team = pick_team(teams)
        if team is None:
            raise CommandError(f"No team with {MIN_GAMES}+ D-I games and a winning record in {start}..{end}")

        espn = {slug: str(eid) for slug, (_, eid) in espn_ids(ratings).items() if eid}
        games, unmatched = player_games(pairs, espn, EspnBoxes(out / "cache" / "espn"))
        if len(unmatched) > MAX_UNMATCHED * len(pairs):
            raise CommandError(f"{len(unmatched)} of {len(pairs)} D-I games have no ESPN box: {unmatched[:10]}")
        self.stdout.write("fitting the box model ...")
        model = fit_box_model(season_year)
        players, centre = player_table(games, model)
        if not players:
            raise CommandError(f"No player with {MIN_GAMES}+ D-I games in {start}..{end}")
        player = players[0]
        player["team_name"] = ratings[player["team"]]["team_name"]

        model_file = out / f"{stem}_box_model.json"
        model_file.write_text(json.dumps({**model, "week": [str(start), str(end)], "centre": centre,
                                          "fitted_at": datetime.now(ET).isoformat()}, indent=1))
        self._write_teams(out / f"{stem}_teams.csv", teams)
        self._write_players(out / f"{stem}_players.csv", players[:50], ratings)

        logos = self._logos({"team": team["slug"], "player": player["team"]}, ratings)
        expected = slide_text(start, end, team, player, record)
        html_path = out / f"{stem}.html"
        html_path.write_text(build_html(start, end, team, player, record, logos, Power30Command()._brand(),
                                        FONT_FILE.read_bytes()), encoding="utf-8")
        failed = check_result(asyncio.run(check_page(html_path)), expected)
        if failed:
            raise CommandError("Self-check failed: " + "; ".join(failed))
        asyncio.run(_export_slides().export_format(html_path, "instagram"))
        png = out / f"{stem}.png"
        export_dir = out / "export-instagram"
        shutil.move(str(export_dir / "slide-01.png"), png)
        export_dir.rmdir()
        with Image.open(png) as image:
            if image.size != (1080, 1350):
                raise CommandError(f"{png} is {image.size}, expected 1080x1350")

        self.stdout.write(f"data: {opt['api_url']} (cache {api.cache})  HCA {hca}  week {start}..{end}")
        self.stdout.write(f"D-I games {len(pairs)}, ESPN boxes {len(pairs) - len(unmatched)}"
                          + (f"; unmatched {unmatched}" if unmatched else ""))
        self.stdout.write(f"box model: {model['n_train']} training rows {model['training_years'][0]}-"
                          f"{model['training_years'][-1]}, R2 off {model['off']['r2_train']:.3f} def "
                          f"{model['def']['r2_train']:.3f} -> {model_file}")
        self.stdout.write("Team of the Week (top 5; * = winning record):")
        for row in teams[:5]:
            self.stdout.write(f"  {'*' if row['eligible'] else ' '} {row['name']} {row['score']:+.1f} "
                              f"({row['wins']}-{row['losses']}, {row['n']} D-I)  key: {key_result_label(row['key'])}")
        self.stdout.write("Player of the Week (top 5):")
        for row in players[:5]:
            self.stdout.write(f"    {row['name']} ({ratings[row['team']]['team_name']}) {row['score']:+.1f}/g  "
                              f"{row['points']:.1f} pts {row['rebounds']:.1f} reb {row['assists']:.1f} ast  "
                              f"{row['n']} games")
        self.stdout.write("model record: " + (f"{record[0]}-{record[1]}, avg miss {record[2]:.1f}" if record
                                              else "none in the forecast log (panel left off)"))
        self.stdout.write(f"self-checks passed; wrote {png}")

    def _logos(self, slugs: dict, ratings: dict) -> dict:
        espn = espn_ids(slugs.values())
        cache, logos = AssetCache(), {}
        try:
            for which, slug in slugs.items():
                name, eid = espn.get(slug, (None, None))
                path = cache.logo(eid, slug, "default") if eid else None
                if path is None:
                    raise CommandError(f"No logo for {ratings[slug]['team_name']} ({slug})")
                logos[which] = trimmed_png(path)
                area, box = TEAM_LOGO if which == "team" else PLAYER_LOGO
                logos[which + "_size"] = logo_size(logos[which], area, box)
        finally:
            cache.save()
        self.stdout.write(f"logos: {(ROOT / 'tools' / 'assets' / 'logos').relative_to(ROOT)}")
        return logos

    def _write_teams(self, path: Path, teams: list) -> None:
        with open(path, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["rank", "team", "score", "eligible", "week_record", "d1_games", "date", "site", "result",
                        "score_line", "opponent", "opp_rank", "opp_adj_em", "margin", "possessions", "game_level"])
            for i, row in enumerate(teams, 1):
                for g in row["games"]:
                    w.writerow([i, row["name"], f"{row['score']:.2f}", row["eligible"],
                                f"{row['wins']}-{row['losses']}", row["n"], g["date"], g["site"], g["result"],
                                f"{g['pts']}-{g['opp_pts']}", g["opp"], g["opp_rank"], f"{g['opp_adj_em']:.2f}",
                                g["margin"], f"{g['poss_game']:.1f}", f"{g['level']:.2f}"])

    def _write_players(self, path: Path, players: list, ratings: dict) -> None:
        with open(path, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["rank", "player", "team", "score", "per100", "games", "date", "site", "result", "score_line",
                        "opponent", "opp_adj_em", "min", "pts", "reb", "oreb", "ast", "stl", "blk", "tov", "pf",
                        "fg", "fg3", "ft", "off_poss", "o_per100", "d_per100", "impact"])
            for i, row in enumerate(players, 1):
                for g in row["games"]:
                    w.writerow([i, row["name"], ratings[row["team"]]["team_name"], f"{row['score']:.2f}",
                                f"{row['per100']:.2f}", row["n"], g["date"], g["site"], g["result"], g["score"],
                                g["opp"], f"{g['opp_adj_em']:.2f}", f"{g['minutes']:.1f}", g["points"],
                                g["rebounds"], g["offensive_rebounds"], g["assists"], g["steals"], g["blocks"],
                                g["turnovers"], g["fouls"], f"{g['fg_made']}-{g['fg_attempted']}",
                                f"{g['fg3_made']}-{g['fg3_attempted']}", f"{g['ft_made']}-{g['ft_attempted']}",
                                f"{g['off_poss']:.1f}", f"{g['o']:.2f}", f"{g['d']:.2f}", f"{g['impact']:.2f}"])
