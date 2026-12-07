"""
NCAA season helpers.

* ``get_current_season()`` -- the season the site DISPLAYS (``is_current``).
* ``season_in_play()`` -- the season the calendar says is being played; the
  data pipeline ingests this one.

``activate_latest_season()`` moves the displayed season forward once a newer
season has a final game, so rollover needs no manual flag edit.
"""

from datetime import date, timedelta

from config.season_calendar import NCAA_WINDOW, in_window, season_in_play
from ncaa.models import Game, Season

__all__ = [
    "NoSeasonError",
    "season_in_play",
    "get_current_season",
    "get_current_season_year",
    "resolve_season_year",
    "add_season_argument",
    "activate_latest_season",
    "season_is_underway",
    "season_completed",
    "teams_with_final_games",
    "MIN_TEAMS_PLAYED",
    "selection_sunday_for",
    "has_recent_final_games",
    "in_season_window",
]


class NoSeasonError(LookupError):
    """No Season rows exist yet (fresh database)."""


def get_current_season() -> Season:
    """The displayed season: the ``is_current`` row, else the latest year."""
    season = (
        Season.objects.filter(is_current=True).first()
        or Season.objects.order_by("-year").first()
    )
    if season is None:
        raise NoSeasonError("No NCAA seasons found. Run ingest_gamelogs --create-season first.")
    return season


def get_current_season_year() -> int:
    return get_current_season().year


def resolve_season_year(value: int | None) -> int:
    """Explicit ``--season`` wins; otherwise the season being played today."""
    return value if value is not None else season_in_play()


def season_completed(season_year: int, today: date | None = None) -> bool:
    """True once the season's playing window (through the national championship) has passed."""
    end_month, end_day = NCAA_WINDOW[1]
    return (today or date.today()) > date(season_year, end_month, end_day)


def add_season_argument(parser, help: str | None = None) -> None:
    """Optional ``--season`` that defaults to the season in play."""
    parser.add_argument(
        "--season",
        type=int,
        default=None,
        help=help or "Season ending year (default: the season in play, e.g. 2027 for 2026-27)",
    )


def selection_sunday_for(season_year: int) -> date:
    """
    Selection Sunday of the season ending in `season_year`.

    The Final Four is played on the first Saturday on or after March 31, and Selection
    Sunday is 20 days earlier (2027 -> Sunday, March 14). This reproduces the stored date
    for every season in the database (22 of 22); the Season row can still be edited.
    """
    final_four_saturday = date(season_year, 3, 31)
    final_four_saturday += timedelta(days=(5 - final_four_saturday.weekday()) % 7)
    return final_four_saturday - timedelta(days=20)


# A season counts as underway once this many distinct teams have played a final game. One early
# game (Nov 1, 2026: Notre Dame at Villanova, a day before the 183-game opening slate) must not
# make the site show a season where 363 of 365 teams are unrated. The opening day brings ~300.
MIN_TEAMS_PLAYED = 150


def teams_with_final_games(season_year: int) -> int:
    """Distinct teams that have played a final game in the season."""
    finals = Game.objects.filter(season_year=season_year, status="final")
    teams = set(finals.values_list("home_team_id", flat=True)) | set(finals.values_list("away_team_id", flat=True))
    return len(teams)


def season_is_underway(season_year: int) -> bool:
    return teams_with_final_games(season_year) >= MIN_TEAMS_PLAYED


def activate_latest_season() -> tuple[Season | None, Season] | None:
    """
    Make the newest season that is underway the displayed one.

    Underway = at least MIN_TEAMS_PLAYED teams have a final game. Returns
    ``(old_current, new_current)`` when the flag moved, else None. Never moves backward
    and never flips to a season that has barely started. Idempotent.
    """
    candidate_years = (
        Game.objects.filter(status="final").values_list("season_year", flat=True).distinct().order_by("-season_year")
    )
    latest = None
    for year in candidate_years:
        if not season_is_underway(year):
            continue
        latest = Season.objects.filter(year=year).first()
        if latest is not None:
            break
    if latest is None:
        return None

    current = Season.objects.filter(is_current=True).first()
    if current is not None and latest.year <= current.year:
        return None

    latest.is_current = True
    latest.save(update_fields=["is_current"])  # model save() clears the old flag
    return current, latest


def has_recent_final_games(days: int = 14, today: date | None = None) -> bool:
    today = today or date.today()
    return Game.objects.filter(status="final", game_date__gte=today - timedelta(days=days)).exists()


def in_season_window(today: date | None = None) -> bool:
    return in_window(NCAA_WINDOW, today)
