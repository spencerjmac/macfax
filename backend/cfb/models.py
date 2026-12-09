"""
College football (FBS) models: the games layer (V0-1 of the CFB plan, ~/macfax-notes/cfb-expansion-plan.md).

Conventions
- ESPN ids are the keys: CFBTeam.espn_id, CFBGame.espn_id. CFBD uses the same ids; CFBTeamExternalId
  records each source's id and name, so matching never goes by name.
- Seasons are labeled by START year (2026 = the 2026 season, whose CFP ends in January 2027), taken from
  the source's season field, never from dates.
- Season types as CFBD labels them: "regular", "postseason" (bowls and the CFP), and "spring_regular"
  (two 2020-season games played in spring 2021). Conference title
  games are regular-season games with is_conference_title set.
- Benchmark tables (CFBDEloWeekly, CFBDGameElo) hold CFBD's Elo for comparison only: never a model input.
"""

from django.db import models
from django.db.models import F, Q
from django.utils.text import slugify

SEASON_TYPE_CHOICES = [
    ("regular", "Regular season"),
    ("postseason", "Postseason"),
    # 2020 only: games of the 2020 season played in spring 2021 (New Mexico State)
    ("spring_regular", "Spring regular season"),
]

LEVEL_FBS, LEVEL_FCS, LEVEL_II, LEVEL_III, LEVEL_UNKNOWN = "fbs", "fcs", "ii", "iii", "unknown"
LEVEL_CHOICES = [
    (LEVEL_FBS, "FBS"),
    (LEVEL_FCS, "FCS"),
    (LEVEL_II, "Division II"),
    (LEVEL_III, "Division III"),
    (LEVEL_UNKNOWN, "Unknown / other"),
]

SOURCE_CFBD, SOURCE_ESPN = "cfbd", "espn"
SOURCE_CHOICES = [(SOURCE_CFBD, "CollegeFootballData.com"), (SOURCE_ESPN, "ESPN")]


class CFBTeam(models.Model):
    """One school's football program. espn_id is canonical."""

    espn_id = models.IntegerField(unique=True, help_text="ESPN team id (CFBD uses the same id)")
    slug = models.SlugField(unique=True, max_length=100)
    school = models.CharField(max_length=100, help_text="e.g. Ohio State")
    mascot = models.CharField(max_length=100, blank=True, default="")
    abbreviation = models.CharField(max_length=20, blank=True, default="")
    color = models.CharField(max_length=20, blank=True, default="")
    alt_color = models.CharField(max_length=20, blank=True, default="")
    logo_url = models.CharField(max_length=255, blank=True, default="")
    home_venue = models.ForeignKey("CFBVenue", null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="home_teams")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["school"]

    def __str__(self):
        return self.school

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.school) or f"team-{self.espn_id}"
        super().save(*args, **kwargs)


class CFBTeamExternalId(models.Model):
    """A source's id and name for a team (TeamExternalId pattern). One id per team per source."""

    team = models.ForeignKey(CFBTeam, on_delete=models.CASCADE, related_name="external_ids")
    source = models.CharField(max_length=10, choices=SOURCE_CHOICES)
    external_id = models.CharField(max_length=50)
    external_name = models.CharField(max_length=200, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["team", "source"], name="uniq_cfb_team_source"),
            models.UniqueConstraint(fields=["source", "external_id"], name="uniq_cfb_source_external_id"),
        ]

    def __str__(self):
        return f"{self.team} -> {self.source}:{self.external_id}"


class CFBTeamSeason(models.Model):
    """A team's level (FBS / FCS / ...) and conference in one season (TeamSeasonMembership pattern).

    One row per (season, team) for every team in a game that season. Level and conference come from the
    source's game rows for that season (what the team was when it played), checked against CFBD's FBS list.
    """

    SOURCE_CFBD_GAMES = "cfbd_games"
    SOURCE_MANUAL = "manual"
    SOURCE_CHOICES = [(SOURCE_CFBD_GAMES, "CFBD game rows for the season"), (SOURCE_MANUAL, "Manual ruling")]

    season = models.IntegerField(db_index=True, help_text="Start year (2026 = the 2026 season)")
    team = models.ForeignKey(CFBTeam, on_delete=models.CASCADE, related_name="seasons")
    level = models.CharField(max_length=10, choices=LEVEL_CHOICES)
    conference = models.CharField(max_length=60, blank=True, default="")
    source = models.CharField(max_length=20, choices=SOURCE_CHOICES, default=SOURCE_CFBD_GAMES)
    note = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["season", "team"], name="uniq_cfb_team_season")]
        indexes = [models.Index(fields=["season", "level"])]

    def __str__(self):
        return f"{self.season} {self.team}: {self.level} {self.conference}"


class CFBVenue(models.Model):
    """A stadium (CFBD venue id)."""

    cfbd_id = models.IntegerField(unique=True)
    name = models.CharField(max_length=200)
    city = models.CharField(max_length=100, blank=True, default="")
    state = models.CharField(max_length=50, blank=True, default="")
    country = models.CharField(max_length=10, blank=True, default="")
    timezone = models.CharField(max_length=60, blank=True, default="")
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    elevation = models.FloatField(null=True, blank=True, help_text="As CFBD reports it")
    capacity = models.IntegerField(null=True, blank=True)
    grass = models.BooleanField(null=True, blank=True)
    dome = models.BooleanField(null=True, blank=True)

    def __str__(self):
        return self.name


class CFBGame(models.Model):
    """One game with at least one FBS team, keyed on the ESPN event id."""

    espn_id = models.BigIntegerField(unique=True, help_text="ESPN event id (CFBD's game id)")
    season = models.IntegerField(db_index=True, help_text="Start year, from the source's season field")
    week = models.IntegerField()
    season_type = models.CharField(max_length=20, choices=SEASON_TYPE_CHOICES)
    start_date = models.DateTimeField(help_text="Kickoff, UTC")
    start_time_tbd = models.BooleanField(default=False)
    completed = models.BooleanField(default=False)

    home_team = models.ForeignKey(CFBTeam, on_delete=models.PROTECT, related_name="home_games")
    away_team = models.ForeignKey(CFBTeam, on_delete=models.PROTECT, related_name="away_games")
    home_points = models.IntegerField(null=True, blank=True)
    away_points = models.IntegerField(null=True, blank=True)
    home_line_scores = models.JSONField(null=True, blank=True)
    away_line_scores = models.JSONField(null=True, blank=True)
    # Each side's level and conference as the source recorded them for this game
    home_level = models.CharField(max_length=10, choices=LEVEL_CHOICES)
    away_level = models.CharField(max_length=10, choices=LEVEL_CHOICES)
    home_conference = models.CharField(max_length=60, blank=True, default="")
    away_conference = models.CharField(max_length=60, blank=True, default="")

    is_neutral = models.BooleanField()
    is_conference_game = models.BooleanField(default=False, help_text="As the source flags it (False for "
                                             "2025-26 title games)")
    is_conference_title = models.BooleanField(default=False)
    title_flag_source = models.CharField(max_length=20, blank=True, default="",
                                         help_text="cfbd_notes or espn_notes when is_conference_title")
    notes = models.CharField(max_length=255, blank=True, default="")
    venue = models.ForeignKey(CFBVenue, null=True, blank=True, on_delete=models.SET_NULL, related_name="games")
    venue_name = models.CharField(max_length=200, blank=True, default="")
    attendance = models.IntegerField(null=True, blank=True)

    source = models.CharField(max_length=10, choices=SOURCE_CHOICES, default=SOURCE_CFBD)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["start_date", "espn_id"]
        indexes = [models.Index(fields=["season", "season_type", "week"])]
        constraints = [
            models.CheckConstraint(check=~Q(home_team=F("away_team")), name="cfb_game_two_teams"),
        ]

    def __str__(self):
        return f"{self.season} wk{self.week} {self.away_team} @ {self.home_team}"

    @property
    def is_fbs_vs_fbs(self) -> bool:
        return self.home_level == LEVEL_FBS and self.away_level == LEVEL_FBS


class CFBDEloWeekly(models.Model):
    """BENCHMARK ONLY. CFBD's Elo for a team as /ratings/elo returns it for (season, season type, week).

    week 0 with season_type "regular" is CFBD's preseason Elo (preseason=true).
    """

    team = models.ForeignKey(CFBTeam, on_delete=models.CASCADE, related_name="cfbd_elo_weekly")
    season = models.IntegerField()
    season_type = models.CharField(max_length=20, choices=SEASON_TYPE_CHOICES)
    week = models.IntegerField()
    elo = models.FloatField()
    conference = models.CharField(max_length=60, blank=True, default="")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["team", "season", "season_type", "week"],
                                               name="uniq_cfbd_elo_weekly")]
        indexes = [models.Index(fields=["season", "season_type", "week"])]


class CFBDGameElo(models.Model):
    """BENCHMARK ONLY. CFBD's pregame / postgame Elo stored on its game rows."""

    game = models.OneToOneField(CFBGame, on_delete=models.CASCADE, related_name="cfbd_elo")
    home_pregame_elo = models.FloatField(null=True, blank=True)
    away_pregame_elo = models.FloatField(null=True, blank=True)
    home_postgame_elo = models.FloatField(null=True, blank=True)
    away_postgame_elo = models.FloatField(null=True, blank=True)
    home_postgame_win_prob = models.FloatField(null=True, blank=True,
                                               help_text="CFBD's postgame win expectancy (not pregame)")


class CFBTeamRating(models.Model):
    """A team's L1 rating (points vs an average FBS team, neutral field) as of a date.

    model names the model and its constants' status, e.g. "l1-v0-proposed" (constants not yet approved).
    """

    model = models.CharField(max_length=40)
    season = models.IntegerField()
    as_of = models.DateField(help_text="Games dated (US Eastern) on or before this date")
    team = models.ForeignKey(CFBTeam, on_delete=models.CASCADE, related_name="ratings")
    rating = models.FloatField()
    rank = models.IntegerField(null=True, blank=True, help_text="Among FBS teams")
    games = models.IntegerField()
    level = models.CharField(max_length=10, choices=LEVEL_CHOICES)
    hfa = models.FloatField(help_text="Home field (points) fitted in the same solve")
    params = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["model", "season", "as_of", "team"],
                                               name="uniq_cfb_team_rating")]
        indexes = [models.Index(fields=["model", "season", "as_of"])]
