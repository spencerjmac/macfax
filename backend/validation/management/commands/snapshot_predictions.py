"""
Management command: snapshot_predictions

Saves locked pregame PredictionSnapshot rows (the forecast log) for upcoming D-I v D-I games, from the
current ratings. A forecast is saved only before tip-off, and one saved is never replaced once the game has
started: --force replaces only forecasts of games that have not started.

Tip-off: game_time.listed_tip (ESPN's time stored in start_time_utc by backfill_neutral_flags, else the NCAA
feed's; None for TBA). A game without a time counts as started from NO_TIP_START_ET on its date (no D-I game
tips earlier); a game dated before today (Eastern) has started.

The nightly (update_ncaa_teams) runs --next-hours 24: every game tipping in the next 24 hours, plus today's
games without a time. It runs at about 06:00 ET, so each game is logged once, on the morning of its game day,
with that morning's ratings.

Usage:
    python manage.py snapshot_predictions --season 2027 --next-hours 24
    python manage.py snapshot_predictions --season 2027                     # today's games (Eastern)
    python manage.py snapshot_predictions --season 2027 --days-ahead 3
    python manage.py snapshot_predictions --season 2027 --date 2026-01-15
    python manage.py snapshot_predictions --season 2027 --force             # re-forecast games not started
"""

from datetime import date, datetime, time, timedelta

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from ncaa.models import Game, Season, NationalAverages, PipelineConfig, TeamSeasonRatings
from ncaa.utils.d1 import d1_q
from ncaa.utils.game_time import ET, listed_tip
from api.matchup_engine import forecast_game
from validation.models import PredictionSnapshot, current_model_version

# A game with no listed tip-off counts as started from this Eastern time on its date
NO_TIP_START_ET = time(10, 0)


def has_started(game, now: datetime) -> bool:
    """True once a game may have tipped: not scheduled any more, its tip-off has passed, or (no time listed)
    its date is before today Eastern, or it is today and past NO_TIP_START_ET."""
    if game.status != "scheduled":
        return True
    tip = listed_tip(game.start_time_utc, game.raw_json)
    if tip is not None:
        return tip <= now
    return now >= datetime.combine(game.game_date, NO_TIP_START_ET, ET)


def in_next_hours(game, now: datetime, hours: float) -> bool:
    """Tips in (now, now + hours]; a game without a time is in when it is dated today (Eastern)."""
    tip = listed_tip(game.start_time_utc, game.raw_json)
    if tip is None:
        return game.game_date == now.astimezone(ET).date()
    return now < tip <= now + timedelta(hours=hours)


class Command(BaseCommand):
    help = "Save locked pregame PredictionSnapshots for upcoming games."

    def add_arguments(self, parser):
        parser.add_argument("--season", type=int, required=True, metavar="YEAR")
        parser.add_argument(
            "--date",
            type=str,
            default=None,
            help="Specific date to snapshot (YYYY-MM-DD). Default: today (Eastern).",
        )
        parser.add_argument(
            "--days-ahead",
            type=int,
            default=1,
            help="Number of days ahead to include (default: 1 = today only).",
        )
        parser.add_argument(
            "--next-hours",
            type=float,
            default=None,
            help="Instead of dates: games tipping in the next N hours, plus today's games without a time.",
        )
        parser.add_argument(
            "--force",
            action="store_true",
            help="Replace existing snapshots of games that have not started (never of a started game).",
        )

    def handle(self, *args, **options):
        season_year = options["season"]
        force = options["force"]
        days_ahead = options["days_ahead"]
        next_hours = options["next_hours"]
        now = timezone.now()
        today = now.astimezone(ET).date()

        if next_hours is not None:
            if next_hours <= 0:
                raise CommandError("--next-hours must be positive")
            start_date = today
            end_date = (now + timedelta(hours=next_hours)).astimezone(ET).date()
        else:
            if options["date"]:
                try:
                    start_date = date.fromisoformat(options["date"])
                except ValueError:
                    raise CommandError(f"Invalid date format: {options['date']}. Use YYYY-MM-DD.")
            else:
                start_date = today
            end_date = start_date + timedelta(days=days_ahead - 1)

        self.stdout.write(f"\n{'='*70}")
        self.stdout.write(f"SNAPSHOT PREDICTIONS — season {season_year}")
        if next_hours is not None:
            self.stdout.write(f"Window: tip-off in the next {next_hours:g} h (from {now.astimezone(ET):%Y-%m-%d %H:%M} ET)")
        else:
            self.stdout.write(f"Date range: {start_date} to {end_date}")
        model_version = current_model_version()
        self.stdout.write(f"Model version: {model_version}")
        self.stdout.write(f"Force overwrite (games not started): {force}")
        self.stdout.write(f"{'='*70}\n")

        # Fetch required data
        try:
            season = Season.objects.get(year=season_year)
        except Season.DoesNotExist:
            raise CommandError(f"Season {season_year} not found.")

        try:
            nat_avg = NationalAverages.objects.get(season=season)
        except NationalAverages.DoesNotExist:
            raise CommandError(f"NationalAverages not computed for season {season_year}. Run compute_national_averages first.")

        hca = nat_avg.hca_points or 1.85
        sigma = nat_avg.prediction_sigma or 11.08
        avg_ortg = nat_avg.avg_ortg or 108.0
        eff_weights = PipelineConfig.forecast_weights(season_year)   # model 2.1: additive forecast, else None
        if eff_weights:
            self.stdout.write(f"Forecast: additive efficiency weights a {eff_weights[0]:g}, d {eff_weights[1]:g}; "
                              f"sigma {sigma:.4f}")

        # Scheduled D-I v D-I games in the date range (non-D-I teams have no ratings)
        games = list(
            Game.objects
            .filter(
                d1_q(season, "home_team"),
                d1_q(season, "away_team"),
                season_year=season_year,
                status='scheduled',
                game_date__gte=start_date,
                game_date__lte=end_date,
            )
            .select_related('home_team', 'away_team')
            .order_by('game_date', 'id')
        )
        if next_hours is not None:
            games = [g for g in games if in_next_hours(g, now, next_hours)]

        total = len(games)
        self.stdout.write(f"Found {total} scheduled D-I game(s) in range.\n")

        if total == 0:
            self.stdout.write(self.style.WARNING("No scheduled games found. Nothing to snapshot."))
            return

        # Pre-load all ratings for this season into a dict keyed by team_id. Full-season rows only: a team
        # also has a pre-tournament row once Selection Sunday is computed.
        ratings_qs = TeamSeasonRatings.objects.filter(season=season, is_pre_tournament=False).select_related('team')
        ratings_map = {r.team_id: r for r in ratings_qs}

        saved = 0
        skipped = 0
        started = 0
        errors = 0

        for game in games:
            game_label = f"{game.away_team} @ {game.home_team} ({game.game_date})"

            # Never forecast, or re-forecast, a game that may have tipped
            if has_started(game, now):
                self.stdout.write(f"  [STARTED] {game_label} — past tip-off, not logged")
                started += 1
                continue

            # Skip if snapshot already locked (unless --force)
            existing = PredictionSnapshot.objects.filter(
                game=game,
                model_version=model_version,
            ).first()

            if existing and not force:
                self.stdout.write(f"  [SKIP] {game_label} — snapshot already saved")
                skipped += 1
                continue

            # Fetch ratings
            home_ratings = ratings_map.get(game.home_team_id)
            away_ratings = ratings_map.get(game.away_team_id)

            if not home_ratings or not away_ratings:
                missing = []
                if not home_ratings:
                    missing.append(str(game.home_team))
                if not away_ratings:
                    missing.append(str(game.away_team))
                self.stdout.write(
                    self.style.WARNING(f"  [WARN] {game_label} — missing ratings for: {', '.join(missing)}")
                )
                errors += 1
                continue

            # Compute forecast
            site = 'neutral' if game.neutral_site else 'home'
            try:
                forecast = forecast_game(
                    adj_o_a=home_ratings.adj_o,
                    adj_d_a=home_ratings.adj_d,
                    adj_em_a=home_ratings.adj_em,
                    tempo_a=home_ratings.adj_tempo,
                    adj_o_b=away_ratings.adj_o,
                    adj_d_b=away_ratings.adj_d,
                    adj_em_b=away_ratings.adj_em,
                    tempo_b=away_ratings.adj_tempo,
                    nat_avg_ortg=avg_ortg,
                    hca_points=hca,
                    sigma=sigma,
                    site=site,
                    eff_weights=eff_weights,
                )
            except Exception as e:
                self.stdout.write(self.style.ERROR(f"  [FAIL] {game_label} — forecast error: {e}"))
                errors += 1
                continue

            predicted_winner = game.home_team if forecast['prob_a'] > 0.5 else game.away_team

            if existing and force:
                existing.delete()

            PredictionSnapshot.objects.create(
                game=game,
                season_year=season_year,
                model_version=model_version,
                snapshot_type='pregame',
                locked_at=now,
                home_team=game.home_team,
                away_team=game.away_team,
                projected_home_score=forecast['pts_a'],
                projected_away_score=forecast['pts_b'],
                projected_home_margin=forecast['margin'],
                projected_total=forecast['total'],
                home_win_probability=forecast['prob_a'],
                away_win_probability=forecast['prob_b'],
                predicted_winner=predicted_winner,
                home_adj_o=home_ratings.adj_o,
                home_adj_d=home_ratings.adj_d,
                away_adj_o=away_ratings.adj_o,
                away_adj_d=away_ratings.adj_d,
                nat_avg_ortg=avg_ortg,
                hca_points=hca,
                sigma_used=sigma,
                is_locked=True,
            )

            self.stdout.write(
                self.style.SUCCESS(
                    f"  [OK] {game_label} — "
                    f"{forecast['pts_a']:.1f}-{forecast['pts_b']:.1f} "
                    f"(p_home={forecast['prob_a']:.2f})"
                )
            )
            saved += 1

        self.stdout.write(f"\n{'='*70}")
        self.stdout.write(f"Saved: {saved}  Skipped (already saved): {skipped}  Started: {started}  Errors: {errors}")
        self.stdout.write(f"{'='*70}\n")

        # CommandError, not sys.exit: the nightly runs this through call_command, and SystemExit would
        # escape its step handler and end the whole run
        if errors > 0:
            raise CommandError(f"{errors} game(s) not logged (missing ratings or forecast error)")
