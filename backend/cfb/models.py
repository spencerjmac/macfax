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


# Flag cause (ingest_detail.CAUSE_TRY_MISSING) whose games stay in play-based work but out of WP training
TRY_ONLY_CAUSE = "source: touchdown try missing from the source's text"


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


# ── Phase 1 (CFB-2b): drives, plays, box scores, rankings, recruiting and roster extras ──────────────────────
# Drives and plays are keyed on ESPN ids (CFBD carries ESPN's drive and play ids) with a source column.
# CFBD's per-play offense / defense score fields are never stored: the running score is derived from scoring
# plays (cfb/pbp_score.py; CFB-1 ruling). CFBD's PPA and returning production are CFBD's own metrics, kept as
# cross-checks only, never model inputs. Lines are benchmarks only, never displayed.


class CFBPlayer(models.Model):
    """A player, keyed on the ESPN athlete id (CFBD's athlete id)."""

    espn_id = models.BigIntegerField(unique=True, help_text="ESPN athlete id (CFBD uses the same id)")
    name = models.CharField(max_length=120)
    first_name = models.CharField(max_length=60, blank=True, default="")
    last_name = models.CharField(max_length=60, blank=True, default="")
    position = models.CharField(max_length=10, blank=True, default="", help_text="Latest roster position")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name


class CFBDrive(models.Model):
    """One drive. Clocks are seconds left in the period as the source records them."""

    espn_id = models.BigIntegerField(unique=True, help_text="ESPN / CFBD drive id")
    game = models.ForeignKey(CFBGame, on_delete=models.CASCADE, related_name="drives")
    drive_number = models.IntegerField(null=True, blank=True)
    offense = models.ForeignKey(CFBTeam, on_delete=models.PROTECT, related_name="+")
    defense = models.ForeignKey(CFBTeam, on_delete=models.PROTECT, related_name="+")
    is_home_offense = models.BooleanField()
    scoring = models.BooleanField(default=False, help_text="As the source flags it")
    result = models.CharField(max_length=40, blank=True, default="")
    start_period = models.IntegerField(null=True, blank=True)
    start_yards_to_goal = models.IntegerField(null=True, blank=True)
    start_clock = models.IntegerField(null=True, blank=True)
    end_period = models.IntegerField(null=True, blank=True)
    end_yards_to_goal = models.IntegerField(null=True, blank=True)
    end_clock = models.IntegerField(null=True, blank=True)
    elapsed = models.IntegerField(null=True, blank=True, help_text="Seconds, as the source reports")
    plays = models.IntegerField(null=True, blank=True, help_text="Source's play count")
    yards = models.IntegerField(null=True, blank=True)
    frozen_clock = models.BooleanField(default=False, help_text="4+ plays all showing the same clock (CFB-1)")
    source = models.CharField(max_length=10, choices=SOURCE_CHOICES, default=SOURCE_CFBD)

    class Meta:
        indexes = [models.Index(fields=["game", "drive_number"])]


class CFBPlay(models.Model):
    """One play. home_score / away_score are DERIVED (score after the play), never the source's fields."""

    espn_id = models.BigIntegerField(unique=True, help_text="ESPN / CFBD play id")
    game = models.ForeignKey(CFBGame, on_delete=models.CASCADE, related_name="plays")
    drive = models.ForeignKey(CFBDrive, null=True, blank=True, on_delete=models.CASCADE, related_name="play_set")
    sequence = models.IntegerField(help_text="Order within the game (by play id, ESPN's sequence)")
    drive_number = models.IntegerField(null=True, blank=True)
    play_number = models.IntegerField(null=True, blank=True)
    offense = models.ForeignKey(CFBTeam, on_delete=models.PROTECT, related_name="+")
    defense = models.ForeignKey(CFBTeam, on_delete=models.PROTECT, related_name="+")
    period = models.IntegerField()
    clock = models.IntegerField(null=True, blank=True, help_text="Seconds left in the period")
    offense_timeouts = models.IntegerField(null=True, blank=True)
    defense_timeouts = models.IntegerField(null=True, blank=True)
    down = models.IntegerField(null=True, blank=True)
    distance = models.IntegerField(null=True, blank=True)
    yard_line = models.IntegerField(null=True, blank=True)
    yards_to_goal = models.IntegerField(null=True, blank=True)
    yards_gained = models.IntegerField(null=True, blank=True)
    play_type = models.CharField(max_length=60, blank=True, default="")
    play_text = models.TextField(blank=True, default="")
    scoring = models.BooleanField(default=False, help_text="As the source flags it")
    score_points = models.IntegerField(default=0, help_text="Derived points on this play")
    score_team = models.ForeignKey(CFBTeam, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    home_score = models.IntegerField(help_text="Derived score after the play")
    away_score = models.IntegerField(help_text="Derived score after the play")
    wallclock = models.DateTimeField(null=True, blank=True)
    cfbd_ppa = models.FloatField(null=True, blank=True, help_text="CFBD's PPA: cross-check only")
    source = models.CharField(max_length=10, choices=SOURCE_CHOICES, default=SOURCE_CFBD)

    class Meta:
        indexes = [models.Index(fields=["game", "sequence"])]


class CFBGamePlayCheck(models.Model):
    """Per game: the stored source's plays and drives, its derived final against the game's final, frozen-clock
    drives; and each source's derived final, so a game's choice of source can be audited.

    A game is stored whole from one source (CFBD first, ESPN when only ESPN's plays close); when neither
    closes it is stored from CFBD (ESPN when CFBD has no plays) with matches_final False. Sources are never
    spliced within a game. The per-source fields are null when that source had no plays for the game."""

    game = models.OneToOneField(CFBGame, on_delete=models.CASCADE, related_name="play_check")
    source = models.CharField(max_length=10, choices=SOURCE_CHOICES, default=SOURCE_CFBD)
    plays = models.IntegerField()
    drives = models.IntegerField()
    derived_home = models.IntegerField()
    derived_away = models.IntegerField()
    matches_final = models.BooleanField()
    frozen_clock_drives = models.IntegerField(default=0)
    plays_without_drive = models.IntegerField(default=0)
    cfbd_plays = models.IntegerField(null=True, blank=True)
    cfbd_derived_home = models.IntegerField(null=True, blank=True)
    cfbd_derived_away = models.IntegerField(null=True, blank=True)
    cfbd_closes = models.BooleanField(null=True)
    espn_plays = models.IntegerField(null=True, blank=True)
    espn_derived_home = models.IntegerField(null=True, blank=True)
    espn_derived_away = models.IntegerField(null=True, blank=True)
    espn_closes = models.BooleanField(null=True)
    flag_cause = models.CharField(max_length=80, blank=True, default="",
                                  help_text="Why neither source closes (matches_final False); blank otherwise")
    flag_evidence = models.JSONField(default=dict, blank=True,
                                     help_text="Per-source differences from ESPN's scoring list behind flag_cause")
    checked_at = models.DateTimeField(auto_now=True)


def play_based_games(seasons=None):
    """Games play-based work may use (EP training, L2, drive metrics): those whose stored plays derive the game's
    final, plus the try-only games (TRY_ONLY_CAUSE: only a touchdown's try is missing from the source's text, so
    the scrimmage plays are intact; Dec 14 ruling). Every other flagged game (matches_final False) stays out of all
    play-based work (rulings Dec 11 and Dec 12) but stays in score-based work, which reads CFBGame unfiltered."""
    qs = CFBGame.objects.filter(Q(play_check__matches_final=True) | Q(play_check__flag_cause=TRY_ONLY_CAUSE))
    return qs.filter(season__in=seasons) if seasons is not None else qs


def wp_training_games(seasons=None):
    """Games WP models may train on: play_based_games without the try-only games, whose running score is off by a
    point or two (Dec 14 ruling)."""
    qs = CFBGame.objects.filter(play_check__matches_final=True)
    return qs.filter(season__in=seasons) if seasons is not None else qs



class CFBTeamGameStats(models.Model):
    """A team's box score in a game: CFBD /games/teams stats as {stat name: value as the source writes it}."""

    game = models.ForeignKey(CFBGame, on_delete=models.CASCADE, related_name="team_stats")
    team = models.ForeignKey(CFBTeam, on_delete=models.PROTECT, related_name="game_stats")
    is_home = models.BooleanField()
    points = models.IntegerField(null=True, blank=True)
    stats = models.JSONField(default=dict)
    source = models.CharField(max_length=10, choices=SOURCE_CHOICES, default=SOURCE_CFBD)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["game", "team"], name="uniq_cfb_team_game_stats")]


class CFBPlayerGameStats(models.Model):
    """A player's box score in a game: {category: {stat type: value as the source writes it}}."""

    game = models.ForeignKey(CFBGame, on_delete=models.CASCADE, related_name="player_stats")
    team = models.ForeignKey(CFBTeam, on_delete=models.PROTECT, related_name="+")
    player = models.ForeignKey(CFBPlayer, on_delete=models.PROTECT, related_name="game_stats")
    stats = models.JSONField(default=dict)
    source = models.CharField(max_length=10, choices=SOURCE_CHOICES, default=SOURCE_CFBD)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["game", "player"], name="uniq_cfb_player_game_stats")]


class CFBPollRanking(models.Model):
    """A poll's ranking of a team for one poll week: AP Top 25 and the CFP committee's rankings."""

    POLL_AP = "AP Top 25"
    POLL_COMMITTEE = "Playoff Committee Rankings"
    POLLS = (POLL_AP, POLL_COMMITTEE)

    season = models.IntegerField()
    season_type = models.CharField(max_length=20, choices=SEASON_TYPE_CHOICES)
    week = models.IntegerField()
    poll = models.CharField(max_length=60)
    team = models.ForeignKey(CFBTeam, on_delete=models.PROTECT, related_name="poll_rankings")
    rank = models.IntegerField()
    first_place_votes = models.IntegerField(null=True, blank=True)
    points = models.IntegerField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["season", "season_type", "week", "poll", "team"],
                                               name="uniq_cfb_poll_ranking")]
        indexes = [models.Index(fields=["season", "poll"])]


class CFBRecruit(models.Model):
    """A recruit in a signing class (CFBD /recruiting/players). committed_to is the source's school name."""

    cfbd_id = models.BigIntegerField(unique=True)
    athlete_id = models.BigIntegerField(null=True, blank=True, help_text="ESPN athlete id once on a roster")
    recruit_type = models.CharField(max_length=20, blank=True, default="")
    year = models.IntegerField(db_index=True, help_text="Signing class")
    ranking = models.IntegerField(null=True, blank=True)
    name = models.CharField(max_length=120)
    school = models.CharField(max_length=120, blank=True, default="", help_text="High school / prior school")
    committed_to = models.CharField(max_length=100, blank=True, default="")
    team = models.ForeignKey(CFBTeam, null=True, blank=True, on_delete=models.SET_NULL, related_name="recruits")
    position = models.CharField(max_length=20, blank=True, default="")
    height = models.FloatField(null=True, blank=True)
    weight = models.IntegerField(null=True, blank=True)
    stars = models.IntegerField(null=True, blank=True)
    rating = models.FloatField(null=True, blank=True)
    city = models.CharField(max_length=100, blank=True, default="")
    state = models.CharField(max_length=60, blank=True, default="")
    country = models.CharField(max_length=60, blank=True, default="")


class CFBTeamRecruiting(models.Model):
    """A team's recruiting class rank and points (CFBD /recruiting/teams)."""

    season = models.IntegerField()
    team = models.ForeignKey(CFBTeam, on_delete=models.CASCADE, related_name="recruiting")
    rank = models.IntegerField(null=True, blank=True)
    points = models.FloatField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["season", "team"], name="uniq_cfb_team_recruiting")]


class CFBTeamTalent(models.Model):
    """CFBD's team talent composite for a season (247 ratings of the roster)."""

    season = models.IntegerField()
    team = models.ForeignKey(CFBTeam, on_delete=models.CASCADE, related_name="talent")
    talent = models.FloatField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["season", "team"], name="uniq_cfb_team_talent")]


class CFBRosterEntry(models.Model):
    """A player on a team's roster in a season. class_year is the source's year field (1 = freshman)."""

    season = models.IntegerField()
    team = models.ForeignKey(CFBTeam, on_delete=models.CASCADE, related_name="roster")
    player = models.ForeignKey(CFBPlayer, on_delete=models.CASCADE, related_name="roster_entries")
    jersey = models.IntegerField(null=True, blank=True)
    class_year = models.IntegerField(null=True, blank=True)
    position = models.CharField(max_length=10, blank=True, default="")
    height = models.FloatField(null=True, blank=True)
    weight = models.IntegerField(null=True, blank=True)
    home_city = models.CharField(max_length=100, blank=True, default="")
    home_state = models.CharField(max_length=60, blank=True, default="")
    home_country = models.CharField(max_length=60, blank=True, default="")
    recruit_ids = models.JSONField(default=list)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["season", "team", "player"], name="uniq_cfb_roster_entry")]
        indexes = [models.Index(fields=["season", "team"])]


class CFBTransfer(models.Model):
    """A transfer-portal entry (CFBD /player/portal). Schools are the source's names; teams are set when the
    school is one of ours. The source has no id, so a season's rows are replaced as a whole."""

    season = models.IntegerField(db_index=True)
    first_name = models.CharField(max_length=60, blank=True, default="")
    last_name = models.CharField(max_length=60, blank=True, default="")
    position = models.CharField(max_length=20, blank=True, default="")
    origin = models.CharField(max_length=100, blank=True, default="")
    destination = models.CharField(max_length=100, blank=True, default="")
    origin_team = models.ForeignKey(CFBTeam, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    destination_team = models.ForeignKey(CFBTeam, null=True, blank=True, on_delete=models.SET_NULL,
                                         related_name="+")
    transfer_date = models.DateTimeField(null=True, blank=True)
    rating = models.FloatField(null=True, blank=True)
    stars = models.IntegerField(null=True, blank=True)
    eligibility = models.CharField(max_length=40, blank=True, default="")


class CFBReturningProduction(models.Model):
    """CFBD's returning production for a team-season (built on CFBD's PPA): cross-check only."""

    season = models.IntegerField()
    team = models.ForeignKey(CFBTeam, on_delete=models.CASCADE, related_name="returning_production")
    conference = models.CharField(max_length=60, blank=True, default="")
    total_ppa = models.FloatField(null=True, blank=True)
    total_passing_ppa = models.FloatField(null=True, blank=True)
    total_receiving_ppa = models.FloatField(null=True, blank=True)
    total_rushing_ppa = models.FloatField(null=True, blank=True)
    percent_ppa = models.FloatField(null=True, blank=True)
    percent_passing_ppa = models.FloatField(null=True, blank=True)
    percent_receiving_ppa = models.FloatField(null=True, blank=True)
    percent_rushing_ppa = models.FloatField(null=True, blank=True)
    usage = models.FloatField(null=True, blank=True)
    passing_usage = models.FloatField(null=True, blank=True)
    receiving_usage = models.FloatField(null=True, blank=True)
    rushing_usage = models.FloatField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["season", "team"], name="uniq_cfb_returning_production")]


class CFBGameLine(models.Model):
    """BENCHMARK ONLY, never displayed (D7). A provider's closing line; spread is from the home side
    (negative = home favoured), as CFBD reports it."""

    game = models.ForeignKey(CFBGame, on_delete=models.CASCADE, related_name="lines")
    provider = models.CharField(max_length=40)
    spread = models.FloatField(null=True, blank=True)
    spread_open = models.FloatField(null=True, blank=True)
    over_under = models.FloatField(null=True, blank=True)
    over_under_open = models.FloatField(null=True, blank=True)
    home_moneyline = models.IntegerField(null=True, blank=True)
    away_moneyline = models.IntegerField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["game", "provider"], name="uniq_cfb_game_line")]


class CFBCoachSeason(models.Model):
    """A head coach's record with one team in one season (CFBD /coaches), DATA-1.

    One row per (coach, season, team). A team-season can have more than one row (a mid-season change, an
    interim). team_espn_id is CFBD's teamId (= the ESPN id); team is null when that id is not in CFBTeam (a
    school with no game in our games layer). A season with games = 0 is a hire the source has not played yet.
    """

    coach_id = models.IntegerField(db_index=True, help_text="CFBD coach id")
    first_name = models.CharField(max_length=60, blank=True, default="")
    last_name = models.CharField(max_length=60, blank=True, default="")
    hire_date = models.DateField(null=True, blank=True, help_text="Hire date of the coach's current job, as CFBD gives it")
    season = models.IntegerField(db_index=True, help_text="Start year")
    team_espn_id = models.IntegerField()
    team = models.ForeignKey(CFBTeam, null=True, blank=True, on_delete=models.SET_NULL, related_name="coach_seasons")
    school = models.CharField(max_length=100, blank=True, default="")
    conference = models.CharField(max_length=60, blank=True, default="")
    games = models.IntegerField(null=True, blank=True)
    wins = models.IntegerField(null=True, blank=True)
    losses = models.IntegerField(null=True, blank=True)
    ties = models.IntegerField(null=True, blank=True)
    preseason_rank = models.IntegerField(null=True, blank=True)
    postseason_rank = models.IntegerField(null=True, blank=True)
    srs = models.FloatField(null=True, blank=True)
    sp_overall = models.FloatField(null=True, blank=True)
    sp_offense = models.FloatField(null=True, blank=True)
    sp_defense = models.FloatField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["coach_id", "season", "team_espn_id"], name="uniq_cfb_coach_season")]
        indexes = [models.Index(fields=["season", "team_espn_id"])]

    def __str__(self):
        return f"{self.season} {self.school}: {self.first_name} {self.last_name}"
