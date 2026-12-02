"""
Kill shots in the nightly include that night's play-by-play (task 0.9).

compute_team_metrics runs in the team pipeline, before sync_ncaa_pbp, so the newest games had no scoring
events yet and kill shots lagged a day. The player pipeline now runs compute_team_metrics
--kill-shots-only right after the PBP sync; it writes the kill-shot columns and nothing else.
"""
from datetime import date
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.test import TestCase

from ncaa.models import Game, ScoringEvent, Season, Team, TeamGameStats, TeamSeasonMetrics, TeamSeasonRatings

KILL = ["kill_shot_games", "kill_shots_for", "kill_shots_against", "kill_shots_pg", "kill_shots_conceded_pg",
        "kill_shot_margin_pg"]
BOX = dict(pts=70, fgm=26, fga=60, fg3m=6, fg3a=20, ftm=12, fta=16, oreb=10, dreb=25, reb=35,
           ast=12, stl=5, blk=3, tov=12, pf=18)
HOME_RUN = [("H", 2), ("H", 3), ("H", 2), ("H", 3), ("A", 2)]
AWAY_RUN = [("A", 3), ("A", 3), ("A", 2), ("A", 2), ("H", 2)]


class KillShotsOnlyTests(TestCase):
    def setUp(self):
        self.season = Season.objects.create(year=2026, display_name="2025-26", is_current=True,
                                            selection_sunday_date=date(2026, 3, 15))
        self.a = Team.objects.create(slug="a", name="A", is_d1=True)
        self.b = Team.objects.create(slug="b", name="B", is_d1=True)
        self.idle = Team.objects.create(slug="idle", name="Idle", is_d1=True)     # D1, no games
        self.x = Team.objects.create(slug="x", name="X", is_d1=False)             # not D1
        for t in (self.a, self.b):
            TeamSeasonRatings.all_objects.create(team=t, season=self.season, is_pre_tournament=False, adj_o=105.0,
                                                 adj_d=100.0, adj_em=5.0, adj_tempo=68.0, games_played=3,
                                                 wins=2, losses=1)
        self.n = 0
        g1 = self._game(date(2026, 1, 5))
        self.late_pre = self._game(date(2026, 3, 10))     # before Selection Sunday, PBP not synced yet
        self.late_post = self._game(date(2026, 3, 20))    # after it, PBP not synced yet
        self._events(g1, HOME_RUN)
        call_command("compute_team_metrics", season=2026, stdout=StringIO())
        call_command("compute_team_metrics", season=2026, pre_tournament=True, stdout=StringIO())
        # rows the refresh must leave alone: a non-D1 team's and a D1 team with no games
        template = TeamSeasonMetrics.all_objects.get(team=self.a, is_pre_tournament=False)
        for team in (self.x, self.idle):
            template.pk = None
            template.team = team
            template.kill_shot_games = 7
            template.save(force_insert=True)

    def _game(self, day):
        self.n += 1
        g = Game.objects.create(season_year=2026, game_date=day, home_team=self.a, away_team=self.b, status="final",
                                home_score=70, away_score=60, period_count=2, source="espn",
                                source_game_id=f"g{self.n}")
        TeamGameStats.objects.create(game=g, team=self.a, opponent=self.b, home_away="H", **BOX)
        TeamGameStats.objects.create(game=g, team=self.b, opponent=self.a, home_away="A", **dict(BOX, pts=60))
        return g

    def _events(self, game, seq):
        hs = as_ = 0
        for i, (side, pts) in enumerate(seq, start=1):
            hs, as_ = (hs + pts, as_) if side == "H" else (hs, as_ + pts)
            ScoringEvent.objects.create(game=game, seq=i, period=1, clock="10:00",
                                        scoring_team=self.a if side == "H" else self.b, points=pts,
                                        home_score=hs, away_score=as_)

    def _rows(self):
        return {(r["team_id"], r["is_pre_tournament"]): r for r in TeamSeasonMetrics.all_objects.values()}

    def _sync_pbp(self):
        self._events(self.late_pre, HOME_RUN)
        self._events(self.late_post, AWAY_RUN)

    def test_refresh_changes_only_kill_shot_columns_and_matches_a_full_compute(self):
        before = self._rows()
        self.assertEqual(before[(self.a.pk, False)]["kill_shot_games"], 1)    # only g1 had events
        self._sync_pbp()
        out = StringIO()
        call_command("compute_team_metrics", season=2026, kill_shots_only=True, stdout=out)
        after = self._rows()
        self.assertIn("2 season rows, 2 pre-tournament rows; errors 0", out.getvalue())
        self.assertEqual(set(after), set(before))
        for key, row in after.items():
            for column, value in row.items():
                if column not in KILL:
                    self.assertEqual(value, before[key][column], (key, column))   # last_updated too
        full, pre = after[(self.a.pk, False)], after[(self.a.pk, True)]
        self.assertEqual((full["kill_shot_games"], full["kill_shots_for"], full["kill_shots_against"]), (3, 2, 1))
        self.assertEqual((pre["kill_shot_games"], pre["kill_shots_for"], pre["kill_shots_against"]), (2, 2, 0))
        self.assertAlmostEqual(full["kill_shot_margin_pg"], (2 - 1) / 3)
        # the rows it must not touch
        for team in (self.x, self.idle):
            self.assertEqual(after[(team.pk, False)], before[(team.pk, False)])
        # same values a full recompute writes
        call_command("compute_team_metrics", season=2026, stdout=StringIO())
        call_command("compute_team_metrics", season=2026, pre_tournament=True, stdout=StringIO())
        recomputed = self._rows()
        for team in (self.a, self.b):
            for pre_flag in (False, True):
                for column in KILL:
                    self.assertEqual(after[(team.pk, pre_flag)][column], recomputed[(team.pk, pre_flag)][column],
                                     (team.slug, pre_flag, column))

    def test_pre_tournament_flag_limits_the_refresh_to_the_snapshot(self):
        self._sync_pbp()
        before = self._rows()
        call_command("compute_team_metrics", season=2026, kill_shots_only=True, pre_tournament=True, stdout=StringIO())
        after = self._rows()
        self.assertEqual(after[(self.a.pk, False)], before[(self.a.pk, False)])
        self.assertEqual(after[(self.a.pk, True)]["kill_shot_games"], 2)


class NightlyOrderTests(TestCase):
    BASE = "ncaa.management.commands._pipeline_base.call_command"

    def _calls(self, **kwargs):
        Season.objects.create(year=2027, display_name="2026-27", is_current=True)
        with mock.patch(self.BASE) as cc, \
             mock.patch("ncaa.management.commands._pipeline_base.BasePipelineCommand._season_has_final_games",
                        return_value=True), \
             mock.patch("ncaa.management.commands.update_ncaa_players.connection", create=True):
            call_command("update_ncaa_players", season=2027, stdout=StringIO(), stderr=StringIO(), **kwargs)
        return [(c.args[0], c.kwargs) for c in cc.call_args_list]

    def test_kill_shots_refresh_right_after_the_pbp_sync(self):
        calls = self._calls()
        names = [n for n, _ in calls]
        i = names.index("sync_ncaa_pbp")
        self.assertEqual(calls[i + 1], ("compute_team_metrics", {"season": 2027, "kill_shots_only": True}))
        self.assertEqual(names.count("compute_team_metrics"), 1)    # never a full recompute here

    def test_refresh_runs_even_when_ingest_is_skipped(self):
        names = [n for n, _ in self._calls(skip_ingest=True)]
        self.assertNotIn("sync_ncaa_pbp", names)
        self.assertIn("compute_team_metrics", names)
