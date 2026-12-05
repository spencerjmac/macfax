"""
Late-games window for as-of runs (Power 30 Task 10g): ncaa.utils.game_time and --late-games-until.

Invariants pinned here:
- Tip-off comes from start_time_utc, else the NCAA startTimeEpoch, else ESPN's ISO date; none -> never late.
- Late = dated as_of + 1 and tipped before HH:MM US Eastern that day. Nothing else.
- A through-D run with a late game gives the same ratings as the same game dated D.
- compute_power_rankings counts late games in inputs and records, stores the cutoff, and the next run's
  games_since_prev does not repeat them. Without the flag nothing changes.
"""
from datetime import date, datetime, time, timezone
from io import StringIO
from zoneinfo import ZoneInfo

from django.core.management import call_command
from django.test import SimpleTestCase, TestCase

from ncaa.management.commands.compute_resume import solve_as_of
from ncaa.models import Game, PowerRanking, PowerRankingRun
from ncaa.tests.test_power_rankings import small_config
from ncaa.tests.test_resume import box, build_league
from ncaa.utils.game_time import eastern_date, late_game_ids, tip_off

ET = ZoneInfo("America/New_York")
D = date(2010, 2, 1)


def epoch(y, m, d, hh, mm=0):
    return str(int(datetime(y, m, d, hh, mm, tzinfo=ET).timestamp()))


def add_game(league, game_date, home, away, hs, as_, tip=None, key="late"):
    raw = {"_raw": {"startTimeEpoch": tip}} if tip else {}
    g = Game.objects.create(season_year=2010, game_date=game_date, home_team=home, away_team=away, status="final",
                            home_score=hs, away_score=as_, source="ncaa", source_game_id=f"{key}-{game_date}-{hs}",
                            period_count=2, raw_json=raw)
    box(g, home, away, "H", hs)
    box(g, away, home, "A", as_)
    return g


class TipOffTests(SimpleTestCase):
    def test_sources_in_order(self):
        stored = datetime(2010, 2, 2, 5, 0, tzinfo=timezone.utc)
        raw = {"_raw": {"startTimeEpoch": epoch(2010, 2, 3, 12)}, "date": "2010-02-04T20:00Z"}
        self.assertEqual(tip_off(stored, raw), stored)
        self.assertEqual(tip_off(None, raw).astimezone(ET), datetime(2010, 2, 3, 12, tzinfo=ET))
        self.assertEqual(tip_off(None, {"date": "2010-02-04T20:00Z"}),
                         datetime(2010, 2, 4, 20, 0, tzinfo=timezone.utc))
        for none in ({}, None, {"date": "02/04/2010"}, {"_raw": {"startTimeEpoch": "0"}},
                     {"_raw": {"startTimeEpoch": ""}}):
            self.assertIsNone(tip_off(None, none), none)


class EasternDateTests(SimpleTestCase):
    def test_eastern_date_of_utc_tips(self):
        z = timezone.utc
        self.assertEqual(eastern_date(datetime(2023, 4, 4, 1, 20, tzinfo=z)), date(2023, 4, 3))     # EDT title game
        self.assertEqual(eastern_date(datetime(2023, 1, 15, 4, 59, tzinfo=z)), date(2023, 1, 14))   # EST 11:59 PM
        self.assertEqual(eastern_date(datetime(2023, 1, 15, 5, 0, tzinfo=z)), date(2023, 1, 15))    # EST midnight
        self.assertEqual(eastern_date(datetime(2023, 1, 15, 3, 0)), date(2023, 1, 15))              # naive: as is


class LateGameIdTests(TestCase):
    def setUp(self):
        build_league(self)
        a, b, c, d, e, z = self.t
        self.late = add_game(self, date(2010, 2, 2), z, a, 80, 70, tip=epoch(2010, 2, 2, 0), key="g1")
        self.early_morning = add_game(self, date(2010, 2, 2), b, c, 66, 60, tip=epoch(2010, 2, 2, 5, 59), key="g2")
        add_game(self, date(2010, 2, 2), d, e, 66, 61, tip=epoch(2010, 2, 2, 6, 0), key="g3")       # not before
        add_game(self, date(2010, 2, 2), c, a, 70, 71, tip=None, key="g4")                          # no tip time
        add_game(self, date(2010, 2, 3), e, b, 70, 72, tip=epoch(2010, 2, 3, 0), key="g5")          # two days later

    def test_window(self):
        self.assertEqual(late_game_ids(2010, D, time(6, 0)), {self.late.id, self.early_morning.id})
        self.assertEqual(late_game_ids(2010, D, time(0, 30)), {self.late.id})
        self.assertEqual(late_game_ids(2010, D, None), frozenset())


class LateRunTests(TestCase):
    def setUp(self):
        build_league(self)
        a, b, c, d, e, z = self.t
        self.late = add_game(self, date(2010, 2, 2), z, a, 80, 70, tip=epoch(2010, 2, 2, 0))
        self.patches = small_config()
        for p in self.patches:
            p.start()
        self.addCleanup(lambda: [p.stop() for p in self.patches])

    def test_ratings_equal_the_game_dated_on_the_cutoff(self):
        without, _ = solve_as_of(2010, D, no_bpr_prior=True)
        with_late, _ = solve_as_of(2010, D, no_bpr_prior=True, late_games_until=time(6, 0))
        Game.objects.filter(pk=self.late.pk).update(game_date=D)
        dated_d, _ = solve_as_of(2010, D, no_bpr_prior=True)
        self.assertNotEqual(without, with_late)
        self.assertEqual(set(with_late), set(dated_d))
        for t in with_late:
            for k in ("aor", "adr", "pace"):
                self.assertAlmostEqual(with_late[t][k], dated_d[t][k], places=9, msg=(t, k))

    def run_cmd(self, as_of, **kw):
        out = StringIO()
        call_command("compute_power_rankings", season=2010, as_of=as_of, stdout=out, **kw)
        return out.getvalue()

    def test_rankings_include_late_games_and_store_the_cutoff(self):
        alpha = self.t[0]
        self.run_cmd(D, dry_run=True, late_games_until=time(6, 0))
        self.assertEqual(PowerRankingRun.objects.count(), 0)
        out = self.run_cmd(D, late_games_until=time(6, 0))
        self.assertIn("through 2010-02-01", out)
        self.assertIn("late games: 1 dated 2010-02-02 that tipped before 06:00 ET", out)
        run = PowerRankingRun.objects.get(as_of_date=D)
        self.assertEqual(run.late_games_until, "06:00")
        row = PowerRanking.objects.get(as_of_date=D, team=alpha)
        self.assertEqual((row.di_wins, row.di_losses, row.overall_wins, row.overall_losses), (3, 1, 4, 1))
        # next run: the late game was already in the previous one, so only the 3-01 game is "since prev"
        self.run_cmd(date(2010, 3, 2))
        self.assertEqual(PowerRankingRun.objects.get(as_of_date=date(2010, 3, 2)).late_games_until, "")
        since = PowerRanking.objects.get(as_of_date=date(2010, 3, 2), team=alpha).games_since_prev
        self.assertEqual([g["date"] for g in since], ["2010-03-01"])

    def test_without_the_flag_the_late_game_waits_for_the_next_run(self):
        alpha = self.t[0]
        self.run_cmd(D)
        self.assertEqual(PowerRankingRun.objects.get(as_of_date=D).late_games_until, "")
        row = PowerRanking.objects.get(as_of_date=D, team=alpha)
        self.assertEqual((row.di_wins, row.di_losses), (3, 0))
        self.run_cmd(date(2010, 3, 2))
        since = PowerRanking.objects.get(as_of_date=date(2010, 3, 2), team=alpha).games_since_prev
        self.assertEqual([g["date"] for g in since], ["2010-02-02", "2010-03-01"])

    def test_late_flag_needs_as_of(self):
        err = StringIO()
        call_command("compute_adjusted_ratings", season=2010, late_games_until=time(6, 0), stderr=err,
                     stdout=StringIO())
        self.assertIn("needs --as-of", err.getvalue())
