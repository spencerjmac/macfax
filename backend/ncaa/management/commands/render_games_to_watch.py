"""
Management command: render_games_to_watch
1080x1350 slides of the week's unplayed D-I v D-I games worth watching (ncaa/analytics/watchability.py).

Usage (laptop only; needs backend/requirements-dev.txt and Google Chrome or playwright's Chromium):
    python manage.py render_games_to_watch --start 2026-12-06 --days 7 --out ~/macfax-runs/gtw \\
        [--api-url https://macfax.org]

The schedule (games, neutral sites) always comes from the local database. Tip times come from ESPN's
scoreboard when it lists the same two teams (within a day of the game date) with a valid time; only
when ESPN has none is the NCAA feed's time used, and those games are listed in the output. The NCAA feed
gets some times badly wrong (evening games at 1-3 AM ET); a game with no valid time from either is left
out, as is one whose tip time has passed. The daily job does not load future games; load the window first:
    python manage.py ingest_gamelogs --season 2027 --start 2026-12-06 --end 2026-12-12
    python manage.py backfill_neutral_flags --season 2027 --start 2026-12-06 --end 2026-12-12
Re-run both before rendering: games get moved and times get set.

AdjEM and win probability come from the local ratings and forecast_game_unrounded, or with --api-url
from that site's /api/rankings/ and /api/matchup/ (the same forecast, rounded to 0.1%).

Selection: select_games, using AdjEM ranks and the AP poll (ncaa/utils/ap_poll.py). The games are listed by
tip time, at most 8 a slide, split evenly. Logos are render_power30's cache (tools/assets/logos,
light-background variant); missing ones are fetched from ESPN, cached and listed.

Each team shows its overall record (all games, as the rankings pages show it) under its logo, with "#n"
before it for a team in the AP Top 25 (no poll found: no ranks and a warning, and no game qualifies by AP
rank). With --show-ranks the "#n" is the latest stored Power 30 run's top 30 instead; those ranks come from
the local database, or from --api-url's /api/ncaa/power30/. The selection uses the AP poll either way.

Logos are sized by visible area, so a thin wide logo is no smaller to the eye than a blocky one.

Writes <out>/games_to_watch_<start>.html, _slide<n>.png and _list.csv (the chosen games and the 20 best by
watchability). Self-checks: the game count and per-team maximum, every tip inside the date range, every logo
and the font load, no text besides title, date range, "@" / "vs", records (and ranks) and tip times; and no
chosen game tips between 12:00 and 8:59 AM ET (a known NCAA feed error) unless Hawaii hosts it. Other wrong
times would not be caught: check the slides.
"""

import asyncio
import csv
import io
import shutil
from datetime import date, datetime, timedelta
from pathlib import Path

import requests
from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q
from PIL import Image

from api.matchup_engine import forecast_game_unrounded
from ncaa.analytics import power30_config
from ncaa.analytics.watchability import (CAP, FLOOR, MAX_PER_TEAM, adj_ranks, rank_games, ranked_matchup,
                                       select_games, split_slides)
from ncaa.management.commands.render_power30 import (FONT_FILE, ROOT, AssetCache, Command as Power30Command,
                                                     _data_uri, _export_slides, espn_ids, season_of)
from ncaa.management.commands.render_viz import trimmed_png
from ncaa.models import (Game, NationalAverages, PipelineConfig, PowerRanking, PowerRankingRun, Season,
                         TeamSeasonRatings)
from ncaa.utils.ap_poll import poll_for, ranks_by_slug
from ncaa.utils.d1 import d1_q
from ncaa.management.commands.backfill_neutral_flags import espn_tip
from ncaa.utils.game_time import ET, listed_tip as game_tip
from ncaa.utils.ncaa_api import ESPNAPIClient

LIST_SIZE = 20
# The NCAA feed lists some evening games at 1-3 AM ET (and a midnight placeholder). No D-I game tips from
# 12:00 to 8:59 AM ET, except in Hawaii.
BAD_TIP_HOURS = range(0, 9)
LATE_TIP_HOSTS = {"hawaii"}
TITLE = "GAMES TO WATCH"


def listed_tip(game):
    """Aware tip-off time, or None when the schedule has no set time (game_time.listed_tip)."""
    return game_tip(game.start_time_utc, game.raw_json)


def schedule(season_year: int, start: date, end: date) -> list:
    """Unplayed D-I v D-I games; ncaa_tip is the NCAA feed's time (None when it has none)."""
    rows = Game.objects.filter(d1_q(season_year, "home_team"), d1_q(season_year, "away_team"),
                               season_year=season_year, status="scheduled",
                               game_date__gte=start, game_date__lte=end) \
        .select_related("home_team", "away_team").order_by("game_date", "id")
    games = []
    for row in rows:
        tip = listed_tip(row)
        games.append({"id": row.id, "date": row.game_date, "ncaa_tip": tip.astimezone(ET) if tip else None,
                      "neutral": row.neutral_site, "home": row.home_team.slug, "away": row.away_team.slug,
                      "home_name": row.home_team.name, "away_name": row.away_team.name})
    return games


def espn_time(event):
    """Aware tip-off of an ESPN scoreboard row in Eastern time, None when ESPN has no valid time for it."""
    tip = espn_tip(event)
    return tip.astimezone(ET) if tip else None


def resolve_tips(games: list, espn_by_slug: dict, boards: dict) -> None:
    """Sets tip and tip_source on each game: ESPN's time when a scoreboard row on the game's date or a day
    either side lists the same two teams (the one on the game's own date first), else the NCAA time.
    tip is None when neither has one. boards: {date: ESPN scoreboard rows}; espn_by_slug: {slug: ESPN id}."""
    for game in games:
        pair = {espn_by_slug.get(game["home"]), espn_by_slug.get(game["away"])}
        found = []
        for offset in (0, -1, 1):
            for event in boards.get(game["date"] + timedelta(days=offset), []):
                comps = (event.get("_raw") or {}).get("competitions") or [{}]
                ids = {str(c.get("team", {}).get("id")) for c in comps[0].get("competitors", [])}
                if ids == pair:
                    found.append(event)
            if found:
                break
        tip = espn_time(found[0]) if found else None
        game["tip"], game["tip_source"] = (tip, "espn") if tip else (game["ncaa_tip"], "ncaa")
        if game["tip"] is None:
            game["tip_source"] = None


def espn_boards(start: date, end: date, client=None) -> dict:
    """{date: ESPN scoreboard rows} for the window and a day either side."""
    client = client or ESPNAPIClient()
    return {day: client.get_scoreboard(day)
            for day in (start + timedelta(days=i) for i in range(-1, (end - start).days + 2))}


def local_numbers(season_year: int, games: list) -> tuple:
    """Adds home_prob to the games from the local ratings; returns ({slug: AdjEM}, {slug: "W-L"}) of the
    D-I teams."""
    season = Season.objects.get(year=season_year)
    ratings = {r.team.slug: r for r in TeamSeasonRatings.all_objects.filter(
        d1_q(season, "team"), season=season, is_pre_tournament=False, games_played__gt=0).select_related("team")}
    national = NationalAverages.objects.filter(season=season).first()
    if not ratings or national is None:
        raise CommandError(f"No local ratings or national averages for {season_year}")
    weights = PipelineConfig.forecast_weights(season_year)
    for game in games:
        home, away = ratings.get(game["home"]), ratings.get(game["away"])
        if home is None or away is None:
            continue
        game["home_prob"] = forecast_game_unrounded(
            adj_o_a=home.adj_o, adj_d_a=home.adj_d, adj_em_a=home.adj_em, tempo_a=home.adj_tempo,
            adj_o_b=away.adj_o, adj_d_b=away.adj_d, adj_em_b=away.adj_em, tempo_b=away.adj_tempo,
            nat_avg_ortg=national.avg_ortg,
            # the fallbacks the matchup endpoint uses
            hca_points=national.hca_points or 3.20, sigma=national.prediction_sigma or 11.08,
            site="neutral" if game["neutral"] else "home", eff_weights=weights)["prob_a"]
    return ({slug: r.adj_em for slug, r in ratings.items()},
            {slug: f"{r.wins}-{r.losses}" for slug, r in ratings.items()})


def _api_json(session, url: str, params: dict) -> dict:
    try:
        response = session.get(url, params=params, timeout=60)
    except requests.RequestException as err:
        raise CommandError(f"API request failed ({url}): {err}")
    if response.status_code != 200:
        raise CommandError(f"{response.status_code} from {response.url}")
    return response.json()


def api_numbers(api_url: str, season_year: int, games: list) -> tuple:
    """local_numbers from a site's rankings and matchup endpoints (team slugs match across databases)."""
    session = requests.Session()
    base = api_url.rstrip("/") + "/api"
    rows = _api_json(session, f"{base}/rankings/", {"season": season_year})["results"]
    adj_em = {r["team_slug"]: r["adj_em"] for r in rows}
    records = {r["team_slug"]: r["record"] for r in rows}
    for game in games:
        if game["home"] not in adj_em or game["away"] not in adj_em:
            continue
        data = _api_json(session, f"{base}/matchup/", {
            "teamA": game["home"], "teamB": game["away"], "season": season_year,
            "site": "neutral" if game["neutral"] else "home"})
        game["home_prob"] = data["forecast"]["prob_a"]
    return adj_em, records


def power30_ranks(season_year: int, api_url: str = None) -> dict:
    """{team slug: rank} for the top 30 of the latest stored Power 30 run of the season (CommandError when
    there is none)."""
    if api_url:
        data = _api_json(requests.Session(), api_url.rstrip("/") + "/api/ncaa/power30/",
                         {"season": season_year, "limit": 30})
        return {r["team"]["slug"]: r["rank"] for r in data["rankings"] if r["rank"] <= 30}
    run = (PowerRankingRun.objects.filter(season__year=season_year, version=power30_config.DEFAULT_VERSION)
           .order_by("-as_of_date").first())
    if run is None:
        raise CommandError(f"--show-ranks: no Power 30 run stored for season {season_year}")
    return {slug: rank for slug, rank in PowerRanking.objects.filter(
        season=run.season, as_of_date=run.as_of_date, version=run.version, rank__lte=30)
        .values_list("team__slug", "rank")}


def date_range_label(start: date, end: date) -> str:
    if start.year != end.year:
        return f"{start:%B} {start.day}, {start.year} – {end:%B} {end.day}, {end.year}"
    if start == end:
        return f"{start:%B} {start.day}, {start.year}"
    if start.month != end.month:
        return f"{start:%B} {start.day} – {end:%B} {end.day}, {end.year}"
    return f"{start:%B} {start.day}–{end.day}, {end.year}"


def tip_label(tip) -> str:
    return f"{tip:%a}".upper() + f" {tip.hour % 12 or 12}:{tip:%M} {tip:%p} ET"


def record_label(record: str, rank=None) -> str:
    """"7-1", or "#3 7-1" for a ranked team."""
    return f"#{rank} {record}" if rank else record


def _label_html(label: str) -> str:
    """The rank of a record_label in dark bold."""
    if not label.startswith("#"):
        return label
    rank, record = label.split(" ", 1)
    return f"<b>{rank}</b> {record}"


# Logo size. The slide's 8 rows leave about 108 px of height for a logo above its record line. Logos are
# scaled until their visible (opaque) area is INK_AREA, then capped to MAX_LOGO. INK_AREA is 1.3 x the mean
# visible area of the 16 logos of the 2026-12-06 week at the first design's size (fit in a 104 px square).
INK_AREA = 6670  # 1.3 x 5131 px² (measured)
MAX_LOGO = (190, 108)


def logo_size(png: bytes, ink_area: float = INK_AREA, max_size: tuple = MAX_LOGO) -> tuple:
    """(width, height) in px for a trimmed logo: equal visible area, within max_size."""
    with Image.open(io.BytesIO(png)) as image:
        alpha = image.convert("RGBA").getchannel("A")
        width, height = alpha.size
        ink = sum(1 for a in alpha.getdata() if a > 40) / (width * height)
    scale = min((ink_area / (ink * width * height)) ** 0.5, max_size[0] / width, max_size[1] / height)
    return max(1, round(width * scale)), max(1, round(height * scale))


def build_html(slides: list, start: date, end: date, brand_png: bytes, font_ttf: bytes) -> str:
    """slides: lists of picked games in tip order, with home_logo / away_logo (PNG bytes), their sizes (logo_size) and
    home_label / away_label (record, with the rank when shown)."""
    def side(row, which):
        width, height = row[f"{which}_size"]
        return (f'<div class="cell"><img class="logo" width="{width}" height="{height}" '
                f'src="{_data_uri(row[f"{which}_logo"])}" alt=""><span class="rec">{_label_html(row[f"{which}_label"])}</span></div>')

    def slide(rows):
        lines = "\n".join(
            f'<div class="row">{side(r, "away")}<span class="at">{"vs" if r["neutral"] else "@"}</span>'
            f'{side(r, "home")}<span class="tip">{tip_label(r["tip"])}</span></div>'
            for r in rows)
        return f"""<div class="slide">
<div class="head">
<img class="brand" src="{_data_uri(brand_png)}" alt="">
<h1>{TITLE}</h1>
<div class="range">{date_range_label(start, end)}</div>
</div>
<div class="rows">
{lines}
</div>
</div>"""

    body = "\n".join(slide(rows) for rows in slides)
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
h1 {{ position: absolute; top: 20px; left: 150px; right: 150px; text-align: center; font-size: 84px;
  line-height: 110px; font-weight: 700; letter-spacing: 3px; white-space: nowrap; }}
.range {{ position: absolute; top: 128px; width: 100%; text-align: center; font-size: 26px; font-weight: 400;
  letter-spacing: 2px; color: #9aa0a6; }}
.rows {{ position: absolute; top: 200px; left: 0; width: 1080px; height: 1150px; display: flex;
  flex-direction: column; justify-content: center; }}
.row {{ display: flex; flex: 0 0 143.75px; align-items: center; justify-content: center;
  border-bottom: 1px solid #e5e7eb; margin: 0 60px; }}
.row:last-child {{ border-bottom: none; }}
.cell {{ width: 200px; display: flex; flex-direction: column; align-items: center; justify-content: center; }}
.logo {{ display: block; }}
.rec {{ margin-top: 1px; font-size: 22px; line-height: 26px; font-weight: 400; color: #6b7280;
  white-space: nowrap; }}
.rec b {{ font-weight: 600; color: #111827; }}
.at {{ width: 90px; text-align: center; font-size: 34px; font-weight: 300; color: #6b7280; }}
.tip {{ width: 230px; margin-left: 40px; text-align: right; font-size: 31px; font-weight: 500;
  letter-spacing: 1px; white-space: nowrap; }}
</style></head><body>
{body}
</body></html>
"""


async def check_page(html_path: Path) -> dict:
    """What the browser actually loaded."""
    from playwright.async_api import async_playwright

    async with async_playwright() as p:
        browser = await _export_slides().launch(p)
        page = await browser.new_page(viewport={"width": 1080, "height": 1350})
        await page.goto(html_path.resolve().as_uri(), wait_until="networkidle")
        found = await page.evaluate("""async () => {
          await document.fonts.ready;
          const images = [...document.querySelectorAll('img')];
          await Promise.all(images.map(i => i.decode().catch(() => null)));
          const slides = [...document.querySelectorAll('.slide')];
          return {
            slides: slides.map(s => s.querySelectorAll('.row').length),
            rows: document.querySelectorAll('.row').length,
            logos: document.querySelectorAll('.row img.logo').length,
            tallest: Math.max(...[...document.querySelectorAll('.row')].map(r => r.scrollHeight - r.clientHeight)),
            broken: images.filter(i => !(i.complete && i.naturalWidth > 0)).length,
            outside: slides.flatMap(s => {
              const frame = s.getBoundingClientRect();
              return [...s.querySelectorAll('.row *, .head *')].filter(e => {
                const box = e.getBoundingClientRect();
                return box.left < frame.left || box.right > frame.right || box.top < frame.top
                  || box.bottom > frame.bottom || e.scrollWidth > e.clientWidth + 1 && e.clientWidth > 0;
              });
            }).length,
            font: [...document.fonts].some(f => f.family.includes('OswaldLocal') && f.status === 'loaded'),
            text: document.body.innerText.split(/\\s+/).filter(Boolean),
          };
        }""")
        await browser.close()
    return found


def check_games(picked: list, start: date, end: date, ap: dict) -> list:
    """Failed self-checks on the chosen games as messages."""
    bad = []
    if len(picked) < FLOOR:
        bad.append(f"{len(picked)} games, expected at least {FLOOR}")
    others = [g for g in picked if not ranked_matchup(g, ap)]
    if len(picked) > CAP and others:
        bad.append(f"{len(picked)} games, more than {CAP} with games that are not ranked v ranked")
    teams = [team for g in others for team in (g["home"], g["away"])]
    over = sorted({t for t in teams if teams.count(t) > MAX_PER_TEAM})
    if over:
        bad.append(f"teams in more than {MAX_PER_TEAM} games: {over}")
    outside = [f"{g['away']} @ {g['home']} {g['tip']:%Y-%m-%d}" for g in picked
               if not start <= g["tip"].astimezone(ET).date() <= end]
    if outside:
        bad.append(f"tip outside {start}..{end}: {outside}")
    wrong = [f"{g['away']} @ {g['home']} {tip_label(g['tip'])}" for g in picked
             if g["tip"].astimezone(ET).hour in BAD_TIP_HOURS and g["home"] not in LATE_TIP_HOSTS]
    if wrong:
        bad.append(f"overnight tip time, wrong in the NCAA feed: {wrong}")
    return bad


def check_result(found: dict, slides: list, start: date, end: date) -> list:
    """Failed self-checks on the rendered slides as messages."""
    bad = []
    count = sum(len(rows) for rows in slides)
    if found["slides"] != [len(rows) for rows in slides]:
        bad.append(f"rows per slide {found['slides']}, expected {[len(rows) for rows in slides]}")
    if found["logos"] != 2 * count or found["broken"]:
        bad.append(f"{found['logos']} logos, {found['broken']} images failed to load")
    if found["outside"]:
        bad.append(f"{found['outside']} elements cut off")
    if found["tallest"] > 2:  # px; 1 px is the font box rounding
        bad.append("a row's contents are taller than the row")
    if not found["font"]:
        bad.append("Oswald did not load")
    wanted = " ".join(
        f"{TITLE} {date_range_label(start, end)} " + " ".join(
            f"{r['away_label']} {'vs' if r['neutral'] else '@'} {r['home_label']} {tip_label(r['tip'])}"
            for r in rows)
        for rows in slides)
    if [w.lower() for w in found["text"]] != [w.lower() for w in wanted.split()]:
        bad.append(f"unexpected text on the slides: {found['text']}")
    return bad


def week_games(start: date, days: int = 7, api_url: str = None) -> dict:
    """The week's Games to Watch: the games still to be played with a tip time, their ratings, the AP poll,
    the list ranked by watchability and the picked games in tip order (CommandError when there is nothing to
    pick from or the picks fail the checks)."""
    if days < 1:
        raise CommandError("--days must be 1 or greater")
    end = start + timedelta(days=days - 1)
    season_year = season_of(start)
    scheduled = schedule(season_year, start, end)
    if not scheduled:
        raise CommandError(f"No unplayed D-I v D-I games stored for {start}..{end}; "
                           "load the schedule first (see this command's docstring)")
    espn = {slug: eid for slug, (_, eid) in espn_ids({s for g in scheduled for s in (g["home"], g["away"])}).items()}
    resolve_tips(scheduled, espn, espn_boards(start, end))
    timed = [g for g in scheduled if g["tip"] is not None]
    # a stored "scheduled" status lags the results: a game that has tipped is not to be watched
    now = datetime.now(ET)
    games = [g for g in timed if g["tip"] > now]
    if not games:
        raise CommandError(f"No game in {start}..{end} with a valid tip time is still to be played")
    adj_em, records = api_numbers(api_url, season_year, games) if api_url else local_numbers(season_year, games)
    rated = [g for g in games if "home_prob" in g]
    ranked = rank_games(rated, adj_em)
    poll = poll_for(season_year, start)
    ap = ranks_by_slug(poll) if poll else {}
    picked = sorted(select_games(ranked, adj_ranks(adj_em), ap), key=lambda g: (g["tip"], -g["score"]))
    failed = check_games(picked, start, end, ap)
    if failed:
        raise CommandError("Self-check failed: " + "; ".join(failed))
    return {"season_year": season_year, "end": end, "games": games, "untimed": len(scheduled) - len(timed),
            "started": len(timed) - len(games), "adj_em": adj_em, "records": records, "rated": rated,
            "ranked": ranked, "picked": picked, "poll": poll, "ap": ap}


def single_game(game_id: int) -> dict:
    """One unplayed D-I v D-I game, as schedule() lists it, with its tip time (ESPN first, as the slide)."""
    row = Game.objects.filter(id=game_id).first()
    if row is None:
        raise CommandError(f"No game with id {game_id} in the local database")
    if row.status != "scheduled":
        raise CommandError(f"Game {game_id} is {row.status}, not scheduled")
    games = [g for g in schedule(row.season_year, row.game_date, row.game_date) if g["id"] == game_id]
    if not games:
        raise CommandError(f"Game {game_id} is not a D-I v D-I game")
    espn = {slug: eid for slug, (_, eid) in espn_ids({games[0]["home"], games[0]["away"]}).items()}
    resolve_tips(games, espn, espn_boards(row.game_date, row.game_date))
    if games[0]["tip"] is None:
        raise CommandError(f"Game {game_id} has no valid tip time from ESPN or NCAA")
    return games[0]


class Command(BaseCommand):
    help = "Render the week's most watchable games as a 1080x1350 PNG"

    def add_arguments(self, parser):
        parser.add_argument("--start", type=date.fromisoformat, required=True, metavar="YYYY-MM-DD")
        parser.add_argument("--days", type=int, default=7)
        parser.add_argument("--out", type=Path, required=True, help="Output directory")
        parser.add_argument("--api-url", help="Take AdjEM, records and win probability from this site's API")
        parser.add_argument("--show-ranks", action="store_true",
                            help='"#n" from the latest Power 30 top 30 instead of the AP poll')

    def handle(self, *args, **opt):
        start, days = opt["start"], opt.get("days") or 7
        api_url = opt.get("api_url")
        week = week_games(start, days, api_url)
        end, season_year, poll = week["end"], week["season_year"], week["poll"]
        games, records, picked, ap = week["games"], week["records"], week["picked"], week["ap"]
        if poll is None:
            self.stderr.write(self.style.WARNING(
                f"WARNING: no AP poll found for {start}; no ranks, and no game qualifies by AP rank"))
        else:
            self.stdout.write(f"AP poll: {poll['week']}, dated {poll['date']}")
        ranks = power30_ranks(season_year, api_url) if opt.get("show_ranks") else ap

        out = Path(opt["out"]).expanduser().resolve()
        out.mkdir(parents=True, exist_ok=True)
        stem = f"games_to_watch_{start}"
        self._write_list(out / f"{stem}_list.csv", week["ranked"], picked, adj_ranks(week["adj_em"]), ap)

        rows = self._with_logos(picked)
        for row in rows:
            for which in ("away", "home"):
                row[f"{which}_label"] = record_label(records[row[which]], ranks.get(row[which]))
                row[f"{which}_size"] = logo_size(row[f"{which}_logo"])
        slides = split_slides(rows)
        html_path = out / f"{stem}.html"
        html_path.write_text(build_html(slides, start, end, Power30Command()._brand(), FONT_FILE.read_bytes()),
                             encoding="utf-8")
        failed = check_result(asyncio.run(check_page(html_path)), slides, start, end)
        if failed:
            raise CommandError("Self-check failed: " + "; ".join(failed))
        asyncio.run(_export_slides().export_format(html_path, "instagram"))
        export_dir = out / "export-instagram"
        for old in out.glob(f"{stem}_slide*.png"):  # a re-render may have fewer slides
            old.unlink()
        pngs = [out / f"{stem}_slide{n}.png" for n in range(1, len(slides) + 1)]
        for n, png in enumerate(pngs, 1):
            shutil.move(str(export_dir / f"slide-{n:02d}.png"), png)
            with Image.open(png) as image:
                if image.size != (1080, 1350):
                    raise CommandError(f"{png} is {image.size}, expected 1080x1350")
        export_dir.rmdir()

        on_slide = {g["id"] for g in picked}
        ncaa_timed = [g for g in games if g["tip_source"] == "ncaa"]
        self.stdout.write(f"ratings: {api_url or 'local database'}; games {start}..{end}: {len(games)} still to "
                          f"play, {week['started']} already tipped, {week['untimed']} without a time from ESPN or "
                          f"NCAA (left out), {len(games) - len(week['rated'])} with an unrated team")
        self.stdout.write(f"tip time from ESPN: {len(games) - len(ncaa_timed)}; from NCAA (ESPN has none): "
                          f"{len(ncaa_timed)}" + "".join(
                              f"\n  NCAA time: {g['away_name']} @ {g['home_name']} {g['tip']:%Y-%m-%d} {tip_label(g['tip'])}"
                              f"  <- on the slides" for g in ncaa_timed if g["id"] in on_slide))
        self.stdout.write(f"self-checks passed; {len(picked)} games, wrote " + ", ".join(str(p) for p in pngs))

    def _write_list(self, path: Path, ranked: list, picked: list, adj_rank: dict, ap: dict) -> None:
        why = {g["id"]: g["why"] for g in picked}
        with open(path, "w", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow(["score_rank", "on_slide", "why", "tip_et", "away", "away_adj_rank", "away_ap", "site",
                             "home", "home_adj_rank", "home_ap", "home_win_prob", "quality", "closeness", "score",
                             "tip_source"])
            for rank, g in enumerate(ranked, 1):
                if rank > LIST_SIZE and g["id"] not in why:
                    continue
                row = [rank, "yes" if g["id"] in why else "", why.get(g["id"], ""),
                       f"{g['tip']:%Y-%m-%d} {tip_label(g['tip'])}", g["away_name"], adj_rank[g["away"]],
                       ap.get(g["away"], ""), "vs" if g["neutral"] else "@", g["home_name"], adj_rank[g["home"]],
                       ap.get(g["home"], ""), f"{g['home_prob']:.3f}", f"{g['quality']:.3f}",
                       f"{g['closeness']:.3f}", f"{g['score']:.3f}", g["tip_source"]]
                writer.writerow(row)
                if g["id"] in why:
                    self.stdout.write("  ".join(str(v) for v in row))

    def _with_logos(self, picked: list) -> list:
        sides = [(g[f"{s}"], g[f"{s}_name"]) for g in picked for s in ("away", "home")]
        espn = espn_ids(slug for slug, _ in sides)
        cache, logos, missing = AssetCache(), {}, []
        try:
            for slug, name in sides:
                local_name, eid = espn.get(slug, (None, None))
                if not eid or local_name != name:
                    missing.append(f"{name} ({slug}): no ESPN id for this slug and name in the local database")
                    continue
                path = cache.logo(eid, slug, "default")
                if path is None:
                    missing.append(f"{name} (ESPN {eid}): ESPN has no logo")
                    continue
                logos[slug] = trimmed_png(path)
        finally:
            cache.save()
            self.stdout.write(cache.report())
        if missing:
            raise CommandError("Not rendering; missing:\n  " + "\n  ".join(sorted(set(missing))))
        self.stdout.write(f"logos: {(ROOT / 'tools' / 'assets' / 'logos').relative_to(ROOT)}")
        return [{**g, "away_logo": logos[g["away"]], "home_logo": logos[g["home"]]} for g in picked]
