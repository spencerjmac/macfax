"""
compute_team_metrics: kill-shot rates count only games that have scoring events.

Play-by-play covers ~90% of D1 games in 2015-2020, 77% in 2021, and no non-D1 games; dividing by every
game pulled each rate down by the uncovered share. Rates now divide by kill_shot_games (games with
events), which is stored; a team with no covered game gets null (unknown, "—"), never 0.
"""
from datetime import date
from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from ncaa.models import Game, ScoringEvent, Season, Team, TeamGameStats, TeamSeasonMetrics, TeamSeasonRatings

BOX = dict(pts=70, fgm=26, fga=60, fg3m=6, fg3a=20, ftm=12, fta=16, oreb=10, dreb=25, reb=35,
           ast=12, stl=5, blk=3, tov=12, pf=18)

# (scorer, points): home 10-0 run then the away side answers -> one kill shot for home
HOME_RUN = [("H", 2), ("H", 3), ("H", 2), ("H", 3), ("A", 2)]
AWAY_RUN = [("A", 3), ("A", 3), ("A", 2), ("A", 2), ("H", 2)]


class KillShotRateTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.season = Season.objects.create(year=2026, display_name="2025-26", is_current=True)
        cls.n = 0
        teams = {}
        for slug in ("full-a", "full-b", "half-a", "half-b", "none-a", "none-b", "mixed-a", "mixed-b"):
            teams[slug] = Team.objects.create(slug=slug, name=slug, is_d1=True)
            TeamSeasonRatings.all_objects.create(team=teams[slug], season=cls.season, is_pre_tournament=False,
                                                 adj_o=105.0, adj_d=100.0, adj_em=5.0, adj_tempo=68.0,
                                                 games_played=2, wins=1, losses=1)
        teams["non-d1"] = Team.objects.create(slug="non-d1", name="non-d1", is_d1=False)
        cls.t = teams
        # full coverage: two games, both with events
        cls._game("full-a", "full-b", date(2026, 1, 5), HOME_RUN)
        cls._game("full-a", "full-b", date(2026, 1, 12), AWAY_RUN)
        # half coverage: the same two covered games plus two without events
        cls._game("half-a", "half-b", date(2026, 1, 5), HOME_RUN)
        cls._game("half-a", "half-b", date(2026, 1, 12), AWAY_RUN)
        cls._game("half-a", "half-b", date(2026, 1, 19), None)
        cls._game("half-a", "half-b", date(2026, 1, 26), None)
        # no coverage
        cls._game("none-a", "none-b", date(2026, 1, 5), None)
        # a covered game vs a non-D1 opponent: outside the row's games, so outside its kill shots
        cls._game("mixed-a", "mixed-b", date(2026, 1, 5), AWAY_RUN)
        cls._game("mixed-a", "non-d1", date(2026, 1, 12), HOME_RUN)
        call_command("compute_team_metrics", season=2026, stdout=StringIO())

    @classmethod
    def _game(cls, home, away, day, events):
        cls.n += 1
        h, a = cls.t[home], cls.t[away]
        g = Game.objects.create(season_year=2026, game_date=day, home_team=h, away_team=a, status="final",
                                home_score=70, away_score=60, period_count=2, source="espn",
                                source_game_id=f"g{cls.n}")
        TeamGameStats.objects.create(game=g, team=h, opponent=a, home_away="H", **BOX)
        TeamGameStats.objects.create(game=g, team=a, opponent=h, home_away="A", **dict(BOX, pts=60))
        hs = as_ = 0
        for seq, (side, pts) in enumerate(events or [], start=1):
            if side == "H":
                hs += pts
            else:
                as_ += pts
            ScoringEvent.objects.create(game=g, seq=seq, period=1, clock="10:00", scoring_team=h if side == "H" else a,
                                        points=pts, home_score=hs, away_score=as_)

    def _m(self, slug):
        return TeamSeasonMetrics.all_objects.get(team=self.t[slug], season=self.season, is_pre_tournament=False)

    def test_half_coverage_gives_the_full_coverage_rate(self):
        full, half = self._m("full-a"), self._m("half-a")
        self.assertEqual((full.games, half.games), (2, 4))
        self.assertEqual((full.kill_shot_games, half.kill_shot_games), (2, 2))
        for m in (full, half):
            self.assertEqual((m.kill_shots_for, m.kill_shots_against), (1, 1))
            self.assertAlmostEqual(m.kill_shots_pg, 0.5)          # not 1/4 for the half-covered team
            self.assertAlmostEqual(m.kill_shots_conceded_pg, 0.5)
            self.assertAlmostEqual(m.kill_shot_margin_pg, 0.0)
        # the opponent's side mirrors it
        hb = self._m("half-b")
        self.assertEqual((hb.kill_shot_games, hb.kill_shots_for, hb.kill_shots_against), (2, 1, 1))

    def test_no_coverage_is_null_not_zero(self):
        m = self._m("none-a")
        self.assertEqual(m.kill_shot_games, 0)
        for f in ("kill_shots_for", "kill_shots_against", "kill_shots_pg", "kill_shots_conceded_pg",
                  "kill_shot_margin_pg"):
            self.assertIsNone(getattr(m, f), f)
        self.assertEqual(m.games, 1)                             # the rest of the row is still computed

    def test_non_d1_opponent_games_are_left_out_like_every_other_metric(self):
        m = self._m("mixed-a")
        self.assertEqual((m.games, m.kill_shot_games), (1, 1))
        self.assertEqual((m.kill_shots_for, m.kill_shots_against), (0, 1))   # the 10-0 vs non-D1 not counted
        self.assertAlmostEqual(m.kill_shots_conceded_pg, 1.0)

    def test_api_serves_null_and_the_count(self):
        from api.serializers import TeamSeasonMetricsSerializer
        d = TeamSeasonMetricsSerializer(self._m("none-a")).data
        self.assertEqual((d["kill_shot_games"], d["kill_shots_pg"]), (0, None))
        d = TeamSeasonMetricsSerializer(self._m("half-a")).data
        self.assertEqual((d["kill_shot_games"], d["kill_shots_pg"]), (2, 0.5))
